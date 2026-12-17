"""Minimal RSA2-signed Alipay page-pay helpers for platform credit recharge."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import json
import re
from typing import Mapping
from urllib.parse import urlencode

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding


_MISSING = object()


def _normalize_pem(value: str, *, public: bool) -> bytes:
    text = (value or "").strip().replace("\\n", "\n")
    if "BEGIN" in text:
        return text.encode("utf-8")
    body = re.sub(r"\s+", "", text)
    if not body:
        raise ValueError("empty Alipay key")
    label = "PUBLIC KEY" if public else "PRIVATE KEY"
    lines = "\n".join(body[index:index + 64] for index in range(0, len(body), 64))
    return f"-----BEGIN {label}-----\n{lines}\n-----END {label}-----\n".encode("ascii")


def _sign_content(params: Mapping[str, str], *, exclude: frozenset[str]) -> str:
    return "&".join(
        f"{key}={params[key]}"
        for key in sorted(params)
        if key not in exclude and params[key] not in (None, "")
    )


def _signature_bytes(value: str) -> bytes:
    padding_length = (-len(value)) % 4
    return base64.b64decode(value + "=" * padding_length, validate=True)


def sign_params(params: Mapping[str, str], private_key: str) -> str:
    key = serialization.load_pem_private_key(_normalize_pem(private_key, public=False), password=None)
    signature = key.sign(_sign_content(params, exclude=frozenset({"sign"})).encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(signature).decode("ascii")


def verify_notify(params: Mapping[str, str], public_key: str) -> bool:
    signature_value = params.get("sign")
    if not signature_value or params.get("sign_type") != "RSA2":
        return False
    try:
        key = serialization.load_pem_public_key(_normalize_pem(public_key, public=True))
        signature = _signature_bytes(signature_value)
        key.verify(
            signature,
            _sign_content(params, exclude=frozenset({"sign", "sign_type"})).encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except (ValueError, InvalidSignature, TypeError):
        return False


def format_yuan(amount_cents: int) -> str:
    if type(amount_cents) is not int or amount_cents <= 0:
        raise ValueError("amount_cents must be positive")
    return f"{amount_cents // 100}.{amount_cents % 100:02d}"


def parse_yuan_to_cents(value: str) -> int:
    if not isinstance(value, str) or re.fullmatch(r"(?:0|[1-9]\d{0,8})(?:\.\d{1,2})?", value) is None:
        raise ValueError("invalid Alipay amount")
    if "." in value:
        yuan, fraction = value.split(".", 1)
    else:
        yuan, fraction = value, ""
    cents = int(yuan) * 100 + int((fraction + "00")[:2])
    if cents <= 0:
        raise ValueError("invalid Alipay amount")
    return cents


def build_page_pay_url(
    *,
    gateway: str,
    app_id: str,
    private_key: str,
    notify_url: str,
    return_url: str | None,
    out_trade_no: str,
    amount_cents: int,
    subject: str,
) -> str:
    params = {
        "app_id": app_id,
        "method": "alipay.trade.page.pay",
        "format": "JSON",
        "charset": "utf-8",
        "sign_type": "RSA2",
        "timestamp": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S"),
        "version": "1.0",
        "notify_url": notify_url,
        "biz_content": json.dumps({
            "out_trade_no": out_trade_no,
            "total_amount": format_yuan(amount_cents),
            "subject": subject,
            "product_code": "FAST_INSTANT_TRADE_PAY",
        }, ensure_ascii=False, separators=(",", ":")),
    }
    if return_url:
        params["return_url"] = return_url
    params["sign"] = sign_params(params, private_key)
    return f"{gateway}?{urlencode(params)}"
