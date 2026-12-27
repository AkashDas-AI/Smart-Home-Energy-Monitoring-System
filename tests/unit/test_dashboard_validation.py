"""Deterministic usability and integration validation tests (Phase 7 Task 5).

Avoids ``AppTest.from_file()`` (see DASH-001) and fragile HTML assertions.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import dashboard.config as config_module
from dashboard.components.kpi_cards import (
    UNAVAILABLE_LABEL,
    format_freshness_label,
    format_metric_value,
)
from dashboard.data_provider import LocalSimulationDataProvider
from dashboard.pages.appliances import _format_appliance_rows
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator


def test_config_removes_stale_task2_notice_and_documents_manual_refresh() -> None:
    assert not hasattr(config_module, "LIVE_INTEGRATION_NOTICE")
    assert "manual" in config_module.REFRESH_MODE_LABEL.lower()
    assert len(config_module.PAGE_LABELS) == 5


def test_freshness_labels_are_user_friendly() -> None:
    assert format_freshness_label("no_data") == "No data collected"
    assert format_freshness_label("live") == "Live simulation data"
    assert format_freshness_label("stale") == "Stale simulation data"
    assert format_freshness_label("error") == "Collection or calculation error"


def test_format_appliance_rows_handles_missing_and_tariff_states() -> None:
    assert _format_appliance_rows([], {}, tariff_configured=False) == []

    sample = [
        {
            "device_id": "sim-led-bulb-01",
            "appliance_status": "ON",
            "active_power_w": 9.5,
            "voltage_v": 230.2,
            "current_a": 0.043,
            "accumulated_energy_kwh": 0.000123,
            "timestamp": "2026-12-27T12:00:00Z",
        },
        {
            "device_id": "sim-heater-01",
            "appliance_status": "OFF",
        },
    ]

    no_tariff_rows = _format_appliance_rows(sample, {}, tariff_configured=False)
    assert no_tariff_rows[0]["Estimated Cost"] == UNAVAILABLE_LABEL
    assert no_tariff_rows[1]["Active Power (W)"] == UNAVAILABLE_LABEL
    assert no_tariff_rows[1]["Estimated Cost"] == UNAVAILABLE_LABEL

    with_tariff_rows = _format_appliance_rows(
        sample,
        {"sim-led-bulb-01": "₹0.01"},
        tariff_configured=True,
    )
    assert with_tariff_rows[0]["Estimated Cost"] == "₹0.01"
    assert with_tariff_rows[1]["Estimated Cost"] == UNAVAILABLE_LABEL


def test_manual_sample_does_not_duplicate_on_immediate_rerun() -> None:
    mono = [0.0]
    t0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)
    clock = [t0]

    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        refresh_interval_s=2.0,
        history_limit=10,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )

    assert provider.sample_if_due(force=True) is True
    assert provider.sample_count == 1

    # Immediate normal rerun (e.g., page navigation) must NOT collect again
    mono[0] = 0.5
    clock[0] = t0 + timedelta(milliseconds=500)
    assert provider.sample_if_due(force=False) is False
    assert provider.sample_count == 1


def test_unavailable_metric_formatting_consistency() -> None:
    assert format_metric_value(None, unit="W") == UNAVAILABLE_LABEL
    assert format_metric_value(None, prefix="₹") == UNAVAILABLE_LABEL
    assert format_metric_value(Decimal("12.5"), prefix="₹", precision=2) == "₹12.50"
