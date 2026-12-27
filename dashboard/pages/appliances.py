"""Appliance Monitoring page (foundation placeholder — no live data yet).

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from dashboard.components.tables import APPLIANCE_COLUMNS, render_appliance_table
from dashboard.config import LIVE_INTEGRATION_NOTICE


def render_appliances_page() -> None:
    """Render the Appliance Monitoring page."""
    st.title("Appliances")
    st.caption(
        "Detailed electrical monitoring per household appliance once a data provider is attached."
    )
    st.info(LIVE_INTEGRATION_NOTICE)

    st.subheader("Planned Measurement Fields")
    st.write(", ".join(f"`{col}`" for col in APPLIANCE_COLUMNS))

    st.subheader("Appliance Readings")
    render_appliance_table(
        None,
        empty_message="No appliance measurements collected yet. Fields shown above will populate once live monitoring is enabled.",
    )
