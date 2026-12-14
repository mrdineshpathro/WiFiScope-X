"""Human- and machine-readable exports with explicit traffic scope labels."""
from __future__ import annotations

import csv
import html
import io
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .database import Database, utc_now
from .discovery import collect_devices
from .network import collect_network_info

SUPPORTED_FORMATS = {"csv", "json", "xml", "html", "txt", "xlsx", "pdf"}


def make_report(db: Database, *, include_public_ip: bool = False) -> dict[str, Any]:
    network = collect_network_info(include_public_ip=include_public_ip)
    devices = db.list_devices()
    now = time.time()
    day = db.usage_summary(now - 24 * 60 * 60)
    week = db.usage_summary(now - 7 * 24 * 60 * 60)
    month = db.usage_summary(now - 30 * 24 * 60 * 60)
    return {
        "generated_at": utc_now(),
        "product": "WiFiScope X",
        "network": network,
        "devices": devices,
        "bandwidth": {
            "scope": "host_interface",
            "source": "local_host_interface",
            "warning": "Host-interface counters are not per-device and may not represent all LAN traffic.",
            "last_24_hours": day,
            "last_7_days": week,
            "last_30_days": month,
            "recent_samples": db.latest_bandwidth(120),
        },
        "domains": {
            "scope": "aggregate_only",
            "warning": "DNS queries do not prove a person visited a site; device-level attribution is disabled.",
            "items": db.list_domains(200),
        },
        "alerts": db.list_alerts(200),
        "capabilities": {
            "router_adapters": ["simulated (test-only)"],
            "per_device_bandwidth": False,
            "dns_sources_configured": False,
            "unsupported_capabilities": ["authenticated router statistics and DNS source integration are not configured"],
        },
    }


