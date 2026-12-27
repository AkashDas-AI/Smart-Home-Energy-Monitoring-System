"""Unit tests for broker-independent measurement JSON serialization.

Author: Akash Das
"""

from copy import deepcopy
import json
import math

import pytest

from backend.mqtt import (
    SerializationError,
    deserialize_measurement,
    serialize_measurement,
    serialize_measurements,
)
from python_simulation.sensors.measurement_validator import REQUIRED_FIELDS


def _valid_measurement(device_id: str = "sim-led-bulb-01", power_w: float = 10.0) -> dict:
    voltage_v = 230.0
    power_factor = 0.92
    current_a = round(power_w / (voltage_v * power_factor), 4)
    active_power_w = round(voltage_v * current_a * power_factor, 3)
    return {
        "device_id": device_id,
        "timestamp": "2026-12-27T06:00:00Z",
        "voltage_v": voltage_v,
        "current_a": current_a,
        "active_power_w": active_power_w,
        "energy_kwh": 0.125,
        "power_factor": power_factor,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": "simulation",
    }


def test_serialize_valid_measurement_and_field_preservation() -> None:
    measurement = _valid_measurement()
    raw = serialize_measurement(measurement, expected_source="simulation")
    parsed = json.loads(raw)

    assert tuple(parsed.keys()) == REQUIRED_FIELDS
    assert parsed == measurement
    assert isinstance(parsed["voltage_v"], (int, float))
    assert isinstance(parsed["current_a"], (int, float))
    assert isinstance(parsed["active_power_w"], (int, float))
    assert isinstance(parsed["energy_kwh"], (int, float))
    assert isinstance(parsed["power_factor"], (int, float))
    assert isinstance(parsed["frequency_hz"], (int, float))
    assert parsed["timestamp"].endswith("Z")


def test_serialize_is_deterministic_and_does_not_mutate_input() -> None:
    original = _valid_measurement()
    snapshot = deepcopy(original)

    out1 = serialize_measurement(original)
    out2 = serialize_measurement(original)

    assert out1 == out2
    assert original == snapshot


def test_serialize_rejects_invalid_and_missing_fields() -> None:
    bad = _valid_measurement()
    bad["voltage_v"] = -5.0
    with pytest.raises(SerializationError, match="invalid measurement"):
        serialize_measurement(bad)

    missing = _valid_measurement()
    del missing["frequency_hz"]
    with pytest.raises(SerializationError, match="missing required fields"):
        serialize_measurement(missing)


@pytest.mark.parametrize("bad_val", [math.nan, math.inf, -math.inf])
def test_serialize_rejects_nan_and_infinity(bad_val: float) -> None:
    bad = _valid_measurement()
    bad["voltage_v"] = bad_val
    with pytest.raises(SerializationError):
        serialize_measurement(bad)


def test_serialize_rejects_unexpected_fields() -> None:
    extra = _valid_measurement()
    extra["extra_field"] = "unexpected"
    with pytest.raises(SerializationError, match="unexpected measurement fields"):
        serialize_measurement(extra)


def test_deserialize_valid_str_and_bytes_round_trip() -> None:
    original = _valid_measurement()
    payload_str = serialize_measurement(original)
    payload_bytes = payload_str.encode("utf-8")

    assert deserialize_measurement(payload_str) == original
    assert deserialize_measurement(payload_bytes) == original


@pytest.mark.parametrize(
    "bad_payload",
    [
        "{not valid json",
        "",
        "[]",
        '"just a string"',
        "42",
        "null",
        b"\xff\xfe",
    ],
)
def test_deserialize_rejects_malformed_or_non_object_json(bad_payload) -> None:
    with pytest.raises(SerializationError):
        deserialize_measurement(bad_payload)


@pytest.mark.parametrize("bad_const", ["NaN", "Infinity", "-Infinity"])
def test_deserialize_rejects_non_standard_numeric_constants(bad_const: str) -> None:
    m = _valid_measurement()
    raw = serialize_measurement(m).replace("230.0", bad_const)
    with pytest.raises(SerializationError, match="non-standard JSON"):
        deserialize_measurement(raw)


def test_deserialize_rejects_invalid_data_and_unexpected_fields() -> None:
    bad = _valid_measurement()
    bad["source"] = "unknown"
    with pytest.raises(SerializationError, match="invalid measurement"):
        deserialize_measurement(json.dumps(bad))

    extra = _valid_measurement()
    extra["unknown_key"] = 1
    with pytest.raises(SerializationError, match="unexpected measurement fields"):
        deserialize_measurement(json.dumps(extra))


def test_batch_serialization_preserves_order_and_rejects_invalid_entry() -> None:
    m1 = _valid_measurement("sim-led-bulb-01", 10.0)
    m2 = _valid_measurement("sim-ceiling-fan-01", 75.0)
    batch_json = serialize_measurements([m1, m2])
    parsed = json.loads(batch_json)

    assert isinstance(parsed, list)
    assert len(parsed) == 2
    assert [item["device_id"] for item in parsed] == [
        "sim-led-bulb-01",
        "sim-ceiling-fan-01",
    ]
    assert parsed == [m1, m2]

    invalid = _valid_measurement("sim-bad-01", 10.0)
    invalid["power_factor"] = 1.5
    with pytest.raises(SerializationError, match="batch item 1 invalid"):
        serialize_measurements([m1, invalid])
