"""Optional Textual terminal dashboard with a dependency-free menu fallback."""
from __future__ import annotations

import json
from typing import Any

from .database import Database
from .discovery import collect_devices
from .monitoring import read_interface_counters, record_sample
from .network import collect_network_info


def _snapshot(db: Database) -> dict[str, Any]:
    db.upsert_devices(collect_devices())
    network = collect_network_info()
    return {"network": network, "devices": db.list_devices(), "bandwidth": record_sample(db, read_interface_counters())}


def run_tui(db: Database) -> int:
    try:
        from textual.app import App, ComposeResult
        from textual.containers import Horizontal, Vertical
        from textual.widgets import DataTable, Footer, Header, Static
    except ImportError:
        return _fallback_menu(db)

    class WiFiScopeApp(App):
        TITLE = "WiFiScope X — Authorized Network Monitoring"
        SUB_TITLE = "Passive local inventory · host-interface counters only"
        CSS = """
        Screen { background: #0e1118; color: #e9eef7; }
        #intro { height: 5; padding: 1 2; color: #45d8df; }
        #layout { height: 1fr; padding: 0 1; }
        .box { border: round #334151; padding: 1; height: 1fr; }
        #network { width: 40%; }
        #devices { width: 60%; }
        DataTable { height: 1fr; }
        #footnote { height: 3; color: #91a0b3; padding: 1 2; }
        """
        BINDINGS = [("r", "refresh", "Refresh"), ("q", "quit", "Quit")]

        def compose(self) -> ComposeResult:
            yield Header()
            yield Static("WiFiScope X   /   Authorized Network Monitoring", id="intro")
            with Horizontal(id="layout"):
                with Vertical(classes="box", id="network"):
                    yield Static("NETWORK STATE")
                    yield Static("Loading…", id="network-info")
                with Vertical(classes="box", id="devices"):
                    yield Static("PASSIVELY OBSERVED DEVICES")
                    yield DataTable(id="device-table")
            yield Static("Per-device traffic is unavailable without a compatible router exporter. No active scanning is performed.", id="footnote")
            yield Footer()

        def on_mount(self) -> None:
            table = self.query_one(DataTable)
            table.add_columns("Name / MAC", "Address", "Interface", "State")
            self.refresh_data()
            self.set_interval(5, self.refresh_data)

        def action_refresh(self) -> None:
            self.refresh_data()

        def refresh_data(self) -> None:
            try:
                data = _snapshot(db)
                net = data["network"]
                routes = ", ".join(str(item.get("gateway")) for item in net.get("default_gateways", []) if item.get("gateway")) or "unavailable"
                ips = ", ".join(net.get("local_ipv4", [])) or "none"
                dns = ", ".join(net.get("dns_servers", [])) or "unavailable"
                self.query_one("#network-info", Static).update(f"Status: {'configured' if net.get('connection_status') else 'no link'}\nGateway: {routes}\nIPv4: {ips}\nDNS: {dns}\nInterfaces: {len(net.get('interfaces', []))}")
                table = self.query_one(DataTable)
                table.clear()
                for device in data["devices"]:
                    name = device.get("alias") or device.get("hostname") or device.get("mac") or device.get("id")
                    addresses = ", ".join(entry.get("address", "") for entry in device.get("addresses", [])) or device.get("last_ip") or "—"
                    state = "ONLINE" if device.get("online") else (device.get("neighbor_state") or "LEASE / UNKNOWN")
                    table.add_row(str(name), addresses, str(device.get("addresses", [{}])[0].get("interface", "—")), str(state))
            except Exception as exc:
                self.query_one("#network-info", Static).update(f"Error: {exc}")

    WiFiScopeApp().run()
    return 0


def _fallback_menu(db: Database) -> int:
    import sys
    if not sys.stdin.isatty():
        print("Textual is optional. Install with: pip install 'wifiscope-x[tui]'", file=sys.stderr)
        return 2
    choices = {"1": "System Overview", "2": "Network Information", "3": "Connected Devices", "4": "Bandwidth Snapshot", "5": "Privacy & Permissions", "q": "Exit"}
    while True:
        print("\nWiFiScope X — Authorized Network Monitoring")
        for key, label in choices.items():
            print(f"  {key}. {label}")
        selection = input("Select: ").strip().lower()
        if selection == "q":
            return 0
        if selection not in choices:
            print("Choose one of the listed options.")
            continue
        if selection in {"1", "2"}:
            print(json.dumps(collect_network_info(), indent=2))
        elif selection == "3":
            devices = collect_devices()
            db.upsert_devices(devices)
            print(json.dumps(db.list_devices(), indent=2))
        elif selection == "4":
            print(json.dumps(record_sample(db, read_interface_counters()), indent=2))
        elif selection == "5":
            print("Passive neighbor data only; host counters are not per-device. DNS attribution is disabled by default.")
