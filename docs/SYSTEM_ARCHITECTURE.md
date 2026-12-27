# System Architecture

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Phase 9, Task 4 – Default SQLite Persistence & Startup Energy Recovery Integrated (`328/328` tests passing; `dashboard/state.py` creates `PersistenceCoordinator()` by default; cost/alert persistence & historical UI pending Task 5)

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart LR
    subgraph EDGE_HW["Edge Layer — Physical Hardware"]
        SENS["AC Sensors\n(Voltage & Current)"]
        ESP["ESP32 Microcontroller\n(Sampling & MQTT Client)"]
        SENS --> ESP
    end

    subgraph EDGE_SIM["Edge Layer — Virtual Simulation"]
        SIM["Virtual Sensor Simulator\n(Python Load Profiles)"]
    end

    subgraph BROKER_LAYER["Messaging Layer"]
        MQTT["MQTT Broker\n(Pub/Sub Topic Router)"]
    end

    subgraph BACKEND["Python Backend Layer"]
        ING["MQTT Subscriber &\nPayload Validator"]
        CALC["Electrical Calculation\n& Cost Engine"]
        ALERT["Alert Generation\nSystem"]
        DB_SVC["Database Access\nLayer"]
    end

    subgraph STORAGE["Persistence Layer"]
        SQLITE[("SQLite Database\n(Telemetry, Energy, Alerts, Config)")]
    end

    subgraph UI["Presentation Layer"]
        DASH["Web Dashboard\n(Real-Time & Historical Views)"]
    end

    ESP -->|"JSON (source: hardware)"| MQTT
    SIM -->|"JSON (source: simulation)"| MQTT
    MQTT --> ING
    ING --> CALC
    CALC --> ALERT
    CALC --> DB_SVC
    ALERT --> DB_SVC
    DB_SVC --> SQLITE
    SQLITE --> DASH
    MQTT -.->|"Optional Live Stream"| DASH
