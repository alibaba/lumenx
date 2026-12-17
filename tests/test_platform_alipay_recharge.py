import base64
import json
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from src.apps.platform.api import router
from src.apps.platform.config import PlatformConfig
from src.apps.platform.service import PlatformError, PlatformService


def _key_pair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ).decode()
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private_pem, public_pem


def _sign_notify(params, private_pem):
    content = "&".join(
        f"{key}={params[key]}" for key in sorted(params)
        if key not in {"sign", "sign_type"} and params[key] not in (None, "")
    )
    private = serialization.load_pem_private_key(private_pem.encode(), password=None)
    signature = private.sign(content.encode(), padding.PKCS1v15(), hashes.SHA256())
    return {**params, "sign_type": "RSA2", "sign": base64.b64encode(signature).decode()}


def _verify_page_pay(url, public_pem):
    parts = urlsplit(url)
    params = {key: values[0] for key, values in parse_qs(parts.query).items()}
    content = "&".join(f"{key}={params[key]}" for key in sorted(params) if key != "sign")
    public = serialization.load_pem_public_key(public_pem.encode())
    public.verify(base64.b64decode(params["sign"]), content.encode(), padding.PKCS1v15(), hashes.SHA256())
    return params


def _client(tmp_path, **overrides):
    app_private, app_public = _key_pair()
    alipay_private, alipay_public = _key_pair()
    config = PlatformConfig(
        enabled=True,
        database_url=f"sqlite:///{tmp_path / 'platform.db'}",
        credentials_key=base64.urlsafe_b64encode(b"z" * 32).decode(),
        alipay_app_id="2026000000000001",
        alipay_private_key=app_private,
        alipay_public_key=alipay_public,
        alipay_notify_url="https://yingban.example/api/platform/payments/alipay/notify",
        alipay_return_url="https://yingban.example/",
        **overrides,
    )
    svc = PlatformService(config)
    app = FastAPI()
    app.include_router(router, prefix="/api/platform")
    app.state.platform_service = svc
    svc.register("admin", "a" * 12, role="admin")
    user = svc.register("alice", "b" * 12)
    client = TestClient(app)
    token = client.post("/api/platform/auth/login", json={"username": "alice", "password": "b" * 12}).json()["access_token"]
    return client, svc, user, {"Authorization": f"Bearer {token}"}, app_private, app_public, alipay_private


def test_alipay_recharge_order_page_pay_and_notify_credits_once(tmp_path):
    client, svc, user, headers, _, app_public, alipay_private = _client(tmp_path)
    created = client.post("/api/platform/credits/recharge/orders", headers=headers, json={"amount_cents": 1000})
    assert created.status_code == 200, created.text
    order = created.json()
    assert order["status"] == "pending" and order["credits"] == 1200 and order["credits_per_yuan"] == 120
    params = _verify_page_pay(order["payment_url"], app_public)
    assert params["method"] == "alipay.trade.page.pay"
    assert params["app_id"] == "2026000000000001"
    assert params["notify_url"] == "https://yingban.example/api/platform/payments/alipay/notify"
    assert params["return_url"] == "https://yingban.example/"
    biz = json.loads(params["biz_content"])
    assert biz == {
        "out_trade_no": order["out_trade_no"], "total_amount": "10.00",
        "subject": "影伴算力积分充值", "product_code": "FAST_INSTANT_TRADE_PAY",
    }
    assert client.get("/api/platform/credits/recharge/orders", headers=headers).json()[0]["id"] == order["id"]

    notify = _sign_notify({
        "app_id": "2026000000000001", "out_trade_no": order["out_trade_no"],
        "trade_no": "2026121722001400001", "total_amount": "10.00", "trade_status": "TRADE_SUCCESS",
    }, alipay_private)
    assert client.post("/api/platform/payments/alipay/notify", data=notify).text == "success"
    assert svc.credit_balance(user)["available_credits"] == 1200
    paid = client.get(f"/api/platform/credits/recharge/orders/{order['id']}", headers=headers).json()
    assert paid["status"] == "paid" and paid["payment_url"] is None and paid["provider_trade_no"]
    ledger = svc.credit_ledger(user)
    assert ledger[0]["reference_type"] == "recharge" and ledger[0]["amount_credits"] == 1200

    assert client.post("/api/platform/payments/alipay/notify", data=notify).text == "success"
    assert svc.credit_balance(user)["available_credits"] == 1200
    assert len([item for item in svc.credit_ledger(user) if item["reference_type"] == "recharge"]) == 1

    invalid = {**notify, "total_amount": "9.99"}
    assert client.post("/api/platform/payments/alipay/notify", data=invalid).status_code == 400
    assert svc.credit_balance(user)["available_credits"] == 1200


