# Smart Home Energy Monitoring System

[![CI](https://github.com/AkashDas-AI/Smart-Home-Energy-Monitoring-System/actions/workflows/ci.yml/badge.svg)](https://github.com/AkashDas-AI/Smart-Home-Energy-Monitoring-System/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![MQTT](https://img.shields.io/badge/MQTT-Paho%20MQTT%20v2-660066?logo=eclipse-mosquitto&logoColor=white)
![Eclipse Mosquitto](https://img.shields.io/badge/Broker-Eclipse%20Mosquitto-3C5280)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Charts-Plotly-3F4F75?logo=plotly&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite%203-003B57?logo=sqlite&logoColor=white)
![Pytest](https://img.shields.io/badge/Tests-Pytest%20332%20Passed-0A9EDC?logo=pytest&logoColor=white)
![ESP32 Roadmap](https://img.shields.io/badge/ESP32-Planned%20Hardware-555555)
![PZEM-004T V3 Roadmap](https://img.shields.io/badge/PZEM--004T%20V3-Planned%20Hardware-555555)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

A modular, virtual-first IoT-based Smart Home Energy Monitoring System built with Python, MQTT, SQLite, Streamlit, and Plotly. It simulates household appliance telemetry, validates electrical readings, calculates active/apparent/reactive power and accumulated energy in kWh using trapezoidal integration, estimates electricity expenses using exact `Decimal` arithmetic, detects configurable threshold and data-quality anomalies, persists time-series and alert lifecycle records in SQLite with restart recovery, and presents live and historical analytics on a six-page web dashboard.

**Project Status: COMPLETED (10/10 Original Phases).** All ten phases of the original roadmap (including Phase 10: GitHub Upload) are complete and published at [github.com/AkashDas-AI/Smart-Home-Energy-Monitoring-System](https://github.com/AkashDas-AI/Smart-Home-Energy-Monitoring-System). All electrical measurements currently come from Python virtual sensor simulation; physical ESP32 and PZEM-004T V3 hardware integration is planned via hardware-independent interfaces and has not been physically tested. No Machine Learning model or external dataset is used. Future enhancements are optional and outside the original ten-phase scope.

---

## Table of Contents

- [Project Overview](#project-overview)
- [Key Features](#key-features)
- [Project Objectives](#project-objectives)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Complete System Data Flow](#complete-system-data-flow)
- [Virtual Sensor Simulation](#virtual-sensor-simulation)
- [MQTT Communication](#mqtt-communication)
- [Electrical Power Calculation](#electrical-power-calculation)
- [Energy Consumption Calculation](#energy-consumption-calculation)
- [Electricity Cost Estimation](#electricity-cost-estimation)
- [Dashboard Features](#dashboard-features)
- [Alert Generation System](#alert-generation-system)
- [SQLite Database and Data Persistence](#sqlite-database-and-data-persistence)
- [Project Screenshots](#project-screenshots)
- [Project Directory Structure](#project-directory-structure)
- [Installation Requirements](#installation-requirements)
- [Environment Setup](#environment-setup)
- [Dependency Installation](#dependency-installation)
- [Configuration Instructions](#configuration-instructions)
- [How to Run the Project](#how-to-run-the-project)
- [How to Run the Tests](#how-to-run-the-tests)
- [GitHub Actions and CI/CD](#github-actions-and-cicd)
- [Technical Documentation References](#technical-documentation-references)
- [Current Limitations](#current-limitations)
- [Future Improvements](#future-improvements)
- [Author Information](#author-information)
- [License](#license)

---

## Project Overview

Residential energy monitoring requires collecting electrical measurements reliably, converting instantaneous power into accumulated energy (kWh), translating consumption into transparent cost estimates, flagging abnormal operating conditions, and preserving historical records across restarts.

This project implements that full software pipeline in a hardware-free, reproducible environment using Python virtual sensor simulation. A strict 10-field measurement contract and `source` tagging (`simulation`, `firmware_mock`, or `hardware`) separate simulated readings from future physical ESP32 and PZEM-004T V3 hardware measurements.

## Key Features

- **Virtual Appliance Simulation:** Configurable profiles for an LED bulb, ceiling fan, television, and electric heater with ON/OFF state and consistent AC electrical relationships.
- **Validation and Collection Engine:** Structural, numeric, finiteness, power-consistency, and timestamp-ordering checks with error isolation (`skip` and `stop_cycle` policies).
- **MQTT Messaging Layer:** Strict JSON serialization (`allow_nan=False`, unexpected-field rejection) with Paho MQTT v2 publisher and subscriber tested locally against Eclipse Mosquitto.
- **Electrical Power Calculation:** Single-phase AC calculation of apparent power (VA), active power (W), reactive power magnitude (var), derived power factor, and indicative PF classification.
- **Energy Accumulation:** Per-device trapezoidal integration over UTC timestamps with duplicate, out-of-order, and excessive-gap protection plus UTC hourly/daily bucketing.
- **Cost Estimation:** Flat per-kWh tariff with optional household-level fixed charges using `decimal.Decimal` internally and `ROUND_HALF_UP` for display rounding.
- **Rule-Based Alerting:** Five alert categories, `INFO`/`WARNING`/`CRITICAL` severity levels, sustained consecutive-reading and duration checks, optional recovery hysteresis, duplicate suppression, acknowledgement semantics, and post-resolution cooldown.
- **SQLite Persistence and Recovery:** Nine-table versioned schema, WAL mode, foreign-key enforcement, partial unique indexes, immutable tariff snapshots, caller-owned atomic transactions, failure isolation, and automatic startup energy and alert restoration.
- **Six-Page Dashboard:** Streamlit and Plotly interface covering Overview, Appliances, Energy Analytics, Cost Analytics, System Information, and Alerts with bounded persisted history expanders.

## Project Objectives

1. Demonstrate an industry-structured, modular IoT monitoring pipeline without requiring physical mains hardware.
2. Maintain strict separation between simulated telemetry and future physical sensor hardware.
3. Preserve numerical correctness for energy integration and monetary billing calculations.
4. Provide durable local persistence and safe restart recovery with fault isolation.
5. Maintain traceable technical documentation and automated regression testing across all development phases.

## System Architecture

```mermaid
flowchart LR
    SIM["VirtualHomeSimulator\n(source: simulation)"]
    PROV["VirtualSimulatorProvider"]
    COLL["DataCollectionManager\n+ validate_measurement()"]
    PSINK["PowerCalculationSink"]
    MQTT["MqttMeasurementSink\n(Paho MQTT v2 / Mosquitto)"]
    ECALC["EnergyCalculationProcessor\n+ EnergyCalculator"]
    AENG["AlertDetectionEngine\n+ AlertLifecycleManager"]
    PCOORD["PersistenceCoordinator"]
    DB[("SQLite 3 (WAL, FKs)\n9 tables, 5 repositories")]
    UI["LocalSimulationDataProvider\n6-Page Streamlit + Plotly UI"]

    SIM --> PROV --> COLL --> PSINK
    PSINK -->|"unchanged 10-field JSON"| MQTT
    PSINK --> ECALC --> AENG
    COLL --> PCOORD
    PSINK --> PCOORD
    ECALC --> PCOORD
    AENG --> PCOORD
    PCOORD --> DB
    DB -->|"startup restore + history"| UI
    AENG --> UI
    ECALC --> UI
```

Each layer is decoupled behind explicit contracts (`SensorDataProvider`, `MeasurementSink`, repository `Protocol`s, and `DashboardDataProvider`) so future ESP32/PZEM hardware or alternative storage backends can be introduced without rewriting calculations or UI pages.

## Technology Stack

| Layer | Technology | Status |
| :--- | :--- | :--- |
| Core Language | Python 3.11 | Implemented |
| Virtual Edge | `python_simulation/` (4 household appliance profiles) | Implemented |
| Hardware Edge Interface | C++ (`arduino_code/`, `EnergySensorInterface`, `MockPzemSensor`) | Interface only (no hardware tested) |
| MQTT Client | `paho-mqtt >= 2.0, < 3.0` (`CallbackAPIVersion.VERSION2`) | Implemented |
| MQTT Broker | Eclipse Mosquitto | Locally tested (localhost loopback) |
| Dashboard | `streamlit >= 1.35, < 2.0` | Implemented (6 pages) |
| Charts | `plotly >= 5.20, < 7.0` | Implemented |
| Data Handling | `pandas >= 2.2, < 3.0`, `decimal.Decimal` | Implemented |
| Database | SQLite 3 (Python built-in `sqlite3`, WAL mode) | Implemented (9 tables) |
| Configuration | `python-dotenv >= 1.0, < 2.0`, `.env.example` | Implemented |
| Testing | `pytest >= 8.0, < 10.0` | Implemented (332 passed) |

## Complete System Data Flow

1. **Generation:** `VirtualHomeSimulator` samples configured appliances and attaches UTC ISO 8601 timestamps and `source="simulation"`.
2. **Collection and Validation:** `DataCollectionManager` collects batches through `VirtualSimulatorProvider` and validates each reading with `validate_measurement()`.
3. **Power Calculation:** `PowerCalculationSink` computes `PowerCalculationResult` objects without mutating the original 10-field measurement payloads (preserving MQTT compatibility).
4. **Energy Accumulation:** `EnergyCalculationProcessor` feeds valid power results into `EnergyCalculator` for per-device trapezoidal integration.
5. **Alert Evaluation:** `AlertDetectionEngine` evaluates configured rules (default empty) and `AlertLifecycleManager` manages active alerts, acknowledgements, resolutions, and cooldowns.
6. **Persistence:** `PersistenceCoordinator` commits measurements, power records, energy records, alert transitions, and (when a valid tariff is configured) daily cost summaries atomically into SQLite.
7. **Presentation:** `LocalSimulationDataProvider` exposes session-scoped live data and bounded persisted SQLite history to all six Streamlit pages.

## Virtual Sensor Simulation

Located in `python_simulation/`, the simulator models four household appliances (`sim-led-bulb-01`, `sim-ceiling-fan-01`, `sim-tv-01`, `sim-heater-01`). Readings follow the common 10-field schema:

```json
{
  "device_id": "sim-led-bulb-01",
  "timestamp": "2026-12-27T12:00:00Z",
  "voltage_v": 230.1,
  "current_a": 0.041,
  "active_power_w": 9.0,
  "energy_kwh": 0.000012,
  "power_factor": 0.95,
  "frequency_hz": 50.0,
  "appliance_status": "ON",
  "source": "simulation"
}
```

These profiles are illustrative demonstration values, not real mains measurements or an external dataset.

## MQTT Communication

Implemented in `backend/mqtt/` using `paho-mqtt` v2:

- **Topic Structure:** `{topic_prefix}/{source}/{device_id}/telemetry` (default prefix: `smarthome/energy`).
- **Serialization:** Canonical JSON with `allow_nan=False`, strict unexpected-field rejection, and re-validation upon deserialization.
- **Verification:** Verified with mocked unit tests and live local Eclipse Mosquitto end-to-end loopback tests in Phase 3.
- **Note:** The default local Streamlit dashboard operates broker-free using the in-process `LocalSimulationDataProvider`.

## Electrical Power Calculation

Implemented in `backend/calculations/power_calculator.py` for single-phase sinusoidal AC loads:

- **Apparent Power:** $S = V_{\text{RMS}} \times I_{\text{RMS}}$ (VA)
- **Active Power:** $P = V_{\text{RMS}} \times I_{\text{RMS}} \times PF$ (W)
- **Reactive Power Magnitude:** $Q = \sqrt{\max(0, S^2 - P^2)}$ (var)
- **Power Factor:** $PF = P / S$ (`0.0` when $S = 0.0$)

Calculated active power is compared against reported active power using configurable absolute (`0.1 W`) and relative (`1%`) tolerances, flagging drift as `status="warning"` without altering the original reading. Indicative PF categories are provided by `backend/calculations/analysis.py`.

## Energy Consumption Calculation

Implemented in `backend/calculations/energy_calculator.py` using trapezoidal integration:

$$\Delta E_{\text{kWh}} = \frac{P_{\text{prev}} + P_{\text{curr}}}{2} \times \frac{\Delta t_{\text{seconds}}}{3{,}600{,}000}$$

- First reading for a device emits `status="initialized"` (`delta_energy_kwh = 0.0`).
- Duplicate (`dt == 0`), out-of-order (`dt < 0`), and excessive-gap (`dt > max_integration_gap_s`, default `60.0 s`) readings emit `status="skipped"` without adding fabricated energy.
- Per-appliance and household summaries and UTC hourly/daily buckets are computed in `backend/calculations/energy_analysis.py` using closing-timestamp attribution.

## Electricity Cost Estimation

Implemented in `backend/calculations/` (`tariff.py`, `cost_calculator.py`, `cost_analysis.py`):

- Supports flat per-kWh tariffs with optional household-level fixed charges (`billing_period` or `daily`).
- Uses `decimal.Decimal` internally and applies `ROUND_HALF_UP` only to `display_*` fields (default currency: `INR`, precision: `2`).
- Default dashboard initializes with `tariff=None` and displays `Unavailable` rather than fabricating `₹0.00`.
- All monetary values are explicitly labeled as estimated energy charges, not official utility bills.

## Dashboard Features

Six native Streamlit pages under `dashboard/pages/`:

1. **Household Overview:** Active power (W), accumulated energy (kWh), estimated cost (when tariff configured), active appliances, compact alert summary, power-over-time chart, and appliance snapshot.
2. **Appliances:** Per-device table showing status, power, voltage, current, accumulated energy, UTC timestamp, and estimated cost (or `Unavailable`).
3. **Energy Analytics:** Appliance filter, UTC `hourly`/`daily` grouping toggle, integrated/initialized/skipped/duplicate counts, appliance comparison chart, period bar chart, and persisted SQLite history expander.
4. **Cost Analytics:** Tariff-aware household summary, appliance energy cost breakdown (excluding fixed charge), UTC daily estimate selector, explicit unavailable state when `tariff=None`, and persisted cost history expander.
5. **System Information:** Data source, freshness, sampling eligibility interval, manual refresh mode, retained history count, tariff status, error summary, and stack details.
6. **Alerts:** Active and acknowledged alerts with severity indicators, acknowledgement controls (`dashboard_user`), bounded resolved history, empty-rules state, and persisted SQLite alert history expander.

The dashboard uses manual/on-demand UI refresh. The `2.0 s` setting controls sampling eligibility inside `sample_if_due(force=False)` so ordinary reruns do not create duplicate samples.

## Alert Generation System

Implemented in `backend/alerts/` (`models.py`, `config.py`, `detection.py`, `lifecycle.py`):

- **Categories:** `high_power`, `high_energy`, `voltage_anomaly`, `abnormal_usage`, `data_quality`.
- **Severity Levels:** `INFO`, `WARNING`, `CRITICAL`.
- **Controls:** Optional `min_consecutive_readings`, timestamp-based `min_duration_s`, recovery hysteresis, duplicate suppression keyed by `(rule_id, target_id)`, and post-resolution `cooldown_s`.
- **Default Configuration:** `DEFAULT_ALERT_RULES = ()` (empty by default so no arbitrary electrical limits are activated automatically).
- **Acknowledgement:** Records actor and timestamp while keeping the alert active and its rule enabled.

## SQLite Database and Data Persistence

Implemented in `backend/database/` using Python's built-in `sqlite3`:

- **Configuration:** Environment variable `SQLITE_DB_PATH` (default: `data/energy_monitoring.db`, resolved against the project root).
- **Safety:** `PRAGMA foreign_keys = ON`, `PRAGMA busy_timeout = 5000`, `PRAGMA journal_mode = WAL`, versioned `schema_migrations`, and explicit `BEGIN`/`COMMIT`/`ROLLBACK` transactions owned by `PersistenceCoordinator`.
- **9 Tables:** `schema_migrations`, `devices`, `sensor_measurements`, `power_records`, `energy_records`, `tariff_snapshots`, `cost_summaries`, `alerts`, and `alert_events`.
- **Key Integrity Choices:**
  - Two partial unique indexes on `energy_records` separate `integrated` interval identity `(device_id, source, interval_start_utc, interval_end_utc)` from `initialized`/`skipped` timestamp identity `(device_id, source, status, timestamp_utc)`.
  - `tariff_snapshots` stores exact `Decimal` strings as `TEXT` and uses targeted `ON CONFLICT(tariff_hash) DO NOTHING` so `CHECK`/`NOT NULL` errors remain visible.
  - `alert_events` preserves deduplicated chronological lifecycle transitions separately from latest upserted state in `alerts`.
- **Restart Recovery and Fault Isolation:** Energy totals and active/acknowledged/resolved alert states are restored during `LocalSimulationDataProvider.__init__()` before new samples are processed. Database failures roll back, log, and surface status without crashing live monitoring.

## Project Screenshots

Manual screenshots captured from the software-simulated application (see [docs/PROJECT_SCREENSHOTS.md](docs/PROJECT_SCREENSHOTS.md) for full details and notes on unavailable items):

| View | Screenshot |
| :--- | :--- |
| Project Structure | ![Project Structure](images/01_PROJECT_STRUCTURE.png) |
| Virtual Sensor Output | ![Sensor Output](images/03_SENSOR_OUTPUT.png) |
| Dashboard Overview | ![Dashboard Overview](images/04_DASHBOARD_OVERVIEW.png) |
| Energy Analytics | ![Energy Analytics](images/05_ENERGY_ANALYTICS.png) |
| Alerts Screen | ![Alerts Screen](images/06_ALERT_SCREEN.png) |
| Energy and Cost Report | ![Energy and Cost Report](images/07_ENERGY_COST_REPORT.png) |
| SQLite Database Records | ![Database Records](images/09_DATABASE_RECORDS.png) |
| Test Results | ![Test Results](images/10_TEST_RESULTS.png) |
| Git History | ![Git History](images/11_GIT_HISTORY.png) |
| System Information | ![System Information](images/12_SYSTEM_INFORMATION.png) |

## Project Directory Structure

```text
Smart-Home-Energy-Monitoring-System/
|-- arduino_code/               # Hardware-independent ESP32 C++ interfaces and mock
|-- python_simulation/
|   |-- appliances/             # Household appliance profiles
|   |-- sensors/                # Virtual sensor generator and measurement validator
|   |-- collection/             # SensorDataProvider and DataCollectionManager
|   `-- simulator.py
|-- backend/
|   |-- mqtt/                   # JSON serialization, Paho v2 publisher and subscriber
|   |-- calculations/           # Power, energy, analysis, tariff, and cost modules
|   |-- alerts/                 # Alert enums, models, rules, detection, lifecycle
|   `-- database/               # SQLite connection, schema, coordinator, 5 repositories
|-- dashboard/
|   |-- components/             # KPI cards, status banner, Plotly charts, tables
|   |-- pages/                  # 6 Streamlit pages (including Alerts)
|   |-- app.py
|   |-- analytics.py
|   |-- config.py
|   |-- data_provider.py
|   `-- state.py
|-- docs/                       # Public technical documentation hub
|-- images/                     # Project demonstration screenshots
|-- tests/
|   `-- unit/                   # Automated unit and integration tests
|-- .env.example
|-- .gitignore
|-- LICENSE
|-- README.md
`-- requirements.txt
```

## Installation Requirements

- **Python:** 3.11 or compatible Python 3.x release.
- **Git:** For cloning and version control.
- **Optional:** Eclipse Mosquitto MQTT broker (only needed to run live MQTT pub/sub tests; not required to run the Streamlit dashboard).
- **Hardware:** None required. No ESP32 or PZEM-004T V3 hardware is needed to run or test this project.

## Environment Setup

On Windows PowerShell:

```powershell
git clone <repository-url>
cd "Smart Home Energy Monitoring System"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

To deactivate the virtual environment later:

```powershell
deactivate
```

## Dependency Installation

Install all required packages inside `.venv` only:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Configuration Instructions

Copy `.env.example` to `.env` if you want to customize local settings (`.env` is ignored by Git):

```powershell
Copy-Item .env.example .env
```

Key environment variables:

- `SQLITE_DB_PATH`: SQLite file path (default: `data/energy_monitoring.db`).
- `MQTT_HOST`, `MQTT_PORT`, `MQTT_TOPIC_PREFIX`, `MQTT_USERNAME`, `MQTT_PASSWORD`, `MQTT_TLS_ENABLED`: MQTT broker settings (for optional MQTT usage).
- `TARIFF_CURRENCY`, `TARIFF_MODEL`, `FLAT_RATE_PER_KWH`: Tariff configuration template (dashboard defaults to `tariff=None` unless explicitly supplied).

## How to Run the Project

Launch the Streamlit dashboard locally:

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

Click **Collect Sample Now** in the sidebar to collect virtual readings. Click it at least twice (spaced 2 or more seconds apart) to populate integrated kWh energy, charts, and persisted SQLite records.

To run a quick virtual sensor simulation sample in the terminal:

```powershell
.\.venv\Scripts\python.exe -c "import json; from python_simulation.simulator import VirtualHomeSimulator; s = VirtualHomeSimulator(); print(json.dumps(s.sample_all(), indent=2))"
```

## How to Run the Tests

Run the full automated regression suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Latest recorded full-suite result: `332 passed in 3.72s` (`0` failed).

## GitHub Actions and CI/CD

A continuous integration workflow is defined in [.github/workflows/ci.yml](.github/workflows/ci.yml).

- **Triggers:** Pushes to `main`, pull requests targeting `main`, and manual `workflow_dispatch`.
- **Environment:** `ubuntu-latest` with Python `3.11`, pip caching, and read-only `contents: read` permissions.
- **Checks:** Dependency installation from `requirements.txt`, Python bytecode compilation (`python -m compileall -q backend dashboard python_simulation tests`), and the full `pytest` suite (`python -m pytest -v`).
- **Secrets / Hardware:** No `.env`, credentials, external MQTT broker, or physical hardware required.
- **Status Badge:** Live badge added above after verifying the first passing remote CI run on `main`.

For troubleshooting details, see [docs/GITHUB_ACTIONS_CI.md](docs/GITHUB_ACTIONS_CI.md).

## Technical Documentation References

- [docs/INDEX.md](docs/INDEX.md) - Documentation hub
- [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md) - Project goals, dual-mode design, and terminology
- [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) - System architecture and component responsibilities
- [docs/DATA_FLOW_AND_COMMUNICATION.md](docs/DATA_FLOW_AND_COMMUNICATION.md) - End-to-end pipeline and data flow
- [docs/VIRTUAL_SENSOR_SIMULATION.md](docs/VIRTUAL_SENSOR_SIMULATION.md) - Virtual sensor simulator design
- [docs/HARDWARE_AND_CIRCUIT_DESIGN.md](docs/HARDWARE_AND_CIRCUIT_DESIGN.md) - Future ESP32 and PZEM-004T V3 interface design
- [docs/MQTT_PROTOCOL_SPECIFICATION.md](docs/MQTT_PROTOCOL_SPECIFICATION.md) - MQTT topics, QoS, and JSON payload schema
- [docs/ELECTRICAL_CALCULATIONS_AND_BILLING.md](docs/ELECTRICAL_CALCULATIONS_AND_BILLING.md) - Power, energy, and billing formulas
- [docs/DASHBOARD_DESIGN.md](docs/DASHBOARD_DESIGN.md) - Streamlit dashboard design and refresh behavior
- [docs/ALERT_GENERATION_SYSTEM.md](docs/ALERT_GENERATION_SYSTEM.md) - Alert rules, detection engine, and lifecycle
- [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) - SQLite schema, repositories, and persistence coordinator
- [docs/CONFIGURATION_AND_DEPENDENCIES.md](docs/CONFIGURATION_AND_DEPENDENCIES.md) - Environment and dependency details
- [docs/TESTING_AND_VALIDATION_REPORTS.md](docs/TESTING_AND_VALIDATION_REPORTS.md) - Recorded test reports
- [docs/DEBUGGING_AND_KNOWN_ISSUES.md](docs/DEBUGGING_AND_KNOWN_ISSUES.md) - Known issues and troubleshooting
- [docs/PROJECT_SCREENSHOTS.md](docs/PROJECT_SCREENSHOTS.md) - Screenshot manifest

## Current Limitations

- **Simulation Only:** No physical ESP32 or PZEM-004T V3 hardware testing has been performed, and no host C++ compiler is configured.
- **No Machine Learning or External Dataset:** Readings are deterministically simulated from four illustrative appliance profiles.
- **MQTT Security:** Local Mosquitto E2E tests used unauthenticated localhost (`allow_anonymous true`); TLS and authentication remain unverified for LAN/cloud deployments.
- **Manual Dashboard Refresh:** The `2.0 s` interval gates sampling eligibility only; automatic browser rerun is not implemented.
- **Empty Default Rules and Tariff:** `DEFAULT_ALERT_RULES = ()` and `tariff=None` by default so no arbitrary limits or rates are invented.
- **Abnormal Usage Scope:** Supports deterministic power threshold checks only; rolling-baseline and continuous-ON duration rules are not yet implemented.
- **In-Memory Engine State:** Virtual sensor's internal counter and `AlertDetectionEngine._seen_energy_keys` remain instance-scoped.
- **No CSV Export or Circuit Diagram Asset:** SQLite is the implemented storage layer (no CSV export feature), and `circuit_diagram/` currently contains `.gitkeep` only.

## Future Improvements

- Physical ESP32 and PZEM-004T V3 UART integration and hardware calibration.
- Broker TLS, authentication credentials, and ACL configuration for non-localhost deployments.
- Slab and Time-of-Use (ToU) electricity tariffs, taxes, and configurable retention policies.
- Rolling-baseline and continuous-ON duration rules for `abnormal_usage` detection.
- Optional continuous background ingestion worker and scheduled dashboard refresh.
- Automated CSV report export and a verified hardware schematic in `circuit_diagram/`.

## Author Information

- **Author and Developer:** Akash Das

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
