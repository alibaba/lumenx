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
    second = s.post(key='key-2').json()
    tick()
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
