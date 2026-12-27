"""Streamlit application entry point for the Smart Home Energy Monitoring System.

Run locally:
    .\\.venv\\Scripts\\python.exe -m streamlit run dashboard/app.py

Author: Akash Das
"""

from __future__ import annotations

from pathlib import Path
import sys

# Ensure repository root is importable when invoked via `streamlit run dashboard/app.py`.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import streamlit as st

from dashboard.config import (
    APP_DESCRIPTION,
    APP_ICON,
    APP_TITLE,
    PAGE_LABELS,
    PROJECT_AUTHOR,
)
from dashboard.pages.alerts import render_alerts_page
from dashboard.pages.appliances import render_appliances_page
from dashboard.pages.cost_analytics import render_cost_analytics_page
from dashboard.pages.energy_analytics import render_energy_analytics_page
from dashboard.pages.overview import render_overview_page
from dashboard.pages.system_info import render_system_info_page
from dashboard.state import get_or_create_provider


def main() -> None:
    """Configure the Streamlit app and run native multipage navigation."""
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon=APP_ICON,
        layout="wide",
        initial_sidebar_state="expanded",
    )

    provider = get_or_create_provider()

    with st.sidebar:
        st.markdown(f"### {APP_ICON} {APP_TITLE}")
        st.caption(APP_DESCRIPTION)
        st.divider()
        if st.button("Collect Sample Now", use_container_width=True):
            provider.sample_if_due(force=True)
        else:
            provider.sample_if_due(force=False)
        status = provider.get_status()
        st.caption(
            f"Source: **{status['source'].upper()}** | "
            f"Status: **{status['freshness']}** | "
            f"Samples: **{status['retained_samples']} / {status['history_limit']}**"
        )
        st.caption("UI refresh is manual/on-demand (2.0 s gates sampling eligibility only).")
        st.caption(f"Author: **{PROJECT_AUTHOR}**")

    pages = [
        st.Page(
            render_overview_page,
            title=PAGE_LABELS["overview"],
            url_path="overview",
            default=True,
        ),
        st.Page(
            render_appliances_page,
            title=PAGE_LABELS["appliances"],
            url_path="appliances",
        ),
        st.Page(
            render_energy_analytics_page,
            title=PAGE_LABELS["energy_analytics"],
            url_path="energy-analytics",
        ),
        st.Page(
            render_cost_analytics_page,
            title=PAGE_LABELS["cost_analytics"],
            url_path="cost-analytics",
        ),
        st.Page(
            render_system_info_page,
            title=PAGE_LABELS["system_info"],
            url_path="system-info",
        ),
        st.Page(
            render_alerts_page,
            title=PAGE_LABELS["alerts"],
            url_path="alerts",
        ),
    ]

    navigation = st.navigation(pages)
    navigation.run()


if __name__ == "__main__":
    main()