```

---

## 2. Architectural Layers & Modules

The system is intentionally modular so that **Physical Hardware** and **Virtual Simulation** share the exact same downstream MQTT, calculation, storage, alerting, and visualization pipeline.

| Layer | Planned Module | Core Responsibilities | Status |
| :--- | :--- | :--- | :--- |
| **Edge — Hardware** | ESP32 Firmware | Read voltage/current sensors via `IEnergySensor`, tag `source: "hardware"` (or `"firmware_mock"` via `MockPzemSensor`), publish JSON over Wi-Fi to MQTT | Interface & Mock Created (`arduino_code/`, Phase 2 Task 3; physical HW unavailable, uncompiled) |
| **Edge — Simulation** | Virtual Sensor Simulator | Generate realistic synthetic home electrical signals with appliance profiles and noise, tag `source: "simulation"` | **Implemented** (`python_simulation/`, Phase 2) |
| **Collection** | Data Collection Manager | Abstract `SensorDataProvider`, coordinate multi-device cycles, reuse `validate_measurement()`, hand off via `MeasurementSink` | **Implemented** (`python_simulation/collection/`, Phase 3 Task 2; JSON/MQTT deferred) |
| **Messaging** | MQTT Broker | Decouple producers and consumers, manage QoS, retain last device status, handle LWT disconnect notifications | Planned (Phase II) |
| **Backend — Serialization & MQTT Pub** | JSON Serializer & Paho v2 Publisher | Validate & convert readings to canonical UTF-8 JSON; publish to `{prefix}/{source}/{device_id}/telemetry` via `MqttMeasurementSink` | **Implemented** (`backend/mqtt/{serialization,client}.py`, Phase 3 Tasks 3–4) |
| **Backend — Ingestion** | MQTT Subscriber & Receiver | Subscribe to `smarthome/energy/+/+/telemetry`, verify topic/payload identity, reject duplicates/out-of-order, forward validated readings to sink | **Implemented** (`backend/mqtt/subscriber.py`, Phase 3 Task 5) |
| **Backend — Calculations** | Power Calculator, Processor & Analysis | Derive $S$, $P$, $Q$, $PF$ and indicative PF analysis without altering the 10-field MQTT schema | **Implemented** (`backend/calculations/{power_calculator,processor,analysis}.py`, Phase 4) |
| **Backend — Energy** | Energy Calculator, Processor & Analysis | Per-device trapezoidal kWh accumulation, household aggregation, and UTC hourly/daily summaries | **Implemented** (`backend/calculations/{energy_calculator,energy_processor,energy_analysis}.py`, Phase 5) |
| **Backend — Cost** | Tariff, Cost Estimator & Period Analysis | Configurable flat-rate `Decimal` tariff (INR default), per-appliance/household cost & UTC daily/monthly/custom summaries | **Implemented** (`backend/calculations/{tariff,cost_calculator,cost_analysis}.py`, Phase 6 Tasks 2–4) |
| **Backend — Alerting** | Alert Generation Engine | Evaluate thresholds, spikes, and sustained-load rules; apply cooldown; emit structured alert events | Planned (Phase VI) |
| **Persistence** | SQLite Repository | Manage database schema, parameterized inserts, time-range aggregations, alert storage, and configuration persistence | Planned (Phase V) |
| **Presentation** | Monitoring Dashboard | Streamlit + Plotly UI consuming backend results via `DashboardDataProvider` (`simulation` / `firmware_mock` / `hardware` badged) | **Designed** (`dashboard/`, Phase 7 Task 1; not implemented yet) |

---

## 3. Common Sensor Data Specification

Both the **Virtual Simulation** (`"source": "simulation"`) and **Physical ESP32 Hardware** (`"source": "hardware"`) implementations must emit measurements conforming to this unified schema:

| Field | Data Type | Unit / Values | Required | Validation Rule |
| :--- | :--- | :--- | :--- | :--- |
| `device_id` | `string` | e.g., `sim-node-01`, `esp32-node-01` | Yes | Non-empty identifier string |
| `timestamp` | `string` | ISO 8601 UTC (e.g., `2026-12-27T05:30:00Z`) | Yes | Valid UTC timestamp format |
| `voltage_v` | `float` | Volt (`V`) | Yes | `> 0.0` (typical AC range `80–260 V`) |
| `current_a` | `float` | Ampere (`A`) | Yes | `>= 0.0` (within sensor limit `0–100 A`) |
| `active_power_w` | `float` | Watt (`W`) | Yes | `>= 0.0` |
| `energy_kwh` | `float` | Kilowatt-hour (`kWh`) | Yes | `>= 0.0`, monotonically non-decreasing per session/register |
| `power_factor` | `float` | Unitless | Yes | `0.0 <= power_factor <= 1.0` |
| `frequency_hz` | `float` | Hertz (`Hz`) | Yes | `> 0.0` (typical `45–65 Hz`) |
| `appliance_status` | `string` | `"ON"` or `"OFF"` | Yes | Must strictly match one of the two allowed state literals |
| `source` | `string` | `"simulation"`, `"firmware_mock"`, or `"hardware"` | Yes | Must strictly match one of the three allowed source literals |

---

## 4. Key Design Principles

1. **Source Transparency:** Every reading carries an explicit `source` attribute (`simulation` or `hardware`) end-to-end—from edge payload to SQLite row to dashboard UI.
2. **Loose Coupling:** Producers communicate solely via MQTT; the backend and dashboard do not depend on whether data comes from hardware or simulation.
3. **Deterministic Calculations:** Electrical formulas and billing logic live in isolated, testable Python functions.
4. **Local-First Persistence:** SQLite provides zero-configuration, portable storage suited for single-node smart home deployments.
5. **Configuration-Driven:** Broker host/port, tariff rates, simulation intervals, and alert thresholds are externalized into configuration rather than hardcoded.

---

## 5. Project Directory Organization

The repository is organized into clear, decoupled directories supporting both virtual simulation and physical ESP32 hardware implementations:

| Directory / File | Responsibility |
| :--- | :--- |
| `arduino_code/` (`src/`, `include/`) | Physical ESP32 firmware and pin/sensor headers (`source: hardware`) |
| `python_simulation/` (`sensors/`, `appliances/`) | Virtual electrical sensor generators and household appliance load profiles (`source: simulated`) |
| `backend/mqtt/` | Eclipse Mosquitto MQTT client (publish/subscribe) and payload validation |
| `backend/calculations/` | Active power, kWh accumulation, and electricity cost estimation modules |
| `backend/alerts/` | Configurable threshold, spike, and voltage anomaly detection engine |
| `backend/database/` | SQLite database schema management, persistence, and query helpers |
| `dashboard/` (`components/`, `pages/`) | Streamlit monitoring UI, KPI cards, source badges, and Plotly historical charts |
| `config/` | Runtime configuration files and templates |
| `data/` (`sample/`) | Local SQLite runtime database storage (gitignored) and optional fixture location |
| `outputs/` (`reports/`) | Generated reports and exports (runtime outputs gitignored) |
| `images/` | Screenshots, diagrams, and README visual assets |
| `circuit_diagram/` | ESP32 hardware schematics and wiring diagrams |
| `tests/` (`unit/`, `integration/`) | Automated unit and end-to-end integration tests |
| `scripts/` | Setup, automation, and utility scripts |
| `docs/` | Complete technical documentation (ALL CAPS naming convention) |
| `.env.example` | Environment variable template (no real secrets) |
| `.gitignore` | Excludes secrets, virtual environments, caches, runtime DBs, logs, and build artifacts |
| `requirements.txt` | Python dependency manifest (currently empty pending installation) |
| `README.md` | Public project overview and quick-navigation guide |
| `LICENSE` | MIT License (Copyright 2026 Akash Das) |

---

## 6. Document Cross-References

- Data flow & sequence diagrams: [DATA_FLOW_AND_COMMUNICATION.md](DATA_FLOW_AND_COMMUNICATION.md)
- Hardware edge details: [HARDWARE_AND_CIRCUIT_DESIGN.md](HARDWARE_AND_CIRCUIT_DESIGN.md)
- Simulation edge details: [VIRTUAL_SENSOR_SIMULATION.md](VIRTUAL_SENSOR_SIMULATION.md)
- MQTT contract: [MQTT_PROTOCOL_SPECIFICATION.md](MQTT_PROTOCOL_SPECIFICATION.md)
- Database design: [DATABASE_DESIGN.md](DATABASE_DESIGN.md)
