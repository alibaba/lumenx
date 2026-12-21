"""G4 configuration checks. No worker, inference, tunnel or database initialization."""

import shutil
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

from src.core.h3_gateway_contract import validate_tenant_scope

from .runtime import Management, Profile
from .store import Store, single_task_guard


class ReadOnlyManagement(Management):
    def _command(self, operation, name):
        raise RuntimeError("Writes disabled during preflight")


def database_ready(store, *, include_leases=True):
    with store.connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = '5s'")
        query = """SELECT
            to_regclass('gateway_objects') IS NOT NULL
            AND to_regclass('task_events') IS NOT NULL
            AND to_regclass('task_outputs') IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM generation_tasks WHERE release_status <> 'released')"""
        if include_leases:
            query += """
            AND NOT EXISTS (SELECT 1 FROM instance_leases WHERE released_at IS NULL)"""
        query += " AS ready"
        return single_task_guard(db) and bool(db.execute(query).fetchone()["ready"])


def check(env, role, *, remote=False):
    if role not in ("api", "worker"):
        raise ValueError("Unknown preflight role")
    checks = {}

    def record(key, ok):
        checks[key] = "pass" if ok else "fail"

    required = ["INSTANCE", "MAX_CNY_HOUR", "DSN"] + (
        ["TENANT", "TOKEN"] if role == "api" else ["ACCESS_TOKEN"]
    )
    for key in required:
        name = "H3_XGY_" + key
        if not env.get(name, "").strip():
            checks[name] = "missing"
    record("paid_disabled", env.get("H3_XGY_ALLOW_PAID", "") in ("", "0"))
    record(
        "role_separation",
        not any(
            env.get("H3_XGY_" + key)
            for key in (
                ("ACCESS_TOKEN", "COMFY_TOKEN") if role == "api" else ("TOKEN",)
            )
        ),
    )
    for tool in (
        ("ffmpeg", "ffprobe", "ssh") if role == "worker" else ("ffmpeg", "ffprobe")
    ):
        record(tool, shutil.which(tool))
    if role == "worker":
        service_templates = Path(__file__).resolve().parents[1] / "xiangongyun_h3"
        deploy_templates = Path(__file__).resolve().parents[2] / "deploy" / "h3-gateway"
        try:
            launch = (service_templates / "serve-comfyui.sh").read_text()
            ssh_unit = (service_templates / "gateway-tunnel.service").read_text()
            forward_unit = (deploy_templates / "h3-gateway-ingress-forward.service").read_text()
            forward_script = (deploy_templates / "ingress-forward.js").read_text()
            ssh_forward = (
                "127.0.0.1:18188:127.0.0.1:8188" in ssh_unit
                and "StrictHostKeyChecking=yes" in ssh_unit
            )
            ingress_forward = (
                "User=h3-tunnel" in forward_unit
                and "EnvironmentFile=/etc/h3-gateway/tunnel.env" in forward_unit
                and "ExecStart=/usr/bin/node /opt/lumenx-h3-gateway/current/deploy/h3-gateway/ingress-forward.js"
                in forward_unit
                and 'const LISTEN_HOST = "127.0.0.1";' in forward_script
                and "const LISTEN_PORT = 18188;" in forward_script
                and 'const UPSTREAM_SUFFIX = "-8188.container.x-gpu.com";' in forward_script
            )
            record(
                "loopback_templates",
                "--listen 127.0.0.1 --port 8188" in launch
                and (ssh_forward or ingress_forward),
            )
        except OSError:
            record("loopback_templates", False)
    try:
        Profile.workflow(env)
        record("workflow", True)
    except (OSError, ValueError, RuntimeError):
        record("workflow", False)
    try:
        profile = Profile.load(env)
        record("profile", True)
    except (KeyError, OSError, ValueError, RuntimeError):
        record("profile", False)
    try:
        dsn = env.get("H3_XGY_DSN", "")
        record("explicit_database", bool(conninfo_to_dict(dsn).get("dbname")))
    except psycopg.Error:
        record("explicit_database", False)
    if role == "api":
        try:
            validate_tenant_scope(env.get("H3_XGY_TENANT", ""))
            record("tenant", True)
        except ValueError:
            record("tenant", False)
    token = env.get("H3_XGY_TOKEN" if role == "api" else "H3_XGY_ACCESS_TOKEN", "")
    record(
        "credential_format",
        bool(token)
        and token.isascii()
        and token.isprintable()
        and not any(c.isspace() for c in token),
    )

    def passed():
        return all(status == "pass" for status in checks.values())

    if remote and passed():
        try:
            record(
                "database_idle",
                database_ready(
                    Store(dsn, profile=profile), include_leases=(role == "worker")
                ),
            )
        except (psycopg.Error, OSError, ValueError):
            record("database_idle", False)
        if role == "worker" and passed():
            try:
                ReadOnlyManagement(profile, token).preflight()
                record("stopped_instance_stock_budget", True)
            except (RuntimeError, OSError, ValueError, TypeError, AttributeError):
                record("stopped_instance_stock_budget", False)
    status = ("readonly_pass" if remote else "local_pass") if passed() else "blocked"
    checks.setdefault("database_idle", "skipped")
    if role == "worker":
        checks.setdefault("stopped_instance_stock_budget", "skipped")
    return {
        "stage": "G4",
        "role": role,
        "status": status,
        "checks": checks,
        "hardware_verified": False,
    }
