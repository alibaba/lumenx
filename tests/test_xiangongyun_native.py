from unittest.mock import Mock

import pytest
import requests

from src.models.xiangongyun_native import NativeH3Client, NativeH3SubmissionUnconfirmed, ref2va_payload


HOST = 'media.example.com'


def payload(**overrides):
    fields = dict(prompt='A continuous tracking shot', image_urls=[f'https://{HOST}/frame.png'],
                  seconds=15, aspect_ratio='16:9', allowed_media_hosts=frozenset({HOST}))
    return ref2va_payload(**(fields | overrides))


def client(session):
    return NativeH3Client(instance_id='instance-1', application_port=30011,
                          inference_token='test-inference', session=session)


def test_official_ref2va_shape_preserves_duration():
    assert payload() == {
        'task': 'ref2va', 'prompt': 'A continuous tracking shot',
        'conditions': [{'type': 'image', 'role': 'reference', 'uri': f'https://{HOST}/frame.png'}],
        'target': {'short_edge': 768, 'aspect_ratio': '16:9', 'duration_seconds': 15},
    }


@pytest.mark.parametrize('overrides', [{'seconds': 3}, {'seconds': 16}, {'seconds': 15.0},
    {'image_urls': ['https://wrong.example/frame.png']}, {'image_urls': [f'https://{HOST}:8443/frame.png']}])
def test_unsupported_payload_is_rejected(overrides):
    with pytest.raises(ValueError):
        payload(**overrides)


def test_submit_timeout_never_causes_second_post():
    session = Mock()
    session.post.side_effect = requests.Timeout()
    with pytest.raises(NativeH3SubmissionUnconfirmed):
        client(session).submit(payload())
    session.post.assert_called_once()


def test_query_and_download_target_original_id_without_redirects():
    session = Mock()
    receipt = Mock(status_code=200)
    receipt.json.return_value = {'id': 'video-1'}
    session.post.return_value = receipt
    result = requests.Response()
    result.status_code = 200
    result._content = b'{"status":"completed"}'
    media = Mock(status_code=200)
    session.get.side_effect = [result, media]
    native = client(session)
    video_id = native.submit(payload())
    assert native.query(video_id) == 'completed'
    assert native.open_video(video_id) is media
    base = 'https://instance-1-30011.container.x-gpu.com/v1/videos'
    assert session.post.call_args.args == (base,)
    assert [call.args for call in session.get.call_args_list] == [(base + '/video-1',), (base + '/video-1/content',)]
    for call in [session.post.call_args, *session.get.call_args_list]:
        assert call.kwargs['allow_redirects'] is False
        assert call.kwargs['headers'] == {'Authorization': 'Bearer test-inference'}
    assert session.get.call_args.kwargs['stream'] is True


def test_invalid_id_never_reaches_network():
    session = Mock()
    with pytest.raises(ValueError):
        client(session).query('../ready')
    session.get.assert_not_called()
