"""Loopback API and explicitly selected workers."""

import argparse
import json
import os
import sys

from .store import Store


def main():
    parser = argparse.ArgumentParser(description="H3 Gateway")
    parser.add_argument(
        "command", choices=["init", "api", "worker", "step", "preflight"]
    )
    parser.add_argument("--port", type=int, default=8098)
    parser.add_argument(
        "--backend", choices=["offline", "xiangongyun"], default="offline"
    )
    parser.add_argument("--role", choices=["api", "worker"])
    parser.add_argument("--remote-readonly", action="store_true")
    parser.add_argument(
        "--probe-only",
        action="store_true",
        help="G4 loopback health and authenticated model checks only",
    )
    args = parser.parse_args()
    if args.probe_only and (
        args.command != "api"
        or args.backend != "xiangongyun"
        or os.getenv("H3_XGY_ALLOW_PAID", "") not in ("", "0")
        or os.getenv("H3_XGY_ACCESS_TOKEN")
        or os.getenv("H3_XGY_COMFY_TOKEN")
    ):
        parser.error(
            "Probe mode requires the Xiangongyun API role with paid execution disabled and no worker credentials"
        )
    if args.command == "preflight":
        if args.backend != "xiangongyun" or not args.role:
            parser.error("preflight requires --backend xiangongyun and --role")
        from .preflight import check

        result = check(os.environ, args.role, remote=args.remote_readonly)
        print(json.dumps(result, sort_keys=True))
        raise SystemExit(2 if result["status"] == "blocked" else 0)
    if args.role or args.remote_readonly:
        parser.error("preflight options require the preflight command")
    live = args.backend == "xiangongyun"
    prefix = "H3_XGY_" if live else "H3_OFFLINE_"
    profile = None
    if live and not args.probe_only:
        from .runtime import Profile

        profile = Profile.load(os.environ)
    if not os.getenv(prefix + "DSN"):
        parser.error(prefix + "DSN required")
    store = Store(os.environ[prefix + "DSN"], profile=profile)
    if args.command == "init":
        store.initialize()
    elif args.command == "api":
        import uvicorn

        from .api import create_app

        if not os.getenv(prefix + "TOKEN"):
            parser.error(prefix + "TOKEN required")
        app = create_app(
            store,
            {
                os.environ[prefix + "TOKEN"]: os.environ[prefix + "TENANT"]
                if live
                else os.getenv(prefix + "TENANT", "offline")
            },
            probe_only=args.probe_only,
        )
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    else:
        from .worker import Worker

        if live:
            from .runtime import Management, Runtime

            if os.getenv("H3_XGY_ALLOW_PAID") != "1":
                parser.error("Paid execution disabled")
            worker = Worker(
                store,
                management=Management(profile, os.environ["H3_XGY_ACCESS_TOKEN"]),
                comfy=Runtime(profile),
            )
        else:
            worker = Worker(store)
        if args.command == "step":
            worker.run_once()
        else:
            worker.run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except Exception:  # noqa: BLE001 - last-resort redaction before exiting
        # Database diagnostics can contain request values. Never emit them to the CLI.
        print(
            json.dumps(
                {
                    "contract_version": "1",
                    "error": {
                        "code": "provider_unavailable",
                        "message": "Gateway operation failed",
                        "retryable": False,
                    },
                }
            ),
            file=sys.stderr,
        )
        raise SystemExit(1) from None
