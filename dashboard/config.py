"""Centralized configuration constants for the Streamlit monitoring dashboard.

Does not contain electricity tariff rates or fabricated measurement values.

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass

APP_TITLE = "Smart Home Energy Monitoring System"
APP_ICON = "⚡"
APP_DESCRIPTION = (
    "Interactive IoT monitoring dashboard for household electrical parameters, "
    "accumulated energy consumption (kWh), and estimated electricity expenses."
)
PROJECT_AUTHOR = "Akash Das"

DEFAULT_REFRESH_INTERVAL_S = 2.0
DEFAULT_HISTORY_LIMIT = 300
DEFAULT_CURRENCY = "INR"
DEFAULT_CURRENCY_SYMBOL = "₹"
DEFAULT_DISPLAY_PRECISION = 2

PAGE_LABELS: dict[str, str] = {
    "overview": "Household Overview",
    "appliances": "Appliances",
    "energy_analytics": "Energy Analytics",
    "cost_analytics": "Cost Analytics",
    "system_info": "System Information",
}

LIVE_INTEGRATION_NOTICE = (
    "Live monitoring integration is not yet implemented (Phase 7 – Task 2 foundation). "
    "Placeholder states are shown below without fabricated measurements."
)


@dataclass(frozen=True)
class DashboardConfig:
    """Immutable dashboard display and session defaults."""

    app_title: str = APP_TITLE
    app_icon: str = APP_ICON
    app_description: str = APP_DESCRIPTION
    project_author: str = PROJECT_AUTHOR
    refresh_interval_s: float = DEFAULT_REFRESH_INTERVAL_S
    history_limit: int = DEFAULT_HISTORY_LIMIT
    currency: str = DEFAULT_CURRENCY
    currency_symbol: str = DEFAULT_CURRENCY_SYMBOL
    display_precision: int = DEFAULT_DISPLAY_PRECISION
