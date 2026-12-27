"""Household Overview page (foundation placeholder — no live data yet).

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import build_power_over_time_chart, render_chart_or_empty
from dashboard.components.kpi_cards import render_household_kpis
from dashboard.components.tables import render_appliance_table
from dashboard.config import DEFAULT_CURRENCY_SYMBOL, DEFAULT_DISPLAY_PRECISION, LIVE_INTEGRATION_NOTICE


def render_overview_page() -> None:
    """Render the Household Overview page."""
    st.title("Household Overview")
    st.caption(
        "Real-time summary of household electrical parameters, energy consumption, "
        "and estimated electricity cost."
    )
    st.info(LIVE_INTEGRATION_NOTICE)

    render_household_kpis(
        active_power_w=None,
        total_energy_kwh=None,
        estimated_cost=None,
        active_appliances=None,
        currency_symbol=DEFAULT_CURRENCY_SYMBOL,
        display_precision=DEFAULT_DISPLAY_PRECISION,
    )

    st.divider()
    empty_df = pd.DataFrame()
    render_chart_or_empty(
        build_power_over_time_chart(empty_df),
        title="Household Active Power Over Time",
        empty_message="No power history available yet. Connect a data provider in Task 3.",
    )

    st.divider()
    st.subheader("Appliance Overview")
    render_appliance_table(
        None,
        empty_message="No appliance readings available yet. Live simulation integration is pending.",
    )
