"""Unit tests for per-appliance, household, and time-based energy analysis.

Author: Akash Das
"""

from copy import deepcopy
import math

import pytest

from backend.calculations import (
    EnergyBatchResult,
    EnergyCalculationResult,
    aggregate_energy_snapshot,
    summarize_energy_by_period,
    summarize_energy_results,
)


def _energy_res(
    device_id: str,
    timestamp: str,
    delta_kwh: float,
    accum_kwh: float,
    status: str = "integrated",
    active_power_w: float = 1000.0,
    warnings: tuple[str, ...] = (),
) -> EnergyCalculationResult:
    return EnergyCalculationResult(
        device_id=device_id,
        timestamp=timestamp,
        source="simulation",
        active_power_w=active_power_w,
        previous_active_power_w=None if status == "initialized" else active_power_w,
        elapsed_seconds=None if status == "initialized" else 10.0,
        delta_energy_kwh=delta_kwh,
        accumulated_energy_kwh=accum_kwh,
        status=status,
        warnings=warnings,
    )


def test_single_and_multi_appliance_household_summary() -> None:
    results = [
        _energy_res("d1", "2026-12-27T09:00:00Z", 0.0, 0.0, status="initialized"),
        _energy_res("d1", "2026-12-27T09:30:00Z", 0.5, 0.5, status="integrated"),
        _energy_res("d1", "2026-12-27T10:00:00Z", 0.5, 1.0, status="integrated"),
        _energy_res("d2", "2026-12-27T09:00:00Z", 0.0, 0.0, status="initialized"),
        _energy_res("d2", "2026-12-27T09:30:00Z", 0.25, 0.25, status="integrated"),
    ]
    snapshot_before = deepcopy(results)

    summary = summarize_energy_results(results, generated_at="2026-12-27T10:05:00Z")
    assert summary.device_count == 2
    assert summary.total_energy_kwh == pytest.approx(1.25)
    assert summary.generated_at == "2026-12-27T10:05:00Z"

    d1, d2 = summary.appliance_summaries
    assert d1.device_id == "d1"
    assert d1.accumulated_energy_kwh == pytest.approx(1.0)
    assert d1.integrated_interval_count == 2
    assert d1.skipped_interval_count == 0
    assert d2.device_id == "d2"
    assert d2.accumulated_energy_kwh == pytest.approx(0.25)
    assert d2.integrated_interval_count == 1

    # Inputs untouched
    assert results == snapshot_before


def test_empty_household_and_snapshot_aggregation() -> None:
    empty = summarize_energy_results([])
    assert empty.device_count == 0
    assert empty.total_energy_kwh == 0.0
    assert empty.appliance_summaries == ()

    assert aggregate_energy_snapshot({}) == 0.0
    assert aggregate_energy_snapshot({"d1": 1.2, "d2": 0.3}) == pytest.approx(1.5)

    with pytest.raises(ValueError):
        aggregate_energy_snapshot({"d1": -0.5})
    with pytest.raises(ValueError):
        aggregate_energy_snapshot({"d1": math.nan})


def test_repeated_results_and_skipped_warnings_do_not_double_count() -> None:
    r_init = _energy_res("d1", "2026-12-27T09:00:00Z", 0.0, 0.0, status="initialized")
    r_int = _energy_res("d1", "2026-12-27T09:00:10Z", 0.1, 0.1, status="integrated")
    r_dup = _energy_res(
        "d1",
        "2026-12-27T09:00:10Z",
        0.0,
        0.1,
        status="skipped",
        warnings=("Duplicate timestamp; energy integration skipped.",),
    )
    batch = EnergyBatchResult(
        results=(r_init, r_int, r_dup),
        skipped_count=1,
        errors=(),
        processed_count=3,
        status="ok",
    )

    summary = summarize_energy_results(batch, snapshot={"d1": 0.1})
    assert summary.total_energy_kwh == pytest.approx(0.1)
    assert summary.appliance_summaries[0].integrated_interval_count == 1
    assert summary.appliance_summaries[0].skipped_interval_count == 1
    assert len(summary.warnings) == 1
    assert "skipped" in summary.warnings[0]


def test_hourly_and_daily_utc_period_summaries() -> None:
    results = [
        _energy_res("d1", "2026-12-27T09:00:00Z", 0.0, 0.0, status="initialized"),
        _energy_res("d1", "2026-12-27T09:30:00Z", 0.2, 0.2, status="integrated"),
        _energy_res("d1", "2026-12-27T09:45:00Z", 0.0, 0.2, status="skipped"),
        _energy_res("d1", "2026-12-27T10:15:00Z", 0.3, 0.5, status="integrated"),
        _energy_res("d1", "2026-12-28T01:00:00Z", 0.5, 1.0, status="integrated"),
    ]

    hourly = summarize_energy_by_period(results, period="hourly")
    assert hourly == {
        "2026-12-27T09:00:00Z": pytest.approx(0.2),
        "2026-12-27T10:00:00Z": pytest.approx(0.3),
        "2026-12-28T01:00:00Z": pytest.approx(0.5),
    }

    daily = summarize_energy_by_period(results, period="daily")
    assert daily == {
        "2026-12-27": pytest.approx(0.5),
        "2026-12-28": pytest.approx(0.5),
    }

    with pytest.raises(ValueError):
        summarize_energy_by_period(results, period="weekly")  # type: ignore[arg-type]


def test_invalid_energy_value_rejected() -> None:
    bad = _energy_res("d1", "2026-12-27T09:00:00Z", -0.1, 0.1, status="integrated")
    with pytest.raises(ValueError):
        summarize_energy_results([bad])
