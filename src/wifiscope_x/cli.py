"""Command-line interface for WiFiScope X."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .banner import show_banner
from .config import dashboard_token, default_interval
from .database import Database, default_database_path
from .discovery import collect_devices
from .monitoring import read_interface_counters, record_sample
from .network import collect_interfaces, collect_network_info
from .reports import make_report, render_report, save_report
from .web.server import serve


def _plain(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> str:
    if not rows:
        return "No data available."
    try:
        from io import StringIO
        from rich import box
        from rich.console import Console
        from rich.table import Table
        from rich.text import Text
        output = StringIO()
        console = Console(file=output, force_terminal=bool(getattr(sys.stdout, "isatty", lambda: False)()),
                          color_system="auto")
        table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan", expand=True, show_lines=False)
        for _, title in columns:
            table.add_column(title, overflow="ellipsis")
        for row in rows:
            table.add_row(*(Text(_plain(row.get(key))) for key, _ in columns))
        console.print(table)
        return output.getvalue().rstrip()
    except ImportError:
        widths = [max(len(title), *(len(_plain(row.get(key))) for row in rows)) for key, title in columns]
        line = "  ".join(title.ljust(widths[index]) for index, (_, title) in enumerate(columns))
        sep = "  ".join("─" * width for width in widths)
        body = ["  ".join(_plain(row.get(key)).ljust(widths[index]) for index, (key, _) in enumerate(columns)) for row in rows]
        return "\n".join([line, sep, *body])


def _emit(data: Any, *, as_json: bool, formatter=None) -> None:
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    elif formatter:
        print(formatter(data))
    elif isinstance(data, dict):
        print("\n".join(f"{key.replace('_', ' ').title()}: {_plain(value)}" for key, value in data.items()))
    elif isinstance(data, list) and data and isinstance(data[0], dict):
        keys = list(data[0].keys())
        print(_table(data, [(key, key.replace("_", " ").upper()) for key in keys]))
    else:
        print(_plain(data))


def _status(db: Database, public_ip: bool) -> dict[str, Any]:
    network = collect_network_info(include_public_ip=public_ip)
    db.upsert_interfaces(network["interfaces"])
    return {"product": "WiFiScope X", "version": __version__, "network": network,
            "known_devices": len(db.list_devices()), "database": str(db.path),
            "data_scope": "passive system inventory and local-host interface counters"}


def _doctor(db: Database) -> dict[str, Any]:
    interfaces = collect_interfaces()
    checks = [
        {"name": "Python", "ok": sys.version_info >= (3, 10), "detail": sys.version.split()[0]},
        {"name": "SQLite", "ok": True, "detail": __import__("sqlite3").sqlite_version},
        {"name": "iproute2", "ok": any(item.name for item in interfaces) or Path("/proc/net/dev").exists(), "detail": "system interfaces readable"},
        {"name": "Database", "ok": True, "detail": str(db.path)},
        {"name": "Router adapter", "ok": False, "detail": "No live router adapter configured; capabilities remain unavailable."},
        {"name": "Per-device bandwidth", "ok": False, "detail": "Unavailable without an authenticated per-device counter exporter."},
        {"name": "Active scanning", "ok": True, "detail": "Not performed; inventory uses local neighbor tables and readable leases."},
    ]
    try:
        db.initialize()
    except Exception as exc:
        checks[3] = {"name": "Database", "ok": False, "detail": str(exc)}
    return {"checks": checks, "overall": all(item["ok"] for item in checks if item["name"] in {"Python", "SQLite", "iproute2", "Database"}),
            "note": "A failed optional capability check does not affect passive inventory."}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="wifiscope", description="Privacy-conscious network visibility for authorized administration.")
    parser.add_argument("--version", action="version", version=f"WiFiScope X {__version__}")
    parser.add_argument("--database", type=Path, default=None, help=f"SQLite database (default: {default_database_path()})")
    parser.add_argument("--json", dest="json_output", action="store_true", help="emit machine-readable JSON")
    sub = parser.add_subparsers(dest="command")

    def add_json(p: argparse.ArgumentParser) -> None:
        p.add_argument("--json", dest="json_output", action="store_true", default=argparse.SUPPRESS,
                       help="emit machine-readable JSON")

    p = sub.add_parser("status", help="show network and application status")
    p.add_argument("--public-ip", action="store_true", help="opt in to an external public-IP lookup")
    add_json(p)
    p = sub.add_parser("interfaces", help="list network interfaces and configured addresses")
    add_json(p)
    p = sub.add_parser("devices", help="refresh and list passive neighbor/DHCP inventory")
    p.add_argument("--no-refresh", action="store_true", help="show stored inventory without reading live neighbor tables")
    p.add_argument("--set-alias", nargs=2, metavar=("DEVICE_ID", "ALIAS"), help="set a local display alias")
    add_json(p)
    p = sub.add_parser("monitor", help="sample local interface counters")
    p.add_argument("--interval", type=float, default=1.0, help="seconds between samples (1–60)")
    p.add_argument("--count", type=int, default=1, help="number of samples; 0 continues until interrupted")
    p.add_argument("--interface", action="append", help="restrict to interface name (repeatable)")
    add_json(p)
    p = sub.add_parser("bandwidth", help="show recent host-interface bandwidth samples")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--sample", action="store_true", help="record one current baseline/sample first")
    add_json(p)
    p = sub.add_parser("domains", help="show authorized aggregate DNS analytics (no device attribution)")
    p.add_argument("--aggregate", action="store_true", help="explicitly select aggregate-only view")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--import-pihole-csv", type=Path, help="aggregate a locally exported Pi-hole query CSV (client fields discarded)")
    add_json(p)
    p = sub.add_parser("history", help="summarize recorded host-interface usage")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--today", action="store_true")
    group.add_argument("--weekly", action="store_true")
    group.add_argument("--monthly", action="store_true")
    add_json(p)
    p = sub.add_parser("report", help="print or save an executive summary")
    p.add_argument("--format", choices=["txt", "json", "html", "csv", "xml", "pdf", "xlsx"], default="txt")
    p.add_argument("--output", type=Path)
    p.add_argument("--public-ip", action="store_true")
    add_json(p)
    p = sub.add_parser("export", help="export an inventory and usage report")
    p.add_argument("--format", choices=["csv", "json", "xml", "html", "txt", "pdf", "xlsx"], default="csv")
    p.add_argument("--output", type=Path)
    p.add_argument("--public-ip", action="store_true")
    add_json(p)
    p = sub.add_parser("dashboard", help="start the localhost-first web dashboard")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--interval", type=float, default=default_interval())
    add_json(p)
    p = sub.add_parser("doctor", help="check runtime prerequisites and available capabilities")
    add_json(p)
    p = sub.add_parser("config", help="show effective configuration and privacy defaults")
    add_json(p)
    p = sub.add_parser("tui", help="open the interactive terminal interface")
    add_json(p)
    p = sub.add_parser("db", help="initialize, inspect, back up or prune the local SQLite database")
    p.add_argument("action", choices=["init", "info", "backup", "purge"], nargs="?", default="info")
    p.add_argument("path", nargs="?", type=Path, help="backup destination for `db backup`")
    p.add_argument("--days", type=int, default=90, help="retention age for `db purge` (default: 90 days)")
    add_json(p)
    return parser


def _since(args: argparse.Namespace) -> tuple[float, str]:
    now = datetime.now(timezone.utc)
    if args.weekly:
        days, label = 7, "last 7 days"
    elif args.monthly:
        days, label = 30, "last 30 days"
    else:
        days, label = 1, "last 24 hours" if args.today else "last 24 hours (default)"
    return now.timestamp() - days * 86400, label


def _format_interfaces(data: list[dict[str, Any]]) -> str:
    return _table(data, [("name", "INTERFACE"), ("kind", "TYPE"), ("state", "STATE"),
                         ("mac", "MAC"), ("ipv4", "IPv4"), ("ipv6", "IPv6"), ("ssid", "SSID")])


def _format_devices(data: list[dict[str, Any]]) -> str:
    rows = []
    for item in data:
        addresses = item.get("addresses", [])
        rows.append({"name": item.get("alias") or item.get("hostname") or item.get("mac") or item.get("id"),
                     "ipv4": ", ".join(a["address"] for a in addresses if a.get("family") == 4) or item.get("last_ip"),
                     "ipv6": ", ".join(a["address"] for a in addresses if a.get("family") == 6),
                     "mac": item.get("mac"), "interface": ", ".join(dict.fromkeys(a.get("interface") or "" for a in addresses)).strip(", "),
                     "state": "online" if item.get("online") else item.get("neighbor_state") or "lease / unknown",
                     "unknown_review": item.get("flagged_unknown")})
    return _table(rows, [("name", "NAME / HOSTNAME"), ("ipv4", "IPv4"), ("ipv6", "IPv6"), ("mac", "MAC"), ("interface", "IFACE"), ("state", "STATE"), ("unknown_review", "REVIEW")])


def _handle(args: argparse.Namespace, db: Database) -> int:
    as_json = bool(getattr(args, "json_output", False))
    command = args.command
    if command == "status":
        data = _status(db, args.public_ip)
        _emit(data, as_json=as_json)
    elif command == "interfaces":
        data = [item.to_dict() for item in collect_interfaces()]
        db.upsert_interfaces(data)
        _emit(data, as_json=as_json, formatter=_format_interfaces)
    elif command == "devices":
        if args.set_alias:
            device_id, alias = args.set_alias
            db.set_alias(device_id, alias)
        if not args.no_refresh:
            db.upsert_devices(collect_devices())
        data = db.list_devices()
        _emit(data, as_json=as_json, formatter=_format_devices)
    elif command == "monitor":
        if args.interval < 1 or args.interval > 60 or args.count < 0:
            raise ValueError("interval must be 1–60 seconds and count must be 0 or greater")
        sample_list: list[dict[str, Any]] = []
        count = args.count
        counter = 0
        selected = set(args.interface) if args.interface else None
        while count == 0 or counter < count:
            sample_list.extend(record_sample(db, read_interface_counters(), interfaces=selected))
            counter += 1
            if count == 0 or counter < count:
                time.sleep(args.interval)
        if as_json:
            _emit(sample_list, as_json=True)
        else:
            _emit(sample_list, as_json=False,
                  formatter=lambda rows: _table(rows, [("interface", "INTERFACE"), ("rx_delta_bytes", "RX Δ BYTES"), ("tx_delta_bytes", "TX Δ BYTES"), ("rx_bytes_per_second", "RX B/s"), ("tx_bytes_per_second", "TX B/s"), ("scope", "SCOPE")]))
    elif command == "bandwidth":
        if args.sample:
            record_sample(db, read_interface_counters())
        rows = db.latest_bandwidth(args.limit)
        _emit(rows, as_json=as_json, formatter=lambda data: _table(data, [("interface", "INTERFACE"), ("rx_delta_bytes", "RX Δ BYTES"), ("tx_delta_bytes", "TX Δ BYTES"), ("rx_bytes_per_second", "RX B/s"), ("tx_bytes_per_second", "TX B/s"), ("scope", "SCOPE"), ("source", "SOURCE")]))
        if not as_json:
            print("\nScope: local host interface only. Per-device/LAN usage is not inferred.")
    elif command == "domains":
        if args.import_pihole_csv:
            import csv
            from datetime import datetime, timezone
            from .dns import normalize_domain
            imported = 0
            with args.import_pihole_csv.open("r", encoding="utf-8", errors="replace", newline="") as handle:
                for fields in csv.reader(handle):
                    if len(fields) < 4:
                        continue
                    try:
                        timestamp = float(fields[0])
                        occurred_at = datetime.fromtimestamp(timestamp, timezone.utc).isoformat()
                        domain = normalize_domain(fields[1])
                    except (ValueError, OverflowError, OSError):
                        continue
                    status_text = fields[3].lower()
                    blocked = "block" in status_text or "deny" in status_text
                    status = "blocked" if blocked else ("failed" if any(tag in status_text for tag in ("fail", "nxdomain", "refused")) else "success")
                    db.record_domain_aggregate(domain=domain, occurred_at=occurred_at,
                                               record_type=fields[2] or "UNKNOWN", status=status,
                                               blocked=blocked, source="pihole_csv")
                    imported += 1
            if not as_json:
                print(f"Imported {imported} aggregate DNS rows from {args.import_pihole_csv} (client fields discarded).")
        if not args.aggregate:
            print("Note: DNS view is aggregate-only; pass --aggregate to confirm this scope.")
        rows = db.list_domains(args.limit)
        _emit(rows, as_json=as_json, formatter=lambda data: _table(data, [("domain", "DOMAIN"), ("category", "CATEGORY"), ("request_count", "REQUESTS"), ("record_types", "RECORD TYPES"), ("success_count", "SUCCESS"), ("failed_count", "FAILED"), ("blocked_count", "BLOCKED"), ("first_seen", "FIRST SEEN"), ("last_seen", "LAST SEEN")]))
        if not as_json:
            print("\nDNS query presence does not prove a person visited a website. No device attribution is collected.")
    elif command == "history":
        since, label = _since(args)
        rows = db.history(since)
        data = {"period": label, "scope": "host_interface", "samples": len(rows),
                "rx_bytes": sum(row["rx_delta_bytes"] for row in rows),
                "tx_bytes": sum(row["tx_delta_bytes"] for row in rows),
                "total_bytes": sum(row["rx_delta_bytes"] + row["tx_delta_bytes"] for row in rows),
                "interfaces": sorted({row["interface"] for row in rows}),
                "warning": "These counters describe this host's interfaces, not individual devices or necessarily the full LAN."}
        _emit(data, as_json=as_json)
    elif command in {"report", "export"}:
        report = make_report(db, include_public_ip=args.public_ip)
        if args.output:
            target = save_report(db, report, args.output, args.format)
            if as_json:
                _emit({"path": str(target), "format": args.format, "bytes": target.stat().st_size}, as_json=True)
            else:
                print(f"Report saved: {target} ({args.format}, {target.stat().st_size} bytes)")
        elif command == "export":
            target = Path(f"wifiscope-report.{args.format}")
            save_report(db, report, target, args.format)
            if as_json:
                _emit({"path": str(target.resolve()), "format": args.format, "bytes": target.stat().st_size}, as_json=True)
            else:
                print(f"Report saved: {target.resolve()} ({args.format}, {target.stat().st_size} bytes)")
        elif as_json:
            _emit(report, as_json=True)
        elif args.format == "txt":
            sys.stdout.write(render_report(report, "txt").decode("utf-8"))
        else:
            if args.format == "json":
                sys.stdout.buffer.write(render_report(report, args.format))
            else:
                target = Path(f"wifiscope-report.{args.format}")
                target.write_bytes(render_report(report, args.format))
                print(f"Report saved: {target.resolve()}")
    elif command == "dashboard":
        if args.port < 1 or args.port > 65535 or args.interval < 1 or args.interval > 60:
            raise ValueError("port must be 1–65535 and interval 1–60 seconds")
        serve(args.host, args.port, database=db, token=dashboard_token(), interval=args.interval)
    elif command == "doctor":
        _emit(_doctor(db), as_json=as_json)
    elif command == "config":
        data = {"database": str(db.path), "monitor_interval_seconds": default_interval(),
                "dashboard_default_host": "127.0.0.1", "dashboard_default_port": 8765,
                "public_ip_lookup": "opt-in only", "dns_analytics": "disabled until an authorized source is configured",
                "per_device_dns": "disabled", "router_credentials": "not stored by the core",
                "remote_dashboard_token_set": bool(dashboard_token())}
        _emit(data, as_json=as_json)
    elif command == "tui":
        from .tui import run_tui
        return run_tui(db)
    elif command == "db":
        db.initialize()
        if args.action == "backup":
            if not args.path:
                raise ValueError("db backup requires a destination path")
            target = db.backup(args.path)
            _emit({"backup": str(target), "bytes": target.stat().st_size}, as_json=as_json)
        elif args.action == "purge":
            if args.days < 1 or args.days > 3650:
                raise ValueError("retention days must be between 1 and 3650")
            result = db.purge_before(time.time() - args.days * 86400)
            _emit({"retention_days": args.days, "deleted_rows": result,
                   "note": "SQLite secure_delete is enabled for deletion operations; physical erasure depends on the filesystem/storage."}, as_json=as_json)
        else:
            data = {"database": str(db.path), "initialized": True, "tables": []}
            with db.connect() as conn:
                data["tables"] = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            _emit(data, as_json=as_json)
    else:
        raise ValueError("a command is required")
    return 0


def main(argv: list[str] | None = None) -> int:
    show_banner()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    db = Database(args.database)
    try:
        return _handle(args, db)
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, KeyError, sqlite3.Error) as exc:
        print(f"wifiscope: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
