"""Repository interface contracts for Phase 9 SQLite persistence (Task 2).

Defines ``typing.Protocol`` contracts only — concrete SQLite CRUD repository
implementations belong to Phase 9 Task 3.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Protocol

from backend.alerts.models import Alert
from backend.calculations.cost_analysis import BillingPeriodCostSummary
from backend.calculations.energy_calculator import EnergyCalculationResult
from backend.calculations.power_calculator import PowerCalculationResult
from backend.calculations.tariff import TariffConfig


class MeasurementRepository(Protocol):
    """Contract for storing and querying validated sensor measurements."""

    def insert_measurement(
        self,
        measurement: Mapping[str, Any],
        *,
        validation_status: str = "valid",
    ) -> bool:
        """Persist one measurement; return ``True`` if inserted, ``False`` if duplicate."""
        ...

    def get_measurements(
        self,
        *,
        device_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> tuple[dict[str, Any], ...]:
        """Retrieve persisted measurements ordered by UTC timestamp."""
        ...


class PowerRepository(Protocol):
    """Contract for storing and querying Phase 4 power calculation results."""

    def insert_power_result(self, result: PowerCalculationResult) -> bool:
        """Persist one ``PowerCalculationResult``; return ``False`` if duplicate."""
        ...

    def get_power_results(
        self,
        *,
        device_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> tuple[PowerCalculationResult, ...]:
        """Retrieve persisted power calculation results ordered by UTC timestamp."""
        ...


class EnergyRepository(Protocol):
    """Contract for storing and querying Phase 5 energy calculation intervals."""

    def insert_energy_result(self, result: EnergyCalculationResult) -> bool:
        """Persist one ``EnergyCalculationResult`` using interval uniqueness."""
        ...

    def get_latest_energy_result(
        self,
        device_id: str,
        *,
        source: str | None = None,
    ) -> EnergyCalculationResult | None:
        """Retrieve the latest persisted energy record for restart recovery."""
        ...

    def get_energy_results(
        self,
        *,
        device_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        integrated_only: bool = True,
    ) -> tuple[EnergyCalculationResult, ...]:
        """Retrieve persisted energy records ordered by closing UTC timestamp."""
        ...


class CostRepository(Protocol):
    """Contract for immutable tariff snapshots and billing-period cost summaries."""

    def save_tariff_snapshot(self, tariff: TariffConfig) -> str:
        """Persist (or reuse) an immutable tariff snapshot and return its hash."""
        ...

    def save_cost_summary(
        self,
        summary: BillingPeriodCostSummary,
        tariff_hash: str,
    ) -> None:
        """Upsert a billing-period cost summary linked to an immutable tariff snapshot."""
        ...

    def get_cost_summaries(
        self,
        *,
        period_type: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> tuple[dict[str, Any], ...]:
        """Retrieve persisted historical cost summaries."""
        ...


class AlertRepository(Protocol):
    """Contract for latest alert state (``alerts``) and lifecycle events (``alert_events``)."""

    def upsert_alert(self, alert: Alert) -> None:
        """Insert or update the latest state of an ``Alert`` by ``alert_id``."""
        ...

    def append_alert_event(
        self,
        alert: Alert,
        *,
        event_type: str,
        event_timestamp_utc: datetime,
        actor: str | None = None,
    ) -> bool:
        """Append one deduplicated lifecycle event row (created/updated/acknowledged/resolved)."""
        ...

    def get_active_alerts(self) -> tuple[Alert, ...]:
        """Retrieve all persisted ``active`` and ``acknowledged`` alerts."""
        ...

    def get_resolved_history(self, *, limit: int = 200) -> tuple[Alert, ...]:
        """Retrieve bounded resolved alert history."""
        ...

    def get_alert_events(self, alert_id: str) -> tuple[dict[str, Any], ...]:
        """Retrieve chronological lifecycle events for one alert."""
        ...
