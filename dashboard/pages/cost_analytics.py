"""Cost Analytics page (foundation placeholder — no live data yet).

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import build_appliance_cost_chart, render_chart_or_empty
from dashboard.components.tables import render_key_value_table
from dashboard.config import (
    DEFAULT_CURRENCY,
    DEFAULT_CURRENCY_SYMBOL,
    DEFAULT_DISPLAY_PRECISION,
    LIVE_INTEGRATION_NOTICE,
)


def render_cost_analytics_page() -> None:
    """Render the Cost Analytics page."""
    st.title("Cost Analytics")
    st.caption(
        "Estimated electricity expenses derived from Phase 5 energy outputs and Phase 6 tariff configuration."
    )
    st.info(LIVE_INTEGRATION_NOTICE)
    st.warning(
        "All monetary figures shown here are estimated energy charges only and do **not** "
        "represent official utility bills (taxes, subsidies, meter rent, and adjustments are excluded)."
    )

    st.subheader("Display Context")
    render_key_value_table(
        {
            "Default Currency": f"{DEFAULT_CURRENCY} ({DEFAULT_CURRENCY_SYMBOL})",
            "Display Precision": f"{DEFAULT_DISPLAY_PRECISION} decimal places",
            "Active Tariff Rate": "Not configured yet (no provider connected)",
            "Billing Period Estimate": "Unavailable",
        }
    )

    st.divider()
    render_chart_or_empty(
        build_appliance_cost_chart(pd.DataFrame(), currency_symbol=DEFAULT_CURRENCY_SYMBOL),
        title="Estimated Cost by Appliance",
        empty_message="No appliance cost estimates available yet.",
    )
