"""Unit tests for Phase 6 billing-period and cost analysis.

Author: Akash Das
"""

from dataclasses import FrozenInstanceError
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from backend.calculations import (
    CostCalculationError,
    EnergyCalculationResult,
    TariffConfig,
    calculate_daily_cost,
    calculate_monthly_cost,
    calculate_period_cost,
    month_bounds_utc,
)


def _res(
    device_id: str,
    timestamp: str,
    delta_kwh: float,
    accum_kwh: float,
    status: str = "integrated",
) -> EnergyCalculationResult:
    return EnergyCalculationResult(
        device_id=device_id,
        timestamp=timestamp,
        source="simulation",
        active_power_w=1000.0,
        previous_active_power_w=None if status == "initialized" else 1000.0,
        elapsed_seconds=None if status == "initialized" else 60.0,
        delta_energy_kwh=delta_kwh,
        accumulated_energy_kwh=accum_kwh,
        status=status,
    )


def test_daily_multi_appliance_cost_and_immutability() -> None:
    tariff = TariffConfig(
        rate_per_kwh="8.00",
        fixed_charge="10.00",
        fixed_charge_period="daily",
    )
    items = [
        _res("d1", "2026-12-27T00:00:00Z", 0.0, 0.0, status="initialized"),
        _res("d1", "2026-12-27T10:00:00Z", 1.5, 1.5, status="integrated"),
        _res("d2", "2026-12-27T12:00:00Z", 2.0, 2.0, status="integrated"),
        _res("d1", "2026-12-28T00:00:00Z", 5.0, 6.5, status="integrated"),  # excluded
    ]
    summary = calculate_daily_cost(items, tariff, day=date(2026, 12, 27))
    assert summary.period_type == "daily"
    assert summary.device_count == 2
    assert summary.total_energy_kwh == Decimal("3.5")
    assert summary.total_energy_cost == Decimal("28.000")
    assert summary.fixed_charge == Decimal("10.00")
    assert summary.estimated_total_cost == Decimal("38.000")
    assert summary.included_interval_count == 2
    assert summary.skipped_interval_count == 0

    with pytest.raises(FrozenInstanceError):
        summary.total_energy_kwh = Decimal("0")  # type: ignore[misc]


@pytest.mark.parametrize(
    "year, month, expected_days",
    [
        (2026, 2, 28),   # non-leap Feb
        (2024, 2, 29),   # leap Feb
        (2026, 4, 30),   # 30-day month
        (2026, 12, 31),  # Dec -> Jan year boundary
    ],
)
def test_month_bounds_and_daily_fixed_charge(year: int, month: int, expected_days: int) -> None:
    start, end = month_bounds_utc(year, month)
    assert (end - start).days == expected_days

    tariff = TariffConfig(
        rate_per_kwh="5.00",
        fixed_charge="2.00",
        fixed_charge_period="daily",
    )
    summary = calculate_monthly_cost([], tariff, year=year, month=month)
    assert summary.fixed_charge == Decimal(2 * expected_days)
    assert summary.included_interval_count == 0
    assert len(summary.warnings) >= 1


def test_custom_period_duplicate_skipped_and_day_boundary_attribution() -> None:
    tariff = TariffConfig(
        rate_per_kwh="10.00",
        fixed_charge="50.00",
        fixed_charge_period="billing_period",
    )
    items = [
        _res("d1", "2026-12-27T00:00:05Z", 0.5, 0.5, status="integrated"),
        _res("d1", "2026-12-27T00:00:05Z", 0.5, 0.5, status="integrated"),  # dup skipped
        _res("d1", "2026-12-27T01:00:00Z", 0.0, 0.5, status="skipped"),
    ]
    summary = calculate_period_cost(
        items,
        tariff,
        period_start=datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc),
        period_end=datetime(2026, 12, 29, 0, 0, tzinfo=timezone.utc),
        period_type="custom",
    )
    assert summary.total_energy_kwh == Decimal("0.5")
    assert summary.total_energy_cost == Decimal("5.000")
    assert summary.fixed_charge == Decimal("50.00")
    assert summary.estimated_total_cost == Decimal("55.000")
    assert summary.included_interval_count == 1
    assert summary.skipped_interval_count == 2
    assert any("Duplicate" in w for w in summary.warnings)


def test_mixed_tariff_period_rejected() -> None:
    tariff = TariffConfig(
        rate_per_kwh="8.00",
        effective_from=datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc),
    )
    with pytest.raises(CostCalculationError, match="does not cover"):
        calculate_monthly_cost([], tariff, year=2026, month=12)
