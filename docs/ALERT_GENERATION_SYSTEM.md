# Alert Generation System

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Rule Design Baseline (Not Yet Implemented — Phase VI)

---

## 1. Objective

Automatically detect unusually high energy consumption, sudden power spikes, sustained overloads, and abnormal voltage conditions, persist structured alert records to SQLite, and surface them clearly on the dashboard.

---

## 2. Planned Detection Rules

| Rule Type | Trigger Logic (Configurable) | Default Severity | Example Scenario |
| :--- | :--- | :--- | :--- |
| **Static High-Power Threshold** | `active_power_w > high_power_threshold_w` | `warning` | Running AC + geyser above normal home limit |
| **Critical Overload Threshold** | `active_power_w > critical_power_threshold_w` | `critical` | Approaching breaker / meter capacity |
| **Sustained High Consumption** | `active_power_w > sustained_threshold_w` continuously for `sustained_duration_s` | `warning` | Heavy load left running unusually long |
| **Sudden Power Spike (Anomaly)** | Current reading exceeds rolling baseline mean by more than configured multiplier / z-score | `warning` | Unexpected appliance surge or fault |
| **Voltage Out-of-Range** | `voltage_v < min_voltage_v` or `voltage_v > max_voltage_v` | `warning` / `critical` | Brownout, sag, or over-voltage condition |
| **Daily Energy Budget Exceeded** | Today's `total_kwh > daily_kwh_budget` | `info` / `warning` | Approaching daily consumption target |

> All thresholds, window lengths, and multipliers will be externalized in configuration so they can be tuned separately for `simulation` / `firmware_mock` testing and `hardware` mains operation.

---

## 3. Alert Processing Flow

```mermaid
flowchart TD
    IN["Validated Telemetry Reading"] --> CHECKS["Evaluate Active Rules\n(Threshold, Sustained, Spike, Voltage)"]
    CHECKS --> HIT{"Any Rule Triggered?"}
    HIT -- "No" --> END["Continue Normal Processing"]
    HIT -- "Yes" --> COOL{"Within Cooldown Period\nfor Same Rule & Device?"}
    COOL -- "Yes" --> SUPP["Suppress Duplicate Alert"]
    COOL -- "No" --> SAVE["Persist Alert to SQLite\n(with source: simulated/hardware)"]
    SAVE --> PUB["Optional MQTT Alert Publish /\nDashboard Visibility"]
```

---

## 4. Noise Reduction & Cooldown

To prevent alert storms during prolonged heavy loads:
- Maintain a per-`(device_id, alert_type)` cooldown timer (e.g., `cooldown_s = 60`–`300` seconds).
- Track `sustained_start_ts` per device so a brief 1-sample flicker does not falsely fire a sustained-load alert.
- Tag every alert with `source` (`simulation`, `firmware_mock`, or `hardware`) so test alerts are never confused with real hardware warnings.

---

## 5. Alert Lifecycle

1. **Triggered:** Condition met outside cooldown window → inserted into `alerts` table with `acknowledged = 0`.
2. **Displayed:** Visible on dashboard alert feed with severity color/label and measured vs. threshold values.
3. **Acknowledged:** User marks alert as reviewed (`acknowledged = 1`).
4. **Resolved / Cleared (optional):** Logged when readings return to normal range.
