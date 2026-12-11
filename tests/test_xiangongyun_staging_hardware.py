from pathlib import Path
import json
from types import SimpleNamespace

import pytest
import requests

from src.apps.comic_gen.xiangongyun_staging_hardware import build_h3_staging_hardware_adapters
from src.models.xiangongyun_comfyui import PREFIX, batch_contract
from src.models.xiangongyun_manager import DEFAULT_XIANGONGYUN_OPEN_API


PROFILE = Path(__file__).resolve().parents[1] / 'config/xiangongyun/h3_comfyui_pinngoo.json'
INSTANCE = 'fixture-gpu'


@pytest.fixture
def setup(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('unexpected network request')

    monkeypatch.setattr(requests.Session, 'request', forbidden)
    platform = SimpleNamespace(authenticate=forbidden, resolve_xiangongyun_token=forbidden,
                               is_project_bound=forbidden)

    def build(**overrides):
        args = dict(platform=platform, actor='actor', project='project', instance=INSTANCE,
                    profile=PROFILE, estimate_cny='0.15', batch_budget_cny='0.50', daily_budget_cny='1')
        return build_h3_staging_hardware_adapters(**(args | overrides))

    return build


@pytest.mark.parametrize('overrides', [dict(platform=None), dict(actor=''), dict(project=''),
    dict(instance='other.example'), dict(profile=Path('relative')), dict(estimate_cny='NaN'),
    dict(batch_budget_cny='0'), dict(admission_open=True), dict(allow_execution='1')])
def test_reject_invalid_configuration(setup, overrides):
    with pytest.raises(ValueError):
        setup(**overrides)


def test_default_adapters_do_not_dispatch(setup, monkeypatch):
    monkeypatch.setenv('XIANGONGYUN_OPEN_API_BASE', 'https://unused.invalid')
    monkeypatch.setenv(PREFIX + 'STAGING_ENABLED', '1')
    adapters = setup()
    assert adapters.environment[PREFIX + 'STAGING_ENABLED'] == '0'
    assert adapters.environment['XIANGONGYUN_OPEN_API_BASE'] == DEFAULT_XIANGONGYUN_OPEN_API
    for factory in (adapters.readonly, adapters.provider):
        with pytest.raises(ValueError):
            factory(' ')
        with pytest.raises(ValueError):
            factory('fixture').get_instance('other')
    readonly = adapters.readonly('fixture')
    lifecycle = adapters.provider('fixture')
    assert lifecycle.pilot_preflight({'id': INSTANCE})
    _, contract = batch_contract(adapters.environment, selected='comfyui')
    for name in ('boot_instance', 'wait_until_ready', 'shutdown_release_gpu', 'release_and_verify'):
        assert not hasattr(readonly, name)
        kwargs = dict(contract=contract, probe_fn=lambda _: True) if name == 'wait_until_ready' else {}
        with pytest.raises(PermissionError):
            getattr(lifecycle, name)(INSTANCE, **kwargs)
    with pytest.raises(PermissionError):
        adapters.comfy(contract.endpoint(INSTANCE), contract)


def test_explicit_binding_reuses_clients_over_fake_transport(setup, monkeypatch):
    adapters = setup(allow_execution=True, admission_open=True)
    _, contract = batch_contract(adapters.environment, selected='comfyui')
    endpoint = contract.endpoint(INSTANCE)
    state = dict(id=INSTANCE, image_id=contract.image_id, status='shutdown', gpu_model='RTX 4090 D',
                 gpu_used=1, data_center_id=1, price_per_hour=2.39)
    calls = []

    def request(session, method, url, **kwargs):
        assert not session.trust_env and kwargs['allow_redirects'] is False
        calls.append((method, url))
        path = url.removeprefix(DEFAULT_XIANGONGYUN_OPEN_API)
        if path == '/open/instances':
            payload = {'data': {'list': [state.copy()]}}
        elif path == '/open/balance':
            payload = {'data': {'balance': 10}}
        elif path == '/open/gpus':
            payload = {'data': [dict(gpu_model='RTX 4090 D', gpu_memory=24,
                                     data_centers=[dict(data_center_id=1, available=1)])]}
        elif path in ('/open/instance/boot', '/open/instance/shutdown_release_gpu'):
            assert method == 'POST' and kwargs['json'] == {'id': INSTANCE}
            state['status'] = 'running' if path.endswith('/boot') else 'shutdown'
            payload = {'success': True}
        elif url == endpoint + '/prompt':
            assert method == 'POST'
            payload = {'prompt_id': 'original-prompt'}
        elif url == endpoint + '/history/original-prompt':
            assert method == 'GET'
            payload = {'original-prompt': {
                'status': {'status_str': 'success', 'completed': True},
                'outputs': {contract.profile['output_node']: {contract.profile['output_key']: [
                    {'filename': 'fixture.mp4', 'type': 'output'}]}},
            }}
        else:
            pytest.fail(f'unexpected request: {method} {url}')
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(payload).encode()
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests.Session, 'request', request)
    readonly = adapters.readonly('fixture')
    instance = readonly.get_instance(INSTANCE)
    assert readonly.pilot_preflight(instance) is None
    assert all(method == 'GET' for method, _ in calls)
    lifecycle = adapters.provider('fixture')
    for name in ('boot_instance', 'release_and_verify', 'shutdown_release_gpu'):
        with pytest.raises(ValueError):
            getattr(lifecycle, name)('other')
    with pytest.raises(ValueError):
        adapters.comfy('https://wrong.invalid', contract)
    with pytest.raises(ValueError):
        adapters.comfy(endpoint, None)
    lifecycle.boot_instance(INSTANCE)
    assert lifecycle.wait_until_ready(INSTANCE, contract=contract, probe_fn=lambda url: url == endpoint) == endpoint
    assert adapters.comfy(endpoint, contract).submit({}) == 'original-prompt'
    assert adapters.comfy(endpoint, contract).result('original-prompt')['filename'] == 'fixture.mp4'
    lifecycle.shutdown_release_gpu(INSTANCE)
    assert lifecycle.release_and_verify(INSTANCE) == 'released'
    assert readonly.get_instance(INSTANCE)['status'] == 'shutdown'
    assert [url for method, url in calls if method == 'POST'] == [
        DEFAULT_XIANGONGYUN_OPEN_API + '/open/instance/boot', endpoint + '/prompt',
        DEFAULT_XIANGONGYUN_OPEN_API + '/open/instance/shutdown_release_gpu',
    ]