def test_alipay_notify_rejects_amount_mismatch_and_ignores_non_paid_status(tmp_path):
    client, svc, user, headers, _, _, alipay_private = _client(tmp_path)
    order = client.post("/api/platform/credits/recharge/orders", headers=headers, json={"amount_cents": 500}).json()
    waiting = _sign_notify({
        "app_id": "2026000000000001", "out_trade_no": order["out_trade_no"],
        "trade_no": "trade-wait", "total_amount": "5.00", "trade_status": "WAIT_BUYER_PAY",
    }, alipay_private)
    assert client.post("/api/platform/payments/alipay/notify", data=waiting).text == "success"
    assert svc.credit_balance(user)["available_credits"] == 0

    wrong = _sign_notify({
        "app_id": "2026000000000001", "out_trade_no": order["out_trade_no"],
        "trade_no": "trade-wrong", "total_amount": "4.99", "trade_status": "TRADE_SUCCESS",
    }, alipay_private)
    assert client.post("/api/platform/payments/alipay/notify", data=wrong).status_code == 400
    assert svc.credit_balance(user)["available_credits"] == 0
    assert client.get(f"/api/platform/credits/recharge/orders/{order['id']}", headers=headers).json()["status"] == "pending"

    valid = _sign_notify({
        "app_id": "2026000000000001", "out_trade_no": order["out_trade_no"],
        "trade_no": "trade-ok", "total_amount": "5.00", "trade_status": "TRADE_FINISHED",
    }, alipay_private)
    assert client.post("/api/platform/payments/alipay/notify", data=valid).text == "success"
    assert svc.credit_balance(user)["available_credits"] == 600


def test_recharge_order_requires_configured_alipay_and_integer_bounds(tmp_path):
    svc = PlatformService(PlatformConfig(enabled=True, database_url=f"sqlite:///{tmp_path / 'plain.db'}"))
    user = svc.register("alice", "b" * 12)
    with pytest.raises(PlatformError) as exc_info:
        svc.create_recharge_order(user, 1000)
    assert exc_info.value.code == "alipay_not_configured"
    assert exc_info.value.status == 503
    with pytest.raises(PlatformError) as exc_info:
        svc.create_recharge_order(user, 99)
    assert exc_info.value.code == "invalid_recharge_amount"


def test_alipay_config_requires_complete_https_settings(monkeypatch):
    for name in ("LUMENX_ALIPAY_APP_ID", "LUMENX_ALIPAY_PRIVATE_KEY", "LUMENX_ALIPAY_PUBLIC_KEY",
                 "LUMENX_ALIPAY_NOTIFY_URL", "LUMENX_ALIPAY_RETURN_URL", "LUMENX_ALIPAY_GATEWAY"):
        monkeypatch.delenv(name, raising=False)
    assert PlatformConfig.from_env().alipay_enabled is False
    monkeypatch.setenv("LUMENX_ALIPAY_APP_ID", "app")
    with pytest.raises(ValueError, match="incomplete Alipay configuration"):
        PlatformConfig.from_env()
    monkeypatch.setenv("LUMENX_ALIPAY_PRIVATE_KEY", "private")
    monkeypatch.setenv("LUMENX_ALIPAY_PUBLIC_KEY", "public")
    monkeypatch.setenv("LUMENX_ALIPAY_NOTIFY_URL", "http://insecure.example/notify")
    with pytest.raises(ValueError, match="LUMENX_ALIPAY_NOTIFY_URL must be an HTTPS URL"):
        PlatformConfig.from_env()
    monkeypatch.setenv("LUMENX_ALIPAY_NOTIFY_URL", "https://yingban.example/notify")
    assert PlatformConfig.from_env().alipay_enabled is True
