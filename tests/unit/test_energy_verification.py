"""Targeted numerical and edge-case verification for Phase 5 energy modules.

Author: Akash Das
"""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import math

import pytest

from backend.calculations import (
    EnergyCalculationResult,
    EnergyCalculator,
    PowerCalculationResult,
    summarize_energy_by_period,
    summarize_energy_results,
)


def _power(device_id: str, ts: str, watts: float) -> PowerCalculationResult:
    return PowerCalculationResult(
        device_id=device_id,
        timestamp=ts,
        source="simulation",
        voltage_v=230.0,
        current_a=watts / 230.0 if watts > 0 else 0.0,
        reported_active_power_w=watts,
        active_power_w=watts,
        apparent_power_va=watts,
        reactive_power_var=0.0,
        power_factor=1.0 if watts > 0 else 0.0,
        frequency_hz=50.0,
        power_difference_w=0.0,
        status="ok",
        warnings=(),
    )


def test_hand_calculated_energy_scenarios() -> None:
    calc = EnergyCalculator(max_integration_gap_s=8000.0)

    # 1000 W for 1 hour = 1.0 kWh
    calc.process(_power("a", "2026-12-27T09:00:00Z", 1000.0))
    ra = calc.process(_power("a", "2026-12-27T10:00:00Z", 1000.0))
    assert ra.delta_energy_kwh == pytest.approx(1.0, abs=1e-9)

    # 500 W for 2 hours = 1.0 kWh
    calc.process(_power("b", "2026-12-27T09:00:00Z", 500.0))
    rb = calc.process(_power("b", "2026-12-27T11:00:00Z", 500.0))
    assert rb.delta_energy_kwh == pytest.approx(1.0, abs=1e-9)

    # Linear ramp 500 W -> 1500 W over 1 hour = ((500+1500)/2) * 1 = 1.0 kWh
    calc.process(_power("c", "2026-12-27T09:00:00Z", 500.0))
    rc = calc.process(_power("c", "2026-12-27T10:00:00Z", 1500.0))
    assert rc.delta_energy_kwh == pytest.approx(1.0, abs=1e-9)

    snap = calc.energy_snapshot()
    summary = summarize_energy_results([ra, rb, rc], snapshot=snap)
    assert summary.total_energy_kwh == pytest.approx(3.0, abs=1e-9)


def test_long_running_fractional_accumulation_accuracy() -> None:
    # 100 W sampled every 10 s for 3600 s (360 intervals) = 0.1 kWh
    calc = EnergyCalculator(max_integration_gap_s=60.0)
    t0 = datetime(2026, 12, 27, 9, 0, 0, tzinfo=timezone.utc)
    for step in range(361):
        ts = (t0 + timedelta(seconds=step * 10)).isoformat().replace("+00:00", "Z")
        calc.process(_power("frac", ts, 100.0))
    assert calc.get_energy("frac") == pytest.approx(0.1, abs=1e-9)


def test_snapshot_preserves_device_without_recent_readings() -> None:
    recent = EnergyCalculationResult(
        device_id="active",
        timestamp="2026-12-27T10:00:00Z",
        source="simulation",
        active_power_w=500.0,
        previous_active_power_w=500.0,
        elapsed_seconds=10.0,
        delta_energy_kwh=0.25,
        accumulated_energy_kwh=0.25,
        status="integrated",
    )
    # "offline" is in snapshot with prior 1.5 kWh even though no recent result arrived
    summary = summarize_energy_results([recent], snapshot={"active": 0.25, "offline": 1.5})
    assert summary.device_count == 2
    assert summary.total_energy_kwh == pytest.approx(1.75, abs=1e-9)


def test_frozen_summary_immutability_and_boundary_attribution() -> None:
    cross_boundary = EnergyCalculationResult(
        device_id="d1",
        timestamp="2026-12-28T00:00:10Z",  # closes interval crossing midnight UTC
        source="simulation",
        active_power_w=1000.0,
        previous_active_power_w=1000.0,
        elapsed_seconds=20.0,
        delta_energy_kwh=0.05,
        accumulated_energy_kwh=0.05,
        status="integrated",
    )
    hourly = summarize_energy_by_period([cross_boundary], period="hourly")
    daily = summarize_energy_by_period([cross_boundary], period="daily")
    assert hourly == {"2026-12-28T00:00:00Z": pytest.approx(0.05)}
    assert daily == {"2026-12-28": pytest.approx(0.05)}

    summary = summarize_energy_results([cross_boundary])
    with pytest.raises(FrozenInstanceError):
        summary.total_energy_kwh = 999.0  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        summary.appliance_summaries[0].accumulated_energy_kwh = 999.0  # type: ignore[misc]


def test_non_finite_energy_result_rejected() -> None:
    bad = EnergyCalculationResult(
        device_id="d1",
        timestamp="2026-12-27T10:00:00Z",
        source="simulation",
        active_power_w=100.0,
        previous_active_power_w=100.0,
        elapsed_seconds=10.0,
        delta_energy_kwh=0.0,
        accumulated_energy_kwh=math.inf,
        status="integrated",
    )
    with pytest.raises(ValueError, match="finite"):
        summarize_energy_results([bad])
