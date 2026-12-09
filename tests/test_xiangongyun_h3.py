"""Tests for Xiangongyun H3 video generation model and pipeline integration."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from src.models.factory import ModelFactory
from src.models.xiangongyun import (
    FIXTURE_MP4_PATH,
    MINIMAL_MP4_BYTES,
    XiangongyunH3Model,
)


NATIVE_ENV = {
    "XIANGONGYUN_H3_NATIVE_IMAGE_ID": "verified-image",
    "XIANGONGYUN_H3_NATIVE_PORT": "9123",
    "XIANGONGYUN_H3_NATIVE_READY_PATH": "/ready",
}


@pytest.mark.parametrize("configured", [True, False])
def test_batch_admission_is_durable_and_provider_free(monkeypatch, tmp_path, configured):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.apps.comic_gen import api
    from src.apps.comic_gen.models import Script, StoryboardFrame
    from src.apps.comic_gen.xiangongyun_scheduler import H3Queue
    from src.models import xiangongyun_manager as manager

    project_id = "h3-batch-http-test"
    frame = StoryboardFrame(id="frame_1", scene_id="", video_prompt="Continuous shot", image_url="")
    project = Script.model_construct(id=project_id, frames=[frame], video_tasks=[])
    pipeline = MagicMock()
    pipeline.get_script.return_value = project
    pipeline.read_committed_script.return_value = project
    pipeline.commit_h3_batch_members.side_effect = lambda pid, revision, members: project.video_tasks.extend(members)
    monkeypatch.setattr(api, "_runtime_uploader", lambda _: None)
    monkeypatch.setattr(api, "sign_media_refs_in_response", lambda data, *_a, **_kw: data)
    provider = MagicMock(side_effect=AssertionError("HTTP admission must not call the provider"))
    monkeypatch.setattr(manager, "XiangongyunClient", provider)
    monkeypatch.setenv("XIANGONGYUN_ACCESS_TOKEN", "fake-test-token")
    for key, value in NATIVE_ENV.items():
        if configured:
            monkeypatch.setenv(key, value)
        else:
            monkeypatch.delenv(key, raising=False)
    app = FastAPI()
    app.state.pipeline = pipeline
    path = tmp_path / "queue.sqlite3"
    app.state.h3_queue = H3Queue(path)
    app.include_router(api.router)
    client = TestClient(app)
    url = f"/projects/{project_id}/xiangongyun/batch_generate"
    request = {"client_request_id": "request-1", "items": [{"frame_id": frame.id, "duration": 15,
                "reference_image_urls": ["https://example.invalid/ref.png"]}]}
    response = client.post(url, json=request)
    provider.assert_not_called()
    if not configured:
        assert response.status_code == 422, response.text
        pipeline.commit_h3_batch_members.assert_not_called()
        return
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["instance_id"] is None and body["status"] == "queued"
    assert body["tasks"][0]["duration"] == 15
    assert body["tasks"][0]["resolution"] == "768p"
    assert body["tasks"][0]["reference_image_urls"] == ["https://example.invalid/ref.png"]
    app.state.h3_queue = H3Queue(path)
    assert client.post(url, json=request).json()["batch_id"] == body["batch_id"]
    request["items"][0]["duration"] = 14
    assert client.post(url, json=request).status_code == 409
    request["items"][0]["frame_id"] = "missing"
    assert client.post(url, json=request).status_code == 400
    pipeline.commit_h3_batch_members.assert_called_once()


def test_batch_admission_uses_active_persisted_storyboard_reference(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from src.apps.comic_gen import api
    from src.apps.comic_gen.models import Script, StoryboardFrame
    from src.apps.comic_gen.xiangongyun_scheduler import H3Queue
    from src.models import xiangongyun_manager as manager

    project_id = "h3-persisted-reference-test"
    frame = StoryboardFrame(
        id="frame_1",
        scene_id="",
        video_prompt="Continuous shot",
        image_url="",
        rendered_image_url="https://example.invalid/rendered.png",
        t2i_image_urls=["https://example.invalid/old.png", "https://example.invalid/active.png"],
        t2i_selected_index=1,
    )
    project = Script.model_construct(id=project_id, frames=[frame], video_tasks=[])
    pipeline = MagicMock()
    pipeline.get_script.return_value = project
    pipeline.read_committed_script.return_value = project
    pipeline.commit_h3_batch_members.side_effect = lambda pid, revision, members: project.video_tasks.extend(members)
    monkeypatch.setattr(api, "_runtime_uploader", lambda _: None)
    monkeypatch.setattr(api, "sign_media_refs_in_response", lambda data, *_a, **_kw: data)
    provider = MagicMock(side_effect=AssertionError("HTTP admission must not call the provider"))
    monkeypatch.setattr(manager, "XiangongyunClient", provider)
    monkeypatch.setenv("XIANGONGYUN_ACCESS_TOKEN", "fake-test-token")
    for key, value in NATIVE_ENV.items():
        monkeypatch.setenv(key, value)
    app = FastAPI()
    app.state.pipeline = pipeline
    app.state.h3_queue = H3Queue(tmp_path / "queue.sqlite3")
    app.include_router(api.router)
    response = TestClient(app).post(
        f"/projects/{project_id}/xiangongyun/batch_generate",
        json={"client_request_id": "request-persisted-reference", "items": [{
            "frame_id": frame.id, "duration": 5, "model": "xiangongyun-h3-r2v",
            "generation_mode": "r2v", "reference_image_urls": [],
        }]},
    )

    assert response.status_code == 200, response.text
    provider.assert_not_called()
    assert response.json()["tasks"][0]["reference_image_urls"] == ["https://example.invalid/active.png"]
    assert response.json()["tasks"][0]["image_url"] == ""


def test_xiangongyun_initialization_defaults():
    model = XiangongyunH3Model({})
    assert model.access_token == ""
    assert model.endpoint == ""
    assert model.model_name == "xiangongyun-h3-i2v"
    assert model.simulate is False


def test_xiangongyun_initialization_with_env():
    env = {
        "XIANGONGYUN_ACCESS_TOKEN": "test_token_1234567890",
        "XIANGONGYUN_H3_ENDPOINT": "http://192.168.1.100:8000",
        "XIANGONGYUN_SIMULATE": "1",
    }
    model = XiangongyunH3Model({}, env=env)
    assert model.access_token == "test_token_1234567890"
    assert model.endpoint == "http://192.168.1.100:8000"
    assert model.simulate is True


def test_factory_creates_xiangongyun_model():
    for name in ("xiangongyun", "xiangongyun-h3", "xiangongyun-h3-t2v", "xiangongyun-h3-i2v", "xiangongyun-h3-r2v", "h3-video"):
        instance = ModelFactory.create_model({"model.name": name})
        assert isinstance(instance, XiangongyunH3Model)


def test_find_running_instance_endpoint_success():
    model = XiangongyunH3Model({"access_token": "management-only"}, env=NATIVE_ENV)
    inventory = MagicMock(status_code=200)
    inventory.json.return_value = {"data": {"list": [
        {"id": "other", "status": "running", "image_id": "wrong"},
        {"id": "verified", "status": "running", "image_id": "verified-image"},
    ]}}
    with patch("requests.get", side_effect=[inventory, MagicMock(status_code=200)]) as mock_get:
        assert model.find_running_instance_endpoint() == "https://verified-9123.container.x-gpu.com"
        assert mock_get.call_args.args == ("https://verified-9123.container.x-gpu.com/ready",)
        assert "headers" not in mock_get.call_args.kwargs
        assert mock_get.call_args.kwargs["allow_redirects"] is False


def test_find_running_instance_endpoint_none_when_no_token():
    model = XiangongyunH3Model({})
    assert model.find_running_instance_endpoint() is None


def test_resolve_image_input(tmp_path):
    model = XiangongyunH3Model({"output_root": str(tmp_path)})

    # Remote URL passes through
    url = "https://example.com/frame.png"
    assert model._resolve_image_input(url) == url

    # Local file gets base64 encoded
    img_file = tmp_path / "test.png"
    img_file.write_bytes(b"\x89PNG\r\n\x1a\nfakeimagebytes")
    resolved = model._resolve_image_input(str(img_file))
    assert resolved.startswith("data:image/png;base64,")


def test_generate_simulation_fallback(tmp_path):
    model = XiangongyunH3Model({}, env={"XIANGONGYUN_SIMULATE": "1"})
    output_file = tmp_path / "output.mp4"

    res_path, duration = model.generate(
        prompt="A girl smiling in the sunshine",
        output_path=str(output_file),
        duration=5,
        resolution="768p",
    )
    assert res_path == str(output_file)
    assert os.path.isfile(res_path)
    assert os.path.getsize(res_path) > 0


def test_generate_with_mock_live_endpoint(tmp_path):
    model = XiangongyunH3Model({
        "endpoint": "http://gpu-h3.local:8000",
        "access_token": "token_abc",
    })
    output_file = tmp_path / "live_output.mp4"

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "video/mp4"}
    mock_resp.content = b"\x00\x00\x00\x1cftypisom\x00\x00\x02\x00isomiso2mp41\x00\x00\x00\x08free"

    with patch("requests.post", return_value=mock_resp) as mock_post:
        res_path, duration = model.generate(
            prompt="Close-up of a character speaking",
            output_path=str(output_file),
            img_url="https://example.com/first.png",
            duration=6,
            resolution="768p",
            audio=True,
            generation_mode="i2v",
        )
        assert res_path == str(output_file)
        assert os.path.isfile(res_path)
        assert output_file.read_bytes() == mock_resp.content

        # Verify POST payload
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        payload = call_kwargs["json"]
        assert payload["prompt"] == "Close-up of a character speaking"
        assert payload["image"] == "https://example.com/first.png"
        assert payload["duration"] == 6
        assert payload["audio"] is True
        assert call_kwargs["headers"]["Authorization"] == "Bearer token_abc"


def test_generate_live_r2v_mode(tmp_path):
    model = XiangongyunH3Model({
        "endpoint": "http://gpu-h3.local:8000",
    })
    output_file = tmp_path / "r2v_output.mp4"

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_json = {
        "status": "completed",
        "video_url": "https://storage.example.com/video.mp4",
    }
    mock_resp.json.return_value = mock_json
    mock_resp.content = json.dumps(mock_json).encode()

    mock_dl_resp = MagicMock()
    mock_dl_resp.status_code = 200
    mock_dl_resp.content = b"\x00\x00\x00\x1cftypisom\x00\x00\x02\x00isomiso2mp41\x00\x00\x00\x08free"

    with patch("requests.post", return_value=mock_resp) as mock_post, \
         patch("requests.get", return_value=mock_dl_resp) as mock_get:
        res_path, duration = model.generate(
            prompt="Two characters talking",
            output_path=str(output_file),
            generation_mode="r2v",
            ref_image_urls=["https://example.com/char1.png", "https://example.com/scene.png"],
        )
        assert res_path == str(output_file)
        assert os.path.isfile(res_path)

        call_kwargs = mock_post.call_args[1]
        payload = call_kwargs["json"]
        assert payload["generation_mode"] == "r2v"
        assert payload["reference_images"] == ["https://example.com/char1.png", "https://example.com/scene.png"]


def test_generate_http_error_raises_runtime_error(tmp_path):
    model = XiangongyunH3Model({"endpoint": "http://gpu-h3.local:8000"})
    output_file = tmp_path / "error_output.mp4"

    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_resp.text = "Internal GPU Out of Memory"

    with patch("requests.post", return_value=mock_resp):
        with pytest.raises(RuntimeError, match="H3 生成结果未知.*HTTP 500"):
            model.generate(prompt="Fail prompt", output_path=str(output_file))


@pytest.mark.parametrize("actual, expected_status", [(15, "completed"), (4, "failed")])
def test_pipeline_process_xiangongyun_video_task(tmp_path, monkeypatch, actual, expected_status):
    import subprocess
    from unittest.mock import Mock
    from src.utils.media_probe import get_ffmpeg_path
    from src.apps.comic_gen import pipeline as module
    from src.apps.comic_gen.models import Character, Scene, Script, StoryboardFrame, VideoTask

    for name in ("AssetGenerator", "StoryboardGenerator", "AudioGenerator", "ExportManager"):
        monkeypatch.setattr(module, name, Mock())

    pipe = module.ComicGenPipeline(data_dir=tmp_path / "data", script_processor=Mock(), warmup_demucs=False)
    image = pipe.data_dir / "uploads/source.png"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b"\x89PNG\r\n\x1a\nfakeimage")

    task = VideoTask(
        id="task_xgy_1",
        project_id="proj_1",
        frame_id="frame_1",
        image_url="uploads/source.png",
        prompt="A peaceful meadow swaying in the wind",
        status="pending",
        model="xiangongyun-h3-i2v",
        duration=15,
    )
    pipe.scripts["proj_1"] = Script(
        id="proj_1",
        title="project",
        original_text="source",
        created_at=1,
        updated_at=1,
        scenes=[Scene(id="scene_1", name="Meadow", description="quiet", image_url="uploads/source.png")],
        characters=[],
        frames=[StoryboardFrame(id="frame_1", scene_id="scene_1")],
        video_tasks=[task],
    )
    pipe._commit_storage("projects.json", "series.json", "library_assets.json")

    mock_xgy = MagicMock()
    def fake_generate(**kwargs):
        subprocess.run([get_ffmpeg_path() or "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=size=32x32:rate=2", "-t", str(actual), "-c:v", "mpeg4", kwargs["output_path"]], check=True)
        return kwargs["output_path"], 1.5

    mock_xgy.generate.side_effect = fake_generate
    pipe._xiangongyun_model = mock_xgy

    pipe.process_video_task("proj_1", "task_xgy_1")

    updated_script = pipe.scripts["proj_1"]
    updated_task = next(t for t in updated_script.video_tasks if t.id == "task_xgy_1")
    assert updated_task.status == expected_status
    if expected_status == "completed":
        assert updated_task.video_url.startswith("video/")
    else:
        assert "请求 15 秒，实测 4.00 秒" in updated_task.error
        assert not updated_task.video_url
    assert mock_xgy.generate.called
    call_kwargs = mock_xgy.generate.call_args[1]
    assert call_kwargs["prompt"] == "A peaceful meadow swaying in the wind"
    assert call_kwargs["duration"] == 15
    assert mock_xgy.generate.call_count == 1
    pipe.close()


def test_pipeline_create_video_task_normalizes_xiangongyun_r2v(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from src.apps.comic_gen import pipeline as module
    from src.apps.comic_gen.models import Character, Scene, Script, StoryboardFrame

    for name in ("AssetGenerator", "StoryboardGenerator", "AudioGenerator", "ExportManager"):
        monkeypatch.setattr(module, name, Mock())

    pipe = module.ComicGenPipeline(data_dir=tmp_path / "data", script_processor=Mock(), warmup_demucs=False)
    image = pipe.data_dir / "uploads/source.png"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(b"\x89PNG\r\n\x1a\nfakeimage")

    pipe.scripts["proj_2"] = Script(
        id="proj_2",
        title="project",
        original_text="source",
        created_at=1,
        updated_at=1,
        scenes=[Scene(id="scene_2", name="Meadow", description="quiet", image_url="uploads/source.png")],
        characters=[],
        frames=[StoryboardFrame(id="frame_2", scene_id="scene_2")],
        video_tasks=[],
    )
    pipe._commit_storage("projects.json", "series.json", "library_assets.json")

    script, task_id = pipe.create_video_task(
        script_id="proj_2",
        image_url="uploads/source.png",
        prompt="Character speaking with facial expressions",
        generation_mode="r2v",
        model="xiangongyun-h3-i2v",
        reference_image_urls=["uploads/source.png"],
    )

    task = next(t for t in script.video_tasks if t.id == task_id)
    assert task.generation_mode == "r2v"
    assert task.model == "xiangongyun-h3-r2v"
    pipe.close()


def test_playground_service_xiangongyun_dispatch(tmp_path):
    from src.apps.playground.models import GenerateRequest
    from src.apps.playground.service import PlaygroundService
    from src.apps.playground.storage import PlaygroundStorage

    storage = PlaygroundStorage(tmp_path)
    service = PlaygroundService(
        storage,
        data_dir=tmp_path,
        env={"XIANGONGYUN_SIMULATE": "1"},
    )

    # 1. T2V generation
    t2v_req = GenerateRequest(
        client_request_id="t2v-xiangongyun-1",
        mode="t2v",
        model_id="xiangongyun-h3-t2v",
        prompt="A cute cat running on the grass",
        parameters={"duration": 5, "resolution": "768p"},
        batch_size=1,
    )
    receipt = service.admit_generation(t2v_req)
    gen_id = receipt.generation.id
    service.process_generation(gen_id)

    updated = storage.get_generation(gen_id)
    assert updated.status == "completed"
    assert len(updated.outputs) == 1
    assert os.path.exists(tmp_path / updated.outputs[0].media_path)


def test_platform_binding_never_falls_back_to_global_token(monkeypatch):
    from types import SimpleNamespace
    from src.apps.comic_gen import api
    monkeypatch.setenv("XIANGONGYUN_ACCESS_TOKEN", "global-only")
    platform = MagicMock()
    platform.resolve_xiangongyun_token.return_value = None
    state = SimpleNamespace(platform_service=platform)
    request = SimpleNamespace(app=SimpleNamespace(state=state))
    monkeypatch.setattr(api, "get_request_user", lambda _: {"id": "person"})
    assert api._xiangongyun_token(request) is None
    del state.platform_service
    assert api._xiangongyun_token(request) == "global-only"
