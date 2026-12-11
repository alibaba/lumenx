import io

import pytest
import subprocess

from tests.test_studio_ordered_provider_entry import entry
from src.utils.media_probe import get_ffmpeg_path


def test_import_original_requires_explicit_selection(entry, tmp_path):
    runtime, client, scheduled, *_ = entry
    original = tmp_path / 'original.mp4'
    subprocess.run([get_ffmpeg_path() or 'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                    'color=size=1344x756:rate=2', '-t', '15', '-c:v', 'mpeg4', str(original)], check=True)
    payload = original.read_bytes()
    with pytest.raises(OverflowError):
        runtime.import_shot_video("p", "frame", io.BytesIO(payload), max_bytes=len(payload) - 1)
    route = '/projects/p/frames/frame/import_video'
    assert client.post(route.replace('/p/', '/other-project/'), files={'file': ('original.mp4', payload, 'video/mp4')}).status_code == 404
    assert client.post(route.replace('/frame/', '/missing/'), files={'file': ('original.mp4', payload, 'video/mp4')}).status_code == 404
    assert client.post(route, files={'file': ('original.mp4', b'not a video', 'video/mp4')}).status_code == 422
    response = client.post(route, files={'file': ('original.mp4', payload, 'video/mp4')})
    assert response.status_code == 201, response.text
    task = response.json()
    assert task['imported_video'] == {'stream_duration': 15, 'width': 1344, 'height': 756, 'fps': 2}
    assert task['provider_task_id'] is None and not scheduled
    assert (runtime.data_dir / task['video_url']).read_bytes() == payload
    script = runtime.read_committed_script('p')
    assert runtime.resolve_frame_video_for_render(script.frames[0], script.video_tasks) is None
    runtime.select_video_for_frame('p', 'frame', task['id'])
    script = runtime.read_committed_script('p')
    assert runtime.resolve_frame_video_for_render(script.frames[0], script.video_tasks) == task['video_url']
