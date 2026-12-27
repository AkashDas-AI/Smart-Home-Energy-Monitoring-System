"""Pure analytics preparation helpers for Energy and Cost dashboard pages.

Reuses Phase 5 (``energy_analysis``) and Phase 6 (``cost_calculator``,
``cost_analysis``) without duplicating calculation formulas or requiring
Streamlit runtime state.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from backend.calculations import (
    BillingPeriodCostSummary,
    CostCalculationError,
    EnergyCalculationResult,
    HouseholdCostSummary,
    HouseholdEnergySummary,
    TariffConfig,
    calculate_daily_cost,
    calculate_household_cost,
    summarize_energy_by_period,
    summarize_energy_results,
)
from backend.calculations.energy_analysis import SummaryPeriod


def _parse_utc_iso(value: str) -> datetime:
    text = value.strip()
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return parsed.astimezone(timezone.utc)


def _normalize_utc_key(value: str) -> str:
    return _parse_utc_iso(value).isoformat().replace("+00:00", "Z")


def deduplicate_energy_results(
    results: Iterable[EnergyCalculationResult],
) -> tuple[tuple[EnergyCalculationResult, ...], int]:
    """Return deduplicated results (preserving first occurrence per device/timestamp).

    Deduplicates ``(device_id, normalized_utc_timestamp, status)`` entries so
    repeated results cannot double-count integrated interval energy or counts.
    """
    unique: list[EnergyCalculationResult] = []
    seen: set[tuple[str, str, str]] = set()
    duplicates = 0

    for item in results:
        if not isinstance(item, EnergyCalculationResult):
            raise TypeError("results must contain EnergyCalculationResult instances")
        key = (item.device_id, _normalize_utc_key(item.timestamp), item.status)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        unique.append(item)

    return tuple(unique), duplicates


def extract_available_devices(results: Iterable[EnergyCalculationResult]) -> tuple[str, ...]:
    """Return sorted unique ``device_id`` values present in retained results."""
    return tuple(sorted({r.device_id for r in results}))


def extract_available_utc_days(results: Iterable[EnergyCalculationResult]) -> tuple[date, ...]:
    """Return sorted unique UTC dates present in retained results."""
    return tuple(sorted({_parse_utc_iso(r.timestamp).date() for r in results}))


@dataclass(frozen=True)
class EnergyAnalyticsView:
    """Immutable view model for the Energy Analytics page."""

    available_devices: tuple[str, ...]
    selected_devices: tuple[str, ...]
    period: SummaryPeriod
    total_results_seen: int
    valid_integrated_count: int
    initialized_count: int
    skipped_count: int
    duplicate_count: int
    time_start: str | None
    time_end: str | None
    is_partial_period: bool
    summary: HouseholdEnergySummary | None
    period_buckets: dict[str, float]


def build_energy_analytics_view(
    results: Iterable[EnergyCalculationResult],
    *,
    snapshot: Mapping[str, float] | None = None,
    selected_devices: Sequence[str] | None = None,
    period: SummaryPeriod = "hourly",
) -> EnergyAnalyticsView:
    """Build a filtered, deduplicated energy analytics view using Phase 5 APIs."""
    if period not in ("hourly", "daily"):
        raise ValueError("period must be 'hourly' or 'daily'")

    raw_items = list(results)
    available = extract_available_devices(raw_items)

    if selected_devices is not None:
        selected_set = set(selected_devices)
        active_selection = tuple(sorted(d for d in available if d in selected_set))
        filtered_raw = [r for r in raw_items if r.device_id in selected_set]
        scoped_snapshot: Mapping[str, float] | None = (
            {k: v for k, v in snapshot.items() if k in selected_set}
            if snapshot is not None
            else None
        )
    else:
        active_selection = available
        filtered_raw = raw_items
        scoped_snapshot = dict(snapshot) if snapshot is not None else None

    if not filtered_raw:
        return EnergyAnalyticsView(
            available_devices=available,
            selected_devices=active_selection,
            period=period,
            total_results_seen=0,
            valid_integrated_count=0,
            initialized_count=0,
            skipped_count=0,
            duplicate_count=0,
            time_start=None,
            time_end=None,
            is_partial_period=True,
            summary=None,
            period_buckets={},
        )

    deduped, duplicate_count = deduplicate_energy_results(filtered_raw)

    integrated_count = sum(1 for r in deduped if r.status == "integrated")
    initialized_count = sum(1 for r in deduped if r.status == "initialized")
    skipped_count = sum(1 for r in deduped if r.status == "skipped")

    parsed_timestamps = sorted(_parse_utc_iso(r.timestamp) for r in deduped)
    time_start = parsed_timestamps[0].isoformat().replace("+00:00", "Z")
    time_end = parsed_timestamps[-1].isoformat().replace("+00:00", "Z")

    summary = summarize_energy_results(deduped, snapshot=scoped_snapshot)
    period_buckets = summarize_energy_by_period(deduped, period=period)

    return EnergyAnalyticsView(
        available_devices=available,
        selected_devices=active_selection,
        period=period,
        total_results_seen=len(filtered_raw),
        valid_integrated_count=integrated_count,
        initialized_count=initialized_count,
        skipped_count=skipped_count,
        duplicate_count=duplicate_count,
        time_start=time_start,
        time_end=time_end,
        is_partial_period=True,  # In-memory session history is always partial
        summary=summary,
        period_buckets=period_buckets,
    )


@dataclass(frozen=True)
class CostAnalyticsView:
    """Immutable view model for the Cost Analytics page."""

    tariff_configured: bool
    tariff_error: str | None
    available_devices: tuple[str, ...]
    selected_devices: tuple[str, ...]
    available_days: tuple[date, ...]
    selected_day: date | None
    household_cost: HouseholdCostSummary | None
    daily_cost: BillingPeriodCostSummary | None
    is_partial_period: bool
    coverage_note: str


def build_cost_analytics_view(
    results: Iterable[EnergyCalculationResult],
    tariff: TariffConfig | None,
    *,
    snapshot: Mapping[str, float] | None = None,
    selected_devices: Sequence[str] | None = None,
    selected_day: date | None = None,
) -> CostAnalyticsView:
    """Build a tariff-aware cost analytics view using Phase 6 APIs.

    Never invents a tariff rate. When ``tariff`` is ``None``, cost summaries
    remain ``None`` so the UI displays an explicit unavailable state.
    """
    raw_items = list(results)
    available = extract_available_devices(raw_items)
    available_days = extract_available_utc_days(raw_items)

    if selected_devices is not None:
        selected_set = set(selected_devices)
        active_selection = tuple(sorted(d for d in available if d in selected_set))
        filtered_raw = [r for r in raw_items if r.device_id in selected_set]
        scoped_snapshot: Mapping[str, float] | None = (
            {k: v for k, v in snapshot.items() if k in selected_set}
            if snapshot is not None
            else None
        )
    else:
        active_selection = available
        filtered_raw = raw_items
        scoped_snapshot = dict(snapshot) if snapshot is not None else None

    active_day = (
        selected_day
        if selected_day is not None and selected_day in available_days
        else (available_days[-1] if available_days else None)
    )

    if tariff is None:
        return CostAnalyticsView(
            tariff_configured=False,
            tariff_error=None,
            available_devices=available,
            selected_devices=active_selection,
            available_days=available_days,
            selected_day=active_day,
            household_cost=None,
            daily_cost=None,
            is_partial_period=True,
            coverage_note="No electricity tariff is configured; estimated cost is unavailable.",
        )

    if not isinstance(tariff, TariffConfig):
        return CostAnalyticsView(
            tariff_configured=False,
            tariff_error="Configured tariff is not a valid TariffConfig instance.",
            available_devices=available,
            selected_devices=active_selection,
            available_days=available_days,
            selected_day=active_day,
            household_cost=None,
            daily_cost=None,
            is_partial_period=True,
            coverage_note="Invalid tariff configuration; estimated cost is unavailable.",
        )

    if not filtered_raw:
        return CostAnalyticsView(
            tariff_configured=True,
            tariff_error=None,
            available_devices=available,
            selected_devices=active_selection,
            available_days=available_days,
            selected_day=active_day,
            household_cost=None,
            daily_cost=None,
            is_partial_period=True,
            coverage_note="No energy calculation results available yet for cost estimation.",
        )

    deduped, _ = deduplicate_energy_results(filtered_raw)
    energy_summary = summarize_energy_results(deduped, snapshot=scoped_snapshot)

    household_cost: HouseholdCostSummary | None = None
    daily_cost: BillingPeriodCostSummary | None = None
    error_msg: str | None = None

    try:
        household_cost = calculate_household_cost(energy_summary, tariff)
    except CostCalculationError as exc:
        error_msg = str(exc)

    if active_day is not None and error_msg is None:
        try:
            daily_cost = calculate_daily_cost(deduped, tariff, day=active_day)
        except CostCalculationError as exc:
            error_msg = str(exc)

    return CostAnalyticsView(
        tariff_configured=True,
        tariff_error=error_msg,
        available_devices=available,
        selected_devices=active_selection,
        available_days=available_days,
        selected_day=active_day,
        household_cost=household_cost,
        daily_cost=daily_cost,
        is_partial_period=True,
        coverage_note=(
            "Partial in-memory session data only; estimates do not represent a complete "
            "billing day, calendar month, or official utility bill."
        ),
    )
