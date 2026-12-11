"""Opt-in, loopback-only entry point for an isolated H3 hardware test."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import stat


_BATCH_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


class _RestrictedApp:
    def __init__(self, app, project):
        self.app = app
        self.base = f"/projects/{project}/xiangongyun"

    async def __call__(self, scope, receive, send):
        from starlette.responses import JSONResponse

        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        method, path = scope["method"], scope["path"]
        if (method == "GET" and (path in ("/health", self.base + "/status") or
                (path.startswith(self.base + "/batch/") and
                 _BATCH_ID.fullmatch(path.removeprefix(self.base + "/batch/"))))) or (
                method == "POST" and path == self.base + "/staging_admission"):
            return await self.app(scope, receive, send)
        return await JSONResponse({"detail": "Not found"}, status_code=404)(scope, receive, send)


def _storage(root: Path):
    if not root.is_absolute() or root.resolve() != root or not root.is_dir():
        raise ValueError("Use an existing absolute, non-symlink staging root")
    info = root.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Staging root must be private and owned by the service user")
    if not (root / ".lumenx-h3-staging").is_file():
        raise ValueError("Missing explicit staging root marker")
    for path in root.rglob("*"):
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o022 or path.name.startswith(".h3-scheduler.sqlite3")
                or (not stat.S_ISDIR(info.st_mode)
                    and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1))):
            raise ValueError("Staging root contains unsafe or legacy storage")
    data = root / "data"
    if not (data / "projects.json").is_file() or not (root / "platform.db").is_file():
        raise ValueError("Prepare an independent project store and platform database first")
    return data


def _check_queue(data, *, actor, project, instance, allow_execution):
    queue = data / ".h3-staging.sqlite3"
    if not queue.exists():
        return
    with closing(sqlite3.connect(queue.as_uri() + "?mode=ro", uri=True)) as db:
        for (payload,) in db.execute("SELECT payload FROM batches"):
            row = json.loads(payload)
            if (row.get("admission_only") is not True or
                    (row.get("actor"), row.get("project_id"), row.get("requested_instance")) !=
                    (actor, project, instance)):
                raise ValueError("Queue contains records outside this staging binding")
            if not allow_execution and (row.get("phase") != "done" or
                    row.get("release_status") not in {"released", "not_started"}):
                raise ValueError("Queue has unresolved work; do not mount without execution authorization")


def _build_app(args, credentials_key):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", args.project):
        raise ValueError("Invalid staging project ID")
    data = _storage(args.root)
    if args.open_admission and not args.allow_execution:
        raise ValueError("Admission requires explicit execution authorization")
    if not credentials_key:
        raise ValueError("Set the dedicated staging platform encryption key")

    from .api import create_app
    from .pipeline import ComicGenPipeline
    from .xiangongyun_staging_hardware import build_h3_staging_hardware_adapters
    from ..platform.config import PlatformConfig
    from ..platform.service import PlatformService

    pipeline = ComicGenPipeline(data_dir=data)
    try:
        _check_queue(data, actor=args.actor, project=args.project, instance=args.instance,
                     allow_execution=args.allow_execution)
        project = pipeline.read_committed_script(args.project)
        if project is None or project.owner_user_id != args.actor:
            raise ValueError("The isolated project must belong to the staging actor")
        platform = PlatformService(PlatformConfig(enabled=True,
            database_url=f"sqlite:///{args.root / 'platform.db'}", credentials_key=credentials_key))
        adapters = build_h3_staging_hardware_adapters(
            platform=platform, actor=args.actor, project=args.project, instance=args.instance,
            profile=args.root / "workflow.json", estimate_cny=args.estimate_cny,
            batch_budget_cny=args.batch_budget_cny, daily_budget_cny=args.daily_budget_cny,
            allow_execution=args.allow_execution, admission_open=args.open_admission,
        )
        app = create_app(data_dir=data, user_data_dir=args.root, load_config=False,
                         pipeline_instance=pipeline, offline_h3=adapters)
        return _RestrictedApp(app, args.project)
    except BaseException:
        pipeline.close()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--allow-execution", action="store_true")
    parser.add_argument("--open-admission", action="store_true")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--root", type=Path)
    for key in ("actor", "project", "instance", "estimate-cny", "batch-budget-cny", "daily-budget-cny"):
        parser.add_argument(f"--{key}")
    args = parser.parse_args(argv)
    if not args.serve:
        print("H3 staging entry is disabled")
        return 0
    if not all((args.root, args.actor, args.project, args.instance, args.estimate_cny,
                args.batch_budget_cny, args.daily_budget_cny)) or not 1024 <= args.port <= 65535:
        parser.error("--serve requires an isolated root, actor/project/instance, budgets and a valid port")
    # This standalone process must not inherit production config, credentials or dotenv.
    key = os.environ.get("LUMENX_H3_STAGING_PLATFORM_KEY")
    for name in tuple(os.environ):
        if name not in {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT", "WINDIR"}:
            del os.environ[name]
    os.environ.update(HOME=str(args.root), LUMENX_TEST_ISOLATED="1")
    try:
        app = _build_app(args, key)
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.exit(2, f"Staging startup refused: {exc}\n")
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1, lifespan="on",
                proxy_headers=False, access_log=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
