"""Deterministic unit tests for Phase 7 Task 4 Energy and Cost analytics helpers.

Does not use ``AppTest`` (see DASH-001) or real-time sleeps.

Author: Akash Das
"""

from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from backend.calculations import EnergyCalculationResult, TariffConfig
from dashboard.analytics import (
    build_cost_analytics_view,
    build_energy_analytics_view,
)
from dashboard.components.charts import (
    build_appliance_cost_chart,
    build_appliance_energy_chart,
    build_daily_energy_chart,
    build_hourly_energy_chart,
)
from dashboard.data_provider import LocalSimulationDataProvider


def _make_result(
    device_id: str,
    ts: str,
    *,
    power_w: float = 100.0,
    delta_kwh: float = 0.0,
    accumulated_kwh: float = 0.0,
    status: str = "integrated",
) -> EnergyCalculationResult:
    return EnergyCalculationResult(
        device_id=device_id,
        timestamp=ts,
        source="simulation",
        active_power_w=power_w,
        previous_active_power_w=power_w if status == "integrated" else None,
        elapsed_seconds=36.0 if status == "integrated" else None,
        delta_energy_kwh=delta_kwh,
        accumulated_energy_kwh=accumulated_kwh,
        status=status,  # type: ignore[arg-type]
    )


def test_energy_analytics_empty_data() -> None:
    view = build_energy_analytics_view([])
    assert view.available_devices == ()
    assert view.selected_devices == ()
    assert view.summary is None
    assert view.valid_integrated_count == 0
    assert view.initialized_count == 0
    assert view.skipped_count == 0
    assert view.time_start is None
    assert view.time_end is None
    assert view.is_partial_period is True
    assert view.period_buckets == {}


def test_energy_analytics_excludes_initialized_skipped_and_duplicates() -> None:
    results = [
        _make_result("dev-a", "2026-12-27T10:00:00Z", status="initialized", delta_kwh=0.0, accumulated_kwh=0.0),
        _make_result("dev-a", "2026-12-27T10:30:00Z", status="integrated", delta_kwh=0.25, accumulated_kwh=0.25),
        # Duplicate integrated result must be excluded from bucket sum and counts
        _make_result("dev-a", "2026-12-27T10:30:00Z", status="integrated", delta_kwh=0.25, accumulated_kwh=0.25),
        _make_result("dev-a", "2026-12-27T10:45:00Z", status="skipped", delta_kwh=0.0, accumulated_kwh=0.25),
        _make_result("dev-b", "2026-12-27T11:15:00Z", status="integrated", delta_kwh=0.50, accumulated_kwh=0.50),
    ]

    hourly = build_energy_analytics_view(results, period="hourly")
    assert hourly.valid_integrated_count == 2
    assert hourly.initialized_count == 1
    assert hourly.skipped_count == 1
    assert hourly.duplicate_count == 1
    assert hourly.is_partial_period is True
    assert hourly.time_start == "2026-12-27T10:00:00Z"
    assert hourly.time_end == "2026-12-27T11:15:00Z"
    assert hourly.summary is not None
    assert hourly.summary.total_energy_kwh == pytest.approx(0.75)
    assert hourly.period_buckets == {
        "2026-12-27T10:00:00Z": pytest.approx(0.25),
        "2026-12-27T11:00:00Z": pytest.approx(0.50),
    }

    daily = build_energy_analytics_view(results, period="daily")
    assert daily.period_buckets == {"2026-12-27": pytest.approx(0.75)}


def test_energy_analytics_appliance_filter_scopes_snapshot_and_buckets() -> None:
    results = [
        _make_result("dev-a", "2026-12-27T10:00:00Z", delta_kwh=0.20, accumulated_kwh=0.20),
        _make_result("dev-b", "2026-12-27T10:00:00Z", delta_kwh=0.80, accumulated_kwh=0.80),
    ]
    snapshot = {"dev-a": 0.20, "dev-b": 0.80}

    filtered = build_energy_analytics_view(
        results,
        snapshot=snapshot,
        selected_devices=["dev-a"],
        period="hourly",
    )
    assert filtered.available_devices == ("dev-a", "dev-b")
    assert filtered.selected_devices == ("dev-a",)
    assert filtered.summary is not None
    assert filtered.summary.total_energy_kwh == pytest.approx(0.20)
    assert filtered.period_buckets == {"2026-12-27T10:00:00Z": pytest.approx(0.20)}


def test_cost_analytics_without_tariff_is_unavailable() -> None:
    results = [
        _make_result("dev-a", "2026-12-27T10:00:00Z", delta_kwh=1.0, accumulated_kwh=1.0),
    ]
    view = build_cost_analytics_view(results, tariff=None)
    assert view.tariff_configured is False
    assert view.household_cost is None
    assert view.daily_cost is None
    assert "unavailable" in view.coverage_note.lower()


def test_cost_analytics_with_valid_tariff_applies_fixed_charge_once() -> None:
    results = [
        _make_result("dev-a", "2026-12-27T10:00:00Z", delta_kwh=1.0, accumulated_kwh=1.0),
        _make_result("dev-b", "2026-12-27T11:00:00Z", delta_kwh=2.0, accumulated_kwh=2.0),
    ]
    tariff = TariffConfig(rate_per_kwh=Decimal("10.00"), fixed_charge=Decimal("5.00"))
    view = build_cost_analytics_view(
        results,
        tariff=tariff,
        selected_day=date(2026, 12, 27),
    )
    assert view.tariff_configured is True
    assert view.tariff_error is None
    assert view.is_partial_period is True

    hc = view.household_cost
    assert hc is not None
    assert hc.total_energy_kwh == Decimal("3")
    assert hc.total_energy_cost == Decimal("30.00")
    assert hc.fixed_charge == Decimal("5.00")
    assert hc.estimated_total_cost == Decimal("35.00")
    # Appliance costs exclude fixed charge
    by_id = {r.device_id: r.energy_cost for r in hc.appliance_results}
    assert by_id["dev-a"] == Decimal("10.00")
    assert by_id["dev-b"] == Decimal("20.00")

    dc = view.daily_cost
    assert dc is not None
    assert dc.included_interval_count == 2
    assert dc.estimated_total_cost == Decimal("35.00")


def test_cost_analytics_invalid_tariff_object_handled_safely() -> None:
    results = [
        _make_result("dev-a", "2026-12-27T10:00:00Z", delta_kwh=1.0, accumulated_kwh=1.0),
    ]
    view = build_cost_analytics_view(results, tariff="not-a-tariff")  # type: ignore[arg-type]
    assert view.tariff_configured is False
    assert view.tariff_error is not None
    assert view.household_cost is None
    assert view.daily_cost is None


def test_empty_analytics_charts_and_provider_readonly_accessor() -> None:
    empty_df = pd.DataFrame()
    assert build_appliance_energy_chart(empty_df) is None
    assert build_daily_energy_chart(empty_df) is None
    assert build_hourly_energy_chart(empty_df) is None
    assert build_appliance_cost_chart(empty_df) is None

    provider = LocalSimulationDataProvider()
    assert isinstance(provider.get_energy_results(), tuple)
    assert provider.get_energy_results() == ()
    assert isinstance(provider.get_energy_snapshot(), dict)
