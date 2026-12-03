import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.apps.platform.api import router
from src.apps.platform.config import PlatformConfig
from src.apps.platform.db import connect
from src.apps.platform.service import PlatformService, now, uid


def _app(tmp_path):
    app = FastAPI()
    app.include_router(router, prefix="/api/platform")
    test_key = base64.urlsafe_b64encode(bytes(32)).decode()
    svc = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{tmp_path / 'platform.db'}", credentials_key=test_key))
    app.state.platform_service = svc
    admin = svc.register("admin", "a" * 12, role="admin")
    user = svc.register("alice", "b" * 12)
    client = TestClient(app)
    admin_token = client.post("/api/platform/auth/login", json={"username": "admin", "password": "a" * 12}).json()["access_token"]
    user_token = client.post("/api/platform/auth/login", json={"username": "alice", "password": "b" * 12}).json()["access_token"]
    return client, admin, user, {"Authorization": f"Bearer {admin_token}"}, {"Authorization": f"Bearer {user_token}"}


def test_admin_console_endpoints_are_role_gated_and_operational(tmp_path):
    client, _, user, admin_headers, user_headers = _app(tmp_path)
    assert client.get("/api/platform/admin/overview", headers=user_headers).status_code == 403
    overview = client.get("/api/platform/admin/overview", headers=admin_headers)
    assert overview.status_code == 200
    assert overview.json()["users"]["total"] == 2
    listed = client.get("/api/platform/admin/users?query=ali", headers=admin_headers)
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["username"] == "alice"
    updated = client.patch(f"/api/platform/admin/users/{user['id']}", headers=admin_headers, json={"role": "creator"})
    assert updated.status_code == 200
    assert updated.json()["role"] == "creator"
    assert client.get("/api/platform/admin/audit-events", headers=admin_headers).json()["total"] >= 1


def test_admin_cannot_demote_last_admin_or_deactivate_self(tmp_path):
    client, admin, _, admin_headers, _ = _app(tmp_path)
    assert client.patch(f"/api/platform/admin/users/{admin['id']}", headers=admin_headers, json={"role": "user"}).status_code == 422
    assert client.patch(f"/api/platform/admin/users/{admin['id']}", headers=admin_headers, json={"is_active": False}).status_code == 422


def test_compute_center_config_and_wallet_exchange(tmp_path):
    client, _, user, admin_headers, user_headers = _app(tmp_path)
    settings_path = "/api/platform/admin/compute-center"
    rate_path = "/api/platform/settlement/credit-exchange-rate"
    convert_path = "/api/platform/settlement/convert-credits"
    secret = "synthetic-compute-center-key"
    config = {"endpoint": "https://compute.example/", "credits_per_yuan": 125, "api_key": secret}
    assert client.get(rate_path, headers=user_headers).json() == {"credits_per_yuan": 120}
    assert client.get(settings_path).status_code == 401
    assert client.put(settings_path, headers=user_headers, json=config).status_code == 403
    assert client.put(settings_path, headers=admin_headers, json={**config, "credits_per_yuan": 0}).status_code == 422
    saved = client.put(settings_path, headers=admin_headers, json=config)
    assert saved.json() == {"endpoint": "https://compute.example", "credits_per_yuan": 125, "key_configured": True}
    assert client.get(settings_path, headers=admin_headers).json() == saved.json()
    with connect(tmp_path / "platform.db") as db:
        stored = db.execute("SELECT value FROM platform_system_settings WHERE key='compute_center'").fetchone()[0]
        assert secret not in stored
        account = uid()
        db.execute("INSERT INTO ledger_accounts VALUES (?,?,?)", (account, user["id"], now()))
        tx = uid()
        db.execute("INSERT INTO ledger_entries VALUES (?,?,?,?,?,?,?,?,?)", (uid(), tx, account, 500, "credit", "task", tx, "fixture", now()))
    assert client.get(rate_path, headers=user_headers).json() == {"credits_per_yuan": 125}
    assert client.post(convert_path, headers=user_headers, json={"amount_cents": 101, "expected_credits_per_yuan": 120}).status_code == 409
    converted = client.post(convert_path, headers=user_headers, json={"amount_cents": 101, "expected_credits_per_yuan": 125})
    assert converted.json()["granted_credits"] == 126
    assert converted.json()["simulated_balance_cents"] == 399
    updated = client.put(settings_path, headers=admin_headers, json={"endpoint": "https://another.example", "credits_per_yuan": 125})
    assert updated.json()["key_configured"] is False


def test_admin_can_grant_credits_once_per_request(tmp_path):
    client, _, user, admin_headers, user_headers = _app(tmp_path)
    path = "/api/platform/admin/credits/grants"
    grant = {"user_id": user["id"], "amount_credits": 25, "reason": "测试积分", "idempotency_key": "admin-grant-test"}
    assert client.post(path, headers=user_headers, json=grant).status_code == 403
    assert client.post(path, headers=admin_headers, json=grant).status_code == 200
    assert client.post(path, headers=admin_headers, json=grant).json()["idempotent_replay"] is True
    assert client.post(path, headers=admin_headers, json={**grant, "amount_credits": 40}).status_code == 409
    assert client.get("/api/platform/credits/balance", headers=user_headers).json()["available_credits"] == 25
