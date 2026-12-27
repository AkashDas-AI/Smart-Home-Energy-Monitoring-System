"""Comprehensive numerical, boundary, and E2E verification for Phase 6 cost modules.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

import pytest

from backend.calculations import (
    ApplianceEnergySummary,
    CostCalculationError,
    EnergyCalculationProcessor,
    EnergyCalculationResult,
    PowerCalculationSink,
    TariffConfig,
    calculate_appliance_cost,
    calculate_household_cost,
    calculate_period_cost,
    summarize_energy_results,
)
from backend.mqtt import serialize_measurement
from python_simulation.collection import (
    DataCollectionManager,
    InMemorySink,
    VirtualSimulatorProvider,
)
from python_simulation.sensors import SimulationConfig
from python_simulation.sensors.measurement_validator import REQUIRED_FIELDS
from python_simulation.simulator import VirtualHomeSimulator


def _summary(device_id: str, kwh: float, ts: str = "2026-12-27T10:00:00Z") -> ApplianceEnergySummary:
    return ApplianceEnergySummary(
        device_id=device_id,
        active_power_w=1000.0,
        accumulated_energy_kwh=kwh,
        last_timestamp=ts,
        integrated_interval_count=1,
        skipped_interval_count=0,
    )


def test_hand_calculated_examples_a_b_c_d_e() -> None:
    # Example A: 1.5 kWh * ₹8 = ₹12.00
    t_flat = TariffConfig(rate_per_kwh="8.00", fixed_charge="50.00", fixed_charge_period="billing_period")
    res_a = calculate_appliance_cost(_summary("a", 1.5), t_flat)
    assert res_a.display_energy_cost == Decimal("12.00")

    # Example B & C: A (₹12) + B (₹16) = ₹28 + ₹50 fixed = ₹78
    hh = calculate_household_cost([_summary("a", 1.5), _summary("b", 2.0)], t_flat)
    assert hh.display_total_energy_cost == Decimal("28.00")
    assert hh.fixed_charge == Decimal("50.00")
    assert hh.display_estimated_total_cost == Decimal("78.00")

    # Example D: Daily fixed charge ₹10/day * 3 days = ₹30 fixed
    t_daily = TariffConfig(rate_per_kwh="8.00", fixed_charge="10.00", fixed_charge_period="daily")
    hh_daily = calculate_household_cost([_summary("a", 1.5)], t_daily, billing_days=3)
    assert hh_daily.fixed_charge == Decimal("30.00")
    assert hh_daily.display_estimated_total_cost == Decimal("42.00")

    # Example E: No premature intermediate rounding (0.334 + 0.334 = 0.668 -> 0.67, not 0.33 + 0.33 = 0.66)
    t_round = TariffConfig(rate_per_kwh="1.00", display_precision=2)
    hh_round = calculate_household_cost([_summary("a", 0.334), _summary("b", 0.334)], t_round)
    assert hh_round.total_energy_cost == Decimal("0.66800")
    assert hh_round.display_total_energy_cost == Decimal("0.67")


@pytest.mark.parametrize(
    "hours, extra_seconds, expected_days",
    [
        (12, 0, 1),    # partial day -> ceil(0.5) = 1
        (24, 0, 1),    # exact 1 day -> 1
        (24, 1, 2),    # 1 day + 1 s -> ceil -> 2
        (24 * 30, 0, 30),  # exact 30 days -> 30
    ],
)
def test_daily_fixed_charge_ceil_duration_boundaries(
    hours: int,
    extra_seconds: int,
    expected_days: int,
) -> None:
    tariff = TariffConfig(rate_per_kwh="5.00", fixed_charge="10.00", fixed_charge_period="daily")
    start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=hours, seconds=extra_seconds)
    summary = calculate_period_cost([], tariff, period_start=start, period_end=end)
    assert summary.fixed_charge == Decimal(10 * expected_days)


def test_exact_tariff_and_period_boundaries() -> None:
    start = datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc)
    exact_tariff = TariffConfig(rate_per_kwh="8.00", effective_from=start, effective_until=end)

    items = [
        EnergyCalculationResult("d1", "2026-12-26T23:59:59Z", "simulation", 100.0, 100.0, 1.0, 1.0, 1.0, "integrated"),
        EnergyCalculationResult("d1", "2026-12-27T00:00:00Z", "simulation", 100.0, 100.0, 1.0, 2.0, 3.0, "integrated"),
        EnergyCalculationResult("d1", "2026-12-28T00:00:00Z", "simulation", 100.0, 100.0, 1.0, 4.0, 7.0, "integrated"),
    ]
    summary = calculate_period_cost(items, exact_tariff, period_start=start, period_end=end)
    assert summary.total_energy_kwh == Decimal("2.0")
    assert summary.display_total_energy_cost == Decimal("16.00")

    # Ending 1 microsecond before period_end must reject mixed coverage
    short_tariff = TariffConfig(
        rate_per_kwh="8.00",
        effective_from=start,
        effective_until=end - timedelta(seconds=1),
    )
    with pytest.raises(CostCalculationError, match="does not cover"):
        calculate_period_cost(items, short_tariff, period_start=start, period_end=end)


def test_end_to_end_energy_to_cost_pipeline_and_mqtt_compatibility() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    downstream = InMemorySink()
    energy_processor = EnergyCalculationProcessor()
    power_sink = PowerCalculationSink(
        downstream=downstream,
        result_callback=energy_processor.handle_power_batch,
    )
    manager = DataCollectionManager(VirtualSimulatorProvider(sim), sink=power_sink)
    manager.start()

    t0 = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)
    manager.collect_once(t0)
    manager.collect_once(t0 + timedelta(seconds=30))

    flat_results = [r for batch in energy_processor.batches for r in batch.results]
    hh_energy = summarize_energy_results(flat_results, snapshot=energy_processor.energy_snapshot())
    tariff = TariffConfig(rate_per_kwh="8.00", fixed_charge="25.00", fixed_charge_period="billing_period")
    hh_cost = calculate_household_cost(hh_energy, tariff)

    assert hh_cost.device_count == 4
    assert hh_cost.total_energy_kwh > Decimal("0")
    assert hh_cost.fixed_charge == Decimal("25.00")
    assert hh_cost.estimated_total_cost == hh_cost.total_energy_cost + Decimal("25.00")
    assert sum(r.energy_cost for r in hh_cost.appliance_results) == hh_cost.total_energy_cost

    # MQTT 10-field compatibility remains intact
    for reading in downstream.all_readings:
        assert tuple(reading.keys()) == REQUIRED_FIELDS
        payload = serialize_measurement(reading, expected_source="simulation")
        assert tuple(json.loads(payload).keys()) == REQUIRED_FIELDS
