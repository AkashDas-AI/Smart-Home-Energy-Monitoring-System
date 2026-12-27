"""Session-scoped Streamlit state helper preserving the simulation provider.

Enables SQLite persistence by default via ``PersistenceCoordinator()`` using
``SQLITE_DB_PATH`` (default ``data/energy_monitoring.db``). Importing this
module never creates a database file; initialization runs only when
``get_or_create_provider()`` is invoked during dashboard startup.

Author: Akash Das
"""

from __future__ import annotations

import logging

import streamlit as st

from backend.alerts import DEFAULT_ALERT_RULES
from backend.database import PersistenceCoordinator
from dashboard.config import DEFAULT_HISTORY_LIMIT, DEFAULT_REFRESH_INTERVAL_S
from dashboard.data_provider import LocalSimulationDataProvider

PROVIDER_SESSION_KEY = "dashboard_simulation_provider"

_logger = logging.getLogger(__name__)


def get_or_create_provider(
    *,
    enable_persistence: bool = True,
) -> LocalSimulationDataProvider:
    """Return the session's single ``LocalSimulationDataProvider`` instance."""
    if PROVIDER_SESSION_KEY not in st.session_state:
        coordinator: PersistenceCoordinator | None = None
        persistence_init_error: str | None = None
        if enable_persistence:
            try:
                coordinator = PersistenceCoordinator()
            except Exception as exc:
                persistence_init_error = f"Database initialization failed: {exc}"
                _logger.error(persistence_init_error)

        st.session_state[PROVIDER_SESSION_KEY] = LocalSimulationDataProvider(
            refresh_interval_s=DEFAULT_REFRESH_INTERVAL_S,
            history_limit=DEFAULT_HISTORY_LIMIT,
            tariff=None,  # No invented utility tariff rate
            alert_rules=DEFAULT_ALERT_RULES,  # Empty default rule collection
            persistence_coordinator=coordinator,
            persistence_init_error=persistence_init_error,
        )
    return st.session_state[PROVIDER_SESSION_KEY]
