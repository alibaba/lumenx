"""Legacy Studio image entries support bound MiniMax BYOK without platform fallback."""

import base64
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src.apps.platform.db import connect
from src.models.minimax_image import MINIMAL_PNG_BYTES
from tests import test_studio_core_image_admission as admission
from tests import test_studio_core_image_api as http

runtime = admission.runtime
PLATFORM_KEY = "platform-minimax-key"
PERSONAL_KEY = uuid4().hex
LEGACY_DETAIL = "此生图入口不支持个人凭证，请使用支持个人凭证的入口或手动切换算力来源。"


def _enable_platform(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMENX_PLATFORM_ENABLED", "true")
    monkeypatch.setenv("LUMENX_PLATFORM_DB_URL", f"sqlite:///{tmp_path / 'minimax-byok.db'}")
    monkeypatch.setenv("LUMENX_PLATFORM_CREDENTIALS_KEY", base64.urlsafe_b64encode(b"x" * 32).decode())
    monkeypatch.setenv("LUMENX_PLATFORM_REGISTRATION_INVITE_REQUIRED", "false")


def _image_mocks(monkeypatch):
    post_resp = Mock(status_code=200)
    post_resp.json.return_value = {
        "base_resp": {"status_code": 0, "status_msg": "success"},
        "data": {"image_urls": ["https://mock.minimax.chat/files/out.png"]},
    }
    get_resp = Mock(status_code=200, content=MINIMAL_PNG_BYTES)
    post = Mock(return_value=post_resp)
    get = Mock(return_value=get_resp)
    monkeypatch.setattr("src.models.minimax_image.requests.post", post)
    monkeypatch.setattr("src.models.minimax_image.requests.get", get)
    return post, get


def _prepare(runtime, monkeypatch, tmp_path, *, route="local", t2i="minimax/h3-image",
             i2i="minimax/h3-image"):
    _enable_platform(monkeypatch, tmp_path)
    root_kind, root_id = admission.setup(runtime, route)
    owner = runtime.series_store[root_id] if root_kind == "series" else runtime.scripts[root_id]
    owner.model_settings.t2i_model = t2i
    owner.model_settings.i2i_model = i2i
    runtime._commit_storage("projects.json", "series.json", "library_assets.json")
    app = http.real_app(runtime)
    platform = app.state.platform_service
    admin = platform.register("admin", "a" * 12, role="admin")
    alice = platform.register("alice", "b" * 12)
    owner.owner_user_id = alice["id"]
    runtime._commit_storage("projects.json", "series.json")
    return app, platform, admin, alice, root_kind, root_id


def _configure(app):
    app.state.runtime_environment.update({"MINIMAX_API_KEY": PLATFORM_KEY}, persist=lambda *_: None)


def _headers(platform, alice, **extra):
    token = platform.login("alice", "b" * 12)["access_token"]
    return {"Authorization": "Bearer " + token, **extra}


def _credential(client, headers, provider, key):
    response = client.post("/api/platform/credentials", headers=headers,
                           json={"provider": provider, "label": "test", "api_key": key})
    assert response.status_code == 200, response.text
    assert key not in response.text
    return response.json()["id"]


def _asset_payload(**changes):
    return {
        "asset_id": "c", "asset_type": "character", "generation_type": "reference_sheet",
        "style_preset": "Cinematic", "prompt": "Alice portrait", "apply_style": False,
        "batch_size": 1, "model_name": "minimax/h3-image",
    } | changes


@pytest.mark.parametrize("route", ["local", "standalone"])
def test_legacy_single_asset_byok_minimax_uses_personal_credential(runtime, monkeypatch, tmp_path, route):
    app, platform, _admin, alice, root_kind, root_id = _prepare(runtime, monkeypatch, tmp_path, route=route)
    post, get = _image_mocks(monkeypatch)
    with TestClient(app) as client:
        _configure(app)
        user_headers = _headers(platform, alice)
        ref = _credential(client, user_headers, "minimax", PERSONAL_KEY)
        collection = "projects" if root_kind == "project" else "series"
        response = client.post(
            f"/{collection}/{root_id}/assets/generate",
            headers=user_headers | {"X-LumenX-Billing-Mode": "byok", "X-LumenX-Credential-Ref": ref},
            json=_asset_payload(),
        )
        assert response.status_code == 200, response.text
        task_id = response.json()["_task_id"]
        status = client.get(f"/tasks/{task_id}")
        assert status.status_code == 200 and status.json()["status"] == "completed", status.text

    assert post.call_count == get.call_count == 1
    assert post.call_args[1]["headers"]["Authorization"] == f"Bearer {PERSONAL_KEY}"
    assert post.call_args[1]["json"]["model"] == "MiniMax-H3-Image"
    assert PERSONAL_KEY not in (runtime.data_dir / "projects.json").read_text()
    assert PERSONAL_KEY not in response.text and ref not in response.text
    with connect(platform.path) as c:
        assert c.execute("SELECT COUNT(*) FROM credit_reservations").fetchone()[0] == 0


def test_legacy_single_asset_byok_minimax_requires_matching_credential_and_rejects_other_models(
    runtime, monkeypatch, tmp_path,
):
    app, platform, _admin, alice, _root_kind, _root_id = _prepare(runtime, monkeypatch, tmp_path)
    post, _get = _image_mocks(monkeypatch)
    with TestClient(app) as client:
        _configure(app)
        user_headers = _headers(platform, alice)
        wrong_ref = _credential(client, user_headers, "dashscope", uuid4().hex)
        missing = client.post(
            "/projects/p/assets/generate",
            headers=user_headers | {"X-LumenX-Billing-Mode": "byok", "X-LumenX-Credential-Ref": wrong_ref},
            json=_asset_payload(),
        )
        assert missing.status_code == 422
        assert "MiniMax" in missing.json()["detail"] and "个人凭证" in missing.json()["detail"]

        minimax_ref = _credential(client, user_headers, "minimax", PERSONAL_KEY)
        unsupported = client.post(
            "/projects/p/assets/generate",
            headers=user_headers | {"X-LumenX-Billing-Mode": "byok", "X-LumenX-Credential-Ref": minimax_ref},
            json=_asset_payload(model_name="wan2.7-image"),
        )
        assert unsupported.status_code == 422
        assert unsupported.json()["detail"] == LEGACY_DETAIL
    post.assert_not_called()


def test_legacy_single_asset_platform_credits_minimax_flow_is_unchanged(runtime, monkeypatch, tmp_path):
    app, platform, admin, alice, _root_kind, _root_id = _prepare(runtime, monkeypatch, tmp_path)
    platform.grant_credits(admin, alice["id"], 100, "test", "minimax-image-grant")
    post, _get = _image_mocks(monkeypatch)
    with TestClient(app) as client:
        _configure(app)
        user_headers = _headers(platform, alice)
        response = client.post("/projects/p/assets/generate", headers=user_headers, json=_asset_payload())
        assert response.status_code == 200, response.text
        status = client.get(f"/tasks/{response.json()['_task_id']}")
        assert status.status_code == 200 and status.json()["status"] == "completed", status.text

    assert post.call_count == 1
    assert post.call_args[1]["headers"]["Authorization"] == f"Bearer {PLATFORM_KEY}"
    assert platform.credit_balance(alice)["available_credits"] == 70
    with connect(platform.path) as c:
        row = c.execute(
            "SELECT estimated_credits,settled_credits,released_credits,status FROM credit_reservations"
        ).fetchone()
    assert tuple(row) == (30, 30, 0, "settled")


def test_legacy_batch_and_storyboard_byok_guards_keep_non_minimax_rejected(runtime, monkeypatch, tmp_path):
    app, platform, _admin, alice, _root_kind, _root_id = _prepare(
        runtime, monkeypatch, tmp_path, i2i="wan2.7-image",
    )
    post, _get = _image_mocks(monkeypatch)
    with TestClient(app) as client:
        _configure(app)
        user_headers = _headers(platform, alice)
        minimax_ref = _credential(client, user_headers, "minimax", PERSONAL_KEY)
        headers = user_headers | {"X-LumenX-Billing-Mode": "byok", "X-LumenX-Credential-Ref": minimax_ref}
        batch = client.post("/projects/p/generate_assets", headers=headers)
        assert batch.status_code == 422 and batch.json()["detail"] == LEGACY_DETAIL
        frame = client.post(
            "/projects/p/storyboard/render", headers=headers,
            json={"frame_id": "frame-1", "prompt": "render"},
        )
        assert frame.status_code == 422 and frame.json()["detail"] == LEGACY_DETAIL
    post.assert_not_called()


def test_minimax_adapter_byok_without_credential_does_not_use_platform_key(tmp_path, monkeypatch):
    from src.core.compute_billing import bind_compute_billing, reset_compute_billing
    from src.models.minimax_image import MinimaxImageModel

    model = MinimaxImageModel({"output_root": str(tmp_path)}, env={"MINIMAX_API_KEY": PLATFORM_KEY})
    post, _get = _image_mocks(monkeypatch)
    token = bind_compute_billing({"mode": "byok", "actor": {"id": "u1"}})
    try:
        with pytest.raises(RuntimeError, match="个人凭证"):
            model.generate("a cat", str(tmp_path / "out.png"), model_name="minimax/h3-image")
    finally:
        reset_compute_billing(token)
    post.assert_not_called()
