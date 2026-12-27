"""Unit tests for sensor measurement validation.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
import math

import pytest

from python_simulation.sensors import (
    SimulationConfig,
    ValidationLimits,
    validate_measurement,
)
from python_simulation.simulator import VirtualHomeSimulator


def _valid_on_reading() -> dict:
    return {
        "device_id": "sim-heater-01",
        "timestamp": "2026-12-27T05:30:00Z",
        "voltage_v": 230.0,
        "current_a": 5.0,
        "active_power_w": 1035.0,
        "energy_kwh": 0.25,
        "power_factor": 0.9,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": "simulation",
    }


def test_valid_on_measurement() -> None:
    result = validate_measurement(_valid_on_reading(), expected_source="simulation")
    assert result.is_valid is True
    assert result.errors == ()


def test_valid_off_measurement() -> None:
    reading = _valid_on_reading()
    reading.update(
        {
            "current_a": 0.0,
            "active_power_w": 0.0,
            "power_factor": 0.0,
            "appliance_status": "OFF",
        }
    )
    result = validate_measurement(reading)
    assert result.is_valid is True


def test_missing_required_fields() -> None:
    reading = _valid_on_reading()
    del reading["voltage_v"]
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("missing required fields" in e for e in result.errors)


def test_empty_device_id() -> None:
    reading = _valid_on_reading()
    reading["device_id"] = "   "
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("device_id" in e for e in result.errors)


@pytest.mark.parametrize(
    "bad_ts",
    ["", "2026-12-27T05:30:00", "2026-12-27T05:30:00+05:30", "not-a-timestamp", 12345],
)
def test_invalid_timestamp(bad_ts) -> None:
    reading = _valid_on_reading()
    reading["timestamp"] = bad_ts
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("timestamp" in e for e in result.errors)


@pytest.mark.parametrize("bad_val", [math.nan, math.inf, -math.inf])
def test_nan_and_infinity_rejected(bad_val: float) -> None:
    reading = _valid_on_reading()
    reading["voltage_v"] = bad_val
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("finite" in e for e in result.errors)


@pytest.mark.parametrize(
    "field",
    ["voltage_v", "current_a", "active_power_w", "energy_kwh"],
)
def test_negative_electrical_measurements_rejected(field: str) -> None:
    reading = _valid_on_reading()
    reading[field] = -1.0
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("negative" in e for e in result.errors)


@pytest.mark.parametrize("bad_pf", [-0.1, 1.05])
def test_invalid_power_factor(bad_pf: float) -> None:
    reading = _valid_on_reading()
    reading["power_factor"] = bad_pf
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("power_factor" in e for e in result.errors)


@pytest.mark.parametrize("bad_freq", [0.0, -50.0, 75.0])
def test_invalid_frequency(bad_freq: float) -> None:
    reading = _valid_on_reading()
    reading["frequency_hz"] = bad_freq
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("frequency_hz" in e for e in result.errors)


def test_invalid_source_and_expected_source_mismatch() -> None:
    reading = _valid_on_reading()
    reading["source"] = "unknown_source"
    assert validate_measurement(reading).is_valid is False

    reading["source"] = "firmware_mock"
    res = validate_measurement(reading, expected_source="hardware")
    assert res.is_valid is False
    assert any("expected" in e for e in res.errors)


def test_invalid_appliance_status() -> None:
    reading = _valid_on_reading()
    reading["appliance_status"] = "STANDBY"
    result = validate_measurement(reading)
    assert result.is_valid is False
    assert any("appliance_status" in e for e in result.errors)


def test_inconsistent_active_power_and_off_nonzero() -> None:
    reading = _valid_on_reading()
    reading["active_power_w"] = 1500.0
    res = validate_measurement(reading)
    assert res.is_valid is False
    assert any("inconsistent" in e for e in res.errors)

    off_bad = _valid_on_reading()
    off_bad["appliance_status"] = "OFF"
    off_bad["current_a"] = 0.5
    off_bad["active_power_w"] = 0.0
    res_off = validate_measurement(off_bad)
    assert res_off.is_valid is False
    assert any("OFF appliance" in e for e in res_off.errors)


def test_energy_sequence_guards() -> None:
    prev = _valid_on_reading()

    # Decreasing energy
    curr_dec = _valid_on_reading()
    curr_dec["timestamp"] = "2026-12-27T05:30:02Z"
    curr_dec["energy_kwh"] = 0.24
    res_dec = validate_measurement(curr_dec, previous=prev)
    assert res_dec.is_valid is False
    assert any("decreased" in e for e in res_dec.errors)

    # Duplicate timestamp with increased energy
    curr_dup = _valid_on_reading()
    curr_dup["energy_kwh"] = 0.26
    res_dup = validate_measurement(curr_dup, previous=prev)
    assert res_dup.is_valid is False
    assert any("duplicate timestamp" in e for e in res_dup.errors)

    # Excessive time gap with increased energy
    curr_gap = _valid_on_reading()
    curr_gap["timestamp"] = "2026-12-27T05:35:00Z"
    curr_gap["energy_kwh"] = 0.30
    res_gap = validate_measurement(curr_gap, previous=prev, limits=ValidationLimits(max_integration_gap_s=60.0))
    assert res_gap.is_valid is False
    assert any("excessive time gap" in e for e in res_gap.errors)


def test_virtual_home_simulator_readings_pass_validation() -> None:
    t0 = datetime(2026, 12, 27, 5, 0, 0, tzinfo=timezone.utc)
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    previous_by_device: dict[str, dict] = {}

    for step in range(5):
        readings = sim.sample_all(
            timestamp=t0 + timedelta(seconds=step * 2),
            validate=True,
        )
        assert len(readings) == 4
        for reading in readings:
            prev = previous_by_device.get(reading["device_id"])
            res = validate_measurement(
                reading,
                previous=prev,
                expected_source="simulation",
            )
            assert res.is_valid is True, f"{reading['device_id']} failed: {res.errors}"
            previous_by_device[reading["device_id"]] = reading
