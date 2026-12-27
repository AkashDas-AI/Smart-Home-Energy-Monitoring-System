"""Cost Analytics page connected to optional Phase 6 tariff/cost outputs.

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import build_appliance_cost_chart, render_chart_or_empty
from dashboard.components.tables import render_key_value_table
from dashboard.config import DEFAULT_CURRENCY, DEFAULT_CURRENCY_SYMBOL, DEFAULT_DISPLAY_PRECISION
from dashboard.state import get_or_create_provider


def render_cost_analytics_page() -> None:
    """Render the Cost Analytics page."""
    provider = get_or_create_provider()
    cost_summary = provider.get_cost_summary()

    st.title("Cost Analytics")
    st.caption(
        "Estimated electricity expenses derived from Phase 5 energy outputs and Phase 6 tariff configuration."
    )
    st.warning(
        "All monetary figures shown here are estimated energy charges only and do **not** "
        "represent official utility bills."
    )

    if provider.tariff is None:
        st.info(
            "No electricity tariff is currently configured; estimated cost is **Unavailable** "
            "(no utility rate is assumed or fabricated)."
        )
        render_key_value_table(
            {
                "Default Currency": f"{DEFAULT_CURRENCY} ({DEFAULT_CURRENCY_SYMBOL})",
                "Display Precision": f"{DEFAULT_DISPLAY_PRECISION} decimal places",
                "Active Tariff Rate": "Not configured",
                "Estimated Total Cost": "Unavailable",
            }
        )
        return

    if cost_summary is None:
        st.info("No cost estimate available yet (no energy readings collected).")
        return

    render_key_value_table(
        {
            "Currency": f"{cost_summary.currency} ({cost_summary.currency_symbol})",
            "Rate per kWh": f"{cost_summary.currency_symbol}{provider.tariff.rate_per_kwh}",
            "Total Energy": f"{cost_summary.total_energy_kwh} kWh",
            "Estimated Total Cost": f"{cost_summary.currency_symbol}{cost_summary.display_estimated_total_cost}",
        }
    )
    df = pd.DataFrame(
        [
            {
                "device_id": r.device_id,
                "estimated_cost": float(r.display_energy_cost),
            }
            for r in cost_summary.appliance_results
        ]
    )
    render_chart_or_empty(
        build_appliance_cost_chart(df, currency_symbol=cost_summary.currency_symbol),
        title="Estimated Cost by Appliance",
        empty_message="No appliance cost estimates available yet.",
    )
