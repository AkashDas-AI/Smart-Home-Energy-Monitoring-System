"""Sensor data provider interface and virtual simulator adapter.

Author: Akash Das
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from python_simulation.sensors.virtual_sensor import SIMULATION_SOURCE
from python_simulation.simulator import VirtualHomeSimulator


class SensorDataProvider(Protocol):
    """Protocol abstracting a source of standardized electrical measurements."""

    def list_devices(self) -> list[str]:
        """Return identifiers of all devices available from this provider."""
        ...

    def collect(self, timestamp: datetime | None = None) -> list[dict[str, Any]]:
        """Acquire one batch of raw measurement dicts for the given UTC timestamp."""
        ...

    def source_name(self) -> str:
        """Return the explicit measurement source identifier for this provider."""
        ...


class VirtualSimulatorProvider:
    """Adapter exposing an existing ``VirtualHomeSimulator`` as a data provider.

    Reuses the injected simulator instance across cycles so per-sensor RNG and
    accumulated energy state are preserved without re-initialization.
    """

    def __init__(self, simulator: VirtualHomeSimulator) -> None:
        self.simulator = simulator

    def list_devices(self) -> list[str]:
        """Return configured virtual appliance IDs."""
        return list(self.simulator.sensors.keys())

    def collect(self, timestamp: datetime | None = None) -> list[dict[str, Any]]:
        """Collect one reading per virtual appliance without duplicating validation."""
        return self.simulator.sample_all(timestamp=timestamp, validate=False)

    def source_name(self) -> str:
        """Return the simulation source identifier."""
        return SIMULATION_SOURCE
