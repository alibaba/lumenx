import sys
from types import SimpleNamespace

import pytest

from src.apps.comic_gen.llm_adapter import LLMAdapter


class FakeOpenAI:
    created = []
    responses = []
    requests = []

    def __init__(self, **kwargs):
        self.settings = kwargs
        self.options = {}
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        type(self).created.append(self)

    def with_options(self, **kwargs):
        self.options.update(kwargs)
        return self

    def _create(self, **kwargs):
        type(self).requests.append(kwargs)
        outcome = type(self).responses.pop(0) if type(self).responses else None
        if isinstance(outcome, Exception):
            raise outcome
        return outcome or SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="MiniMax reply"))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=4, total_tokens=14),
            model=kwargs["model"],
        )


@pytest.fixture
def fake_openai(monkeypatch):
    FakeOpenAI.created = []
    FakeOpenAI.responses = []
    FakeOpenAI.requests = []
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    return FakeOpenAI


def test_minimax_model_routes_with_provider_metadata_and_reservation(monkeypatch, fake_openai):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.token_usage import bind_token_usage_recorder, reset_token_usage_recorder

    reservations = []
    settled = []
    usage_events = []

    def reserve(provider, model, prompt_tokens, completion_tokens, generation_id, key):
        reservations.append((provider, model, prompt_tokens, completion_tokens))
        return {"reservation_id": "res-1"}

    def settle(reservation_id, provider, model, prompt_tokens, completion_tokens):
        settled.append((reservation_id, provider, model, prompt_tokens, completion_tokens))

    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "minimax-platform-key"})
    assert not adapter.is_configured
    assert adapter.is_model_configured("MiniMax-M4")

    billing_token = bind_compute_billing({"mode": "platform_credits", "reserve": reserve, "settle": settle, "release": lambda _rid: None})
    usage_token = bind_token_usage_recorder(usage_events.append)
    try:
        result = adapter.chat([{"role": "user", "content": "hello"}], model="MiniMax-M4", timeout=30.0)
    finally:
        reset_token_usage_recorder(usage_token)
        reset_compute_billing(billing_token)

    assert result == "MiniMax reply"
    assert fake_openai.created[0].settings == {
        "api_key": "minimax-platform-key",
        "base_url": "https://api.minimaxi.chat/v1",
    }
    assert fake_openai.created[0].options["timeout"] == 30.0
    assert fake_openai.requests[0]["model"] == "MiniMax-M4"
    assert "extra_body" not in fake_openai.requests[0]
    assert reservations == [("minimax", "MiniMax-M4", 2, 1024)]
    assert settled == [("res-1", "minimax", "MiniMax-M4", 10, 4)]
    assert usage_events[0]["provider"] == "minimax"
    assert usage_events[0]["requested_model"] == "MiniMax-M4"


def test_minimax_subscription_key_falls_back_on_auth_failure(fake_openai):
    class Unauthorized(Exception):
        status_code = 401

    fake_openai.responses = [Unauthorized("bad endpoint"), SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="fallback ok"))],
        usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, total_tokens=2),
        model="MiniMax-M4",
    )]
    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "sk-cp-subscription-example"})
    assert adapter.chat([{"role": "user", "content": "hello"}], model="MiniMax-M4") == "fallback ok"
    assert [client.settings["base_url"] for client in fake_openai.created] == [
        "https://api.minimaxi.com/v1",
        "https://api.minimax.io/v1",
    ]


def test_minimax_custom_base_url_and_provider_prefix_are_normalized(fake_openai):
    adapter = LLMAdapter(env={
        "MINIMAX_API_KEY": "standard-key",
        "MINIMAX_BASE_URL": "https://proxy.example.invalid/api/",
    })
    assert adapter.chat([{"role": "user", "content": "hello"}], model="minimax/minimax-m4-highspeed") == "MiniMax reply"
    assert fake_openai.created[0].settings["base_url"] == "https://proxy.example.invalid/api/v1"
    assert fake_openai.requests[0]["model"] == "MiniMax-M4-Highspeed"


