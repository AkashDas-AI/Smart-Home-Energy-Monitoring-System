# Alert Generation System

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Phase:** **Phase 8 – Alert Generation Completed** (Tasks 1–6)
- **Status:** Alert enums, `Alert` model, validated `AlertRule` config, `AlertDetectionEngine`, `AlertLifecycleManager`, and 6-page Streamlit dashboard integration (**Alerts** page + compact **Overview** summary) complete (`310/310` tests passing). Default rules remain empty (`DEFAULT_ALERT_RULES = ()`). SQLite persistence deferred to **Phase 9 – Data Logging**.

---

## 1. Objectives & Design Principles

The Alert Generation System detects potentially abnormal electrical operating conditions and data-quality issues from **real collected measurements and existing calculation results**, never from fabricated readings.

Key design principles:
- **Modular & Independent of UI:** Lives under `backend/alerts/` with zero Streamlit dependencies.
- **Configurable:** All thresholds, limits, durations, cooldowns, and severities are explicitly configured via validated rules (no hardcoded universal electrical standards).
- **Deterministic & Testable:** Evaluates controlled timestamps and measurement batches without real-time sleeps.
- **Hardware-Ready:** Tags every alert with its telemetry `source` (`simulation`, `firmware_mock`, or `hardware`) so future ESP32/PZEM hardware readings flow through the same engine.
- **Noise-Safe:** Prevents duplicate alerts and alert flooding via active-alert keying, optional sustained-duration/consecutive-reading checks, and cooldown windows.
- **Non-Blocking:** Alert evaluation failures must never block or drop validated measurements destined for MQTT or power/energy processing.

---

## 2. Actual Repository Inputs & Integration Baseline

| Layer | Existing Module / Path | Available Data & Semantics |
| :--- | :--- | :--- |
| Simulation | `python_simulation/simulator.py`, `appliances/profiles.py`, `sensors/virtual_sensor.py` | 4 appliances (`sim-led-bulb-01`, `sim-ceiling-fan-01`, `sim-tv-01`, `sim-heater-01`); 10-field dict schema with `source="simulation"` |
| Validation | `python_simulation/sensors/measurement_validator.py` | Structural, numeric, electrical consistency, timestamp ordering, and `ALLOWED_SOURCES`/`ALLOWED_STATUSES` checks |
| Collection | `python_simulation/collection/provider.py`, `collector.py` | `CollectionResult` (`cycle_timestamp`, `valid_readings`, `rejected_readings`, `errors`, `consecutive_failures`, `status`) |
| Power | `backend/calculations/power_calculator.py`, `processor.py`, `analysis.py` | `PowerCalculationResult` (immutable), `PowerBatchResult`, `PowerCalculationSink` (`result_callback` hook) |
| Energy | `backend/calculations/energy_calculator.py`, `energy_processor.py`, `energy_analysis.py` | `EnergyCalculationResult` (`status`: `"initialized"` / `"integrated"` / `"skipped"`), `HouseholdEnergySummary` |
| Dashboard | `dashboard/data_provider.py`, `state.py`, `app.py`, `pages/` | Session-scoped `LocalSimulationDataProvider` (`st.session_state`), manual/on-demand refresh, `deque(maxlen=300)` power / `1200` energy history |

---

## 3. Alert Categories & Detection Requirements

### A. High Power Consumption (`high_power`)
- **Scope:** `appliance` (per `device_id`) or `household` (sum of latest valid `active_power_w` across tracked devices in the cycle).
- **Unit:** `W` (or `kW`, normalized explicitly).
- **Operator:** `>` or `>=` against a nonnegative configured threshold.
- **Sustained Requirement:** Optional `min_consecutive_readings` or `min_duration_s` to suppress single-sample flickers.
- **Repeated Samples:** While already active for `(rule_id, target_id)`, updates `last_seen_at`, `peak_value`, and `occurrence_count` rather than creating duplicate alerts.

### B. High Energy Consumption (`high_energy`)
- **Scope:** `appliance` or `household`.
- **Unit:** `kWh`.
- **Basis:** Uses **valid `status == "integrated"`** Phase 5 `EnergyCalculationResult` deltas or `HouseholdEnergySummary.total_energy_kwh` (never sums cumulative snapshots twice, and excludes `initialized` and `skipped` results).
- **Period Definition:** Explicit `session` or UTC window (`hourly` / `daily`).
- **Incomplete History Handling:** In Phase 8, only bounded in-memory session history exists. Rules must flag incomplete/partial coverage and **must not** claim reliable full-day or full-month budget violations until Phase 9 SQLite persistence is implemented.

