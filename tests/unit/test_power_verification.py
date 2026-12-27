"""Numerical, boundary, edge-case, and MQTT-compatibility verification for Phase 4.

Author: Akash Das
"""

import pytest

from backend.calculations import (
    PowerCalculationSink,
    analyze_power,
    calculate_power,
    classify_power_factor,
)
from backend.mqtt import (
    MeasurementReceiver,
    build_telemetry_topic,
    serialize_measurement,
)
from python_simulation.collection import (
    DataCollectionManager,
    InMemorySink,
    VirtualSimulatorProvider,
)
from python_simulation.sensors import SimulationConfig
from python_simulation.sensors.measurement_validator import REQUIRED_FIELDS
from python_simulation.simulator import VirtualHomeSimulator


def _make(
    voltage_v: float,
    current_a: float,
    power_factor: float,
    reported_power_w: float | None = None,
    status: str = "ON",
    device_id: str = "sim-verify-01",
) -> dict:
    p = voltage_v * current_a * power_factor if reported_power_w is None else reported_power_w
    return {
        "device_id": device_id,
        "timestamp": "2026-12-27T08:30:00Z",
        "voltage_v": voltage_v,
        "current_a": current_a,
        "active_power_w": p,
        "energy_kwh": 0.1,
        "power_factor": power_factor,
        "frequency_hz": 50.0,
        "appliance_status": status,
        "source": "simulation",
    }


@pytest.mark.parametrize(
    "voltage_v, current_a, pf, exp_p, exp_s, exp_q, exp_cat",
    [
        # Scenario A: Resistive load
        (230.0, 1.0, 1.0, 230.0, 230.0, 0.0, "near_unity"),
        # Scenario B: Mixed load (exact 3-4-5 triangle scaled by 92)
        (230.0, 2.0, 0.8, 368.0, 460.0, 276.0, "moderate"),
        # Scenario C: Low power factor (exact 3-4-5 triangle scaled by 46)
        (230.0, 1.0, 0.6, 138.0, 230.0, 184.0, "low"),
        # Scenario D: Zero-current appliance
        (230.0, 0.0, 0.0, 0.0, 0.0, 0.0, "no_load"),
    ],
)
def test_hand_calculated_scenarios(
    voltage_v: float,
    current_a: float,
    pf: float,
    exp_p: float,
    exp_s: float,
    exp_q: float,
    exp_cat: str,
) -> None:
    calc = calculate_power(_make(voltage_v, current_a, pf))
    assert calc.active_power_w == pytest.approx(exp_p, abs=1e-6)
    assert calc.apparent_power_va == pytest.approx(exp_s, abs=1e-6)
    assert calc.reactive_power_var == pytest.approx(exp_q, abs=1e-6)
    assert calc.power_factor == pytest.approx(pf, abs=1e-6)

    analysis = analyze_power(calc)
    assert analysis.power_factor_classification == exp_cat


@pytest.mark.parametrize(
    "pf, expected_category",
    [
        (1.00, "near_unity"),
        (0.95, "near_unity"),
        (0.94, "good"),
        (0.85, "good"),
        (0.84, "moderate"),
        (0.70, "moderate"),
        (0.69, "low"),
    ],
)
def test_power_factor_boundary_conditions(pf: float, expected_category: str) -> None:
    assert classify_power_factor(pf, apparent_power_va=230.0) == expected_category
    assert classify_power_factor(pf, apparent_power_va=0.0) == "no_load"


def test_zero_voltage_and_tiny_positive_values() -> None:
    zero_v = calculate_power(_make(0.0, 0.0, 0.0, reported_power_w=0.0, status="OFF"))
    assert zero_v.apparent_power_va == 0.0
    assert zero_v.active_power_w == 0.0
    assert zero_v.reactive_power_var == 0.0
    assert zero_v.power_factor == 0.0

    tiny = calculate_power(_make(230.0, 1e-4, 0.9))
    assert tiny.status == "ok"
    assert tiny.apparent_power_va == pytest.approx(0.023, abs=1e-9)
    assert tiny.active_power_w == pytest.approx(0.0207, abs=1e-9)
    assert tiny.reactive_power_var is not None and tiny.reactive_power_var > 0.0


def test_reported_power_slightly_above_apparent_within_tolerance() -> None:
    # S = 230.0 VA, reported P = 230.05 W (within default 0.1 W tolerance)
    res = calculate_power(_make(230.0, 1.0, 1.0, reported_power_w=230.05))
    assert res.status == "ok"
    assert res.warnings == ()


def test_pipeline_preserves_mqtt_subscriber_compatibility() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    downstream = InMemorySink()
    calc_sink = PowerCalculationSink(downstream=downstream)
    manager = DataCollectionManager(VirtualSimulatorProvider(sim), sink=calc_sink)
    manager.start()

    cycle = manager.collect_once()
    assert cycle.status == "ok"
    assert calc_sink.last_batch is not None
    assert calc_sink.last_batch.status == "ok"

    rx_sink = InMemorySink()
    receiver = MeasurementReceiver(sink=rx_sink)

    for reading in downstream.all_readings:
        assert tuple(reading.keys()) == REQUIRED_FIELDS
        topic = build_telemetry_topic(reading["source"], reading["device_id"])
        payload = serialize_measurement(reading)
        assert receiver.process_message(topic, payload) is True

    assert receiver.stats.accepted_count == 4
    assert receiver.stats.rejected_count == 0
