"""MiniMax TTS voice catalog, preparation, credentials and preview transport."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from src.apps.comic_gen import api, pipeline as module
from src.apps.comic_gen.audio import AudioGenerator
from src.apps.atelier.tts_commands import list_builtin_tts_voices
from src.audio.tts import MINIMAX_VOICES, TTSProcessor, describe_tts_error


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


@pytest.fixture
def minimax_transport(monkeypatch):
    state = SimpleNamespace(calls=[], responses=[])

    def post(url, **kwargs):
        state.calls.append((url, kwargs))
        outcome = state.responses.pop(0) if state.responses else None
        if isinstance(outcome, Exception):
            raise outcome
        if outcome is not None:
            return outcome
        return FakeResponse(payload={
            "data": {"audio": b"minimax-mp3".hex(), "status": 2},
            "extra_info": {"audio_format": "mp3", "audio_size": len(b"minimax-mp3")},
            "trace_id": "minimax-trace-1",
            "base_resp": {"status_code": 0, "status_msg": "success"},
        })

    monkeypatch.setattr("requests.post", post)
    return state


def test_minimax_voices_are_exposed_to_studio_but_not_atelier():
    generator = AudioGenerator({}, env={"DASHSCOPE_API_KEY": "offline-key"})
    voices = generator.get_available_voices()
    minimax = {voice["id"]: voice for voice in voices if voice["family"] == "minimax"}

    assert "male-qn-qingse" in minimax
    assert "female-shaonv" in minimax
    assert "Chinese (Mandarin)_Gentleman" in minimax
    assert minimax["male-qn-qingse"]["origin"] == "system"
    assert minimax["male-qn-qingse"]["model"] == "speech-2.8-hd"
    assert minimax["male-qn-qingse"]["featured"] is True
    assert len(minimax) == len(MINIMAX_VOICES) >= 300
    assert sum(1 for voice in minimax.values() if voice["featured"]) == 46
    assert minimax["Portuguese_SentimentalLady"]["featured"] is False
    assert minimax["Portuguese_SentimentalLady"]["lang_primary"] == "pt"
    assert any(voice["dialect"] == "cantonese" for voice in minimax.values())

    atelier_voices = list_builtin_tts_voices()
    assert all(voice["family"] in ("cosyvoice", "qwen3") for voice in atelier_voices)
    assert all(voice["id"] not in MINIMAX_VOICES for voice in atelier_voices)


def test_minimax_prepare_maps_audio_parameters():
    processor = TTSProcessor(env={"MINIMAX_API_KEY": "platform-minimax-key"})
    prepared = processor.prepare(
        "你好", voice="female-shaonv", speech_rate=1.25, pitch_rate=2.0,
        volume=50, instructions="温柔地说",
    )

    assert prepared.family == "minimax"
    assert prepared.model == "speech-2.8-hd"
    assert prepared.voice == "female-shaonv"
    assert prepared.sdk_kwargs() == {
        "model": "speech-2.8-hd",
        "voice": "female-shaonv",
        "text": "你好",
        "speed": 1.25,
        "vol": 1.0,
        "pitch": 12,
    }
    assert [(notice.field, notice.reason) for notice in prepared.unsupported] == [
        ("instructions", "transport_not_supported"),
    ]

    clamped = processor.prepare(
        "你好", voice="male-qn-qingse", speech_rate=3.0, pitch_rate=4.0, volume=0,
    )
    assert clamped.sdk_kwargs()["speed"] == 2.0
    assert clamped.sdk_kwargs()["pitch"] == 12
    assert clamped.sdk_kwargs()["vol"] == 0.1
    assert {notice.field for notice in clamped.adjustments} == {"speech_rate", "pitch_rate", "volume"}


def test_minimax_execute_posts_t2a_v2_and_writes_audio(minimax_transport, tmp_path):
    processor = TTSProcessor(env={"MINIMAX_API_KEY": "platform-minimax-key"})
    output = tmp_path / "voice.mp3"

    result = processor.synthesize(
        "请选择音色", str(output), voice="male-qn-qingse",
        speech_rate=1.2, volume=50,
    )

    assert result == (str(output), 0.0, "minimax-trace-1")
    assert output.read_bytes() == b"minimax-mp3"
    assert len(minimax_transport.calls) == 1
    url, kwargs = minimax_transport.calls[0]
    assert url == "https://api.minimaxi.com/v1/t2a_v2"
    assert kwargs["headers"] == {
        "Authorization": "Bearer platform-minimax-key",
        "Content-Type": "application/json",
    }
    body = kwargs["json"]
    assert body == {
        "model": "speech-2.8-hd",
        "text": "请选择音色",
        "stream": False,
        "output_format": "hex",
        "voice_setting": {
            "voice_id": "male-qn-qingse",
            "speed": 1.2,
            "vol": 1.0,
            "pitch": 0,
        },
        "audio_setting": {
            "sample_rate": 32000,
            "bitrate": 128000,
            "format": "mp3",
            "channel": 1,
        },
    }
    assert kwargs["timeout"] == 60


def test_minimax_execute_uses_byok_personal_key_without_platform_fallback(minimax_transport, tmp_path):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    processor = TTSProcessor(env={"MINIMAX_API_KEY": "platform-minimax-key"})
    billing_token = bind_compute_billing({"mode": "byok"})
    credential_token = bind_provider_credential({"provider": "minimax", "secret": "user-minimax-key"})
    try:
        prepared = processor.prepare("你好", voice="female-shaonv")
        result = processor.execute(prepared, str(tmp_path / "byok.mp3"))
    finally:
        reset_provider_credential(credential_token)
        reset_compute_billing(billing_token)

    assert result[0].endswith("byok.mp3")
    assert minimax_transport.calls[0][1]["headers"]["Authorization"] == "Bearer user-minimax-key"
    assert "platform-minimax-key" not in json.dumps(minimax_transport.calls[0][1])


def test_minimax_execute_rejects_missing_byok_credential_before_provider_call(minimax_transport, tmp_path):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    processor = TTSProcessor(env={"MINIMAX_API_KEY": "platform-minimax-key"})
    billing_token = bind_compute_billing({"mode": "byok"})
    credential_token = bind_provider_credential({"provider": "dashscope", "secret": "user-dashscope-key"})
    try:
        prepared = processor.prepare("你好", voice="female-shaonv")
        with pytest.raises(RuntimeError) as exc:
            processor.execute(prepared, str(tmp_path / "missing.mp3"))
    finally:
        reset_provider_credential(credential_token)
        reset_compute_billing(billing_token)

    assert minimax_transport.calls == []
    message = describe_tts_error(exc.value)
    assert "MiniMax 个人凭证" in message
    assert "不会回退平台 Key" in message
    assert "platform-minimax-key" not in message


@pytest.mark.parametrize(("status_code", "base_resp", "expected"), [
    (200, {"status_code": 1008, "status_msg": "insufficient balance"}, "余额不足"),
    (200, {"status_code": 1004, "status_msg": "authentication failed"}, "凭证无效"),
    (200, {"status_code": 1002, "status_msg": "rate limit exceeded"}, "频繁"),
    (401, None, "凭证无效"),
    (429, None, "频繁"),
])
def test_minimax_errors_are_actionable(minimax_transport, tmp_path, status_code, base_resp, expected):
    payload = {"base_resp": base_resp} if base_resp is not None else None
    minimax_transport.responses = [
        FakeResponse(status_code=status_code, payload=payload, text="provider error")
        for _ in range(5)
    ]
    processor = TTSProcessor(env={"MINIMAX_API_KEY": "sk-cp-subscription-key"})
    prepared = processor.prepare("你好", voice="female-shaonv")

    with pytest.raises(RuntimeError) as exc:
        processor.execute(prepared, str(tmp_path / "error.mp3"))

    message = describe_tts_error(exc.value)
    assert "MiniMax" in message
    assert expected in message
    assert "sk-cp-subscription-key" not in message


def test_minimax_subscription_key_falls_back_to_international_endpoint(minimax_transport, tmp_path):
    minimax_transport.responses = [
        FakeResponse(status_code=401, payload=None, text="unauthorized"),
        FakeResponse(payload={
            "data": {"audio": b"fallback-audio".hex(), "status": 2},
            "trace_id": "fallback-trace",
            "base_resp": {"status_code": 0, "status_msg": "success"},
        }),
    ]
    processor = TTSProcessor(env={"MINIMAX_API_KEY": "sk-cp-subscription-key"})
    prepared = processor.prepare("你好", voice="female-shaonv")

    result = processor.execute(prepared, str(tmp_path / "fallback.mp3"))

    assert result[0].endswith("fallback.mp3")
    assert [call[0] for call in minimax_transport.calls] == [
        "https://api.minimaxi.com/v1/t2a_v2",
        "https://api.minimax.io/v1/t2a_v2",
    ]


@pytest.fixture
def preview_client(tmp_path, monkeypatch, minimax_transport):
    for name in ("AssetGenerator", "StoryboardGenerator", "VideoGenerator", "ExportManager"):
        monkeypatch.setattr(module, name, Mock())
    monkeypatch.setenv("DASHSCOPE_API_KEY", "offline-dashscope-key")
    monkeypatch.setenv("MINIMAX_API_KEY", "offline-minimax-key")
    item = module.ComicGenPipeline(data_dir=tmp_path / "data", script_processor=Mock())
    try:
        with TestClient(api.create_app(data_dir=item.data_dir, load_config=False, pipeline_instance=item)) as client:
            yield client, item
    finally:
        item.close()


def test_voice_preview_uses_minimax_voice_and_returns_cached_audio(preview_client, minimax_transport):
    client, item = preview_client
    response = client.post("/voice/preview", json={
        "voice_id": "Chinese (Mandarin)_Gentleman",
        "text": "请选择音色",
    })

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["cached"] is False
    assert payload["url"].startswith("cache/voice_preview/")
    assert payload["url"].endswith("?v=2")
    assert Path(item.data_dir, payload["url"].split("?", 1)[0]).read_bytes() == b"minimax-mp3"
    media = client.get(f"/files/{payload['url']}")
    assert media.status_code == 200, media.text
    assert media.content == b"minimax-mp3"
    assert len(minimax_transport.calls) == 1
    assert minimax_transport.calls[0][0] == "https://api.minimaxi.com/v1/t2a_v2"
    assert minimax_transport.calls[0][1]["json"]["voice_setting"]["voice_id"] == "Chinese (Mandarin)_Gentleman"

    cached = client.post("/voice/preview", json={
        "voice_id": "Chinese (Mandarin)_Gentleman",
        "text": "请选择音色",
    })
    assert cached.status_code == 200
    assert cached.json()["cached"] is True
    assert len(minimax_transport.calls) == 1


def test_voice_catalog_library_exposes_non_featured_voices_and_previews_them(preview_client, minimax_transport):
    client, _item = preview_client
    catalog = client.get("/voices")
    assert catalog.status_code == 200, catalog.text
    minimax = {
        voice["id"]: voice
        for voice in catalog.json()
        if voice.get("family") == "minimax"
    }
    assert len(minimax) == len(MINIMAX_VOICES) >= 300
    assert sum(1 for voice in minimax.values() if voice.get("featured")) == 46
    library_voice = minimax["Portuguese_SentimentalLady"]
    assert library_voice["featured"] is False
    assert library_voice["lang_primary"] == "pt"

    response = client.post("/voice/preview", json={
        "voice_id": "Portuguese_SentimentalLady",
        "text": "Olá, esta é uma prévia de voz.",
    })
    assert response.status_code == 200, response.text
    assert response.json()["url"].startswith("cache/voice_preview/")
    assert len(minimax_transport.calls) == 1
    assert minimax_transport.calls[0][1]["json"]["voice_setting"]["voice_id"] == "Portuguese_SentimentalLady"