def test_minimax_byok_credential_isolated_from_platform_key(fake_openai):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "platform-key"})
    platform = adapter._get_minimax_client("platform-key", "https://api.minimaxi.chat/v1", None)
    billing_token = bind_compute_billing({"mode": "byok"})
    user_token = bind_provider_credential({"provider": "minimax", "secret": "user-minimax-key"})
    try:
        assert adapter.is_model_configured("MiniMax-M4")
        assert adapter.chat([{"role": "user", "content": "hello"}], model="MiniMax-M4") == "MiniMax reply"
    finally:
        reset_provider_credential(user_token)
        reset_compute_billing(billing_token)
    user_client = fake_openai.created[-1]
    assert user_client.settings["api_key"] == "user-minimax-key"
    assert user_client is not platform
    assert adapter._get_minimax_client("platform-key", "https://api.minimaxi.chat/v1", None) is platform


def test_minimax_byok_default_routes_model_less_calls_without_dashscope(fake_openai):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    adapter = LLMAdapter(env={
        "DASHSCOPE_API_KEY": "platform-dashscope-key",
        "MINIMAX_API_KEY": "platform-minimax-key",
    })
    billing_token = bind_compute_billing({"mode": "byok"})
    user_token = bind_provider_credential({"provider": "minimax", "secret": "user-minimax-key"})
    try:
        assert adapter.is_configured
        assert adapter._get_default_model() == "MiniMax-M4"
        assert not adapter.is_model_configured("qwen3.7-plus")
        with pytest.raises(RuntimeError, match="selected provider"):
            adapter._get_client()
        assert adapter.chat([{"role": "user", "content": "hello"}]) == "MiniMax reply"
    finally:
        reset_provider_credential(user_token)
        reset_compute_billing(billing_token)
    user_client = fake_openai.created[-1]
    assert user_client.settings["api_key"] == "user-minimax-key"
    assert fake_openai.requests[0]["model"] == "MiniMax-M4"
    assert "extra_body" not in fake_openai.requests[0]


def test_script_processor_parse_novel_explains_byok_mismatch_for_explicit_minimax_model(tmp_path, fake_openai):
    from src.apps.comic_gen.llm import ScriptProcessor
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    processor = ScriptProcessor(
        output_root=str(tmp_path),
        env={"DASHSCOPE_API_KEY": "platform-dashscope-key", "MINIMAX_API_KEY": "platform-minimax-key"},
    )
    billing_token = bind_compute_billing({"mode": "byok"})
    user_token = bind_provider_credential({"provider": "dashscope", "secret": "user-dashscope-key"})
    try:
        with pytest.raises(ValueError, match="BYOK") as exc:
            processor.parse_novel("项羽的一生", "项羽，名籍，字羽。", model="DeepSeek-Flash")
    finally:
        reset_provider_credential(user_token)
        reset_compute_billing(billing_token)
    assert "MiniMax 个人凭证" in str(exc.value)
    assert fake_openai.created == []


@pytest.mark.parametrize(("analysis_model", "expected_model"), [(None, "MiniMax-M4"), ("DeepSeek-Flash", "DeepSeek-Flash")])
def test_script_processor_parse_novel_uses_enabled_minimax_byok_credential(tmp_path, fake_openai, analysis_model, expected_model):
    import json

    from src.apps.comic_gen.llm import ScriptProcessor
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    processor = ScriptProcessor(
        output_root=str(tmp_path),
        env={"DASHSCOPE_API_KEY": "platform-dashscope-key", "MINIMAX_API_KEY": "platform-minimax-key"},
    )
    fake_openai.responses = [SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({
            "characters": [{"id": "char_1", "name": "项羽", "description": "西楚霸王"}],
            "scenes": [],
            "props": [],
        })))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=8, total_tokens=18),
        model=expected_model,
    )]
    billing_token = bind_compute_billing({"mode": "byok"})
    user_token = bind_provider_credential({"provider": "minimax", "secret": "user-minimax-key"})
    try:
        assert processor.is_configured
        if analysis_model:
            script = processor.parse_novel("项羽的一生", "项羽，名籍，字羽。", model=analysis_model)
        else:
            script = processor.parse_novel("项羽的一生", "项羽，名籍，字羽。")
    finally:
        reset_provider_credential(user_token)
        reset_compute_billing(billing_token)
    assert script.characters[0].name == "项羽"
    assert fake_openai.created[-1].settings["api_key"] == "user-minimax-key"
    assert fake_openai.requests[0]["model"] == expected_model


