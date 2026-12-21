"""Offline app, product ledger and deterministic Gateway integration."""
import base64
import hashlib
import os
import subprocess
from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from src.apps.atelier.h3_execution import AtelierH3Runtime
from src.apps.atelier.models import AtelierNode, AtelierProject
from src.apps.comic_gen.api import create_app
from src.core.h3_execution_backend import H3GatewayHttpClient
from src.core.h3_gateway_contract import H3Output
from src.core.h3_gateway_mock import H3GatewayMock
from src.utils.json_storage import StorageError

ROOT = '/atelier/projects/p'
CREATE = ROOT + '/nodes/video/video_candidates'
IMAGE = 'uploads/frame.png'
COMMAND = dict(expected_revision=0, client_request_id='req-1', contract_version='ordered-media-v1',
               model_id='xiangongyun-h3-r2v', mode='r2v', prompt='Slow sunrise',
               media=[dict(role='reference_image', ordinal=0, node_id='image', media_url=IMAGE)])


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    path = tmp_path_factory.mktemp("h3") / "out.mp4"
    subprocess.run([os.environ.get("LUMENX_TEST_FFMPEG", "ffmpeg"), "-loglevel", "error", "-f", "lavfi",
                    "-i", "color=size=1344x768:rate=2:duration=5", "-c:v", "mpeg4", str(path)], check=True)
    return path.read_bytes()


@contextmanager
def opened(path, gateway, tenant='tenant-a'):
    runtime = AtelierH3Runtime(gateway, tenant, 'private-binding') if gateway else None
    app = create_app(data_dir=path, load_config=False, atelier_h3_runtime=runtime)
    with TestClient(app) as http:
        store = app.state.atelier_storage
        if not store.list_projects():
            (path / 'uploads').mkdir(exist_ok=True)
            (path / IMAGE).write_bytes(base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII='))
            store.create_project(AtelierProject(id='p', title='Canvas', created_at=1., updated_at=1., nodes=[
                AtelierNode(id='image', project_id='p', type='image', status='completed', media_urls=[IMAGE]),
                AtelierNode(id='video', project_id='p', type='video', data={'reference_node_ids': ['image'],
                                                                          'reference_image_urls': [IMAGE]}),
            ]))
        dispatcher = app.state.atelier_generation_dispatcher
        dispatcher.schedule = Mock(return_value=True)
        yield http, dispatcher, store


def admit(http):
    response = http.post(CREATE, json=COMMAND)
    assert response.status_code == 200, response.text
    return ROOT + '/generation/attempts/' + response.json()['attempt']['attempt_id']


def advance(http, url, action='continue'):
    a = http.get(url).json()['attempt']
    result = http.post(url + '/' + action, json=dict(candidate_id=a['candidate_id'],
                       expected_attempt_revision=a['attempt_revision'], execution_fingerprint=a['provider_execution']['fingerprint']))
    assert result.status_code == 200, result.text
    return result.json()['attempt']


def succeed(gateway, task, video):
    for event in ['prepare', 'ready', 'submit']:
        gateway.advance(task, event, tenant_scope='tenant-a')
    output = H3Output(output_id='out', mime_type='video/mp4', sha256=hashlib.sha256(video).hexdigest(),
                      size_bytes=len(video), width=1344, height=768, duration_sec=5, has_audio=False)
    gateway.advance(task, 'output_persisted', output_bytes=video, output=output, tenant_scope='tenant-a')


def test_restart_publish_and_follow_release(tmp_path, video):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        assert admit(http) == url and dispatcher.schedule.call_count == 1
        assert gateway.create_calls == 0 and dispatcher.run_once() is None
        task = advance(http, url)['provider_execution']['gateway_task_id']
        assert http.get(ROOT + '/generation/requests/req-1').json()['attempt']['status'] == 'processing'
        succeed(gateway, task, video)
    gateway = gateway.restart()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        assert dispatcher.run_once()[0] == 'query'
        assert http.get(url).json()['candidate']['video_url'] is None
        assert dispatcher.run_once()[0] == 'fetch'
        gateway.advance(task, 'release_unconfirmed', tenant_scope='tenant-a')
        assert dispatcher.run_once()[0] == 'query'
        assert dispatcher.run_once() is None
        ack = http.get(url).json()
        assert ack['attempt']['provider_execution']['release_status'] == 'unconfirmed'
        assert ack['candidate']['status'] == 'completed'
        assert (tmp_path / ack['candidate']['video_url']).read_bytes() == video
        assert store.get_project('p').revision == 1
        assert gateway.create_calls == 1 and gateway.submit_calls == 1
        assert 'private-binding' not in str(ack)
        assert not (tmp_path / 'h3-gateway-receipts.json').exists()
        selected = http.post(CREATE + '/' + ack['candidate']['id'] + '/select', json={'expected_revision': 1})
        assert selected.status_code == 200, selected.text


@pytest.mark.parametrize('submitted', [True, False])
def test_cancel(tmp_path, submitted):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        if submitted:
            advance(http, url)
        assert advance(http, url, 'cancel')['status'] == 'cancelled'
        assert gateway.create_calls == int(submitted)
        assert advance(http, url)['status'] == 'cancelled'


def test_unknown_never_reposts(tmp_path):
    gateway = H3GatewayMock()
    gateway.create = Mock(side_effect=TimeoutError())
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        assert advance(http, url)['status'] == 'needs_confirmation'
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        assert dispatcher.run_once() is None
        assert advance(http, url)['status'] == 'needs_confirmation'
        gateway.create.assert_called_once()


def test_binding_mismatch_and_bad_output(tmp_path, video):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, _, store):
        url = admit(http)
        succeed(gateway, advance(http, url)['provider_execution']['gateway_task_id'], video)
    with opened(tmp_path, gateway, 'tenant-b') as (http, _, store):
        assert advance(http, url)['error_code'] == 'provider_credentials_required'
    with opened(tmp_path, gateway) as (http, _, store):
        advance(http, url)
        gateway.download_output = Mock(return_value=video[:-1] + b'y')
        assert advance(http, url)['error_code'] == 'h3_output_invalid'
        assert not list(tmp_path.rglob('*.mp4'))


