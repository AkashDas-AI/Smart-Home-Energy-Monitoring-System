"""Unit tests for Phase 7 Task 3 live simulation dashboard integration.

Does not use ``AppTest`` (see DASH-001) or any live MQTT broker.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from backend.calculations import TariffConfig
from dashboard.data_provider import LocalSimulationDataProvider
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator


def test_provider_initialization_empty_and_no_tariff() -> None:
    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        refresh_interval_s=2.0,
        history_limit=300,
    )
    status = provider.get_status()
    assert status["source"] == "simulation"
    assert status["freshness"] == "no_data"
    assert status["retained_samples"] == 0
    assert status["active_appliances"] is None
    assert status["tariff_configured"] is False

    kpis = provider.get_household_kpis()
    assert kpis["active_power_w"] is None
    assert kpis["total_energy_kwh"] is None
    assert kpis["estimated_cost"] is None
    assert kpis["active_appliances"] is None
    assert provider.get_cost_summary() is None


def test_sampling_gate_energy_accumulation_and_stale_detection() -> None:
    mono = [0.0]
    t0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)
    clock = [t0]

    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        refresh_interval_s=2.0,
        history_limit=5,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )

    assert provider.sample_if_due() is True
    assert provider.sample_count == 1
    assert provider.get_freshness() == "live"

    # Rerun before interval elapses -> gated, no duplicate sample
    mono[0] = 1.0
    assert provider.sample_if_due() is False
    assert provider.sample_count == 1

    # After interval -> collects and integrates energy
    mono[0] = 2.0
    clock[0] = t0 + timedelta(seconds=10)
    assert provider.sample_if_due() is True
    assert provider.sample_count == 2

    kpis = provider.get_household_kpis()
    assert kpis["active_power_w"] is not None and kpis["active_power_w"] > 0
    assert kpis["total_energy_kwh"] is not None and kpis["total_energy_kwh"] > 0
    assert kpis["estimated_cost"] is None  # no tariff configured

    # Stale after > 3 * refresh_interval_s (6.0 s)
    mono[0] = 10.0
    assert provider.get_freshness() == "stale"


def test_bounded_history_and_explicit_tariff_cost_calculation() -> None:
    mono = [0.0]
    t0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)
    clock = [t0]
    tariff = TariffConfig(rate_per_kwh=Decimal("8.00"), fixed_charge=Decimal("10.00"))

    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        tariff=tariff,
        refresh_interval_s=2.0,
        history_limit=3,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )

    for step in range(5):
        mono[0] = float(step * 2)
        clock[0] = t0 + timedelta(seconds=step * 2)
        assert provider.sample_if_due() is True

    assert provider.sample_count == 3  # capped at history_limit
    cost = provider.get_cost_summary()
    assert cost is not None
    assert cost.device_count == 4
    assert cost.fixed_charge == Decimal("10.00")
    assert cost.estimated_total_cost == cost.total_energy_cost + Decimal("10.00")
    assert provider.get_household_kpis()["estimated_cost"] == cost.display_estimated_total_cost


def test_invalid_provider_config_raises() -> None:
    with pytest.raises(ValueError):
        LocalSimulationDataProvider(refresh_interval_s=0.0)
    with pytest.raises(ValueError):
        LocalSimulationDataProvider(history_limit=0)


def test_get_or_create_provider_preserves_session_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    import dashboard.state as state_module

    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "session.db"))
    fake_session: dict[str, object] = {}
    monkeypatch.setattr(state_module.st, "session_state", fake_session)

    first = state_module.get_or_create_provider()
    assert first.sample_if_due(force=True) is True
    assert first.sample_count == 1

    second = state_module.get_or_create_provider()
    assert second is first
    assert second.sample_count == 1
    assert second.energy_processor is first.energy_processor


def test_failed_collection_handled_safely_without_crashing() -> None:
    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        refresh_interval_s=2.0,
        history_limit=5,
    )

    def _boom(timestamp: datetime | None = None):
        raise RuntimeError("sensor read failed")

    assert provider.manager is not None
    provider.manager.collect_once = _boom  # type: ignore[method-assign]

    assert provider.sample_if_due(force=True) is False
    assert provider.get_freshness() == "error"
    status = provider.get_status()
    assert status["error"] is not None
    assert "sensor read failed" in status["error"]
    assert status["retained_samples"] == 0
    assert provider.get_household_kpis()["active_power_w"] is None
    assert provider.get_household_kpis()["estimated_cost"] is None
