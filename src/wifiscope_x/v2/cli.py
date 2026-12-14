"""Non-interactive V3 service CLI. Daily monitoring and administration live in the browser."""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path
from typing import Any

from . import __version__
from wifiscope_x.banner import show_banner
from .app import WEB_DIR, create_app
from .config import Settings
from .database import Database


def state_dir() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "wifiscope-x"


def log_path() -> Path:
    return state_dir() / "wifiscope-v2.log"


def is_loopback(host: str) -> bool:
    import ipaddress
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def _emit(value: Any, as_json: bool) -> None:
    if as_json:
        print(json.dumps(value, ensure_ascii=False, indent=2, default=str))
    elif isinstance(value, dict):
        for key, item in value.items():
            print(f"{key.replace('_', ' ').title()}: {item}")
    else:
        print(value)


def _health_url(settings: Settings, explicit: str | None = None) -> str:
    if explicit:
        base = explicit.rstrip("/")
    else:
        host = settings.bind_host
        if host in {"0.0.0.0", "::", "*"}:
            host = "127.0.0.1"
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        base = f"http://{host}:{settings.port}"
    return base + "/api/health"


def _status(settings: Settings, explicit_url: str | None, as_json: bool) -> int:
    url = _health_url(settings, explicit_url)
    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "WiFiScope-X/3.0.0"})
        with urllib.request.urlopen(request, timeout=2) as response:
            data = json.loads(response.read(4096).decode("utf-8"))
        _emit({"service": "running", "url": url.rsplit("/api/health", 1)[0], **data}, as_json)
        return 0
    except (OSError, ValueError, urllib.error.URLError):
        _emit({"service": "not responding", "health_url": url,
               "note": "Use start.sh and inspect logs with logs.sh."}, as_json)
        return 1


def _doctor(settings: Settings, as_json: bool) -> int:
    database = Database(settings.database_url)
    checks: list[dict[str, Any]] = []
    checks.append({"name": "Python", "ok": sys.version_info >= (3, 10), "detail": platform.python_version()})
    checks.append({"name": "Linux runtime", "ok": platform.system() == "Linux", "detail": platform.system()})
    checks.append({"name": "iproute2", "ok": shutil.which("ip") is not None,
                   "detail": shutil.which("ip") or "not found (sysfs fallback may still work)"})
    checks.append({"name": "Frontend bundle", "ok": (WEB_DIR / "index.html").is_file(),
                   "detail": str(WEB_DIR / "index.html")})
    checks.append({"name": "Database migration", "ok": True, "detail": settings.database_url.split(":", 1)[0]})
    try:
        database.upgrade()
        integrity = database.integrity_check()
        checks[-1]["detail"] = f"Alembic current; integrity_check={integrity}"
        checks.append({"name": "Database integrity", "ok": integrity == "ok", "detail": integrity})
    except Exception as exc:  # noqa: BLE001 - diagnostic must not reveal connection secrets
        checks[-1] = {"name": "Database migration", "ok": False, "detail": type(exc).__name__}
        checks.append({"name": "Database integrity", "ok": False, "detail": "not checked"})
    try:
        from wifiscope_x.network import collect_interfaces
        count = len(collect_interfaces())
        checks.append({"name": "Passive interfaces", "ok": count > 0, "detail": f"{count} interfaces readable"})
    except Exception as exc:  # noqa: BLE001
        checks.append({"name": "Passive interfaces", "ok": False, "detail": type(exc).__name__})
    checks.append({"name": "Router adapter", "ok": False,
                   "detail": "No vendor-specific authenticated adapter is included or configured."})
    checks.append({"name": "Per-device traffic", "ok": False,
                   "detail": "Not available without a documented per-device exporter."})
    database.dispose()
    overall = all(item["ok"] for item in checks if item["name"] in {
        "Python", "Linux runtime", "Frontend bundle", "Database migration", "Database integrity"})
    _emit({"overall": overall, "checks": checks,
           "scope": "passive local inventory and host-interface counters only"}, as_json)
    return 0 if overall else 1