def test_minimax_byok_requires_matching_credential(fake_openai):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "platform-key"})
    billing_token = bind_compute_billing({"mode": "byok"})
    credential_token = bind_provider_credential({"provider": "dashscope", "secret": "dashscope-key"})
    try:
        assert not adapter.is_model_configured("MiniMax-M4")
        with pytest.raises(RuntimeError, match="selected provider"):
            adapter.chat([{"role": "user", "content": "hello"}], model="MiniMax-M4")
    finally:
        reset_provider_credential(credential_token)
        reset_compute_billing(billing_token)
    assert fake_openai.created == []


def test_minimax_error_is_sanitized(fake_openai):
    class Denied(Exception):
        status_code = 401
        body = {"error": {"code": "invalid_api_key", "message": "denied for secret-key"}}

    fake_openai.responses = [Denied("denied for secret-key")] * 3
    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "secret-key"})
    with pytest.raises(RuntimeError, match="MiniMax Access denied") as exc:
        adapter.chat([{"role": "user", "content": "hello"}], model="MiniMax-M4")
    assert "secret-key" not in str(exc.value)


def test_deepseek_flash_is_routed_through_minimax_platform(fake_openai):
    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "minimax-platform-key"})
    assert adapter.is_model_configured("DeepSeek-Flash")
    assert adapter.is_model_configured("minimax/deepseek-v4.1-flash-1214")
    assert adapter.normalize_model("deepseek-flash") == "DeepSeek-Flash"
    assert adapter.normalize_model("minimax/deepseek-v4.1-flash-1214") == "DeepSeek-Flash"

    assert adapter.chat([{"role": "user", "content": "hello"}], model="DeepSeek-Flash") == "MiniMax reply"
    assert fake_openai.created[0].settings == {
        "api_key": "minimax-platform-key",
        "base_url": "https://api.minimaxi.com/v1",
    }
    assert fake_openai.requests[0]["model"] == "DeepSeek-Flash"
    assert "extra_body" not in fake_openai.requests[0]


def test_minimax_missing_credential_detail_explains_byok_provider_mismatch():
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    adapter = LLMAdapter(env={"MINIMAX_API_KEY": "platform-key"})
    billing_token = bind_compute_billing({"mode": "byok"})
    credential_token = bind_provider_credential({"provider": "dashscope", "secret": "dashscope-key"})
    try:
        assert not adapter.is_model_configured("DeepSeek-Flash")
        detail = adapter.missing_credential_detail("DeepSeek-Flash")
    finally:
        reset_provider_credential(credential_token)
        reset_compute_billing(billing_token)
    assert "BYOK" in detail
    assert "dashscope" in detail
    assert "MiniMax 个人凭证" in detail
    assert "平台积分" in detail


def test_minimax_missing_credential_detail_points_to_platform_key():
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing

    adapter = LLMAdapter(env={})
    billing_token = bind_compute_billing({"mode": "platform_credits"})
    try:
        assert not adapter.is_model_configured("DeepSeek-Flash")
        detail = adapter.missing_credential_detail("DeepSeek-Flash")
    finally:
        reset_compute_billing(billing_token)
    assert "MINIMAX_API_KEY" in detail
    assert "平台" in detail
