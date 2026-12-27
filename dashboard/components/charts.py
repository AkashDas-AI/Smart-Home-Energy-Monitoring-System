"""Reusable Plotly chart helpers with explicit empty-data handling.

Does not fabricate measurement histories or placeholder chart data.

Author: Akash Das
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


def _render_empty_chart(title: str, message: str) -> None:
    st.subheader(title)
    st.info(message)


def build_power_over_time_chart(df: pd.DataFrame) -> go.Figure | None:
    """Build a household active-power line chart from non-empty DataFrame."""
    if df is None or df.empty:
        return None
    fig = px.line(
        df,
        x="timestamp",
        y="active_power_w",
        title="Household Active Power Over Time",
        labels={"timestamp": "Timestamp (UTC)", "active_power_w": "Active Power (W)"},
    )
    fig.update_layout(margin=dict(l=20, r=20, t=48, b=20))
    return fig


def build_appliance_energy_chart(df: pd.DataFrame) -> go.Figure | None:
    """Build an appliance-wise accumulated energy bar chart."""
    if df is None or df.empty:
        return None
    fig = px.bar(
        df,
        x="device_id",
        y="accumulated_energy_kwh",
        title="Accumulated Energy by Appliance",
        labels={"device_id": "Device ID", "accumulated_energy_kwh": "Energy (kWh)"},
    )
    fig.update_layout(margin=dict(l=20, r=20, t=48, b=20))
    return fig


def build_daily_energy_chart(df: pd.DataFrame) -> go.Figure | None:
    """Build a UTC daily energy consumption bar chart."""
    if df is None or df.empty:
        return None
    fig = px.bar(
        df,
        x="period",
        y="energy_kwh",
        title="Daily Energy Consumption (UTC)",
        labels={"period": "Date (UTC)", "energy_kwh": "Energy (kWh)"},
    )
    fig.update_layout(margin=dict(l=20, r=20, t=48, b=20))
    return fig


def build_hourly_energy_chart(df: pd.DataFrame) -> go.Figure | None:
    """Build a UTC hourly energy consumption bar chart."""
    if df is None or df.empty:
        return None
    fig = px.bar(
        df,
        x="period",
        y="energy_kwh",
        title="Hourly Energy Consumption (UTC)",
        labels={"period": "Hour (UTC)", "energy_kwh": "Energy (kWh)"},
    )
    fig.update_layout(margin=dict(l=20, r=20, t=48, b=20))
    return fig


def build_appliance_cost_chart(
    df: pd.DataFrame,
    currency_symbol: str = "₹",
) -> go.Figure | None:
    """Build an estimated electricity cost bar chart by appliance."""
    if df is None or df.empty:
        return None
    fig = px.bar(
        df,
        x="device_id",
        y="estimated_cost",
        title="Estimated Cost by Appliance",
        labels={
            "device_id": "Device ID",
            "estimated_cost": f"Estimated Cost ({currency_symbol})",
        },
    )
    fig.update_layout(margin=dict(l=20, r=20, t=48, b=20))
    return fig


def render_chart_or_empty(
    fig: go.Figure | None,
    *,
    title: str,
    empty_message: str,
) -> None:
    """Render a Plotly figure when available, otherwise show an info banner."""
    if fig is None:
        _render_empty_chart(title, empty_message)
    else:
        st.plotly_chart(fig, use_container_width=True)
