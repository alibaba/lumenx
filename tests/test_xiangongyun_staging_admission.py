"""H3 staging admission uses local storage and read-only fixtures only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import socket

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.apps.comic_gen import api
from src.apps.comic_gen.models import Script, StoryboardFrame
from src.apps.comic_gen.xiangongyun_scheduler import H3Queue
from src.models.xiangongyun_comfyui import PREFIX, batch_contract
from src.models.xiangongyun_manager import XiangongyunClient


@pytest.fixture
def setup(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        pytest.fail('unexpected external connection or execution')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(api, '_runtime_uploader', lambda _: None)
    env = {PREFIX + 'STAGING_' + k: v for k, v in
           dict(ENABLED='1', ACTOR='actor', PROJECT='p', INSTANCE='gpu-1',
                ESTIMATE_CNY='0.15', BATCH_BUDGET_CNY='0.50', DAILY_BUDGET_CNY='1.00').items()}
    env[PREFIX + 'PROFILE'] = str(Path(__file__).resolve().parents[1] / 'config/xiangongyun/h3_comfyui_pinngoo.json')
    _, contract = batch_contract(env, selected='comfyui')
    (tmp_path / 'ref.png').write_bytes(b'fixture')
    project = Script.model_construct(id='p', owner_user_id='actor', frames=[StoryboardFrame(
        id='f', scene_id='', video_prompt='Train', rendered_image_url='ref.png')], video_tasks=[])
    pipeline = MagicMock(data_dir=tmp_path)
    pipeline.get_script.return_value = pipeline.read_committed_script.return_value = project
    pipeline.commit_h3_batch_members.side_effect = lambda pid, revision, tasks: project.video_tasks.extend(tasks)
    pipeline.process_video_task.side_effect = forbidden
    pipeline._output_ref_path.side_effect = lambda ref: tmp_path / ref
    instance = dict(id='gpu-1', image_id=contract.image_id, status='shutdown', gpu_model='RTX 4090 D',
                    gpu_used=1, data_center_id=1, price_per_hour=2.39)
    center = dict(data_center_id=1, available=1)
    provider = SimpleNamespace(get_instance=lambda _: instance, get_balance=lambda: 10,
                               list_gpus=lambda: [dict(gpu_model='RTX 4090 D', gpu_memory=24, data_centers=[center])])
    provider.pilot_preflight = lambda item: XiangongyunClient.pilot_preflight(provider, item)
    app = FastAPI()
    app.state.pipeline = pipeline
    app.state.runtime_environment = SimpleNamespace(snapshot=lambda: env.copy())
    app.state.platform_service = SimpleNamespace(authenticate=lambda token: {'id': token},
        resolve_xiangongyun_token=lambda _: 'fixture', is_project_bound=lambda **_: False)
    app.state.h3_staging_queue = H3Queue(tmp_path / 'admission.sqlite3', admission_only=True)
    app.state.h3_staging_readonly = MagicMock(return_value=provider)
    app.include_router(api.router)
    def post(*, actor='actor', project_id='p', key='key-1', item=None, **fields):
        return TestClient(app).post(f'/projects/{project_id}/xiangongyun/staging_admission',
            headers={'Authorization': f'Bearer {actor}'}, json=dict(client_request_id=key,
                items=[dict(frame_id='f', **(item or {}))]) | fields)
    return SimpleNamespace(app=app, env=env, post=post, pipeline=pipeline, instance=instance,
                           center=center, provider=provider, forbidden=forbidden)


@pytest.mark.parametrize('case,expected', [('disabled',404),('actor',404),('project',404),('access',404),
    ('instance',422),('credential',400),('duration',422),('media',422),('stock',422),('rate',422),
    ('balance',422),('queue',404),('dependency',404)])
def test_rejects_without_committing(setup, case, expected):
    s = setup
    kwargs = {}
    if case == 'disabled': s.env.pop(PREFIX + 'STAGING_ENABLED')
    if case == 'actor': kwargs['actor'] = 'someone-else'
    if case == 'project': kwargs['project_id'] = 'other'
    if case == 'access': s.pipeline.get_script.return_value.owner_user_id = 'other'
    if case == 'instance': kwargs['instance_id'] = 'gpu-2'
    if case == 'credential': s.app.state.platform_service.resolve_xiangongyun_token = lambda _: None
    if case == 'duration': kwargs['item'] = {'duration': 15}
    if case == 'media': kwargs['item'] = {'reference_image_urls': ['https://example.invalid/ref.png']}
    if case == 'stock': s.center['available'] = 0
    if case == 'rate': s.instance['price_per_hour'] = 5
    if case == 'balance': s.provider.get_balance = lambda: 1
    if case == 'queue': s.app.state.h3_queue = s.app.state.h3_staging_queue
    if case == 'dependency': del s.app.state.h3_staging_readonly
    result = s.post(**kwargs)
    assert result.status_code == expected, result.text
    s.pipeline.commit_h3_batch_members.assert_not_called()


def test_replay_and_second_admission_require_release(setup):
    s = setup
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda key: s.post(key=key), ['key-1', 'contender']))
    assert sorted(r.status_code for r in responses) == [200, 409], [r.text for r in responses]
    first = next(r.json() for r in responses if r.status_code == 200)
    winning_key = 'key-1' if responses[0].status_code == 200 else 'contender'
    assert first['status'] == 'admission_held'
    assert first['tasks'][0]['reference_image_urls'] == ['ref.png']
    q = s.app.state.h3_staging_queue
    q = s.app.state.h3_staging_queue = H3Queue(q.path, admission_only=True)
    assert s.post(key=winning_key).json()['task_ids'] == first['task_ids']
    assert s.post(key=winning_key, item={'prompt': 'different'}).status_code == 409
    row = q.get(first['batch_id'])
    q.update(row, phase='admitting')
    q.tick(s.pipeline, s.forbidden)
    assert q.get(first['batch_id'])['phase'] == 'admission_held'
    H3Queue(q.path).tick(s.pipeline, s.forbidden)  # Even the normal worker cannot dispatch the row.
    with pytest.raises(RuntimeError):
        q.start(s.pipeline, s.forbidden)
    q.update(row, phase='done', status='completed', release_status='release_unconfirmed')
    assert s.post(key='key-2').status_code == 409
    q.update(row, release_status='released')  # Fixture-only observation, not an HTTP operation.
    assert s.post(key=winning_key).json()['batch_id'] == first['batch_id']
    second = s.post(key='key-2')
    assert second.status_code == 200, second.text
    assert second.json()['batch_id'] != first['batch_id']
    assert s.pipeline.commit_h3_batch_members.call_count == 2
    assert s.app.state.h3_staging_readonly.call_count == 2


def test_staging_recovery_without_committed_tasks_discards_only_uncommitted_row(setup):
    s = setup
    q = s.app.state.h3_staging_queue
    s.pipeline.commit_h3_batch_members.side_effect = RuntimeError('interrupted before commit')
    with pytest.raises(RuntimeError, match='interrupted before commit'):
        s.post()
    with q.db() as db:
        row, = q.rows(db)
    assert row['phase'] == 'admitting'
    q.tick(s.pipeline, s.forbidden)
    assert q.get(row['batch_id']) is None


def test_budget_gate_rejects_batch_and_daily_overrun_without_commit(setup):
    s = setup
    s.env[PREFIX + 'STAGING_BATCH_BUDGET_CNY'] = '0.10'
    result = s.post()
    assert result.status_code == 422
    assert '预算' in result.json()['detail']
    s.pipeline.commit_h3_batch_members.assert_not_called()

    s.env[PREFIX + 'STAGING_BATCH_BUDGET_CNY'] = '0.50'
    s.env[PREFIX + 'STAGING_DAILY_BUDGET_CNY'] = '0.20'
    first = s.post(key='first')
    assert first.status_code == 200, first.text
    row = s.app.state.h3_staging_queue.get(first.json()['batch_id'])
    s.app.state.h3_staging_queue.update(row, phase='done', status='completed', release_status='released',
                                         actual_cost_cny='0.15')
    second = s.post(key='second')
    assert second.status_code == 422
    assert '日预算' in second.json()['detail']
    assert s.pipeline.commit_h3_batch_members.call_count == 1


def test_existing_pilot_still_rejects_second_key_after_release(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager

    s = setup
    for suffix in ('ENABLED', 'ACTOR', 'PROJECT', 'INSTANCE'):
        s.env[PREFIX + 'PILOT_' + suffix] = s.env[PREFIX + 'STAGING_' + suffix]
    monkeypatch.setattr(xiangongyun_manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    q = s.app.state.h3_queue = H3Queue(tmp_path / 'live-fixture.sqlite3')
    client = TestClient(s.app)
    url = '/projects/p/xiangongyun/batch_generate'
    headers = {'Authorization': 'Bearer actor'}
    payload = {'client_request_id': 'original', 'items': [{'frame_id': 'f'}]}
    first = client.post(url, headers=headers, json=payload)
    assert first.status_code == 200, first.text
    row = q.get(first.json()['batch_id'])
    assert row['pilot'] and row['phase'] == 'queued' and not row.get('admission_only')
    q.update(row, phase='done', status='completed', release_status='released')
    assert client.post(url, headers=headers, json=payload).json()['batch_id'] == row['batch_id']
    assert client.post(url, headers=headers, json=payload | {'client_request_id': 'next'}).status_code == 409
    s.pipeline.commit_h3_batch_members.assert_called_once()
