"""System Information page displaying project metadata and mode status.

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from dashboard.components.tables import render_key_value_table
from dashboard.config import (
    APP_TITLE,
    DEFAULT_CURRENCY,
    DEFAULT_CURRENCY_SYMBOL,
    DEFAULT_HISTORY_LIMIT,
    DEFAULT_REFRESH_INTERVAL_S,
    PROJECT_AUTHOR,
)


def render_system_info_page() -> None:
    """Render the System Information page."""
    st.title("System Information")
    st.caption("Project metadata, current implementation mode, and planned technology stack.")

    render_key_value_table(
        {
            "Project Name": APP_TITLE,
            "Project Author": PROJECT_AUTHOR,
            "Current Implementation Mode": "Virtual Simulation (no physical hardware connected)",
            "Planned Physical Hardware Mode": "ESP32 with PZEM-004T V3 (not connected)",
            "Dashboard Integration Status": "Foundation & Layout Only (Phase 7 – Task 2)",
            "Default Refresh Interval": f"{DEFAULT_REFRESH_INTERVAL_S:.1f} s",
            "Session History Limit": f"{DEFAULT_HISTORY_LIMIT} samples/device",
            "Default Currency": f"{DEFAULT_CURRENCY} ({DEFAULT_CURRENCY_SYMBOL})",
            "Technology Stack": "Python, Streamlit, Plotly, Pandas, Paho MQTT, Eclipse Mosquitto, SQLite (Phase 9)",
        }
    )
