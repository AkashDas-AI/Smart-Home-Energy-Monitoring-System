# Dashboard Design

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** UI/UX Design Baseline (Framework Selection & Implementation Pending Phases VII–VIII)

---

## 1. Purpose

The dashboard provides an intuitive interface for monitoring real-time electrical metrics, exploring historical energy consumption, estimating electricity costs, distinguishing **simulated** vs. **hardware** data sources, and viewing high-consumption alerts.

---

## 2. Planned Dashboard Layout

### 2.1 Top Header / Global Controls
- **Data Source Filter:** Toggle between `Simulated`, `Hardware`, or `All (clearly badged)`.
- **Device Selector:** Filter by `device_id` (e.g., `sim-node-01`, `esp32-node-01`).
- **Connection Status Indicator:** Online / Offline badge derived from MQTT LWT & `last_seen_at`.
- **Source Mode Badge:** Prominent indicator showing whether displayed data is **SIMULATED** or **HARDWARE**.

### 2.2 Real-Time Monitoring Section (Phase VII)
- **KPI Cards:**
  - Voltage (`V`)
  - Current (`A`)
  - Active Power (`W` / `kW`)
  - Power Factor (`PF`)
  - Cumulative Energy (`kWh`)
  - Estimated Electricity Cost (currency configurable)
- **Live Power Gauge / Sparkline:** Recent rolling window (e.g., last 5–15 minutes) updated at the configured refresh interval.

### 2.3 Historical Analysis Section (Phase VIII)
- **Time-Range Selector:** Last Hour, Last 24 Hours, Last 7 Days, Last 30 Days, Custom Range.
- **Time-Series Graphs:**
  - Active Power (`W`) over time
  - Voltage (`V`) & Current (`A`) trends
  - Hourly / Daily Energy Consumption (`kWh` bar chart)
  - Estimated Cost breakdown over time
- **Summary Metrics:** Peak power, average power, total kWh, total estimated cost for selected range.

### 2.4 Alerts Panel (Phase VIII)
- Live table of triggered alerts sorted newest first.
- Columns: Timestamp, Device, Source (`simulation` / `firmware_mock` / `hardware`), Alert Type, Severity, Measured vs. Threshold, Message, Status.
- Filter by severity (`info`, `warning`, `critical`) and acknowledgement status.

---

## 3. Data Refresh Mechanism

- **Historical Views:** Loaded from SQLite via indexed time-range queries (`energy_aggregates` for long ranges, `telemetry_readings` for fine-grained ranges).
- **Live Views:** Periodic polling of the latest SQLite row(s) at a configurable interval (e.g., every 2–5 seconds) to remain decoupled from MQTT thread timing.

---

## 4. Visual Distinction Requirement

Simulated readings and physical ESP32 hardware readings must never be silently blended without clear visual labeling so users always know whether a chart or cost figure reflects synthetic test data or real mains electricity.
