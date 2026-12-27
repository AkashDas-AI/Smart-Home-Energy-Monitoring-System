# Monitoring Dashboard (`dashboard/`)

- **Author:** Akash Das
- **Stack:** Streamlit (`1.69.0`), Plotly (`6.9.0`), Pandas (`2.3.3`)
- **Status:** Phase 7 – Task 4 Energy and Cost Analytics Integration Implemented (`253/253` tests passing; manual/gated sampling)

## Structure
- `app.py` — Streamlit entry point using native `st.navigation([st.Page(...)])`.
- `config.py` — Centralized `DashboardConfig` constants (`INR`/`₹`, precision `2`, history cap `300`, refresh default `2.0 s`).
- `data_provider.py` — `DashboardDataProvider` protocol and broker-free `LocalSimulationDataProvider` (reuses Phase 2–6 pipeline; read-only `get_energy_results()` / `get_energy_snapshot()`; no invented tariff).
- `analytics.py` — Pure preparation helpers (`build_energy_analytics_view()`, `build_cost_analytics_view()`, deduplication, UTC grouping, partial-period labeling) reusing Phase 5 & 6 APIs.
- `state.py` — Session-scoped `get_or_create_provider()` preserving state across Streamlit reruns.
- `components/` — Reusable UI helpers (`kpi_cards.py`, `charts.py`, `tables.py`) including hourly/daily UTC bar charts and explicit empty/unavailable states.
- `pages/` — Five page modules (`overview.py`, `appliances.py`, `energy_analytics.py`, `cost_analytics.py`, `system_info.py`).

## Run Locally
```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

See [docs/DASHBOARD_DESIGN.md](../docs/DASHBOARD_DESIGN.md) for architecture details.
