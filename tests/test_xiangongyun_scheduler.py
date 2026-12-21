from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.apps.comic_gen import xiangongyun_scheduler as scheduler
from src.models.xiangongyun_manager import H3BootStockRejected, H3NativeContract

ENV = dict(XIANGONGYUN_H3_NATIVE_IMAGE_ID='test-image', XIANGONGYUN_H3_NATIVE_PORT='9000',
           XIANGONGYUN_H3_NATIVE_READY_PATH='/ready')


def resolve(row):
    return 'fixture', ENV


def record(pid='p', **changes):
    return dict(batch_id=pid, project_id=pid, actor=None, key=pid, fingerprint=pid,
                credential=scheduler.digest('fixture'), contract=scheduler.contract_key(H3NativeContract.from_env(ENV), None),
                phase='admitting', status='queued', task_ids=[pid], completed_count=0,
                instance_id=None, requested_instance=None, auto_shutdown=True) | changes


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    path = tmp_path / 'queue.sqlite3'
    queue = scheduler.H3Queue(path)
    provider = MagicMock()
    provider.get_balance.return_value = 1
    provider.list_instances.return_value = [{'id': 'gpu-1', 'image_id': 'test-image', 'status': 'shutdown'}]
    provider.get_instance.return_value = provider.list_instances.return_value[0]
    provider.wait_until_ready.return_value = 'https://gpu-1-9000.container.x-gpu.com'
    provider.has_available_gpu_for_instance.return_value = True
    provider.release_and_verify.return_value = 'released'
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *a, **kw: provider)
    pipeline = MagicMock()
    pipeline.read_committed_script.side_effect = lambda pid: SimpleNamespace(video_tasks=[SimpleNamespace(id=pid, status='completed')])
    return path, queue, provider, pipeline


def test_stock_wait_restart_reject_then_dispatch(fixture):
    path, queue, provider, pipeline = fixture
    queue.admit(record(), lambda: None)
    provider.has_available_gpu_for_instance.return_value = False
    queue.tick(pipeline, resolve)
    provider.boot_instance.assert_not_called()
    queue = scheduler.H3Queue(path)
    provider.has_available_gpu_for_instance.return_value = True
    provider.boot_instance.side_effect = [H3BootStockRejected(), None]
    queue.tick(pipeline, resolve)
    assert queue.get('p')['status'] == 'queued'
    pipeline.process_video_task.assert_not_called()
    queue.tick(pipeline, resolve)
    assert queue.get('p')['status'] == 'completed'
    assert queue.get('p')['release_status'] == 'released'
    pipeline.process_video_task.assert_called_once_with('p', 'p', endpoint=provider.wait_until_ready.return_value,
                                                       access_token='fixture', require_managed_endpoint=True)
    provider.deploy_instance.assert_not_called()


def test_unknown_generation_freezes_instance_across_projects(fixture):
    path, queue, provider, pipeline = fixture
    queue.admit(record(), lambda: None)
    pipeline.process_video_task.side_effect = TimeoutError()
    queue.tick(pipeline, resolve)
    assert queue.get('p')['phase'] == 'uncertain'
    pipeline.mark_h3_task_uncertain.assert_called_once_with('p', 'p')
    queue = scheduler.H3Queue(path)
    queue.admit(record('q'), lambda: None)
    queue.tick(pipeline, resolve)
    assert queue.get('q')['status'] == 'queued'
    provider.boot_instance.assert_called_once()
    provider.release_and_verify.assert_not_called()
    with pytest.raises(scheduler.H3QueueConflict):
        queue.manual_release('gpu-1', provider.shutdown_release_gpu)
    provider.shutdown_release_gpu.assert_not_called()


def test_release_is_read_back_without_replaying_after_restart(fixture):
    path, queue, provider, pipeline = fixture
    queue.admit(record(), lambda: None)
    provider.release_and_verify.return_value = 'release_unconfirmed'
    queue.tick(pipeline, resolve)
    queue = scheduler.H3Queue(path)
    provider.get_instance.return_value = {'status': 'shutdown'}
    queue.tick(pipeline, resolve)
    assert queue.get('p')['release_status'] == 'released'
    provider.release_and_verify.assert_called_once()


