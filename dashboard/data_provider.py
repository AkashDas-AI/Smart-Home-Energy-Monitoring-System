"""Dashboard data-provider protocol and broker-free local simulation provider.

Connects the existing Phase 1–6 simulation, collection, validation, power,
energy, and (optional) cost pipelines to the Streamlit dashboard without
duplicating any calculation formulas or introducing MQTT/database dependencies.

Author: Akash Das
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from decimal import Decimal
import logging
import time
from typing import Any, Callable, Protocol

from backend.calculations import (
    CostCalculationError,
    EnergyCalculationProcessor,
    EnergyCalculator,
    HouseholdCostSummary,
    PowerCalculationSink,
    TariffConfig,
    calculate_household_cost,
    summarize_energy_results,
)
from dashboard.config import DEFAULT_HISTORY_LIMIT, DEFAULT_REFRESH_INTERVAL_S
from python_simulation.collection import (
    DataCollectionManager,
    InMemorySink,
    VirtualSimulatorProvider,
)
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator


class DashboardDataProvider(Protocol):
    """Contract decoupling Streamlit UI pages from telemetry sources."""

    def get_status(self) -> dict[str, Any]:
        """Return monitoring status, active source tag, freshness, and errors."""
        ...

    def get_latest_readings(self) -> list[dict[str, Any]]:
        """Return latest validated readings per tracked device."""
        ...

    def get_history(self) -> list[dict[str, Any]]:
        """Return bounded session historical household power samples."""
        ...


class LocalSimulationDataProvider:
    """In-process simulation provider backed by the existing Phase 2–6 pipeline.

    Does not invent tariff rates: ``tariff`` defaults to ``None``, in which case
    cost outputs remain ``None`` (displayed as ``"Unavailable"``).
    """

    def __init__(
        self,
        *,
        simulator: VirtualHomeSimulator | None = None,
        tariff: TariffConfig | None = None,
        refresh_interval_s: float = DEFAULT_REFRESH_INTERVAL_S,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
        monotonic_fn: Callable[[], float] = time.monotonic,
        clock_fn: Callable[[], datetime] | None = None,
    ) -> None:
        if refresh_interval_s <= 0:
            raise ValueError("refresh_interval_s must be greater than 0")
        if history_limit < 1:
            raise ValueError("history_limit must be at least 1")

        self.refresh_interval_s = float(refresh_interval_s)
        self.history_limit = history_limit
        self.tariff = tariff
        self._monotonic_fn = monotonic_fn
        self._clock_fn = clock_fn if clock_fn is not None else (lambda: datetime.now(timezone.utc))
        self._logger = logging.getLogger(__name__)

        self._last_sample_mono: float | None = None
        self._last_sample_ts: str | None = None
        self._last_error: str | None = None
        self._latest_readings: dict[str, dict[str, Any]] = {}
        self._household_history: deque[dict[str, Any]] = deque(maxlen=history_limit)
        self._energy_results_history: deque[Any] = deque(maxlen=history_limit * 4)
        self._raw_sink = InMemorySink()

        self.simulator: VirtualHomeSimulator | None = None
        self.energy_processor = EnergyCalculationProcessor(calculator=EnergyCalculator())
        self.power_sink = PowerCalculationSink(
            downstream=self._raw_sink,
            result_callback=self.energy_processor.handle_power_batch,
        )
        self.manager: DataCollectionManager | None = None

        try:
            self.simulator = (
                simulator
                if simulator is not None
                else VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
            )
            sim_provider = VirtualSimulatorProvider(self.simulator)
            self.manager = DataCollectionManager(
                provider=sim_provider,
                sink=self.power_sink,
            )
            self.manager.start()
        except Exception as exc:
            self._last_error = f"Simulator initialization failed: {exc}"
            self._logger.error(self._last_error)

    @property
    def sample_count(self) -> int:
        """Number of household samples currently retained in bounded history."""
        return len(self._household_history)

    def sample_if_due(self, *, force: bool = False) -> bool:
        """Collect one cycle only if ``refresh_interval_s`` has elapsed (or ``force=True``)."""
        if self.manager is None:
            return False

        now_mono = self._monotonic_fn()
        if (
            not force
            and self._last_sample_mono is not None
            and (now_mono - self._last_sample_mono) < self.refresh_interval_s
        ):
            return False

        self._last_sample_mono = now_mono
        self._raw_sink.batches.clear()
        cycle_ts = self._clock_fn()

        try:
            result = self.manager.collect_once(timestamp=cycle_ts)
        except Exception as exc:
            self._last_error = f"Collection cycle failed: {exc}"
            self._logger.error(self._last_error)
            return False

        if result.status == "failed":
            self._last_error = "; ".join(result.errors) or "Collection cycle failed"
            return False

        self._last_error = "; ".join(result.errors) if result.errors else None
        self._last_sample_ts = result.cycle_timestamp

        energy_map = self.energy_processor.energy_snapshot()
        total_power_w = 0.0
        for reading in result.valid_readings:
            device_id = reading["device_id"]
            enriched = dict(reading)
            enriched["accumulated_energy_kwh"] = energy_map.get(device_id, 0.0)
            self._latest_readings[device_id] = enriched
            total_power_w += float(reading["active_power_w"])

        self._household_history.append(
            {
                "timestamp": result.cycle_timestamp,
                "active_power_w": total_power_w,
            }
        )

        if self.energy_processor.last_batch is not None:
            for e_res in self.energy_processor.last_batch.results:
                self._energy_results_history.append(e_res)

        return True

    def get_freshness(self) -> str:
        """Return ``'no_data'``, ``'error'``, ``'stale'``, or ``'live'``."""
        if self._last_error and not self._latest_readings:
            return "error"
        if not self._latest_readings or self._last_sample_mono is None:
            return "no_data"
        if self._last_error:
            return "error"
        age_s = self._monotonic_fn() - self._last_sample_mono
        if age_s > (3.0 * self.refresh_interval_s):
            return "stale"
        return "live"

    def get_status(self) -> dict[str, Any]:
        """Return monitoring status, source tag, freshness, and error state."""
        active_count = sum(
            1
            for r in self._latest_readings.values()
            if r.get("appliance_status") == "ON"
        )
        known_count = (
            len(self.simulator.sensors)
            if self.simulator is not None
            else len(self._latest_readings)
        )
        return {
            "source": "simulation",
            "freshness": self.get_freshness(),
            "last_timestamp": self._last_sample_ts,
            "refresh_interval_s": self.refresh_interval_s,
            "retained_samples": len(self._household_history),
            "history_limit": self.history_limit,
            "known_appliances": known_count,
            "active_appliances": active_count if self._latest_readings else None,
            "error": self._last_error,
            "tariff_configured": self.tariff is not None,
        }

    def get_latest_readings(self) -> list[dict[str, Any]]:
        """Return shallow copies of latest validated readings sorted by device ID."""
        return [
            dict(self._latest_readings[device_id])
            for device_id in sorted(self._latest_readings.keys())
        ]

    def get_history(self) -> list[dict[str, Any]]:
        """Return bounded household active-power history."""
        return [dict(item) for item in self._household_history]

    def get_energy_results(self) -> tuple[Any, ...]:
        """Return an immutable snapshot of retained Phase 5 energy calculation results."""
        return tuple(self._energy_results_history)

    def get_energy_snapshot(self) -> dict[str, float]:
        """Return a shallow copy of the EnergyCalculator per-device accumulated kWh map."""
        return dict(self.energy_processor.energy_snapshot())

    def get_energy_summary(self) -> Any:
        """Return Phase 5 ``HouseholdEnergySummary`` or ``None`` if no readings."""
        if not self._energy_results_history:
            return None
        return summarize_energy_results(
            self._energy_results_history,
            snapshot=self.energy_processor.energy_snapshot(),
        )

    def get_cost_summary(self) -> HouseholdCostSummary | None:
        """Return Phase 6 ``HouseholdCostSummary`` only when a valid tariff is configured."""
        if self.tariff is None:
            return None
        energy_summary = self.get_energy_summary()
        if energy_summary is None:
            return None
        try:
            return calculate_household_cost(energy_summary, self.tariff)
        except CostCalculationError as exc:
            self._last_error = f"Cost calculation error: {exc}"
            self._logger.error(self._last_error)
            return None

    def get_household_kpis(self) -> dict[str, Any]:
        """Return explicit KPI values (``None`` whenever unavailable, never fake zeros)."""
        if not self._latest_readings:
            return {
                "active_power_w": None,
                "total_energy_kwh": None,
                "estimated_cost": None,
                "active_appliances": None,
            }

        active_power_w = sum(
            float(r["active_power_w"]) for r in self._latest_readings.values()
        )
        active_appliances = sum(
            1
            for r in self._latest_readings.values()
            if r.get("appliance_status") == "ON"
        )
        energy_summary = self.get_energy_summary()
        total_energy_kwh = (
            energy_summary.total_energy_kwh if energy_summary is not None else None
        )
        cost_summary = self.get_cost_summary()
        estimated_cost: Decimal | None = (
            cost_summary.display_estimated_total_cost
            if cost_summary is not None
            else None
        )

        return {
            "active_power_w": active_power_w,
            "total_energy_kwh": total_energy_kwh,
            "estimated_cost": estimated_cost,
            "active_appliances": active_appliances,
        }
