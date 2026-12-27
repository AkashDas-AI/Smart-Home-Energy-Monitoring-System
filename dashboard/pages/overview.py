"""Household Overview page connected to the session simulation provider.

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import build_power_over_time_chart, render_chart_or_empty
from dashboard.components.kpi_cards import render_household_kpis, render_status_banner
from dashboard.components.tables import render_appliance_table
from dashboard.config import DEFAULT_CURRENCY_SYMBOL, DEFAULT_DISPLAY_PRECISION
from dashboard.state import get_or_create_provider


def render_overview_page() -> None:
    """Render the Household Overview page."""
    provider = get_or_create_provider()
    status = provider.get_status()
    kpis = provider.get_household_kpis()

    st.title("Household Overview")
    render_status_banner(status)

    if status["freshness"] == "no_data":
        st.info(
            "No simulation readings have been collected yet. "
            "Click **Collect Sample Now** in the sidebar to begin monitoring."
        )

    render_household_kpis(
        active_power_w=kpis["active_power_w"],
        total_energy_kwh=kpis["total_energy_kwh"],
        estimated_cost=kpis["estimated_cost"],
        active_appliances=kpis["active_appliances"],
        currency_symbol=DEFAULT_CURRENCY_SYMBOL,
        display_precision=DEFAULT_DISPLAY_PRECISION,
    )
    if not status["tariff_configured"]:
        st.caption(
            "Estimated electricity cost is **Unavailable** until a valid tariff is configured "
            "(values are simulation-derived)."
        )
    else:
        st.caption(
            "All values are simulation-derived; electricity cost is an estimate, not an official utility bill."
        )

    st.divider()
    alert_summary = provider.get_alert_summary()
    st.subheader("Alert Summary")
    if alert_summary["error"]:
        st.warning("Alert subsystem reported an error. Visit the **Alerts** page or System Information.")
    elif alert_summary["total_active"] == 0:
        note = (
            "No alert rules configured."
            if alert_summary["rules_configured"] == 0
            else "No active alerts."
        )
        st.caption(f"{note} Open **Alerts** in the sidebar for details and history.")
    else:
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Active Alerts", str(alert_summary["total_active"]), border=True)
        a2.metric("Critical", str(alert_summary["critical"]), border=True)
        a3.metric("Warning", str(alert_summary["warning"]), border=True)
        a4.metric("Info", str(alert_summary["info"]), border=True)
        st.caption("Open **Alerts** in the sidebar to inspect details or acknowledge active alerts.")

    st.divider()
    history_df = pd.DataFrame(provider.get_history())
    render_chart_or_empty(
        build_power_over_time_chart(history_df),
        title="Household Active Power Over Time",
        empty_message="No simulation samples collected yet. Click 'Collect Sample Now' in the sidebar.",
    )

    st.divider()
    st.subheader("Appliance Snapshot")
    render_appliance_table(
        provider.get_latest_readings(),
        empty_message="No appliance readings collected yet.",
    )
