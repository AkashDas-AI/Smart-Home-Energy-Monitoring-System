# Data Flow and Communication

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Phase 7 – Dashboard Integration **Completed** (End-to-end simulation, MQTT pub/sub, calculations, and broker-free local Streamlit dashboard implemented)

---

## 1. End-to-End Planned Telemetry Pipeline

```mermaid
flowchart LR
    PROV["Virtual Sensor Provider\n(Phase 2: VirtualHomeSimulator)\n[Implemented]"]
    MGR["Data Collection Manager\n[Designed — Planned]"]
    VAL["Measurement Validation\n(validate_measurement)\n[Implemented]"]
    SER["JSON Serialization\n[Planned — Later Phase 3]"]
    PUB["MQTT Publisher\n[Planned — Later Phase 3]"]
    BRK["Eclipse Mosquitto\nMQTT Broker\n[Planned — Later Phase 3]"]
    SUB["MQTT Subscriber\n[Planned — Later Phase 3]"]

    PROV --> MGR
    MGR --> VAL
    VAL -->|"MeasurementSink handoff"| SER
    SER --> PUB
    PUB --> BRK
    BRK --> SUB
```

### Stage Status Breakdown
| Stage | Component | Status |
| :--- | :--- | :--- |
| Virtual Edge Generation | `VirtualHomeSimulator`, `VirtualEnergySensor` | **Implemented** (Phase 2) |
| Validation Rules | `python_simulation/sensors/measurement_validator.py` | **Implemented** (Phase 2) |
| Provider & Collection Engine | `SensorDataProvider`, `VirtualSimulatorProvider`, `DataCollectionManager`, `CollectionConfig`, `CollectionResult`, `MeasurementSink`, `InMemorySink` | **Implemented** (`python_simulation/collection/`, Phase 3 Task 2; `65/65` tests passing) |
| JSON Serialization | `backend/mqtt/serialization.py` (`serialize_measurement`, `serialize_measurements`, `deserialize_measurement`) | **Implemented** (Phase 3 Task 3; broker-independent) |
| MQTT Publisher & Sink | `backend/mqtt/client.py` (`MqttConfig`, `MqttPublisher`, `MqttMeasurementSink`, `build_telemetry_topic`) | **Implemented** (Phase 3 Task 4; verified with mocked tests + live local Mosquitto) |
| MQTT Subscriber & Receiver | `backend/mqtt/subscriber.py` (`MqttSubscriber`, `SubscriberConfig`, `MeasurementReceiver`, `ReceiverStats`) | **Implemented** (Phase 3 Task 5; verified with mocked tests + live local Mosquitto E2E) |
| Power Calculation Module | `backend/calculations/{power_calculator,processor,analysis}.py` (`calculate_power`, `PowerCalculationProcessor`, `PowerCalculationSink`, `analyze_power`) | **Implemented** (Phase 4; exposes derived results separately without altering MQTT payload) |
| Energy Calculation & Analysis | `backend/calculations/{energy_calculator,energy_processor,energy_analysis}.py` | **Implemented** (Phase 5; per-device energy, household aggregation & UTC summaries; MQTT schema unchanged) |
| Cost Estimation & Tariffs | `backend/calculations/{tariff,cost_calculator,cost_analysis}.py` | **Implemented** (Phase 6 Tasks 2–4; `Decimal` arithmetic, `ROUND_HALF_UP`, UTC period summaries) |
| Streamlit Dashboard & Analytics | `dashboard/` (`LocalSimulationDataProvider`, `state.py`, `analytics.py`, 5 Streamlit + Plotly pages) | **Implemented** (Phase 7 Completed; broker-free local simulation, manual/on-demand refresh, `st.session_state`, UTC grouping) |
| Alert Generation System | `backend/alerts/` + `dashboard/pages/alerts.py` + `LocalSimulationDataProvider` | **Completed** (Phase 8; empty default rules, non-blocking evaluation, 6th **Alerts** page + Overview summary; SQLite deferred to Phase 9) |
| SQLite Persistence | `backend/database/` (`PersistenceCoordinator` + 5 repositories) | **Partially Implemented** (Phase 9 Task 4: enabled by default in `dashboard/state.py` via `SQLITE_DB_PATH`, automatic startup energy recovery before first sample; cost/alert persistence & historical UI pending Task 5) | | |

---

## 2. Data Collection Architecture & Interfaces (Phase 3 Task 1 Design)

### 2.1 Component Responsibilities
- **Sensor Data Provider (`SensorDataProvider`):** Abstraction over a measurement source (`VirtualHomeSimulator` today; another provider or bridge later). Prevents the collection manager from depending on individual appliance profile internals.
  - Proposed methods: `list_devices() -> list[str]`, `collect(timestamp: datetime | None) -> list[dict[str, Any]]`, `source_name() -> str`.