### C. Voltage Anomaly (`voltage_anomaly`)
- **Scope:** `appliance` or `household` (per reading `voltage_v`).
- **Unit:** `V`.
- **Condition:** `voltage_v < min_voltage_v` or `voltage_v > max_voltage_v` (`min_voltage_v < max_voltage_v`).
- **Missing/Invalid Voltage:** Skipped by voltage rules and routed to `data_quality` evaluation instead (never treated as `0 V`).
- **Confirmation:** Supports optional `min_consecutive_readings` to distinguish brief transients from persistent sags/swells.
- **Important Note:** This project does **not** hardcode universal safe-voltage regulatory limits. All voltage limits are **configurable demonstration settings** that must be verified against the actual installation specification before real hardware use.

### D. Abnormal Appliance Usage (`abnormal_usage`)
- **Realistic Scope (No ML):** Deterministic, transparent rule-based checks only — e.g.:
  - Appliance remaining `ON` continuously beyond a configured duration (`min_duration_s`).
  - Sudden power step increase exceeding a configured ratio/delta above a short in-session rolling mean.
- **Explicit Exclusion:** Machine learning, predictive fault diagnosis, and statistical anomaly detection are **out of scope** for Phase 8.

### E. Sensor & Data-Quality Issues (`data_quality`)
- **Distinct from Electrical Alerts:** Always categorized separately so hardware/collection faults are never confused with electrical overloads.
- **Conditions Covered:**
  - Missing readings / stale simulation data (`age_s > 3 × refresh_interval_s`).
  - Invalid / rejected readings (`CollectionResult.rejected_readings`).
  - Collection / provider exceptions (`CollectionResult.errors`, `status == "failed"`).
  - Power calculation errors (`PowerBatchResult.errors`).
- **De-duplication:** One active alert per `(rule_id, target_id)` for a continuing failure condition.

---

## 4. Severity Levels

| Severity | Intended Meaning | Example Use |
| :--- | :--- | :--- |
| `INFO` | Informational milestone or minor deviation worth noting; no immediate concern | Session energy target approached, informational usage duration |
| `WARNING` | Abnormal or elevated condition needing user attention | Elevated power draw, minor voltage drift outside demo band, stale data |
| `CRITICAL` | Severe configured limit breach or persistent failure requiring immediate review | Configured critical overload threshold, severe voltage excursion, repeated collection failure |

- Severity is **explicitly assigned per rule** (never assumed `CRITICAL` for every threshold breach).
- Two rules with different thresholds/severities (e.g., `WARNING` at 1500 W and `CRITICAL` at 2500 W) may coexist independently.

---

## 5. Alert Rule Configuration Design

Each proposed `AlertRule` (planned for Task 2 — **not implemented yet**) contains:

| Field | Required | Type / Values | Validation Rule |
| :--- | :--- | :--- | :--- |
| `rule_id` | Yes | non-empty `str` | Unique across rule set; stripped |
| `name` | Yes | non-empty `str` | Human-readable label |
| `category` | Yes | `high_power` / `high_energy` / `voltage_anomaly` / `abnormal_usage` / `data_quality` | Must match allowed enum |
| `enabled` | Yes | `bool` | Default `True` |
| `scope` | Yes | `household` / `appliance` | `appliance` requires valid `target_device_id` (or `"*"` wildcard for all devices) |
| `target_device_id` | Conditional | `str \| None` | Required if `scope == "appliance"`; must be `None` if `scope == "household"` |
| `threshold` | Conditional | finite `float >= 0` | Required for single-threshold rules (`high_power`, `high_energy`, `abnormal_usage`) |
| `min_value` / `max_value` | Conditional | finite `float >= 0` | Required for `voltage_anomaly`; `min_value < max_value` |
| `unit` | Yes | `W`, `kW`, `kWh`, `V`, `s`, `count` | Must match `category` |
| `operator` | Yes | `>`, `>=`, `<`, `<=`, `outside_range` | `outside_range` only for range rules (`voltage_anomaly`) |
| `severity` | Yes | `INFO` / `WARNING` / `CRITICAL` | Case-sensitive enum |
| `min_consecutive_readings` | Optional | `int >= 1` | Default `1` |
| `min_duration_s` | Optional | finite `float >= 0` | Default `0.0` |
| `cooldown_s` | Optional | finite `float >= 0` | Default `0.0` (must be finite nonnegative) |

