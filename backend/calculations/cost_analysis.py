"""Billing-period cost analysis using Phase 5 energy deltas and Phase 6 tariffs.

Uses UTC half-open intervals ``[period_start, period_end)`` and preserves
Phase 5 closing-timestamp attribution for intervals crossing day boundaries.

Uses ``decimal.Decimal`` internally and applies ``ROUND_HALF_UP`` only to
``display_*`` fields. Does not fabricate historical data when only in-memory
readings are available (persistence is deferred to Phase 9).

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import math
from typing import Literal

from backend.calculations.cost_calculator import (
    ApplianceCostResult,
    CostCalculationError,
    _parse_utc_timestamp,
    _round_money,
    _to_non_negative_decimal,
    _validate_tariff,
)
from backend.calculations.energy_calculator import EnergyCalculationResult
from backend.calculations.tariff import TariffConfig

PeriodType = Literal["daily", "monthly", "custom"]
_ALLOWED_PERIOD_TYPES: tuple[str, ...] = ("daily", "monthly", "custom")


def _to_utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _require_aware_utc(dt: datetime, field_name: str) -> datetime:
    if not isinstance(dt, datetime) or dt.tzinfo is None or dt.utcoffset() is None:
        raise CostCalculationError(f"{field_name} must be a timezone-aware datetime")
    return dt.astimezone(timezone.utc)


def daily_bounds_utc(day: date) -> tuple[datetime, datetime]:
    """Return half-open UTC bounds ``[day 00:00Z, next_day 00:00Z)``."""
    if not isinstance(day, date):
        raise CostCalculationError("day must be a datetime.date instance")
    start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return start, start + timedelta(days=1)


def month_bounds_utc(year: int, month: int) -> tuple[datetime, datetime]:
    """Return half-open UTC bounds for a calendar month (handles leap years & Dec->Jan)."""
    if isinstance(year, bool) or not isinstance(year, int) or year < 1:
        raise CostCalculationError("year must be a positive integer")
    if isinstance(month, bool) or not isinstance(month, int) or not (1 <= month <= 12):
        raise CostCalculationError("month must be an integer between 1 and 12")
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(year, month + 1, 1, tzinfo=timezone.utc)
    return start, end


@dataclass(frozen=True)
class BillingPeriodCostSummary:
    """Immutable estimated electricity cost summary for a UTC half-open period."""

    period_type: PeriodType
    period_start: str
    period_end: str
    total_energy_kwh: Decimal
    total_energy_cost: Decimal
    display_total_energy_cost: Decimal
    fixed_charge: Decimal
    estimated_total_cost: Decimal
    display_estimated_total_cost: Decimal
    currency: str
    currency_symbol: str
    display_precision: int
    device_count: int
    appliance_costs: tuple[ApplianceCostResult, ...]
    included_interval_count: int
    skipped_interval_count: int
    generated_at: str
    warnings: tuple[str, ...] = ()


def calculate_period_cost(
    results: Iterable[EnergyCalculationResult],
    tariff: TariffConfig,
    *,
    period_start: datetime,
    period_end: datetime,
    period_type: PeriodType = "custom",
    generated_at: str | None = None,
) -> BillingPeriodCostSummary:
    """Estimate electricity cost across UTC half-open interval ``[period_start, period_end)``.

    - Sums **only** ``status == "integrated"`` ``delta_energy_kwh`` values inside the
      requested window (never sums cumulative snapshots or ``initialized``/``skipped``).
    - Rejects duplicate ``(device_id, timestamp)`` integrated entries to prevent
      double counting (records a warning and skips duplicate).
    - Rejects mixed-tariff periods where ``tariff`` does not cover the entire window.
    """
    cfg = _validate_tariff(tariff)
    if period_type not in _ALLOWED_PERIOD_TYPES:
        raise CostCalculationError(f"period_type must be one of {_ALLOWED_PERIOD_TYPES}")

    start_utc = _require_aware_utc(period_start, "period_start")
    end_utc = _require_aware_utc(period_end, "period_end")
    if end_utc <= start_utc:
        raise CostCalculationError("period_end must be after period_start")

    last_instant = end_utc - timedelta(microseconds=1)
    if not cfg.is_effective_at(start_utc) or not cfg.is_effective_at(last_instant):
        raise CostCalculationError(
            f"tariff '{cfg.name}' does not cover the entire period "
            f"[{_to_utc_iso(start_utc)}, {_to_utc_iso(end_utc)}); "
            "mixed-tariff periods are not supported without tariff history switching"
        )

    per_device_kwh: dict[str, Decimal] = {}
    per_device_last_ts: dict[str, str] = {}
    seen_integrated: set[tuple[str, str]] = set()
    included_count = 0
    skipped_count = 0
    warnings: list[str] = []

    for item in results:
        if not isinstance(item, EnergyCalculationResult):
            raise CostCalculationError("results must contain EnergyCalculationResult instances")
        ts = _parse_utc_timestamp(item.timestamp)
        if ts < start_utc or ts >= end_utc:
            continue

        if item.status == "skipped":
            skipped_count += 1
            continue
        if item.status != "integrated":
            continue

        key = (item.device_id, _to_utc_iso(ts))
        if key in seen_integrated:
            warnings.append(
                f"Duplicate integrated interval skipped for {item.device_id} at {key[1]}."
            )
            skipped_count += 1
            continue
        seen_integrated.add(key)

        delta_kwh = _to_non_negative_decimal(item.delta_energy_kwh, "delta_energy_kwh")
        per_device_kwh[item.device_id] = per_device_kwh.get(item.device_id, Decimal("0")) + delta_kwh
        per_device_last_ts[item.device_id] = item.timestamp
        included_count += 1

    if included_count == 0:
        warnings.append(
            "No integrated energy intervals available within the requested period; "
            "estimate may represent partial/incomplete coverage."
        )
    if skipped_count > 0:
        warnings.append(
            f"Incomplete coverage: {skipped_count} skipped interval(s) in requested period."
        )

    appliance_costs: list[ApplianceCostResult] = []
    total_kwh = Decimal("0")
    total_energy_cost = Decimal("0")

    for device_id in sorted(per_device_kwh.keys()):
        dev_kwh = per_device_kwh[device_id]
        dev_cost = dev_kwh * cfg.rate_per_kwh
        appliance_costs.append(
            ApplianceCostResult(
                device_id=device_id,
                consumed_energy_kwh=dev_kwh,
                rate_per_kwh=cfg.rate_per_kwh,
                energy_cost=dev_cost,
                display_energy_cost=_round_money(dev_cost, cfg.display_precision),
                currency=cfg.currency,
                currency_symbol=cfg.currency_symbol,
                display_precision=cfg.display_precision,
                timestamp=per_device_last_ts[device_id],
            )
        )
        total_kwh += dev_kwh
        total_energy_cost += dev_cost

    if cfg.fixed_charge_period == "daily":
        billable_days = math.ceil((end_utc - start_utc).total_seconds() / 86400.0)
        fixed_charge = cfg.fixed_charge * Decimal(billable_days)
    else:
        fixed_charge = cfg.fixed_charge

    estimated_total = total_energy_cost + fixed_charge
    gen_ts = generated_at if generated_at is not None else _to_utc_iso(datetime.now(timezone.utc))

    return BillingPeriodCostSummary(
        period_type=period_type,
        period_start=_to_utc_iso(start_utc),
        period_end=_to_utc_iso(end_utc),
        total_energy_kwh=total_kwh,
        total_energy_cost=total_energy_cost,
        display_total_energy_cost=_round_money(total_energy_cost, cfg.display_precision),
        fixed_charge=fixed_charge,
        estimated_total_cost=estimated_total,
        display_estimated_total_cost=_round_money(estimated_total, cfg.display_precision),
        currency=cfg.currency,
        currency_symbol=cfg.currency_symbol,
        display_precision=cfg.display_precision,
        device_count=len(appliance_costs),
        appliance_costs=tuple(appliance_costs),
        included_interval_count=included_count,
        skipped_interval_count=skipped_count,
        generated_at=gen_ts,
        warnings=tuple(warnings),
    )


def calculate_daily_cost(
    results: Iterable[EnergyCalculationResult],
    tariff: TariffConfig,
    *,
    day: date,
    generated_at: str | None = None,
) -> BillingPeriodCostSummary:
    """Estimate electricity cost for a single UTC calendar day."""
    start, end = daily_bounds_utc(day)
    return calculate_period_cost(
        results,
        tariff,
        period_start=start,
        period_end=end,
        period_type="daily",
        generated_at=generated_at,
    )


def calculate_monthly_cost(
    results: Iterable[EnergyCalculationResult],
    tariff: TariffConfig,
    *,
    year: int,
    month: int,
    generated_at: str | None = None,
) -> BillingPeriodCostSummary:
    """Estimate electricity cost for a single UTC calendar month."""
    start, end = month_bounds_utc(year, month)
    return calculate_period_cost(
        results,
        tariff,
        period_start=start,
        period_end=end,
        period_type="monthly",
        generated_at=generated_at,
    )
