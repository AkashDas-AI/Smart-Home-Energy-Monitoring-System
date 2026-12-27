"""Deterministic tests for Phase 9 Task 4 persistence coordinator & recovery.

Uses ``tmp_path`` temporary SQLite databases only — never touches any real
project database file.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from backend.alerts import AlertCategory, AlertOperator, AlertRule, AlertScope, AlertSeverity
from backend.calculations import EnergyCalculationResult, EnergyCalculator, PowerCalculationResult
from backend.database import (
    PersistenceCoordinator,
    SqliteEnergyRepository,
    SqliteMeasurementRepository,
    SqlitePowerRepository,
    managed_connection,
)
from dashboard.data_provider import LocalSimulationDataProvider
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _ts(offset_s: int) -> str:
    return (T0 + timedelta(seconds=offset_s)).isoformat().replace("+00:00", "Z")


def test_end_to_end_provider_persistence_and_restart_recovery(tmp_path: Path) -> None:
    db_file = tmp_path / "pipeline.db"
    coord = PersistenceCoordinator(db_file)
    mono = [0.0]
    clock = [T0]

    provider1 = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        persistence_coordinator=coord,
        refresh_interval_s=2.0,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )

    # First cycle initializes energy (status='initialized')
    assert provider1.sample_if_due() is True
    # Second cycle integrates energy (status='integrated')
    mono[0] = 2.0
    clock[0] = T0 + timedelta(seconds=10)
    assert provider1.sample_if_due() is True

    assert coord.last_status == "ok"
    assert coord.persisted_cycles == 2
    snap1 = provider1.get_energy_snapshot()
    assert sum(snap1.values()) > 0.0

    # Verify rows persisted in SQLite
    with managed_connection(db_file) as conn:
        m_count = len(SqliteMeasurementRepository(conn).get_measurements())
        p_count = len(SqlitePowerRepository(conn).get_power_results())
        e_int = SqliteEnergyRepository(conn).get_energy_results(integrated_only=True)
        e_all = SqliteEnergyRepository(conn).get_energy_results(integrated_only=False)
        assert m_count == 8  # 4 devices × 2 cycles
        assert p_count == 8
        assert len(e_int) == 4
        assert len(e_all) == 8  # 4 initialized + 4 integrated

    # Restart simulation with a fresh coordinator & EnergyCalculator
    coord2 = PersistenceCoordinator(db_file)
    calc2 = EnergyCalculator()
    restored = coord2.restore_energy_calculator(calc2)
    assert set(restored.keys()) == set(snap1.keys())
    for dev_id, expected_kwh in snap1.items():
        assert calc2.get_energy(dev_id) == pytest.approx(expected_kwh)

    # Re-running restore does NOT double-count persisted intervals
    coord2.restore_energy_calculator(calc2)
    for dev_id, expected_kwh in snap1.items():
        assert calc2.get_energy(dev_id) == pytest.approx(expected_kwh)

    # Unseen device still starts at 0.0
    assert calc2.get_energy("unseen-device") == 0.0


def test_atomic_rollback_on_partial_write_failure(tmp_path: Path) -> None:
    db_file = tmp_path / "rollback.db"
    coord = PersistenceCoordinator(db_file)

    valid_meas = {
        "device_id": "dev-a",
        "timestamp": _ts(0),
        "voltage_v": 230.0,
        "current_a": 1.0,
        "active_power_w": 230.0,
        "energy_kwh": 0.0,
        "power_factor": 1.0,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": "simulation",
    }
    valid_power = PowerCalculationResult(
        device_id="dev-a",
        timestamp=_ts(0),
        source="simulation",
        voltage_v=230.0,
        current_a=1.0,
        reported_active_power_w=230.0,
        active_power_w=230.0,
        apparent_power_va=230.0,
        reactive_power_var=0.0,
        power_factor=1.0,
        frequency_hz=50.0,
        power_difference_w=0.0,
        status="ok",
    )
    # Broken energy result (missing elapsed_seconds on integrated) forces rollback
    bad_energy = EnergyCalculationResult(
        device_id="dev-a",
        timestamp=_ts(10),
        source="simulation",
        active_power_w=230.0,
        previous_active_power_w=230.0,
        elapsed_seconds=None,
        delta_energy_kwh=0.01,
        accumulated_energy_kwh=0.01,
        status="integrated",
    )

    res = coord.persist_cycle(
        measurements=[valid_meas],
        power_results=[valid_power],
        energy_results=[bad_energy],
    )
    assert res.status == "failed"
    assert coord.last_status == "failed"
    assert coord.last_error is not None

    with managed_connection(db_file) as conn:
        assert SqliteMeasurementRepository(conn).get_measurements() == ()
        assert SqlitePowerRepository(conn).get_power_results() == ()
        assert SqliteEnergyRepository(conn).get_energy_results(integrated_only=False) == ()


def test_failure_isolation_keeps_live_collection_and_alerts_running(tmp_path: Path) -> None:
    db_file = tmp_path / "isolate.db"
    coord = PersistenceCoordinator(db_file)

    rule = AlertRule(
        rule_id="demo-hp",
        name="Illustrative Low Limit",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.HOUSEHOLD,
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=1.0,
    )
    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        alert_rules=[rule],
        persistence_coordinator=coord,
    )

    def _fail_cycle(**kwargs):
        coord._last_status = "failed"
        coord._last_error = "simulated disk full"

    coord.persist_cycle = _fail_cycle  # type: ignore[method-assign]

    assert provider.sample_if_due(force=True) is True
    assert provider.sample_count == 1
    assert len(provider.get_active_alerts()) == 1
    status = provider.get_status()
    assert status["persistence_status"] == "failed"
    assert status["persistence_error"] == "simulated disk full"


def test_restore_empty_db_and_corrupted_path_safe(tmp_path: Path) -> None:
    empty_coord = PersistenceCoordinator(tmp_path / "empty.db")
    calc = EnergyCalculator()
    assert empty_coord.restore_energy_calculator(calc) == {}

    # Simulate DB error during restoration by pointing to deleted/replaced directory
    bad_file = tmp_path / "bad.db"
    bad_coord = PersistenceCoordinator(bad_file, auto_initialize=False)
    bad_file.mkdir()
    assert bad_coord.restore_energy_calculator(calc) == {}
    assert bad_coord.last_status == "failed"
    assert bad_coord.last_error is not None
