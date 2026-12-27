"""Unit tests for the virtual sensor simulation subsystem.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone

import pytest

from python_simulation.appliances import ApplianceProfile, build_default_appliances
from python_simulation.sensors import SimulationConfig, VirtualEnergySensor
from python_simulation.simulator import VirtualHomeSimulator

EXPECTED_KEYS = {
    "device_id",
    "timestamp",
    "voltage_v",
    "current_a",
    "active_power_w",
    "energy_kwh",
    "power_factor",
    "frequency_hz",
    "appliance_status",
    "source",
}


def test_default_appliance_profiles() -> None:
    appliances = build_default_appliances()
    assert len(appliances) == 4
    names = {p.name for p in appliances.values()}
    assert names == {"LED Bulb", "Ceiling Fan", "Television", "Electric Heater"}
    for profile in appliances.values():
        assert profile.rated_power_w > 0
        assert 0.0 < profile.power_factor <= 1.0
        assert profile.status == "ON"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"appliance_id": "", "name": "Lamp", "rated_power_w": 10.0, "power_factor": 0.9},
        {"appliance_id": "a1", "name": "", "rated_power_w": 10.0, "power_factor": 0.9},
        {"appliance_id": "a1", "name": "Lamp", "rated_power_w": 0.0, "power_factor": 0.9},
        {"appliance_id": "a1", "name": "Lamp", "rated_power_w": -5.0, "power_factor": 0.9},
        {"appliance_id": "a1", "name": "Lamp", "rated_power_w": 10.0, "power_factor": 0.0},
        {"appliance_id": "a1", "name": "Lamp", "rated_power_w": 10.0, "power_factor": 1.2},
        {
            "appliance_id": "a1",
            "name": "Lamp",
            "rated_power_w": 10.0,
            "power_factor": 0.9,
            "load_variation_pct": 0.9,
        },
        {
            "appliance_id": "a1",
            "name": "Lamp",
            "rated_power_w": 10.0,
            "power_factor": 0.9,
            "pf_variation": 0.5,
        },
    ],
)
def test_invalid_appliance_profile_raises(kwargs: dict) -> None:
    with pytest.raises(ValueError):
        ApplianceProfile(**kwargs)


@pytest.mark.parametrize(
    "cfg_kwargs",
    [
        {"nominal_voltage_v": 0.0},
        {"nominal_voltage_v": 230.0, "voltage_variation_v": -1.0},
        {"nominal_voltage_v": 230.0, "voltage_variation_v": 230.0},
        {"nominal_frequency_hz": 0.0},
        {"nominal_frequency_hz": 50.0, "frequency_variation_hz": 50.0},
        {"max_integration_gap_s": 0.0},
    ],
)
def test_invalid_simulation_config_raises(cfg_kwargs: dict) -> None:
    with pytest.raises(ValueError):
        SimulationConfig(**cfg_kwargs)


def test_off_appliance_produces_zero_current_and_power() -> None:
    profile = ApplianceProfile(
        appliance_id="sim-heater-off",
        name="Electric Heater",
        rated_power_w=1500.0,
        power_factor=0.99,
        is_on=False,
    )
    sensor = VirtualEnergySensor(profile, SimulationConfig(random_seed=7))
    reading = sensor.read(datetime(2026, 12, 27, 5, 0, 0, tzinfo=timezone.utc))

    assert set(reading.keys()) == EXPECTED_KEYS
    assert reading["appliance_status"] == "OFF"
    assert reading["current_a"] == 0.0
    assert reading["active_power_w"] == 0.0
    assert reading["power_factor"] == 0.0
    assert reading["source"] == "simulation"


def test_electrical_parameter_consistency_and_ranges() -> None:
    profile = ApplianceProfile(
        appliance_id="sim-heater-01",
        name="Electric Heater",
        rated_power_w=1500.0,
        power_factor=0.99,
        load_variation_pct=0.05,
        pf_variation=0.01,
    )
    cfg = SimulationConfig(
        nominal_voltage_v=230.0,
        voltage_variation_v=3.0,
        nominal_frequency_hz=50.0,
        frequency_variation_hz=0.15,
        random_seed=42,
    )
    sensor = VirtualEnergySensor(profile, cfg)
    ts = datetime(2026, 12, 27, 5, 0, 0, tzinfo=timezone.utc)

    for step in range(25):
        r = sensor.read(ts + timedelta(seconds=step * 2))
        assert set(r.keys()) == EXPECTED_KEYS
        assert 227.0 <= r["voltage_v"] <= 233.0
        assert 49.85 <= r["frequency_hz"] <= 50.15
        assert 0.0 < r["power_factor"] <= 1.0
        assert r["current_a"] > 0.0
        expected_p = r["voltage_v"] * r["current_a"] * r["power_factor"]
        assert abs(r["active_power_w"] - expected_p) < 0.05
        assert r["source"] == "simulation"
        assert r["appliance_status"] == "ON"


def test_energy_accumulation_exact_constant_load() -> None:
    profile = ApplianceProfile(
        appliance_id="sim-test-1kw",
        name="Test Resistive Load",
        rated_power_w=1000.0,
        power_factor=1.0,
        load_variation_pct=0.0,
        pf_variation=0.0,
    )
    cfg = SimulationConfig(
        nominal_voltage_v=250.0,
        voltage_variation_v=0.0,
        nominal_frequency_hz=50.0,
        frequency_variation_hz=0.0,
        random_seed=1,
        max_integration_gap_s=4000.0,
    )
    sensor = VirtualEnergySensor(profile, cfg)
    t0 = datetime(2026, 12, 27, 5, 0, 0, tzinfo=timezone.utc)

    r0 = sensor.read(t0)
    r1 = sensor.read(t0 + timedelta(seconds=3600))
    assert r0["energy_kwh"] == 0.0
    assert r1["active_power_w"] == 1000.0
    assert abs(r1["energy_kwh"] - 1.0) < 1e-6


def test_energy_ignores_duplicate_out_of_order_and_large_gaps() -> None:
    profile = ApplianceProfile(
        appliance_id="sim-gap-test",
        name="Fan",
        rated_power_w=100.0,
        power_factor=1.0,
        load_variation_pct=0.0,
        pf_variation=0.0,
    )
    cfg = SimulationConfig(
        nominal_voltage_v=250.0,
        voltage_variation_v=0.0,
        frequency_variation_hz=0.0,
        max_integration_gap_s=10.0,
    )
    sensor = VirtualEnergySensor(profile, cfg)
    t0 = datetime(2026, 12, 27, 5, 0, 0, tzinfo=timezone.utc)

    r1 = sensor.read(t0)
    r_dup = sensor.read(t0)
    r_back = sensor.read(t0 - timedelta(seconds=5))
    assert r_dup["energy_kwh"] == r1["energy_kwh"]
    assert r_back["energy_kwh"] == r1["energy_kwh"]

    r_step = sensor.read(t0 + timedelta(seconds=10))
    assert r_step["energy_kwh"] > r1["energy_kwh"]
    energy_before_gap = r_step["energy_kwh"]

    # Gap exceeds max_integration_gap_s (10s) -> skipped, no phantom jump
    r_gap = sensor.read(t0 + timedelta(seconds=1000))
    assert r_gap["energy_kwh"] == energy_before_gap


def test_timestamp_validity_and_naive_rejection() -> None:
    profile = ApplianceProfile(
        appliance_id="sim-ts-test",
        name="LED Bulb",
        rated_power_w=10.0,
        power_factor=0.92,
    )
    sensor = VirtualEnergySensor(profile, SimulationConfig(random_seed=9))

    with pytest.raises(ValueError):
        sensor.read(datetime(2026, 12, 27, 5, 0, 0))  # naive timestamp rejected

    r = sensor.read()
    assert r["timestamp"].endswith("Z")
    parsed = datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00"))
    assert parsed.tzinfo is not None


def test_repeatability_with_fixed_seed() -> None:
    t0 = datetime(2026, 12, 27, 5, 0, 0, tzinfo=timezone.utc)
    sim_a = VirtualHomeSimulator(config=SimulationConfig(random_seed=123))
    sim_b = VirtualHomeSimulator(config=SimulationConfig(random_seed=123))

    out_a = sim_a.run_steps(steps=3, interval_s=2.0, start_time=t0)
    out_b = sim_b.run_steps(steps=3, interval_s=2.0, start_time=t0)

    assert len(out_a) == 12
    assert out_a == out_b
    assert all(item["source"] == "simulation" for item in out_a)


def test_simulator_invalid_arguments() -> None:
    sim = VirtualHomeSimulator()
    with pytest.raises(ValueError):
        sim.run_steps(steps=0)
    with pytest.raises(ValueError):
        sim.run_steps(steps=1, interval_s=0.0)
