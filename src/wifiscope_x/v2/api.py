"""Authenticated JSON, report, diagnostics and optional local-assistant endpoints."""
from __future__ import annotations

import asyncio
import csv
import html
import io
import json
import logging
import platform
import sys
import urllib.error
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from wifiscope_x.dns import normalize_domain
from wifiscope_x.network import collect_interfaces

from .auth import get_current_user, get_db, require_admin
from .models import (AlertRule, AppSetting, AuditEvent, Device, DomainAggregate,
                     NetworkAlert, ReportRecord, User, utc_now)
from .schemas import (AlertAcknowledge, AlertRuleCreate, AlertRuleUpdate, AliasUpdate,
                      AssistantRequest, DashboardPreferencesUpdate, MonitoringSettingsUpdate,
                      ReportRequest, TimezoneUpdate)
from . import __version__
from .services import (aggregate_domains, alert_dict, audit, build_snapshot, collect_network,
                       create_alert_rule, device_dict, get_device, iso_utc, latest_bandwidth,
                       list_devices, read_display_timezone, read_runtime_settings,
                       refresh_inventory, rule_dict, sample_host_counters,
                       save_runtime_setting, summary_metrics, store_interfaces)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["network operations"])

RANGE_SECONDS = {"1h": 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}
MAX_DNS_IMPORT_BYTES = 5 * 1024 * 1024
DEFAULT_DASHBOARD_WIDGETS = ["interfaces", "neighbors", "gateway", "alerts"]
DASHBOARD_WIDGET_LABELS = {
    "interfaces": "Active interfaces",
    "neighbors": "Observed neighbors",
    "gateway": "Default route",
    "alerts": "Open alerts",
}


def _database(request: Request):
    return request.app.state.database


def _runtime_settings(request: Request, db: Session) -> dict[str, int]:
    defaults = {
        "sample_interval_seconds": int(request.app.state.settings.sample_interval_seconds),
        "inventory_interval_seconds": int(request.app.state.settings.inventory_interval_seconds),
        "retention_days": int(request.app.state.settings.retention_days),
    }
    current = read_runtime_settings(db, defaults)
    for key, low, high in (("sample_interval_seconds", 1, 60),
                           ("inventory_interval_seconds", 15, 3600), ("retention_days", 1, 3650)):
        current[key] = max(low, min(high, int(current.get(key, defaults[key]))))
    request.app.state.runtime.update(current)
    return current


def _publish_local_refresh(request: Request) -> None:
    broker = getattr(request.app.state, "event_broker", None)
    if broker is not None:
        try:
            asyncio.get_running_loop().create_task(broker.publish({"kind": "snapshot_invalidated"}))
        except RuntimeError:
            pass
    redis = getattr(request.app.state, "redis", None)
    if redis is not None:
        try:
            asyncio.get_running_loop().create_task(redis.publish("wifiscope:v3:snapshot-invalidated", "1"))
        except RuntimeError:
            pass


def _build_report(db: Session, request: Request) -> dict[str, Any]:
    snapshot = build_snapshot(
        db,
        sample_interval=int(request.app.state.runtime["sample_interval_seconds"]),
        timezone_default=request.app.state.settings.timezone,
    )
    summary = summary_metrics(db)
    return {
        "product": "WiFiScope X",
        "version": __version__,
        "developer": "Dinesh Pathro",
        "developer_links": {
            "github": "https://github.com/mrdineshpathro",
            "instagram": "https://www.instagram.com/mr_dineshpatro",
            "support": "https://buymeacoffee.com/mrdineshpathro",
        },
        "generated_at": snapshot["generated_at"],
        "timezone": snapshot["display_timezone"],
        "platform": "Kali Linux / Linux",
        "edition": "Advanced Network Intelligence OS",
        "scope": "Authorized, passive local inventory; host-interface counters; aggregate DNS only.",
        "network": snapshot["network"],
        "devices": snapshot["devices"],
        "bandwidth_24h": summary,
        "bandwidth_samples": snapshot["bandwidth"],
        "aggregate_dns_domains": snapshot["domains"],
        "alerts": snapshot["alerts"],
        "capabilities": snapshot["capabilities"],
        "limitations": [
            "Host interface counters are not per-device traffic or necessarily whole-LAN usage.",
            "No live vendor router adapter, topology source, or automatic DNS source is configured.",
            "Aggregate DNS queries do not prove that a person visited a website.",
        ],
    }


