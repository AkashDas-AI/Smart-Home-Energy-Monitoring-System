"""Appliance Monitoring page connected to the session simulation provider.

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from dashboard.components.kpi_cards import UNAVAILABLE_LABEL, render_status_banner
from dashboard.components.tables import render_appliance_table
from dashboard.state import get_or_create_provider


def _format_appliance_rows(
    readings: list[dict],
    cost_by_device: dict[str, str],
    *,
    tariff_configured: bool,
) -> list[dict]:
    """Build clean, human-readable rows for the Appliances monitoring table."""
    rows: list[dict] = []
    for item in readings:
        device_id = item.get("device_id", UNAVAILABLE_LABEL)
        power_val = item.get("active_power_w")
        voltage_val = item.get("voltage_v")
        current_val = item.get("current_a")
        energy_val = item.get("accumulated_energy_kwh")

        row: dict[str, object] = {
            "Device ID": device_id,
            "Status": item.get("appliance_status", UNAVAILABLE_LABEL),
            "Active Power (W)": round(float(power_val), 1) if power_val is not None else UNAVAILABLE_LABEL,
            "Voltage (V)": round(float(voltage_val), 1) if voltage_val is not None else UNAVAILABLE_LABEL,
            "Current (A)": round(float(current_val), 3) if current_val is not None else UNAVAILABLE_LABEL,
            "Accumulated Energy (kWh)": (
                round(float(energy_val), 6) if energy_val is not None else UNAVAILABLE_LABEL
            ),
            "Timestamp (UTC)": item.get("timestamp", UNAVAILABLE_LABEL),
        }
        if tariff_configured:
            row["Estimated Cost"] = cost_by_device.get(device_id, UNAVAILABLE_LABEL)
        else:
            row["Estimated Cost"] = UNAVAILABLE_LABEL
        rows.append(row)
    return rows


def render_appliances_page() -> None:
    """Render the Appliance Monitoring page."""
    provider = get_or_create_provider()
    status = provider.get_status()
    readings = provider.get_latest_readings()

    st.title("Appliances")
    render_status_banner(status)
    st.caption(
        f"Tracked appliances: **{status['known_appliances']}** | "
        f"Active (ON): **{status['active_appliances'] if status['active_appliances'] is not None else UNAVAILABLE_LABEL}**"
    )

    cost_by_device: dict[str, str] = {}
    cost_summary = provider.get_cost_summary()
    if cost_summary is not None:
        sym = cost_summary.currency_symbol
        for item in cost_summary.appliance_results:
            cost_by_device[item.device_id] = f"{sym}{item.display_energy_cost}"

    rows = _format_appliance_rows(
        readings,
        cost_by_device,
        tariff_configured=bool(status["tariff_configured"]),
    )
    render_appliance_table(
        rows,
        empty_message="No appliance readings collected yet. Click 'Collect Sample Now' in the sidebar.",
    )
    if not status["tariff_configured"]:
        st.caption("Estimated Cost is shown as Unavailable because no electricity tariff is configured.")
