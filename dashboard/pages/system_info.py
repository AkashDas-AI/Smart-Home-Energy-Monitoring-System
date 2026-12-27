"""System Information page displaying live provider status and project metadata.

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from dashboard.components.kpi_cards import format_freshness_label, render_status_banner
from dashboard.components.tables import render_key_value_table
from dashboard.config import (
    APP_TITLE,
    DEFAULT_CURRENCY,
    DEFAULT_CURRENCY_SYMBOL,
    PROJECT_AUTHOR,
    REFRESH_MODE_LABEL,
)
from dashboard.state import get_or_create_provider


def render_system_info_page() -> None:
    """Render the System Information page."""
    provider = get_or_create_provider()
    status = provider.get_status()

    st.title("System Information")
    render_status_banner(status)

    render_key_value_table(
        {
            "Project Name": APP_TITLE,
            "Project Author": PROJECT_AUTHOR,
            "Current Data Source": status["source"],
            "Provider Status": format_freshness_label(status["freshness"]),
            "Latest Sample Time (UTC)": status["last_timestamp"] or "None",
            "Sampling Eligibility Interval": f"{status['refresh_interval_s']:.1f} s",
            "UI Refresh Mode": REFRESH_MODE_LABEL,
            "Retained History Samples": f"{status['retained_samples']} / {status['history_limit']}",
            "Tariff Configured": "Yes" if status["tariff_configured"] else "No (cost unavailable)",
            "Current Error Summary": status["error"] or "None",
            "Planned Physical Hardware Mode": "ESP32 with PZEM-004T V3 (not connected)",
            "Default Currency": f"{DEFAULT_CURRENCY} ({DEFAULT_CURRENCY_SYMBOL})",
            "Technology Stack": "Python, Streamlit, Plotly, Pandas, Paho MQTT, Eclipse Mosquitto, SQLite (Phase 9)",
        }
    )
