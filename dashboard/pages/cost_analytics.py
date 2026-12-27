"""Cost Analytics page connected to Phase 6 tariff and cost analysis modules.

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.analytics import (
    build_cost_analytics_view,
    extract_available_devices,
    extract_available_utc_days,
)
from dashboard.components.charts import build_appliance_cost_chart, render_chart_or_empty
from dashboard.components.kpi_cards import render_status_banner
from dashboard.components.tables import render_appliance_table, render_key_value_table
from dashboard.config import DEFAULT_CURRENCY, DEFAULT_CURRENCY_SYMBOL, DEFAULT_DISPLAY_PRECISION
from dashboard.state import get_or_create_provider


def render_cost_analytics_page() -> None:
    """Render the Cost Analytics page using Phase 6 cost calculation APIs."""
    provider = get_or_create_provider()
    status = provider.get_status()
    raw_results = provider.get_energy_results()
    snapshot = provider.get_energy_snapshot()

    st.title("Cost Analytics")
    render_status_banner(status)
    st.caption("Estimates derived from Phase 5 energy outputs and Phase 6 tariff configuration.")
    st.warning(
        "All monetary figures shown here are **estimated energy charges only** and do **not** "
        "represent official utility bills."
    )

    if provider.tariff is None:
        st.info(
            "No electricity tariff is currently configured; estimated cost is **Unavailable**. "
            "Configure a valid `TariffConfig` before estimated expenses can be calculated "
            "(no arbitrary rate or ₹0.00 substitute is shown)."
        )
        render_key_value_table(
            {
                "Default Currency": f"{DEFAULT_CURRENCY} ({DEFAULT_CURRENCY_SYMBOL})",
                "Display Precision": f"{DEFAULT_DISPLAY_PRECISION} decimal places",
                "Active Tariff Rate": "Not configured",
                "Estimated Household Cost": "Unavailable",
                "Data Scope": "No tariff configured",
            }
        )
        with st.expander("Persisted Cost History (SQLite)", expanded=False):
            hist_costs = provider.get_historical_cost_summaries(limit=100)
            if not hist_costs:
                st.info("No persisted historical cost summaries found in SQLite yet.")
            else:
                render_appliance_table(
                    [
                        {
                            "period_type": r["period_type"],
                            "period_start_utc": r["period_start_utc"],
                            "period_end_utc": r["period_end_utc"],
                            "currency": r["currency"],
                            "estimated_total_cost": str(r["estimated_total_cost"]),
                        }
                        for r in hist_costs
                    ]
                )
        return

    if not raw_results:
        st.info(
            "A tariff is configured, but no energy calculation results are available yet. "
            "Collect simulation samples from the sidebar to estimate costs."
        )
        return

    available_devices = list(extract_available_devices(raw_results))
    available_days = list(extract_available_utc_days(raw_results))

    filter_col1, filter_col2 = st.columns([2, 1])
    with filter_col1:
        selected_devices = st.multiselect(
            "Filter by appliance",
            options=available_devices,
            default=available_devices,
        )
    with filter_col2:
        selected_day = st.selectbox(
            "UTC date for daily estimate",
            options=available_days,
            index=len(available_days) - 1,
            format_func=lambda d: d.isoformat(),
        )

    if not selected_devices:
        st.info("Select at least one appliance to display cost analytics.")
        return

    view = build_cost_analytics_view(
        raw_results,
        provider.tariff,
        snapshot=snapshot,
        selected_devices=selected_devices,
        selected_day=selected_day,
    )

    if view.tariff_error:
        st.error(f"Cost calculation error: {view.tariff_error}")
        return

    if view.household_cost is None:
        st.info(view.coverage_note)
        return

    st.info(view.coverage_note)

    hc = view.household_cost
    sym = hc.currency_symbol
    render_key_value_table(
        {
            "Currency": f"{hc.currency} ({sym})",
            "Rate per kWh": f"{sym}{provider.tariff.rate_per_kwh}",
            "Display Precision": f"{hc.display_precision} decimal places",
            "Household Energy Total": f"{hc.total_energy_kwh} kWh",
            "Energy Charge Subtotal": f"{sym}{hc.display_total_energy_cost}",
            "Household Fixed Charge (applied once)": f"{sym}{hc.fixed_charge}",
            "Estimated Household Total": f"{sym}{hc.display_estimated_total_cost}",
        }
    )

    st.divider()
    cost_rows = [
        {
            "device_id": r.device_id,
            "consumed_energy_kwh": str(r.consumed_energy_kwh),
            "energy_cost": float(r.display_energy_cost),
            "estimated_cost": float(r.display_energy_cost),
            "currency": r.currency,
            "last_timestamp_utc": r.timestamp or "Unavailable",
        }
        for r in hc.appliance_results
    ]
    cost_df = pd.DataFrame(cost_rows)
    render_chart_or_empty(
        build_appliance_cost_chart(cost_df, currency_symbol=sym),
        title="Estimated Energy Cost by Appliance (Excludes Fixed Charge)",
        empty_message="No appliance cost estimates available yet.",
    )
    render_appliance_table(
        cost_df.drop(columns=["estimated_cost"]) if not cost_df.empty else cost_df,
        empty_message="No appliance cost breakdown available.",
    )

    if view.daily_cost is not None:
        st.divider()
        st.subheader(f"Daily Estimate (UTC: {selected_day.isoformat()} — Partial Session Data)")
        dc = view.daily_cost
        render_key_value_table(
            {
                "UTC Window": f"[{dc.period_start}, {dc.period_end})",
                "Included Integrated Intervals": str(dc.included_interval_count),
                "Skipped Intervals": str(dc.skipped_interval_count),
                "Daily Energy Total": f"{dc.total_energy_kwh} kWh",
                "Daily Estimated Total": f"{sym}{dc.display_estimated_total_cost}",
            }
        )
        for warning in dc.warnings:
            st.caption(f"Coverage note: {warning}")