def test_disabled_or_invalid(tmp_path):
    with opened(tmp_path, None) as (http, _, store):
        assert http.post(CREATE, json=COMMAND).status_code == 503
        assert http.post(CREATE, json={**COMMAND, 'tenant_scope': 'other'}).status_code == 422
        assert not store.get_project('p').generation_attempts


def test_repair_after_publication_before_completion(tmp_path, video, monkeypatch):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        succeed(gateway, advance(http, url)['provider_execution']['gateway_task_id'], video)
        advance(http, url)
        original = store._commit

        def fail_completion(projects):
            if projects['p'].generation_attempts[0].status == 'completed':
                raise StorageError('offline commit failure')
            return original(projects)

        monkeypatch.setattr(store, '_commit', fail_completion)
        with pytest.raises(StorageError):
            dispatcher.run_once()
        attempt = store.get_project('p').generation_attempts[0]
        assert attempt.output_ref is None and (tmp_path / attempt.provider_execution.prepared_ref).exists()
    gateway.download_output = Mock(side_effect=AssertionError('unexpected second download'))
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        assert dispatcher.run_once()[0] == 'repair'
        assert http.get(url).json()['attempt']['status'] == 'completed'
        gateway.download_output.assert_not_called()
        assert gateway.create_calls == 1


def test_stale_cancel_and_wrong_task(tmp_path):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        attempt = advance(http, url)
        record = attempt['provider_execution']
        stale = dict(candidate_id=attempt['candidate_id'], expected_attempt_revision=0,
                     execution_fingerprint=record['fingerprint'])
        gateway.cancel = Mock(side_effect=AssertionError('stale cancellation'))
        assert http.post(url + '/cancel', json=stale).status_code == 409
        gateway.cancel.assert_not_called()
        current = gateway.get(record['gateway_task_id'], tenant_scope='tenant-a')
        gateway.get = Mock(return_value=current.model_copy(update={'task_id': 'xgy_task_other123'}))
        rejected = advance(http, url)
        assert rejected['status'] == 'needs_confirmation'
        assert rejected['provider_execution']['gateway_task_id'] == current.task_id
        assert gateway.create_calls == 1


