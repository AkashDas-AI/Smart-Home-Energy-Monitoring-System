"""Lightweight unit tests for the Phase 7 Task 2 dashboard foundation.

Author: Akash Das
"""

import ast
from decimal import Decimal
from pathlib import Path
import pandas as pd

import dashboard.app as app_module
from dashboard.components.charts import (
    build_appliance_cost_chart,
    build_appliance_energy_chart,
    build_daily_energy_chart,
    build_power_over_time_chart,
)
from dashboard.components.kpi_cards import UNAVAILABLE_LABEL, format_metric_value
from dashboard.config import (
    APP_TITLE,
    DEFAULT_CURRENCY,
    DEFAULT_CURRENCY_SYMBOL,
    DEFAULT_DISPLAY_PRECISION,
    DEFAULT_HISTORY_LIMIT,
    PAGE_LABELS,
    DashboardConfig,
)
from dashboard.pages import (
    appliances,
    cost_analytics,
    energy_analytics,
    overview,
    system_info,
)


def test_dashboard_config_defaults() -> None:
    cfg = DashboardConfig()
    assert cfg.app_title == APP_TITLE
    assert cfg.history_limit == DEFAULT_HISTORY_LIMIT == 300
    assert cfg.currency == DEFAULT_CURRENCY == "INR"
    assert cfg.currency_symbol == DEFAULT_CURRENCY_SYMBOL == "₹"
    assert cfg.display_precision == DEFAULT_DISPLAY_PRECISION == 2
    assert len(PAGE_LABELS) == 5


def test_format_metric_value_missing_and_present() -> None:
    assert format_metric_value(None) == UNAVAILABLE_LABEL
    assert format_metric_value("") == UNAVAILABLE_LABEL
    assert format_metric_value(True) == UNAVAILABLE_LABEL
    assert format_metric_value(123.45, unit="W", precision=1) == "123.5 W"
    assert format_metric_value(Decimal("78.50"), prefix="₹", precision=2) == "₹78.50"
    assert format_metric_value(4) == "4"


def test_chart_builders_handle_empty_data_without_fabricating() -> None:
    empty_df = pd.DataFrame()
    assert build_power_over_time_chart(empty_df) is None
    assert build_appliance_energy_chart(empty_df) is None
    assert build_daily_energy_chart(empty_df) is None
    assert build_appliance_cost_chart(empty_df) is None


def test_page_modules_import_and_expose_render_functions() -> None:
    assert callable(overview.render_overview_page)
    assert callable(appliances.render_appliances_page)
    assert callable(energy_analytics.render_energy_analytics_page)
    assert callable(cost_analytics.render_cost_analytics_page)
    assert callable(system_info.render_system_info_page)


def test_dashboard_entrypoint_parses_and_imports_cleanly() -> None:
    app_path = Path(__file__).resolve().parents[2] / "dashboard" / "app.py"
    source = app_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(app_path))
    assert tree is not None
    assert callable(app_module.main)
