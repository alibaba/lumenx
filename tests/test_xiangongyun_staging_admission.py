"""H3 staging admission uses local storage and read-only fixtures only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import socket
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.apps.comic_gen import api
from src.apps.comic_gen.models import Script, StoryboardFrame
from src.apps.comic_gen.xiangongyun_scheduler import H3Queue
from src.models.xiangongyun_comfyui import PREFIX, batch_contract, reference_digest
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
    env[PREFIX + 'WARM_IDLE_SEC'] = '0'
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
    provider.pilot_preflight = lambda item, **kwargs: XiangongyunClient.pilot_preflight(provider, item, **kwargs)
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
    if case == 'duration': kwargs['item'] = {'duration': 10}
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
    rejected = client.post(url, headers=headers, json=payload | {'items': [{'frame_id': 'f', 'duration': 15, 'resolution': '768p'}]})
    assert rejected.status_code == 422, rejected.text
    assert '单镜 5 秒' in rejected.json()['detail']
    assert q.active('p') is None
    s.pipeline.commit_h3_batch_members.assert_not_called()
    first = client.post(url, headers=headers, json=payload)
    assert first.status_code == 200, first.text
    row = q.get(first.json()['batch_id'])
    assert row['pilot'] and row['phase'] == 'queued' and not row.get('admission_only')
    q.update(row, phase='done', status='completed', release_status='released')
    assert client.post(url, headers=headers, json=payload).json()['batch_id'] == row['batch_id']
    assert client.post(url, headers=headers, json=payload | {'client_request_id': 'next'}).status_code == 409
    s.pipeline.commit_h3_batch_members.assert_called_once()


@pytest.mark.parametrize('trial_48g', [False, True])
def test_production_15s_trial_is_bound_and_one_shot(setup, monkeypatch, tmp_path, trial_48g):
    from src.models import xiangongyun_manager
    from src.models.xiangongyun_comfyui import reference_digest

    s = setup
    for suffix in ('ENABLED', 'ACTOR', 'PROJECT', 'INSTANCE'):
        s.env[PREFIX + 'PILOT_' + suffix] = s.env[PREFIX + 'STAGING_' + suffix]
    s.env.update({PREFIX + 'PILOT_15S_ENABLED': '1', PREFIX + 'PILOT_15S_FRAME': 'f',
                  PREFIX + 'PILOT_15S_REFERENCE_SHA256': reference_digest(b'fixture')})
    monkeypatch.setattr(xiangongyun_manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    q = s.app.state.h3_queue = H3Queue(tmp_path / 'live-fixture.sqlite3')
    client = TestClient(s.app)
    url = '/projects/p/xiangongyun/batch_generate'
    headers = {'Authorization': 'Bearer actor'}
    item = dict(frame_id='f', duration=15, resolution='768p')
    payload = dict(client_request_id='first', items=[item])
    for overrides in ({'items': [item | {'duration': 5}]}, {'items': [item | {'frame_id': 'other'}]},
                      {'items': [item | {'resolution': '1080p'}]}, {'auto_shutdown': False},
                      {'instance_id': 'wrong'}, {'client_request_id': '   '}):
        response = client.post(url, headers=headers, json=payload | overrides)
        assert response.status_code == 422, response.text
    ref = tmp_path / 'ref.png'
    ref.write_bytes(b'changed')
    assert client.post(url, headers=headers, json=payload).status_code == 422
    ref.write_bytes(b'fixture')
    assert q.active('p') is None
    s.pipeline.commit_h3_batch_members.assert_not_called()
    if trial_48g:
        s.env[PREFIX + 'PILOT_48G_ENABLED'] = '1'
        assert client.post(url, headers=headers, json=payload).status_code == 422
        s.instance['gpu_model'] = 'RTX 4090 D 48G'
        s.provider.list_gpus = lambda: [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48, data_centers=[s.center])]
        assert client.post(url, headers=headers, json=payload).status_code == 422  # No inclusive restore quote.
        s.instance['restore_quote'] = dict(currency='CNY', includes_image_fee=True, price_per_hour='3.70')
        assert client.post(url, headers=headers, json=payload).status_code == 422
        s.instance['restore_quote']['price_per_hour'] = '3.69'
        s.instance['data_center_id'] = 2
        assert client.post(url, headers=headers, json=payload).status_code == 422
        s.instance['data_center_id'] = 1
        s.center['available'] = 0
        assert client.post(url, headers=headers, json=payload).status_code == 422
        s.center['available'] = 1
        assert q.active('p') is None
        s.pipeline.commit_h3_batch_members.assert_not_called()
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(lambda key: client.post(url, headers=headers,
            json=payload | {'client_request_id': key}), ('first', 'second')))
    assert sorted(r.status_code for r in responses) == [200, 409]
    original = next(r.json()['batch_id'] for r in responses if r.status_code == 200)
    row = q.get(original)
    assert row['protocol'] == 'comfyui' and row['requested_instance'] == 'gpu-1'
    assert bool(row.get('pilot_48g')) is trial_48g
    if trial_48g:
        s.center['available'] = 0
        s.provider.boot_instance = s.forbidden
        _, contract = batch_contract(s.env, selected='comfyui')
        q.update(row, instance_id='gpu-1')
        q.run(s.pipeline, row, 'fixture', contract, s.provider)
        failed = q.get(original)
        assert failed['phase'] == 'done' and failed['status'] == 'failed'
        assert '48 GB GPU 库存' in failed['error']

    task, = s.pipeline.get_script.return_value.video_tasks
    assert (task.duration, task.resolution) == (15, '768p')
    replay = client.post(url, headers=headers, json=payload | {'client_request_id': row['key']})
    assert replay.status_code == 200 and replay.json()['batch_id'] == original
    s.pipeline.commit_h3_batch_members.assert_called_once()


@pytest.mark.parametrize('outcome', ['completed', 'wrong_gpu', 'lost_boot', 'stale_shutdown', 'lost_release', 'stock_lost'])
def test_formal_48g_http_and_lifecycle(setup, monkeypatch, tmp_path, outcome):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + key: value for key, value in dict(ACTOR='actor', PROJECT='p', INSTANCE='gpu-1').items()})
    s.provider.get_balance = s.forbidden
    s.provider.list_gpus = lambda: [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48, data_centers=[s.center])]
    s.provider.formal_48g_preflight = (
        lambda instance, **kwargs: XiangongyunClient.formal_48g_preflight(s.provider, instance, **kwargs)
    )
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.formal_48g_stocked_datacenters = lambda: XiangongyunClient.formal_48g_stocked_datacenters(s.provider)
    s.provider.formal_48g_stock_blocker = lambda **kwargs: XiangongyunClient.formal_48g_stock_blocker(s.provider, **kwargs)
    s.instance.pop('price_per_hour')
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    calls = []

    def boot(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        calls.append('boot')
        if outcome == 'lost_boot':
            raise TimeoutError('boot response lost')
        if outcome != 'stale_shutdown':
            s.instance.update(status='running', gpu_model='RTX 4090 D' if outcome == 'wrong_gpu' else 'RTX 4090 D 48G')

    def wait_ready(instance, **kwargs):
        if outcome == 'stale_shutdown':
            raise TimeoutError('not ready yet')
        return 'https://comfy.invalid'

    def release(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        calls.append('release')
        s.instance['status'] = 'shutdown_backing_up'
        if outcome == 'lost_release':
            raise TimeoutError('release response lost')
        return {'success': True}

    class ComfyFixture:
        def prepare(self, task, images):
            assert (task.duration, task.resolution) == (15, '768p')
            assert images == [('ref.png', b'fixture')]
            return 'graph'

        def submit(self, graph):
            assert graph == 'graph'
            calls.append('prompt')
            return 'prompt-fixture'

        def result(self, receipt):
            assert receipt == 'prompt-fixture'
            return 'mp4-fixture'

        def download(self, descriptor, output):
            assert descriptor == 'mp4-fixture'
            output.write_bytes(b'fixture-video')

    def writeback(project_id, task_id, *, h3_execute, h3_dimensions, **kwargs):
        assert project_id == 'p' and h3_dimensions == [1344, 768]
        task = next(task for task in s.pipeline.get_script.return_value.video_tasks if task.id == task_id)
        output = tmp_path / f'{task_id}.mp4'
        h3_execute(task, output)
        assert output.read_bytes() == b'fixture-video'
        task.status = 'completed'

    s.provider.boot_instance = boot
    s.provider.wait_until_ready = wait_ready
    s.provider.shutdown_release_gpu = release
    s.pipeline.process_video_task.side_effect = writeback
    monkeypatch.setattr(scheduler, 'ComfyH3Client', lambda *_: ComfyFixture())
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'formal.sqlite3')
    client = TestClient(s.app)
    base = '/projects/p/xiangongyun'
    headers = {'Authorization': 'Bearer actor'}
    item = dict(frame_id='f', duration=15, resolution='768p')
    payload = dict(client_request_id='formal-first', items=[item], auto_shutdown=True)

    def post(**changes):
        return client.post(base + '/batch_generate', headers=headers, json=payload | changes)

    assert post().status_code == 409
    s.env[prefix + 'ENABLED'] = '1'
    status = client.get(base + '/status', headers=headers).json()
    assert status['verified'] and status['capability']['admission_open'] and status['balance'] is None, status
    assert post(items=[item | {'duration': 10}]).status_code == 422
    assert post(auto_shutdown=False).status_code == 422
    assert post(items=[item | {'reference_image_urls': ['https://invalid.test/ref.png']}]).status_code == 422
    with ThreadPoolExecutor(max_workers=2) as executor:
        first, replay = list(executor.map(lambda _: post(), range(2)))
    assert first.status_code == replay.status_code == 200, (first.text, replay.text)
    batch = first.json()['batch_id']
    assert replay.json()['batch_id'] == batch
    s.pipeline.commit_h3_batch_members.assert_called_once()
    second = 'formal-second'
    row = queue.get(batch)
    assert row['formal_48g'] and row['phase'] == 'queued'
    assert post(client_request_id=second).status_code == 409
    with pytest.raises(scheduler.H3QueueConflict):
        queue.admit(dict(row, project_id='other', batch_id='other', formal_48g=False), s.forbidden)
    with pytest.raises(scheduler.H3QueueConflict):
        queue.manual_release('gpu-1', s.forbidden)
    queue = s.app.state.h3_queue = H3Queue(queue.path)
    s.env[prefix + 'ENABLED'] = '0'
    assert post().json()['batch_id'] == batch
    assert post(items=[item | {'prompt': 'changed'}]).status_code == 409
    s.env[prefix + 'ENABLED'] = '1'
    if outcome == 'stock_lost':
        s.center['available'] = 0
    resolve = lambda _: ('fixture', s.env.copy())
    queue.tick(s.pipeline, resolve)
    if outcome == 'stock_lost':
        assert not calls and queue.get(batch)['release_status'] == 'not_started'
        return
    if outcome == 'lost_boot':
        s.instance['status'] = 'running'
        queue.tick(s.pipeline, resolve)
        assert calls == ['boot'] and queue.get(batch)['release_status'] == 'release_unconfirmed'
        assert post(client_request_id=second).status_code == 409
        return
    if outcome == 'stale_shutdown':
        queue.tick(s.pipeline, resolve)
        assert queue.get(batch)['release_status'] == 'release_pending'
        assert post(client_request_id=second).status_code == 409
        s.instance['status'] = 'running'
        queue.tick(s.pipeline, resolve)
    expected = ['boot', 'release'] if outcome in {'wrong_gpu', 'stale_shutdown'} else ['boot', 'prompt', 'release']
    assert calls == expected, queue.get(batch)
    assert post(client_request_id=second).status_code == 409
    queue = s.app.state.h3_queue = H3Queue(queue.path)
    queue.tick(s.pipeline, resolve)
    assert calls == expected  # Backup and an ambiguous release never replay the write.
    s.instance['status'] = 'shutdown'
    queue.tick(s.pipeline, resolve)
    assert queue.get(batch)['release_status'] == 'released'
    receipt = client.get(base + '/batch/' + batch, headers=headers).json()
    assert receipt['client_request_id'] == 'formal-first'
    new = post(client_request_id=second)
    assert new.status_code == 200 and new.json()['batch_id'] != batch
    if outcome == 'completed':
        queue.tick(s.pipeline, resolve)
        assert calls == expected * 2
        s.instance['status'] = 'shutdown'
        queue.tick(s.pipeline, resolve)
        assert queue.get(new.json()['batch_id'])['release_status'] == 'released'
        assert [task.status for task in s.pipeline.get_script.return_value.video_tasks] == ['completed', 'completed']



@pytest.mark.parametrize('datacenter_id', [1, 2])
@pytest.mark.parametrize('stop_during', ['queued', 'stock_lost', 'prepare', 'moved_at_prompt', 'prompt_receipt', None])
def test_personal_formal_48g_isolates_accounts_and_recovers_release(setup, monkeypatch, tmp_path, stop_during, datacenter_id):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager
    from src.models.xiangongyun_comfyui import ComfyPending

    s = setup
    flag = PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'
    centers_key = PREFIX + 'FORMAL_48G_PERSONAL_DATACENTER_IDS'
    if datacenter_id == 2:
        s.env[centers_key] = '1,2'

    def admission_enabled():
        return s.env.get(centers_key) == '1,2' if datacenter_id == 2 else flag in s.env

    def stop_admission():
        if datacenter_id == 2:
            s.env[centers_key] = '1'
        else:
            s.env.pop(flag)
    projects = {
        pid: Script.model_construct(id=pid, owner_user_id=actor, video_tasks=[], frames=[
            StoryboardFrame(id='f', scene_id='', video_prompt='Train', rendered_image_url='ref.png'),
        ])
        for pid, actor in [('p', 'actor'), ('other', 'creator')]
    }
    s.pipeline.get_script.side_effect = s.pipeline.read_committed_script.side_effect = projects.get
    s.pipeline.commit_h3_batch_members.side_effect = lambda pid, _revision, tasks: projects[pid].video_tasks.extend(tasks)
    platform = s.app.state.platform_service
    platform.authenticate = lambda token: {'id': token, 'role': 'creator'}
    tokens = {'actor': 'credential-one', 'creator': 'credential-two'}
    platform.resolve_xiangongyun_token = lambda actor: tokens.get(actor['id'])
    platform.is_project_bound = lambda **scope: (scope['user_id'], scope['project_id']) == ('creator', 'p')
    s.env[PREFIX + 'PILOT_INSTANCE'] = 'reserved'
    calls = []

    class Provider(XiangongyunClient):
        def __init__(self, instance_id):
            self.instance = s.instance | {'id': instance_id, 'name': instance_id, 'data_center_id': datacenter_id}
            self.list_gpus = MagicMock(return_value=[
                dict(gpu_model='RTX 4090 D 48G', gpu_memory=48, data_centers=[
                    s.center | {'available': int(datacenter_id == 1)},
                    {'data_center_id': 2, 'name': '测试二区', 'available': int(datacenter_id == 2)},
                ]),
            ])

        def list_instances(self):
            return [self.instance, self.instance | {'id': 'invalid', 'image_id': 'wrong-image'},
                    self.instance | {'id': 'sold-out', 'data_center_id': 3 - datacenter_id},
                    self.instance | {'id': 'multi', 'gpu_used': 2}, self.instance | {'id': 'reserved'}]

        get_balance = deploy_instance = s.forbidden

        def boot_instance(self, instance_id, *, formal_48g):
            assert (instance_id, formal_48g) == (self.instance['id'], True)
            calls.append(('boot', instance_id))
            self.instance.update(status='running', gpu_model='RTX 4090 D 48G')

        def wait_until_ready(self, instance_id, **kwargs):
            return 'https://comfy.invalid'

        def shutdown_release_gpu(self, instance_id, *, formal_48g):
            assert (instance_id, formal_48g) == (self.instance['id'], True)
            calls.append(('release', instance_id))
            self.instance['status'] = 'shutdown_backing_up'
            return {'success': True}

    providers = {token: Provider(instance) for token, instance in zip(tokens.values(), ['gpu-one', 'gpu-two'])}
    provider_for = lambda token, **_: providers[token]
    monkeypatch.setattr(manager, 'XiangongyunClient', provider_for)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', provider_for)

    class Comfy:
        def prepare(self, task, images):
            assert (task.duration, task.resolution, images) == (15, '768p', [('ref.png', b'fixture')])
            if stop_during == 'prepare':
                stop_admission()
            if stop_during == 'moved_at_prompt':
                first_provider.instance['data_center_id'] = 3 - datacenter_id
            return 'graph'

        def submit(self, graph):
            assert graph == 'graph'
            calls.append(('prompt', graph))
            return 'original-prompt'

        def result(self, receipt):
            assert receipt == 'original-prompt'
            if stop_during == 'prompt_receipt' and admission_enabled():
                stop_admission()
                raise ComfyPending()
            return receipt

        def download(self, descriptor, output):
            output.write_bytes(descriptor.encode())

    def writeback(pid, tid, *, h3_execute, h3_dimensions, **kwargs):
        assert h3_dimensions == [1344, 768]
        task = next(task for task in projects[pid].video_tasks if task.id == tid)
        output = tmp_path / f'{tid}.mp4'
        try:
            h3_execute(task, output)
        except ValueError:
            task.status = 'failed'
        else:
            assert output.read_bytes() == b'original-prompt'
            task.status = 'completed'

    s.pipeline.process_video_task.side_effect = writeback
    monkeypatch.setattr(scheduler, 'ComfyH3Client', lambda *_: Comfy())
    callbacks = []
    monkeypatch.setattr(H3Queue, 'start', lambda _queue, _pipeline, resolve: callbacks.append(resolve))
    api._configure_h3_queue(s.app, s.pipeline)
    queue = s.app.state.h3_queue
    resolve, = callbacks

    def request(method, pid, actor, route, **kwargs):
        return TestClient(s.app).request(method, f'/projects/{pid}/xiangongyun/{route}',
                                       headers={'Authorization': f'Bearer {actor}'}, **kwargs)

    def post(pid, actor, instance, **kwargs):
        payload = dict(client_request_id='request-key', formal_mode='personal', instance_id=instance,
                       auto_shutdown=True, items=[dict(frame_id='f', duration=15, resolution='768p')])
        return request('POST', pid, actor, 'batch_generate', json=payload | kwargs)

    first_provider = providers[tokens['actor']]
    assert post('p', 'actor', 'gpu-one').status_code == 409
    s.env[flag] = '1'
    tokens.pop('actor')
    status = request('GET', 'p', 'actor', 'status').json()
    assert status['capability']['formal_blocker_code'] == 'credential_required'
    tokens['actor'] = 'credential-one'
    for pid, actor, instance in [('p', 'actor', 'gpu-one'), ('other', 'creator', 'gpu-two')]:
        status = request('GET', pid, actor, 'status').json()
        assert status['capability']['personal_formal_48g'] and status['capability']['admission_open']
        assert [(item['id'], item['data_center_id']) for item in status['instances']] == [(instance, datacenter_id)]
    first_provider.list_gpus.assert_called_once()
    assert post('p', 'actor', 'sold-out').status_code == 422
    if datacenter_id == 2:
        s.env[centers_key] = '1'
        assert post('p', 'actor', 'gpu-one').status_code == 422
        s.env[centers_key] = '1,2'
    assert post('p', 'actor', 'gpu-two').status_code == 422
    assert post('p', 'actor', 'invalid').status_code == 422
    assert post('p', 'actor', 'reserved').status_code == 422
    assert post('p', 'actor', 'gpu-one', items=[dict(frame_id='f', duration=10)]).status_code == 422
    assert post('p', 'actor', 'gpu-one', items=[dict(frame_id='f', duration=15,
                                                    reference_image_urls=['https://fake.invalid/ref.png'])]).status_code == 422
    assert post('other', 'actor', 'gpu-one').status_code == 404
    first = post('p', 'actor', 'gpu-one')
    assert first.status_code == 200, first.text
    batch_id = first.json()['batch_id']
    assert queue.get(batch_id)['datacenter_id'] == datacenter_id
    assert queue.get(batch_id)['personal_formal_48g']
    assert post('other', 'creator', 'gpu-two').status_code == 409
    assert request('GET', 'p', 'creator', 'batch/' + batch_id).status_code == 404
    assert request('GET', 'p', 'creator', 'status').json()['active_batch'] is None
    assert post('p', 'actor', 'gpu-two').status_code == 409
    assert not calls
    if stop_during == 'queued':
        stop_admission()
    if stop_during == 'stock_lost':
        first_provider.list_gpus.return_value[0]['data_centers'][datacenter_id - 1]['available'] = 0
    queue = s.app.state.h3_queue = H3Queue(queue.path)
    queue.tick(s.pipeline, resolve)
    assert post('p', 'actor', 'gpu-one').json()['batch_id'] == batch_id
    assert request('GET', 'p', 'actor', 'status').json()['active_batch']['batch_id'] == batch_id
    if stop_during in {'queued', 'stock_lost'}:
        assert not calls and queue.get(batch_id)['release_status'] == 'not_started'
        return
    if stop_during == 'prompt_receipt':
        assert queue.get(batch_id)['prompt_id'] == 'original-prompt'
        queue = s.app.state.h3_queue = H3Queue(queue.path)
        queue.tick(s.pipeline, resolve)
    expected = [('boot', 'gpu-one')]
    if stop_during not in {'prepare', 'moved_at_prompt'}:
        expected.append(('prompt', 'graph'))
        assert projects['p'].video_tasks[0].status == 'completed'
    expected.append(('release', 'gpu-one'))
    assert calls == expected
    s.env[flag] = '1'
    if datacenter_id == 2:
        s.env[centers_key] = '1,2'
    assert post('other', 'creator', 'gpu-two').status_code == 409
    tokens['actor'] = tokens['creator']
    queue.tick(s.pipeline, resolve)
    assert '原实例管理凭证' in queue.get(batch_id)['current_step']
    tokens['actor'] = 'credential-one'
    queue.tick(s.pipeline, resolve)
    assert calls == expected
    first_provider.instance['status'] = 'shutdown'
    queue.tick(s.pipeline, resolve)
    assert queue.get(batch_id)['release_status'] == 'released'
    assert post('other', 'creator', 'gpu-two').status_code == 200


def test_two_batches_execute_through_original_receipts_and_verified_release(setup, monkeypatch):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models.xiangongyun_comfyui import ComfyPending

    s = setup
    monkeypatch.setattr(scheduler, 'XiangongyunClient', s.forbidden)
    monkeypatch.setattr(scheduler, 'ComfyH3Client', s.forbidden)
    s.provider.boot_instance = MagicMock(side_effect=lambda _: s.instance.update(status='running'))
    s.provider.wait_until_ready = MagicMock(return_value='https://fixture.invalid')
    s.provider.release_and_verify = MagicMock(return_value='released')
    comfy = MagicMock()
    comfy.submit.side_effect = ['prompt-1', 'prompt-2']
    comfy.result.side_effect = [ComfyPending(), 'output-1', 'output-2']
    media = []
    comfy.download.side_effect = lambda descriptor, output: media.append((descriptor, output))
    project = s.pipeline.read_committed_script.return_value

    def process(pid, tid, *, h3_execute, **kwargs):
        task = next(task for task in project.video_tasks if task.id == tid)
        task.status = 'processing'
        h3_execute(task, f'{tid}.mp4')
        task.status = 'completed'
        task.video_url = f'{tid}.mp4'

    s.pipeline.process_video_task.side_effect = process
    queue = s.app.state.h3_staging_queue

    def tick():
        queue.tick_staging(s.pipeline, lambda _: ('fixture', s.env.copy()),
                           provider_factory=lambda _: s.provider, comfy_factory=lambda *_: comfy)

    first = s.post().json()
    tick()
    assert queue.get(first['batch_id'])['prompt_id'] == 'prompt-1'
    # A fresh scheduler resumes the receipt even while new admission is paused.
    queue = s.app.state.h3_staging_queue = H3Queue(queue.path, admission_only=True)
    s.env[PREFIX + 'STAGING_ENABLED'] = '0'
    assert s.post(key='key-2').status_code == 404
    tick()
    assert queue.get(first['batch_id'])['phase'] == 'observing_release'
    s.env[PREFIX + 'STAGING_ENABLED'] = '1'
    assert s.post(key='key-2').status_code == 409
    tick()
    s.provider.release_and_verify.assert_called_once_with('gpu-1')
    s.instance.update(status='shutdown')
    tick()
    assert queue.get(first['batch_id'])['release_status'] == 'released'
    s.env[PREFIX + 'STAGING_DAILY_BUDGET_CNY'] = '0.20'
    assert '日预算' in s.post(key='key-2').json()['detail']  # No bill yet: keep the estimate.
    s.env[PREFIX + 'STAGING_DAILY_BUDGET_CNY'] = '1.00'
    response = s.post(key='key-2', item={'duration': 15, 'resolution': '768p'})
    assert response.status_code == 200, response.text
    second = response.json()
    assert second['tasks'][0]['duration'] == 15
    assert second['tasks'][0]['resolution'] == '768p'
    tick()
    rendered_task = comfy.prepare.call_args.args[0]
    assert (rendered_task.duration, rendered_task.resolution) == (15, '768p')
    s.instance.update(status='shutdown')
    tick()
    assert queue.get(second['batch_id'])['phase'] == 'done'
    assert [task.status for task in project.video_tasks] == ['completed', 'completed']
    assert media == [('output-1', first['task_ids'][0] + '.mp4'), ('output-2', second['task_ids'][0] + '.mp4')]
    assert [call.args for call in comfy.result.call_args_list] == [('prompt-1',), ('prompt-1',), ('prompt-2',)]
    assert s.provider.boot_instance.call_count == comfy.submit.call_count == s.provider.release_and_verify.call_count == 2


def test_staging_uncertain_submit_is_never_replayed(setup):
    s = setup
    s.provider.boot_instance = MagicMock(side_effect=lambda _: s.instance.update(status='running'))
    s.provider.wait_until_ready = MagicMock(return_value='https://fixture.invalid')
    s.provider.release_and_verify = MagicMock(side_effect=s.forbidden)
    comfy = MagicMock()
    comfy.submit.side_effect = TimeoutError('submit outcome unknown')
    project = s.pipeline.read_committed_script.return_value
    s.pipeline.process_video_task.side_effect = lambda _pid, _tid, **kw: kw['h3_execute'](project.video_tasks[0], 'unused')
    first = s.post().json()
    queue = s.app.state.h3_staging_queue
    for _ in range(2):
        queue.tick_staging(s.pipeline, lambda _: ('fixture', s.env.copy()),
                           provider_factory=lambda _: s.provider, comfy_factory=lambda *_: comfy)
    assert queue.get(first['batch_id'])['phase'] == 'uncertain'
    assert s.post(key='next').status_code == 409
    comfy.submit.assert_called_once()
    s.provider.boot_instance.assert_called_once()
    s.provider.release_and_verify.assert_not_called()


def test_staging_rechecks_stock_before_boot_and_frees_definite_unused_reservation(setup):
    s = setup
    accepted = s.post().json()
    queue = s.app.state.h3_staging_queue
    s.center['available'] = 0
    queue.tick_staging(s.pipeline, lambda _: ('fixture', s.env.copy()),
                       provider_factory=lambda _: s.provider, comfy_factory=s.forbidden)
    row = queue.get(accepted['batch_id'])
    assert (row['phase'], row['release_status'], row['actual_cost_cny']) == ('done', 'not_started', '0')
    s.pipeline.process_video_task.assert_not_called()
    s.center['available'] = 1
    s.env[PREFIX + 'STAGING_DAILY_BUDGET_CNY'] = '0.15'
    assert s.post(key='next').status_code == 200


def test_app_owned_staging_lifecycle_routes_two_batches(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_comfyui, xiangongyun_manager

    s = setup
    monkeypatch.setattr(scheduler, 'XiangongyunClient', s.forbidden)
    monkeypatch.setattr(scheduler, 'ComfyH3Client', s.forbidden)
    monkeypatch.setattr(xiangongyun_comfyui, 'ComfyH3Client', s.forbidden)
    monkeypatch.setattr(xiangongyun_manager, 'XiangongyunClient', s.forbidden)
    s.pipeline._writer_lock = None
    platform = s.app.state.platform_service
    platform.set_artifact_resolver = MagicMock()
    s.provider.boot_instance = MagicMock(side_effect=lambda _: s.instance.update(status='running'))
    s.provider.wait_until_ready = MagicMock(return_value='https://fixture.invalid')
    s.provider.release_and_verify = MagicMock(return_value='released')
    comfy = MagicMock()
    comfy.submit.side_effect = ['prompt-1', 'prompt-2']
    comfy.result.side_effect = ['output-1', 'output-2']
    project = s.pipeline.read_committed_script.return_value

    def process(_, task_id, *, h3_execute, **kwargs):
        task = next(task for task in project.video_tasks if task.id == task_id)
        task.status = 'processing'
        h3_execute(task, f'{task_id}.mp4')
        task.status = 'completed'
        task.video_url = f'{task_id}.mp4'

    s.pipeline.process_video_task.side_effect = process
    staging_enabled = PREFIX + 'STAGING_ENABLED'
    app = api.create_app(data_dir=tmp_path, user_data_dir=tmp_path, load_config=False,
                         pipeline_instance=s.pipeline, offline_h3=api.OfflineH3Adapters(
                             environment={**s.env, staging_enabled: '0'}, platform=platform,
                             readonly=lambda _: s.provider, provider=lambda _: s.provider,
                             comfy=lambda *_: comfy))
    base = '/projects/p/xiangongyun'
    actor = {'Authorization': 'Bearer actor'}

    def post(client, key):
        return client.post(f'{base}/staging_admission', headers=actor,
                           json={'client_request_id': key, 'items': [{'frame_id': 'f'}]})

    def follow(client, receipt, release):
        deadline = time.monotonic() + 5
        while True:
            response = client.get(f"{base}/batch/{receipt['batch_id']}", headers=actor)
            assert response.status_code == 200, response.text
            current = response.json()
            if current['release_status'] == release:
                return current
            assert time.monotonic() < deadline, current
            time.sleep(0.02)

    with TestClient(app) as client:
        queue = app.state.h3_staging_queue
        assert queue.thread.is_alive()
        assert not hasattr(app.state, 'h3_queue')
        s.pipeline.close.side_effect = lambda: not queue.thread.is_alive() or pytest.fail('worker still alive')
        assert client.get(f'{base}/status').status_code == 404
        assert client.get(f'{base}/status', headers={'Authorization': 'Bearer other'}).status_code == 404
        assert client.get('/projects/other/xiangongyun/status', headers=actor).status_code == 404
        assert client.get(f'{base}/status', headers=actor).json()['capability']['admission_open'] is False
        assert post(client, 'first').status_code == 404
        assert client.post(f'{base}/batch_generate', headers=actor, json={'items': [{'frame_id': 'f'}]}).status_code == 409
        assert client.post(f'{base}/server/shutdown', headers=actor).status_code == 409
        assert client.post('/projects/p/video_tasks', headers=actor,
                           json={'image_url': '', 'prompt': 'Train', 'model': 'xiangongyun-h3-r2v'}).status_code == 422
        runtime = app.state.runtime_environment
        runtime.update({staging_enabled: '1'}, persist=lambda *_: None)
        first = post(client, 'first')
        assert first.status_code == 200, first.text
        first = first.json()
        assert first['status'] == 'admission_held'
        assert first['tasks'][0]['reference_image_urls'] == ['ref.png']
        first_path = f"{base}/batch/{first['batch_id']}"
        assert client.get(first_path, headers={'Authorization': 'Bearer other'}).status_code == 404
        assert client.post(f"/projects/p/video_tasks/{first['task_ids'][0]}/cancel", headers=actor).status_code == 409
        runtime.update({staging_enabled: '0'}, persist=lambda *_: None)
        assert follow(client, first, 'release_requested')['status'] == 'completed'
        status = client.get(f'{base}/status', headers=actor).json()
        assert status['active_batch']['client_request_id'] == 'first'
        assert status['active_batch']['batch_id'] == first['batch_id']
        assert status['capability']['reservation_blocked'] is True
        assert status['capability']['admission_open'] is False
        assert post(client, 'second').status_code == 404
        runtime.update({staging_enabled: '1'}, persist=lambda *_: None)
        assert post(client, 'second').status_code == 409
        s.instance.update(status='shutdown')
        follow(client, first, 'released')
        assert client.get(f'{base}/status', headers=actor).json()['capability']['reservation_blocked'] is False
        second = post(client, 'second')
        assert second.status_code == 200, second.text
        second = second.json()
        assert second['batch_id'] != first['batch_id']
        follow(client, second, 'release_requested')
        s.instance.update(status='shutdown')
        assert follow(client, second, 'released')['status'] == 'completed'
        assert len(project.video_tasks) == 2
        assert s.provider.boot_instance.call_count == comfy.submit.call_count == s.provider.release_and_verify.call_count == 2
    assert queue.stop.is_set()
    assert not queue.thread.is_alive()
    s.pipeline.close.assert_called_once()


def test_formal_48g_warm_reuse_multishot_and_idle_release(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + key: value for key, value in dict(ENABLED='1', ACTOR='actor', PROJECT='p', INSTANCE='gpu-1').items()})
    s.env[PREFIX + 'WARM_IDLE_SEC'] = '600'
    s.provider.get_balance = s.forbidden
    s.provider.list_gpus = lambda: [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48, data_centers=[s.center])]
    s.provider.formal_48g_preflight = (
        lambda instance, **kwargs: XiangongyunClient.formal_48g_preflight(s.provider, instance, **kwargs)
    )
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.formal_48g_stocked_datacenters = lambda: XiangongyunClient.formal_48g_stocked_datacenters(s.provider)
    s.provider.formal_48g_stock_blocker = lambda **kwargs: XiangongyunClient.formal_48g_stock_blocker(s.provider, **kwargs)
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    project = s.pipeline.get_script.return_value
    project.frames.append(StoryboardFrame(id='g', scene_id='', video_prompt='Second', rendered_image_url='ref2.png'))
    (tmp_path / 'ref2.png').write_bytes(b'fixture-two')
    calls = []

    def boot(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        calls.append('boot')
        s.instance.update(status='running', gpu_model='RTX 4090 D 48G')

    def wait_ready(instance, **kwargs):
        assert kwargs['timeout_sec'] == scheduler.COMFY_READY_TIMEOUT_SEC
        return 'https://comfy.invalid'

    def release(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        calls.append('release')
        s.instance['status'] = 'shutdown_backing_up'
        return {'success': True}

    prepared, prompts = [], []

    class ComfyFixture:
        def prepare(self, task, images):
            prepared.append((task.duration, task.resolution, len(images)))
            return f'graph-{task.id}'

        def submit(self, graph):
            assert graph.startswith('graph-')
            calls.append('prompt')
            prompts.append(graph)
            return f'prompt-{len(prompts)}'

        def result(self, receipt):
            return receipt

        def download(self, descriptor, output):
            output.write_bytes(descriptor.encode())

    def writeback(project_id, task_id, *, h3_execute, h3_dimensions, **kwargs):
        assert project_id == 'p' and h3_dimensions == [1344, 768]
        task = next(task for task in project.video_tasks if task.id == task_id)
        output = tmp_path / f'{task_id}.mp4'
        h3_execute(task, output)
        assert output.read_bytes().startswith(b'prompt-')
        task.status = 'completed'
        task.video_url = output.name

    s.provider.boot_instance = boot
    s.provider.wait_until_ready = wait_ready
    s.provider.shutdown_release_gpu = release
    s.pipeline.process_video_task.side_effect = writeback
    monkeypatch.setattr(scheduler, 'ComfyH3Client', lambda *_: ComfyFixture())
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'warm.sqlite3')
    client = TestClient(s.app)
    base = '/projects/p/xiangongyun'
    headers = {'Authorization': 'Bearer actor'}
    resolve = lambda _: ('fixture', s.env.copy())

    first = client.post(base + '/batch_generate', headers=headers, json={
        'client_request_id': 'warm-first', 'auto_shutdown': True,
        'items': [dict(frame_id='f', duration=5, resolution='768p'),
                  dict(frame_id='g', duration=15, resolution='768p')],
    })
    assert first.status_code == 200, first.text
    batch = first.json()['batch_id']
    assert queue.get(batch)['warm_idle_sec'] == 600
    assert queue.get(batch)['total_count'] == 2
    queue.tick(s.pipeline, resolve)
    queue.tick(s.pipeline, resolve)
    row = queue.get(batch)
    assert (row['phase'], row['status'], row['release_status']) == ('done', 'completed', 'warm')
    assert row['warm_until'] > time.time()
    assert calls == ['boot', 'prompt', 'prompt']
    assert prepared == [(5, '768p', 1), (15, '768p', 1)]
    assert {'queued', 'booting', 'checking', 'comfy_submitting', 'comfy_reading', 'comfy_next', 'done'} <= set(row['timings'])
    status = client.get(base + '/status', headers=headers).json()
    assert status['capability']['admission_open'] and status['capability']['warm_idle_sec'] == 600
    assert status['active_batch']['batch_id'] == batch and status['active_batch']['release_status'] == 'warm'

    second = client.post(base + '/batch_generate', headers=headers, json={
        'client_request_id': 'warm-second', 'auto_shutdown': True,
        'items': [dict(frame_id='f', duration=5, resolution='768p')],
    })
    assert second.status_code == 200, second.text
    second_id = second.json()['batch_id']
    assert queue.get(batch)['release_status'] == 'warm'
    queue.tick(s.pipeline, resolve)
    queue.tick(s.pipeline, resolve)
    assert calls == ['boot', 'prompt', 'prompt', 'prompt']
    assert queue.get(second_id)['release_status'] == 'warm'
    assert queue.get(second_id)['reuse_warm'] is True
    queue.tick(s.pipeline, resolve)
    assert queue.get(batch)['release_status'] == 'warm_reused'

    queue.update(queue.get(second_id), warm_until=time.time() - 1)
    queue.tick(s.pipeline, resolve)
    assert calls == ['boot', 'prompt', 'prompt', 'prompt', 'release']
    assert queue.get(second_id)['phase'] == 'observing_release'
    assert queue.get(second_id)['release_status'] == 'release_requested'
    s.instance['status'] = 'shutdown'
    queue.tick(s.pipeline, resolve)
    released = queue.get(second_id)
    assert (released['phase'], released['release_status'], released['warm_until']) == ('done', 'released', None)


def test_personal_formal_status_allows_running_warm_instance_without_stock(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    s.instance.update(status='running', gpu_model='RTX 4090 D 48G', gpu_used=1, data_center_id=1)
    s.provider.list_instances = lambda: [s.instance]
    s.provider.formal_datacenter_id = XiangongyunClient.formal_datacenter_id
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.list_gpus = s.forbidden
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal.sqlite3')
    response = TestClient(s.app).get('/projects/p/xiangongyun/status',
                                     headers={'Authorization': 'Bearer actor'})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data['capability']['personal_formal_48g'] is True
    assert data['capability']['admission_open'] is True, data
    assert data['capability']['reservation_blocked'] is False, data
    assert [(item['id'], item['status']) for item in data['instances']] == [('gpu-1', 'running')]


def test_personal_formal_status_explains_reserved_and_mismatched_instances(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    s.env[PREFIX + 'PILOT_INSTANCE'] = 'gpu-1'
    s.instance.update(status='shutdown', gpu_model='RTX 4090 D 48G', gpu_used=1, data_center_id=1)
    s.provider.list_instances = lambda: [
        s.instance, s.instance | {'id': 'wrong-image', 'image_id': 'wrong-image'},
    ]
    s.provider.formal_datacenter_id = XiangongyunClient.formal_datacenter_id
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.list_gpus = s.forbidden
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal.sqlite3')
    response = TestClient(s.app).get('/projects/p/xiangongyun/status',
                                     headers={'Authorization': 'Bearer actor'})
    assert response.status_code == 200, response.text
    capability = response.json()['capability']
    assert capability['admission_open'] is False
    assert capability['pilot_blocker'] == (
        '账号下有 1 台镜像匹配的实例已被 H3 正式/灰度入口保留，另有 1 台实例镜像不匹配；'
        '请准备一台使用 H3 预装镜像的关机实例'
    )


def test_personal_formal_status_offers_instance_creation_for_empty_account(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    provider = SimpleNamespace(
        list_instances=lambda: [],
        list_gpus=lambda: [dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', gpu_memory=48,
                                price_per_hour=3.29,
                                data_centers=[dict(data_center_id=1, name='浙江一区', available=1)])],
        get_balance=lambda: 10.0,
        get_image_price_per_hour=lambda image_id: 0.4,
        formal_48g_provision_offer=lambda datacenters: (
            dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', data_center_id=1,
                 data_center_name='浙江一区', price_per_hour=3.29)
            if 1 in datacenters else None),
    )
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: provider)
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal-offer.sqlite3')
    response = TestClient(s.app).get('/projects/p/xiangongyun/status',
                                     headers={'Authorization': 'Bearer actor'})
    assert response.status_code == 200, response.text
    capability = response.json()['capability']
    assert capability['personal_provisioning'] == {
        'available': True, 'gpu_model': 'NVIDIA GeForce RTX 4090 D 48G',
        'image_id': batch_contract(s.env, selected='comfyui')[1].image_id,
        'auto_shutdown': True, 'data_center_id': 1, 'data_center_name': '浙江一区',
        'gpu_price_per_hour': 3.29, 'image_price_per_hour': 0.4,
        'price_per_hour': 3.69, 'balance': 10.0,
    }
    assert capability['admission_open'] is False
    assert capability['pilot_blocker'] == '未检测到可用的 H3 48G 实例；确认费用后可创建实例并提交'


def test_personal_formal_auto_provision_creates_once_and_submits(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    state = {'instances': [], 'deploy_calls': []}
    gpus = [dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', gpu_memory=48, price_per_hour=3.29,
                 data_centers=[dict(data_center_id=1, name='浙江一区', available=1)])]

    class Provider:
        formal_datacenter_id = staticmethod(XiangongyunClient.formal_datacenter_id)
        formal_48g_preflight = XiangongyunClient.formal_48g_preflight
        formal_48g_stock_blocker = XiangongyunClient.formal_48g_stock_blocker
        formal_48g_stocked_datacenters = XiangongyunClient.formal_48g_stocked_datacenters
        is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
        is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
        is_formal_48g_starting_instance = XiangongyunClient.is_formal_48g_starting_instance

        def list_instances(self):
            return [dict(item) for item in state['instances']]

        def get_instance(self, instance_id):
            return next((item for item in state['instances'] if item['id'] == instance_id), None)

        def list_gpus(self):
            return gpus

        def get_balance(self):
            return 10.0

        def get_image_price_per_hour(self, image_id):
            return 0.4

        def formal_48g_provision_offer(self, datacenters):
            return (dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', data_center_id=1,
                         data_center_name='浙江一区', price_per_hour=3.29)
                    if 1 in datacenters else None)

        def deploy_instance(self, *, gpu_model, data_center_id=1, image_id=None, name=None):
            state['deploy_calls'].append(name)
            state['instances'].append(dict(
                id='new-gpu', name=name, status='shutdown', gpu_model='RTX 4090 D 48G',
                gpu_used=1, data_center_id=data_center_id, image_id=image_id, price_per_hour=3.29))
            return 'new-gpu'

    provider = Provider()
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: provider)
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal-create.sqlite3')
    client = TestClient(s.app)
    headers = {'Authorization': 'Bearer actor'}
    payload = dict(
        client_request_id='new-user-first', formal_mode='personal', auto_provision=True,
        auto_shutdown=True, model='xiangongyun-h3-r2v',
        items=[dict(frame_id='f', duration=15, resolution='768p', generation_mode='r2v')],
    )
    preview = client.post('/projects/p/xiangongyun/batch_preview', headers=headers, json=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()['can_submit'] is True
    assert preview.json()['auto_provision'] is True
    assert preview.json()['items'][0]['reference_count'] == 1
    assert state['deploy_calls'] == []

    first = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json=payload)
    assert first.status_code == 200, first.text
    batch_id = first.json()['batch_id']
    row = s.app.state.h3_queue.get(batch_id)
    assert row['requested_instance'] == 'new-gpu'
    assert row['datacenter_id'] == 1
    assert row['personal_formal_48g'] is True
    assert len(state['deploy_calls']) == 1

    replay = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json=payload)
    assert replay.status_code == 200, replay.text
    assert replay.json()['batch_id'] == batch_id
    assert len(state['deploy_calls']) == 1

    s.app.state.h3_queue.update(row, phase='done', status='completed', release_status='released')
    status = client.get('/projects/p/xiangongyun/status', headers=headers).json()
    assert status['capability']['admission_open'] is True, status['capability']
    assert status['capability']['personal_provisioning'] == {
        'available': False, 'reason': '已有可用实例'}
    assert [item['id'] for item in status['instances']] == ['new-gpu']


def test_personal_formal_auto_provision_waits_for_async_start_then_reuses_warm_instance(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    state = {'deploy_calls': [], 'boot_calls': [], 'release_calls': []}

    class Provider(XiangongyunClient):
        def __init__(self):
            self.instance = None

        def list_instances(self):
            return [dict(self.instance)] if self.instance else []

        def get_instance(self, instance_id):
            if self.instance and self.instance['id'] == instance_id:
                return dict(self.instance)
            return None

        def list_gpus(self):
            return [dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', gpu_memory=48, price_per_hour=3.29,
                         data_centers=[dict(data_center_id=1, name='浙江一区', available=1)])]

        def get_balance(self):
            return 10.0

        def get_image_price_per_hour(self, image_id):
            return 0.4

        def deploy_instance(self, *, gpu_model, data_center_id=1, image_id=None, name=None):
            state['deploy_calls'].append(name)
            self.instance = dict(
                id='async-gpu', name=name, status='deploying', gpu_model='RTX 4090 D 48G',
                gpu_used=1, data_center_id=data_center_id, image_id=image_id, price_per_hour=3.69)
            return 'async-gpu'

        def boot_instance(self, instance_id, *, formal_48g=False):
            state['boot_calls'].append(instance_id)

        def wait_until_ready(self, instance_id, **kwargs):
            return 'https://comfy.invalid'

        def shutdown_release_gpu(self, instance_id, *, formal_48g=False):
            assert (instance_id, formal_48g) == ('async-gpu', True)
            state['release_calls'].append(instance_id)
            self.instance['status'] = 'shutdown'
            return {'success': True}

    provider = Provider()
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: provider)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: provider)
    prompts = []

    class ComfyFixture:
        def __init__(self, endpoint, contract):
            pass

        def prepare(self, task, images):
            return 'graph'

        def submit(self, graph):
            prompts.append(graph)
            return 'prompt-async'

        def result(self, receipt):
            return 'mp4-async'

        def download(self, descriptor, output):
            output.write_bytes(descriptor.encode())

    def writeback(project_id, task_id, *, h3_execute, h3_dimensions, **kwargs):
        task = next(item for item in s.pipeline.get_script.return_value.video_tasks if item.id == task_id)
        output = tmp_path / f'{task_id}.mp4'
        h3_execute(task, output)
        assert output.read_bytes() == b'mp4-async'
        task.status = 'completed'
        task.video_url = output.name

    monkeypatch.setattr(scheduler, 'ComfyH3Client', ComfyFixture)
    s.pipeline.process_video_task.side_effect = writeback
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal-async.sqlite3')
    client = TestClient(s.app)
    headers = {'Authorization': 'Bearer actor'}
    payload = dict(
        client_request_id='async-first', formal_mode='personal', auto_provision=True,
        auto_shutdown=True, model='xiangongyun-h3-r2v',
        items=[dict(frame_id='f', duration=15, resolution='768p', generation_mode='r2v')],
    )

    response = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json=payload)
    assert response.status_code == 200, response.text
    assert state['deploy_calls'] == [provider.instance['name']]
    batch_id = response.json()['batch_id']
    row = s.app.state.h3_queue.get(batch_id)
    assert row['requested_instance'] == 'async-gpu'
    assert row['phase'] == 'queued'

    resolve = lambda _: ('fixture', s.env.copy())
    s.app.state.h3_queue.tick(s.pipeline, resolve)
    waiting = s.app.state.h3_queue.get(batch_id)
    assert waiting['phase'] == 'queued' and waiting['status'] == 'queued'
    assert waiting['current_step'] == '等待 H3 实例启动完成'
    assert state['boot_calls'] == []
    assert prompts == []

    provider.instance.update(status='running')
    s.app.state.h3_queue.tick(s.pipeline, resolve)
    assert state['boot_calls'] == []
    assert prompts == ['graph']
    assert s.app.state.h3_queue.get(batch_id)['reuse_warm'] is True
    s.app.state.h3_queue.tick(s.pipeline, resolve)
    assert s.app.state.h3_queue.get(batch_id)['release_status'] == 'released'
    assert state['release_calls'] == ['async-gpu']
    assert s.pipeline.get_script.return_value.video_tasks[0].status == 'completed'


def test_personal_formal_auto_provision_uncertain_never_replays_create(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    calls = []

    class Provider:
        formal_datacenter_id = staticmethod(XiangongyunClient.formal_datacenter_id)
        formal_48g_preflight = XiangongyunClient.formal_48g_preflight
        formal_48g_stock_blocker = XiangongyunClient.formal_48g_stock_blocker
        formal_48g_stocked_datacenters = XiangongyunClient.formal_48g_stocked_datacenters
        is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
        is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance

        def list_instances(self):
            return []

        def list_gpus(self):
            return [dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', gpu_memory=48, price_per_hour=3.29,
                         data_centers=[dict(data_center_id=1, name='浙江一区', available=1)])]

        def get_balance(self):
            return 10.0

        def get_image_price_per_hour(self, image_id):
            return 0.4

        def formal_48g_provision_offer(self, datacenters):
            return dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', data_center_id=1,
                        data_center_name='浙江一区', price_per_hour=3.29)

        def deploy_instance(self, **kwargs):
            calls.append(kwargs)
            raise manager.H3ProvisionUncertain('timeout')

    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: Provider())
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal-uncertain.sqlite3')
    client = TestClient(s.app)
    headers = {'Authorization': 'Bearer actor'}
    payload = dict(
        client_request_id='uncertain-create', formal_mode='personal', auto_provision=True,
        auto_shutdown=True, model='xiangongyun-h3-r2v',
        items=[dict(frame_id='f', duration=15, resolution='768p', generation_mode='r2v')],
    )
    first = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json=payload)
    assert first.status_code == 503
    assert '不会重复创建' in first.json()['detail']
    second = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json=payload)
    assert second.status_code == 503
    assert len(calls) == 1


def test_personal_formal_auto_provision_uncertain_reconciles_created_instance(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    state = {'instances': [], 'calls': 0}

    class Provider:
        formal_datacenter_id = staticmethod(XiangongyunClient.formal_datacenter_id)
        formal_48g_preflight = XiangongyunClient.formal_48g_preflight
        formal_48g_stock_blocker = XiangongyunClient.formal_48g_stock_blocker
        formal_48g_stocked_datacenters = XiangongyunClient.formal_48g_stocked_datacenters
        is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
        is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
        is_formal_48g_starting_instance = XiangongyunClient.is_formal_48g_starting_instance

        def list_instances(self):
            return [dict(item) for item in state['instances']]

        def get_instance(self, instance_id):
            return next((item for item in state['instances'] if item['id'] == instance_id), None)

        def list_gpus(self):
            return [dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', gpu_memory=48, price_per_hour=3.29,
                         data_centers=[dict(data_center_id=1, name='浙江一区', available=1)])]

        def get_balance(self):
            return 10.0

        def get_image_price_per_hour(self, image_id):
            return 0.4

        def formal_48g_provision_offer(self, datacenters):
            return dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', data_center_id=1,
                        data_center_name='浙江一区', price_per_hour=3.29)

        def deploy_instance(self, **kwargs):
            state['calls'] += 1
            state['instances'].append(dict(
                id='recovered-gpu', name=kwargs.get('name'), status='shutdown',
                gpu_model='RTX 4090 D 48G', gpu_used=1,
                data_center_id=kwargs.get('data_center_id', 1),
                image_id=kwargs.get('image_id'), price_per_hour=3.29))
            raise manager.H3ProvisionUncertain('response lost')

    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: Provider())
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal-recover.sqlite3')
    client = TestClient(s.app)
    headers = {'Authorization': 'Bearer actor'}
    payload = dict(
        client_request_id='recover-create', formal_mode='personal', auto_provision=True,
        auto_shutdown=True, model='xiangongyun-h3-r2v',
        items=[dict(frame_id='f', duration=15, resolution='768p', generation_mode='r2v')],
    )
    response = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json=payload)
    assert response.status_code == 200, response.text
    assert state['calls'] == 1
    row = s.app.state.h3_queue.get(response.json()['batch_id'])
    assert row['requested_instance'] == 'recovered-gpu'


@pytest.mark.parametrize('case,expected_reason', [
    ('balance', '仙宫云余额不足以覆盖 1 小时实例费用（GPU ¥3.29 + 镜像 ¥0.40 = ¥3.69/小时，当前 ¥1.00），请先充值'),
    ('stock', '开放机房暂无 RTX 4090 D 48G 库存，暂时无法自动创建实例'),
])
def test_personal_formal_auto_provision_reports_unavailable_offer(setup, monkeypatch, tmp_path, case, expected_reason):
    from src.models import xiangongyun_manager as manager

    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    provider = SimpleNamespace(
        list_instances=lambda: [],
        list_gpus=lambda: [],
        get_balance=lambda: 10.0 if case == 'stock' else 1.0,
        get_image_price_per_hour=lambda image_id: 0.4,
        formal_48g_provision_offer=lambda datacenters: (
            None if case == 'stock' else
            dict(gpu_model='NVIDIA GeForce RTX 4090 D 48G', data_center_id=1,
                 data_center_name='浙江一区', price_per_hour=3.29)),
    )
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: provider)
    s.app.state.h3_queue = H3Queue(tmp_path / f'personal-offer-{case}.sqlite3')
    client = TestClient(s.app)
    headers = {'Authorization': 'Bearer actor'}
    status = client.get('/projects/p/xiangongyun/status', headers=headers)
    assert status.status_code == 200, status.text
    capability = status.json()['capability']
    assert capability['personal_provisioning']['available'] is False
    assert capability['personal_provisioning']['reason'] == expected_reason
    assert capability['pilot_blocker'] == expected_reason
    response = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json=dict(
        client_request_id=f'blocked-{case}', formal_mode='personal', auto_provision=True,
        auto_shutdown=True, model='xiangongyun-h3-r2v',
        items=[dict(frame_id='f', duration=15, resolution='768p', generation_mode='r2v')]))
    assert response.status_code == 422
    assert response.json()['detail'] == expected_reason


def test_personal_formal_auto_provision_requires_idempotency_key(setup, tmp_path):
    s = setup
    s.env[PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'] = '1'
    s.app.state.h3_queue = H3Queue(tmp_path / 'personal-key.sqlite3')
    client = TestClient(s.app)
    response = client.post('/projects/p/xiangongyun/batch_generate',
                           headers={'Authorization': 'Bearer actor'}, json=dict(
        formal_mode='personal', auto_provision=True, auto_shutdown=True,
        model='xiangongyun-h3-r2v',
        items=[dict(frame_id='f', duration=15, resolution='768p', generation_mode='r2v')]))
    assert response.status_code == 422
    assert '幂等键' in response.json()['detail']


def test_formal_48g_instance_pool_configuration():
    from src.models.xiangongyun_comfyui import (
        formal_48g_concurrency_limit, formal_48g_instance, formal_48g_instances,
        personal_formal_48g_instance_allowed,
    )
    from src.models.xiangongyun_manager import XiangongyunManagerError

    prefix = PREFIX + 'FORMAL_48G_'
    env = {prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor', prefix + 'PROJECT': 'p',
           prefix + 'INSTANCE': 'gpu-1'}
    assert formal_48g_instances(env, 'actor', 'p') == ('gpu-1',)
    assert formal_48g_instance(env, 'actor', 'p') == 'gpu-1'
    assert formal_48g_instances(env, 'actor', 'other') is None
    assert formal_48g_concurrency_limit(env, instances=('gpu-1',)) == 1
    assert formal_48g_concurrency_limit(env, personal=True) == 1
    pool = ('gpu-1', 'gpu-2', 'gpu-3', 'gpu-4', 'gpu-5')
    env[prefix + 'INSTANCES'] = ','.join(pool)
    assert formal_48g_instances(env, 'actor', 'p') == pool
    assert formal_48g_concurrency_limit(env, instances=pool) == 5
    env[prefix + 'PROJECTS'] = 'p,p2'
    from src.models.xiangongyun_comfyui import formal_48g_scope, personal_formal_48g_scope
    assert formal_48g_scope(env, 'p') and formal_48g_scope(env, 'p2') and not formal_48g_scope(env, 'other')
    assert not personal_formal_48g_scope(env, 'p2') and personal_formal_48g_scope(env, 'other')
    env.pop(prefix + 'PROJECTS')
    env[prefix + 'MAX_CONCURRENCY'] = '3'
    assert formal_48g_concurrency_limit(env, instances=pool) == 3
    assert formal_48g_concurrency_limit(env, personal=True) == 3
    assert personal_formal_48g_instance_allowed(env, 'gpu-3') is False
    env[prefix + 'MAX_CONCURRENCY'] = '6'
    with pytest.raises(XiangongyunManagerError, match='并发数'):
        formal_48g_concurrency_limit(env, instances=pool)
    env[prefix + 'MAX_CONCURRENCY'] = '2'
    env[prefix + 'INSTANCES'] = 'gpu-1,gpu-1'
    with pytest.raises(XiangongyunManagerError, match='实例池'):
        formal_48g_instances(env, 'actor', 'p')
    env[prefix + 'INSTANCES'] = ','.join(f'gpu-{i}' for i in range(1, 7))
    with pytest.raises(XiangongyunManagerError, match='实例池'):
        formal_48g_instances(env, 'actor', 'p')


def test_personal_formal_48g_runs_five_batches_concurrently(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager

    s = setup
    flag = PREFIX + 'FORMAL_48G_PERSONAL_ENABLED'
    limit_key = PREFIX + 'FORMAL_48G_MAX_CONCURRENCY'
    s.env[flag] = '1'
    s.env[limit_key] = '5'
    projects = {
        f'p{i}': Script.model_construct(
            id=f'p{i}', owner_user_id=f'u{i}', video_tasks=[],
            frames=[StoryboardFrame(id='f', scene_id='', video_prompt='Train', rendered_image_url='ref.png')])
        for i in range(1, 7)
    }
    s.pipeline.get_script.side_effect = s.pipeline.read_committed_script.side_effect = projects.get
    s.pipeline.commit_h3_batch_members.side_effect = (
        lambda pid, _revision, tasks: projects[pid].video_tasks.extend(tasks))
    platform = s.app.state.platform_service
    platform.authenticate = lambda token: {'id': token, 'role': 'creator'}
    credentials = {f'u{i}': f'cred-{i}' for i in range(1, 7)}
    platform.resolve_xiangongyun_token = lambda actor: credentials.get(actor['id'])
    platform.is_project_bound = lambda **scope: False
    _, contract = batch_contract(s.env, selected='comfyui')
    instances = {
        f'gpu-{i}': dict(id=f'gpu-{i}', name=f'GPU {i}', image_id=contract.image_id, status='shutdown',
                         gpu_model='RTX 4090 D', gpu_used=1, data_center_id=1)
        for i in range(1, 7)
    }
    boots = []

    class Provider(XiangongyunClient):
        def __init__(self, instance_id):
            self.instance = instances[instance_id]

        def list_instances(self):
            return [self.instance]

        def list_gpus(self):
            return [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48,
                         data_centers=[dict(data_center_id=1, name='浙江一区', available=5)])]

        get_balance = s.forbidden

        def boot_instance(self, instance_id, *, formal_48g):
            assert (instance_id, formal_48g) == (self.instance['id'], True)
            boots.append(instance_id)
            self.instance.update(status='running', gpu_model='RTX 4090 D 48G')

        def wait_until_ready(self, *args, **kwargs):
            pytest.fail('concurrent formal dispatch must not block on wait_until_ready')

        def shutdown_release_gpu(self, instance_id, *, formal_48g):
            assert (instance_id, formal_48g) == (self.instance['id'], True)
            self.instance['status'] = 'shutdown_backing_up'
            return {'success': True}

    providers = {credentials[f'u{i}']: Provider(f'gpu-{i}') for i in range(1, 6)}
    provider_for = lambda token, **_: providers[token]
    monkeypatch.setattr(manager, 'XiangongyunClient', provider_for)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', provider_for)
    prompts = []

    class Comfy:
        def __init__(self, endpoint):
            self.endpoint = endpoint

        def ready(self):
            return True

        def prepare(self, task, images):
            assert (task.duration, task.resolution, images) == (15, '768p', [('ref.png', b'fixture')])
            return f'graph-{task.id}'

        def submit(self, graph):
            assert graph.startswith('graph-')
            prompts.append(self.endpoint)
            return f'prompt-{len(prompts)}'

        def result(self, receipt):
            raise scheduler.ComfyPending()

        def download(self, descriptor, output):
            pytest.fail('pending concurrent result must not download')

    monkeypatch.setattr(scheduler, 'ComfyH3Client', lambda endpoint, contract: Comfy(endpoint))

    def process(pid, tid, *, h3_execute, **kwargs):
        task = next(item for item in projects[pid].video_tasks if item.id == tid)
        task.status = 'processing'
        h3_execute(task, tmp_path / f'{tid}.mp4')

    s.pipeline.process_video_task.side_effect = process
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'concurrent.sqlite3')
    client = TestClient(s.app)

    def submit(i):
        return client.post(
            f'/projects/p{i}/xiangongyun/batch_generate',
            headers={'Authorization': f'Bearer u{i}'},
            json={'client_request_id': f'batch-{i}', 'formal_mode': 'personal', 'instance_id': f'gpu-{i}',
                  'auto_shutdown': True,
                  'items': [dict(frame_id='f', duration=15, resolution='768p')]})

    batches = []
    for i in range(1, 6):
        response = submit(i)
        assert response.status_code == 200, response.text
        batches.append(response.json()['batch_id'])
    assert submit(6).status_code == 409
    for i, batch_id in enumerate(batches, 1):
        row = queue.get(batch_id)
        assert (row['requested_instance'], row['formal_concurrent'], row['formal_concurrency_limit']) == (
            f'gpu-{i}', True, 5)
    status = client.get('/projects/p1/xiangongyun/status', headers={'Authorization': 'Bearer u1'}).json()
    assert status['capability']['concurrency_limit'] == 5
    assert status['capability']['reservation_blocked'] is True
    assert status['capability']['admission_open'] is False

    resolve = lambda row: (credentials[row['actor']], s.env.copy())
    queue.tick(s.pipeline, resolve)
    assert sorted(boots) == [f'gpu-{i}' for i in range(1, 6)]
    assert all(queue.get(batch_id)['phase'] == 'checking' for batch_id in batches)
    queue.tick(s.pipeline, resolve)
    assert len(prompts) == 5 and len(set(prompts)) == 5
    for batch_id in batches:
        row = queue.get(batch_id)
        assert row['phase'] == 'comfy_reading' and row['prompt_id']


def test_fixed_formal_48g_pool_assigns_five_instances_and_boots_in_parallel(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECTS': ','.join(f'p{i}' for i in range(1, 7)),
                  prefix + 'INSTANCES': ','.join(f'gpu-{i}' for i in range(1, 6))})
    projects = {
        f'p{i}': Script.model_construct(
            id=f'p{i}', owner_user_id='actor', video_tasks=[],
            frames=[StoryboardFrame(id='f', scene_id='', video_prompt='Train', rendered_image_url='ref.png')])
        for i in range(1, 7)
    }
    s.pipeline.get_script.side_effect = s.pipeline.read_committed_script.side_effect = projects.get
    s.pipeline.commit_h3_batch_members.side_effect = (
        lambda pid, _revision, tasks: projects[pid].video_tasks.extend(tasks))
    platform = s.app.state.platform_service
    platform.authenticate = lambda token: {'id': token, 'role': 'creator'}
    platform.resolve_xiangongyun_token = lambda actor: 'credential'
    platform.is_project_bound = lambda **scope: False
    _, contract = batch_contract(s.env, selected='comfyui')
    instances = {
        f'gpu-{i}': dict(id=f'gpu-{i}', name=f'GPU {i}', image_id=contract.image_id, status='shutdown',
                         gpu_model='RTX 4090 D', gpu_used=1, data_center_id=1)
        for i in range(1, 6)
    }
    boots = []

    class Provider(XiangongyunClient):
        def __init__(self):
            pass

        def list_instances(self):
            return list(instances.values())

        def list_gpus(self):
            return [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48,
                         data_centers=[dict(data_center_id=1, name='浙江一区', available=5)])]

        get_balance = s.forbidden

        def boot_instance(self, instance_id, *, formal_48g):
            assert formal_48g
            boots.append(instance_id)
            instances[instance_id].update(status='running', gpu_model='RTX 4090 D 48G')

        def wait_until_ready(self, *args, **kwargs):
            pytest.fail('concurrent formal dispatch must not block on wait_until_ready')

        def shutdown_release_gpu(self, instance_id, *, formal_48g):
            instances[instance_id]['status'] = 'shutdown_backing_up'
            return {'success': True}

    provider = Provider()
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: provider)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: provider)
    prompts = []

    class Comfy:
        def __init__(self, endpoint):
            self.endpoint = endpoint

        def ready(self):
            return True

        def prepare(self, task, images):
            return f'graph-{task.id}'

        def submit(self, graph):
            prompts.append(self.endpoint)
            return f'prompt-{len(prompts)}'

        def result(self, receipt):
            raise scheduler.ComfyPending()

        def download(self, descriptor, output):
            pytest.fail('pending concurrent result must not download')

    monkeypatch.setattr(scheduler, 'ComfyH3Client', lambda endpoint, contract: Comfy(endpoint))
    s.pipeline.process_video_task.side_effect = lambda pid, tid, *, h3_execute, **kw: h3_execute(
        next(item for item in projects[pid].video_tasks if item.id == tid), tmp_path / f'{tid}.mp4')
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'fixed-pool.sqlite3')
    client = TestClient(s.app)
    batches = []
    for i in range(1, 6):
        response = client.post(
            f'/projects/p{i}/xiangongyun/batch_generate',
            headers={'Authorization': 'Bearer actor'},
            json={'client_request_id': f'batch-{i}', 'auto_shutdown': True,
                  'items': [dict(frame_id='f', duration=15, resolution='768p')]})
        assert response.status_code == 200, response.text
        batches.append(response.json()['batch_id'])
    assert sorted(queue.get(batch_id)['requested_instance'] for batch_id in batches) == [
        f'gpu-{i}' for i in range(1, 6)]
    response = client.post(
        '/projects/p6/xiangongyun/batch_generate', headers={'Authorization': 'Bearer actor'},
        json={'client_request_id': 'batch-6', 'auto_shutdown': True,
              'items': [dict(frame_id='f', duration=15, resolution='768p')]})
    assert response.status_code == 409
    status = client.get('/projects/p1/xiangongyun/status', headers={'Authorization': 'Bearer actor'}).json()
    assert status['capability']['concurrency_limit'] == 5
    assert status['capability']['reservation_blocked'] is True
    resolve = lambda row: ('credential', s.env.copy())
    queue.tick(s.pipeline, resolve)
    assert sorted(boots) == [f'gpu-{i}' for i in range(1, 6)]
    assert all(queue.get(batch_id)['phase'] == 'checking' for batch_id in batches)
    queue.tick(s.pipeline, resolve)
    assert len(prompts) == 5 and len(set(prompts)) == 5
    assert all(queue.get(batch_id)['phase'] == 'comfy_reading' for batch_id in batches)


def test_same_project_formal_48g_runs_concurrent_batches_and_rejects_overlap(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    pool = [f'gpu-{i}' for i in range(1, 6)]
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECT': 'p', prefix + 'INSTANCES': ','.join(pool)})
    project = Script.model_construct(
        id='p', owner_user_id='actor', video_tasks=[],
        frames=[StoryboardFrame(id=f'f{i}', scene_id='', video_prompt='Train',
                                rendered_image_url='ref.png') for i in range(1, 7)])
    s.pipeline.get_script.return_value = s.pipeline.read_committed_script.return_value = project
    s.pipeline.commit_h3_batch_members.side_effect = (
        lambda pid, _revision, tasks: project.video_tasks.extend(tasks))
    platform = s.app.state.platform_service
    platform.is_project_bound = lambda **scope: False
    _, contract = batch_contract(s.env, selected='comfyui')
    instances = {
        f'gpu-{i}': dict(id=f'gpu-{i}', name=f'GPU {i}', image_id=contract.image_id, status='shutdown',
                         gpu_model='RTX 4090 D', gpu_used=1, data_center_id=1)
        for i in range(1, 6)
    }

    class Provider(XiangongyunClient):
        def __init__(self):
            pass

        def list_instances(self):
            return list(instances.values())

        def list_gpus(self):
            return [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48,
                         data_centers=[dict(data_center_id=1, name='浙江一区', available=5)])]

        get_balance = s.forbidden

        def boot_instance(self, *args, **kwargs):
            pytest.fail('admission test must not boot an instance')

    provider = Provider()
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: provider)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: provider)
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'same-project.sqlite3')
    client = TestClient(s.app)
    base = '/projects/p/xiangongyun'
    headers = {'Authorization': 'Bearer actor'}

    def submit(frame, key):
        return client.post(base + '/batch_generate', headers=headers, json={
            'client_request_id': key, 'auto_shutdown': True,
            'items': [dict(frame_id=frame, duration=15, resolution='768p')]})

    first = submit('f1', 'same-1')
    assert first.status_code == 200, first.text
    overlap = submit('f1', 'same-overlap')
    assert overlap.status_code == 409 and '分镜' in overlap.json()['detail'], overlap.text
    status = client.get(base + '/status', headers=headers).json()
    assert status['capability']['concurrency_limit'] == 5
    assert status['capability']['admission_open'] is True, status['capability']
    assert status['capability']['reservation_blocked'] is False
    assert [batch['frame_ids'] for batch in status['active_batches']] == [['f1']]
    assert status['active_batch']['batch_id'] == first.json()['batch_id']

    batches = [first.json()['batch_id']]
    for i in range(2, 6):
        response = submit(f'f{i}', f'same-{i}')
        assert response.status_code == 200, response.text
        batches.append(response.json()['batch_id'])
    assert sorted(queue.get(batch_id)['requested_instance'] for batch_id in batches) == sorted(pool)
    assert all(queue.get(batch_id)['formal_concurrent'] is True for batch_id in batches)
    full = submit('f6', 'same-6')
    assert full.status_code == 409 and '并发' in full.json()['detail'], full.text
    assert s.pipeline.commit_h3_batch_members.call_count == 5

    status = client.get(base + '/status', headers=headers).json()
    assert status['capability']['concurrency_limit'] == 5
    assert status['capability']['reservation_blocked'] is True
    assert status['capability']['admission_open'] is False
    assert len(status['active_batches']) == 5
    assert {batch['batch_id'] for batch in status['active_batches']} == set(batches)
    assert status['active_batch']['batch_id'] == batches[-1]


def test_formal_batch_preview_reports_plan_and_never_commits(setup):
    """Task 01/02: read-only preview validates durations and saved references."""
    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECT': 'p', prefix + 'INSTANCES': 'gpu-1,gpu-2'})
    project = Script.model_construct(
        id='p', owner_user_id='actor', characters=[], scenes=[], props=[], video_tasks=[],
        frames=[
            StoryboardFrame(id='f1', scene_id='', video_prompt='Train one', rendered_image_url='ref.png', duration=5),
            StoryboardFrame(id='f2', scene_id='', video_prompt='Train two', rendered_image_url='ref.png', duration=15),
            StoryboardFrame(id='f3', scene_id='', video_prompt='Train three', duration=5),
        ])
    s.pipeline.get_script.return_value = s.pipeline.read_committed_script.return_value = project
    client = TestClient(s.app)
    url = '/projects/p/xiangongyun/batch_preview'
    headers = {'Authorization': 'Bearer actor'}

    ready = client.post(url, headers=headers, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True,
        'items': [
            dict(frame_id='f1', duration=5, resolution='768p', generation_mode='r2v'),
            dict(frame_id='f2', duration=15, resolution='768p', generation_mode='r2v'),
        ],
    })
    assert ready.status_code == 200, ready.text
    data = ready.json()
    assert data['can_submit'] is True
    assert data['selected_duration_sec'] == 20
    assert data['all_shots_duration_sec'] == 25
    assert data['billing']['platform_credits'] is None
    assert data['billing']['gpu_billing'] == 'separate'
    assert [row['reference_urls'] for row in data['items']] == [['ref.png'], ['ref.png']]
    assert [row['status'] for row in data['items']] == ['ready', 'ready']
    s.pipeline.commit_h3_batch_members.assert_not_called()

    invalid = client.post(url, headers=headers, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True,
        'items': [
            dict(frame_id='f1', duration=10, resolution='1080p', generation_mode='r2v'),
            dict(frame_id='f2', duration=5, resolution='768p', generation_mode='r2v'),
            dict(frame_id='f2', duration=5, resolution='768p', generation_mode='r2v'),
            dict(frame_id='f3', duration=5, resolution='768p', generation_mode='r2v'),
        ],
    })
    assert invalid.status_code == 200, invalid.text
    body = invalid.json()
    assert body['can_submit'] is False
    codes = [reason['code'] for row in body['items'] for reason in row['reasons']]
    assert 'invalid_duration' in codes
    assert 'invalid_resolution' in codes
    assert 'duplicate_frame' in codes
    assert 'reference_required' in codes
    assert any(reason['code'] == 'too_many_items' for reason in body['blocking_reasons']) is False
    s.pipeline.commit_h3_batch_members.assert_not_called()


def test_formal_batch_preview_reports_overlapping_in_flight_shot(setup, tmp_path):
    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECT': 'p', prefix + 'INSTANCES': 'gpu-1,gpu-2'})
    project = Script.model_construct(
        id='p', owner_user_id='actor', characters=[], scenes=[], props=[], video_tasks=[],
        frames=[
            StoryboardFrame(id='f1', scene_id='', video_prompt='One', rendered_image_url='ref.png', duration=5),
            StoryboardFrame(id='f2', scene_id='', video_prompt='Two', rendered_image_url='ref.png', duration=5),
        ])
    s.pipeline.get_script.return_value = s.pipeline.read_committed_script.return_value = project
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'formal-preview.sqlite3')
    with queue.db() as db:
        queue.put(db, {
            'batch_id': 'running-batch', 'project_id': 'p', 'actor': 'actor', 'key': 'k',
            'phase': 'running', 'status': 'running', 'frame_ids': ['f1'], 'requested_instance': 'gpu-1',
            'formal_48g': True, 'release_status': 'pending', 'task_ids': ['t1'],
            'total_count': 1, 'completed_count': 0, 'current_step': '推理中',
        })
    client = TestClient(s.app)
    response = client.post('/projects/p/xiangongyun/batch_preview', headers={'Authorization': 'Bearer actor'}, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True,
        'items': [
            dict(frame_id='f1', duration=5, resolution='768p', generation_mode='r2v'),
            dict(frame_id='f2', duration=5, resolution='768p', generation_mode='r2v'),
        ],
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['can_submit'] is False
    assert [row['status'] for row in body['items']] == ['blocked', 'ready']
    assert body['items'][0]['reasons'][0]['code'] == 'frame_in_flight'
    assert s.pipeline.commit_h3_batch_members.assert_not_called() is None


def test_formal_batch_preview_reuses_matching_results_and_marks_local_retake(setup):
    """Task 04: reuse matches completed inputs; explicit retake keeps old candidates."""
    from src.apps.comic_gen.models import VideoTask

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECT': 'p', prefix + 'INSTANCES': 'gpu-1,gpu-2'})
    done_one = VideoTask(
        id='done-1', project_id='p', frame_id='f1', image_url='', prompt='Train one',
        status='completed', video_url='video/done-1.mp4', duration=5, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
        reference_media_digests=[reference_digest(b'fixture')],
    )
    done_three = VideoTask(
        id='done-3', project_id='p', frame_id='f3', image_url='', prompt='Train three',
        status='completed', video_url='video/done-3.mp4', duration=5, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
        reference_media_digests=[reference_digest(b'fixture')],
    )
    stale = VideoTask(
        id='stale-2', project_id='p', frame_id='f2', image_url='', prompt='Old prompt',
        status='completed', video_url='video/stale-2.mp4', duration=5, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
        reference_media_digests=[reference_digest(b'fixture')],
    )
    project = Script.model_construct(
        id='p', owner_user_id='actor', characters=[], scenes=[], props=[],
        video_tasks=[done_one, stale, done_three],
        frames=[
            StoryboardFrame(id='f1', scene_id='', video_prompt='Train one', rendered_image_url='ref.png',
                            duration=5, selected_video_id='done-1'),
            StoryboardFrame(id='f2', scene_id='', video_prompt='Train two', rendered_image_url='ref.png',
                            duration=5, selected_video_id='stale-2'),
            StoryboardFrame(id='f3', scene_id='', video_prompt='Train three', rendered_image_url='ref.png',
                            duration=5, selected_video_id='done-3'),
        ])
    s.pipeline.get_script.return_value = s.pipeline.read_committed_script.return_value = project
    client = TestClient(s.app)
    url = '/projects/p/xiangongyun/batch_preview'
    headers = {'Authorization': 'Bearer actor'}
    items = [dict(frame_id=fid, duration=5, resolution='768p', generation_mode='r2v')
             for fid in ('f1', 'f2', 'f3')]

    preview = client.post(url, headers=headers, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True, 'items': items,
    })
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body['can_submit'] is True
    assert (body['selected_generate_count'], body['selected_reuse_count']) == (1, 2)
    rows = {row['frame_id']: row for row in body['items']}
    assert rows['f1']['status'] == 'reused' and rows['f1']['reuse_task_id'] == 'done-1'
    assert rows['f1']['reuse_video_url'] == 'video/done-1.mp4' and rows['f1']['will_generate'] is False
    assert rows['f3']['status'] == 'reused' and rows['f3']['reuse_task_id'] == 'done-3'
    assert rows['f2']['status'] == 'ready' and rows['f2']['reusable'] is False
    assert rows['f2']['will_generate'] is True

    retake = client.post(url, headers=headers, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True, 'items': items,
        'regenerate_frame_ids': ['f1'],
    })
    assert retake.status_code == 200, retake.text
    retake_body = retake.json()
    assert retake_body['can_submit'] is True
    assert (retake_body['selected_generate_count'], retake_body['selected_reuse_count']) == (2, 1)
    retake_rows = {row['frame_id']: row for row in retake_body['items']}
    assert retake_rows['f1']['regenerate'] is True and retake_rows['f1']['will_generate'] is True
    assert retake_rows['f1']['reuse_task_id'] == 'done-1'
    assert retake_rows['f2']['will_generate'] is True and retake_rows['f3']['will_generate'] is False

    all_reused = client.post(url, headers=headers, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True,
        'items': [items[0], items[2]],
    })
    assert all_reused.status_code == 200, all_reused.text
    all_reused_body = all_reused.json()
    assert all_reused_body['can_submit'] is False
    assert all_reused_body['selected_generate_count'] == 0
    assert any(reason['code'] == 'all_items_reused' for reason in all_reused_body['blocking_reasons'])
    assert s.pipeline.commit_h3_batch_members.assert_not_called() is None

    unchanged = VideoTask(
        id='done-1', project_id='p', frame_id='f1', image_url='', prompt='Train one',
        status='completed', video_url='video/done-1.mp4', duration=15, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
        reference_media_digests=[reference_digest(b'fixture')],
    )
    project.video_tasks[0] = unchanged
    duration_change = client.post(url, headers=headers, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True,
        'items': [dict(frame_id='f1', duration=15, resolution='768p', generation_mode='r2v')],
    })
    assert duration_change.status_code == 200, duration_change.text
    assert duration_change.json()['items'][0]['reusable'] is True
    project.video_tasks[0].duration = 5
    changed = client.post(url, headers=headers, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True,
        'items': [dict(frame_id='f1', duration=5, resolution='768p', generation_mode='r2v')],
        'regenerate_frame_ids': ['f1'],
    })
    assert changed.status_code == 200, changed.text
    assert changed.json()['items'][0]['reusable'] is True and changed.json()['items'][0]['regenerate'] is True


def test_formal_batch_preview_requires_media_digest_evidence_for_reuse(setup):
    from src.apps.comic_gen.models import VideoTask

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECT': 'p', prefix + 'INSTANCES': 'gpu-1'})
    old_without_digest = VideoTask(
        id='old-no-digest', project_id='p', frame_id='f1', image_url='', prompt='Train one',
        status='completed', video_url='video/old-1.mp4', duration=5, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
    )
    changed_media = VideoTask(
        id='changed-media', project_id='p', frame_id='f2', image_url='', prompt='Train two',
        status='completed', video_url='video/changed-2.mp4', duration=5, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
        reference_media_digests=[reference_digest(b'different-reference-bytes')],
    )
    project = Script.model_construct(
        id='p', owner_user_id='actor', characters=[], scenes=[], props=[],
        video_tasks=[old_without_digest, changed_media],
        frames=[
            StoryboardFrame(id='f1', scene_id='', video_prompt='Train one', rendered_image_url='ref.png',
                            duration=5, selected_video_id='old-no-digest'),
            StoryboardFrame(id='f2', scene_id='', video_prompt='Train two', rendered_image_url='ref.png',
                            duration=5, selected_video_id='changed-media'),
        ])
    s.pipeline.get_script.return_value = s.pipeline.read_committed_script.return_value = project
    client = TestClient(s.app)
    response = client.post('/projects/p/xiangongyun/batch_preview', headers={'Authorization': 'Bearer actor'}, json={
        'model': 'xiangongyun-h3-r2v', 'auto_shutdown': True,
        'items': [dict(frame_id='f1', duration=5, resolution='768p', generation_mode='r2v'),
                  dict(frame_id='f2', duration=5, resolution='768p', generation_mode='r2v')],
    })
    assert response.status_code == 200, response.text
    body = response.json()
    rows = {row['frame_id']: row for row in body['items']}
    assert body['can_submit'] is True
    assert rows['f1']['reusable'] is False and rows['f1']['will_generate'] is True
    assert rows['f1']['reuse_evidence'] == 'missing'
    assert rows['f1']['reuse_candidate_task_id'] == 'old-no-digest'
    assert rows['f1']['reuse_candidate_video_url'] == 'video/old-1.mp4'
    assert any(item['code'] == 'reuse_evidence_missing' for item in rows['f1']['warnings'])
    assert rows['f1']['status'] == 'ready'
    assert rows['f2']['reusable'] is False and rows['f2']['reuse_evidence'] == 'none'
    assert rows['f2']['reuse_candidate_task_id'] is None


def test_retaking_one_shot_preserves_other_selected_videos_and_old_candidates(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen.models import VideoTask
    from src.models import xiangongyun_manager as manager

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECT': 'p', prefix + 'INSTANCE': 'gpu-1'})
    s.provider.get_balance = s.forbidden
    s.provider.list_gpus = lambda: [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48, data_centers=[s.center])]
    s.provider.formal_48g_preflight = (
        lambda instance, **kwargs: XiangongyunClient.formal_48g_preflight(s.provider, instance, **kwargs)
    )
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.formal_48g_stocked_datacenters = lambda: XiangongyunClient.formal_48g_stocked_datacenters(s.provider)
    s.provider.formal_48g_stock_blocker = lambda **kwargs: XiangongyunClient.formal_48g_stock_blocker(s.provider, **kwargs)
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    done_one = VideoTask(
        id='done-1', project_id='p', frame_id='f1', image_url='', prompt='Train one',
        status='completed', video_url='video/done-1.mp4', duration=5, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
        reference_media_digests=[reference_digest(b'fixture')],
    )
    done_three = VideoTask(
        id='done-3', project_id='p', frame_id='f3', image_url='', prompt='Train three',
        status='completed', video_url='video/done-3.mp4', duration=5, resolution='768p',
        model='xiangongyun-h3-r2v', generation_mode='r2v', reference_image_urls=['ref.png'],
        reference_media_digests=[reference_digest(b'fixture')],
    )
    project = Script.model_construct(
        id='p', owner_user_id='actor', characters=[], scenes=[], props=[],
        video_tasks=[done_one, done_three],
        frames=[
            StoryboardFrame(id='f1', scene_id='', video_prompt='Train one', rendered_image_url='ref.png',
                            duration=5, selected_video_id='done-1'),
            StoryboardFrame(id='f2', scene_id='', video_prompt='Train two', rendered_image_url='ref.png',
                            duration=5, selected_video_id='old-2'),
            StoryboardFrame(id='f3', scene_id='', video_prompt='Train three', rendered_image_url='ref.png',
                            duration=5, selected_video_id='done-3'),
        ])
    s.pipeline.get_script.return_value = s.pipeline.read_committed_script.return_value = project
    s.pipeline.commit_h3_batch_members.side_effect = lambda pid, _revision, tasks: project.video_tasks.extend(tasks)
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'retake.sqlite3')
    client = TestClient(s.app)
    response = client.post('/projects/p/xiangongyun/batch_generate', headers={'Authorization': 'Bearer actor'}, json={
        'client_request_id': 'retake-2', 'auto_shutdown': True,
        'items': [dict(frame_id='f2', duration=5, resolution='768p')],
    })
    assert response.status_code == 200, response.text
    batch = response.json()['batch_id']
    assert queue.get(batch)['total_count'] == 1
    assert len(queue.get(batch)['task_ids']) == 1
    assert len(project.video_tasks) == 3
    created = next(task for task in project.video_tasks if task.id == queue.get(batch)['task_ids'][0])
    assert created.frame_id == 'f2' and created.reference_media_digests == [reference_digest(b'fixture')]
    assert {frame.id: frame.selected_video_id for frame in project.frames} == {
        'f1': 'done-1', 'f2': 'old-2', 'f3': 'done-3'}
    assert {task.id for task in project.video_tasks[:2]} == {'done-1', 'done-3'}


def test_project_task_center_restores_batches_and_separates_generation_release(setup, monkeypatch, tmp_path):
    from src.models import xiangongyun_manager as manager

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + 'ENABLED': '1', prefix + 'ACTOR': 'actor',
                  prefix + 'PROJECT': 'p', prefix + 'INSTANCE': 'gpu-1'})
    s.provider.get_balance = s.forbidden
    s.provider.list_gpus = lambda: [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48, data_centers=[s.center])]
    s.provider.formal_48g_preflight = (
        lambda instance, **kwargs: XiangongyunClient.formal_48g_preflight(s.provider, instance, **kwargs)
    )
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.formal_48g_stocked_datacenters = lambda: XiangongyunClient.formal_48g_stocked_datacenters(s.provider)
    s.provider.formal_48g_stock_blocker = lambda **kwargs: XiangongyunClient.formal_48g_stock_blocker(s.provider, **kwargs)
    s.instance.pop('price_per_hour', None)
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    platform = s.app.state.platform_service
    platform.is_project_bound = lambda **scope: scope['user_id'] == 'creator' and scope['project_id'] == 'p'
    s.pipeline.asset_image_service.list_request_tasks.return_value = []
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'task-center.sqlite3')
    client = TestClient(s.app)
    headers = {'Authorization': 'Bearer actor'}
    submitted = client.post('/projects/p/xiangongyun/batch_generate', headers=headers, json={
        'client_request_id': 'task-center-1', 'auto_shutdown': True,
        'items': [dict(frame_id='f', duration=15, resolution='768p')]})
    assert submitted.status_code == 200, submitted.text
    batch_id = submitted.json()['batch_id']

    def task_center(actor='actor'):
        response = client.get('/projects/p/task_center', headers={'Authorization': f'Bearer {actor}'})
        assert response.status_code == 200, response.text
        return response.json()

    first = task_center()
    assert first['schema_version'] == 1 and first['project_id'] == 'p'
    assert first['image_requests'] == []
    batch = next(item for item in first['h3_batches'] if item['batch_id'] == batch_id)
    assert batch['client_request_id'] == 'task-center-1'
    assert batch['generation_state'] == 'queued'
    assert batch['generation_completed'] is False and batch['release_settled'] is False
    assert batch['in_flight'] is True and batch['listed_in_active'] is True
    assert isinstance(batch['stage_timings']['queued_at'], float)
    for key in ('started_at', 'inference_at', 'validated_at', 'release_started_at', 'released_at'):
        assert batch['stage_timings'][key] is None
    assert [item['batch_id'] for item in first['active_batches']] == [batch_id]

    # A restarted queue object still exposes the durable row without replaying work.
    s.app.state.h3_queue = H3Queue(queue.path)
    restored = task_center()
    assert [item['batch_id'] for item in restored['h3_batches']] == [batch_id]

    # Another account bound to the same project sees neither row.
    other = task_center('creator')
    assert other['h3_batches'] == [] and other['active_batches'] == []
    assert other['image_requests'] == []

    row = s.app.state.h3_queue.get(batch_id)
    s.app.state.h3_queue.update(row, phase='observing_release', status='completed', release_status='release_pending',
                                completed_count=1, timings={
                                    **row['timings'], 'booting': 100.0, 'comfy_submitting': 200.0,
                                    'result_validated': 300.0, 'release_started': 400.0,
                                })
    unreleased = next(item for item in task_center()['h3_batches'] if item['batch_id'] == batch_id)
    assert unreleased['generation_completed'] is True
    assert unreleased['generation_state'] == 'completed'
    assert unreleased['release_status'] == 'release_pending'
    assert unreleased['release_settled'] is False and unreleased['in_flight'] is True
    assert unreleased['stage_timings'] == {
        'queued_at': row['timings']['queued'], 'started_at': 100.0, 'inference_at': 200.0,
        'validated_at': 300.0, 'release_started_at': 400.0, 'released_at': None,
    }

    row = s.app.state.h3_queue.get(batch_id)
    s.app.state.h3_queue.update(row, phase='done', release_status='released', timings={
        **row['timings'], 'done': 500.0, 'released': 500.0,
    })
    released = next(item for item in task_center()['h3_batches'] if item['batch_id'] == batch_id)
    assert released['generation_completed'] is True
    assert released['release_status'] == 'released'
    assert released['release_settled'] is True and released['in_flight'] is False
    assert released['stage_timings']['released_at'] == 500.0


def test_formal_inference_timeout_fails_without_resubmit_and_releases(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager
    from src.models.xiangongyun_comfyui import ComfyPending

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + key: value for key, value in
                  dict(ENABLED='1', ACTOR='actor', PROJECT='p', INSTANCE='gpu-1').items()})
    s.env[PREFIX + 'INFERENCE_TIMEOUT_SEC'] = '60'
    s.provider.get_balance = s.forbidden
    s.provider.list_gpus = lambda: [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48,
                                         data_centers=[s.center])]
    s.provider.formal_48g_preflight = (
        lambda instance, **kwargs: XiangongyunClient.formal_48g_preflight(s.provider, instance, **kwargs)
    )
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.formal_48g_stocked_datacenters = (
        lambda: XiangongyunClient.formal_48g_stocked_datacenters(s.provider)
    )
    s.provider.formal_48g_stock_blocker = (
        lambda **kwargs: XiangongyunClient.formal_48g_stock_blocker(s.provider, **kwargs)
    )
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    project = s.pipeline.get_script.return_value
    project.frames.append(StoryboardFrame(id='g', scene_id='', video_prompt='Second',
                                          rendered_image_url='ref2.png'))
    (tmp_path / 'ref2.png').write_bytes(b'fixture-two')
    calls = []

    def boot(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        calls.append('boot')
        s.instance.update(status='running', gpu_model='RTX 4090 D 48G')

    def wait_ready(instance, **kwargs):
        return 'https://comfy.invalid'

    def release(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        calls.append('release')
        s.instance['status'] = 'shutdown_backing_up'
        return {'success': True}

    prompts = []

    class Comfy:
        def prepare(self, task, images):
            return f'graph-{task.id}'

        def submit(self, graph):
            prompts.append(graph)
            return f'prompt-{len(prompts)}'

        def result(self, receipt):
            raise ComfyPending()

        def download(self, descriptor, output):
            s.forbidden()

    monkeypatch.setattr(scheduler, 'ComfyH3Client', lambda *_: Comfy())
    s.provider.boot_instance = boot
    s.provider.wait_until_ready = wait_ready
    s.provider.shutdown_release_gpu = release

    def process(pid, tid, *, h3_execute, h3_dimensions, **kwargs):
        task = next(task for task in project.video_tasks if task.id == tid)
        task.status = 'processing'
        h3_execute(task, tmp_path / f'{tid}.mp4')

    failures = []

    def mark_failed(pid, tid, reason):
        task = next(task for task in project.video_tasks if task.id == tid)
        task.status = 'failed'
        task.error = reason
        failures.append((tid, reason))
        return True

    s.pipeline.process_video_task.side_effect = process
    s.pipeline.mark_video_task_failed.side_effect = mark_failed
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'timeout.sqlite3')
    client = TestClient(s.app)
    submitted = client.post('/projects/p/xiangongyun/batch_generate',
                            headers={'Authorization': 'Bearer actor'}, json={
        'client_request_id': 'timeout-first', 'auto_shutdown': True,
        'items': [dict(frame_id='f', duration=5, resolution='768p'),
                  dict(frame_id='g', duration=5, resolution='768p')],
    })
    assert submitted.status_code == 200, submitted.text
    batch = submitted.json()['batch_id']
    resolve = lambda _: ('fixture', s.env.copy())
    queue.tick(s.pipeline, resolve)
    row = queue.get(batch)
    assert (row['phase'], row['prompt_id'], row['inference_timeout_sec']) == (
        'comfy_reading', 'prompt-1', 60)
    assert row['inference_deadline'] > time.time()
    queue.tick(s.pipeline, resolve)
    assert queue.get(batch)['phase'] == 'comfy_reading'
    assert calls == ['boot'] and len(prompts) == 1 and prompts[0].startswith('graph-')

    queue.update(queue.get(batch), inference_deadline=time.time() - 1)
    queue.tick(s.pipeline, resolve)
    row = queue.get(batch)
    assert (row['phase'], row['status'], row['release_status']) == (
        'observing_release', 'failed', 'release_requested')
    assert calls == ['boot', 'release']
    assert len(prompts) == 1  # Timeout never submits or replays the prompt.
    assert len(failures) == 2
    assert failures[0][1].startswith('H3 推理超时（60 秒')
    assert failures[1][1] == '前一镜头推理超时，后续未派发'
    assert row['completed_count'] == 0
    s.instance['status'] = 'shutdown'
    queue.tick(s.pipeline, resolve)
    released = queue.get(batch)
    assert (released['phase'], released['release_status']) == ('done', 'released')


def test_formal_manual_release_api_uses_formal_contract_and_can_retry(setup, monkeypatch, tmp_path):
    from src.apps.comic_gen import xiangongyun_scheduler as scheduler
    from src.models import xiangongyun_manager as manager

    s = setup
    prefix = PREFIX + 'FORMAL_48G_'
    s.env.update({prefix + key: value for key, value in
                  dict(ENABLED='1', ACTOR='actor', PROJECT='p', INSTANCE='gpu-1').items()})
    s.env[PREFIX + 'WARM_IDLE_SEC'] = '600'
    s.provider.get_balance = s.forbidden
    s.provider.list_gpus = lambda: [dict(gpu_model='RTX 4090 D 48G', gpu_memory=48,
                                         data_centers=[s.center])]
    s.provider.formal_48g_preflight = (
        lambda instance, **kwargs: XiangongyunClient.formal_48g_preflight(s.provider, instance, **kwargs)
    )
    s.provider.is_formal_48g_instance = XiangongyunClient.is_formal_48g_instance
    s.provider.is_formal_48g_stopped_instance = XiangongyunClient.is_formal_48g_stopped_instance
    s.provider.formal_48g_stocked_datacenters = (
        lambda: XiangongyunClient.formal_48g_stocked_datacenters(s.provider)
    )
    s.provider.formal_48g_stock_blocker = (
        lambda **kwargs: XiangongyunClient.formal_48g_stock_blocker(s.provider, **kwargs)
    )
    monkeypatch.setattr(manager, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: s.provider)
    calls = []
    release_mode = {'fail': False}

    def boot(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        calls.append('boot')
        s.instance.update(status='running', gpu_model='RTX 4090 D 48G')

    def wait_ready(instance, **kwargs):
        return 'https://comfy.invalid'

    def release(instance, *, formal_48g):
        assert (instance, formal_48g) == ('gpu-1', True)
        if release_mode['fail']:
            release_mode['fail'] = False
            raise TimeoutError('release response lost')
        calls.append('release')
        s.instance['status'] = 'shutdown_backing_up'
        return {'success': True}

    class Comfy:
        def prepare(self, task, images):
            return 'graph'

        def submit(self, graph):
            calls.append('prompt')
            return 'prompt-1'

        def result(self, receipt):
            return 'mp4'

        def download(self, descriptor, output):
            output.write_bytes(b'fixture-video')

    monkeypatch.setattr(scheduler, 'ComfyH3Client', lambda *_: Comfy())
    s.provider.boot_instance = boot
    s.provider.wait_until_ready = wait_ready
    s.provider.shutdown_release_gpu = release

    def writeback(pid, tid, *, h3_execute, h3_dimensions, **kwargs):
        task = next(task for task in s.pipeline.get_script.return_value.video_tasks if task.id == tid)
        h3_execute(task, tmp_path / f'{tid}.mp4')
        task.status = 'completed'

    s.pipeline.process_video_task.side_effect = writeback
    queue = s.app.state.h3_queue = H3Queue(tmp_path / 'manual-release.sqlite3')
    client = TestClient(s.app)
    base = '/projects/p/xiangongyun'
    headers = {'Authorization': 'Bearer actor'}
    submitted = client.post(base + '/batch_generate', headers=headers, json={
        'client_request_id': 'manual-first', 'auto_shutdown': True,
        'items': [dict(frame_id='f', duration=5, resolution='768p')],
    })
    assert submitted.status_code == 200, submitted.text
    batch = submitted.json()['batch_id']
    active = client.post(base + '/server/shutdown', headers=headers,
                         json={'instance_id': 'gpu-1', 'batch_id': batch})
    assert active.status_code == 409  # Queued rows cannot be manually released.
    assert calls == []

    queue.tick(s.pipeline, lambda _: ('fixture', s.env.copy()))
    queue.tick(s.pipeline, lambda _: ('fixture', s.env.copy()))
    warm = queue.get(batch)
    assert (warm['phase'], warm['status'], warm['release_status']) == ('done', 'completed', 'warm')

    # Warm instance supports early manual release and uses the formal contract.
    released = client.post(base + '/server/shutdown', headers=headers,
                           json={'instance_id': 'gpu-1', 'batch_id': batch})
    assert released.status_code == 200, released.text
    assert calls == ['boot', 'prompt', 'release']
    row = queue.get(batch)
    assert (row['phase'], row['release_status'], row['warm_until']) == (
        'observing_release', 'release_requested', None)
    s.instance['status'] = 'shutdown'
    queue.tick(s.pipeline, lambda _: ('fixture', s.env.copy()))
    assert queue.get(batch)['release_status'] == 'released'

    # A failed/uncertain row can be manually released; lost outcomes stay retryable.
    queue.update(queue.get(batch), phase='uncertain', status='failed',
                 release_status='release_unconfirmed', warm_until=None,
                 error='ComfyUI 执行结果待核验；不会自动重发或释放实例')
    s.instance.update(status='running', gpu_model='RTX 4090 D 48G')
    release_mode['fail'] = True
    lost = client.post(base + '/server/shutdown', headers=headers,
                       json={'instance_id': 'gpu-1', 'batch_id': batch})
    assert lost.status_code == 502, lost.text
    row = queue.get(batch)
    assert (row['phase'], row['release_status']) == ('observing_release', 'release_unconfirmed')
    assert calls == ['boot', 'prompt', 'release']

    retried = client.post(base + '/server/shutdown', headers=headers,
                          json={'instance_id': 'gpu-1', 'batch_id': batch})
    assert retried.status_code == 200, retried.text
    assert calls == ['boot', 'prompt', 'release', 'release']
    row = queue.get(batch)
    assert (row['phase'], row['release_status']) == ('observing_release', 'release_requested')
    s.instance['status'] = 'shutdown'
    queue.tick(s.pipeline, lambda _: ('fixture', s.env.copy()))
    assert (queue.get(batch)['phase'], queue.get(batch)['release_status']) == ('done', 'released')

    missing = client.post(base + '/server/shutdown', headers=headers,
                          json={'instance_id': 'gpu-1', 'batch_id': 'unknown-batch'})
    assert missing.status_code == 404
