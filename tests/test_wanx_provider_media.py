import base64
from pathlib import Path

from src.models.wanx import WanxModel


PNG_1X1_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4//8/AwAI/AL+"
    "X2VINQAAAABJRU5ErkJggg=="
)


class _FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


def _write_output_file(output_root: Path, rel_path: str, raw_bytes: bytes) -> str:
    file_path = output_root / rel_path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(raw_bytes)
    return str(file_path)


def _install_fake_requests(monkeypatch, captured):
    def fake_post(url, headers=None, json=None, timeout=None, data=None, files=None):
        if "video-synthesis" in url:
            captured["create_headers"] = dict(headers or {})
            captured["create_payload"] = json
            return _FakeResponse(
                200,
                {"output": {"task_id": "task-1", "task_status": "PENDING"}},
            )
        # Keep compatibility with potential temp-upload POSTs if any test forgets to patch helper.
        if data is not None and files is not None:
            return _FakeResponse(204, {})
        return _FakeResponse(404, {"message": "unexpected URL"})

    def fake_get(url, headers=None, timeout=None, params=None):
        if "/api/v1/tasks/" in url:
            return _FakeResponse(
                200,
                {"output": {"task_status": "SUCCEEDED", "video_url": "https://example.com/out.mp4"}},
            )
        if "/api/v1/uploads" in url:
            return _FakeResponse(
                200,
                {
                    "output": {
                        "upload_host": "https://upload.example",
                        "upload_dir": "dashscope-temp/session",
                        "policy": "policy",
                        "signature": "sig",
                        "oss_access_key_id": "ak",
                    }
                },
            )
        return _FakeResponse(404, {"message": "unexpected URL"})

    monkeypatch.setattr("src.models.wanx.requests.post", fake_post)
    monkeypatch.setattr("src.models.wanx.requests.get", fake_get)
    monkeypatch.setattr("src.models.wanx.time.sleep", lambda _: None)
    monkeypatch.setattr("src.models.wanx.WanxModel._download_video", lambda self, *_: None)


def _install_fake_uploader(monkeypatch, configured: bool):
    class _FakeUploader:
        def __init__(self):
            self.is_configured = configured

        def upload_file(self, local_path, sub_path="", custom_filename=None):
            if not self.is_configured:
                return None
            filename = custom_filename or Path(local_path).name
            return f"lumenx/{sub_path.strip('/')}/{filename}".replace("//", "/")

        def sign_url_for_api(self, object_key):
            return f"https://oss.example/{object_key}"

    monkeypatch.setattr("src.models.wanx.OSSImageUploader", _FakeUploader)


