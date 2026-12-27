# Dashboard Design

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Stack:** Streamlit (`1.69.0`), Plotly (`6.9.0`), Pandas (`2.3.3`) — already installed in `.venv`
- **Status:** **Phase 9 – Task 5 Historical Persistence Views Integrated** (`332/332` tests passing; 6 pages; automatic daily cost summary persistence when tariff configured; persisted history expanders clearly separated from live session state; manual/on-demand refresh)

---

## 1. Functional Requirements

### A. Household Overview
- Current total active power (`W` / `kW`), total accumulated energy (`kWh`), estimated electricity cost (with currency symbol, INR `₹` default), active appliance count, and overall monitoring status.

### B. Appliance Monitoring
- Per-device name/ID, `ON`/`OFF` status, voltage (`V`), current (`A`), active power (`W`), power factor (`PF`), frequency (`Hz`), and accumulated energy (`kWh`).

### C. Energy Analytics
- Power over time, appliance-wise energy comparison, household consumption trends, and UTC hourly/daily summaries where session data supports them.

### D. Cost Analytics
- Estimated household & per-appliance costs using Phase 6 `TariffConfig` and `cost_calculator` / `cost_analysis`, clearly labeled as **estimates (not official utility bills)**.

### E. Monitoring & Data Integrity Status
- Latest UTC timestamp, explicit data source badge (`simulation` / `firmware_mock` / `hardware`), freshness indicator, collection status, and clear empty/stale/error handling. **Missing values are never silently displayed as zero.**

---

## 2. Implemented Directory Structure (`dashboard/` — Phase 7 Task 2)

Run locally:
```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

```text
dashboard/
├── app.py                     # Streamlit entry point & navigation
├── config.py                  # Dashboard defaults (refresh interval, history cap, default tariff fixture)
├── data_provider.py           # DashboardDataProvider protocol + LocalSimulationDataProvider
├── components/
│   ├── kpi_cards.py           # Household KPI metrics & source/status badges
│   ├── charts.py              # Plotly chart builders (power, energy, cost)
│   └── tables.py              # Appliance overview & summary tables (Pandas)
└── pages/
    ├── overview.py            # Household Overview (live KPIs, power chart, table, cost summary)
    ├── appliances.py          # Appliance Details
    ├── energy_analytics.py    # Energy Analytics
    ├── cost_analytics.py      # Cost Analytics
    └── system_info.py         # Data source, freshness, config & limitations
```

UI modules contain **zero** duplicated electrical, energy, or cost formulas — they reuse `backend/calculations/` and `python_simulation/` directly.

---

## 3. Data Flow & Provider Interface

```text
VirtualHomeSimulator → VirtualSimulatorProvider → DataCollectionManager
  → validate_measurement() → PowerCalculationSink
      ├── PowerCalculationProcessor → EnergyCalculationProcessor
      └── latest readings & bounded session history
  → LocalSimulationDataProvider (implements DashboardDataProvider)
  → Streamlit UI + Plotly Charts
```

- **Broker-Free Default:** Initial implementation uses the local in-process simulation pipeline (no external MQTT broker required).
- **Future Hardware / MQTT Swap:** A future `MqttDashboardProvider` or `SqliteDashboardProvider` (Phase 9) can implement `DashboardDataProvider` without changing UI pages or chart components.
- **No Second Accumulator:** Consumes existing Phase 5 `EnergyCalculator` / `EnergyCalculationProcessor` outputs and Phase 6 `cost_calculator` / `cost_analysis` outputs directly.

---

## 4. Live-Update & State-Management Strategy

- Store the simulator, `DataCollectionManager`, `PowerCalculationSink`, `EnergyCalculationProcessor`, and a bounded history buffer (`collections.deque(maxlen=300)` for household power and `maxlen=300*4` for energy results) inside Streamlit session state (`dashboard/state.py`) so reruns **never** reset energy state or recreate the simulator.
- Guard sampling with an elapsed monotonic timestamp check (`now - last_sample >= refresh_interval_s`) so UI widget interactions/reruns **never** trigger duplicate collection cycles.
- **Current Refresh Behavior (Task 3):** The dashboard uses **manual / on-demand refresh** — it does **not** automatically rerun every 2 seconds (no `st.fragment(run_every=...)`, auto-refresh dependency, or blocking sleep loop). `DEFAULT_REFRESH_INTERVAL_S = 2.0` controls **sampling eligibility only** when a rerun occurs (initial load, page navigation, widget interaction, or clicking **Collect Sample Now** in the sidebar).
- Display stale-data indicator if age exceeds `3 × refresh_interval_s`.
- **Persistence Limitation:** Session history is in memory only (`SIM-001`); durable multi-day/monthly persistence is deferred to **Phase 9 – Data Logging** (SQLite).

---

## 5. Chart Specifications (Plotly)

| Chart | Type | X-Axis | Y-Axis | Empty-Data Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Household Power Over Time | Line | UTC Timestamp | Total Active Power (`W`) | Show info banner ("No readings yet") |
| Energy by Appliance | Bar | Appliance / `device_id` | Accumulated Energy (`kWh`) | Show info banner |
| Hourly / Daily Energy | Bar | UTC Bucket (`HH:00Z` / `YYYY-MM-DD`) | Interval Energy (`kWh`) | Show info banner + note session scope |
| Estimated Cost by Appliance | Bar | Appliance / `device_id` | Estimated Cost (`₹` / currency) | Show info banner |

- **Hourly / Daily Energy (Task 4):** Implemented via `dashboard/analytics.py` reusing `summarize_energy_results()` and `summarize_energy_by_period()` in **UTC**. Deduplicates identical `(device_id, normalized_utc_timestamp, status)` entries, excludes `initialized` and `skipped` results from energy totals, supports appliance filtering and hourly/daily grouping, and always labels in-memory session history as **partial** (multi-day persistent history requires Phase 9 SQLite persistence).
- **Cost Analytics (Task 4):** Implemented via `build_cost_analytics_view()` reusing `calculate_household_cost()` and `calculate_daily_cost()` (`Decimal` arithmetic). Defaults to `tariff=None` (displays explicit **Unavailable** state, never `₹0.00`). When configured, applies household fixed charges **once** at household level, supports appliance and UTC date filtering, and clearly distinguishes estimated charges from official utility bills.
- **Note:** Multi-day/monthly trend charts require Phase 9 persistence; in Phase 7 they display only session-available data with explicit coverage notices.

---

## 6. Error Handling & Testing Strategy

- **Error Handling:** Surface simulator/collection/validation/cost errors cleanly in status banners without crashing the app or turning missing readings into `0`. Always badge `simulation` vs. `firmware_mock` vs. `hardware`.
- **Planned Tests (Future Task):** Unit tests for `LocalSimulationDataProvider`, rerun deduplication, bounded history cap, empty/stale/error handling, KPI mapping from backend results, chart input DataFrames, Streamlit startup smoke check, and full Phases 1–6 regression suite.
