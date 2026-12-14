"""SQLite persistence, schema migrations and safe retention helpers."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import DeviceObservation

MIGRATION_DIR = Path(__file__).with_name("migrations")


def default_database_path() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "wifiscope-x" / "wifiscope.sqlite3"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: str | Path | None = None):
        self._secure_parent = path is None
        self.path = Path(path or default_database_path()).expanduser()

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self._secure_parent:
            try:
                os.chmod(self.path.parent, 0o700)
            except OSError:
                pass
        conn = sqlite3.connect(self.path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA secure_delete = ON")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        return conn

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
            applied = {int(row[0]) for row in conn.execute("SELECT version FROM schema_migrations")}
            for migration in sorted(MIGRATION_DIR.glob("[0-9]*.sql")):
                version = int(migration.name.split("_", 1)[0])
                if version in applied:
                    continue
                sql = migration.read_text(encoding="utf-8")
                conn.executescript(sql)
                conn.execute("INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)", (version, utc_now()))
            conn.commit()

    def _ready(self) -> sqlite3.Connection:
        self.initialize()
        return self.connect()

    def upsert_interfaces(self, interfaces: Iterable[dict[str, Any]]) -> None:
        now = utc_now()
        with self._ready() as conn:
            for item in interfaces:
                conn.execute("""INSERT INTO network_interfaces(name, kind, mac, state, last_seen, details_json)
                    VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET kind=excluded.kind,
                    mac=excluded.mac, state=excluded.state, last_seen=excluded.last_seen, details_json=excluded.details_json""",
                    (item["name"], item["kind"], item.get("mac"), item.get("state"), now,
                     json.dumps(item, separators=(",", ":"))))

    def upsert_devices(self, devices: Iterable[DeviceObservation]) -> None:
        now = utc_now()
        with self._ready() as conn:
            for device in devices:
                if device.source == "simulated" or device.source.startswith("simulated:"):
                    raise ValueError("synthetic fixture observations cannot be written to the live inventory")
                last_ip = (device.ipv4 or device.ipv6 or [None])[0]
                conn.execute("""INSERT INTO devices(id, mac, hostname, manufacturer_estimated, category_estimated,
                    os_estimated, connection_type, first_seen, last_seen, last_ip, source, flagged_unknown, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET mac=COALESCE(excluded.mac, devices.mac),
                    hostname=COALESCE(excluded.hostname, devices.hostname),
                    first_seen=COALESCE(devices.first_seen, excluded.first_seen),
                    connection_type=CASE WHEN excluded.connection_type='unknown' THEN devices.connection_type ELSE excluded.connection_type END,
                    last_seen=COALESCE(excluded.last_seen, devices.last_seen), last_ip=COALESCE(excluded.last_ip, devices.last_ip),
                    source=excluded.source, updated_at=excluded.updated_at""",
                    (device.device_id, device.mac, device.hostname, device.manufacturer_estimated,
                     device.category_estimated, device.os_estimated, device.connection_type,
                     device.first_seen, device.last_seen, last_ip, device.source,
                     int(device.flagged_unknown), now, now))
                for address in device.ipv4 + device.ipv6:
                    family = 6 if ":" in address else 4
                    conn.execute("""INSERT INTO device_addresses(device_id, address, family, interface, state, source, first_seen, last_seen)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(device_id, address) DO UPDATE SET
                        interface=COALESCE(excluded.interface, device_addresses.interface), state=excluded.state,
                        source=excluded.source, first_seen=COALESCE(device_addresses.first_seen, excluded.first_seen),
                        last_seen=COALESCE(excluded.last_seen, device_addresses.last_seen)""",
                        (device.device_id, address, family, device.interface, device.neighbor_state,
                         device.source, device.first_seen, device.last_seen))

    def list_devices(self) -> list[dict[str, Any]]:
        with self._ready() as conn:
            rows = conn.execute("""SELECT d.*, a.alias FROM devices d LEFT JOIN device_aliases a ON a.device_id=d.id
                ORDER BY COALESCE(a.alias, d.hostname, d.mac, d.last_ip, d.id) COLLATE NOCASE""").fetchall()
            devices = []
            for row in rows:
                item = dict(row)
                item["flagged_unknown"] = bool(item["flagged_unknown"])
                item["addresses"] = [dict(address) for address in conn.execute(
                    "SELECT address, family, interface, state, source, first_seen, last_seen FROM device_addresses WHERE device_id=? ORDER BY family, address",
                    (row["id"],)).fetchall()]
                states = [str(address["state"] or "").upper() for address in item["addresses"]]
                item["neighbor_state"] = next((state for state in states if state in {"REACHABLE", "DELAY", "PROBE", "STALE", "PERMANENT"}), None)
                try:
                    last_seen = datetime.fromisoformat(item["last_seen"].replace("Z", "+00:00")) if item["last_seen"] else None
                    age_seconds = (datetime.now(timezone.utc) - last_seen.astimezone(timezone.utc)).total_seconds() if last_seen else float("inf")
                except (ValueError, TypeError):
                    age_seconds = float("inf")
                item["online"] = item["neighbor_state"] in {"REACHABLE", "DELAY", "PROBE"} and age_seconds <= 300
                devices.append(item)
            return devices

    def set_alias(self, device_id: str, alias: str) -> None:
        alias = alias.strip()
        if not alias or len(alias) > 128 or any(ord(char) < 32 or ord(char) == 127 for char in alias):
            raise ValueError("alias must contain 1–128 printable characters")
        now = utc_now()
        with self._ready() as conn:
            exists = conn.execute("SELECT 1 FROM devices WHERE id=?", (device_id,)).fetchone()
            if not exists:
                raise KeyError(device_id)
            conn.execute("INSERT INTO device_aliases(device_id, alias, updated_at) VALUES(?,?,?) ON CONFLICT(device_id) DO UPDATE SET alias=excluded.alias, updated_at=excluded.updated_at",
                         (device_id, alias.strip(), now))
            conn.execute("INSERT INTO audit_logs(occurred_at, action, target, details_json) VALUES(?,?,?,?)",
                         (now, "device_alias_updated", device_id, json.dumps({"alias": alias.strip()})))

    def record_interface_sample(self, interface: str, rx_bytes: int, tx_bytes: int,
                                captured_at: float | None = None) -> dict[str, Any]:
        from .monitoring import counter_delta
        now = time.time() if captured_at is None else float(captured_at)
        rx_bytes, tx_bytes = max(0, int(rx_bytes)), max(0, int(tx_bytes))
        with self._ready() as conn:
            previous = conn.execute("SELECT rx_bytes, tx_bytes, captured_at FROM interface_counters WHERE interface=?", (interface,)).fetchone()
            if previous is None:
                rx_delta = tx_delta = 0
                elapsed = 0.0
            else:
                rx_delta = counter_delta(previous["rx_bytes"], rx_bytes)
                tx_delta = counter_delta(previous["tx_bytes"], tx_bytes)
                elapsed = max(0.0, now - float(previous["captured_at"]))
            rx_rate = rx_delta / elapsed if elapsed > 0 else 0.0
            tx_rate = tx_delta / elapsed if elapsed > 0 else 0.0
            conn.execute("INSERT INTO interface_counters(interface,rx_bytes,tx_bytes,captured_at,source) VALUES(?,?,?,?,?) ON CONFLICT(interface) DO UPDATE SET rx_bytes=excluded.rx_bytes, tx_bytes=excluded.tx_bytes, captured_at=excluded.captured_at, source=excluded.source",
                         (interface, rx_bytes, tx_bytes, now, "local_host_interface"))
            conn.execute("""INSERT INTO bandwidth_samples(captured_at,interface,scope,rx_total_bytes,tx_total_bytes,
                rx_delta_bytes,tx_delta_bytes,rx_bytes_per_second,tx_bytes_per_second,source)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                         (now, interface, "host_interface", rx_bytes, tx_bytes, rx_delta, tx_delta,
                          rx_rate, tx_rate, "local_host_interface"))
            bucket = datetime.fromtimestamp(now, timezone.utc)
            values = ("host_interface", interface, rx_delta, tx_delta)
            for table, start in (
                ("hourly_statistics", bucket.replace(minute=0, second=0, microsecond=0).isoformat()),
                ("daily_statistics", bucket.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()),
                ("weekly_statistics", (bucket - timedelta(days=bucket.weekday())).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()),
                ("monthly_statistics", bucket.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()),
            ):
                conn.execute(f"INSERT INTO {table}(bucket_start,scope,key,rx_bytes,tx_bytes) VALUES(?,?,?,?,?) ON CONFLICT(bucket_start,scope,key) DO UPDATE SET rx_bytes=rx_bytes+excluded.rx_bytes, tx_bytes=tx_bytes+excluded.tx_bytes",
                             (start, values[0], values[1], values[2], values[3]))
            return {"interface": interface, "scope": "host_interface", "source": "local_host_interface",
                    "rx_total_bytes": rx_bytes, "tx_total_bytes": tx_bytes,
                    "rx_delta_bytes": rx_delta, "tx_delta_bytes": tx_delta,
                    "rx_bytes_per_second": rx_rate, "tx_bytes_per_second": tx_rate,
                    "elapsed_seconds": elapsed, "captured_at": now}

    def latest_bandwidth(self, limit: int = 120) -> list[dict[str, Any]]:
        limit = max(1, min(2000, int(limit)))
        with self._ready() as conn:
            rows = conn.execute("SELECT * FROM (SELECT * FROM bandwidth_samples ORDER BY captured_at DESC, id DESC LIMIT ?) ORDER BY captured_at ASC, id ASC", (limit,)).fetchall()
            return [dict(row) for row in rows]

    def usage_summary(self, since: float) -> dict[str, Any]:
        with self._ready() as conn:
            row = conn.execute("SELECT COALESCE(SUM(rx_delta_bytes),0) AS rx, COALESCE(SUM(tx_delta_bytes),0) AS tx, COALESCE(SUM(rx_delta_bytes + tx_delta_bytes),0) AS total, COUNT(*) AS samples, COUNT(DISTINCT interface) AS interfaces FROM bandwidth_samples WHERE captured_at>=? AND source='local_host_interface'", (since,)).fetchone()
            return dict(row)

    def list_alerts(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._ready() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM network_alerts ORDER BY occurred_at DESC, id DESC LIMIT ?", (max(1, min(1000, int(limit))),)).fetchall()]

    def list_domains(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._ready() as conn:
            rows = conn.execute("""SELECT domain, category, SUM(request_count) AS request_count,
                SUM(success_count) AS success_count, SUM(failed_count) AS failed_count,
                SUM(blocked_count) AS blocked_count, MIN(first_seen) AS first_seen, MAX(last_seen) AS last_seen,
                GROUP_CONCAT(record_types_json, char(10)) AS type_json
                FROM domain_aggregate_statistics GROUP BY domain, category ORDER BY request_count DESC LIMIT ?""",
                (max(1, min(1000, int(limit))),)).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                type_totals: dict[str, int] = {}
                for raw in (item.pop("type_json", "") or "").splitlines():
                    try:
                        for record_type, count in json.loads(raw).items():
                            type_totals[record_type] = type_totals.get(record_type, 0) + int(count)
                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
                item["record_types"] = type_totals
                result.append(item)
            return result

    def history(self, since: float) -> list[dict[str, Any]]:
        with self._ready() as conn:
            rows = conn.execute("SELECT captured_at, interface, rx_delta_bytes, tx_delta_bytes, rx_bytes_per_second, tx_bytes_per_second, scope, source FROM bandwidth_samples WHERE captured_at>=? ORDER BY captured_at ASC", (since,)).fetchall()
            return [dict(row) for row in rows]

    def record_domain_aggregate(self, *, domain: str, occurred_at: str, record_type: str,
                                status: str, blocked: bool, source: str) -> None:
        """Store aggregate DNS counters only; no client IP/device data is accepted."""
        from .dns import categorize_domain, normalize_domain
        normalized = normalize_domain(domain)
        parsed = datetime.fromisoformat(occurred_at.replace("Z", "+00:00")).astimezone(timezone.utc)
        hour = parsed.replace(minute=0, second=0, microsecond=0).isoformat()
        category = categorize_domain(normalized)
        successful = int(status.lower() in {"success", "resolved", "ok"} and not blocked)
        failed = int(status.lower() in {"failed", "error", "nxdomain", "refused"} and not blocked)
        with self._ready() as conn:
            row = conn.execute("SELECT record_types_json FROM domain_aggregate_statistics WHERE domain=? AND hour_start=? AND source=?", (normalized, hour, source)).fetchone()
            types = json.loads(row[0]) if row else {}
            types[record_type.upper() or "UNKNOWN"] = int(types.get(record_type.upper() or "UNKNOWN", 0)) + 1
            conn.execute("""INSERT INTO domain_aggregate_statistics(domain,hour_start,category,request_count,success_count,
                failed_count,blocked_count,record_types_json,first_seen,last_seen,source) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(domain,hour_start,source) DO UPDATE SET request_count=request_count+1,
                success_count=success_count+excluded.success_count, failed_count=failed_count+excluded.failed_count,
                blocked_count=blocked_count+excluded.blocked_count, record_types_json=excluded.record_types_json,
                last_seen=excluded.last_seen""",
                (normalized, hour, category, 1, successful, failed, int(blocked), json.dumps(types, sort_keys=True),
                 parsed.isoformat(), parsed.isoformat(), source))

    def backup(self, destination: str | Path) -> Path:
        """Create a consistent SQLite backup using SQLite's backup API."""
        target = Path(destination).expanduser()
        if target.resolve() == self.path.resolve():
            raise ValueError("backup destination must differ from the live database path")
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._ready() as source:
            backup = sqlite3.connect(target)
            try:
                source.backup(backup)
                backup.commit()
            finally:
                backup.close()
        try:
            target.chmod(0o600)
        except OSError:
            pass
        return target

    def purge_before(self, cutoff_epoch: float) -> dict[str, int]:
        """Delete old time-series and logs; device inventory is retained for separate review."""
        cutoff = datetime.fromtimestamp(cutoff_epoch, timezone.utc).isoformat()
        deleted: dict[str, int] = {}
        with self._ready() as conn:
            for table in ("bandwidth_samples",):
                cur = conn.execute(f"DELETE FROM {table} WHERE captured_at < ?", (cutoff_epoch,))
                deleted[table] = cur.rowcount
            for table, col in (("dns_events", "occurred_at"), ("network_alerts", "occurred_at"),
                               ("audit_logs", "occurred_at"), ("report_history", "created_at"),
                               ("hourly_statistics", "bucket_start"), ("daily_statistics", "bucket_start"),
                               ("weekly_statistics", "bucket_start"), ("monthly_statistics", "bucket_start"),
                               ("domain_aggregate_statistics", "hour_start")):
                cur = conn.execute(f"DELETE FROM {table} WHERE {col} < ?", (cutoff,))
                deleted[table] = cur.rowcount
            cur = conn.execute("DELETE FROM device_sessions WHERE ended_at IS NOT NULL AND ended_at < ?", (cutoff,))
            deleted["device_sessions"] = cur.rowcount
        return deleted
