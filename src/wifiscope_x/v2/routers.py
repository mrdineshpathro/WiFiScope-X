"""Read-only router adapter contract. No vendor adapter is enabled by default."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


class AdapterUnavailable(RuntimeError):
    """Raised when no authenticated, administrator-configured adapter can serve a request."""


@dataclass(frozen=True, slots=True)
class RouterCapabilities:
    adapter_id: str
    display_name: str
    configured: bool
    inventory: bool = False
    per_device_counters: bool = False
    dns_aggregates: bool = False
    topology: bool = False
    note: str = "No vendor API adapter is included in this release."


@runtime_checkable
class ReadOnlyRouterAdapter(Protocol):
    """Contract for a future adapter using documented, administrator-authorized APIs."""

    def capabilities(self) -> RouterCapabilities: ...

    def read_inventory(self) -> list[dict[str, Any]]: ...

    def read_device_counters(self) -> list[dict[str, Any]]: ...

    def read_aggregate_dns(self) -> list[dict[str, Any]]: ...

    def read_topology(self) -> dict[str, Any]: ...


class RouterRegistry:
    """An empty-by-default registry avoids implying that a router was detected."""

    def __init__(self) -> None:
        self._adapters: dict[str, ReadOnlyRouterAdapter] = {}

    def register(self, adapter: ReadOnlyRouterAdapter) -> None:
        info = adapter.capabilities()
        if not info.configured:
            raise ValueError("router adapter must be explicitly configured before registration")
        if info.adapter_id in self._adapters:
            raise ValueError("router adapter id is already registered")
        self._adapters[info.adapter_id] = adapter

    def capabilities(self) -> list[RouterCapabilities]:
        return [adapter.capabilities() for adapter in self._adapters.values()]

    def get(self, adapter_id: str) -> ReadOnlyRouterAdapter:
        try:
            return self._adapters[adapter_id]
        except KeyError as exc:
            raise AdapterUnavailable("No authorized router adapter is configured") from exc
