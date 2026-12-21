#!/usr/bin/env python3
"""Read-only verification for a deployed H3 Gateway HTTPS origin.

This script only issues GET requests to health, models, and an impossible task ID.
It never submits or cancels work and never prints the bearer token.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import requests


TASK_ID = "xgy_task_" + "0" * 32


class VerificationError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def validate_origin(origin: str) -> str:
    parsed = urlparse(origin)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or "@" in parsed.netloc
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or parsed.params
    ):
        raise VerificationError("invalid_origin")
    return origin.rstrip("/")


def load_token(env_file: Path | None) -> str:
    if env_file is not None:
        try:
            lines = env_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            raise VerificationError("token_file_unavailable") from None
        token = ""
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "H3_XGY_TOKEN":
                token = value.strip().strip('"').strip("'")
                break
    else:
        token = os.environ.get("H3_XGY_TOKEN", "").strip()
    if not token or any(char.isspace() for char in token):
        raise VerificationError("missing_token")
    return token


def _json_body(response) -> dict:
    try:
        body = response.json()
    except (TypeError, ValueError):
        raise VerificationError("invalid_json") from None
    if not isinstance(body, dict):
        raise VerificationError("invalid_json")
    return body


def verify(origin: str, token: str, session=None, *, timeout: float = 15.0, expect_models_empty: bool = True) -> dict:
    origin = validate_origin(origin)
    if not isinstance(token, str) or not token.strip() or any(char.isspace() for char in token.strip()):
        raise VerificationError("missing_token")
    token = token.strip()
    session = session or requests.Session()
    session.trust_env = False

    def get(path: str, *, authorized: bool = True):
        headers = {"Accept": "application/json"}
        if authorized:
            headers["Authorization"] = f"Bearer {token}"
        try:
            return session.request(
                "GET",
                origin + path,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
            )
        except requests.RequestException:
            raise VerificationError("gateway_unreachable") from None

    response = get("/v1/health", authorized=False)
    body = _json_body(response)
    if response.status_code != 200 or body.get("contract_version") != "1" or body.get("status") != "ok":
        raise VerificationError("health_check_failed")

    response = get("/v1/models", authorized=False)
    body = _json_body(response)
    if response.status_code != 401 or body.get("error", {}).get("code") != "unauthorized":
        raise VerificationError("models_unauthorized_not_enforced")

    response = get("/v1/models")
    body = _json_body(response)
    models = body.get("models")
    if response.status_code != 200 or not isinstance(models, list):
        raise VerificationError("models_check_failed")
    if expect_models_empty and models:
        raise VerificationError("models_not_hidden")

    response = get(f"/v1/video/generations/{TASK_ID}")
    body = _json_body(response)
    error_code = body.get("error", {}).get("code")
    if response.status_code != 404 or error_code not in {"task_not_found", "invalid_request"}:
        raise VerificationError("task_route_check_failed")

    return {
        "contract_version": "1",
        "ok": True,
        "checks": {
            "health": "pass",
            "models_unauthorized": "pass",
            "models": "empty" if not models else "visible",
            "task_route_not_found": "pass",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--token-env", type=Path)
    parser.add_argument(
        "--allow-visible-models",
        action="store_true",
        help="accept a non-empty /v1/models list after an explicitly approved switch",
    )
    args = parser.parse_args(argv)
    try:
        result = verify(
            args.origin,
            load_token(args.token_env),
            expect_models_empty=not args.allow_visible_models,
        )
    except VerificationError as exc:
        print(json.dumps({"ok": False, "error": exc.code}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
