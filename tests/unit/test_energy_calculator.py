"""Unit tests for the Phase 5 per-device energy consumption calculator.

Author: Akash Das
"""

from copy import deepcopy
import math

import pytest

from backend.calculations import (
    EnergyCalculationError,
    EnergyCalculationResult,
    EnergyCalculator,
    PowerCalculationResult,
)


def _power_result(
    device_id: str = "sim-heater-01",
    timestamp: str = "2026-12-27T09:00:00Z",
    active_power_w: float = 1000.0,
    source: str = "simulation",
) -> PowerCalculationResult:
    return PowerCalculationResult(
        device_id=device_id,
        timestamp=timestamp,
        source=source,
        voltage_v=230.0,
        current_a=active_power_w / 230.0 if active_power_w > 0 else 0.0,
        reported_active_power_w=active_power_w,
        active_power_w=active_power_w,
        apparent_power_va=active_power_w,
        reactive_power_var=0.0,
        power_factor=1.0 if active_power_w > 0 else 0.0,
        frequency_hz=50.0,
        power_difference_w=0.0,
        status="ok",
        warnings=(),
    )


def test_first_measurement_initializes_and_constant_power_integrates() -> None:
    calc = EnergyCalculator(max_integration_gap_s=4000.0)
    p0 = _power_result(timestamp="2026-12-27T09:00:00Z", active_power_w=1000.0)
    snap = deepcopy(p0)

    r0 = calc.process(p0)
    assert isinstance(r0, EnergyCalculationResult)
    assert r0.status == "initialized"
    assert r0.previous_active_power_w is None
    assert r0.elapsed_seconds is None
    assert r0.delta_energy_kwh == 0.0
    assert r0.accumulated_energy_kwh == 0.0
    assert p0 == snap

    r1 = calc.process(_power_result(timestamp="2026-12-27T10:00:00Z", active_power_w=1000.0))
    assert r1.status == "integrated"
    assert r1.elapsed_seconds == pytest.approx(3600.0)
    assert r1.delta_energy_kwh == pytest.approx(1.0, abs=1e-9)
    assert r1.accumulated_energy_kwh == pytest.approx(1.0, abs=1e-9)


def test_variable_power_trapezoidal_and_zero_power() -> None:
    calc = EnergyCalculator(max_integration_gap_s=3600.0)
    calc.process(_power_result(timestamp="2026-12-27T09:00:00Z", active_power_w=1000.0))
    r1 = calc.process(_power_result(timestamp="2026-12-27T09:30:00Z", active_power_w=2000.0))
    # ((1000 + 2000) / 2) * 1800 / 3,600,000 = 0.75 kWh
    assert r1.status == "integrated"
    assert r1.delta_energy_kwh == pytest.approx(0.75, abs=1e-9)
    assert r1.accumulated_energy_kwh == pytest.approx(0.75, abs=1e-9)

    r2 = calc.process(_power_result(timestamp="2026-12-27T09:30:10Z", active_power_w=0.0))
    assert r2.status == "integrated"
    assert r2.accumulated_energy_kwh >= r1.accumulated_energy_kwh

    r3 = calc.process(_power_result(timestamp="2026-12-27T09:30:20Z", active_power_w=0.0))
    assert r3.delta_energy_kwh == 0.0
    assert r3.accumulated_energy_kwh == pytest.approx(r2.accumulated_energy_kwh)


def test_independent_multi_device_state_and_snapshot_isolation() -> None:
    calc = EnergyCalculator(max_integration_gap_s=3600.0)
    calc.process(_power_result("d1", "2026-12-27T09:00:00Z", 1000.0))
    calc.process(_power_result("d2", "2026-12-27T09:00:00Z", 500.0))
    calc.process(_power_result("d1", "2026-12-27T10:00:00Z", 1000.0))
    calc.process(_power_result("d2", "2026-12-27T09:30:00Z", 500.0))

    assert calc.get_energy("d1") == pytest.approx(1.0)
    assert calc.get_energy("d2") == pytest.approx(0.25)
    assert calc.get_energy("unknown") == 0.0

    snap = calc.energy_snapshot()
    snap["d1"] = 999.0
    assert calc.get_energy("d1") == pytest.approx(1.0)

    calc.reset("d1")
    assert calc.get_energy("d1") == 0.0
    assert calc.get_energy("d2") == pytest.approx(0.25)

    calc.reset()
    assert calc.energy_snapshot() == {}


def test_duplicate_out_of_order_and_excessive_gap_recovery() -> None:
    calc = EnergyCalculator(max_integration_gap_s=60.0)
    calc.process(_power_result(timestamp="2026-12-27T09:00:00Z", active_power_w=3600.0))
    r1 = calc.process(_power_result(timestamp="2026-12-27T09:00:10Z", active_power_w=3600.0))
    # 3600 W * 10 s / 3,600,000 = 0.01 kWh
    assert r1.accumulated_energy_kwh == pytest.approx(0.01, abs=1e-9)

    r_dup = calc.process(_power_result(timestamp="2026-12-27T09:00:10Z", active_power_w=3600.0))
    assert r_dup.status == "skipped"
    assert r_dup.delta_energy_kwh == 0.0
    assert r_dup.accumulated_energy_kwh == pytest.approx(0.01, abs=1e-9)

    r_old = calc.process(_power_result(timestamp="2026-12-27T09:00:05Z", active_power_w=3600.0))
    assert r_old.status == "skipped"
    assert r_old.delta_energy_kwh == 0.0
    assert r_old.accumulated_energy_kwh == pytest.approx(0.01, abs=1e-9)

    # Gap of 120s > 60s -> skipped, baseline advances
    r_gap = calc.process(_power_result(timestamp="2026-12-27T09:02:10Z", active_power_w=3600.0))
    assert r_gap.status == "skipped"
    assert r_gap.delta_energy_kwh == 0.0
    assert r_gap.accumulated_energy_kwh == pytest.approx(0.01, abs=1e-9)

    # Resumes cleanly from new baseline
    r_resume = calc.process(_power_result(timestamp="2026-12-27T09:02:20Z", active_power_w=3600.0))
    assert r_resume.status == "integrated"
    assert r_resume.delta_energy_kwh == pytest.approx(0.01, abs=1e-9)
    assert r_resume.accumulated_energy_kwh == pytest.approx(0.02, abs=1e-9)


@pytest.mark.parametrize("bad_gap", [0.0, -5.0, math.nan, math.inf, True])
def test_invalid_max_integration_gap_raises(bad_gap) -> None:
    with pytest.raises(EnergyCalculationError):
        EnergyCalculator(max_integration_gap_s=bad_gap)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"device_id": ""},
        {"timestamp": "2026-12-27T09:00:00"},
        {"active_power_w": -10.0},
        {"active_power_w": math.nan},
        {"active_power_w": math.inf},
        {"source": "unknown"},
    ],
)
def test_invalid_inputs_raise_without_corrupting_state(kwargs: dict) -> None:
    calc = EnergyCalculator()
    calc.process(_power_result(timestamp="2026-12-27T09:00:00Z", active_power_w=1000.0))

    with pytest.raises(EnergyCalculationError):
        calc.process(_power_result(**kwargs))

    assert calc.get_energy("sim-heater-01") == 0.0
