"""Router adapter plugin package; simulation is deliberately isolated from live data."""
from .base import RouterAdapter, RouterCapabilityUnavailable, RouterCapabilities, RouterClient
from .simulated import SimulatedRouterAdapter

__all__ = ["RouterAdapter", "RouterCapabilityUnavailable", "RouterCapabilities", "RouterClient", "SimulatedRouterAdapter"]
