"""Studio H3 ComfyUI admission through output and release, with no real cloud calls."""
from collections import Counter
import json
from pathlib import Path
import subprocess
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
import requests

from src.apps.comic_gen import api, pipeline as studio, xiangongyun_scheduler as scheduler
from src.apps.comic_gen.models import Script, StoryboardFrame
from src.models import xiangongyun_comfyui as comfy
from src.models.xiangongyun_manager import XiangongyunManagerError
from src.utils.media_probe import get_ffmpeg_path


@pytest.mark.parametrize('case', ['success', 'real_profile', 'pilot', 'pilot_stock_lost', 'lost', 'bad_size', 'bad_duration', 'changed_ref', 'wrong_image', 'rejected', 'bad_output', 'not_ready'])
def test_comfyui_batch(tmp_path, monkeypatch, case):
    for name in ('AssetGenerator', 'StoryboardGenerator', 'AudioGenerator', 'ExportManager'):
        monkeypatch.setattr(studio, name, Mock())
    pipe = studio.ComicGenPipeline(data_dir=tmp_path / 'data', script_processor=Mock(), warmup_demucs=False)
    urls = ['uploads/one.png', 'uploads/two.png']
    (pipe.data_dir / 'uploads').mkdir(exist_ok=True)
    for url in urls:
        (pipe.data_dir / url).write_bytes(url.encode())
    pipe.scripts['p'] = Script(id='p', title='QA', original_text='source', created_at=1, updated_at=1,
        frames=[StoryboardFrame(id='shot', scene_id='', image_url=urls[0], t2i_image_urls=urls, video_prompt='One take')])
    pipe._commit_storage('projects.json')
    graph = {'1': {'class_type': 'Fixture', 'inputs': {'text': '', 'seconds': 0, 'edge': 0, 'a': '', 'b': ''}}}
    profile = {'image_id': 'fixture', 'port': 9000, 'workflow': graph,
               'slots': {'prompt': ['1', 'text'], 'seconds': ['1', 'seconds'],
                         'short_edge': ['1', 'edge'], 'references': [['1', 'a'], ['1', 'b']]},
               'durations': [5], 'resolutions': {'480p': 480}, 'output_node': '1', 'output_key': 'videos'}
    pilot = case.startswith('pilot')
    real = case == 'real_profile' or pilot
    if real:
        profile = json.loads((Path(__file__).resolve().parents[1] / 'config/xiangongyun/h3_comfyui_pinngoo.json').read_text())
        graph = profile['workflow']
    config = tmp_path / 'profile.json'
    config.write_text(json.dumps(profile))
    env = {'XIANGONGYUN_H3_BATCH_PROTOCOL': 'comfyui', 'XIANGONGYUN_H3_COMFYUI_PROFILE': str(config),
           'XIANGONGYUN_ACCESS_TOKEN': 'management-fixture', 'XIANGONGYUN_H3_COMFYUI_TOKEN': 'inference-fixture'}
    monkeypatch.setattr(api, '_xiangongyun_env', lambda _: env)
    monkeypatch.setattr(api, '_xiangongyun_token', lambda _: env['XIANGONGYUN_ACCESS_TOKEN'])
    monkeypatch.setattr(api, '_runtime_uploader', lambda _: None)
    monkeypatch.setattr(api, 'sign_media_refs_in_response', lambda data, *_a, **_kw: data)
    app = FastAPI()
    app.state.pipeline = pipe
    if pilot:
        app.state.platform_service = Mock()
        monkeypatch.setattr(api, 'get_request_user', lambda _: {'id': 'pilot-user', 'role': 'admin'})
        env.update(XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED='1', XIANGONGYUN_H3_COMFYUI_PILOT_ACTOR='pilot-user',
                   XIANGONGYUN_H3_COMFYUI_PILOT_PROJECT='p', XIANGONGYUN_H3_COMFYUI_PILOT_INSTANCE='gpu-1')
    db = pipe.data_dir / '.h3-scheduler.sqlite3'
    queue = app.state.h3_queue = scheduler.H3Queue(db)
    app.include_router(api.router)
    http = TestClient(app)
    url = '/projects/p/xiangongyun/batch_generate'
    resolution = '768p' if real else '480p'
    body = {'client_request_id': 'once', 'items': [{'frame_id': 'shot', 'duration': 5, 'resolution': resolution,
                                                   'reference_image_urls': list(reversed(urls))}]}
    provider = Mock()
    monkeypatch.setattr(scheduler, 'XiangongyunClient', lambda *_a, **_kw: provider)
    if pilot:
        monkeypatch.setattr('src.models.xiangongyun_manager.XiangongyunClient', lambda *_a, **_kw: provider)
        provider.pilot_preflight.return_value = None
        if case == 'pilot_stock_lost':
            provider.pilot_preflight.side_effect = [None, None, 'stock lost']
    provider.get_balance.return_value = 1
    instance = {'id': 'gpu-1', 'image_id': 'other' if case == 'wrong_image' else profile['image_id'], 'status': 'shutdown'}
    provider.list_instances.return_value = [instance]
    provider.get_instance.return_value = instance
    provider.has_available_gpu_for_instance.return_value = True
    endpoint = f"https://gpu-1-{profile['port']}.container.x-gpu.com"
    schema = {n['class_type']: {'input': {'required': dict.fromkeys(n['inputs'])}} for n in graph.values()}
    if real:
        observed = Path(__file__).with_name('fixtures') / 'xiangongyun_h3_object_info.json'
        schema.update(json.loads(observed.read_text()))
    def ready(_iid, *, contract, probe_fn, timeout_sec):
        assert contract.endpoint(_iid) == endpoint and probe_fn(endpoint)
        assert timeout_sec == scheduler.COMFY_READY_TIMEOUT_SEC
        provider.get_instance.return_value = {**instance, 'status': 'running'}
        return endpoint
    provider.wait_until_ready.side_effect = ready
    if case == 'not_ready':
        provider.wait_until_ready.side_effect = XiangongyunManagerError('仙宫云实例启动超时（900 秒，最后状态：booting，探测：尚未探测）')
    provider.release_and_verify.return_value = 'released'
    count = Counter()
    original = tmp_path / 'original.mp4'
    if case in {'success', 'real_profile', 'pilot', 'bad_size', 'bad_duration'}:
        edge = 320 if case == 'bad_size' else profile['resolutions'][resolution]
        width = 1344 if real else 640
        subprocess.run([get_ffmpeg_path() or 'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                        f'color=size={width}x{edge}:rate=2', '-t', '4' if case == 'bad_duration' else '5', '-c:v', 'mpeg4', str(original)], check=True)
    uploads = []
    def wire(method, absolute, **kw):
        assert absolute.startswith(endpoint) and kw['headers'] == {'Authorization': 'Bearer inference-fixture'}
        assert kw['allow_redirects'] is False
        path = absolute[len(endpoint):]
        count[path] += 1
        reply = requests.Response()
        reply.status_code = 200
        reply._content_consumed = True
        data = {}
        if path == '/object_info':
            data = schema
        elif path == '/upload/image':
            name, blob = kw['files']['image']
            uploads.append(blob.decode())
            data = {'name': name, 'type': 'input'}
        elif path == '/prompt':
            assert queue.get(batch)['phase'] == 'comfy_submitting'
            submitted = kw['json']['prompt']
            if real:
                assert submitted['268']['inputs']['value'] == 'One take'
                assert submitted['294']['inputs']['value'] == 5
                cond = submitted['292']['inputs']
                assert (cond['width'], cond['height']) == (1344, 768)
                assert {k: v for k, v in cond.items() if k.startswith('ref_images.')} == {
                    'ref_images.ref_image_0': ['318', 0], 'ref_images.ref_image_1': ['319', 0]}
                assert set(submitted['430']['inputs']) == {'prompt', 'image_0', 'image_1'}
                assert not {'320', '321', '322', '323'} & submitted.keys()
                for i, nid in enumerate(('318', '319'), 1):
                    assert submitted[nid]['class_type'] == 'LoadImage'
                    assert submitted[nid]['inputs']['image'].endswith(f'_{i}.png')
                assert submitted['270']['inputs']['format'] == 'video/h264-mp4'
            else:
                inputs = submitted['1']['inputs']
                assert (inputs['text'], inputs['seconds'], inputs['edge']) == ('One take', 5, 480)
                assert inputs['a'].endswith('_1.png') and inputs['b'].endswith('_2.png')
            if case == 'lost':
                raise requests.Timeout()
            if case == 'rejected':
                reply.status_code, data = 400, {'error': {'type': 'prompt_outputs_failed_validation'}}
            else:
                data = {'prompt_id': 'job-one'}
        elif path == '/history/job-one':
            assert queue.get(batch)['prompt_id'] == 'job-one'
            if count[path] == 1:
                reply.status_code = 503
            else:
                data = {'job-one': {'status': {'status_str': 'success', 'completed': True},
                        'outputs': {('2' if case == 'bad_output' else profile['output_node']): {profile['output_key']: [
                            {'filename': 'movie.mp4', 'subfolder': 'studio', 'type': 'output'}]}}}}
        elif path == '/view':
            assert kw['params'] == {'filename': 'movie.mp4', 'subfolder': 'studio', 'type': 'output'}
            if count[path] == 1:
                reply.status_code = 503
            else:
                reply._content = original.read_bytes()
                return reply
        else:
            pytest.fail(path)
        reply._content = json.dumps(data).encode()
        return reply
    monkeypatch.setattr(comfy.requests, 'request', wire)
    try:
        invalid = json.loads(json.dumps(body))
        (pipe.data_dir / 'uploads/other.png').write_bytes(b'not this project')
        invalid['items'][0]['reference_image_urls'][0] = 'uploads/other.png'
        assert http.post(url, json=invalid).status_code == 422
        assert queue.active('p') is None
        response = http.post(url, json=body)
        assert response.status_code == 200, response.text
        batch = response.json()['batch_id']
        assert http.post(url, json=body).json()['batch_id'] == batch
        provider.boot_instance.assert_not_called()
        if pilot:
            other = {**body, 'client_request_id': 'twice'}
            assert http.post(url, json=other).status_code == 409
        if case == 'changed_ref':
            (pipe.data_dir / urls[0]).write_bytes(b'changed')
        resolve = lambda _: ('management-fixture', env)
        queue.tick(pipe, resolve)
        if case == 'pilot_stock_lost':
            assert queue.get(batch)['phase'] == 'done'
            assert queue.get(batch)['status'] == 'failed'
            queue.tick(pipe, resolve)
            provider.boot_instance.assert_not_called()
            assert count['/prompt'] == 0
            return
        if case == 'not_ready':
            failed = queue.get(batch)
            assert failed['phase'] == 'done' and failed['status'] == 'failed'
            assert '实例启动超时' in failed['error'] and 'booting' in failed['error']
            assert failed['release_status'] == 'released'
            assert pipe.read_committed_script('p').video_tasks[0].status == 'failed'
            assert count['/prompt'] == 0
            provider.release_and_verify.assert_called_once_with('gpu-1')
            return
        if case == 'wrong_image':
            assert queue.get(batch)['phase'] == 'queued'
            provider.boot_instance.assert_not_called()
            return
        if case == 'lost':
            assert queue.get(batch)['phase'] == 'uncertain'
            scheduler.H3Queue(db).tick(pipe, resolve)
            assert count['/prompt'] == 1
            provider.release_and_verify.assert_not_called()
            return
        if case in {'success', 'real_profile', 'pilot', 'bad_size', 'bad_duration', 'bad_output'}:
            assert queue.get(batch)['phase'] == 'comfy_reading'
            provider.release_and_verify.assert_not_called()
            data_dir = pipe.data_dir
            pipe.close()
            pipe = studio.ComicGenPipeline(data_dir=data_dir, script_processor=Mock(), warmup_demucs=False)
            assert pipe.read_committed_script('p').video_tasks[0].status == 'processing'
            queue = scheduler.H3Queue(db)
            if pilot:
                env['XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED'] = '0'
                env['XIANGONGYUN_H3_BATCH_PROTOCOL'] = 'legacy'
            queue.tick(pipe, resolve)
            queue.tick(pipe, resolve)
        task = pipe.read_committed_script('p').video_tasks[0]
        assert queue.get(batch)['release_status'] == 'released'
        provider.release_and_verify.assert_called_once_with('gpu-1')
        assert count['/prompt'] == (0 if case == 'changed_ref' else 1)
        if case in {'success', 'real_profile', 'pilot'}:
            assert task.status == 'completed' and task.frame_id == 'shot'
            assert (Path(pipe.data_dir) / task.video_url).read_bytes() == original.read_bytes()
            assert uploads == list(reversed(urls))
        else:
            assert task.status == 'failed' and not task.video_url
    finally:
        pipe.close()


def test_ready_rejects_unadvertised_dynamic_inputs():
    observed = Path(__file__).with_name('fixtures') / 'xiangongyun_h3_object_info.json'
    schema = json.loads(observed.read_text())
    conditioning = schema['MiniMaxH3AudioConditioningT8']['input']
    node = dict.fromkeys(conditioning['required'])
    assert comfy._input_keys(conditioning, {**node, 'ref_images.ref_image_0': ['318', 0]})
    assert not comfy._input_keys(conditioning, {**node, 'ref_images.ref_image_9': ['318', 0]})
    assert not comfy._input_keys(conditioning, {**node, 'prompt.typo': 'unexpected'})
    vhs = schema['VHS_VideoCombine']['input']
    node = {**dict.fromkeys(vhs['required']), 'format': 'video/h264-mp4', 'crf': 19}
    assert comfy._input_keys(vhs, node)
    assert not comfy._input_keys(vhs, {**node, 'format': 'image/gif'})


def test_platform_route_does_not_use_global_comfy_flag():
    from types import SimpleNamespace

    profile = Path(__file__).resolve().parents[1] / 'config/xiangongyun/h3_comfyui_pinngoo.json'
    env = {'XIANGONGYUN_H3_BATCH_PROTOCOL': 'comfyui', 'XIANGONGYUN_H3_COMFYUI_PROFILE': str(profile),
           'XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED': '1', 'XIANGONGYUN_H3_COMFYUI_PILOT_ACTOR': 'actor',
           'XIANGONGYUN_H3_COMFYUI_PILOT_PROJECT': 'pilot', 'XIANGONGYUN_H3_COMFYUI_PILOT_INSTANCE': 'gpu-1',
           'XIANGONGYUN_H3_NATIVE_IMAGE_ID': 'legacy-image', 'XIANGONGYUN_H3_NATIVE_PORT': '9000',
           'XIANGONGYUN_H3_NATIVE_READY_PATH': '/ready'}
    request = SimpleNamespace(state=SimpleNamespace(platform_user={'id': 'actor'}),
                              app=SimpleNamespace(state=SimpleNamespace(platform_service=object())))
    assert api._xiangongyun_route(request, 'pilot', env)[::2] == ('comfyui', 'gpu-1')
    assert api._xiangongyun_route(request, 'other', env)[::2] == ('legacy', None)
    request.state.platform_user = {'id': 'other'}
    assert api._xiangongyun_route(request, 'pilot', env)[::2] == ('legacy', None)
    request.state.platform_user = {'id': 'actor'}
    env['XIANGONGYUN_H3_COMFYUI_PILOT_ENABLED'] = '0'
    with pytest.raises(comfy.XiangongyunManagerError, match='停用'):
        api._xiangongyun_route(request, 'pilot', env)