- **Data Collection Manager (`DataCollectionManager`):** Coordinates sampling cycles, filters enabled devices, tracks collection interval and consecutive failures, invokes existing `validate_measurement()` with per-device `previous` state, collects `CollectionResult`, and passes valid readings to the downstream handoff.
- **Validation Boundary:** Reuses `validate_measurement()` directly without duplicating any structural, numeric, electrical consistency, source, or energy sequence rules. Invalid measurements never pass downstream and are never silently modified.
- **Measurement Handoff (`MeasurementSink`):** Minimal callback/protocol (`handle(readings: list[dict[str, Any]]) -> None`) isolating collection logic from future JSON serialization and MQTT publishing.

### 2.2 Proposed Configuration Model (`CollectionConfig`)
| Parameter | Type | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `interval_s` | `float` | `2.0` | Target seconds between collection cycles |
| `enabled_devices` | `tuple[str, ...] \| None` | `None` | Optional allowlist of `device_id` values (`None` = all) |
| `max_consecutive_failures` | `int` | `5` | Consecutive failed cycles before clean session stop |
| `invalid_reading_policy` | `"skip" \| "stop_cycle"` | `"skip"` | Whether an invalid reading is skipped or aborts the cycle |
| `log_level` | `str` | `"INFO"` | Logging verbosity for collection events |

### 2.3 Proposed Result / Status Model (`CollectionResult`)
- `cycle_timestamp` (`str`, ISO 8601 UTC)
- `collected_count` (`int`)
- `valid_readings` (`list[dict[str, Any]]`)
- `rejected_readings` (`list[tuple[str, tuple[str, ...]]]`) — device ID + validation errors
- `errors` (`list[str]`) — provider or cycle-level exceptions
- `consecutive_failures` (`int`)
- `status` (`"ok" | "partial" | "failed" | "stopped"`)

### 2.4 Implemented Module Organization
- `python_simulation/collection/__init__.py` — Public exports for the collection package.
- `python_simulation/collection/provider.py` — `SensorDataProvider` protocol and `VirtualSimulatorProvider` adapter.
- `python_simulation/collection/collector.py` — `CollectionConfig`, `CollectionResult`, `MeasurementSink`, `InMemorySink`, and `DataCollectionManager`.
- `backend/mqtt/` — Future JSON serialization, MQTT publisher, and MQTT subscriber *(not implemented yet)*.

---

## 3. Collection Behaviour & Error-Handling Decisions

| Scenario | Intended Behaviour |
| :--- | :--- |
| **Start Session** | Initialize provider, validate `CollectionConfig`, reset `consecutive_failures = 0`, mark session running |
| **Request Measurements** | Call `provider.collect(ts_utc)` once per cycle |
| **Multi-Device Collection** | Collect batch for all devices, filter by `enabled_devices` if configured |
| **Validation** | Validate each reading via `validate_measurement(reading, previous=last_valid.get(device_id), expected_source=provider.source_name())` |
| **Invalid Measurement** | Record in `rejected_readings` and log warning; never mutate or forward downstream. Under `"skip"`, other valid devices still proceed (`status="partial"`); under `"stop_cycle"`, abort cycle (`status="failed"`) |
| **Duplicate / Out-of-Order Timestamp** | Rejected by `validate_measurement()` using `previous` reading state; `last_valid` is not overwritten |
| **Unavailable Sensor / Provider Exception** | Catch exception, record in `errors`, increment `consecutive_failures`; stop session cleanly once `max_consecutive_failures` is reached |
| **Stop Session** | Exit loop cleanly, record final status, flush/close optional downstream sink |

---

## 4. Data Direction Summary (Target Architecture)

| From | To | Protocol / Mechanism | Data Format | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Virtual Simulator (`simulation`) | Data Collection Manager | In-process Python call (`SensorDataProvider`) | `dict` (common schema) | Implemented source; manager planned |
| Data Collection Manager | Measurement Validator | Direct call (`validate_measurement`) | `dict` → `ValidationResult` | Reuses Phase 2 validator |
| Data Collection Manager | JSON Serializer / MQTT Publisher | `MeasurementSink` handoff | List of validated `dict` | Planned (later Phase 3) |
| ESP32 (`hardware` / `firmware_mock`) | MQTT Broker | MQTT over TCP (Wi-Fi) | JSON payload | Future hardware path |
| MQTT Broker | Python Backend | MQTT Subscribe | JSON payload | Planned (later Phase 3) |
| Python Backend | SQLite Database | Local SQL (`sqlite3`) | Relational rows | Planned (Phase 9) |
| Dashboard Data Adapter & UI | `dashboard/` (`LocalSimulationDataProvider`, `state.py`, Streamlit + Plotly pages) | **Implemented** (Phase 7 Task 3; broker-free local simulation, `st.session_state`, monotonic sampling gate) |

---

## 5. Fault & Backpressure Notes
- **Broker Disconnect (future):** Reconnection with backoff and LWT (`online`/`offline`) status topics.
- **Database Locking (future Phase 9):** SQLite WAL mode and short write transactions.
- **Timestamp Gaps:** Enforced both in `VirtualEnergySensor` and `validate_measurement()` via `max_integration_gap_s`.
