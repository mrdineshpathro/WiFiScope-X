"""Small, JSON-friendly data models shared by the collectors and API."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class NetworkInterface:
    name: str
    kind: str
    state: str
    mac: str | None = None
    mtu: int | None = None
    ipv4: list[dict[str, Any]] = field(default_factory=list)
    ipv6: list[dict[str, Any]] = field(default_factory=list)
    ssid: str | None = None
    frequency_mhz: int | None = None
    channel: int | None = None
    signal_dbm: int | None = None
    tx_bitrate_mbps: float | None = None
    speed_mbps: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class DeviceObservation:
    device_id: str
    mac: str | None = None
    hostname: str | None = None
    ipv4: list[str] = field(default_factory=list)
    ipv6: list[str] = field(default_factory=list)
    interface: str | None = None
    connection_type: str = "unknown"
    neighbor_state: str | None = None
    online: bool | None = None
    source: str = "system_neighbor_table"
    first_seen: str | None = None
    last_seen: str | None = None
    manufacturer_estimated: str | None = None
    category_estimated: str = "unknown"
    os_estimated: str = "unknown"
    flagged_unknown: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