class TestWanxProviderMediaIntegration:
    def test_i2v_local_image_without_oss_uses_temp_url_and_header(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
        _install_fake_uploader(monkeypatch, configured=False)
        output_root = tmp_path / "output"

        captured = {}
        _install_fake_requests(monkeypatch, captured)
        monkeypatch.setattr(
            "src.models.wanx.WanxModel._create_dashscope_temp_url",
            lambda self, local_path, model_name: "oss://dashscope-temp/image-001",
        )

        img_path = _write_output_file(output_root, "uploads/wanx_i2v_local.png", base64.b64decode(PNG_1X1_BASE64))

        model = WanxModel({"output_root": str(output_root), "params": {}})
        model.generate(
            prompt="demo",
            output_path=str(output_root / "video" / "wanx_i2v_local.mp4"),
            img_path=img_path,
            model_name="wan2.6-i2v",
        )

        assert captured["create_payload"]["input"]["img_url"] == "oss://dashscope-temp/image-001"
        assert captured["create_headers"]["X-DashScope-OssResourceResolve"] == "enable"

    def test_i2v_local_audio_without_oss_uses_temp_url_and_header(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
        _install_fake_uploader(monkeypatch, configured=False)
        output_root = tmp_path / "output"

        captured = {}
        _install_fake_requests(monkeypatch, captured)
        monkeypatch.setattr(
            "src.models.wanx.WanxModel._create_dashscope_temp_url",
            lambda self, local_path, model_name: "oss://dashscope-temp/audio-001",
        )

        img_path = _write_output_file(output_root, "uploads/wanx_i2v_audio_img.png", base64.b64decode(PNG_1X1_BASE64))
        audio_path = _write_output_file(output_root, "audio/wanx_i2v_audio.wav", b"fake-audio")

        model = WanxModel({"output_root": str(output_root), "params": {}})
        model.generate(
            prompt="demo",
            output_path=str(output_root / "video" / "wanx_i2v_audio.mp4"),
            img_path=img_path,
            model_name="wan2.6-i2v",
            audio_url=audio_path,
        )

        assert captured["create_payload"]["input"]["audio_url"] == "oss://dashscope-temp/audio-001"
        assert captured["create_headers"]["X-DashScope-OssResourceResolve"] == "enable"

    def test_r2v_local_reference_video_without_oss_uses_temp_url_and_header(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
        _install_fake_uploader(monkeypatch, configured=False)
        output_root = tmp_path / "output"

        captured = {}
        _install_fake_requests(monkeypatch, captured)
        monkeypatch.setattr(
            "src.models.wanx.WanxModel._create_dashscope_temp_url",
            lambda self, local_path, model_name: "oss://dashscope-temp/ref-video-001",
        )

        ref_video_path = _write_output_file(output_root, "video/wanx_r2v_ref.mp4", b"fake-video")

        model = WanxModel({"output_root": str(output_root), "params": {}})
        model.generate(
            prompt="demo",
            output_path=str(output_root / "video" / "wanx_r2v.mp4"),
            model_name="wan2.6-r2v",
            ref_video_urls=[ref_video_path],
            ratio="9:16",
        )

        assert captured["create_payload"]["input"]["reference_video_urls"] == [
            "oss://dashscope-temp/ref-video-001"
        ]
        assert captured["create_payload"]["parameters"] == {
            "duration": 5, "audio": True, "shot_type": "multi", "size": "1280*720",
        }
        assert captured["create_headers"]["X-DashScope-OssResourceResolve"] == "enable"

    def test_wan26_r2v_http_keeps_explicit_ratio_and_legacy_options(self, monkeypatch, tmp_path):
        model = WanxModel({"output_root": str(tmp_path)}, env={"DASHSCOPE_API_KEY": "test-key"})
        captured = {}
        _install_fake_requests(monkeypatch, captured)
        model._generate_wan_r2v_http(
            "demo", ["https://example.com/ref.mp4"], ratio="9:16", audio=False, shot_type="single",
        )
        assert captured["create_payload"]["parameters"] == {
            "duration": 5, "audio": False, "shot_type": "single", "ratio": "9:16",
        }

    def test_wan27_r2v_generate_posts_ordered_reference_images(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
        _install_fake_uploader(monkeypatch, configured=False)
        captured = {}
        _install_fake_requests(monkeypatch, captured)
        model = WanxModel({"output_root": str(tmp_path), "params": {}})
        refs = ["https://example.com/second.png", "https://example.com/first.png"]

        model.generate(
            prompt="Image 1 meets Image 2", output_path=str(tmp_path / "out.mp4"),
            model_name="wan2.7-r2v", ref_image_urls=refs, duration=6, ratio="9:16",
            resolution="720p", seed=0,
        )

        assert captured["create_payload"] == {
            "model": "wan2.7-r2v",
            "input": {
                "prompt": "Image 1 meets Image 2",
                "media": [{"type": "reference_image", "url": url} for url in refs],
            },
            "parameters": {"duration": 6, "resolution": "720P", "ratio": "9:16", "seed": 0},
        }

    def test_i2v_object_key_with_oss_configured_uses_signed_url(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
        _install_fake_uploader(monkeypatch, configured=True)

        captured = {}
        _install_fake_requests(monkeypatch, captured)

        output_root = tmp_path / "output"
        model = WanxModel({"output_root": str(output_root), "params": {}})
        model.generate(
            prompt="demo",
            output_path=str(output_root / "video" / "wanx_i2v_object_key.mp4"),
            img_path="lumenx/temp/i2v_input/ref.png",
            model_name="wan2.6-i2v",
        )

        assert (
            captured["create_payload"]["input"]["img_url"]
            == "https://oss.example/lumenx/temp/i2v_input/ref.png"
        )

    def test_create_dashscope_temp_url_calls_policy_and_multipart_upload(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
        local_path = _write_output_file(tmp_path / "output", "uploads/wanx_temp_upload_source.png", b"img-bytes")

        captured = {}

        def fake_get(url, params=None, headers=None, timeout=None):
            captured["policy_url"] = url
            captured["policy_params"] = dict(params or {})
            captured["policy_headers"] = dict(headers or {})
            return _FakeResponse(
                200,
                {
                    "output": {
                        "upload_host": "https://upload.example",
                        "upload_dir": "dashscope-temp/dir",
                        "policy": "policy-xyz",
                        "signature": "sig-xyz",
                        "oss_access_key_id": "ak-xyz",
                    }
                },
            )

        def fake_post(url, data=None, files=None, timeout=None, headers=None, json=None):
            captured["upload_url"] = url
            captured["upload_data"] = dict(data or {})
            captured["upload_file_name"] = files["file"][0] if files else None
            captured["upload_file_content"] = files["file"][1].read() if files else None
            return _FakeResponse(204, {})

        monkeypatch.setattr("src.models.wanx.requests.get", fake_get)
        monkeypatch.setattr("src.models.wanx.requests.post", fake_post)

        model = WanxModel({"params": {}})
        resolved = model._create_dashscope_temp_url(local_path, "wan2.6-i2v")

        assert resolved == "oss://dashscope-temp/dir/wanx_temp_upload_source.png"
        assert captured["policy_url"].endswith("/api/v1/uploads")
        assert captured["policy_params"] == {"action": "getPolicy", "model": "wan2.6-i2v"}
        assert captured["policy_headers"]["Authorization"] == "Bearer test-key"
        assert captured["upload_url"] == "https://upload.example"
        assert captured["upload_data"]["key"] == "dashscope-temp/dir/wanx_temp_upload_source.png"
        assert captured["upload_data"]["policy"] == "policy-xyz"
        assert captured["upload_data"]["signature"] == "sig-xyz"
        assert captured["upload_data"]["OSSAccessKeyId"] == "ak-xyz"
        assert captured["upload_file_name"] == "wanx_temp_upload_source.png"
        assert captured["upload_file_content"] == b"img-bytes"

    def test_sdk_dashscope_proxy_model_local_image_uses_resolved_image_value(self, monkeypatch, tmp_path):
        monkeypatch.setenv("DASHSCOPE_API_KEY", "test-key")
        _install_fake_uploader(monkeypatch, configured=False)
        output_root = tmp_path / "output"

        captured = {}

        def fake_generate_sdk(
            self,
            prompt,
            model_name,
            img_url=None,
            size="1280*720",
            duration=5,
            prompt_extend=True,
            negative_prompt=None,
            audio_url=None,
            watermark=False,
            seed=None,
            camera_motion=None,
            subject_motion=None,
        ):
            captured["model_name"] = model_name
            captured["img_url"] = img_url
            return "https://example.com/out.mp4"

        monkeypatch.setattr("src.models.wanx.WanxModel._generate_sdk", fake_generate_sdk)
        monkeypatch.setattr("src.models.wanx.WanxModel._download_video", lambda self, *_: None)

        img_path = _write_output_file(output_root, "uploads/wanx_sdk_kling_local.png", base64.b64decode(PNG_1X1_BASE64))

        model = WanxModel({"output_root": str(output_root), "params": {}})
        model.generate(
            prompt="demo",
            output_path=str(output_root / "video" / "wanx_sdk_kling_local.mp4"),
            img_path=img_path,
            model_name="kling-v1",
        )

        assert captured["model_name"] == "kling-v1"
        assert captured["img_url"].startswith("data:image/")
        assert ";base64," in captured["img_url"]
