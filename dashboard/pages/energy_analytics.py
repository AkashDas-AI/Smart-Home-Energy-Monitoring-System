"""Energy Analytics page connected to Phase 5 energy analysis functions.

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.analytics import build_energy_analytics_view, extract_available_devices
from dashboard.components.charts import (
    build_appliance_energy_chart,
    build_daily_energy_chart,
    build_hourly_energy_chart,
    render_chart_or_empty,
)
from dashboard.components.kpi_cards import render_status_banner
from dashboard.components.tables import render_appliance_table
from dashboard.state import get_or_create_provider


def render_energy_analytics_page() -> None:
    """Render the Energy Analytics page using real provider energy results."""
    provider = get_or_create_provider()
    status = provider.get_status()
    raw_results = provider.get_energy_results()
    snapshot = provider.get_energy_snapshot()

    st.title("Energy Analytics")
    render_status_banner(status)
    st.caption("Grouping timezone: **UTC** (partial in-memory session data)")

    if not raw_results:
        st.info(
            "No energy calculation results available yet. "
            "Collect simulation samples from the sidebar to view analytics."
        )
        return

    available_devices = list(extract_available_devices(raw_results))
    filter_col1, filter_col2 = st.columns([2, 1])
    with filter_col1:
        selected_devices = st.multiselect(
            "Filter by appliance",
            options=available_devices,
            default=available_devices,
        )
    with filter_col2:
        period = st.radio(
            "Time grouping (UTC)",
            options=["hourly", "daily"],
            horizontal=True,
        )

    if not selected_devices:
        st.info("Select at least one appliance to display energy analytics.")
        return

    view = build_energy_analytics_view(
        raw_results,
        snapshot=snapshot,
        selected_devices=selected_devices,
        period=period,  # type: ignore[arg-type]
    )

    if view.summary is None:
        st.info("No energy calculation results match the selected filter.")
        return

    st.info(
        f"Showing **partial in-memory session data** from `{view.time_start}` to "
        f"`{view.time_end}` (UTC). This does not represent a complete calendar day or month. "
        "Durable multi-day history is planned for Phase 9."
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Accumulated Energy", f"{view.summary.total_energy_kwh:.6f} kWh")
    m2.metric("Valid Integrated Results", str(view.valid_integrated_count))
    m3.metric("Initialized (Excluded)", str(view.initialized_count))
    m4.metric("Skipped (Excluded)", str(view.skipped_count))

    if view.duplicate_count > 0:
        st.caption(f"Duplicate results excluded from aggregation: {view.duplicate_count}")

    st.divider()
    appliance_df = pd.DataFrame(
        [
            {
                "device_id": s.device_id,
                "active_power_w": round(s.active_power_w, 2),
                "accumulated_energy_kwh": s.accumulated_energy_kwh,
                "integrated_intervals": s.integrated_interval_count,
                "skipped_intervals": s.skipped_interval_count,
                "last_timestamp_utc": s.last_timestamp,
            }
            for s in view.summary.appliance_summaries
        ]
    )
    period_df = pd.DataFrame(
        [
            {"period": key, "energy_kwh": val}
            for key, val in view.period_buckets.items()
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
        if view.period == "hourly":
            render_chart_or_empty(
                build_hourly_energy_chart(period_df),
                title="Hourly Energy Consumption (UTC)",
                empty_message=(
                    "No valid integrated energy intervals yet. Collect at least two samples "
                    "to compute incremental kWh."
                ),
            )
        else:
            render_chart_or_empty(
                build_daily_energy_chart(period_df),
                title="Daily Energy Consumption (UTC)",
                empty_message=(
                    "No valid integrated energy intervals yet. Collect at least two samples "
                    "to compute incremental kWh."
                ),
            )

    st.divider()
    st.subheader("Appliance Energy Summary")
    render_appliance_table(
        appliance_df,
        empty_message="No appliance energy summaries available.",
    )

    with st.expander("Persisted Energy History (SQLite)", expanded=False):
        hist_energy = provider.get_historical_energy(integrated_only=True, limit=500)
        if not hist_energy:
            st.info("No persisted integrated energy records found in SQLite yet.")
        else:
            st.caption(
                f"Showing up to 500 latest persisted `integrated` records "
                f"(retrieved: {len(hist_energy)}). Stored separately from live session state."
            )
            hist_df = pd.DataFrame(
                [
                    {
                        "device_id": r.device_id,
                        "timestamp_utc": r.timestamp,
                        "delta_energy_kwh": r.delta_energy_kwh,
                        "accumulated_energy_kwh": r.accumulated_energy_kwh,
                        "status": r.status,
                    }
                    for r in hist_energy
                ]
            )
            render_appliance_table(hist_df, empty_message="No persisted energy records.")
