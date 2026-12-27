"""Tests for Phase 9 Task 5 cost, alert lifecycle, restoration & history integration.

Uses ``tmp_path`` temporary SQLite databases only — never touches any real
project database file.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from backend.alerts import (
    AlertCategory,
    AlertLifecycleManager,
    AlertOperator,
    AlertRule,
    AlertScope,
    AlertSeverity,
    AlertStatus,
    DetectionOutcome,
    DetectionResult,
)
from backend.calculations import BillingPeriodCostSummary, TariffConfig
from backend.database import PersistenceCoordinator
from dashboard.data_provider import LocalSimulationDataProvider
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _hp_rule(threshold: float = 1.0) -> AlertRule:
    return AlertRule(
        rule_id="demo-hp",
        name="Illustrative HP",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.HOUSEHOLD,
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=threshold,
    )


def test_tariff_snapshot_and_cost_summary_persistence_and_history(tmp_path: Path) -> None:
    db_file = tmp_path / "cost.db"
    coord = PersistenceCoordinator(db_file)
    t1 = TariffConfig(name="Rate A", rate_per_kwh=Decimal("7.50"), fixed_charge=Decimal("10.00"))
    t2 = TariffConfig(name="Rate B", rate_per_kwh=Decimal("9.25"), fixed_charge=Decimal("10.00"))

    s1 = BillingPeriodCostSummary(
        period_type="daily",
        period_start="2026-12-27T00:00:00Z",
        period_end="2026-12-28T00:00:00Z",
        total_energy_kwh=Decimal("2.0"),
        total_energy_cost=Decimal("15.00"),
        display_total_energy_cost=Decimal("15.00"),
        fixed_charge=Decimal("10.00"),
        estimated_total_cost=Decimal("25.00"),
        display_estimated_total_cost=Decimal("25.00"),
        currency="INR",
        currency_symbol="₹",
        display_precision=2,
        device_count=2,
        appliance_costs=(),
        included_interval_count=4,
        skipped_interval_count=0,
        generated_at="2026-12-28T00:00:00Z",
    )
    s2 = BillingPeriodCostSummary(
        period_type="daily",
        period_start="2026-12-27T00:00:00Z",
        period_end="2026-12-28T00:00:00Z",
        total_energy_kwh=Decimal("2.0"),
        total_energy_cost=Decimal("18.50"),
        display_total_energy_cost=Decimal("18.50"),
        fixed_charge=Decimal("10.00"),
        estimated_total_cost=Decimal("28.50"),
        display_estimated_total_cost=Decimal("28.50"),
        currency="INR",
        currency_symbol="₹",
        display_precision=2,
        device_count=2,
        appliance_costs=(),
        included_interval_count=4,
        skipped_interval_count=0,
        generated_at="2026-12-28T00:00:00Z",
    )

    h1 = coord.persist_cost_summary(t1, s1)
    h1_dup = coord.persist_cost_summary(t1, s1)
    h2 = coord.persist_cost_summary(t2, s2)
    assert h1 is not None and h1 == h1_dup
    assert h2 is not None and h2 != h1

    hist = coord.get_historical_cost_summaries(period_type="daily", limit=10)
    assert len(hist) == 2
    assert hist[0]["tariff_hash"] == h1
    assert hist[0]["estimated_total_cost"] == Decimal("25.00")
    assert hist[1]["tariff_hash"] == h2
    assert hist[1]["estimated_total_cost"] == Decimal("28.50")


def test_alert_lifecycle_persistence_and_restart_restoration(tmp_path: Path) -> None:
    db_file = tmp_path / "alerts.db"
    coord = PersistenceCoordinator(db_file)
    rule = _hp_rule(threshold=1.0)
    mono = [0.0]
    clock = [T0]

    provider1 = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        alert_rules=[rule],
        persistence_coordinator=coord,
        refresh_interval_s=2.0,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )
    # Cycle 1 -> creates alert
    assert provider1.sample_if_due() is True
    active = provider1.get_active_alerts()
    assert len(active) == 1
    alert_id = active[0].alert_id

    # Acknowledge -> persists acknowledged state & event
    provider1.acknowledge_alert(alert_id, acknowledged_by="Akash Das", timestamp=T0 + timedelta(seconds=1))

    # Cycle 2 -> updates acknowledged alert while remaining active
    mono[0] = 2.0
    clock[0] = T0 + timedelta(seconds=5)
    assert provider1.sample_if_due() is True

    events = coord.get_historical_alert_events(alert_id)
    assert [e["event_type"] for e in events] == ["created", "acknowledged", "updated"]

    # Restart into a brand-new provider sharing the SQLite DB
    coord2 = PersistenceCoordinator(db_file)
    provider2 = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        alert_rules=[rule],
        persistence_coordinator=coord2,
    )
    restored_active = provider2.get_active_alerts()
    assert len(restored_active) == 1
    assert restored_active[0].alert_id == alert_id
    assert restored_active[0].status == AlertStatus.ACKNOWLEDGED
    assert restored_active[0].acknowledged_by == "Akash Das"
    # Restoration must NOT duplicate lifecycle events
    assert len(coord2.get_historical_alert_events(alert_id)) == 3

    # Resolve via lifecycle manager and confirm resolved history persists
    resolved = provider2.alert_manager.process(
        DetectionResult(
            rule_id=rule.rule_id,
            category=AlertCategory.HIGH_POWER,
            severity=AlertSeverity.WARNING,
            target_id="household",
            outcome=DetectionOutcome.CLEARED,
            timestamp=T0 + timedelta(seconds=20),
            source="simulation",
            unit="W",
            title=rule.name,
            description="Recovered",
            measured_value=0.0,
            threshold=1.0,
        )
    )
    assert resolved is not None and resolved.status == AlertStatus.RESOLVED
    assert coord2.persist_alert_transition(
        resolved,
        event_type="resolved",
        event_timestamp_utc=T0 + timedelta(seconds=20),
    ) is True

    hist_alerts = provider2.get_historical_alerts(limit=10)
    assert len(hist_alerts) == 1
    assert hist_alerts[0].alert_id == alert_id
    assert hist_alerts[0].status == AlertStatus.RESOLVED

    # Empty/corrupt restoration safety
    fresh_mgr = AlertLifecycleManager([rule])
    bad_file = tmp_path / "bad_alerts.db"
    bad_coord = PersistenceCoordinator(bad_file, auto_initialize=False)
    bad_file.mkdir()
    assert bad_coord.restore_alert_manager(fresh_mgr) == {"active": 0, "resolved": 0}
    assert bad_coord.last_status == "failed"


def test_historical_bounded_retrieval(tmp_path: Path) -> None:
    db_file = tmp_path / "hist.db"
    coord = PersistenceCoordinator(db_file)
    mono = [0.0]
    clock = [T0]
    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        persistence_coordinator=coord,
        refresh_interval_s=2.0,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )
    for step in range(3):
        mono[0] = float(step * 2)
        clock[0] = T0 + timedelta(seconds=step * 5)
        assert provider.sample_if_due() is True

    assert len(coord.get_historical_measurements(limit=5)) == 5
    assert len(coord.get_historical_power(limit=5)) == 5
    assert len(provider.get_historical_energy(integrated_only=True, limit=4)) == 4


def test_automatic_daily_cost_summary_persistence_and_no_tariff_behavior(tmp_path: Path) -> None:
    db_file = tmp_path / "auto_cost.db"
    coord = PersistenceCoordinator(db_file)
    tariff = TariffConfig(name="Auto Flat", rate_per_kwh=Decimal("8.00"), fixed_charge=Decimal("5.00"))
    mono = [0.0]
    clock = [T0]

    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        tariff=tariff,
        persistence_coordinator=coord,
        refresh_interval_s=2.0,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )

    # First cycle initializes energy only -> no cost summary persisted yet
    assert provider.sample_if_due() is True
    assert provider.get_historical_cost_summaries() == ()

    # Second cycle produces integrated energy -> daily cost summary persisted automatically
    mono[0] = 2.0
    clock[0] = T0 + timedelta(seconds=10)
    assert provider.sample_if_due() is True
    summaries = provider.get_historical_cost_summaries(period_type="daily")
    assert len(summaries) == 1
    assert summaries[0]["currency"] == "INR"
    assert summaries[0]["fixed_charge"] == Decimal("5.00")

    # Ordinary rerun does NOT re-persist or duplicate summary
    mono[0] = 2.5
    assert provider.sample_if_due(force=False) is False
    assert len(provider.get_historical_cost_summaries(period_type="daily")) == 1

    # Third cycle on SAME UTC day does NOT create duplicate row
    mono[0] = 5.0
    clock[0] = T0 + timedelta(seconds=20)
    assert provider.sample_if_due() is True
    assert len(provider.get_historical_cost_summaries(period_type="daily")) == 1

    # tariff=None never persists fabricated cost summaries
    db_none = tmp_path / "no_tariff.db"
    coord_none = PersistenceCoordinator(db_none)
    mono_n = [0.0]
    clock_n = [T0]
    p_none = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        tariff=None,
        persistence_coordinator=coord_none,
        refresh_interval_s=2.0,
        monotonic_fn=lambda: mono_n[0],
        clock_fn=lambda: clock_n[0],
    )
    assert p_none.sample_if_due() is True
    mono_n[0] = 2.0
    clock_n[0] = T0 + timedelta(seconds=10)
    assert p_none.sample_if_due() is True
    assert p_none.get_historical_cost_summaries() == ()
