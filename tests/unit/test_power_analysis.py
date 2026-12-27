"""Unit tests for power factor classification and electrical parameter analysis.

Author: Akash Das
"""

from copy import deepcopy
import math

import pytest

from backend.calculations import (
    PowerAnalysisResult,
    PowerCalculationResult,
    analyze_power,
    calculate_power,
    classify_power_factor,
)


def _measurement(
    current_a: float = 5.0,
    power_factor: float = 0.9,
    reported_power_w: float | None = None,
    status: str = "ON",
) -> dict:
    voltage_v = 230.0
    calc_p = round(voltage_v * current_a * power_factor, 3)
    return {
        "device_id": "sim-test-01",
        "timestamp": "2026-12-27T08:00:00Z",
        "voltage_v": voltage_v,
        "current_a": current_a,
        "active_power_w": calc_p if reported_power_w is None else reported_power_w,
        "energy_kwh": 0.25,
        "power_factor": power_factor,
        "frequency_hz": 50.0,
        "appliance_status": status,
        "source": "simulation",
    }


@pytest.mark.parametrize(
    "pf, expected",
    [
        (1.0, "near_unity"),
        (0.95, "near_unity"),
        (0.90, "good"),
        (0.85, "good"),
        (0.80, "moderate"),
        (0.70, "moderate"),
        (0.69, "low"),
        (0.0, "low"),
    ],
)
def test_classify_power_factor_categories(pf: float, expected: str) -> None:
    assert classify_power_factor(pf) == expected


@pytest.mark.parametrize("bad_pf", [-0.1, 1.05, math.nan, math.inf, -math.inf, True])
def test_classify_power_factor_rejects_invalid_inputs(bad_pf) -> None:
    with pytest.raises(ValueError):
        classify_power_factor(bad_pf)


def test_zero_power_and_off_appliance_classified_as_no_load() -> None:
    off_calc = calculate_power(_measurement(current_a=0.0, power_factor=0.0, status="OFF"))
    off_analysis = analyze_power(off_calc)
    assert isinstance(off_analysis, PowerAnalysisResult)
    assert off_analysis.power_factor_classification == "no_load"
    assert off_analysis.status == "ok"
    assert off_analysis.warnings == ()
    assert len(off_analysis.observations) == 1

    zero_i_calc = calculate_power(_measurement(current_a=0.0, power_factor=0.85, status="ON"))
    zero_i_analysis = analyze_power(zero_i_calc)
    assert zero_i_analysis.power_factor_classification == "no_load"
    assert zero_i_analysis.status == "ok"


def test_low_pf_and_mismatch_warning_propagation_and_immutability() -> None:
    low_calc = calculate_power(_measurement(current_a=2.0, power_factor=0.6))
    snapshot = deepcopy(low_calc)
    low_analysis = analyze_power(low_calc)

    assert low_analysis.power_factor_classification == "low"
    assert low_analysis.status == "warning"
    assert any("Low indicative power factor" in w for w in low_analysis.warnings)
    assert low_analysis.reactive_power_var == pytest.approx(low_calc.reactive_power_var)
    assert low_calc == snapshot

    mismatch_calc = calculate_power(
        _measurement(current_a=5.0, power_factor=0.9, reported_power_w=850.0)
    )
    mismatch_analysis = analyze_power(mismatch_calc)
    assert mismatch_analysis.power_factor_classification == "good"
    assert mismatch_analysis.status == "warning"
    assert any("differs from" in w for w in mismatch_analysis.warnings)


def test_unavailable_reactive_power_warns() -> None:
    manual = PowerCalculationResult(
        device_id="d1",
        timestamp="2026-12-27T08:00:00Z",
        source="simulation",
        voltage_v=230.0,
        current_a=2.0,
        reported_active_power_w=460.0,
        active_power_w=460.0,
        apparent_power_va=460.0,
        reactive_power_var=None,
        power_factor=1.0,
        frequency_hz=50.0,
        power_difference_w=0.0,
        status="ok",
        warnings=(),
    )
    res = analyze_power(manual)
    assert res.status == "warning"
    assert any("unavailable" in w for w in res.warnings)
