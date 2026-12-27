"""Reusable table display helpers with explicit empty-data handling.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd
import streamlit as st

APPLIANCE_COLUMNS: tuple[str, ...] = (
    "device_id",
    "appliance_status",
    "voltage_v",
    "current_a",
    "active_power_w",
    "power_factor",
    "frequency_hz",
    "energy_kwh",
    "source",
)


def render_appliance_table(
    rows: Sequence[Mapping[str, Any]] | pd.DataFrame | None,
    *,
    empty_message: str = "No appliance readings available yet.",
) -> None:
    """Render an appliance measurement table or an explicit empty-state message."""
    if rows is None:
        st.info(empty_message)
        return
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(list(rows))
    if df.empty:
        st.info(empty_message)
        return
    st.dataframe(df, hide_index=True, use_container_width=True)


def render_key_value_table(
    entries: Mapping[str, Any],
    *,
    key_label: str = "Property",
    value_label: str = "Value",
) -> None:
    """Render a clean two-column property/value table."""
    if not entries:
        st.info("No information available.")
        return
    df = pd.DataFrame(
        [{key_label: k, value_label: str(v)} for k, v in entries.items()]
    )
    st.dataframe(df, hide_index=True, use_container_width=True)
