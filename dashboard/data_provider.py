"""Minimal data-provider contract for future dashboard integration.

No live simulator, MQTT, or database integration is implemented in Phase 7 Task 2.

Author: Akash Das
"""

from __future__ import annotations

from typing import Any, Protocol


class DashboardDataProvider(Protocol):
    """Contract decoupling Streamlit UI pages from telemetry sources.

    Future implementations may include:
    - ``LocalSimulationDataProvider`` (Phase 7 Task 3, broker-free local simulation)
    - ``MqttDashboardProvider`` (optional live MQTT stream)
    - ``SqliteDashboardProvider`` (Phase 9 persistent history)
    """

    def get_status(self) -> dict[str, Any]:
        """Return monitoring status, active source tag, and latest timestamp."""
        ...

    def get_latest_readings(self) -> list[dict[str, Any]]:
        """Return latest validated readings per tracked device."""
        ...

    def get_history(self) -> list[dict[str, Any]]:
        """Return bounded session or persisted historical readings."""
        ...
