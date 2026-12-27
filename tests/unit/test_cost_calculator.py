"""Unit tests for the Phase 6 electricity cost calculation engine.

Author: Akash Das
"""

from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from decimal import Decimal
import math

import pytest

from backend.calculations import (
    ApplianceEnergySummary,
    CostCalculationError,
    EnergyCalculationResult,
    TariffConfig,
    calculate_appliance_cost,
    calculate_household_cost,
    summarize_energy_results,
)


def _summary(
    device_id: str,
    energy_kwh: float,
    timestamp: str = "2026-12-27T10:00:00Z",
) -> ApplianceEnergySummary:
    return ApplianceEnergySummary(
        device_id=device_id,
        active_power_w=1000.0,
        accumulated_energy_kwh=energy_kwh,
        last_timestamp=timestamp,
        integrated_interval_count=1,
        skipped_interval_count=0,
    )


def test_single_and_multi_appliance_household_cost_with_fixed_charge() -> None:
    tariff = TariffConfig(
        rate_per_kwh=Decimal("8.00"),
        fixed_charge=Decimal("50.00"),
        fixed_charge_period="billing_period",
    )
    a = _summary("appliance-a", 1.5)
    b = _summary("appliance-b", 2.0)

    res_a = calculate_appliance_cost(a, tariff)
    assert res_a.energy_cost == Decimal("12.000")
    assert res_a.display_energy_cost == Decimal("12.00")
    assert res_a.currency == "INR"
    assert res_a.currency_symbol == "₹"

    hh = calculate_household_cost([a, b], tariff)
    assert hh.device_count == 2
    assert hh.total_energy_kwh == Decimal("3.5")
    assert hh.total_energy_cost == Decimal("28.000")
    assert hh.display_total_energy_cost == Decimal("28.00")
    assert hh.fixed_charge == Decimal("50.00")
    assert hh.estimated_total_cost == Decimal("78.000")
    assert hh.display_estimated_total_cost == Decimal("78.00")

    with pytest.raises(FrozenInstanceError):
        hh.estimated_total_cost = Decimal("0")  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        res_a.energy_cost = Decimal("0")  # type: ignore[misc]


def test_daily_fixed_charge_and_empty_household() -> None:
    daily_tariff = TariffConfig(
        rate_per_kwh="5.00",
        fixed_charge="10.00",
        fixed_charge_period="daily",
    )
    hh = calculate_household_cost([_summary("d1", 2.0)], daily_tariff, billing_days=3)
    assert hh.total_energy_cost == Decimal("10.000")
    assert hh.fixed_charge == Decimal("30.00")
    assert hh.estimated_total_cost == Decimal("40.000")

    empty = calculate_household_cost([], daily_tariff, billing_days=2)
    assert empty.device_count == 0
    assert empty.total_energy_kwh == Decimal("0")
    assert empty.total_energy_cost == Decimal("0")
    assert empty.fixed_charge == Decimal("20.00")
    assert empty.estimated_total_cost == Decimal("20.00")

    with pytest.raises(CostCalculationError):
        calculate_household_cost([], daily_tariff, billing_days=0)


def test_zero_energy_and_zero_rate() -> None:
    zero_rate = TariffConfig(rate_per_kwh="0")
    res = calculate_appliance_cost(_summary("d1", 5.0), zero_rate)
    assert res.energy_cost == Decimal("0")
    assert res.display_energy_cost == Decimal("0.00")

    pos_rate = TariffConfig(rate_per_kwh="7.50")
    res_zero_e = calculate_appliance_cost(_summary("d1", 0.0), pos_rate)
    assert res_zero_e.energy_cost == Decimal("0.000")
    assert res_zero_e.display_energy_cost == Decimal("0.00")


def test_duplicate_device_ids_rejected() -> None:
    tariff = TariffConfig(rate_per_kwh="8.00")
    with pytest.raises(CostCalculationError, match="duplicate device_id"):
        calculate_household_cost([_summary("d1", 1.0), _summary("d1", 1.0)], tariff)


@pytest.mark.parametrize("bad_energy", [-0.1, math.nan, math.inf])
def test_invalid_energy_and_tariff_rejected(bad_energy: float) -> None:
    tariff = TariffConfig(rate_per_kwh="8.00")
    with pytest.raises(CostCalculationError):
        calculate_appliance_cost(_summary("d1", bad_energy), tariff)

    with pytest.raises(CostCalculationError):
        calculate_appliance_cost(_summary("d1", 1.0), "not-a-tariff")  # type: ignore[arg-type]


def test_tariff_effective_window_boundaries() -> None:
    tariff = TariffConfig(
        rate_per_kwh="8.00",
        effective_from=datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc),
        effective_until=datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc),
    )
    assert calculate_appliance_cost(
        _summary("d1", 1.0, "2026-12-27T10:00:00Z"), tariff
    ).display_energy_cost == Decimal("8.00")

    with pytest.raises(CostCalculationError, match="not effective"):
        calculate_appliance_cost(_summary("d1", 1.0, "2026-12-27T09:59:59Z"), tariff)

    with pytest.raises(CostCalculationError, match="not effective"):
        calculate_appliance_cost(_summary("d1", 1.0, "2026-12-27T12:00:00Z"), tariff)


def test_decimal_precision_rounding_round_half_up() -> None:
    # 0.335 kWh * 1.00/kWh = 0.335 -> ROUND_HALF_UP to 2 decimals = 0.34
    tariff = TariffConfig(rate_per_kwh="1.00", display_precision=2)
    a = _summary("d1", 0.334)
    b = _summary("d2", 0.334)
    hh = calculate_household_cost([a, b], tariff)
    assert hh.total_energy_cost == Decimal("0.66800")
    assert hh.display_total_energy_cost == Decimal("0.67")
    assert calculate_appliance_cost(_summary("d3", 0.335), tariff).display_energy_cost == Decimal("0.34")


def test_initialized_skipped_and_household_summary_integration() -> None:
    r_init = EnergyCalculationResult(
        device_id="d1",
        timestamp="2026-12-27T09:00:00Z",
        source="simulation",
        active_power_w=1000.0,
        previous_active_power_w=None,
        elapsed_seconds=None,
        delta_energy_kwh=0.0,
        accumulated_energy_kwh=0.0,
        status="initialized",
    )
    r_skip = EnergyCalculationResult(
        device_id="d1",
        timestamp="2026-12-27T09:00:00Z",
        source="simulation",
        active_power_w=1000.0,
        previous_active_power_w=1000.0,
        elapsed_seconds=0.0,
        delta_energy_kwh=0.0,
        accumulated_energy_kwh=0.0,
        status="skipped",
    )
    tariff = TariffConfig(rate_per_kwh="8.00")
    assert calculate_appliance_cost(r_init, tariff).energy_cost == Decimal("0")
    assert calculate_appliance_cost(r_skip, tariff).energy_cost == Decimal("0")

    hh_energy = summarize_energy_results([r_init, r_skip])
    hh_cost = calculate_household_cost(hh_energy, tariff)
    assert hh_cost.total_energy_kwh == Decimal("0")
    assert hh_cost.estimated_total_cost == Decimal("0")
