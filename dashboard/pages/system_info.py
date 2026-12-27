"""System Information page displaying live provider status and project metadata.

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from dashboard.components.tables import render_key_value_table
from dashboard.config import APP_TITLE, DEFAULT_CURRENCY, DEFAULT_CURRENCY_SYMBOL, PROJECT_AUTHOR
from dashboard.state import get_or_create_provider


def render_system_info_page() -> None:
    """Render the System Information page."""
    provider = get_or_create_provider()
    status = provider.get_status()

    st.title("System Information")
    st.caption("Project metadata, live simulation provider status, and planned technology stack.")

    render_key_value_table(
        {
            "Project Name": APP_TITLE,
            "Project Author": PROJECT_AUTHOR,
            "Current Data Source": status["source"],
            "Provider Freshness": status["freshness"],
            "Latest Sample Time": status["last_timestamp"] or "None",
            "Configured Refresh Interval": f"{status['refresh_interval_s']:.1f} s",
            "Retained History Samples": f"{status['retained_samples']} / {status['history_limit']}",
            "Tariff Configured": "Yes" if status["tariff_configured"] else "No (cost unavailable)",
            "Provider Error": status["error"] or "None",
            "Planned Physical Hardware Mode": "ESP32 with PZEM-004T V3 (not connected)",
            "Default Currency": f"{DEFAULT_CURRENCY} ({DEFAULT_CURRENCY_SYMBOL})",
            "Technology Stack": "Python, Streamlit, Plotly, Pandas, Paho MQTT, Eclipse Mosquitto, SQLite (Phase 9)",
        }
    )
