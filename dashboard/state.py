"""Session-scoped Streamlit state helper preserving the simulation provider.

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from backend.alerts import DEFAULT_ALERT_RULES
from dashboard.config import DEFAULT_HISTORY_LIMIT, DEFAULT_REFRESH_INTERVAL_S
from dashboard.data_provider import LocalSimulationDataProvider

PROVIDER_SESSION_KEY = "dashboard_simulation_provider"


def get_or_create_provider() -> LocalSimulationDataProvider:
    """Return the session's single ``LocalSimulationDataProvider`` instance."""
    if PROVIDER_SESSION_KEY not in st.session_state:
        st.session_state[PROVIDER_SESSION_KEY] = LocalSimulationDataProvider(
            refresh_interval_s=DEFAULT_REFRESH_INTERVAL_S,
            history_limit=DEFAULT_HISTORY_LIMIT,
            tariff=None,  # No invented utility tariff rate
            alert_rules=DEFAULT_ALERT_RULES,  # Empty default rule collection
        )
    return st.session_state[PROVIDER_SESSION_KEY]