def test_staging_preflight_accepts_the_48g_trial_flag(setup, monkeypatch):
    adapters = setup(allow_execution=True, admission_open=True)
    _, contract = batch_contract(adapters.environment, selected='comfyui')
    state = dict(id=INSTANCE, image_id=contract.image_id, status='shutdown',
                 gpu_model='NVIDIA GeForce RTX 4090 D 48G', gpu_used=1, data_center_id=1,
                 restore_quote={'includes_image_fee': True, 'currency': 'CNY', 'price_per_hour': 3.69})

    def request(session, method, url, **kwargs):
        path = url.removeprefix(DEFAULT_XIANGONGYUN_OPEN_API)
        if path == '/open/instances':
            payload = {'data': {'list': [state.copy()]}}
        elif path == '/open/balance':
            payload = {'data': {'balance': 10}}
        elif path == '/open/gpus':
            payload = {'data': [dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', gpu_memory=48,
                                     data_centers=[dict(data_center_id=1, available=1)])]}
        else:
            pytest.fail(f'unexpected request: {method} {url}')
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(payload).encode()
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests.Session, 'request', request)
    readonly = adapters.readonly('fixture')
    instance = readonly.get_instance(INSTANCE)
    # The scheduler passes trial_48g through the same keyword for every provider.
    assert readonly.pilot_preflight(instance, trial_48g=True) is None
    assert adapters.provider('fixture').pilot_preflight(instance, trial_48g=True) is None
    # The 24 GB gate must not accept a 48 GB card.
    assert readonly.pilot_preflight(instance) == '无法确认原实例已关机且绑定单张指定 GPU 和机房'