def test_admission_recovery_and_same_key_concurrency(fixture):
    path, queue, provider, pipeline = fixture
    commit = MagicMock()
    with ThreadPoolExecutor(2) as pool:
        rows = list(pool.map(lambda _: queue.admit(record(), commit), range(2)))
    assert rows[0] == rows[1]
    commit.assert_called_once()
    for pid in ('committed', 'absent'):
        with queue.db() as db:
            queue.put(db, record(pid))
    queue = scheduler.H3Queue(path)
    provider.list_instances.return_value = []
    pipeline.read_committed_script.side_effect = lambda pid: SimpleNamespace(
        video_tasks=[] if pid == 'absent' else [SimpleNamespace(id=pid)])
    queue.tick(pipeline, resolve)
    assert queue.get('committed')['phase'] == 'queued'
    assert queue.get('absent') is None
    provider.boot_instance.assert_not_called()


def test_uncertain_boot_or_changed_binding_never_resubmits(fixture):
    path, queue, provider, pipeline = fixture
    queue.admit(record(), lambda: None)
    provider.boot_instance.side_effect = TimeoutError()
    queue.tick(pipeline, resolve)
    assert queue.get('p')['phase'] == 'booting'
    assert queue.get('p')['release_status'] == 'release_unconfirmed'
    queue = scheduler.H3Queue(path)
    queue.admit(record('q'), lambda: None)
    queue.tick(pipeline, lambda row: ('rotated', ENV))
    assert queue.get('q')['status'] == 'failed'
    provider.boot_instance.assert_called_once()
    pipeline.process_video_task.assert_not_called()


def test_release_pending_sends_exactly_one_release_after_boot(fixture):
    path, queue, provider, pipeline = fixture
    queue.admit(record(), lambda: None)
    provider.release_and_verify.return_value = 'release_pending'
    queue.tick(pipeline, resolve)
    assert queue.get('p')['release_status'] == 'release_pending'
    assert queue.get('p')['phase'] == 'observing_release'
    provider.shutdown_release_gpu.assert_not_called()
    provider.get_instance.return_value = {'id': 'gpu-1', 'image_id': 'test-image', 'status': 'booting'}
    queue.tick(pipeline, resolve)
    provider.shutdown_release_gpu.assert_not_called()
    provider.get_instance.return_value = {'id': 'gpu-1', 'image_id': 'test-image', 'status': 'running'}
    provider.shutdown_release_gpu.return_value = {'success': True}
    queue.tick(pipeline, resolve)
    assert queue.get('p')['release_status'] == 'release_requested'
    provider.shutdown_release_gpu.assert_called_once_with('gpu-1')
    queue.tick(pipeline, resolve)
    provider.shutdown_release_gpu.assert_called_once_with('gpu-1')
    provider.get_instance.return_value = {'status': 'shutdown'}
    queue.tick(pipeline, resolve)
    assert queue.get('p')['release_status'] == 'released'
    assert queue.get('p')['phase'] == 'done'


def test_release_pending_never_replays_an_unknown_outcome(fixture):
    path, queue, provider, pipeline = fixture
    queue.admit(record(), lambda: None)
    provider.release_and_verify.return_value = 'release_pending'
    queue.tick(pipeline, resolve)
    provider.get_instance.return_value = {'id': 'gpu-1', 'image_id': 'test-image', 'status': 'running'}
    provider.shutdown_release_gpu.side_effect = TimeoutError()
    queue.tick(pipeline, resolve)
    assert queue.get('p')['release_status'] == 'release_unconfirmed'
    queue.tick(pipeline, resolve)
    provider.shutdown_release_gpu.assert_called_once_with('gpu-1')


