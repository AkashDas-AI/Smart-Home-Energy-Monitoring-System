"""Energy Analytics page connected to Phase 5 energy summaries.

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
from dashboard.state import get_or_create_provider


def render_energy_analytics_page() -> None:
    """Render the Energy Analytics page."""
    provider = get_or_create_provider()
    energy_summary = provider.get_energy_summary()

    st.title("Energy Analytics")
    st.caption("Appliance-wise accumulated energy from the session's Phase 5 EnergyCalculator.")

    if energy_summary is None:
        st.info("No energy calculation results available yet.")
        return

    appliance_df = pd.DataFrame(
        [
            {
                "device_id": s.device_id,
                "accumulated_energy_kwh": s.accumulated_energy_kwh,
            }
            for s in energy_summary.appliance_summaries
        ]
    )
    col1, col2 = st.columns(2)
    with col1:
        render_chart_or_empty(
            build_appliance_energy_chart(appliance_df),
            title="Accumulated Energy by Appliance",
            empty_message="No appliance energy summaries available yet.",
        )
    with col2:
        render_chart_or_empty(
            build_daily_energy_chart(pd.DataFrame()),
            title="Daily Energy Consumption (UTC)",
            empty_message="Multi-day UTC buckets require Phase 9 SQLite persistence.",
        )
