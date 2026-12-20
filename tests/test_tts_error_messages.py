"""TTS failures surface actionable causes instead of raw WebSocket errors."""
from types import SimpleNamespace
from unittest.mock import Mock

import dashscope
import pytest
from dashscope.audio.tts_v2 import SpeechSynthesizer
from fastapi.testclient import TestClient

from src.apps.comic_gen import api, pipeline as module
from src.audio.tts import TTSProcessor, describe_tts_error


@pytest.mark.parametrize(("raw", "expected_fragments"), [
    (
        "Request failed, request_id: 084354ec, http_code: 44 error_name: Arrearage, "
        "error_message: Access denied, please make sure your account is in good standing.",
        ("欠费", "Arrearage", "DASHSCOPE_API_KEY"),
    ),
    (
        "Request failed, request_id: ee4e2be8, http_code: 44 error_name: AccessDenied.Unpurchased, "
        "error_message: Access to model denied.",
        ("未开通", "语音模型"),
    ),
    (
        "WebSocket connection is not established or has been closed. "
        "Please call connect() first and ensure the connection is active.",
        ("连接失败", "DASHSCOPE_API_KEY", "账户状态"),
    ),
    (
        "Request failed, request_id: 1234, http_code: 401 error_name: InvalidApiKey",
        ("API Key 无效", "DASHSCOPE_API_KEY"),
    ),
])
def test_describe_tts_error_maps_provider_failures_without_echoing_request_details(raw, expected_fragments):
    message = describe_tts_error(RuntimeError(raw))

    for fragment in expected_fragments:
        assert fragment in message
    assert raw not in message
    assert "request_id" not in message


def test_describe_tts_error_preserves_unknown_message():
    assert describe_tts_error(RuntimeError("unexpected provider response")) == "unexpected provider response"


@pytest.fixture
def preview_client(tmp_path, monkeypatch):
    for name in ("AssetGenerator", "StoryboardGenerator", "VideoGenerator", "ExportManager"):
        monkeypatch.setattr(module, name, Mock())
    monkeypatch.setenv("DASHSCOPE_API_KEY", "offline-key")

    def failing_call(_synthesizer, _text):
        raise RuntimeError(
            "Request failed, request_id: 084354ec, http_code: 44 error_name: Arrearage, "
            "error_message: Access denied, please make sure your account is in good standing."
        )

    monkeypatch.setattr(SpeechSynthesizer, "call", failing_call)
    item = module.ComicGenPipeline(data_dir=tmp_path / "data", script_processor=Mock())
    try:
        with TestClient(api.create_app(data_dir=item.data_dir, load_config=False, pipeline_instance=item)) as client:
            yield client
    finally:
        item.close()


def test_voice_preview_reports_actionable_arrearage_message(preview_client):
    response = preview_client.post("/voice/preview", json={
        "voice_id": "longxiu_v2",
        "text": "请选择音色",
    })

    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail.startswith("TTS generation failed: ")
    assert "欠费" in detail
    assert "DASHSCOPE_API_KEY" in detail
    assert "WebSocket" not in detail
    assert "request_id" not in detail


def test_qwen3_failure_response_maps_to_actionable_arrearage_message(monkeypatch, tmp_path):
    def failing_call(**kwargs):
        return SimpleNamespace(
            status_code=400,
            code="Arrearage",
            message="Access denied, please make sure your account is in good standing.",
            request_id="sensitive-request-id",
        )

    monkeypatch.setattr(dashscope.MultiModalConversation, "call", failing_call)
    tts = TTSProcessor(env={"DASHSCOPE_API_KEY": "offline-key"})
    prepared = tts.prepare("你好", voice="Mia")

    with pytest.raises(RuntimeError) as exc:
        tts.execute(prepared, str(tmp_path / "qwen.mp3"))

    message = describe_tts_error(exc.value)
    assert "欠费" in message
    assert "Arrearage" in message
    assert "DASHSCOPE_API_KEY" in message
    assert "empty response" not in message
    assert "sensitive-request-id" not in message


def test_qwen3_empty_response_without_provider_detail_is_actionable(monkeypatch, tmp_path):
    monkeypatch.setattr(dashscope.MultiModalConversation, "call", lambda **kwargs: None)
    tts = TTSProcessor(env={"DASHSCOPE_API_KEY": "offline-key"})
    prepared = tts.prepare("你好", voice="Mia")

    with pytest.raises(RuntimeError) as exc:
        tts.execute(prepared, str(tmp_path / "qwen.mp3"))

    message = describe_tts_error(exc.value)
    assert "Qwen3" in message
    assert "未返回音频" in message
    assert "DASHSCOPE_API_KEY" in message


def test_voice_preview_reports_actionable_qwen3_arrearage_response(preview_client, monkeypatch):
    def failing_call(**kwargs):
        return SimpleNamespace(
            status_code=400,
            code="Arrearage",
            message="Access denied, please make sure your account is in good standing.",
            request_id="sensitive-request-id",
        )

    monkeypatch.setattr(dashscope.MultiModalConversation, "call", failing_call)
    response = preview_client.post("/voice/preview", json={
        "voice_id": "Mia",
        "text": "请选择音色",
    })

    assert response.status_code == 500
    detail = response.json()["detail"]
    assert detail.startswith("TTS generation failed: ")
    assert "欠费" in detail
    assert "DASHSCOPE_API_KEY" in detail
    assert "empty response" not in detail
    assert "sensitive-request-id" not in detail