---

## 6. Alert Lifecycle & Duplicate Suppression

### 6.1 State Machine
```mermaid
stateDiagram-v2
    [*] --> Clear: No violation
    Clear --> Pending: Violation detected (sustained check not yet met)
    Pending --> Clear: Reading recovers before threshold duration/count
    Pending --> Active: Threshold duration / count met
    Clear --> Active: Immediate violation (min_consecutive=1, min_duration=0)
    Active --> Active: Repeated violation (updates last_seen_at, peak_value, count)
    Active --> Acknowledged: User acknowledges alert
    Acknowledged --> Acknowledged: Repeated violation (remains active, rule still runs)
    Active --> Resolved: Condition returns to normal
    Acknowledged --> Resolved: Condition returns to normal
    Resolved --> Active: Condition recurs after cooldown expires
    Resolved --> [*]: Retained in bounded history
```

### 6.2 Key Guarantees
- **Acknowledgement Semantics:** Marking an alert `acknowledged` records user awareness only. It does **not** disable the rule, does **not** resolve the alert while the condition persists, and does **not** imply the electrical condition is safe.
- **Automatic Resolution:** Triggered when a subsequent valid measurement for the same `(rule_id, target_id)` returns within normal bounds (respecting hysteresis if configured later).
- **Duplicate Suppression:** At most **one active (or acknowledged-active) alert instance** per `(rule_id, target_id)`. Repeated violating samples update that single alert instance's `last_seen_at`, `measured_value`, `peak_value`, and `occurrence_count`.
- **Cooldown:** After resolution, a `cooldown_s` window prevents immediate re-triggering for brief flickering around a threshold.
- **Device Isolation:** Independent state is tracked per `(rule_id, target_id)` so an alert on `sim-heater-01` never suppresses an alert on `sim-led-bulb-01`.
- **Alert Instance vs. Evaluation Event:** An **alert instance** represents one continuous episode; repeated violating samples are **evaluation events** rolled into that instance's metadata.

---

## 7. Integration Architecture

Adapted to the actual Phase 2–7 pipeline:

```text
VirtualHomeSimulator
  → VirtualSimulatorProvider
  → DataCollectionManager (CollectionResult: valid, rejected, errors, freshness)
  → PowerCalculationSink
      ├── [original readings] → downstream sink (e.g., MqttMeasurementSink) [unchanged]
      ├── [PowerBatchResult] → EnergyCalculationProcessor → EnergyCalculator
      └── [validated readings + PowerBatchResult + EnergyCalculationResults + CollectionResult]
            → AlertEvaluationEngine (planned: backend/alerts/engine.py)
            → AlertLifecycleManager (planned: backend/alerts/manager.py)
            → LocalSimulationDataProvider (read-only accessors)
            → Streamlit Dashboard (planned: Alerts page / status indicators)
```

- **Zero Impact on MQTT / Calculations:** Alert evaluation runs as a side-effect consumer / observer; exceptions are caught and logged so collection and calculation pipelines never fail due to an alert rule error.
- **Future Hardware Compatibility:** Because evaluation consumes standard `PowerCalculationResult`, `EnergyCalculationResult`, `CollectionResult`, and `source` fields, future ESP32/PZEM readings (`source="hardware"`) work unchanged.

---

## 8. Dashboard Presentation Requirements (Planned — Not Yet Built)

- Dedicated **Alerts** page (or compact summary badge on **Overview** linking to Alerts).
- Sections:
  - Active & Acknowledged Alerts list (with **Acknowledge** button per active alert).
  - Bounded Alert History table (resolved alerts visually distinct from active alerts).
- Displayed fields: Severity label, Rule Name, Category, Target Device / Household, Source tag (`simulation` / `firmware_mock` / `hardware`), Measured Value vs. Threshold, First Detected & Last Seen UTC timestamps, Status (`active` / `acknowledged` / `resolved`), and plain-English Description.
- **Empty State:** Explicit `"No active alerts"` / `"No alert history yet"` message (never fake entries).
- **Safety:** No raw stack traces or internal exception dumps in the UI.

