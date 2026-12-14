"""Router plugin contracts. Adapters must use documented APIs and explicit credentials."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class RouterCapabilityUnavailable(RuntimeError):
    pass


@dataclass(slots=True)
class RouterCapabilities:
    clients: bool = False
    per_device_counters: bool = False
    dns_analytics: bool = False
    health_status: bool = False
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class RouterClient:
    mac: str | None
    addresses: list[str] = field(default_factory=list)
    hostname: str | None = None
    rx_bytes: int | None = None
    tx_bytes: int | None = None
    source: str = "router"


class RouterAdapter(Protocol):
    """Implementations must time out, validate responses, and never guess capabilities."""
    name: str

    def capabilities(self) -> RouterCapabilities: ...
    def fetch_clients(self) -> list[RouterClient]: ...
    def fetch_counters(self) -> list[RouterClient]: ...


def validate_counter_client(client: RouterClient) -> None:
    if client.rx_bytes is not None and client.rx_bytes < 0:
        raise ValueError("rx_bytes must be non-negative")
    if client.tx_bytes is not None and client.tx_bytes < 0:
        raise ValueError("tx_bytes must be non-negative")
    if client.rx_bytes is not None and not client.mac:
        raise ValueError("per-device counters require a stable MAC identity")