def render_report(report: dict[str, Any], fmt: str) -> bytes:
    fmt = fmt.lower()
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"unsupported report format: {fmt}")
    if fmt == "json":
        return (json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    if fmt == "txt":
        return _text_report(report).encode("utf-8")
    if fmt == "csv":
        return _csv_report(report).encode("utf-8")
    if fmt == "xml":
        root = ET.Element("wifiscope-report", {"generated-at": str(report.get("generated_at", ""))})
        _xml_value(root, "network", report.get("network", {}))
        _xml_value(root, "bandwidth", report.get("bandwidth", {}))
        _xml_value(root, "devices", report.get("devices", []))
        _xml_value(root, "domains", report.get("domains", {}))
        _xml_value(root, "alerts", report.get("alerts", []))
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if fmt == "html":
        text = _text_report(report)
        return ("<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\">"
                "<title>WiFiScope X report</title><style>body{font:16px system-ui;max-width:1000px;margin:3rem auto;padding:0 1rem;background:#10131c;color:#e8edf6}"
                "pre{white-space:pre-wrap;background:#171c27;padding:1.4rem;border-radius:12px}h1{color:#5ce1e6}</style>"
                f"<h1>WiFiScope X report</h1><pre>{html.escape(text)}</pre></html>").encode("utf-8")
    if fmt == "xlsx":
        return _xlsx_report(report)
    if fmt == "pdf":
        return _pdf_report(report)
    raise AssertionError(fmt)


def _text_report(report: dict[str, Any]) -> str:
    network = report.get("network", {})
    bandwidth = report.get("bandwidth", {})
    summary = bandwidth.get("last_24_hours", {})
    lines = [
        "WiFiScope X — Authorized Network Monitoring Report",
        f"Generated: {report.get('generated_at', 'unknown')}",
        "",
        "NETWORK",
        f"  Connection configured: {network.get('connection_status', False)}",
        f"  Default gateway: {network.get('default_gateway') or 'unavailable'}",
        f"  IPv4 addresses: {', '.join(network.get('local_ipv4', [])) or 'none'}",
        f"  IPv6 addresses: {', '.join(network.get('local_ipv6', [])) or 'none'}",
        f"  DNS servers: {', '.join(network.get('dns_servers', [])) or 'none'}",
        f"  Interfaces: {len(network.get('interfaces', []))}",
        "",
        "BANDWIDTH — HOST INTERFACE COUNTERS ONLY (not per-device)",
        f"  RX in the last 24 hours: {summary.get('rx', 0)} bytes",
        f"  TX in the last 24 hours: {summary.get('tx', 0)} bytes",
        f"  Total RX + TX: {summary.get('total', 0)} bytes",
        f"  Samples: {summary.get('samples', 0)}",
        f"  Scope note: {bandwidth.get('warning', '')}",
        "",
        f"DEVICES — PASSIVE NEIGHBOR/LEASE DATA ({len(report.get('devices', []))})",
    ]
    for item in report.get("devices", []):
        addresses = ", ".join(address.get("address", "") for address in item.get("addresses", []))
        lines.append(f"  {item.get('alias') or item.get('hostname') or item.get('mac') or item.get('id')}: {addresses or 'address unavailable'}")
    lines.extend(["", "DOMAIN ANALYTICS — AGGREGATE ONLY"])
    domains = report.get("domains", {}).get("items", [])
    lines.append(f"  Aggregated domain rows: {len(domains)}")
    lines.append(f"  Scope note: {report.get('domains', {}).get('warning', '')}")
    lines.extend(["", f"ALERTS: {len(report.get('alerts', []))}", "", "Unsupported features are reported unavailable; no values are inferred."])
    return "\n".join(lines) + "\n"


def _csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def _csv_report(report: dict[str, Any]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["record_type", "name", "address", "mac", "interface", "rx_bytes", "tx_bytes", "scope", "source"])
    for device in report.get("devices", []):
        addresses = device.get("addresses", []) or [{}]
        for address in addresses:
            writer.writerow([_csv_cell(value) for value in ["device", device.get("alias") or device.get("hostname") or "",
                             address.get("address", ""), device.get("mac", ""), address.get("interface", ""),
                             "", "", "inventory_only", address.get("source", device.get("source", ""))]])
    for sample in report.get("bandwidth", {}).get("recent_samples", []):
        writer.writerow([_csv_cell(value) for value in ["interface_sample", "", "", "", sample.get("interface", ""),
                         sample.get("rx_delta_bytes", 0), sample.get("tx_delta_bytes", 0),
                         sample.get("scope", "host_interface"), sample.get("source", "")]])
    return output.getvalue()


def _xml_value(parent: ET.Element, key: str, value: Any) -> None:
    node = ET.SubElement(parent, key.replace("_", "-"))
    if isinstance(value, dict):
        for subkey, subvalue in value.items():
            _xml_value(node, str(subkey), subvalue)
    elif isinstance(value, list):
        for item in value:
            _xml_value(node, "item", item)
    elif value is None:
        node.set("nil", "true")
    else:
        node.text = str(value).lower() if isinstance(value, bool) else str(value)


def _xlsx_report(report: dict[str, Any]) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError as exc:
        raise RuntimeError("XLSX export requires the optional 'reports' extra: pip install '.[reports]'") from exc
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Summary"
    summary.append(["WiFiScope X report", report.get("generated_at", "")])
    summary.append(["Traffic scope", "Host interface counters only; not per-device"])
    summary.append(["Devices discovered", len(report.get("devices", []))])
    summary.append(["Router statistics", "Unavailable unless an authenticated adapter is configured"])
    devices = workbook.create_sheet("Devices")
    devices.append(["Name", "MAC", "Addresses", "Connection type", "Source"])
    for item in report.get("devices", []):
        devices.append([_csv_cell(item.get("alias") or item.get("hostname") or ""), _csv_cell(item.get("mac") or ""),
                        _csv_cell(", ".join(a.get("address", "") for a in item.get("addresses", []))),
                        _csv_cell(item.get("connection_type", "unknown")), _csv_cell(item.get("source", ""))])
    samples = workbook.create_sheet("Interface samples")
    samples.append(["Captured at (epoch)", "Interface", "RX delta bytes", "TX delta bytes", "RX bytes/s", "TX bytes/s", "Scope", "Source"])
    for item in report.get("bandwidth", {}).get("recent_samples", []):
        samples.append([item.get("captured_at"), item.get("interface"), item.get("rx_delta_bytes"), item.get("tx_delta_bytes"), item.get("rx_bytes_per_second"), item.get("tx_bytes_per_second"), item.get("scope"), item.get("source")])
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="102C43")
        for column in sheet.columns:
            width = min(50, max(12, max(len(str(cell.value or "")) for cell in column) + 2))
            sheet.column_dimensions[column[0].column_letter].width = width
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _pdf_report(report: dict[str, Any]) -> bytes:
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
    except ImportError as exc:
        raise RuntimeError("PDF export requires the optional 'reports' extra: pip install '.[reports]'") from exc
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    page.setTitle("WiFiScope X report")
    y = height - 48
    for line in _text_report(report).splitlines():
        if y < 48:
            page.showPage()
            y = height - 48
        page.drawString(40, y, line[:130])
        y -= 14
    page.save()
    return buffer.getvalue()


def save_report(db: Database, report: dict[str, Any], output: str | Path, fmt: str) -> Path:
    target = Path(output).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = render_report(report, fmt)
    target.write_bytes(payload)
    try:
        target.chmod(0o600)
    except OSError:
        pass
    with db._ready() as conn:
        conn.execute("INSERT INTO report_history(created_at, format, path, result) VALUES(?,?,?,?)",
                     (utc_now(), fmt, str(target), "success"))
    return target