---

## 9. Storage & Persistence Boundaries (Phase 8 vs. Phase 9)

- **Phase 8 (Session-Scoped In-Memory Only):**
  - Retains active alerts, per-`(rule_id, target_id)` pending/cooldown state, and a bounded resolved alert history (e.g., `collections.deque(maxlen=200)`).
  - All alert state resets when the Streamlit session or Python process restarts.
- **Phase 9 (Future SQLite Persistence):**
  - Introduces an `alerts` table (and optional `alert_rules` configuration persistence) behind a repository interface so `AlertLifecycleManager` can swap from in-memory to SQLite without changing detection rules or UI pages.
- **No Database in Task 1:** No SQLite schema or persistence code is added in Phase 8.

---

## 10. Planned Testing Strategy (Deterministic, No Real-Time Sleeps)

| Area | Planned Coverage |
| :--- | :--- |
| Rule Validation | Missing thresholds, negative/`NaN`/`Inf` values, `min >= max` voltage range, unsupported units, duplicate `rule_id`, invalid severity, incompatible scope/category |
| High Power | Boundary (`>` vs. `>=`), per-appliance & household scope, sustained duration / consecutive count |
| High Energy | Valid `integrated` delta summation, exclusion of `initialized`/`skipped`, incomplete-history notice |
| Voltage Anomaly | Below min, above max, in-range recovery, missing/invalid voltage routed to `data_quality` |
| Data Quality | Stale data, rejected readings, collection failure, power calculation error |
| Lifecycle & Suppression | Duplicate suppression, `peak_value`/`occurrence_count` updates, acknowledgement keeping rule active, auto-resolution, cooldown gating, reactivation after cooldown, multi-device isolation |
| Dashboard | Empty state, active vs. resolved display, no stack trace exposure (non-blocking tests per `DASH-001`) |
| Regression | Full Phase 1–7 test suite remains green (`258+` passing) |

---

## 11. Known Design Limitations & Unresolved Questions

1. **No Default Regulatory Thresholds:** Project does not assume universal household power or safe-voltage limits; demonstration defaults (if added in Task 2) must be explicitly labeled as illustrative and configurable.
2. **Partial Session History:** Daily/monthly `high_energy` alerts cannot be considered authoritative until Phase 9 SQLite persistence exists.
3. **Manual Dashboard Refresh (`DASH-002`):** Because UI refresh is manual/on-demand, alerts are evaluated when samples are collected (not on a background daemon timer).
## 12. Task 2 Implementation Summary (`backend/alerts/`)

- **`backend/alerts/models.py`:** `AlertValidationError`, `AlertCategory`, `AlertSeverity`, `AlertStatus`, `AlertScope`, `AlertOperator`, `ALLOWED_UNITS_BY_CATEGORY`, `ALLOWED_SOURCES`, UTC/numeric validation helpers, and frozen `Alert` dataclass with deterministic `to_dict()` / `from_mapping()` serialization (ISO 8601 UTC `Z`, status/timestamp consistency checks).
- **`backend/alerts/config.py`:** Frozen `AlertRule` dataclass supporting all category-specific threshold/range validations, optional recovery hysteresis (`recovery_threshold` for single-threshold rules; `min_value < recovery_min_value < recovery_max_value < max_value` for `voltage_anomaly`), `validate_rule_set()` duplicate-ID check, `to_dict()` / `from_mapping()`, and empty `DEFAULT_ALERT_RULES: tuple[AlertRule, ...] = ()`.
- **`backend/alerts/__init__.py`:** Clean public exports with zero circular imports.
- **Approved Design Decisions Applied:**
  1. Empty default rule list (no arbitrary electrical thresholds enabled automatically).
  2. Dedicated 6th **Alerts** dashboard page planned for later task (plus compact active-alert summary on Overview).
  3. Optional recovery hysteresis fields included in `AlertRule` and consumed by Task 3 detection engine.
  4. Bounded in-memory/session-scoped state for Phase 8; no database persistence or external notifications.

## 13. Task 3 Implementation Summary (`backend/alerts/detection.py`)

