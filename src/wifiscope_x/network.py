"""Passive network state inspection using Linux system interfaces and `ip`/`iw`."""
from __future__ import annotations

import ipaddress
import json
import re
import shutil
import socket
import subprocess
import urllib.request
from pathlib import Path
from typing import Any

from .models import NetworkInterface

SYS_CLASS_NET = Path("/sys/class/net")


def _run(args: list[str], timeout: float = 2.0) -> str | None:
    """Run a fixed-argument system query; never invokes a shell."""
    if not shutil.which(args[0]):
        return None
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def _json_command(args: list[str]) -> Any:
    output = _run(args)
    if not output:
        return None
    try:
        return json.loads(output)
    except (json.JSONDecodeError, TypeError):
        return None


def _get_iw_data(name: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    info = _run(["iw", "dev", name, "info"])
    link = _run(["iw", "dev", name, "link"])
    if info:
        match = re.search(r"\bchannel\s+(\d+)\s+\((\d+)\s+MHz\)", info)
        if match:
            result["channel"] = int(match.group(1))
            result["frequency_mhz"] = int(match.group(2))
    if link and "Not connected" not in link:
        ssid = re.search(r"^\s*SSID:\s*(.+)$", link, re.MULTILINE)
        signal = re.search(r"^\s*signal:\s*(-?\d+)\s*dBm", link, re.MULTILINE)
        rate = re.search(r"^\s*tx bitrate:\s*([0-9.]+)\s*MBit/s", link, re.MULTILINE)
        freq = re.search(r"^\s*freq:\s*(\d+)", link, re.MULTILINE)
        if ssid:
            result["ssid"] = ssid.group(1).strip()
        if signal:
            result["signal_dbm"] = int(signal.group(1))
        if rate:
            result["tx_bitrate_mbps"] = float(rate.group(1))
        if freq:
            result["frequency_mhz"] = int(freq.group(1))
    return result


def _read_speed(name: str) -> int | None:
    try:
        speed = int((SYS_CLASS_NET / name / "speed").read_text().strip())
        return speed if speed >= 0 else None
    except (OSError, ValueError):
        return None


def collect_interfaces() -> list[NetworkInterface]:
    links = _json_command(["ip", "-j", "link", "show"])
    addr4 = _json_command(["ip", "-j", "-4", "addr", "show"])
    addr6 = _json_command(["ip", "-j", "-6", "addr", "show"])
    links = links if isinstance(links, list) else []
    v4_by_name: dict[str, list[dict[str, Any]]] = {}
    v6_by_name: dict[str, list[dict[str, Any]]] = {}

    def add_addresses(records: Any, table: dict[str, list[dict[str, Any]]], family: int) -> None:
        if not isinstance(records, list):
            return
        for entry in records:
            name = entry.get("ifname")
            if not name:
                continue
            for item in entry.get("addr_info", []):
                address = item.get("local")
                prefix = item.get("prefixlen")
                if not address:
                    continue
                try:
                    ip = ipaddress.ip_address(address)
                    if ip.is_loopback:
                        continue
                except ValueError:
                    continue
                table.setdefault(name, []).append({
                    "address": address,
                    "prefix_length": prefix,
                    "cidr": f"{address}/{prefix}" if prefix is not None else None,
                    "subnet_mask": str(ipaddress.IPv4Network(f"0.0.0.0/{prefix}").netmask) if family == 4 and prefix is not None else None,
                    "scope": item.get("scope"),
                    "family": family,
                })

    add_addresses(addr4, v4_by_name, 4)
    add_addresses(addr6, v6_by_name, 6)
    if not links:
        # `ip` is absent on a minimal system. sysfs still gives interface names and link state.
        try:
            links = [{"ifname": p.name, "flags": [], "operstate": (p / "operstate").read_text().strip(),
                      "address": (p / "address").read_text().strip()}
                     for p in SYS_CLASS_NET.iterdir()]
        except OSError:
            links = []
    result: list[NetworkInterface] = []
    for row in links:
        name = row.get("ifname")
        if not name:
            continue
        flags = {str(flag).upper() for flag in row.get("flags", [])}
        operstate = str(row.get("operstate", "unknown")).lower()
        state = "up" if "UP" in flags or operstate == "up" else operstate
        is_loopback = name == "lo" or "LOOPBACK" in flags
        wireless = (SYS_CLASS_NET / name / "wireless").exists() or name.startswith(("wl", "wlan"))
        kind = "loopback" if is_loopback else ("wireless" if wireless else "ethernet")
        iface = NetworkInterface(
            name=name,
            kind=kind,
            state=state,
            mac=row.get("address"),
            mtu=row.get("mtu"),
            ipv4=v4_by_name.get(name, []),
            ipv6=v6_by_name.get(name, []),
            speed_mbps=_read_speed(name),
        )
        if wireless:
            for key, value in _get_iw_data(name).items():
                setattr(iface, key, value)
        result.append(iface)
    return sorted(result, key=lambda item: (item.kind == "loopback", item.name))


def default_routes() -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    for family in ("-4", "-6"):
        rows = _json_command(["ip", "-j", family, "route", "show", "default"])
        if isinstance(rows, list):
            routes.extend({**row, "family": 6 if family == "-6" else 4} for row in rows if isinstance(row, dict))
    if routes:
        return routes
    # Fallback to the kernel IPv4 route table; gateway is stored in hex little-endian.
    fallback: list[dict[str, Any]] = []
    try:
        for line in Path("/proc/net/route").read_text().splitlines()[1:]:
            fields = line.split()
            if len(fields) >= 4 and fields[1] == "00000000":
                raw = bytes.fromhex(fields[2])
                fallback.append({"dev": fields[0], "gateway": socket.inet_ntoa(raw[::-1]), "family": 4})
    except (OSError, ValueError):
        pass
    return fallback


def dns_servers() -> list[str]:
    servers: list[str] = []
    try:
        for line in Path("/etc/resolv.conf").read_text(encoding="utf-8", errors="replace").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == "nameserver":
                try:
                    ipaddress.ip_address(parts[1])
                except ValueError:
                    continue
                if parts[1] not in servers:
                    servers.append(parts[1])
    except OSError:
        pass
    return servers


def dhcp_configuration() -> dict[str, Any]:
    """Best-effort NetworkManager DHCP metadata; option values are intentionally omitted."""
    if not shutil.which("nmcli"):
        return {"available": False, "source": None, "interfaces": [],
                "note": "NetworkManager nmcli is unavailable; DHCP details were not inferred."}
    output = _run(["nmcli", "-t", "-f", "DEVICE,STATE,TYPE", "device", "status"])
    records: list[dict[str, Any]] = []
    if output:
        for line in output.splitlines():
            fields = line.split(":")
            if len(fields) < 3 or not fields[0]:
                continue
            name, state, kind = fields[0], fields[1], fields[2]
            if state.lower().startswith("connected"):
                options: dict[str, list[str]] = {}
                for family, field_name in ((4, "IP4.DHCP4.OPTION"), (6, "IP6.DHCP6.OPTION")):
                    raw = _run(["nmcli", "--get-values", field_name, "device", "show", name]) or ""
                    keys = []
                    for option in raw.splitlines():
                        key = option.split("=", 1)[0].strip()
                        if key and key not in keys:
                            keys.append(key)
                    options[f"ipv{family}"] = keys
                records.append({"name": name, "type": kind, "state": state,
                                "dhcp_v4_option_names": options["ipv4"],
                                "dhcp_v6_option_names": options["ipv6"],
                                "dhcp_detected": bool(options["ipv4"] or options["ipv6"])})
    return {"available": bool(records), "source": "NetworkManager" if records else None,
            "interfaces": records, "note": "Only DHCP option names are retained; values are omitted."}


def collect_network_info(*, include_public_ip: bool = False) -> dict[str, Any]:
    interfaces = collect_interfaces()
    routes = default_routes()
    gateways = [{"gateway": route.get("gateway"), "interface": route.get("dev"),
                 "family": route.get("family", 6 if ":" in str(route.get("gateway", "")) else 4)}
                for route in routes]
    local_ipv4 = [address["address"] for item in interfaces for address in item.ipv4]
    local_ipv6 = [address["address"] for item in interfaces for address in item.ipv6]
    active_wifi = next((item for item in interfaces if item.kind == "wireless" and item.state == "up" and item.ssid), None)
    public_ip = None
    if include_public_ip:
        # Explicit opt-in only: the public lookup service will see the caller's public IP.
        try:
            request = urllib.request.Request("https://api.ipify.org", headers={"User-Agent": "WiFiScope-X/1.0"})
            with urllib.request.urlopen(request, timeout=3) as response:
                candidate = response.read(64).decode("ascii", errors="ignore").strip()
                public_ip = str(ipaddress.ip_address(candidate))
        except Exception:
            public_ip = None
    ipv4_default = next((item for item in gateways if item["family"] == 4), None)
    ipv6_default = next((item for item in gateways if item["family"] == 6), None)
    return {
        "interfaces": [item.to_dict() for item in interfaces],
        "default_gateways": gateways,
        "default_gateway": ipv4_default["gateway"] if ipv4_default else None,
        "router_ip": ipv4_default["gateway"] if ipv4_default else (ipv6_default["gateway"] if ipv6_default else None),
        "local_ipv4": local_ipv4,
        "local_ipv6": local_ipv6,
        "dns_servers": dns_servers(),
        "dhcp": dhcp_configuration(),
        "active_wifi": active_wifi.to_dict() if active_wifi else None,
        "connection_status": any(i.state == "up" and i.kind != "loopback" for i in interfaces),
        "ipv4_configured": bool(local_ipv4),
        "ipv6_configured": bool(local_ipv6),
        "ipv4_default_route": ipv4_default is not None,
        "ipv6_default_route": ipv6_default is not None,
        "public_ip": public_ip,
        "public_ip_lookup_performed": include_public_ip,
        "scope_note": "Configured addresses and routes are reported; internet reachability is not actively tested.",
    }
