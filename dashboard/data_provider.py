"""Dashboard data-provider protocol and broker-free local simulation provider.

Connects the existing Phase 1–6 simulation, collection, validation, power,
energy, and (optional) cost pipelines to the Streamlit dashboard without
duplicating any calculation formulas or introducing MQTT/database dependencies.

Author: Akash Das
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from datetime import datetime, timezone
from decimal import Decimal
import logging
import time
from typing import Any, Callable, Protocol

from backend.alerts import (
    DEFAULT_ALERT_RULES,
    Alert,
    AlertDetectionEngine,
    AlertLifecycleManager,
    AlertRule,
    AlertSeverity,
    AlertStatus,
    validate_rule_set,
)
from backend.calculations import (
    CostCalculationError,
    EnergyCalculationProcessor,
    EnergyCalculator,
    HouseholdCostSummary,
    PowerCalculationSink,
    TariffConfig,
    calculate_daily_cost,
    calculate_household_cost,
    summarize_energy_results,
)
from backend.database.coordinator import PersistenceCoordinator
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
        alert_rules: Iterable[AlertRule] = DEFAULT_ALERT_RULES,
        alert_history_limit: int = 200,
        persistence_coordinator: PersistenceCoordinator | None = None,
        persistence_init_error: str | None = None,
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
        self._alert_error: str | None = None
        self._latest_readings: dict[str, dict[str, Any]] = {}
        self._household_history: deque[dict[str, Any]] = deque(maxlen=history_limit)
        self._energy_results_history: deque[Any] = deque(maxlen=history_limit * 4)
        self._raw_sink = InMemorySink()

        validated_rules = validate_rule_set(alert_rules)
        self.alert_rules: tuple[AlertRule, ...] = validated_rules
        self.alert_engine = AlertDetectionEngine(validated_rules)
        self.alert_manager = AlertLifecycleManager(
            validated_rules,
            history_limit=alert_history_limit,
        )
        if persistence_coordinator is not None:
            persistence_coordinator.restore_alert_manager(
                self.alert_manager,
                history_limit=alert_history_limit,
            )

        self.simulator: VirtualHomeSimulator | None = None
        self.persistence_coordinator = persistence_coordinator
        self._persistence_init_error = persistence_init_error
        self.energy_processor = EnergyCalculationProcessor(calculator=EnergyCalculator())
        if self.persistence_coordinator is not None:
            self.persistence_coordinator.restore_energy_calculator(
                self.energy_processor.calculator
            )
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

        self._evaluate_alerts(result, cycle_ts)
        if self.persistence_coordinator is not None:
            power_batch = self.power_sink.last_batch
            energy_batch = self.energy_processor.last_batch
            self.persistence_coordinator.persist_cycle(
                measurements=result.valid_readings,
                power_results=power_batch.results if power_batch is not None else (),
                energy_results=energy_batch.results if energy_batch is not None else (),
            )
            self._persist_cost_summary_if_applicable(cycle_ts, energy_batch)
        return True

    def _persist_cost_summary_if_applicable(
        self,
        cycle_ts: datetime,
        energy_batch: Any,
    ) -> None:
        """Persist daily cost summary automatically when a valid tariff and integrated energy exist."""
        if self.persistence_coordinator is None or self.tariff is None:
            return
        if energy_batch is None:
            return
        has_integrated = any(r.status == "integrated" for r in energy_batch.results)
        if not has_integrated:
            return
        try:
            dedup_integrated = [
                r for r in self._energy_results_history if r.status == "integrated"
            ]
            daily_summary = calculate_daily_cost(
                dedup_integrated,
                self.tariff,
                day=cycle_ts.date(),
            )
            self.persistence_coordinator.persist_cost_summary(
                self.tariff,
                daily_summary,
            )
        except CostCalculationError as exc:
            self._last_error = f"Cost summary calculation failed: {exc}"
            self._logger.error(self._last_error)

    def _evaluate_alerts(self, collection_result: Any, cycle_ts: datetime) -> None:
        """Run alert detection and lifecycle updates without interrupting collection."""
        if not self.alert_rules:
            self._alert_error = None
            return
        try:
            power_batch = self.power_sink.last_batch
            energy_batch = self.energy_processor.last_batch
            detections = self.alert_engine.evaluate(
                readings=collection_result.valid_readings,
                power_results=power_batch.results if power_batch is not None else (),
                energy_results=energy_batch.results if energy_batch is not None else (),
                collection_result=collection_result,
                power_batch=power_batch,
                timestamp=cycle_ts,
                data_age_s=0.0,
            )
            before_active = {a.alert_id: a for a in self.alert_manager.active_alerts()}
            changed = self.alert_manager.process_batch(detections)
            if self.persistence_coordinator is not None:
                for alert in changed:
                    if alert.status == AlertStatus.RESOLVED:
                        event_type = "resolved"
                        ev_ts = alert.resolved_at or alert.last_seen_at
                    elif alert.alert_id not in before_active:
                        event_type = "created"
                        ev_ts = alert.first_detected_at
                    else:
                        event_type = "updated"
                        ev_ts = alert.last_seen_at
                    self.persistence_coordinator.persist_alert_transition(
                        alert,
                        event_type=event_type,
                        event_timestamp_utc=ev_ts,
                    )
            self._alert_error = None
        except Exception as exc:
            self._alert_error = f"Alert processing failed: {exc}"
            self._logger.error(self._alert_error)

    def get_active_alerts(self) -> tuple[Alert, ...]:
        """Return immutable snapshot of active and acknowledged alerts."""
        return self.alert_manager.active_alerts()

    def get_alert_history(self) -> tuple[Alert, ...]:
        """Return immutable snapshot of bounded resolved alert history."""
        return self.alert_manager.history()

    def get_alert_summary(self) -> dict[str, Any]:
        """Return compact severity counts and status for Overview & Alerts pages."""
        active = self.alert_manager.active_alerts()
        return {
            "rules_configured": len(self.alert_rules),
            "total_active": len(active),
            "critical": sum(1 for a in active if a.severity == AlertSeverity.CRITICAL),
            "warning": sum(1 for a in active if a.severity == AlertSeverity.WARNING),
            "info": sum(1 for a in active if a.severity == AlertSeverity.INFO),
            "suppressed_count": self.alert_manager.suppressed_count,
            "error": self._alert_error,
        }

    def acknowledge_alert(
        self,
        alert_id: str,
        acknowledged_by: str = "dashboard_user",
        timestamp: datetime | None = None,
    ) -> Alert:
        """Acknowledge an active alert via the session lifecycle manager."""
        acked = self.alert_manager.acknowledge(
            alert_id,
            acknowledged_by,
            timestamp=timestamp,
        )
        if self.persistence_coordinator is not None and acked.acknowledged_at is not None:
            self.persistence_coordinator.persist_alert_transition(
                acked,
                event_type="acknowledged",
                event_timestamp_utc=acked.acknowledged_at,
                actor=acked.acknowledged_by,
            )
        return acked

    def get_historical_energy(
        self,
        *,
        device_id: str | None = None,
        integrated_only: bool = True,
        limit: int = 1000,
    ) -> tuple[Any, ...]:
        """Return bounded persisted energy records, or empty tuple if disabled."""
        if self.persistence_coordinator is None:
            return ()
        return self.persistence_coordinator.get_historical_energy(
            device_id=device_id,
            integrated_only=integrated_only,
            limit=limit,
        )

    def get_historical_cost_summaries(
        self,
        *,
        period_type: str | None = None,
        limit: int = 100,
    ) -> tuple[dict[str, Any], ...]:
        """Return bounded persisted cost summaries, or empty tuple if disabled."""
        if self.persistence_coordinator is None:
            return ()
        return self.persistence_coordinator.get_historical_cost_summaries(
            period_type=period_type,
            limit=limit,
        )

    def get_historical_alerts(self, *, limit: int = 200) -> tuple[Alert, ...]:
        """Return bounded persisted resolved alert history, or empty tuple if disabled."""
        if self.persistence_coordinator is None:
            return ()
        return self.persistence_coordinator.get_historical_alerts(limit=limit)

    def get_historical_alert_events(self, alert_id: str) -> tuple[dict[str, Any], ...]:
        """Return chronological lifecycle events for one alert, or empty tuple if disabled."""
        if self.persistence_coordinator is None:
            return ()
        return self.persistence_coordinator.get_historical_alert_events(alert_id)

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
            "alert_error": self._alert_error,
            "alert_rules_configured": len(self.alert_rules),
            "persistence_status": (
                self.persistence_coordinator.last_status
                if self.persistence_coordinator is not None
                else ("failed" if self._persistence_init_error else "disabled")
            ),
            "persistence_error": (
                self.persistence_coordinator.last_error
                if self.persistence_coordinator is not None
                else self._persistence_init_error
            ),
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