def _read_logs(lines: int, follow: bool) -> int:
    path = log_path()
    if not path.is_file():
        print(f"Log file does not exist: {path}", file=sys.stderr)
        return 1
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            tail = deque(handle, maxlen=lines)
            for line in tail:
                sys.stdout.write(line)
            if not follow:
                return 0
            handle.seek(0, os.SEEK_END)
            while True:
                line = handle.readline()
                if line:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                else:
                    time.sleep(0.25)
    except KeyboardInterrupt:
        return 130


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wifiscope", description="WiFiScope X 3.0 browser-first network intelligence service")
    parser.add_argument("--version", action="version", version=f"WiFiScope X {__version__}")
    parser.add_argument("--json", dest="json_output", action="store_true", help="print machine-readable JSON")
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve = subparsers.add_parser("serve", help="run the authenticated browser backend")
    serve.add_argument("--host", default=None, help="bind host (loopback by default)")
    serve.add_argument("--port", type=int, default=None, help="bind port (8080 by default)")
    serve.add_argument("--allow-remote", action="store_true", help="confirm an explicitly configured remote bind")
    serve.add_argument("--log-level", choices=["critical", "error", "warning", "info", "debug"], default="info")

    status = subparsers.add_parser("status", help="check the local backend health endpoint")
    status.add_argument("--url", help="base URL, for example http://127.0.0.1:8080")
    status.add_argument("--json", dest="json_output", action="store_true", default=argparse.SUPPRESS)

    doctor = subparsers.add_parser("doctor", help="run local backend and data-store diagnostics")
    doctor.add_argument("--json", dest="json_output", action="store_true", default=argparse.SUPPRESS)

    logs = subparsers.add_parser("logs", help="show the backend lifecycle log")
    logs.add_argument("--lines", type=int, default=100)
    logs.add_argument("--follow", action="store_true")

    backup = subparsers.add_parser("backup", help="create a consistent SQLite backup")
    backup.add_argument("destination", type=Path)

    restore = subparsers.add_parser("restore", help="validate and restore a SQLite backup (stop the service first)")
    restore.add_argument("source", type=Path)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = Settings()
    as_json = bool(getattr(args, "json_output", False))
    try:
        if args.command == "serve":
            show_banner()
            host = args.host or settings.bind_host
            port = args.port or settings.port
            if not 1 <= port <= 65535:
                raise ValueError("port must be between 1 and 65535")
            if not is_loopback(host):
                if not settings.remote_access_enabled:
                    raise ValueError("remote access is disabled; set WIFISCOPE_REMOTE_ACCESS_ENABLED=true deliberately")
                if not args.allow_remote:
                    raise ValueError("remote bind also requires --allow-remote confirmation")
            app = create_app(settings)
            import uvicorn
            uvicorn.run(app, host=host, port=port, log_level=args.log_level,
                        access_log=False, server_header=False,
                        proxy_headers=settings.remote_access_enabled,
                        forwarded_allow_ips="127.0.0.1,::1")
            return 0
        if args.command == "status":
            return _status(settings, args.url, as_json)
        if args.command == "doctor":
            return _doctor(settings, as_json)
        if args.command == "logs":
            if args.lines < 1 or args.lines > 10_000:
                raise ValueError("lines must be between 1 and 10000")
            return _read_logs(args.lines, args.follow)
        if args.command == "backup":
            database = Database(settings.database_url)
            if not database._sqlite_path().is_file():
                database.dispose()
                raise ValueError("no SQLite database exists yet; open the dashboard and complete first-run setup")
            target = database.backup(args.destination)
            database.dispose()
            _emit({"backup": str(target), "bytes": target.stat().st_size}, as_json)
            return 0
        if args.command == "restore":
            database = Database(settings.database_url)
            live, pre_restore = database.restore(args.source)
            database.upgrade()
            database.dispose()
            _emit({"restored_from": str(args.source.resolve()), "database": str(live),
                   "pre_restore_backup": str(pre_restore)}, as_json)
            return 0
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"wifiscope: error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
