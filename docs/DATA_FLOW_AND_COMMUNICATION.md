# Data Flow and Communication

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Design Baseline (Pre-Execution)

---

## 1. End-to-End Data Flow

Electrical readings move through five logical stages from source to user display:

1. **Acquisition (Edge):** Either the physical PZEM-004T V3 + ESP32 (`hardware`, future), the firmware mock adapter (`firmware_mock`, created in `arduino_code/` in Phase 2 Task 3), or the Python Virtual Sensor Simulator (`simulation`, implemented in `python_simulation/` in Phase 2 Task 2) produce the common electrical measurements (`device_id`, `timestamp`, `voltage_v`, `current_a`, `active_power_w`, `energy_kwh`, `power_factor`, `frequency_hz`, `appliance_status`, `source`).
2. **Validation & Transport (Pre-MQTT / MQTT):** Readings are validated against structural, numeric (`NaN`/`Inf`/operating bounds), `P = V × I × PF` consistency, `OFF` zero-load, allowed `source` (`simulation`/`firmware_mock`/`hardware`), and sequential energy monotonicity rules (`python_simulation/sensors/measurement_validator.py` and C++ `EnergyMeasurement::is_valid()`). In Phase 3, validated readings will be serialized to JSON and published to Eclipse Mosquitto.
3. **Ingestion & Calculation (Python Backend):** The MQTT subscriber receives the message, validates required fields and numeric bounds, updates the cumulative kWh accumulator, and computes estimated electricity cost.
4. **Persistence & Alerting:** Validated telemetry and computed values are written to SQLite. In parallel, the Alert Generation System checks active rules and persists any triggered alert events.
5. **Visualization (Dashboard):** The dashboard queries SQLite for historical graphs, aggregated totals, and alert logs, and refreshes live KPI cards at the configured interval (or via direct live stream updates).

---

## 2. Sequence Diagram (Telemetry Pipeline)

```mermaid
sequenceDiagram
    participant SRC as Data Source (ESP32 or Simulator)
    participant BRK as MQTT Broker
    participant SUB as Python Backend Subscriber
    participant CALC as Calc & Cost Engine
    participant ALT as Alert Engine
    participant DB as SQLite Database
    participant UI as Dashboard

    SRC->>BRK: PUBLISH telemetry JSON (source, device_id, V, I, P, PF, ts)
    BRK->>SUB: Forward message (QoS configured)
    SUB->>SUB: Validate JSON schema & value bounds
    alt Invalid payload
        SUB-->>SUB: Log warning & discard (increment error counter)
    else Valid payload
        SUB->>CALC: Pass normalized reading
        CALC->>CALC: Compute delta kWh & estimated cost
        CALC->>DB: INSERT telemetry reading & update energy summary
        CALC->>ALT: Evaluate consumption rules
        opt Threshold / Anomaly exceeded
            ALT->>DB: INSERT alert record (with cooldown check)
        end
    end
    loop Periodic / Live Refresh
        UI->>DB: Query latest reading, historical range & alerts
        DB-->>UI: Return tagged records (simulation / hardware)
    end
```

---

## 3. Data Direction Summary

| From | To | Protocol / Mechanism | Data Format | Notes |
| :--- | :--- | :--- | :--- | :--- |
| AC Sensors | ESP32 | Analog (ADC) / UART (sensor-dependent) | Voltage/Current signal or digital registers | Physical hardware path only |
| ESP32 | MQTT Broker | MQTT over TCP (Wi-Fi) | JSON payload | Tagged `"source": "hardware"` |
| Virtual Simulator | MQTT Broker | MQTT over TCP (localhost/LAN) | JSON payload | Tagged `"source": "simulation"` |
| MQTT Broker | Python Backend | MQTT Subscribe | JSON payload | Validated before storage |
| Python Backend | SQLite Database | Local SQL (`sqlite3` / ORM) | Relational rows | Parameterized queries |
| SQLite Database | Dashboard | Local query / API | Structured records / DataFrames | Filtered by `source` & time range |

---

## 4. Fault & Backpressure Handling Plan

- **Broker Disconnect:** Both ESP32 and Python subscriber will implement reconnection with backoff and LWT status topics (`offline` / `online`).
- **Malformed Payloads:** Validation errors are logged and tracked without crashing the ingestion loop.
- **Database Locking:** SQLite WAL mode and short write transactions will be considered during Phase V to allow concurrent dashboard reads during backend writes.
- **Timestamp Gaps:** kWh accumulation guards against abnormally large `delta_t` gaps after downtime so disconnected periods do not produce phantom energy spikes (see [ELECTRICAL_CALCULATIONS_AND_BILLING.md](ELECTRICAL_CALCULATIONS_AND_BILLING.md)).
