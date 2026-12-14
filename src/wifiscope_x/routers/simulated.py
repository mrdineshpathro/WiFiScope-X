"""Deterministic test-only adapter. Its values are never written to live telemetry tables."""
from __future__ import annotations

from .base import RouterCapabilities, RouterClient


class SimulatedRouterAdapter:
    name = "simulated"

    def capabilities(self) -> RouterCapabilities:
        return RouterCapabilities(clients=True, per_device_counters=True, dns_analytics=False,
                                  health_status=True, notes=["Synthetic fixture data; not live network data."])

    def fetch_clients(self) -> list[RouterClient]:
        return [
            RouterClient(mac="02:00:00:00:00:10", addresses=["192.0.2.10"], hostname="sim-laptop",
                         rx_bytes=1_000_000, tx_bytes=500_000, source="simulated"),
            RouterClient(mac="02:00:00:00:00:20", addresses=["2001:db8::20"], hostname="sim-phone",
                         rx_bytes=250_000, tx_bytes=900_000, source="simulated"),
        ]

    def fetch_counters(self) -> list[RouterClient]:
        return self.fetch_clients()
