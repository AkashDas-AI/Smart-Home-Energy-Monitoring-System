"""Unit tests for electrical power calculations.

Author: Akash Das
"""

from copy import deepcopy
import math

import pytest

from backend.calculations import (
    PowerCalculationError,
    PowerCalculationResult,
    calculate_power,
)


def _valid_measurement() -> dict:
    return {
        "device_id": "sim-heater-01",
        "timestamp": "2026-12-27T07:00:00Z",
        "voltage_v": 230.0,
        "current_a": 5.0,
        "active_power_w": 1035.0,
        "energy_kwh": 0.5,
        "power_factor": 0.9,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": "simulation",
    }


def test_valid_power_calculations_and_immutability() -> None:
    measurement = _valid_measurement()
    snapshot = deepcopy(measurement)

    res = calculate_power(measurement)
    assert isinstance(res, PowerCalculationResult)
    assert res.status == "ok"
    assert res.warnings == ()
    assert res.apparent_power_va == pytest.approx(1150.0, rel=1e-6)
    assert res.active_power_w == pytest.approx(1035.0, rel=1e-6)
    assert res.reactive_power_var == pytest.approx(math.sqrt(1150.0**2 - 1035.0**2), rel=1e-6)
    assert res.power_factor == pytest.approx(0.9, rel=1e-6)
    assert res.power_difference_w == pytest.approx(0.0, abs=1e-6)
    assert measurement == snapshot


def test_zero_current_and_off_appliance_and_zero_apparent_power() -> None:
    off = _valid_measurement()
    off.update(
        {
            "current_a": 0.0,
            "active_power_w": 0.0,
            "power_factor": 0.0,
            "appliance_status": "OFF",
        }
    )
    res_off = calculate_power(off)
    assert res_off.status == "ok"
    assert res_off.apparent_power_va == 0.0
    assert res_off.active_power_w == 0.0
    assert res_off.reactive_power_var == 0.0
    assert res_off.power_factor == 0.0

    on_zero_i = _valid_measurement()
    on_zero_i.update({"current_a": 0.0, "active_power_w": 0.0, "power_factor": 0.9})
    res_zero = calculate_power(on_zero_i)
    assert res_zero.status == "ok"
    assert res_zero.apparent_power_va == 0.0
    assert res_zero.power_factor == 0.0
    assert res_zero.reactive_power_var == 0.0


def test_unity_power_factor_zero_reactive_power() -> None:
    m = _valid_measurement()
    m.update({"voltage_v": 230.0, "current_a": 4.0, "power_factor": 1.0, "active_power_w": 920.0})
    res = calculate_power(m)
    assert res.status == "ok"
    assert res.apparent_power_va == pytest.approx(920.0)
    assert res.active_power_w == pytest.approx(920.0)
    assert res.reactive_power_var == pytest.approx(0.0, abs=1e-6)


def test_reported_mismatch_and_exceeding_apparent_power_return_warning() -> None:
    mismatch = _valid_measurement()
    mismatch["active_power_w"] = 900.0  # expected 1035.0 W
    res = calculate_power(mismatch)
    assert res.status == "warning"
    assert res.reported_active_power_w == pytest.approx(900.0)
    assert res.active_power_w == pytest.approx(1035.0)
    assert res.power_difference_w == pytest.approx(-135.0)
    assert len(res.warnings) == 1

    over_s = _valid_measurement()
    over_s["active_power_w"] = 1300.0  # exceeds S = 1150 VA
    res_over = calculate_power(over_s)
    assert res_over.status == "warning"
    assert any("exceeds" in w for w in res_over.warnings)


def test_within_rounding_tolerance_is_ok() -> None:
    m = _valid_measurement()
    m["active_power_w"] = 1035.05  # within default 0.1 W tolerance
    res = calculate_power(m)
    assert res.status == "ok"
    assert res.warnings == ()


@pytest.mark.parametrize(
    "field, bad_value",
    [
        ("voltage_v", -230.0),
        ("current_a", -1.0),
        ("active_power_w", -10.0),
        ("power_factor", -0.1),
        ("power_factor", 1.1),
        ("voltage_v", math.nan),
        ("current_a", math.inf),
        ("frequency_hz", 0.0),
        ("frequency_hz", -50.0),
        ("timestamp", "2026-12-27T07:00:00"),
        ("device_id", ""),
        ("source", "invalid"),
        ("appliance_status", "STANDBY"),
    ],
)
def test_invalid_inputs_raise_power_calculation_error(field: str, bad_value) -> None:
    m = _valid_measurement()
    m[field] = bad_value
    with pytest.raises(PowerCalculationError):
        calculate_power(m)


def test_missing_required_field_raises() -> None:
    m = _valid_measurement()
    del m["current_a"]
    with pytest.raises(PowerCalculationError, match="missing required fields"):
        calculate_power(m)


def test_off_appliance_nonzero_current_raises() -> None:
    m = _valid_measurement()
    m["appliance_status"] = "OFF"
    m["current_a"] = 1.0
    m["active_power_w"] = 0.0
    with pytest.raises(PowerCalculationError, match="OFF appliance"):
        calculate_power(m)
