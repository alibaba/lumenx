from __future__ import annotations

import importlib.util
from pathlib import Path
from urllib.parse import urlparse

import pytest


ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy" / "h3-gateway"


def _load_verifier():
    path = ROOT / "scripts" / "verify_h3_gateway_deployment.py"
    spec = importlib.util.spec_from_file_location("verify_h3_gateway_deployment", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_production_deploy_templates_cover_required_guards():
    api = (DEPLOY / "h3-gateway-api.service").read_text(encoding="utf-8")
    worker = (DEPLOY / "h3-gateway-worker.service").read_text(encoding="utf-8")
    nginx = (DEPLOY / "nginx-h3-gateway.conf").read_text(encoding="utf-8")
    assert "User=h3_gateway_api" in api
    assert "EnvironmentFile=/etc/h3-gateway/api.env" in api
    assert "ExecStart=/opt/lumenx-h3-gateway/current/.venv/bin/python -B -m services.h3_gateway api --backend xiangongyun --port 8098" in api
    assert "NoNewPrivileges=yes" in api and "ProtectSystem=strict" in api
    assert "PrivateTmp=yes" in api and "CapabilityBoundingSet=" in api
    assert "H3_XGY_ACCESS_TOKEN" not in api and "H3_XGY_COMFY_TOKEN" not in api

    assert "User=h3_gateway_worker" in worker
    assert "EnvironmentFile=/etc/h3-gateway/worker.env" in worker
    assert "EnvironmentFile=-/etc/h3-gateway/paid.env" in worker
    assert "ConditionPathExists=/etc/h3-gateway/paid.env" in worker
    assert "worker --backend xiangongyun" in worker
    assert "NoNewPrivileges=yes" in worker and "ProtectSystem=strict" in worker
    assert "H3_XGY_ALLOW_PAID=1" not in worker

    assert "listen 443 ssl;" in nginx
    assert "server_name h3-gateway.example.com;" in nginx
    assert "proxy_pass http://127.0.0.1:8098;" in nginx
    assert "client_max_body_size 21m;" in nginx
    assert "0.0.0.0:8098" not in nginx


def test_production_env_templates_keep_role_and_paid_boundaries():
    api = (DEPLOY / "api.env.template").read_text(encoding="utf-8")
    worker = (DEPLOY / "worker.env.template").read_text(encoding="utf-8")
    paid = (DEPLOY / "paid.env.template").read_text(encoding="utf-8")
    for key in ("H3_XGY_DSN=", "H3_XGY_INSTANCE=", "H3_XGY_MAX_CNY_HOUR=", "H3_XGY_TENANT=", "H3_XGY_TOKEN="):
        assert key in api
    assert "H3_XGY_ACCESS_TOKEN=" not in api and "H3_XGY_COMFY_TOKEN=" not in api
    assert "H3_XGY_ALLOW_PAID=0" in api
    for key in ("H3_XGY_DSN=", "H3_XGY_INSTANCE=", "H3_XGY_MAX_CNY_HOUR=", "H3_XGY_ACCESS_TOKEN="):
        assert key in worker
    assert "H3_XGY_TOKEN=" not in worker
    assert "H3_XGY_ALLOW_PAID=1" not in worker
    assert "H3_XGY_ALLOW_PAID=1" in paid
    assert "REPLACE_" in api and "REPLACE_" in worker
    assert "4t1rjot4" not in api + worker


def test_ingress_forward_is_loopback_only_and_derived_from_instance():
    unit = (DEPLOY / "h3-gateway-ingress-forward.service").read_text(encoding="utf-8")
    script = (DEPLOY / "ingress-forward.js").read_text(encoding="utf-8")
    env = (DEPLOY / "tunnel.env.template").read_text(encoding="utf-8")
    assert "User=h3-tunnel" in unit and "Group=h3-tunnel" in unit
    assert "EnvironmentFile=/etc/h3-gateway/tunnel.env" in unit
    assert "ExecStart=/usr/bin/node /opt/lumenx-h3-gateway/current/deploy/h3-gateway/ingress-forward.js" in unit
    assert "NoNewPrivileges=yes" in unit and "ProtectSystem=strict" in unit
    assert 'const LISTEN_HOST = "127.0.0.1";' in script
    assert "const LISTEN_PORT = 18188;" in script
    assert 'const UPSTREAM_SUFFIX = "-8188.container.x-gpu.com";' in script
    assert "0.0.0.0" not in script and "::" not in script
    assert "process.env.H3_XGY_FORWARD" not in script
    assert "H3_XGY_INSTANCE=" in env
    assert "TOKEN" not in env and "DSN" not in env
    assert 'module.exports = { upstreamHost };' in script


def test_postgres_grants_are_minimal_runtime_dml_only():
    sql = (DEPLOY / "postgres-grants.sql").read_text(encoding="utf-8")
    assert "GRANT SELECT, INSERT, UPDATE ON generation_tasks TO :\"api_role\";" in sql
    assert "GRANT SELECT, UPDATE ON generation_tasks TO :\"worker_role\";" in sql
    assert "GRANT INSERT ON task_outputs TO :\"worker_role\";" in sql
    assert "GRANT SELECT ON task_outputs TO :\"api_role\";" in sql
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON instance_leases TO :\"worker_role\";" in sql
    assert "GRANT USAGE, SELECT ON SEQUENCE task_events_id_seq" in sql
    upper = sql.upper()
    assert "DROP " not in upper and "TRUNCATE " not in upper
    assert "DELETE ON GENERATION_TASKS" not in upper
    assert "ALL ON ALL TABLES" not in upper


def test_deployment_verifier_is_read_only_and_rejects_invalid_origins():
    verifier = _load_verifier()
    for bad in (
        "http://h3-gateway.example.com",
        "https://user:pass@h3-gateway.example.com",
        "https://h3-gateway.example.com/path",
        "https://h3-gateway.example.com?x=1",
    ):
        with pytest.raises(verifier.VerificationError) as exc:
            verifier.validate_origin(bad)
        assert exc.value.code == "invalid_origin"
    assert verifier.validate_origin("https://h3-gateway.example.com/") == "https://h3-gateway.example.com"

    class Response:
        def __init__(self, status, body):
            self.status_code = status
            self._body = body

        def json(self):
            return self._body

    class Session:
        trust_env = True

        def __init__(self):
            self.calls = []

        def request(self, method, url, **kwargs):
            self.calls.append((method, urlparse(url).path, kwargs.get("headers", {})))
            path = urlparse(url).path
            if path == "/v1/health":
                return Response(200, {"contract_version": "1", "status": "ok"})
            if path == "/v1/models":
                if "Authorization" not in kwargs.get("headers", {}):
                    return Response(401, {"contract_version": "1", "error": {"code": "unauthorized", "message": "unauthorized", "retryable": False}})
                return Response(200, {"models": []})
            if path == f"/v1/video/generations/{verifier.TASK_ID}":
                return Response(404, {"contract_version": "1", "error": {"code": "task_not_found", "message": "task_not_found", "retryable": False}})
            return Response(404, {"contract_version": "1", "error": {"code": "invalid_request", "message": "invalid_request", "retryable": False}})

    session = Session()
    result = verifier.verify("https://h3-gateway.example.com", "test-token", session=session)
    assert result["ok"] is True
    assert result["checks"]["models"] == "empty"
    assert session.trust_env is False
    assert {method for method, _, _ in session.calls} == {"GET"}
    assert all("test-token" not in path for _, path, _ in session.calls)
    assert len(session.calls) == 4


def test_deployment_verifier_requires_hidden_models_by_default():
    verifier = _load_verifier()

    class Response:
        def __init__(self, status, body):
            self.status_code = status
            self._body = body

        def json(self):
            return self._body

    class Session:
        trust_env = True

        def request(self, method, url, **kwargs):
            path = urlparse(url).path
            if path == "/v1/health":
                return Response(200, {"contract_version": "1", "status": "ok"})
            if path == "/v1/models":
                if "Authorization" not in kwargs.get("headers", {}):
                    return Response(401, {"contract_version": "1", "error": {"code": "unauthorized", "message": "unauthorized", "retryable": False}})
                return Response(200, {"models": [{"id": "xiangongyun-h3-r2v"}]})
            return Response(404, {"contract_version": "1", "error": {"code": "task_not_found", "message": "task_not_found", "retryable": False}})

    with pytest.raises(verifier.VerificationError) as exc:
        verifier.verify("https://h3-gateway.example.com", "test-token", session=Session())
    assert exc.value.code == "models_not_hidden"
    result = verifier.verify(
        "https://h3-gateway.example.com",
        "test-token",
        session=Session(),
        expect_models_empty=False,
    )
    assert result["checks"]["models"] == "visible"
