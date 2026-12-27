# Monitoring Dashboard (`dashboard/`)

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Stack:** Python `3.11.0`, Streamlit `1.69.0`, Plotly `6.9.0`, Pandas `2.3.3`
- **Status:** **Phase 8 – Alert Generation Completed** (`310/310` tests passing; 6 pages; empty default alert rules; SQLite deferred to Phase 9)

## Purpose & Features
Interactive Streamlit web dashboard for monitoring household electrical parameters, accumulated energy consumption (kWh), and optional tariff-based cost estimates derived from the existing Phase 2–6 simulation and calculation pipeline. Does **not** duplicate sensor, power, energy, or cost formulas, and never fabricates missing measurements or electricity tariff rates.

## Directory Structure
```text
dashboard/
├── app.py                     # Streamlit entry point & native multipage navigation
├── config.py                  # Centralized defaults (INR/₹, precision 2, history cap 300, interval 2.0 s)
├── state.py                   # Session-scoped get_or_create_provider() in st.session_state
├── data_provider.py           # DashboardDataProvider protocol + broker-free LocalSimulationDataProvider
├── analytics.py               # Pure Phase 5/6 analytics preparation helpers (dedup, UTC grouping, filtering)
├── components/
│   ├── kpi_cards.py           # KPI cards, Unavailable formatter, shared freshness/status banner
│   ├── charts.py              # Plotly chart builders (power, appliance energy, hourly/daily UTC, cost)
│   └── tables.py              # Appliance & key-value tables with empty-state handling
├── pages/
│   ├── overview.py            # Household Overview
│   ├── appliances.py          # Appliance Monitoring
│   ├── energy_analytics.py    # Energy Analytics
│   ├── cost_analytics.py      # Cost Analytics
│   ├── system_info.py         # System Information
│   └── alerts.py              # Alerts (active alerts, acknowledge, resolved history)
└── README.md
```

## Environment & Launch
All required packages (`streamlit`, `plotly`, `pandas`) are installed inside the project `.venv`:

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

## Pages Overview
1. **Household Overview (`overview.py`):** Household active power (W), accumulated energy (kWh), estimated cost (only when a valid tariff is configured), active appliance count, power-over-time line chart, appliance snapshot table, and status banner.
2. **Appliances (`appliances.py`):** Per-appliance monitoring table (`Device ID`, `Status`, `Active Power (W)`, `Voltage (V)`, `Current (A)`, `Accumulated Energy (kWh)`, `Timestamp (UTC)`, `Estimated Cost` or `Unavailable`).
3. **Energy Analytics (`energy_analytics.py`):** Total accumulated kWh, valid integrated / initialized / skipped / duplicate counts, UTC time range, appliance filter, `hourly`/`daily` UTC grouping toggle, appliance energy bar chart, UTC period bar chart, and summary table.
4. **Cost Analytics (`cost_analytics.py`):** Tariff-aware household cost summary (`Decimal` precision, fixed charge applied once), appliance cost chart & table (excluding fixed charge), and UTC daily estimate with partial-period coverage notes. Displays explicit **Unavailable** state when `tariff=None`.
5. **System Information (`system_info.py`):** Project metadata, active data source, freshness status, latest UTC timestamp, sampling eligibility interval, UI refresh mode, retained history count, tariff status, error summary, and stack details.
6. **Alerts (`alerts.py`):** Displays active & acknowledged alerts with severity indicators, acknowledgement controls (`dashboard_user`), bounded resolved alert history, empty-rules state (`DEFAULT_ALERT_RULES = ()`), and error-safe subsystem status.

## Data Source, State & Refresh Behavior
- **Simulation Source:** `LocalSimulationDataProvider` reuses `VirtualHomeSimulator` → `VirtualSimulatorProvider` → `DataCollectionManager` → `PowerCalculationSink` → `EnergyCalculationProcessor` → `EnergyCalculator` → `AlertDetectionEngine` → `AlertLifecycleManager` → Dashboard. Alert evaluation errors are caught and logged without interrupting collection.
- **Session State Preservation:** `dashboard/state.py` stores one provider instance in `st.session_state["dashboard_simulation_provider"]`, preserving accumulated energy and bounded history (`deque(maxlen=300)` household power; `deque(maxlen=1200)` energy results) across reruns and page navigation.
- **Sampling Eligibility vs. Refresh Mode:** The dashboard uses **manual / on-demand UI refresh** — it does **not** automatically rerun every 2 seconds. `DEFAULT_REFRESH_INTERVAL_S = 2.0` gates sampling eligibility inside `sample_if_due(force=False)` so normal reruns never collect duplicate samples. Clicking **Collect Sample Now** in the sidebar calls `sample_if_due(force=True)`.

## Energy, Cost & Error Handling
- **UTC Grouping:** All energy and daily cost aggregations use UTC timestamps, deduplicate `(device_id, normalized_utc_timestamp, status)` entries, and exclude `initialized` and `skipped` intervals from energy totals.
- **Tariff & Cost:** Defaults to `tariff=None` (no invented utility rate; displays `Unavailable`, never `₹0.00`). All monetary figures are clearly labeled as **estimated energy charges**, not official utility bills.
- **Status & Missing Data:** Shared `render_status_banner()` distinguishes `No data collected`, `Live simulation data`, `Stale simulation data` (`age > 3 × refresh_interval_s`), and `Collection or calculation error` without exposing raw stack traces.

## Current Limitations
- Software simulation only (`simulation`); no physical ESP32/PZEM-004T V3 hardware connected.
- No default electricity tariff configured (`tariff=None` until supplied).
- Manual/on-demand UI refresh only (no automatic 2-second rerun loop).
- Bounded in-memory session history; durable multi-day/monthly persistence is deferred to **Phase 9 – Data Logging** (SQLite).
- Automated `AppTest.from_file()` hangs in the restricted Windows sandbox (`DASH-001`); visual checks were completed manually by the project author locally.

See [docs/DASHBOARD_DESIGN.md](../docs/DASHBOARD_DESIGN.md) for architecture and validation details.
