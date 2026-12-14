"""Small standard-library HTTP/SSE server; read-only, loopback-first and authenticated remotely."""
from __future__ import annotations

import hmac
import ipaddress
import json
import mimetypes
import os
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from ..database import Database
from ..discovery import collect_devices
from ..monitoring import read_interface_counters, record_sample
from ..network import collect_network_info
from ..reports import make_report, render_report

STATIC_DIR = Path(__file__).with_name("static")


def host_is_remote(host: str) -> bool:
    if host.lower() == "localhost":
        return False
    try:
        return not ipaddress.ip_address(host.split("%", 1)[0]).is_loopback
    except ValueError:
        return True


@dataclass
class WebContext:
    database: Database
    token: str | None
    auth_required: bool
    interval: float
    stop_event: threading.Event


class Sampler(threading.Thread):
    def __init__(self, context: WebContext):
        super().__init__(name="wifiscope-sampler", daemon=True)
        self.context = context

    def run(self) -> None:
        last_inventory = 0.0
        while not self.context.stop_event.is_set():
            try:
                record_sample(self.context.database, read_interface_counters())
                now = time.monotonic()
                if now - last_inventory >= 60:
                    self.context.database.upsert_devices(collect_devices())
                    self.context.database.upsert_interfaces(collect_network_info()["interfaces"])
                    last_inventory = now
            except Exception:
                # The next cycle retries; details are surfaced through `wifiscope doctor`.
                pass
            self.context.stop_event.wait(max(1.0, self.context.interval))


def snapshot(context: WebContext) -> dict[str, Any]:
    network = collect_network_info()
    return {
        "generated_at": time.time(),
        "network": network,
        "devices": context.database.list_devices(),
        "bandwidth": context.database.latest_bandwidth(90),
        "alerts": context.database.list_alerts(50),
        "domains": context.database.list_domains(30),
        "capabilities": {
            "device_bandwidth": False,
            "router_integration": "unavailable — no authenticated router adapter configured",
            "dns_analytics": "aggregate-only; no DNS source configured",
            "host_interface_counter_scope": "local host interface only; not a per-device or whole-LAN measure",
        },
    }


class DashboardServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, handler, context: WebContext):
        self.context = context
        super().__init__(address, handler)


class Handler(BaseHTTPRequestHandler):
    server: DashboardServer
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Do not log headers (which may include Authorization) or query strings.
        message = fmt % args if args else fmt
        if "?" in message:
            message = message.split("?", 1)[0] + '"'
        message = "".join(char for char in message if char >= " " and char != "\x7f")
        super().log_message("%s", message)

    def _headers(self, content_type: str, length: int | None = None) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.send_header("X-Frame-Options", "DENY")
        if length is not None:
            self.send_header("Content-Length", str(length))

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self._headers(content_type, len(body))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value: Any) -> None:
        body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _authorized(self) -> bool:
        context = self.server.context
        if not context.auth_required:
            return True
        if not context.token:
            return False
        header = self.headers.get("Authorization", "")
        scheme, _, supplied = header.partition(" ")
        return scheme.lower() == "bearer" and hmac.compare_digest(supplied, context.token)

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler naming
        parsed = urlsplit(self.path)
        path = parsed.path
        if path in {"/", "/index.html", "/app.js", "/styles.css", "/vendor/chart.umd.min.js"}:
            filename = "index.html" if path in {"/", "/index.html"} else path.lstrip("/")
            target = STATIC_DIR / filename
            try:
                body = target.read_bytes()
            except OSError:
                self._send(404, b"Not found\n", "text/plain; charset=utf-8")
                return
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
            charset = "; charset=utf-8" if content_type.startswith(("text/", "application/javascript")) else ""
            self._send(200, body, content_type + charset)
            return
        if path.startswith("/api/") and not self._authorized():
            self._json(401, {"error": "remote dashboard requires a valid Bearer token"})
            return
        if path == "/api/snapshot":
            try:
                self._json(200, snapshot(self.server.context))
            except Exception:
                self._json(503, {"error": "snapshot unavailable"})
            return
        if path == "/api/events":
            self._stream_events()
            return
        if path == "/api/export":
            fmt = parse_qs(parsed.query).get("format", ["csv"])[0].lower()
            try:
                payload = render_report(make_report(self.server.context.database), fmt)
            except (ValueError, RuntimeError) as exc:
                self._json(400, {"error": str(exc)})
                return
            mime = {"csv": "text/csv", "json": "application/json", "xml": "application/xml",
                    "html": "text/html", "txt": "text/plain", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "pdf": "application/pdf"}.get(fmt, "application/octet-stream")
            self.send_response(200)
            self._headers(mime, len(payload))
            self.send_header("Content-Disposition", f'attachment; filename="wifiscope-report.{fmt}"')
            self.end_headers()
            self.wfile.write(payload)
            return
        self._json(404, {"error": "not found"})

    def _stream_events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            while not self.server.context.stop_event.is_set():
                payload = json.dumps(snapshot(self.server.context), separators=(",", ":"), ensure_ascii=False)
                self.wfile.write(f"event: snapshot\ndata: {payload}\n\n".encode("utf-8"))
                self.wfile.flush()
                if self.server.context.stop_event.wait(max(1.0, self.server.context.interval)):
                    break
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            return

    def do_HEAD(self) -> None:  # noqa: N802
        if self.path == "/" and not self.server.context.auth_required:
            self.send_response(200)
            self._headers("text/html; charset=utf-8", 0)
            self.end_headers()
        else:
            self._json(404, {"error": "not found"})


def create_server(host: str = "127.0.0.1", port: int = 8765, *, database: Database | None = None,
                  token: str | None = None, interval: float = 5.0) -> tuple[DashboardServer, Sampler]:
    remote_bind = host_is_remote(host)
    if remote_bind and not token:
        raise ValueError("remote dashboard requires WIFISCOPE_DASHBOARD_TOKEN with at least 24 characters")
    if token is not None and len(token) < 24:
        raise ValueError("WIFISCOPE_DASHBOARD_TOKEN must contain at least 24 characters")
    # A token also enables protection on loopback, allowing an authenticated reverse proxy/tunnel.
    context = WebContext(database or Database(), token, remote_bind or bool(token),
                         max(1.0, min(60.0, interval)), threading.Event())
    server = DashboardServer((host, port), Handler, context)
    sampler = Sampler(context)
    return server, sampler


def serve(host: str = "127.0.0.1", port: int = 8765, *, database: Database | None = None,
          token: str | None = None, interval: float = 5.0) -> None:
    server, sampler = create_server(host, port, database=database,
                                    token=token or os.environ.get("WIFISCOPE_DASHBOARD_TOKEN"), interval=interval)
    sampler.start()
    print(f"WiFiScope X dashboard listening on http://{host}:{server.server_address[1]}")
    if server.context.auth_required:
        print("API bearer-token authentication is enabled. The token is read from WIFISCOPE_DASHBOARD_TOKEN; it is never logged.")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.context.stop_event.set()
        server.shutdown()
        server.server_close()
        sampler.join(timeout=2)