def test_real_dispatcher_runs_frozen_reference(tmp_path):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        (tmp_path / IMAGE).write_bytes(b'changed')
        gateway.create = Mock(wraps=gateway.create)
        del dispatcher.schedule
        dispatcher.schedule('p', url.rsplit('/', 1)[1])
        assert dispatcher.wait_for_idle(5)
        assert http.get(url).json()['attempt']['status'] == 'processing'
        assert gateway.create.call_args.kwargs['reference_bytes'].startswith(b'\x89PNG')
        assert gateway.create_calls == 1


def test_unavailable_duration_and_detached_source(tmp_path):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        for change in [{'params': {'duration': 15}}, {'media': [{**COMMAND['media'][0], 'node_id': 'other'}]}]:
            assert http.post(CREATE, json={**COMMAND, **change}).status_code == 422
        assert gateway.create_calls == 0 and not store.get_project('p').generation_attempts


def test_http_transport_and_token_isolation(tmp_path):
    session = Mock()
    client = H3GatewayHttpClient('https://gateway.invalid', 'fake-bearer', session=session)
    with opened(tmp_path, client) as (http, dispatcher, store):
        url = admit(http)
        record = store.get_project('p').generation_attempts[0].provider_execution
        mock = H3GatewayMock()
        response = mock.create(record.request, idempotency_key=record.fingerprint, tenant_scope='tenant-a')
        session.request.return_value = Mock(status_code=202, content=response.model_dump_json().encode())
        ack = advance(http, url)
        assert ack['provider_execution']['gateway_task_id'] == response.task_id
        args = session.request.call_args.kwargs
        assert args['headers']['Idempotency-Key'] == record.fingerprint
        assert args['headers']['Authorization'] == 'Bearer fake-bearer'
        assert not args['allow_redirects']
        assert args['files']['reference_image'][1] == (tmp_path / IMAGE).read_bytes()
        assert dispatcher.run_once()[0] == 'query'
        assert session.request.call_args.args == ('GET', 'https://gateway.invalid/v1/video/generations/' + response.task_id)
        assert 'fake-bearer' not in (tmp_path / 'atelier_projects.json').read_text()
        assert 'fake-bearer' not in http.get(url).text


def test_false_audio_declaration_blocks_publication(tmp_path, video):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        task = advance(http, url)['provider_execution']['gateway_task_id']
        succeed(gateway, task, video)
        response = gateway.get(task, tenant_scope='tenant-a')
        gateway.get = Mock(return_value=response.model_copy(update={
            'output': response.output.model_copy(update={'has_audio': True}),
        }))
        advance(http, url)
        assert advance(http, url)['error_code'] == 'h3_output_invalid'
        assert not list(tmp_path.rglob('*.mp4'))


def test_failed_task_and_release_preserve_error_without_remote_text(tmp_path):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        task = advance(http, url)['provider_execution']['gateway_task_id']
        gateway.advance(task, 'fail', tenant_scope='tenant-a', error_message='private-remote-message')
        assert advance(http, url)['status'] == 'failed'
        gateway.advance(task, 'released', tenant_scope='tenant-a')
        assert dispatcher.run_once()[0] == 'query'
        ack = http.get(url).json()['attempt']
        assert ack['provider_execution']['release_status'] == 'released'
        assert ack['provider_execution']['cost']['amount'] is None
        assert ack['error_code'] == 'provider_remote_failed'
        assert 'private-remote-message' not in str(ack)
        assert dispatcher.run_once() is None


def test_lost_create_receipt_recovery_only_marks_uncertain(tmp_path, monkeypatch):
    gateway = H3GatewayMock()
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        url = admit(http)
        original = store._commit

        def fail_task_id(projects):
            if projects['p'].generation_attempts[0].provider_execution.gateway_task_id:
                raise StorageError('receipt write failure')
            return original(projects)

        monkeypatch.setattr(store, '_commit', fail_task_id)
        with pytest.raises(StorageError):
            http.app.state.atelier_generation_execution.run_attempt('p', url.rsplit('/', 1)[1])
    with opened(tmp_path, gateway) as (http, dispatcher, store):
        assert dispatcher.run_once()[0] == 'repair'
        assert dispatcher.run_once() is None
        assert http.get(url).json()['attempt']['status'] == 'needs_confirmation'
        assert gateway.create_calls == 1
