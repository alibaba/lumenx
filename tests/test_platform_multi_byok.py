import base64
from pathlib import Path

from fastapi.testclient import TestClient

from src.apps.comic_gen.api import create_app
from tests.test_app_access_boundary import StubPipeline


def _make_app(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LUMENX_PLATFORM_ENABLED", "true")
    monkeypatch.setenv("LUMENX_PLATFORM_DB_URL", f"sqlite:///{tmp_path / 'platform.db'}")
    monkeypatch.setenv("LUMENX_PLATFORM_CREDENTIALS_KEY", base64.urlsafe_b64encode(bytes(32)).decode())
    monkeypatch.setenv("LUMENX_PLATFORM_REGISTRATION_INVITE_REQUIRED", "false")
    root = tmp_path / "media"
    app = create_app(
        data_dir=root,
        user_data_dir=tmp_path / "user",
        load_config=False,
        pipeline_instance=StubPipeline(root),
    )

    from src.core.compute_billing import current_compute_billing
    from src.core.provider_credentials import current_provider_credential

    @app.get("/_test/byok-binding")
    def _byok_binding():
        return {
            "mode": (current_compute_billing() or {}).get("mode"),
            "dashscope": (current_provider_credential("dashscope") or {}).get("secret"),
            "minimax": (current_provider_credential("minimax") or {}).get("secret"),
        }

    return app


def test_byok_request_binds_multiple_provider_credentials(tmp_path, monkeypatch):
    app = _make_app(tmp_path, monkeypatch)
    platform = app.state.platform_service
    alice = platform.register("alice", "a" * 12)
    dashscope = platform.create_credential(alice, "dashscope", "我的通义", "dash-key-1234567890")
    minimax = platform.create_credential(alice, "minimax", "我的 MiniMax", "minimax-key-1234567890")
    token = platform.login("alice", "a" * 12)["access_token"]
    headers = {
        "Authorization": f"Bearer {token}",
        "X-LumenX-Billing-Mode": "byok",
        "X-LumenX-Credential-Refs": f"{dashscope['id']},{minimax['id']}",
    }
    with TestClient(app) as client:
        response = client.get("/_test/byok-binding", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json() == {
            "mode": "byok",
            "dashscope": "dash-key-1234567890",
            "minimax": "minimax-key-1234567890",
        }
        legacy = client.get("/_test/byok-binding", headers={
            "Authorization": f"Bearer {token}",
            "X-LumenX-Billing-Mode": "byok",
            "X-LumenX-Credential-Ref": minimax["id"],
        })
        assert legacy.status_code == 200
        assert legacy.json()["minimax"] == "minimax-key-1234567890"
        assert legacy.json()["dashscope"] is None
        missing = client.get("/_test/byok-binding", headers={
            "Authorization": f"Bearer {token}",
            "X-LumenX-Billing-Mode": "byok",
            "X-LumenX-Credential-Refs": f"{dashscope['id']},not-a-real-ref",
        })
        assert missing.status_code == 404
        platform_mode = client.get("/_test/byok-binding", headers={
            "Authorization": f"Bearer {token}",
            "X-LumenX-Billing-Mode": "platform_credits",
            "X-LumenX-Credential-Refs": minimax["id"],
        })
        assert platform_mode.status_code == 400


def test_llm_missing_credential_detail_lists_enabled_byok_providers():
    from src.apps.comic_gen.llm_adapter import LLMAdapter
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.core.provider_credentials import bind_provider_credentials, reset_provider_credential

    billing_token = bind_compute_billing({"mode": "byok"})
    credential_token = bind_provider_credentials([
        {"provider": "dashscope", "secret": "dash-key"},
        {"provider": "mulerouter", "secret": "mule-key"},
    ])
    try:
        detail = LLMAdapter(env={"MINIMAX_API_KEY": "platform-key"}).missing_credential_detail("DeepSeek-Flash")
    finally:
        reset_provider_credential(credential_token)
        reset_compute_billing(billing_token)
    assert "dashscope" in detail and "mulerouter" in detail
    assert "MiniMax" in detail and "平台积分" in detail
