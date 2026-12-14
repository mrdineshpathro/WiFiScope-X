"""Passive collection and data-shaping helpers shared by the authenticated API."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from wifiscope_x.discovery import collect_devices
from wifiscope_x.models import DeviceObservation
from wifiscope_x.monitoring import counter_delta, read_interface_counters
from wifiscope_x.network import collect_interfaces, collect_network_info

from .models import (
    AlertRule, AppSetting, AuditEvent, BandwidthSample, Device, DomainAggregate,
    InterfaceState, NetworkAlert, ReportRecord, User, new_id, utc_now,
)


def iso_utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc)


def user_dict(user: User) -> dict[str, Any]:
    return {"id": user.id, "username": user.username, "display_name": user.display_name,
            "role": user.role, "active": user.active, "created_at": iso_utc(user.created_at)}


def device_dict(device: Device) -> dict[str, Any]:
    try:
        addresses = json.loads(device.addresses_json)
        if not isinstance(addresses, list):
            addresses = []
    except (json.JSONDecodeError, TypeError):
        addresses = []
    return {
        "id": device.id, "mac": device.mac, "hostname": device.hostname, "alias": device.alias,
        "addresses": addresses, "interface": device.interface, "connection_type": device.connection_type,
        "neighbor_state": device.neighbor_state, "online": bool(device.online),
        "manufacturer_estimated": device.manufacturer_estimated, "category_estimated": device.category_estimated,
        "os_estimated": device.os_estimated, "source": device.source,
        "flagged_unknown": bool(device.flagged_unknown), "first_seen": iso_utc(device.first_seen),
        "last_seen": iso_utc(device.last_seen),
        "bandwidth_scope": "unavailable — no per-device traffic source configured",
    }


def sample_dict(sample: BandwidthSample) -> dict[str, Any]:
    return {"id": sample.id, "captured_at": sample.captured_at, "interface": sample.interface,
            "scope": sample.scope, "source": sample.source, "rx_total_bytes": sample.rx_total_bytes,
            "tx_total_bytes": sample.tx_total_bytes, "rx_delta_bytes": sample.rx_delta_bytes,
            "tx_delta_bytes": sample.tx_delta_bytes, "rx_bytes_per_second": sample.rx_bytes_per_second,
            "tx_bytes_per_second": sample.tx_bytes_per_second}


def rule_dict(rule: AlertRule) -> dict[str, Any]:
    return {"id": rule.id, "name": rule.name, "kind": rule.kind, "threshold_bps": rule.threshold_bps,
            "interface_filter": rule.interface_filter, "enabled": bool(rule.enabled),
            "cooldown_seconds": rule.cooldown_seconds, "created_at": iso_utc(rule.created_at)}


def alert_dict(alert: NetworkAlert) -> dict[str, Any]:
    return {"id": alert.id, "rule_id": alert.rule_id, "kind": alert.kind,
            "severity": alert.severity, "title": alert.title, "message": alert.message,
            "resource_id": alert.resource_id, "metric_value": alert.metric_value,
            "occurred_at": iso_utc(alert.occurred_at), "acknowledged_at": iso_utc(alert.acknowledged_at),
            "acknowledged_by": alert.acknowledged_by}


def audit(db: Session, actor_id: str | None, action: str, target: str | None = None,
          details: dict[str, Any] | None = None) -> None:
    db.add(AuditEvent(actor_id=actor_id, action=action, target=target,
                      details_json=json.dumps(details or {}, separators=(",", ":"), ensure_ascii=False)))


def _create_new_device_alerts(db: Session, device: Device) -> None:
    rules = db.scalars(select(AlertRule).where(AlertRule.enabled.is_(True), AlertRule.kind == "new_device")).all()
    for rule in rules:
        db.add(NetworkAlert(rule_id=rule.id, kind="new_device", severity="info",
                            title=rule.name,
                            message="A new neighbor was observed in the passive system inventory.",
                            resource_id=device.id, occurred_at=utc_now()))


def upsert_observations(db: Session, observations: Iterable[DeviceObservation]) -> dict[str, int]:
    inserted = 0
    updated = 0
    for observation in observations:
        source = str(observation.source or "system_neighbor_table")
        if source.lower().startswith(("simulated", "synthetic")):
            raise ValueError("synthetic observations are isolated from the live inventory")
        if not observation.device_id or len(observation.device_id) > 255:
            continue
        existing = db.get(Device, observation.device_id)
        addresses: list[dict[str, Any]] = []
        for family, values in ((4, observation.ipv4), (6, observation.ipv6)):
            for address in values:
                row = {"address": address, "family": family, "interface": observation.interface,
                       "state": observation.neighbor_state, "source": source}
                if row not in addresses:
                    addresses.append(row)
        if existing is None:
            first_seen = parse_datetime(observation.first_seen)
            existing = Device(id=observation.device_id, mac=observation.mac, hostname=observation.hostname,
                              addresses_json=json.dumps(addresses, separators=(",", ":")),
                              interface=observation.interface, connection_type=observation.connection_type or "unknown",
                              neighbor_state=observation.neighbor_state,
                              online=bool(observation.online), manufacturer_estimated=observation.manufacturer_estimated,
                              category_estimated=observation.category_estimated or "unknown",
                              os_estimated=observation.os_estimated or "unknown", source=source,
                              flagged_unknown=bool(observation.flagged_unknown), first_seen=first_seen,
                              last_seen=parse_datetime(observation.last_seen))
            db.add(existing)
            db.flush()
            inserted += 1
            if first_seen is not None:
                _create_new_device_alerts(db, existing)
        else:
            old_addresses = []
            try:
                old_addresses = json.loads(existing.addresses_json)
            except (json.JSONDecodeError, TypeError):
                pass
            merged = {str(item.get("address")): item for item in old_addresses if isinstance(item, dict) and item.get("address")}
            for item in addresses:
                merged[str(item["address"])] = item
            existing.addresses_json = json.dumps(list(merged.values()), separators=(",", ":"))
            existing.mac = observation.mac or existing.mac
            existing.hostname = observation.hostname or existing.hostname
            existing.interface = observation.interface or existing.interface
            if observation.connection_type and observation.connection_type != "unknown":
                existing.connection_type = observation.connection_type
            existing.neighbor_state = observation.neighbor_state or existing.neighbor_state
            existing.online = bool(observation.online)
            existing.manufacturer_estimated = observation.manufacturer_estimated or existing.manufacturer_estimated
            if observation.category_estimated and observation.category_estimated != "unknown":
                existing.category_estimated = observation.category_estimated
            if observation.os_estimated and observation.os_estimated != "unknown":
                existing.os_estimated = observation.os_estimated
            existing.source = source
            existing.flagged_unknown = bool(observation.flagged_unknown)
            existing.first_seen = existing.first_seen or parse_datetime(observation.first_seen)
            existing.last_seen = parse_datetime(observation.last_seen) or existing.last_seen
            existing.updated_at = utc_now()
            updated += 1
    db.commit()
    return {"inserted": inserted, "updated": updated, "total": inserted + updated}


def refresh_inventory(db: Session) -> dict[str, Any]:
    observations = collect_devices()
    counts = upsert_observations(db, observations)
    return {**counts, "source": "local neighbor table and readable DHCP leases; passive only",
            "refreshed_at": iso_utc(utc_now())}


def store_interfaces(db: Session, interfaces: list[dict[str, Any]]) -> None:
    captured = utc_now()
    for item in interfaces:
        name = str(item.get("name", ""))
        if not name or len(name) > 64:
            continue
        row = db.get(InterfaceState, name)
        if row is None:
            row = InterfaceState(name=name, kind=str(item.get("kind", "unknown")),
                                 state=str(item.get("state", "unknown")), mac=item.get("mac"),
                                 details_json=json.dumps(item, separators=(",", ":"), ensure_ascii=False),
                                 captured_at=captured)
            db.add(row)
        else:
            row.kind = str(item.get("kind", "unknown"))
            row.state = str(item.get("state", "unknown"))
            row.mac = item.get("mac")
            row.details_json = json.dumps(item, separators=(",", ":"), ensure_ascii=False)
            row.captured_at = captured
    db.commit()


def sample_host_counters(db: Session, interfaces: set[str] | None = None,
                         counters: dict[str, dict[str, int]] | None = None,
                         captured_at: float | None = None) -> list[dict[str, Any]]:
    counters = counters if counters is not None else read_interface_counters()
    now = time.time() if captured_at is None else float(captured_at)
    sampled: list[dict[str, Any]] = []
    for name, values in sorted(counters.items()):
        if name == "lo" or (interfaces is not None and name not in interfaces):
            continue
        rx_total = max(0, int(values.get("rx_bytes", 0)))
        tx_total = max(0, int(values.get("tx_bytes", 0)))
        previous = db.scalar(select(BandwidthSample).where(BandwidthSample.interface == name)
                             .order_by(BandwidthSample.captured_at.desc(), BandwidthSample.id.desc()).limit(1))
        if previous is None:
            rx_delta = tx_delta = 0
            elapsed = 0.0
        else:
            rx_delta = counter_delta(previous.rx_total_bytes, rx_total)
            tx_delta = counter_delta(previous.tx_total_bytes, tx_total)
            elapsed = max(0.0, now - previous.captured_at)
        sample = BandwidthSample(captured_at=now, interface=name, scope="host_interface",
                                 source="local_host_interface", rx_total_bytes=rx_total,
                                 tx_total_bytes=tx_total, rx_delta_bytes=rx_delta, tx_delta_bytes=tx_delta,
                                 rx_bytes_per_second=rx_delta / elapsed if elapsed > 0 else 0.0,
                                 tx_bytes_per_second=tx_delta / elapsed if elapsed > 0 else 0.0)
        db.add(sample)
        sampled.append(sample)
    db.flush()
    _evaluate_rate_rules(db, sampled)
    db.commit()
    return [sample_dict(sample) for sample in sampled]


def _evaluate_rate_rules(db: Session, samples: list[BandwidthSample]) -> None:
    rules = db.scalars(select(AlertRule).where(AlertRule.enabled.is_(True),
                                               AlertRule.kind.in_(("rx_rate_bps", "tx_rate_bps")))).all()
    now = utc_now()
    for rule in rules:
        if rule.threshold_bps is None:
            continue
        for sample in samples:
            if rule.interface_filter and sample.interface != rule.interface_filter:
                continue
            metric = sample.rx_bytes_per_second if rule.kind == "rx_rate_bps" else sample.tx_bytes_per_second
            if metric < rule.threshold_bps:
                continue
            recent = db.scalar(select(NetworkAlert).where(NetworkAlert.rule_id == rule.id,
                                    NetworkAlert.resource_id == sample.interface,
                                    NetworkAlert.occurred_at >= now - timedelta(seconds=rule.cooldown_seconds))
                                .limit(1))
            if recent is None:
                direction = "receive" if rule.kind == "rx_rate_bps" else "transmit"
                db.add(NetworkAlert(rule_id=rule.id, kind=rule.kind, severity="warning", title=rule.name,
                                    message=f"Local host interface {sample.interface} exceeded the configured {direction} rate threshold.",
                                    resource_id=sample.interface, metric_value=metric, occurred_at=now))


def aggregate_domains(db: Session, limit: int = 100) -> list[dict[str, Any]]:
    limit = max(1, min(1000, int(limit)))
    rows = db.execute(select(
        DomainAggregate.domain, DomainAggregate.category,
        func.sum(DomainAggregate.request_count).label("request_count"),
        func.sum(DomainAggregate.success_count).label("success_count"),
        func.sum(DomainAggregate.failed_count).label("failed_count"),
        func.sum(DomainAggregate.blocked_count).label("blocked_count"),
        func.min(DomainAggregate.first_seen).label("first_seen"),
        func.max(DomainAggregate.last_seen).label("last_seen"),
    ).group_by(DomainAggregate.domain, DomainAggregate.category)
      .order_by(func.sum(DomainAggregate.request_count).desc()).limit(limit)).all()
    result: list[dict[str, Any]] = []
    for row in rows:
        type_counts: dict[str, int] = {}
        parts = db.scalars(select(DomainAggregate.record_types_json).where(
            DomainAggregate.domain == row.domain, DomainAggregate.category == row.category)).all()
        for part in parts:
            try:
                for record_type, count in json.loads(part).items():
                    type_counts[record_type] = type_counts.get(record_type, 0) + int(count)
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
        result.append({"domain": row.domain, "category": row.category,
                       "request_count": int(row.request_count or 0), "success_count": int(row.success_count or 0),
                       "failed_count": int(row.failed_count or 0), "blocked_count": int(row.blocked_count or 0),
                       "record_types": type_counts, "first_seen": iso_utc(row.first_seen),
                       "last_seen": iso_utc(row.last_seen)})
    return result


def record_domain_query(db: Session, *, domain: str, occurred_at: datetime, record_type: str,
                        status: str, blocked: bool, source: str) -> None:
    from wifiscope_x.dns import categorize_domain, normalize_domain

    normalized = normalize_domain(domain)
    when = occurred_at.astimezone(timezone.utc)
    hour = when.replace(minute=0, second=0, microsecond=0)
    kind = (record_type.strip().upper() or "UNKNOWN")[:32]
    successful = int(status.lower() in {"success", "resolved", "ok"} and not blocked)
    failed = int(status.lower() in {"failed", "error", "nxdomain", "refused"} and not blocked)
    row = db.scalar(select(DomainAggregate).where(DomainAggregate.domain == normalized,
                    DomainAggregate.hour_start == hour, DomainAggregate.source == source))
    if row is None:
        row = DomainAggregate(domain=normalized, hour_start=hour, category=categorize_domain(normalized),
                              request_count=0, success_count=0, failed_count=0, blocked_count=0,
                              record_types_json="{}", first_seen=when, last_seen=when, source=source)
        db.add(row)
    counts = json.loads(row.record_types_json or "{}")
    counts[kind] = int(counts.get(kind, 0)) + 1
    row.request_count += 1
    row.success_count += successful
    row.failed_count += failed
    row.blocked_count += int(blocked)
    row.record_types_json = json.dumps(counts, sort_keys=True, separators=(",", ":"))
    if when < row.first_seen:
        row.first_seen = when
    if when > row.last_seen:
        row.last_seen = when


def create_alert_rule(db: Session, *, actor_id: str, name: str, kind: str,
                      threshold_bps: float | None, interface_filter: str | None) -> AlertRule:
    if kind not in {"new_device", "rx_rate_bps", "tx_rate_bps"}:
        raise ValueError("unsupported alert rule kind")
    name = name.strip()
    if not name or len(name) > 100:
        raise ValueError("rule name must contain 1–100 characters")
    if kind == "new_device" and threshold_bps is not None:
        raise ValueError("new-device rules do not use a rate threshold")
    if kind != "new_device" and (threshold_bps is None or not 1 <= threshold_bps <= 1_000_000_000_000):
        raise ValueError("rate thresholds must be between 1 and 1,000,000,000,000 bytes per second")
    rule = AlertRule(id=new_id(), name=name, kind=kind, threshold_bps=threshold_bps,
                     interface_filter=(interface_filter or None), enabled=True,
                     cooldown_seconds=300, created_by=actor_id)
    db.add(rule)
    audit(db, actor_id, "alert_rule_created", rule.id, {"kind": kind})
    db.commit()
    db.refresh(rule)
    return rule


def save_runtime_setting(db: Session, *, key: str, value: str, actor_id: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value, updated_by=actor_id)
        db.add(row)
    else:
        row.value = value
        row.updated_by = actor_id
        row.updated_at = utc_now()
    audit(db, actor_id, "setting_updated", key)
    db.commit()


def read_runtime_settings(db: Session, defaults: dict[str, int]) -> dict[str, int]:
    stored = {row.key: row.value for row in db.scalars(select(AppSetting)).all()}
    result = dict(defaults)
    for key in defaults:
        if key in stored:
            try:
                result[key] = int(stored[key])
            except (TypeError, ValueError):
                pass
    return result


def purge_retained_data(db: Session, days: int) -> dict[str, int]:
    from sqlalchemy import delete

    cutoff_datetime = utc_now() - timedelta(days=days)
    cutoff_epoch = time.time() - days * 86400
    deleted: dict[str, int] = {}
    for model, criterion in (
        (BandwidthSample, BandwidthSample.captured_at < cutoff_epoch),
        (DomainAggregate, DomainAggregate.hour_start < cutoff_datetime),
        (NetworkAlert, (NetworkAlert.occurred_at < cutoff_datetime) & (NetworkAlert.acknowledged_at.is_not(None))),
        (AuditEvent, AuditEvent.occurred_at < cutoff_datetime),
        (ReportRecord, ReportRecord.generated_at < cutoff_datetime),
    ):
        result = db.execute(delete(model).where(criterion))
        deleted[model.__tablename__] = int(result.rowcount or 0)
    db.commit()
    return deleted


def collect_network() -> dict[str, Any]:
    network = collect_network_info()
    return network


def collect_passive_devices() -> list[DeviceObservation]:
    return collect_devices()


def collect_passive_interfaces() -> list[dict[str, Any]]:
    return [item.to_dict() for item in collect_interfaces()]


def latest_bandwidth(db: Session, *, range_seconds: int = 3600, interface: str | None = None,
                     limit: int = 1000) -> list[dict[str, Any]]:
    cutoff = time.time() - range_seconds
    criteria = [BandwidthSample.captured_at >= cutoff]
    if interface:
        criteria.append(BandwidthSample.interface == interface)
    newest_ids = (select(BandwidthSample.id).where(*criteria)
                  .order_by(BandwidthSample.captured_at.desc(), BandwidthSample.id.desc()).limit(limit))
    rows = db.scalars(select(BandwidthSample).where(BandwidthSample.id.in_(newest_ids))
                      .order_by(BandwidthSample.captured_at.asc(), BandwidthSample.id.asc())).all()
    return [sample_dict(row) for row in rows]


def list_devices(db: Session, *, search: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
    statement = select(Device).order_by(Device.online.desc(), Device.last_seen.desc(), Device.id.asc()).limit(max(1, min(limit, 1000)))
    if search:
        term = f"%{search.strip()[:128]}%"
        statement = statement.where((Device.hostname.ilike(term)) | (Device.alias.ilike(term)) |
                                    (Device.mac.ilike(term)) | (Device.id.ilike(term)))
    return [device_dict(row) for row in db.scalars(statement).all()]


def get_device(db: Session, device_id: str) -> dict[str, Any] | None:
    device = db.get(Device, device_id)
    return device_dict(device) if device else None


def read_display_timezone(db: Session, default: str = "Asia/Kolkata") -> str:
    setting = db.get(AppSetting, "display_timezone")
    candidate = setting.value if setting is not None else default
    try:
        ZoneInfo(candidate)
        return candidate
    except (ZoneInfoNotFoundError, ValueError):
        return default


def build_snapshot(db: Session, *, sample_interval: int, timezone_default: str = "Asia/Kolkata") -> dict[str, Any]:
    network = collect_network_info()
    devices = list_devices(db)
    device_count = int(db.scalar(select(func.count(Device.id))) or 0)
    online_device_count = int(db.scalar(select(func.count(Device.id)).where(Device.online.is_(True))) or 0)
    samples = [sample for sample in latest_bandwidth(db, range_seconds=90, limit=500)]
    alerts = db.scalars(select(NetworkAlert).order_by(NetworkAlert.occurred_at.desc()).limit(25)).all()
    open_alert_count = int(db.scalar(select(func.count(NetworkAlert.id)).where(NetworkAlert.acknowledged_at.is_(None))) or 0)
    domains = aggregate_domains(db, 30)
    return {
        "generated_at": iso_utc(utc_now()),
        "display_timezone": read_display_timezone(db, timezone_default),
        "network": network,
        "devices": devices,
        "device_count": device_count,
        "online_device_count": online_device_count,
        "open_alert_count": open_alert_count,
        "bandwidth": samples,
        "alerts": [alert_dict(alert) for alert in alerts],
        "domains": domains,
        "capabilities": {
            "inventory": "passive local neighbor table and readable DHCP leases",
            "bandwidth_scope": "local host interface counters only",
            "device_bandwidth": "unavailable — no authenticated per-device exporter configured",
            "router_adapter": "unavailable — no vendor adapter configured",
            "dns_analytics": "aggregate-only; no source is read automatically",
            "topology": "unavailable — no authorized router topology source configured",
            "sample_interval_seconds": sample_interval,
        },
    }


def summary_metrics(db: Session) -> dict[str, Any]:
    since = time.time() - 86400
    totals = db.execute(select(
        func.coalesce(func.sum(BandwidthSample.rx_delta_bytes), 0),
        func.coalesce(func.sum(BandwidthSample.tx_delta_bytes), 0),
        func.count(BandwidthSample.id),
    ).where(BandwidthSample.captured_at >= since)).one()
    return {"rx_bytes_24h": int(totals[0]), "tx_bytes_24h": int(totals[1]),
            "samples_24h": int(totals[2])}