@pytest.mark.parametrize(('env', 'expected'), [
    ({}, 600),
    ({'XIANGONGYUN_H3_COMFYUI_WARM_IDLE_SEC': '0'}, 0),
    ({'XIANGONGYUN_H3_COMFYUI_WARM_IDLE_SEC': '180'}, 180),
    ({'XIANGONGYUN_H3_COMFYUI_WARM_IDLE_SEC': '-5'}, 0),
    ({'XIANGONGYUN_H3_COMFYUI_WARM_IDLE_SEC': '99999'}, 3600),
    ({'XIANGONGYUN_H3_COMFYUI_WARM_IDLE_SEC': 'invalid'}, 0),
])
def test_warm_idle_configuration(env, expected):
    assert scheduler.warm_idle_sec(env) == expected


@pytest.mark.parametrize(('env', 'expected'), [
    ({}, 1800),
    ({'XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC': '0'}, 0),
    ({'XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC': '300'}, 300),
    ({'XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC': '-5'}, 0),
    ({'XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC': '99999'}, 7200),
    ({'XIANGONGYUN_H3_COMFYUI_INFERENCE_TIMEOUT_SEC': 'invalid'}, 1800),
])
def test_inference_timeout_configuration(env, expected):
    assert scheduler.inference_timeout_sec(env) == expected


def test_formal_manual_release_handles_warm_unconfirmed_and_active_rows(tmp_path):
    queue = scheduler.H3Queue(tmp_path / 'manual.sqlite3')
    credential = scheduler.digest('fixture')
    row = record('p', phase='done', status='completed', formal_48g=True,
                 instance_id='gpu-1', requested_instance='gpu-1', actor='actor',
                 credential=credential, release_status='warm', warm_until=12345.0,
                 management_base=None)
    with queue.db() as db:
        queue.put(db, row)
    action = MagicMock(return_value={'success': True})
    assert queue.formal_release_required('gpu-1', project_id='p', actor='actor',
                                         credential=credential, batch_id='p') is True
    queue.manual_release('gpu-1', action, allow_unsettled=True, project_id='p',
                         actor='actor', credential=credential, batch_id='p')
    action.assert_called_once_with()
    updated = queue.get('p')
    assert (updated['phase'], updated['release_status'], updated['warm_until']) == (
        'observing_release', 'release_requested', None)

    # Failed/uncertain rows are eligible only through the explicit manual path.
    queue.update(updated, phase='uncertain', status='failed',
                 release_status='release_unconfirmed', error='待核验')
    with pytest.raises(scheduler.H3QueueConflict):
        queue.manual_release('gpu-1', action)
    action.reset_mock()
    queue.manual_release('gpu-1', action, allow_unsettled=True, project_id='p',
                         actor='actor', credential=credential, batch_id='p')
    action.assert_called_once_with()
    assert queue.get('p')['release_status'] == 'release_requested'

    # An unknown manual outcome stays unconfirmed and can be retried explicitly.
    queue.update(queue.get('p'), phase='uncertain', status='failed',
                 release_status='release_unconfirmed')
    action.side_effect = TimeoutError('lost')
    with pytest.raises(TimeoutError):
        queue.manual_release('gpu-1', action, allow_unsettled=True, project_id='p',
                             actor='actor', credential=credential, batch_id='p')
    retried = queue.get('p')
    assert (retried['phase'], retried['release_status']) == ('observing_release', 'release_unconfirmed')
    action.side_effect = None
    action.return_value = {'success': True}
    action.reset_mock()
    queue.manual_release('gpu-1', action, allow_unsettled=True, project_id='p',
                         actor='actor', credential=credential, batch_id='p')
    assert queue.get('p')['release_status'] == 'release_requested'

    # An active generation row still blocks manual release.
    queue.update(queue.get('p'), phase='comfy_reading', status='running', release_status=None)
    with pytest.raises(scheduler.H3QueueConflict):
        queue.manual_release('gpu-1', action, allow_unsettled=True, project_id='p',
                             actor='actor', credential=credential, batch_id='p')
    action.assert_called_once()
