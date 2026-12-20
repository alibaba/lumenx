"""Tests for standalone and project-scoped script rewrite endpoints."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.apps.comic_gen import api


@pytest.fixture
def rewrite_client():
    fake_script = SimpleNamespace(
        id="proj-1",
        owner_user_id=None,
    )
    runtime = SimpleNamespace(
        get_script=Mock(return_value=fake_script),
    )
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.get_pipeline] = lambda: runtime
    with TestClient(app) as client:
        yield runtime, client


def test_standalone_script_rewrite_success(rewrite_client):
    _, client = rewrite_client
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter.is_configured", True), \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat", return_value="第1场 阳光洒在木桌上\n猫咪轻轻抬头。"):
        response = client.post(
            "/script/rewrite",
            json={
                "script_text": "一只猫在探店",
                "skill_prompt": "优化为短剧分场规范",
            },
        )
    assert response.status_code == 200
    data = response.json()
    assert data["rewritten_text"] == "第1场 阳光洒在木桌上\n猫咪轻轻抬头。"
    assert "model" in data


def test_standalone_script_rewrite_validation_empty_text(rewrite_client):
    _, client = rewrite_client
    response = client.post(
        "/script/rewrite",
        json={
            "script_text": "   ",
            "skill_prompt": "提示词",
        },
    )
    assert response.status_code == 400
    assert "剧本内容不能为空" in response.json()["detail"]


def test_standalone_script_rewrite_validation_empty_prompt(rewrite_client):
    _, client = rewrite_client
    response = client.post(
        "/script/rewrite",
        json={
            "script_text": "一些剧本内容",
            "skill_prompt": "   ",
        },
    )
    assert response.status_code == 400
    assert "改写 Skill 指令不能为空" in response.json()["detail"]


def test_project_scoped_script_rewrite_success(rewrite_client):
    runtime, client = rewrite_client
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter.is_configured", True), \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat", return_value="```markdown\n第1场 咖啡厅\n```"):
        response = client.post(
            "/projects/proj-1/rewrite_script",
            json={
                "script_text": "原稿",
                "skill_prompt": "指令",
            },
        )
    assert response.status_code == 200
    runtime.get_script.assert_called_with("proj-1")
    assert response.json()["rewritten_text"] == "第1场 咖啡厅"


def test_project_scoped_script_rewrite_forwards_selected_model(rewrite_client):
    _, client = rewrite_client
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter.is_model_configured", return_value=True), \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat", return_value="改写结果") as chat:
        response = client.post(
            "/projects/proj-1/rewrite_script",
            json={
                "script_text": "原稿",
                "skill_prompt": "指令",
                "model": "  qwen3.6-flash  ",
            },
        )
    assert response.status_code == 200
    assert chat.call_args.kwargs["model"] == "qwen3.6-flash"
    assert response.json()["model"] == "qwen3.6-flash"


def test_script_rewrite_blank_model_falls_back_to_default(rewrite_client):
    _, client = rewrite_client
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter.is_configured", True), \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat", return_value="改写结果") as chat:
        response = client.post(
            "/script/rewrite",
            json={
                "script_text": "原稿",
                "skill_prompt": "指令",
                "model": "   ",
            },
        )
    assert response.status_code == 200
    assert chat.call_args.kwargs["model"] == "qwen3.7-plus"
    assert response.json()["model"] == "qwen3.7-plus"


def test_script_rewrite_minimax_model_forwards_normalized_model(rewrite_client):
    _, client = rewrite_client
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter.is_model_configured", return_value=True), \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat", return_value="MiniMax 改写结果") as chat:
        response = client.post(
            "/script/rewrite",
            json={
                "script_text": "原稿",
                "skill_prompt": "指令",
                "model": "minimax/minimax-m4",
            },
        )
    assert response.status_code == 200
    assert chat.call_args.kwargs["model"] == "MiniMax-M4"
    assert response.json()["model"] == "MiniMax-M4"


def test_script_rewrite_minimax_model_reports_missing_key(rewrite_client):
    _, client = rewrite_client
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter.is_model_configured", return_value=False), \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat") as chat:
        response = client.post(
            "/script/rewrite",
            json={
                "script_text": "原稿",
                "skill_prompt": "指令",
                "model": "MiniMax-M4",
            },
        )
    assert response.status_code == 502
    assert "MiniMax" in response.json()["detail"]
    chat.assert_not_called()


def test_script_rewrite_deepseek_flash_uses_minimax_configuration(rewrite_client):
    _, client = rewrite_client
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter.is_model_configured", return_value=True) as configured, \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat", return_value="DeepSeek 改写结果") as chat:
        response = client.post(
            "/script/rewrite",
            json={
                "script_text": "原稿",
                "skill_prompt": "指令",
                "model": "DeepSeek-Flash",
            },
        )
    assert response.status_code == 200
    configured.assert_called_once_with("DeepSeek-Flash")
    assert chat.call_args.kwargs["model"] == "DeepSeek-Flash"
    assert response.json()["model"] == "DeepSeek-Flash"


def test_script_rewrite_byok_mismatched_credential_explains_how_to_fix():
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    app = FastAPI()

    @app.middleware("http")
    async def bind_byok_dashscope(request, call_next):
        billing_token = bind_compute_billing({"mode": "byok"})
        credential_token = bind_provider_credential({"provider": "dashscope", "secret": "dash-key"})
        try:
            return await call_next(request)
        finally:
            reset_provider_credential(credential_token)
            reset_compute_billing(billing_token)

    app.include_router(api.router)
    app.dependency_overrides[api.get_pipeline] = lambda: SimpleNamespace(
        get_script=Mock(return_value=SimpleNamespace(id="proj-1", owner_user_id=None)),
    )
    with TestClient(app) as client:
        response = client.post(
            "/projects/proj-1/rewrite_script",
            json={"script_text": "原稿", "skill_prompt": "指令", "model": "DeepSeek-Flash"},
        )
    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "BYOK" in detail
    assert "dashscope" in detail
    assert "平台积分" in detail


def test_script_rewrite_byok_explicit_dashscope_model_reports_provider_mismatch():
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credential, reset_provider_credential

    app = FastAPI()

    @app.middleware("http")
    async def bind_byok_minimax(request, call_next):
        billing_token = bind_compute_billing({"mode": "byok"})
        credential_token = bind_provider_credential({"provider": "minimax", "secret": "minimax-key"})
        try:
            return await call_next(request)
        finally:
            reset_provider_credential(credential_token)
            reset_compute_billing(billing_token)

    app.include_router(api.router)
    with TestClient(app) as client:
        response = client.post(
            "/script/rewrite",
            json={"script_text": "原稿", "skill_prompt": "指令", "model": "qwen3.6-flash"},
        )
    assert response.status_code == 502
    detail = response.json()["detail"]
    assert "BYOK" in detail and "minimax" in detail and "dashscope" in detail
    assert "qwen3.6-flash" in detail


def test_script_rewrite_platform_missing_dashscope_key_is_explicit(rewrite_client):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing

    app = FastAPI()

    @app.middleware("http")
    async def bind_platform(request, call_next):
        token = bind_compute_billing({"mode": "platform_credits"})
        try:
            return await call_next(request)
        finally:
            reset_compute_billing(token)

    app.include_router(api.router)
    with patch("src.apps.comic_gen.llm_adapter.LLMAdapter._provider_configured", return_value=False), \
         patch("src.apps.comic_gen.llm_adapter.LLMAdapter.chat") as chat:
        with TestClient(app) as client:
            response = client.post(
                "/script/rewrite",
                json={"script_text": "原稿", "skill_prompt": "指令", "model": "qwen3.6-flash"},
            )
    assert response.status_code == 502
    assert "DASHSCOPE_API_KEY" in response.json()["detail"]
    chat.assert_not_called()
