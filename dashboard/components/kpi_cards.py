"""Reusable KPI card display helpers.

Accepts explicit caller-provided values only. Missing values (``None``) are
rendered as ``"Unavailable"`` rather than silently converted to zero.

Author: Akash Das
"""

from __future__ import annotations

from decimal import Decimal
import streamlit as st

UNAVAILABLE_LABEL = "Unavailable"


def format_metric_value(
    value: int | float | Decimal | str | None,
    *,
    unit: str = "",
    precision: int = 2,
    prefix: str = "",
) -> str:
    """Format a metric value for display, returning ``'Unavailable'`` when ``None``."""
    if value is None:
        return UNAVAILABLE_LABEL
    if isinstance(value, str):
        text = value.strip()
        return text if text else UNAVAILABLE_LABEL
    if isinstance(value, bool):
        return UNAVAILABLE_LABEL
    if isinstance(value, int):
        formatted = f"{value}"
    else:
        formatted = f"{value:.{precision}f}"
    if prefix and unit:
        return f"{prefix}{formatted} {unit}"
    if prefix:
        return f"{prefix}{formatted}"
    if unit:
        return f"{formatted} {unit}"
    return formatted


def format_freshness_label(freshness: str) -> str:
    """Return a beginner-friendly status label for a provider freshness state."""
    labels = {
        "no_data": "No data collected",
        "live": "Live simulation data",
        "stale": "Stale simulation data",
        "error": "Collection or calculation error",
    }
    return labels.get(freshness, freshness)


def render_status_banner(status: dict) -> None:
    """Render a consistent source, freshness, timestamp, and error banner."""
    freshness = str(status.get("freshness", "no_data"))
    source = str(status.get("source", "simulation")).upper()
    last_ts = status.get("last_timestamp") or "None"
    friendly = format_freshness_label(freshness)

    st.caption(
        f"Data source: **{source}** | Status: **{friendly}** | Last sample (UTC): `{last_ts}`"
    )
    if freshness == "stale":
        st.warning(
            "Simulation data is stale. Click **Collect Sample Now** in the sidebar to refresh."
        )
    error_text = status.get("error")
    if error_text:
        st.error(
            "A pipeline or calculation issue occurred. Check System Information or application logs for details."
        )


def render_household_kpis(
    *,
    active_power_w: float | None = None,
    total_energy_kwh: float | None = None,
    estimated_cost: float | Decimal | None = None,
    active_appliances: int | None = None,
    currency_symbol: str = "₹",
    display_precision: int = 2,
) -> None:
    """Render the four standard household KPI cards."""
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            label="Household Active Power",
            value=format_metric_value(active_power_w, unit="W", precision=1),
            border=True,
        )
    with col2:
        st.metric(
            label="Accumulated Energy",
            value=format_metric_value(total_energy_kwh, unit="kWh", precision=3),
            border=True,
        )
    with col3:
        st.metric(
            label="Estimated Electricity Cost",
            value=format_metric_value(
                estimated_cost,
                prefix=currency_symbol,
                precision=display_precision,
            ),
            border=True,
        )
    with col4:
        st.metric(
            label="Active Appliances",
            value=format_metric_value(active_appliances),
            border=True,
        )
