import sys
from types import SimpleNamespace

import pytest

from src.apps.comic_gen.llm_adapter import LLMAdapter


@pytest.fixture
def clients(monkeypatch):
    created = []

    def create(**kwargs):
        client = SimpleNamespace(settings=kwargs)
        created.append(client)
        return client

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=create))
    return created


def test_explicit_dashscope_clients_keep_their_own_credentials_and_endpoints(monkeypatch, clients):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "ambient-example-key")
    first = LLMAdapter(env={"DASHSCOPE_API_KEY": "first-example-key", "DASHSCOPE_BASE_URL": "https://a.example.invalid/"})
    second = LLMAdapter(env={"DASHSCOPE_API_KEY": "second-example-key", "DASHSCOPE_BASE_URL": "https://b.example.invalid"})
    assert first.is_configured and second.is_configured
    assert first.provider == second.provider == "dashscope"
    first_client = first._get_client()
    second_client = second._get_client()
    assert first._get_client() is first_client
    assert first_client.settings == {"api_key": "first-example-key", "base_url": "https://a.example.invalid/compatible-mode/v1"}
    assert second_client.settings == {"api_key": "second-example-key", "base_url": "https://b.example.invalid/compatible-mode/v1"}
    assert len(clients) == 2


@pytest.mark.parametrize("env", [{}, {"LLM_PROVIDER": "openai"}, {"DASHSCOPE_API_KEY": ""}])
def test_empty_explicit_credentials_cannot_fall_back_to_sdk_environment(monkeypatch, clients, env):
    monkeypatch.setenv("OPENAI_API_KEY", "ambient-openai-example")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "ambient-dashscope-example")
    adapter = LLMAdapter(env=env)
    assert not adapter.is_configured
    with pytest.raises(RuntimeError, match="configured"):
        adapter._get_client()
    assert clients == []


def test_explicit_openai_configuration_is_snapshotted_before_client_creation(monkeypatch, clients):
    monkeypatch.setenv("OPENAI_MODEL", "ambient-model")
    config = {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "owned-example-key", "OPENAI_BASE_URL": "https://owned.example.invalid/v1", "OPENAI_MODEL": "owned-model"}
    adapter = LLMAdapter(env=config)
    config.update(OPENAI_API_KEY="changed-example-key", OPENAI_MODEL="changed-model")
    assert adapter._get_default_model() == "owned-model"
    assert adapter._get_client().settings == {"api_key": "owned-example-key", "base_url": "https://owned.example.invalid/v1"}


def test_explicit_openai_defaults_do_not_borrow_ambient_values(monkeypatch, clients):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://ambient.example.invalid")
    monkeypatch.setenv("OPENAI_MODEL", "ambient-model")
    adapter = LLMAdapter(env={"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "owned-example-key"})
    assert adapter._get_default_model() == "gpt-4o"
    assert adapter._get_client().settings["base_url"] == "https://api.openai.com/v1"


def test_standalone_constructor_retains_environment_compatibility(monkeypatch, clients):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "standalone-example-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://standalone.example.invalid/v1")
    monkeypatch.setenv("OPENAI_MODEL", "standalone-model")
    adapter = LLMAdapter()
    assert adapter.is_configured
    assert adapter._get_default_model() == "standalone-model"
    assert adapter._get_client().settings == {"api_key": "standalone-example-key", "base_url": "https://standalone.example.invalid/v1"}


def test_shared_adapter_never_reuses_a_user_client(clients):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    adapter = LLMAdapter(env={"DASHSCOPE_API_KEY": "platform-key"})
    platform = adapter._get_client()
    barrier = Barrier(2)

    def get_user_client(secret, concurrent=False):
        token = bind_provider_credential({"provider": "dashscope", "secret": secret})
        try:
            if concurrent:
                barrier.wait(timeout=5)
            return adapter._get_client()
        finally:
            reset_provider_credential(token)

    first = get_user_client("first-user")
    second = get_user_client("second-user")
    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(get_user_client, secret, True) for secret in ("third-user", "fourth-user")]
        third, fourth = [future.result(timeout=6) for future in futures]
    assert [client.settings["api_key"] for client in (first, second, third, fourth)] == ["first-user", "second-user", "third-user", "fourth-user"]
    assert adapter._get_client() is platform


def test_dashscope_access_denied_is_sanitized_and_not_retried(monkeypatch):
    from unittest.mock import Mock

    class Denied(Exception):
        status_code = 400

    create = Mock(side_effect=Denied("Access denied for test-secret"))
    adapter = LLMAdapter(env={"DASHSCOPE_API_KEY": "test-secret"})
    monkeypatch.setattr(adapter, "_get_client", lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    with pytest.raises(RuntimeError, match="服务地域") as exc:
        adapter.chat([{"role": "user", "content": "test"}])
    assert "test-secret" not in str(exc.value)
    create.assert_called_once()


def test_dashscope_arrearage_is_reported_without_fallback(monkeypatch):
    from unittest.mock import Mock

    class Arrears(Exception):
        status_code = 400
        body = {"error": {"code": "Arrearage", "message": "Access denied"}}

    create = Mock(side_effect=Arrears("Access denied for test-secret: Arrearage"))
    adapter = LLMAdapter(env={"DASHSCOPE_API_KEY": "test-secret"})
    monkeypatch.setattr(adapter, "_get_client", lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    with pytest.raises(RuntimeError, match="欠费") as exc:
        adapter.chat([{"role": "user", "content": "test"}])
    assert "Arrearage" in str(exc.value)
    assert "服务地域" not in str(exc.value)
    assert "test-secret" not in str(exc.value)
    create.assert_called_once()


def test_byok_without_matching_provider_cannot_use_cached_platform_client(clients):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    adapter = LLMAdapter(env={"DASHSCOPE_API_KEY": "platform-key"})
    platform = adapter._get_client()
    billing = bind_compute_billing({"mode": "byok"})
    credential = bind_provider_credential({"provider": "openai", "secret": "other-provider-key"})
    try:
        assert not adapter.is_configured
        with pytest.raises(RuntimeError, match="selected provider"):
            adapter._get_client()
    finally:
        reset_provider_credential(credential)
        reset_compute_billing(billing)
    assert adapter._get_client() is platform
    assert len(clients) == 1
