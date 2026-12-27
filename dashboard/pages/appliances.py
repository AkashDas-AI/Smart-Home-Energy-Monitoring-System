"""Appliance Monitoring page connected to the session simulation provider.

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from dashboard.components.tables import render_appliance_table
from dashboard.state import get_or_create_provider


def render_appliances_page() -> None:
    """Render the Appliance Monitoring page."""
    provider = get_or_create_provider()
    status = provider.get_status()

    st.title("Appliances")
    st.caption(
        f"Data source: **{status['source'].upper()}** | Known appliances: **{status['known_appliances']}**"
    )
    if status["error"]:
        st.error(f"Pipeline status issue: {status['error']}")

    render_appliance_table(
        provider.get_latest_readings(),
        empty_message="No appliance readings collected yet.",
    )
