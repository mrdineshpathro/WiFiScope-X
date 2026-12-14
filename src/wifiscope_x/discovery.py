"""Device inventory based only on passive neighbor and DHCP lease data."""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import DeviceObservation
from .network import SYS_CLASS_NET, _json_command


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalize_mac(mac: str | None) -> str | None:
    if not mac:
        return None
    value = mac.strip().lower().replace("-", ":")
    if not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", value):
        return None
    return value


def _neighbor_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    ipv4 = _json_command(["ip", "-j", "-4", "neigh", "show"])
    ipv6 = _json_command(["ip", "-j", "-6", "neigh", "show"])
    for collection in (ipv4, ipv6):
        if isinstance(collection, list):
            rows.extend(row for row in collection if isinstance(row, dict))
    if rows:
        return rows
    # Read-only IPv4 ARP fallback. The neighbor table is passive; there is no ping sweep.
    try:
        for line in Path("/proc/net/arp").read_text().splitlines()[1:]:
            fields = line.split()
            if len(fields) >= 6 and fields[2] != "0x0":
                rows.append({"dst": fields[0], "lladdr": fields[3], "dev": fields[5], "state": "STALE"})
    except OSError:
        pass
    return rows


def _lease_rows(paths: tuple[Path, ...] | None = None) -> list[dict[str, Any]]:
    paths = paths or (
        Path("/var/lib/misc/dnsmasq.leases"),
        Path("/var/lib/NetworkManager/dnsmasq-wlan0.leases"),
        Path("/var/lib/dhcp/dhclient.leases"),
        Path("/var/lib/dhcpd/dhcpd.leases"),
    )
    result: list[dict[str, Any]] = []
    for path in paths:
        try:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                # dnsmasq format: expiry MAC IPv4 hostname client-id
                fields = line.split()
                if len(fields) >= 4 and re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", fields[1]):
                    try:
                        ipaddress.ip_address(fields[2])
                    except ValueError:
                        continue
                    result.append({"mac": fields[1], "ip": fields[2], "hostname": fields[3].strip("*"), "source": "dhcp_lease"})
        except OSError:
            continue
    return result


def collect_devices(*, lease_paths: tuple[Path, ...] | None = None) -> list[DeviceObservation]:
    now = _now()
    by_key: dict[str, DeviceObservation] = {}
    for row in _neighbor_rows():
        address = row.get("dst") or row.get("ip")
        try:
            ip = ipaddress.ip_address(str(address))
        except ValueError:
            continue
        mac = _normalize_mac(row.get("lladdr") or row.get("mac"))
        raw_state = row.get("state", "UNKNOWN")
        if isinstance(raw_state, list):
            state = str(raw_state[0] if raw_state else "UNKNOWN").upper()
        else:
            state = str(raw_state).upper()
        if state in {"FAILED", "INCOMPLETE", "NONE"} and not mac:
            continue
        iface = str(row.get("dev") or "") or None
        wireless = bool(iface and ((SYS_CLASS_NET / iface / "wireless").exists() or iface.startswith(("wl", "wlan"))))
        key = f"mac:{mac}" if mac else f"ip:{ip.compressed}"
        observation = by_key.get(key)
        if observation is None:
            observation = DeviceObservation(
                device_id=key, mac=mac, interface=iface,
                connection_type="wireless" if wireless else ("ethernet" if iface else "unknown"),
                neighbor_state=state, online=state in {"REACHABLE", "DELAY", "PROBE"},
                first_seen=now, last_seen=now,
            )
            by_key[key] = observation
        observation.interface = observation.interface or iface
        active_state = state in {"REACHABLE", "DELAY", "PROBE"}
        # Prefer an actively confirmed neighbor state over another stale address for the same MAC.
        if observation.online is not True or active_state:
            observation.neighbor_state = state
        observation.online = bool(observation.online) or active_state
        if ip.version == 4 and ip.compressed not in observation.ipv4:
            observation.ipv4.append(ip.compressed)
        if ip.version == 6 and ip.compressed not in observation.ipv6:
            observation.ipv6.append(ip.compressed)
    for lease in _lease_rows(lease_paths):
        mac = _normalize_mac(lease.get("mac"))
        key = f"mac:{mac}" if mac else f"ip:{lease['ip']}"
        observation = by_key.get(key)
        if observation is None:
            observation = DeviceObservation(device_id=key, mac=mac, source="dhcp_lease", online=False, first_seen=None, last_seen=None)
            by_key[key] = observation
        if lease.get("hostname") and lease["hostname"] not in {"*", "-"}:
            observation.hostname = lease["hostname"]
        try:
            address = ipaddress.ip_address(lease["ip"])
            target = observation.ipv4 if address.version == 4 else observation.ipv6
            if address.compressed not in target:
                target.append(address.compressed)
        except ValueError:
            pass
    return sorted(by_key.values(), key=lambda item: (item.online is not True, item.hostname or item.ipv4 or item.ipv6 or [item.device_id]))


def parse_dnsmasq_leases(lines: list[str]) -> list[dict[str, str]]:
    """Pure parser used by optional adapter tests; does not read files or resolve hosts."""
    parsed: list[dict[str, str]] = []
    for line in lines:
        fields = line.split()
        if len(fields) < 4:
            continue
        mac = _normalize_mac(fields[1])
        try:
            address = str(ipaddress.ip_address(fields[2]))
        except ValueError:
            continue
        if not mac:
            continue
        parsed.append({"expiry": fields[0], "mac": mac, "ip": address,
                       "hostname": "" if fields[3] in {"*", "-"} else fields[3]})
    return parsed