- **Public API:** `DetectionOutcome` (`TRIGGERED`, `PENDING`, `HOLDING`, `CLEARED`), frozen `DetectionResult`, and `AlertDetectionEngine(rules=DEFAULT_ALERT_RULES)` exposing `.rules`, `.evaluate(...)`, and `.reset()`.
- **Supported Categories:**
  - `high_power` & `abnormal_usage`: appliance/household active power (`W`/`kW`, `>`/`>=`/`<`/`<=`). *Limitation:* rolling-baseline ratio and continuous-ON duration checks require rule fields not present in current `AlertRule`.
  - `high_energy`: strictly consumes `status == "integrated"` `EnergyCalculationResult` records, deduplicated by `(device_id, normalized_utc_timestamp)`; instantaneous power never triggers energy rules.
  - `voltage_anomaly`: evaluates finite `voltage_v` against `outside_range` with optional inner recovery band; missing/invalid voltages are ignored safely.
  - `data_quality`: evaluates real `CollectionResult` errors/rejections, `PowerBatchResult.errors`, and optional `data_age_s` freshness.
- **Consecutive, Duration, Hysteresis & Guards:** Independent per-`(rule_id, target_id)` state tracks consecutive counts (reset on recovery), timestamp-based `violation_duration_s`, duplicate/out-of-order rejection (`timestamp <= last_timestamp`), and hysteresis `HOLDING` vs. `CLEARED`.
- **Scope Boundary:** No live pipeline integration, dashboard Alerts page, MQTT alert publishing, or SQLite persistence yet.

## 14. Task 4 Implementation Summary (`backend/alerts/lifecycle.py`)

- **Public API:** `DEFAULT_HISTORY_LIMIT = 200` and `AlertLifecycleManager(rules=DEFAULT_ALERT_RULES, history_limit=200)` exposing `.history_limit`, `.suppressed_count`, `.active_alerts()`, `.history()`, `.process(detection)`, `.process_batch(detections)`, `.acknowledge(alert_id, acknowledged_by, timestamp=None)`, and `.reset()`.
- **Active Identity & Updates:** Keyed by `(rule_id, target_id)`. At most one `ACTIVE` or `ACKNOWLEDGED` alert exists per key; repeated `TRIGGERED` detections replace the immutable `Alert` with updated `last_seen_at`, `measured_value`, `peak_value`, `occurrence_count`, and `description`, preserving `first_detected_at` and acknowledgement metadata. `PENDING` creates nothing; `HOLDING` updates `last_seen_at`/`measured_value`/`peak_value` only if active.
- **Acknowledgement:** Validates non-empty ID/actor and UTC timestamp; keeps alert active (`ACKNOWLEDGED`), is idempotent on repeat calls, raises `KeyError` for unknown IDs, and raises `AlertValidationError` for resolved alerts.
- **Resolution & Cooldown:** `CLEARED` resolves a matching active/acknowledged alert (setting `resolved_at`), moves it to bounded `deque(maxlen=history_limit)` history, and records cooldown start. Post-resolution triggers within `rule.cooldown_s` (defaults safely to `0.0` if rule unknown) are suppressed and counted in `suppressed_count`; active updates are never blocked by cooldown.
- **Storage Limitation:** Strictly in-memory only; SQLite persistence is deferred to Phase 9.

## 15. Task 5 Implementation Summary (Dashboard Alert Integration)

- **Provider Integration (`dashboard/data_provider.py`):** `LocalSimulationDataProvider` accepts optional `alert_rules` (defaults to empty `DEFAULT_ALERT_RULES = ()`) and constructs one `AlertDetectionEngine` and one `AlertLifecycleManager` using the exact same validated rule collection. Each eligible sample cycle invokes `_evaluate_alerts()` once after collection/power/energy processing (no rerun duplication). Alert evaluation exceptions are caught, logged, and surfaced via `alert_error` without interrupting collection.
- **Session Ownership (`dashboard/state.py`):** Preserves the alert engine and lifecycle manager inside the session-scoped provider across all 6 pages and reruns.
- **6th Dashboard Page (`dashboard/pages/alerts.py`):** Registered in `dashboard/app.py` and `dashboard/config.py` (`PAGE_LABELS`). Displays severity metrics, empty-rules explanation, active/acknowledged alerts with **Acknowledge** button (`dashboard_user`), and bounded resolved alert history (no fabricated demo alerts).
- **Overview Summary (`dashboard/pages/overview.py`):** Displays compact active/critical/warning/info alert counts (or empty/no-rules note) linking users to the **Alerts** page.
