# Monitoring Dashboard (`dashboard/`)

- **Author:** Akash Das
- **Stack:** Streamlit (`1.69.0`), Plotly (`6.9.0`), Pandas (`2.3.3`)
- **Status:** Phase 7 – Task 2 Foundation & Layout Implemented (No Live Data Yet)

## Structure
- `app.py` — Streamlit entry point using native `st.navigation([st.Page(...)])`.
- `config.py` — Centralized `DashboardConfig` constants (`INR`/`₹`, precision `2`, history cap `300`, refresh default `2.0 s`).
- `data_provider.py` — Minimal `DashboardDataProvider` protocol for future integration.
- `components/` — Reusable UI helpers (`kpi_cards.py`, `charts.py`, `tables.py`) with explicit empty/unavailable states.
- `pages/` — Five page modules (`overview.py`, `appliances.py`, `energy_analytics.py`, `cost_analytics.py`, `system_info.py`).

## Run Locally
```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

See [docs/DASHBOARD_DESIGN.md](../docs/DASHBOARD_DESIGN.md) for architecture details.