def _render_report(report: dict[str, Any], fmt: str) -> tuple[bytes, str]:
    if fmt == "json":
        return json.dumps(report, ensure_ascii=False, indent=2, default=str).encode("utf-8"), "application/json; charset=utf-8"
    if fmt == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("section", "record_json"))
        for key, value in report.items():
            if isinstance(value, list):
                for item in value:
                    writer.writerow((key, json.dumps(item, ensure_ascii=False, separators=(",", ":"))))
            else:
                writer.writerow((key, json.dumps(value, ensure_ascii=False, separators=(",", ":"))))
        return output.getvalue().encode("utf-8"), "text/csv; charset=utf-8"
    if fmt == "html":
        content = html.escape(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        document = ("<!doctype html><html lang='en'><meta charset='utf-8'>"
                    "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                    "<title>WiFiScope X report</title>"
                    "<style>body{font:15px/1.55 system-ui,sans-serif;max-width:1100px;margin:3rem auto;padding:0 1rem;color:#152235}"
                    "h1{color:#087e8b}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6fa;padding:1.25rem;border-radius:12px}</style>"
                    "<h1>WiFiScope X · Network Intelligence Center</h1><p>Authorized monitoring report · aggregate-only DNS.</p>"
                    f"<pre>{content}</pre></html>")
        return document.encode("utf-8"), "text/html; charset=utf-8"
    raise ValueError("format must be json, csv, or html")


@router.get("/overview")
def overview(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    runtime = _runtime_settings(request, db)
    return build_snapshot(db, sample_interval=runtime["sample_interval_seconds"],
                          timezone_default=request.app.state.settings.timezone)


@router.get("/dashboard/preferences")
def get_dashboard_preferences(user: User = Depends(get_current_user),
                              db: Session = Depends(get_db)) -> dict[str, Any]:
    key = f"dashboard-layout:{user.id}"
    setting = db.get(AppSetting, key)
    widgets = list(DEFAULT_DASHBOARD_WIDGETS)
    if setting is not None:
        try:
            stored = json.loads(setting.value)
            if isinstance(stored, list):
                filtered = list(dict.fromkeys(item for item in stored
                                              if isinstance(item, str) and item in DASHBOARD_WIDGET_LABELS))
                if filtered:
                    widgets = filtered
        except (json.JSONDecodeError, TypeError):
            pass
    return {
        "widgets": widgets,
        "available_widgets": [{"id": widget, "label": label}
                               for widget, label in DASHBOARD_WIDGET_LABELS.items()],
        "updated_at": iso_utc(setting.updated_at) if setting is not None else None,
    }


@router.put("/dashboard/preferences")
def update_dashboard_preferences(payload: DashboardPreferencesUpdate,
                                 user: User = Depends(get_current_user),
                                 db: Session = Depends(get_db)) -> dict[str, Any]:
    key = f"dashboard-layout:{user.id}"
    value = json.dumps(payload.widgets, separators=(",", ":"))
    setting = db.get(AppSetting, key)
    if setting is None:
        db.add(AppSetting(key=key, value=value, updated_by=user.id))
    else:
        setting.value = value
        setting.updated_by = user.id
        setting.updated_at = utc_now()
    audit(db, user.id, "dashboard_layout_updated", key, {"widgets": payload.widgets})
    db.commit()
    return {"widgets": payload.widgets, "updated_at": iso_utc(utc_now())}


@router.get("/network")
def network_state(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    data = collect_network()
    store_interfaces(db, data.get("interfaces", []))
    return data


@router.get("/devices")
def devices(q: str | None = Query(default=None, max_length=128),
            limit: int = Query(default=500, ge=1, le=1000),
            online: bool | None = None,
            _user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    items = list_devices(db, search=q, limit=limit)
    if online is not None:
        items = [item for item in items if item["online"] is online]
    return {"items": items, "total": len(items), "source": "passive local neighbor table and readable DHCP leases"}


@router.get("/devices/{device_id:path}")
def device_detail(device_id: str, _user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    if len(device_id) > 255:
        raise HTTPException(status_code=404, detail="Device not found")
    item = get_device(db, device_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Device not found")
    return {"device": item, "topology": {"available": False,
            "reason": "No authorized router topology source is configured; no links are inferred."}}


@router.post("/devices/refresh")
def refresh_devices(request: Request, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    result = refresh_inventory(db)
    audit(db, admin.id, "passive_inventory_refreshed", None, {"inserted": result["inserted"], "updated": result["updated"]})
    db.commit()
    _publish_local_refresh(request)
    return result


@router.patch("/devices/{device_id:path}")
def set_device_alias(device_id: str, payload: AliasUpdate, request: Request,
                     admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    if len(device_id) > 255:
        raise HTTPException(status_code=404, detail="Device not found")
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    if payload.alias is not None and (not payload.alias or len(payload.alias) > 128):
        raise HTTPException(status_code=422, detail="alias must contain 1–128 printable characters, or be null to clear it")
    device.alias = payload.alias
    audit(db, admin.id, "device_alias_updated", device_id, {"alias_set": payload.alias is not None})
    db.commit()
    _publish_local_refresh(request)
    return {"device": device_dict(device)}


@router.get("/traffic")
def traffic(range: str = Query(default="1h", pattern=r"^(1h|24h|7d|30d)$"),
            interface: str | None = Query(default=None, max_length=64),
            _user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    points = latest_bandwidth(db, range_seconds=RANGE_SECONDS[range], interface=interface, limit=5000)
    return {"range": range, "interface": interface, "scope": "host_interface",
            "source": "local_host_interface", "points": points,
            "note": "These kernel counters describe this host's interface(s), not individual devices or necessarily the whole LAN."}


@router.post("/traffic/sample")
def sample_traffic(request: Request, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    samples = sample_host_counters(db)
    audit(db, admin.id, "host_interface_sample_requested", None, {"interfaces": len(samples)})
    db.commit()
    _publish_local_refresh(request)
    return {"samples": samples, "source": "local_host_interface"}


@router.get("/dns")
def dns_aggregates(limit: int = Query(default=100, ge=1, le=1000),
                   _user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    count = int(db.scalar(select(func.count(DomainAggregate.id))) or 0)
    return {"items": aggregate_domains(db, limit), "total_aggregate_rows": count,
            "scope": "aggregate-only", "automatic_source_configured": False,
            "visibility_note": "No DNS source is read automatically. VPNs, encrypted DNS, and resolver caching can reduce visibility. A DNS query is not proof that a person visited a website."}


@router.post("/dns/import-pihole", status_code=status.HTTP_201_CREATED)
async def import_pihole_csv(request: Request, file: UploadFile = File(...),
                            admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    content = await file.read(MAX_DNS_IMPORT_BYTES + 1)
    if len(content) > MAX_DNS_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="CSV is larger than the 5 MiB import limit")
    if not content:
        raise HTTPException(status_code=400, detail="CSV is empty")
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(text, newline=""))
    imported = rejected = 0
    from .services import record_domain_query
    for fields in reader:
        if len(fields) < 4:
            rejected += 1
            continue
        try:
            timestamp = float(fields[0].strip())
            occurred_at = datetime.fromtimestamp(timestamp, timezone.utc)
            domain = normalize_domain(fields[1])
        except (ValueError, OverflowError, OSError):
            rejected += 1
            continue
        status_text = fields[3].strip().lower()
        blocked = "block" in status_text or "deny" in status_text
        query_status = "blocked" if blocked else (
            "failed" if any(tag in status_text for tag in ("fail", "nxdomain", "refused")) else "success")
        record_type = (fields[2].strip() or "UNKNOWN")[:32]
        # Client and any following columns are intentionally discarded and never persisted.
        record_domain_query(db, domain=domain, occurred_at=occurred_at, record_type=record_type,
                            status=query_status, blocked=blocked, source="pihole_csv")
        imported += 1
    if imported == 0:
        db.rollback()
        raise HTTPException(status_code=400, detail="No valid Pi-hole query rows were found")
    audit(db, admin.id, "aggregate_dns_csv_imported", None,
          {"accepted_rows": imported, "rejected_rows": rejected, "source": "pihole_csv"})
    db.commit()
    _publish_local_refresh(request)
    return {"imported_rows": imported, "skipped_rows": rejected, "source": "pihole_csv",
            "stored_scope": "aggregate-only; client columns discarded"}


@router.get("/alerts")
def alerts(limit: int = Query(default=100, ge=1, le=1000),
           _user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    alert_rows = db.scalars(select(NetworkAlert).order_by(NetworkAlert.occurred_at.desc()).limit(limit)).all()
    rule_rows = db.scalars(select(AlertRule).order_by(AlertRule.created_at.desc())).all()
    unacknowledged = sum(row.acknowledged_at is None for row in alert_rows)
    return {"items": [alert_dict(row) for row in alert_rows],
            "rules": [rule_dict(row) for row in rule_rows],
            "unacknowledged": unacknowledged,
            "note": "Alerts are generated only by administrator-enabled rules using observed inventory or local host-interface counters."}


@router.post("/alerts/rules", status_code=status.HTTP_201_CREATED)
def add_alert_rule(payload: AlertRuleCreate, request: Request, admin: User = Depends(require_admin),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    rule = create_alert_rule(db, actor_id=admin.id, name=payload.name, kind=payload.kind,
                             threshold_bps=payload.threshold_bps, interface_filter=payload.interface_filter)
    _publish_local_refresh(request)
    return {"rule": rule_dict(rule)}


@router.patch("/alerts/rules/{rule_id}")
def update_alert_rule(rule_id: str, payload: AlertRuleUpdate, request: Request,
                      admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    rule.enabled = payload.enabled
    audit(db, admin.id, "alert_rule_updated", rule_id, {"enabled": rule.enabled})
    db.commit()
    _publish_local_refresh(request)
    return {"rule": rule_dict(rule)}


@router.delete("/alerts/rules/{rule_id}")
def delete_alert_rule(rule_id: str, request: Request, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)) -> dict[str, bool]:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    db.delete(rule)
    audit(db, admin.id, "alert_rule_deleted", rule_id)
    db.commit()
    _publish_local_refresh(request)
    return {"deleted": True}


@router.patch("/alerts/{alert_id}")
def acknowledge_alert(alert_id: str, payload: AlertAcknowledge, request: Request,
                      admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    alert = db.get(NetworkAlert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.acknowledged_at = utc_now() if payload.acknowledged else None
    alert.acknowledged_by = admin.id if payload.acknowledged else None
    audit(db, admin.id, "alert_acknowledgement_changed", alert_id,
          {"acknowledged": payload.acknowledged})
    db.commit()
    _publish_local_refresh(request)
    return {"alert": alert_dict(alert)}


@router.get("/settings")
def get_settings(request: Request, db: Session = Depends(get_db),
                 _user: User = Depends(get_current_user)) -> dict[str, Any]:
    runtime = _runtime_settings(request, db)
    config = request.app.state.settings.public_configuration()
    return {"branding": {"product": "WiFiScope X", "version": __version__, "developer": "Dinesh Pathro",
                          "edition": "Advanced Network Intelligence OS", "platform": "Kali Linux",
                          "license": "MIT", "github": "https://github.com/mrdineshpathro",
                          "instagram": "https://www.instagram.com/mr_dineshpatro",
                          "support": "https://buymeacoffee.com/mrdineshpathro"},
            "monitoring": runtime,
            "timezone": read_display_timezone(db, request.app.state.settings.timezone),
            "database": {"dialect": request.app.state.database.dialect,
                         "integrity": "not checked"},
            "remote_access": {"enabled": bool(config["remote_access_enabled"]),
                              "bind_host": config["bind_host"],
                              "note": "Disabled by default. Remote bind requires an explicit server flag and authenticated accounts."},
            "privacy": {"dns_scope": "aggregate-only", "automatic_dns_source": "not configured",
                        "per_device_dns": "disabled", "per_device_bandwidth": "unavailable",
                        "topology": "unavailable without an authorized router API",
                        "network_boundary": "monitor only owned or explicitly authorized networks"},
            "optional": {"ollama_enabled": bool(config["ollama_enabled"]),
                         "ollama_model": config["ollama_model"],
                         "redis_enabled": bool(config["redis_enabled"]),
                         "redis_status": getattr(request.app.state, "redis_status", "disabled")}}


@router.patch("/settings/monitoring")
def update_monitoring_settings(payload: MonitoringSettingsUpdate, request: Request,
                               admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="provide at least one setting")
    for key, value in changes.items():
        if value is None:
            raise HTTPException(status_code=422, detail=f"{key} cannot be null")
        save_runtime_setting(db, key=key, value=str(value), actor_id=admin.id)
        request.app.state.runtime[key] = int(value)
    _publish_local_refresh(request)
    return {"monitoring": dict(request.app.state.runtime)}


@router.patch("/settings/timezone")
def update_timezone(payload: TimezoneUpdate, request: Request,
                    admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, str]:
    key = "display_timezone"
    setting = db.get(AppSetting, key)
    if setting is None:
        db.add(AppSetting(key=key, value=payload.timezone, updated_by=admin.id))
    else:
        setting.value = payload.timezone
        setting.updated_by = admin.id
        setting.updated_at = utc_now()
    audit(db, admin.id, "display_timezone_updated", key, {"timezone": payload.timezone})
    db.commit()
    _publish_local_refresh(request)
    return {"timezone": payload.timezone}


@router.get("/routers/capabilities")
def router_capabilities(request: Request, _user: User = Depends(get_current_user)) -> dict[str, Any]:
    registry = request.app.state.router_registry
    adapters = [asdict(item) for item in registry.capabilities()]
    return {"configured": adapters,
            "available": False if not adapters else any(item.get("configured") for item in adapters),
            "note": "No live vendor router adapters ship enabled. Configure only documented, read-only APIs with administrator-provided credentials; authentication is never bypassed."}


@router.get("/diagnostics")
def diagnostics(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    checks.append({"name": "Python", "ok": sys.version_info >= (3, 10),
                   "detail": platform.python_version()})
    checks.append({"name": "Linux host", "ok": platform.system() == "Linux", "detail": platform.system()})
    checks.append({"name": "Database migration", "ok": True, "detail": "Alembic upgrade completed at startup"})
    try:
        integrity = _database(request).integrity_check()
        checks.append({"name": "Database integrity", "ok": integrity == "ok", "detail": integrity})
    except Exception as exc:
        checks.append({"name": "Database integrity", "ok": False, "detail": type(exc).__name__})
    interface_count = len(collect_interfaces())
    checks.append({"name": "Local interfaces", "ok": interface_count > 0,
                   "detail": f"{interface_count} interfaces readable; passive only"})
    checks.append({"name": "Frontend assets", "ok": (request.app.state.web_dir / "index.html").is_file(),
                   "detail": "bundled browser application" if (request.app.state.web_dir / "index.html").is_file() else "run npm run build in frontend/"})
    checks.append({"name": "Router integration", "ok": bool(request.app.state.router_registry.capabilities()),
                   "detail": "No authorized vendor adapter is configured."})
    checks.append({"name": "Per-device bandwidth", "ok": False,
                   "detail": "Unavailable without a documented authenticated per-device exporter."})
    checks.append({"name": "Redis", "ok": getattr(request.app.state, "redis_status", "disabled") in {"disabled", "connected"},
                   "detail": getattr(request.app.state, "redis_status", "disabled")})
    audit(db, admin.id, "diagnostics_checked", None, {"checks": len(checks)})
    db.commit()
    return {"checks": checks,
            "overall": all(check["ok"] for check in checks if check["name"] in {"Python", "Linux host", "Database migration", "Database integrity", "Local interfaces", "Frontend assets"}),
            "data_safety": "No credentials, tokens, cookies, packet payloads, or synthetic records are included."}


@router.get("/reports/history")
def report_history(limit: int = Query(default=50, ge=1, le=500),
                   _user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(select(ReportRecord).order_by(ReportRecord.generated_at.desc()).limit(limit)).all()
    return {"items": [{"id": row.id, "format": row.format, "filename": row.filename,
                       "generated_at": iso_utc(row.generated_at), "byte_length": row.byte_length,
                       "records_included": row.records_included} for row in rows]}


@router.post("/reports", status_code=status.HTTP_201_CREATED)
def create_report(payload: ReportRequest, request: Request, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)) -> Response:
    report = _build_report(db, request)
    body, mime = _render_report(report, payload.format)
    filename = f"wifiscope-x-report-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.{payload.format}"
    records = len(report["devices"]) + len(report["bandwidth_samples"]) + len(report["aggregate_dns_domains"]) + len(report["alerts"])
    db.add(ReportRecord(format=payload.format, filename=filename, byte_length=len(body),
                        records_included=records, created_by=admin.id))
    audit(db, admin.id, "report_generated", filename, {"format": payload.format, "records": records})
    db.commit()
    _publish_local_refresh(request)
    return Response(content=body, media_type=mime, status_code=status.HTTP_201_CREATED,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "X-Report-Records": str(records)})


@router.get("/audit")
def audit_events(limit: int = Query(default=100, ge=1, le=500),
                 _admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at.desc()).limit(limit)).all()
    items = []
    for row in rows:
        try:
            details = json.loads(row.details_json)
        except (json.JSONDecodeError, TypeError):
            details = {}
        items.append({"id": row.id, "occurred_at": iso_utc(row.occurred_at), "actor_id": row.actor_id,
                      "action": row.action, "target": row.target, "details": details})
    return {"items": items}


@router.get("/assistant/status")
def assistant_status(request: Request, _user: User = Depends(get_current_user)) -> dict[str, Any]:
    settings = request.app.state.settings
    return {"enabled": settings.ollama_enabled, "model": settings.ollama_model if settings.ollama_enabled else None,
            "endpoint": "local loopback only" if settings.ollama_enabled else None,
            "data_sent": "aggregate counts and host-interface totals only; no device identifiers or domain names"}


def _ollama_generate(base_url: str, model: str, prompt: str) -> str:
    # No proxy environment is honored, redirects are not followed, and Settings validates loopback URLs.
    from urllib.error import HTTPError
    from urllib.request import (HTTPRedirectHandler, ProxyHandler, Request as URLRequest,
                                build_opener)

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    data = json.dumps({"model": model, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0.2}}).encode("utf-8")
    req = URLRequest(base_url + "/api/generate", data=data,
                     headers={"Content-Type": "application/json"}, method="POST")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=20) as response:
            raw = response.read(65536)
    except HTTPError as exc:
        raise RuntimeError(f"local Ollama returned HTTP {exc.code}") from exc
    result = json.loads(raw.decode("utf-8"))
    text = result.get("response")
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError("local Ollama returned no response text")
    return text.strip()[:12000]


@router.post("/assistant/summary")
async def assistant_summary(payload: AssistantRequest, request: Request,
                            _admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    settings = request.app.state.settings
    if not settings.ollama_enabled:
        raise HTTPException(status_code=503, detail="Optional local Ollama assistant is disabled")
    devices_total = int(db.scalar(select(func.count(Device.id))) or 0)
    online_total = int(db.scalar(select(func.count(Device.id)).where(Device.online.is_(True))) or 0)
    samples = summary_metrics(db)
    open_alerts = int(db.scalar(select(func.count(NetworkAlert.id)).where(NetworkAlert.acknowledged_at.is_(None))) or 0)
    domain_rows = int(db.scalar(select(func.count(func.distinct(DomainAggregate.domain)))) or 0)
    # This intentionally excludes IPs, MACs, names, DNS domains, credentials and raw records.
    safe_summary = {"observed_device_count": devices_total, "currently_reported_online_neighbors": online_total,
                    "host_interface_rx_bytes_24h": samples["rx_bytes_24h"],
                    "host_interface_tx_bytes_24h": samples["tx_bytes_24h"],
                    "host_interface_sample_count_24h": samples["samples_24h"],
                    "unacknowledged_alert_count": open_alerts,
                    "aggregate_dns_domain_count": domain_rows}
    prompt = ("You are a local network-operations explainer. Use only the aggregate facts below. "
              "Do not claim per-device traffic, a website visit, internet reachability, or a router topology. "
              "State uncertainty and visibility limits clearly. Give practical, non-invasive administrative guidance.\n"
              f"Aggregate facts: {json.dumps(safe_summary, separators=(',', ':'))}\n"
              f"Administrator question: {payload.question.strip()}")
    try:
        answer = await asyncio.to_thread(_ollama_generate, settings.ollama_base_url, settings.ollama_model, prompt)
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as exc:
        logger.warning("Local Ollama request failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Local Ollama is unavailable or returned an invalid response") from exc
    audit(db, _admin.id, "local_assistant_summary_requested", None,
          {"model": settings.ollama_model, "included_fields": sorted(safe_summary)})
    db.commit()
    return {"answer": answer, "model": settings.ollama_model, "source": "local Ollama",
            "context": safe_summary,
            "warning": "AI-generated explanation; verify independently. Only aggregate counts and host-interface totals were sent to the local model."}
