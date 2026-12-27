"""Energy Analytics page (foundation placeholder — no live data yet).

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import (
    build_appliance_energy_chart,
    build_daily_energy_chart,
    render_chart_or_empty,
)
from dashboard.config import LIVE_INTEGRATION_NOTICE


def render_energy_analytics_page() -> None:
    """Render the Energy Analytics page."""
    st.title("Energy Analytics")
    st.caption(
        "Appliance-wise accumulated energy comparison and UTC daily consumption summaries."
    )
    st.info(LIVE_INTEGRATION_NOTICE)

    empty_df = pd.DataFrame()
    col1, col2 = st.columns(2)
    with col1:
        render_chart_or_empty(
            build_appliance_energy_chart(empty_df),
            title="Accumulated Energy by Appliance",
            empty_message="No appliance energy summaries available yet.",
        )
    with col2:
        render_chart_or_empty(
            build_daily_energy_chart(empty_df),
            title="Daily Energy Consumption (UTC)",
            empty_message="No daily energy buckets available yet. Multi-day history requires Phase 9 persistence.",
        )
