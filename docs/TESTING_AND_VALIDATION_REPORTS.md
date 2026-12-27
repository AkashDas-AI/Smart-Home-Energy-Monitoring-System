# Testing and Validation Reports

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Active Testing Log

---

## 1. Testing Strategy Overview

Each phase of the 10-phase roadmap must pass its corresponding validation gate before proceeding. Both **Virtual Simulation** and **Physical ESP32 Hardware** paths will be validated independently and end-to-end.

| Test Category | Scope | Target Phase | Status |
| :--- | :--- | :--- | :--- |
| Documentation Structure Check | Verify `docs/` exists, all filenames uppercase without numeric prefixes, no stray source files | Pre-Execution | Passed (2026-12-27) |
| Environment Audit | `.venv`, `pip check`, reproducibility, imports, VS Code config | Phase 1 | Passed (2026-12-27) |
| Virtual Sensor Unit Tests | Profiles, ON/OFF, `P = V*I*PF`, kWh integration, gap guards, seed repeatability | Phase 2 | Passed (`48/48`, 2026-12-27) |
| Firmware Interface Check | Abstract interface, mock adapter, explicit hardware placeholder | Phase 2 | Static complete; compilation unverified |
| MQTT Smoke Test | Broker startup, publish/subscribe, LWT disconnect, JSON schema validation | Phase 3 | Passed (`107/107` unit + live Mosquitto E2E, 2026-12-27) |
| Power Calculation Tests | Active/apparent/reactive power, PF analysis, integration & verification | Phase 4 | Passed (`162/162`, 2026-12-27) |
| Energy Accumulation Tests | Per-device kWh integration, pipeline, household aggregation & UTC summaries | Phase 5 | Passed (`190/190`, 2026-12-27) |
| Cost Estimation Tests | Flat tariffs, `Decimal`/`ROUND_HALF_UP`, household/daily/monthly periods & E2E | Phase 6 | Passed (`235/235`, 2026-12-27) |
| Dashboard Tests | Real-time KPIs, source badges, historical Plotly charts | Phase 7 | Pending |
| Alert Engine Tests | Static thresholds, sustained load, spike detection, cooldown | Phase 8 | Pending |
| Data Logging Tests | SQLite schema, inserts, queries, reports | Phase 9 | Pending |
| GitHub Publication Review | Final README, docs review, clean repo | Phase 10 | Pending |

---

## 2. Recorded Test Reports

### Report — Documentation Structure Verification (2026-12-27)
- **Phase:** Pre-Execution (Documentation Setup)
- **Checks Performed:**
  - Dedicated `docs/` folder created inside workspace root.
  - All documentation filenames written in full capital letters with no numerical prefixes.
  - All required technical topics represented across dedicated files.
  - No application source code created; no dependencies installed.
- **Result:** **PASS**

### Report — Phase 1 Development Environment Configuration (2026-12-27)
- **Phase:** Phase 1 – Environment Setup
- **Test Environment:** Windows / Local `.venv` (`Python 3.11.0`)
- **Commands / Procedure Run:**
  - `python --version` -> `Python 3.11.0`
  - `python -m pip --version` -> `pip 22.3` (inside `.venv`)
  - `git --version` -> `git version 2.51.0.windows.2`
  - `code --version` -> `1.151.1`
  - `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
  - Import check for `paho.mqtt.client`, `streamlit`, `plotly`, `pandas`, `dotenv`, `pytest`
  - `git check-ignore -v .venv .env`
- **Expected Result:** Virtual environment isolates packages, all dependencies import cleanly, `.venv` and `.env` ignored by Git.
- **Actual Result:** All imports succeeded (`paho-mqtt 2.2.0`, `streamlit 1.69.0`, `plotly 6.9.0`, `pandas 2.3.3`, `python-dotenv 1.2.5`, `pytest 9.2.0`). `.venv` matched `.gitignore:10:.venv/` and `.env` matched `.gitignore:2:.env`.
- **Result:** **PASS**
- **Notes:** Arduino IDE / `arduino-cli` not detected locally (only needed for physical ESP32 firmware flashing later).

### Report — Phase 1 Final Environment Audit (2026-12-27)
- **Phase:** Phase 1 – Environment Setup
- **Test Environment:** Windows / Local `.venv` (`Python 3.11.0`, `pip 22.3`)
- **Checks Performed:**
  - Verified `.venv\Scripts\python.exe` exists and executable paths resolve inside `.venv`.
  - Ran `.\.venv\Scripts\python.exe -m pip check` -> `No broken requirements found.`
  - Ran `.\.venv\Scripts\python.exe -m pip install --no-index -r requirements.txt` -> all requirements & transitive deps already satisfied.
  - Verified imports for `paho.mqtt.client`, `streamlit`, `plotly`, `pandas`, `dotenv`, `pytest` -> `ALL_6_IMPORTS_OK`.
  - Created `.vscode/settings.json` using relative `${workspaceFolder}/.venv/Scripts/python.exe` (no absolute paths; excluded via `.gitignore`).
  - Reviewed `requirements.txt`, `.env.example`, `.gitignore`, and `README.md` for consistency with the project architecture.
- **Result:** **PASS** — Phase 1 environment setup requirements satisfied.

### Report — Phase 2, Task 1: Sensor Selection & Specification Review (2026-12-27)
- **Phase:** Phase 2 – Sensor Setup (Task 1)
- **Test Environment:** Documentation / Specification Review Only (no hardware connected, no source code executed)
- **Checks Performed:**
  - Verified all 6 required electrical parameters are specified with units and purpose.
  - Verified `PZEM-004T V3` selected as primary module with isolation, limitations, and ESP32 UART2 (`GPIO16`/`GPIO17`, `9600 8N1`) interface documented; `ACS712` and `ZMPT101B` clearly marked as alternatives only.
  - Verified virtual sensor requirements and common measurement schema match across `SYSTEM_ARCHITECTURE.md`, `VIRTUAL_SENSOR_SIMULATION.md`, `DATA_FLOW_AND_COMMUNICATION.md`, and `MQTT_PROTOCOL_SPECIFICATION.md`.
  - Confirmed zero application code created, zero dependencies installed, and no fabricated measurements added.
- **Result:** **PASS** (Specification complete; hardware TTL voltage verification remains open pending physical module inspection).

### Report — Phase 2, Task 2: Virtual Sensor Unit Tests (2026-12-27)
- **Phase:** Phase 2 – Sensor Setup (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Commands Run:**
  - `.\.venv\Scripts\python.exe -m pytest -v`
  - `.\.venv\Scripts\python.exe -m python_simulation.simulator`
- **Actual Result:**
  - `22 passed in 0.10s` covering default profiles, invalid profile/config rejection, OFF zero current/power, `P = V * I * PF` consistency & bounds, exact 1 kW x 1 hr = `1.0 kWh` accumulation, duplicate/out-of-order & oversized gap guards, UTC ISO 8601 timestamp validation, fixed-seed repeatability, and simulator validation.
  - CLI demo emitted valid JSON array for all 4 appliances tagged `"source": "simulation"`.
- **Result:** **PASS**

### Report — Phase 2, Task 3: ESP32 Firmware Interface Check (2026-12-27)
- **Phase:** Phase 2 – Sensor Setup (Task 3)
- **Test Environment:** Windows host (no C++ compiler, Arduino IDE, PlatformIO, ESP32, or PZEM-004T V3 present)
- **Checks Performed:**
  - Verified all firmware headers/sources follow the common schema and separate `IEnergySensor`, `MockPzemSensor` (`"firmware_mock"`), `Pzem004tV3Adapter` (`HARDWARE_UNAVAILABLE`), and `Esp32Config`.
  - Checked for `g++`, `clang++`, `cl`, `pio` -> none installed.
- **Result:** **STATIC DESIGN COMPLETE / COMPILATION NOT VERIFIED** (toolchain unavailable; hardware testing not performed).

### Report — Phase 2, Task 4: Sensor Data Validation Tests (2026-12-27)
- **Phase:** Phase 2 – Sensor Setup (Task 4)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`48 passed in 0.13s`** (`26` new validation tests + `22` existing virtual sensor tests). Verified valid ON/OFF, missing fields, empty device_id, invalid timestamps, `NaN`/`Inf`, negative values, invalid PF/frequency, invalid/mismatched source, invalid status, inconsistent `P = V * I * PF`, OFF non-zero load, decreasing energy, duplicate timestamp with energy jump, excessive time gap, and end-to-end `VirtualHomeSimulator` validation.
- **C++ Validation Review:** `EnergyMeasurement::is_valid()` strengthened with `std::isfinite`, allowed `source`/`appliance_status`, OFF zero-load, and `P = V * I * PF` tolerance checks via static source review. **Compilation not verified** (no C++ compiler installed).
- **Result:** **PASS** (Python) / **STATIC REVIEW ONLY** (C++).

### Report — Phase 2, Task 5: Final Phase 2 Checkpoint (2026-12-27)
- **Phase:** Phase 2 – Sensor Setup (**Completed**)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`48 passed in 0.11s`**. Documentation consistency audit resolved all stale `"simulated"` literals in active docs to `simulation` / `firmware_mock` / `hardware`.
- **Unverified (Expected):** C++ compilation (`FW-001`) and physical ESP32/PZEM hardware testing (`FW-002`) remain unverified.
- **Result:** **PASS** (Python & Documentation) / **COMPILATION & HARDWARE NOT VERIFIED**.

### Report — Phase 3, Task 1: Data Collection Architecture Review (2026-12-27)
- **Phase:** Phase 3 – Data Collection (Task 1)
- **Test Environment:** Documentation / Design Review Only (no new code executed)
- **Checks Performed:**
  - Verified architecture reuses Phase 2 `VirtualHomeSimulator` and `validate_measurement()` without duplication.
  - Verified `SensorDataProvider`, `DataCollectionManager`, `CollectionConfig`, `CollectionResult`, and `MeasurementSink` handoff keep collection decoupled from JSON serialization and MQTT.
  - Confirmed no collection engine, JSON serializer, MQTT code, DB, or dashboard files were introduced.
- **Result:** **PASS** (Design complete; implementation deferred to later Phase 3 tasks).

### Report — Phase 3, Task 2: Data Collection Engine Unit Tests (2026-12-27)
- **Phase:** Phase 3 – Data Collection (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`65 passed in 0.21s`** (`17` new data collection tests + `48` existing Phase 2 tests). Verified provider listing/collection, config validation, unknown device rejection, multi-device energy preservation, unavailable device partial cycle, `skip`/`stop_cycle` policies, per-device previous state isolation, provider/sink exceptions, consecutive failure reset & stop, stopped state, and monotonic scheduling without real sleep.
- **Result:** **PASS** (JSON serialization and MQTT not yet implemented).

### Report — Phase 3, Task 3: Measurement Serialization Unit Tests (2026-12-27)
- **Phase:** Phase 3 – Data Collection (Task 3)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`85 passed in 0.20s`** (`20` new serialization tests + `65` existing tests). Verified canonical field order, numeric types, determinism, immutability, invalid/missing field rejection, `NaN`/`Infinity` rejection, unexpected-field rejection, UTF-8 `str`/`bytes` round-trip, malformed/non-object JSON rejection, batch ordering, and atomic batch error rejection.
- **Result:** **PASS** (MQTT communication not yet implemented).

### Report — Phase 3, Task 4: MQTT Client Unit Tests & Local Mosquitto Smoke Test (2026-12-27)
- **Phase:** Phase 3 – Data Collection (Task 4)
- **Mocked Unit Tests:**
  - Command: `.\.venv\Scripts\python.exe -m pytest -v`
  - Result: **`101 passed in 0.44s`** (`16` new mocked MQTT tests + `85` existing tests). Covered `MqttConfig` validation, topic safety, connect success/refused/timeout, QoS, payload round-trip, invalid measurement rejection, publish failure, disconnect, bounded reconnect, clean shutdown, and `MqttMeasurementSink` integration with `DataCollectionManager`.
- **Live Local Broker Integration Smoke Test (Eclipse Mosquitto):**
  - Started `C:\Program Files\mosquitto\mosquitto.exe` temporarily on `127.0.0.1:18831` (`allow_anonymous true`, test-only config), ran `DataCollectionManager` → `MqttMeasurementSink` → `MqttPublisher` → Mosquitto → Paho v2 subscriber (`deserialize_measurement`), then terminated broker cleanly.
  - Result: **`INTEGRATION_OK count=4`** — all 4 virtual appliances received on `smarthome/energy/simulation/{device_id}/telemetry` with `"source": "simulation"`.
- **Result:** **PASS** (both mocked unit tests and real local broker smoke test verified).

### Report — Phase 3, Task 5: MQTT Subscriber & Live E2E Integration Test (2026-12-27)
- **Phase:** Phase 3 – Data Collection (Task 5)
- **Mocked Unit Tests:**
  - Command: `.\.venv\Scripts\python.exe -m pytest -v`
  - Result: **`107 passed in 0.37s`** (`6` new subscriber/receiver test functions + `101` existing tests).
- **Live Local Broker E2E Test (Eclipse Mosquitto):**
  - Temporary Mosquitto broker on `127.0.0.1:18832` (`allow_anonymous true`).
  - Published all 4 virtual appliances through `DataCollectionManager` → `MqttMeasurementSink` → `MqttPublisher`, plus 1 malformed JSON payload directly to test safe rejection.
  - Actual Result: `ReceiverStats(received_count=5, decoded_count=4, accepted_count=4, rejected_count=1, topic_mismatch_count=0, duplicate_count=0, out_of_order_count=0, processing_error_count=0)`. All 4 appliances delivered intact; malformed payload rejected cleanly without crashing. Broker, publisher, and subscriber stopped cleanly.
- **Result:** **PASS** (both mocked unit tests and live local broker E2E test verified).

### Report — Phase 3, Task 6: Final Phase 3 Verification & Checkpoint (2026-12-27)
- **Phase:** Phase 3 – Data Collection (**Completed**)
- **Automated Python & Mocked Unit Tests:** `.\.venv\Scripts\python.exe -m pytest -v` → **`107 passed in 0.32s`** (`0` failed).
- **Live Local Broker E2E Test (Eclipse Mosquitto):** Temporary localhost broker on `127.0.0.1:18833` (`allow_anonymous true`). Verified all 4 virtual appliances collected, serialized, published, received, deserialized, validated, and delivered intact; 1 malformed payload rejected safely (`ReceiverStats(received_count=5, decoded_count=4, accepted_count=4, rejected_count=1)`). All processes stopped cleanly.
- **Unverified / Open Limitations:** `FW-001` (no C++ compiler), `FW-002` (no physical ESP32/PZEM hardware), `SIM-001` (in-memory energy reset until Phase 9), `MQTT-001` (auth/TLS not tested against a secured broker; localhost test used `allow_anonymous true`).
- **Result:** **PASS** (Python & local Mosquitto E2E) / **COMPILATION & HARDWARE NOT VERIFIED**.

### Report — Phase 4, Task 1: Power Calculation Architecture Review (2026-12-27)
- **Phase:** Phase 4 – Power Calculation (Task 1)
- **Test Environment:** Documentation / Design Review Only (no calculation engine implemented)
- **Checks Performed:** Verified formulas ($P$, $S$, $Q$, $PF$), sinusoidal assumption, input vs. output model separation, validation constraints, and planned deterministic test strategy in `ELECTRICAL_CALCULATIONS_AND_BILLING.md`.
- **Result:** **PASS** (Design complete; implementation and unit tests deferred to Phase 4, Task 2).

### Report — Phase 4, Task 2: Power Calculation Unit Tests (2026-12-27)
- **Phase:** Phase 4 – Power Calculation (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`127 passed in 0.45s`** (`20` new power calculation tests + `107` existing tests). Verified active/apparent/reactive magnitude/PF, zero-current/OFF/zero-apparent-power, unity PF, rounding tolerance, warning status on reported mismatch / exceeding apparent power, invalid inputs (`NaN`, `Inf`, negative, PF bounds, frequency, timestamp, missing fields, OFF nonzero current), and input immutability.
- **Result:** **PASS** (MQTT integration deferred; Phase 4 not yet marked complete).

### Report — Phase 4, Task 3: Power Calculation Integration Tests (2026-12-27)
- **Phase:** Phase 4 – Power Calculation (Task 3)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`131 passed in 0.40s`** (`4` new integration test functions + `127` existing tests). Verified single/multi-device order preservation, immutability, empty batch, repeated calls, error isolation (`status="partial"`), callback delivery, unchanged forwarding of original readings to downstream sink, and exact 10-field `serialize_measurement()` MQTT compatibility.
- **Result:** **PASS** (Phase 4 not yet marked complete).

### Report — Phase 4, Task 4: Power Factor & Electrical Parameter Analysis Tests (2026-12-27)
- **Phase:** Phase 4 – Power Calculation (Task 4)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`148 passed in 0.45s`** (`17` new analysis test cases + `131` existing tests). Verified all PF classification categories (`near_unity`, `good`, `moderate`, `low`), invalid PF rejection, `no_load` zero-power/OFF handling, low-PF and mismatch warning propagation, unavailable reactive power warning, and immutability.
- **Result:** **PASS** (Phase 4 not yet marked complete).

### Report — Phase 4, Task 5: Automated Calculation Verification (2026-12-27)
- **Phase:** Phase 4 – Power Calculation (Task 5)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; `pytest-cov` not installed)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`162 passed in 0.41s`** (`14` new verification test cases in `tests/unit/test_power_verification.py` + `148` existing tests; `0` failed).
- **Verified Numerical Scenarios:**
  - Resistive (`230 V, 1 A, PF 1.0`): `P = 230 W, S = 230 VA, Q = 0 var, near_unity`
  - Mixed (`230 V, 2 A, PF 0.8`): `P = 368 W, S = 460 VA, Q = 276 var, moderate`
  - Low PF (`230 V, 1 A, PF 0.6`): `P = 138 W, S = 230 VA, Q = 184 var, low`
  - Zero current (`230 V, 0 A, PF 0.0`): `P = 0 W, S = 0 VA, Q = 0 var, PF = 0.0, no_load`
- **Verified Boundaries & Compatibility:** PF boundaries (`1.00`, `0.95`, `0.94`, `0.85`, `0.84`, `0.70`, `0.69`, `S=0`), zero voltage, tiny positive current, tolerance drift, and full compatibility with `serialize_measurement()`, `build_telemetry_topic()`, and `MeasurementReceiver` (`accepted=4, rejected=0`).
- **Defects Found:** None.
- **Result:** **PASS** (Phase 4 complete).

### Report — Phase 4, Task 6: Final Phase 4 Checkpoint (2026-12-27)
- **Phase:** Phase 4 – Power Calculation (**COMPLETED**)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`162 passed in 0.35s`** (`0` failed; `pytest-cov` not installed).
- **Retained Open Limitations:** `FW-001` (no C++ compiler), `FW-002` (no physical ESP32/PZEM), `SIM-001` (in-memory energy reset until Phase 9), `MQTT-001` (auth/TLS not yet verified against a secured broker), `ENV-001`/`ENV-002`.
- **Result:** **PASS** — Phase 4 officially completed.

### Report — Phase 5, Task 1: Energy Calculation Architecture Review (2026-12-27)
- **Phase:** Phase 5 – Energy Consumption Calculation (Task 1)
- **Test Environment:** Documentation / Design Review Only (no energy calculation engine implemented)
- **Checks Performed:** Inspected existing `VirtualEnergySensor._update_energy()` behavior and documented Phase 5 formulas, units, input/output models, sampling/gap rules, per-device state management, household aggregation, and planned test strategy in `ELECTRICAL_CALCULATIONS_AND_BILLING.md`.
- **Result:** **PASS** (Design complete; implementation deferred to Phase 5, Task 2).

### Report — Phase 5, Task 2: Energy Calculator Unit Tests (2026-12-27)
- **Phase:** Phase 5 – Energy Consumption Calculation (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`177 passed in 0.42s`** (`15` new tests in `tests/unit/test_energy_calculator.py` + `162` existing tests; `0` failed). Verified first measurement init, constant `1000 W × 1 hr = 1.0 kWh`, variable trapezoidal (`1000→2000 W / 0.5 hr = 0.75 kWh`), zero power, multi-device isolation, snapshot immutability, reset, duplicate/out-of-order skipping, excessive gap baseline advance & resume, and invalid input/gap rejection.
- **Result:** **PASS** (Phase 5 not yet marked complete).

### Report — Phase 5, Task 3: Energy Calculation Integration Tests (2026-12-27)
- **Phase:** Phase 5 – Energy Consumption Calculation (Task 3)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`180 passed in 0.44s`** (`3` new integration test functions in `tests/unit/test_energy_calculation_integration.py` + `177` existing tests; `0` failed). Verified batch processing, order preservation, snapshot isolation, empty batch, skipped & partial error handling, full `DataCollectionManager` → `PowerCalculationSink` → `EnergyCalculationProcessor` pipeline, and 10-field MQTT serialization compatibility.
- **Result:** **PASS** (Phase 5 not yet marked complete).

### Report — Phase 5, Task 4: Appliance & Household Energy Analysis Tests (2026-12-27)
- **Phase:** Phase 5 – Energy Consumption Calculation (Task 4)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`185 passed in 0.42s`** (`5` new analysis tests in `tests/unit/test_energy_analysis.py` + `180` existing tests; `0` failed). Verified single/multi-appliance summaries, household totals, empty household, snapshot aggregation, non-double-counting, skipped/coverage warnings, hourly/daily UTC grouping, invalid energy rejection, and input immutability.
- **Result:** **PASS** (Phase 5 not yet marked complete).

### Report — Phase 5, Task 5: Automated Energy Verification Audit (2026-12-27)
- **Phase:** Phase 5 – Energy Consumption Calculation (Task 5)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -v`
- **Actual Result:** **`190 passed in 0.44s`** (`5` new verification tests in `tests/unit/test_energy_verification.py` + `185` existing tests; `0` failed). Public export check confirmed `EXPORTS_OK 25`.
- **Verified Numerical Scenarios:**
  - `1000 W × 1 hr = 1.0 kWh`
  - `500 W × 2 hr = 1.0 kWh`
  - Linear ramp `500 W → 1500 W` over `1 hr = 1.0 kWh`
  - Household total across 3 devices = `3.0 kWh`
  - Fractional long-running: `100 W` sampled every `10 s` for `3600 s` = `0.1 kWh`
- **Additional Edge Cases:** Snapshot preserves device without recent readings, frozen summary immutability (`FrozenInstanceError`), midnight UTC boundary closing-timestamp attribution, and non-finite `accumulated_energy_kwh` (`inf`) rejection.
- **Defects Found:** None.
- **Result:** **PASS** — Phase 5 officially completed.

### Report — Phase 5, Task 6: Final Phase 5 Checkpoint (2026-12-27)
- **Phase:** Phase 5 – Energy Consumption Calculation (**COMPLETED**)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q` and `import backend.calculations`
- **Actual Result:** **`190 passed in 0.41s`** (`0` failed); public exports **`EXPORTS_OK 25`**.
- **Phase 5 Commit Milestones:** `7514b77` (architecture), `85a7787`/`91dec16`/`f45c303` (engine), `c486e48`/`22213aa`/`d89edd5` (integration), `f9bf325`/`8ce8266`/`dad7567` (analysis), `1ddfb65`/`2b08dfb` (verification).
- **Retained Limitations:** `SIM-001`, `ENG-001`, `FW-001`, `FW-002`, `MQTT-001`, `ENV-001`, `ENV-002`.
- **Result:** **PASS** — Phase 5 officially completed.

### Report — Phase 6, Task 1: Cost Estimation Architecture Review (2026-12-27)
- **Phase:** Phase 6 – Cost Estimation (Task 1)
- **Test Environment:** Documentation / Design Review Only (no cost estimation code created)
- **Checks Performed:** Inspected Phase 5 APIs (`energy_calculator.py`, `energy_processor.py`, `energy_analysis.py`) and documented requirements, flat-rate tariff design (INR default), optional fixed charge, formulas, rounding policy, proposed modules/models, billing-period design, and limitations in `ELECTRICAL_CALCULATIONS_AND_BILLING.md`.
- **Result:** **PASS** (Design complete; implementation deferred to Phase 6, Task 2).

### Report — Phase 6, Task 2: Electricity Tariff Configuration Tests (2026-12-27)
- **Phase:** Phase 6 – Cost Estimation (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`211 passed in 0.53s`** (`21` new test cases in `tests/unit/test_tariff.py` + `190` existing tests; `0` failed). Verified `TARIFF_EXPORTS_OK`.
- **Covered:** Defaults (`INR`/`₹`, precision `2`), custom currency, zero rate, `Decimal` precision, immutability, negative/`NaN`/`Infinity`/bool/invalid currency/symbol/precision/period/name/naive datetime rejection, half-open `[effective_from, effective_until)` boundary checks, and `from_mapping()`.
- **Result:** **PASS** (Cost engine not yet implemented; Phase 6 not complete).

### Report — Phase 6, Task 3: Electricity Cost Calculation Engine Tests (2026-12-27)
- **Phase:** Phase 6 – Cost Estimation (Task 3)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`221 passed in 0.53s`** (`10` new test cases in `tests/unit/test_cost_calculator.py` + `211` existing tests; `0` failed). Verified `COST_EXPORTS_OK`.
- **Covered:** Single/multi-appliance (`1.5×8 + 2.0×8 = ₹28.00 + ₹50.00 fixed = ₹78.00`), daily fixed charge, empty household, zero energy/rate, duplicate device rejection, negative/`NaN`/`Inf`/invalid tariff rejection, tariff validity boundaries, `ROUND_HALF_UP` display precision, immutability, and `initialized`/`skipped` handling.
- **Result:** **PASS** (Billing-period analysis deferred to Task 4; Phase 6 not complete).

### Report — Phase 6, Task 4: Billing Period & Cost Analysis Tests (2026-12-27)
- **Phase:** Phase 6 – Cost Estimation (Task 4)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`228 passed in 0.55s`** (`7` new test cases in `tests/unit/test_cost_analysis.py` + `221` existing tests; `0` failed). Verified `COST_ANALYSIS_EXPORTS_OK`.
- **Covered:** Daily multi-appliance cost, month bounds (`28`, `29` leap, `30`, `31` Dec→Jan), daily/billing-period fixed charges, empty/incomplete warnings, duplicate & skipped handling, closing-timestamp boundary attribution, mixed-tariff rejection, and frozen immutability.
- **Result:** **PASS** (Phase 6 not yet marked complete).

### Report — Phase 6, Task 5: Automated Cost Verification Audit (2026-12-27)
- **Phase:** Phase 6 – Cost Estimation (Task 5)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`235 passed in 0.53s`** (`7` new verification cases in `tests/unit/test_cost_verification.py` + `228` existing tests; `0` failed). Public export check: **`EXPORTS_OK 40`**.
- **Verified:** Hand-calculated Examples A–E (`ROUND_HALF_UP`, no premature intermediate rounding), `ceil(duration_days)` daily fixed-charge boundaries (`12 h→1`, `24 h→1`, `24 h+1 s→2`, `30 d→30`), exact half-open tariff/period boundaries, mixed-tariff rejection, and full `VirtualHomeSimulator` → `DataCollectionManager` → `PowerCalculationSink` → `EnergyCalculationProcessor` → `summarize_energy_results()` → `calculate_household_cost()` + MQTT 10-field compatibility.
- **Audit Note:** `TariffConfig.currency` checks 3-letter uppercase format (`^[A-Z]{3}$`), not full ISO 4217 membership.
- **Defects Found:** None.
- **Result:** **PASS** (Phase 6 complete).

### Report — Phase 6, Task 6: Final Phase 6 Checkpoint (2026-12-27)
- **Phase:** Phase 6 – Cost Estimation (**COMPLETED**)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q` and `import backend.calculations`
- **Actual Result:** **`235 passed in 0.51s`** (`0` failed); public exports **`EXPORTS_OK 40`** (Task 5 run recorded `235 passed in 0.53s`).
- **Phase 6 Commit Milestones:** `d27b506` (Task 1), `aff797c`/`9fd8abe`/`dc9d69a` (Task 2), `5c56951`/`fdeeac2`/`f17e551` (Task 3), `faf3579`/`5a75228`/`f3c5148` (Task 4), `8eea5ad`/`55dfa29` (Task 5).
- **Retained Limitations:** `COST-001`, `COST-002`, `SIM-001`, `ENG-001`, `FW-001`, `FW-002`, `MQTT-001`, `ENV-001`, `ENV-002`.
- **Result:** **PASS** — Phase 6 officially completed.

### Report — Phase 7, Task 1: Dashboard Architecture Review (2026-12-27)
- **Phase:** Phase 7 – Dashboard Integration (Task 1)
- **Test Environment:** Documentation / Design Review Only (no Streamlit UI or tests created)
- **Checks Performed:** Verified reuse of existing Phase 1–6 APIs, Streamlit/Plotly/Pandas stack, `DashboardDataProvider` interface, rerun-safe bounded session state, Plotly chart specifications, empty/stale/error handling, and deferred Phase 9 persistence limitation in `DASHBOARD_DESIGN.md`.
- **Result:** **PASS** (Design complete; implementation deferred to Phase 7, Task 2).

### Report — Phase 7, Task 2: Dashboard Foundation Tests (2026-12-27)
- **Phase:** Phase 7 – Dashboard Integration (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `streamlit 1.69.0`, `plotly 6.9.0`, `pandas 2.3.3`, `pytest 9.2.0`)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`240 passed in 2.51s`** (`5` new tests in `tests/unit/test_dashboard_foundation.py` + `235` existing tests; `0` failed). Verified config defaults, missing-value `"Unavailable"` formatting, empty-data Plotly chart builders returning `None`, all 5 page imports, and `dashboard/app.py` AST/import check.
- **Limitation:** `streamlit.testing.v1.AppTest` hung in the restricted sandbox environment and was replaced with deterministic non-blocking import/AST verification (logged as `DASH-001`). Live browser visual verification has **not** been performed yet.
- **Result:** **PASS** (Foundation verified; live integration deferred to Task 3).

### Report — Phase 7, Task 3: Live Simulation Dashboard Integration Tests (2026-12-27)
- **Phase:** Phase 7 – Dashboard Integration (Task 3)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; no `AppTest` per `DASH-001`, no live MQTT broker)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`244 passed in 3.39s`** (later **`246 passed in 2.89s`** after Task 3 verification audit added session-state and collection-failure tests). Verified provider initialization, empty/no-tariff `None` KPIs, monotonic sampling gate, energy accumulation, stale detection (`> 3 × refresh_interval_s`), bounded `deque` history cap, explicit `TariffConfig` cost calculation, session state preservation, failed collection handling, and invalid config rejection.
- **Limitation:** Live browser visual verification has not been performed yet.
- **Result:** **PASS**

### Report — Phase 7, Task 4: Energy and Cost Analytics Integration Tests (2026-12-27)
- **Phase:** Phase 7 – Dashboard Integration (Task 4)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; no `AppTest` per `DASH-001`, no real-time sleeps)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`253 passed in 2.21s`** (`7` new deterministic tests in `tests/unit/test_dashboard_analytics.py` + `246` existing tests; `0` failed). Verified empty analytics, exclusion of `initialized`/`skipped`/duplicate results, UTC hourly and daily grouping, partial-period flagging, appliance filtering scoping snapshots & buckets, missing-tariff unavailable cost, valid-tariff `Decimal` household/appliance/daily cost (fixed charge applied once), invalid tariff object safety, empty chart builders, and read-only provider accessors.
- **Limitation:** Live browser visual verification has not been performed yet. Persistent multi-day history is deferred to Phase 9.
- **Result:** **PASS**

### Report — Phase 7, Task 5: Usability and Integration Validation (2026-12-27)
- **Phase:** Phase 7 – Dashboard Integration (Task 5)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; no `AppTest` per `DASH-001`, no browser automation in sandbox)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`258 passed in 2.72s`** (`5` new deterministic validation tests in `tests/unit/test_dashboard_validation.py` + `253` existing tests; `0` failed). Verified removal of stale `LIVE_INTEGRATION_NOTICE`, friendly freshness labels, formatted Appliances table rows (with and without tariff/missing values), manual sample deduplication on immediate rerun, and consistent `"Unavailable"` formatting.
- **Browser Visual Verification:** **Not performed** inside the sandbox.
- **Result:** **PASS**

### Report — Phase 7, Task 6: Final Phase 7 Checkpoint & User Browser Verification (2026-12-27)
- **Phase:** Phase 7 – Dashboard Integration (**COMPLETED**)
- **Automated Regression Suite (Latest Recorded Result — No Code/Test Changes in Task 6):** **`258 passed in 2.72s`** (`0` failed; covers Phases 1–7, including dashboard foundation, integration, analytics, and usability validation tests). Note: not rerun in Task 6 because only documentation changed.
- **Automated Testing Limitation (`DASH-001`):** `streamlit.testing.v1.AppTest.from_file()` remains unusable in the restricted Windows sandbox due to hanging.
- **User-Reported Local Browser Verification (Project Author, Akash Das — NOT independently executed by Antigravity):**
  1. Dashboard launches successfully — **Confirmed**
  2. All five pages open without errors — **Confirmed**
  3. Overview displays simulation readings after sampling — **Confirmed**
  4. Appliance table displays correctly — **Confirmed**
  5. Energy charts populate when data is available — **Confirmed**
  6. Cost remains unavailable without a tariff — **Confirmed**
  7. Provider state survives page navigation — **Confirmed**
  8. System Information shows manual refresh mode — **Confirmed**
- **Result:** **PASS** — **Phase 7 – Dashboard Integration** officially completed.

### Report — Phase 8, Task 1: Alert System Requirements & Architecture Review (2026-12-27)
- **Phase:** Phase 8 – Alert Generation (Task 1)
- **Test Environment:** Documentation / Design Review Only (no alert code or tests created)
- **Checks Performed:** Inspected actual Phase 2–7 modules (`python_simulation/`, `backend/calculations/`, `backend/alerts/`, `dashboard/`) and documented objectives, 5 alert categories, severity levels, rule schema & validation, lifecycle state machine, duplicate suppression & cooldown, non-blocking integration architecture, dashboard requirements, Phase 8 in-memory vs. Phase 9 SQLite boundaries, deterministic testing plan, and open questions in `ALERT_GENERATION_SYSTEM.md`.
- **Result:** **PASS**

### Report — Phase 8, Task 2: Alert Models & Configuration Tests (2026-12-27)
- **Phase:** Phase 8 – Alert Generation (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; no `AppTest`, no real-time sleeps)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`291 passed in 3.31s`** (`33` new deterministic test cases in `tests/unit/test_alert_models.py` + `258` existing tests; `0` failed). Verified enums (`AlertCategory`, `AlertSeverity`, `AlertStatus`), empty `DEFAULT_ALERT_RULES`, valid/invalid `AlertRule` cases (including hysteresis, voltage range, `NaN`/`Inf`, negative, unit/operator mismatches, duplicate `rule_id`), `Alert` model timestamp/status consistency, and deterministic `to_dict()` / `from_mapping()` round-trips.
- **Note:** All numeric test thresholds are illustrative fixtures only, not electrical safety limits. Detection engine and lifecycle transitions are not yet implemented.
- **Result:** **PASS**

### Report — Phase 8, Task 3: Alert Detection Engine Tests (2026-12-27)
- **Phase:** Phase 8 – Alert Generation (Task 3)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; no `AppTest`, no real-time sleeps)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`299 passed in 3.63s`** (`8` new test functions covering 25+ scenarios in `tests/unit/test_alert_detection.py` + `291` existing tests; `0` failed). Verified empty default rules, `>`/`>=` operators, household & appliance scopes, target filtering, consecutive reading reset, timestamp-based duration, duplicate/out-of-order guards, non-finite measurement rejection, integrated-only deduplicated high-energy detection, voltage range + hysteresis band, single-threshold hysteresis, abnormal usage, data quality (`CollectionResult` + `data_age_s`), multi-device isolation, and `.reset()`.
- **Note:** Lifecycle manager, cooldowns, and dashboard Alerts UI are not yet implemented.
- **Result:** **PASS**

### Report — Phase 8, Task 4: Alert Lifecycle & Management Tests (2026-12-27)
- **Phase:** Phase 8 – Alert Generation (Task 4)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; no `AppTest`, no real-time sleeps)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`305 passed in 3.23s`** (`6` test functions covering all 28 lifecycle scenarios in `tests/unit/test_alert_lifecycle.py` + `299` existing tests; `0` failed). Verified init/history limit validation, pending/holding/trigger behavior, `first_detected_at` preservation, `peak_value`/`occurrence_count` updates, multi-device & multi-rule isolation, acknowledgement semantics/idempotency/errors, auto-resolution, repeat clear safety, cooldown suppression, reactivation after cooldown, bounded history trimming without dropping active alerts, and immutable tuple snapshots.
- **Note:** Dashboard Alerts page, live pipeline integration, and SQLite persistence are not yet implemented.
- **Result:** **PASS**

### Report — Phase 8, Task 5: Dashboard Alert Integration Tests (2026-12-27)
- **Phase:** Phase 8 – Alert Generation (Task 5)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; no `AppTest` per `DASH-001`, no browser automation in sandbox)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`310 passed in 3.63s`** (`5` new integration tests in `tests/unit/test_dashboard_alert_integration.py` + updated 6-page count checks + `305` existing tests; `0` failed). Verified empty default rules, shared rule wiring to engine & lifecycle manager, rerun deduplication, acknowledgement persistence during continued violation, isolated provider alert state, error isolation when alert evaluation raises, session-state preservation, and empty history row formatting.
- **Manual Browser Verification:** **Not performed** in sandbox (checklist provided for local run).
- **Result:** **PASS**

### Report — Phase 8, Task 6: Final Phase 8 Checkpoint (2026-12-27)
- **Phase:** **Phase 8 – Alert Generation Completed** (Tasks 1–6)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`310 passed in 2.52s`** (`0` failed; matches Task 5 baseline of `310 passed in 3.63s`). Covers all Phase 1–8 tests including alert models/config (`test_alert_models.py`), detection engine (`test_alert_detection.py`), lifecycle manager (`test_alert_lifecycle.py`), and dashboard alert integration (`test_dashboard_alert_integration.py`).
- **Manual Browser Verification:** **Not performed** by Antigravity inside the restricted Windows sandbox (`DASH-001`); remains user's local responsibility.
- **Retained Limitations:** `ALERT-001`, `ALERT-002`, `ALERT-003`, `DASH-001`, `DASH-002`, `DASH-003`, `SIM-001`, `FW-001`, `FW-002`, `MQTT-001`, `ENG-001`, `COST-001`, `COST-002`, `ENV-001`, `ENV-002`.
- **Result:** **PASS** — **Phase 8 – Alert Generation** officially completed; ready for **Phase 9 – Data Logging**.

### Report — Phase 9, Task 1: Data Logging Requirements & Architecture Review (2026-12-27)
- **Phase:** Phase 9 – Data Logging (Task 1)
- **Test Environment:** Documentation / Design Review Only (no SQLite code, schema, or tests created)
- **Checks Performed:** Inspected `backend/database/` (`.gitkeep` only), `.gitignore` (`*.db`, `*.sqlite*`, `data/*` already excluded), and actual Phase 1–8 models. Authored complete Phase 9 architecture in `DATABASE_DESIGN.md` covering SQLite rationale, ER diagram, repository layout, duplicate prevention, decimal-as-TEXT tariff snapshots, synchronous atomic writes, restart recovery, retention, security, and temporary-DB testing plan.
- **Result:** **PASS**

### Report — Phase 9, Task 2: Database Schema & Repository Design Tests (2026-12-27)
- **Phase:** Phase 9 – Data Logging (Task 2)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; `tmp_path` temporary SQLite DBs only)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`315 passed in 3.08s`** (`5` new test functions covering 23 scenarios in `tests/unit/test_database_schema.py` + `310` existing tests; `0` failed). Verified default/env/relative/absolute/invalid path resolution, no import-time DB creation, parent dir creation, all 9 tables, schema version recording, idempotent init, FK/busy_timeout/WAL pragmas, FK/CHECK/UNIQUE constraints (including partial unique indexes for integrated vs. initialized/skipped energy records & `alert_events` dedup), atomic migration rollback, unsupported schema version error, and repository Protocol imports.
- **Note:** Full repository CRUD and live pipeline persistence are not yet implemented (deferred to Tasks 3–5).
- **Result:** **PASS**

### Report — Phase 9, Task 3: SQLite Repository Implementation Tests (2026-12-27)
- **Phase:** Phase 9 – Data Logging (Task 3)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; `tmp_path` temporary SQLite DBs only)
- **Command Run:** `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Result:** **`322 passed in 3.46s`** (`7` new test functions across 5 modules: `test_measurement_repository.py`, `test_power_repository.py`, `test_energy_repository.py`, `test_cost_repository.py`, `test_alert_repository.py` + `315` existing tests; `0` failed). Verified CRUD, UTC round-trips, partial unique indexes (`integrated` vs. `initialized`/`skipped`), integrated-only energy totals, `Decimal`-as-`TEXT` tariff/cost precision, immutable tariff hash reuse with targeted `ON CONFLICT(tariff_hash) DO NOTHING` (CHECK errors propagate), alert upsert + deduplicated chronological `alert_events`, FK error propagation (not swallowed), and atomic multi-repo rollback.
- **Note:** Live pipeline persistence integration and dashboard historical analytics are not yet implemented (deferred to Tasks 4–5).
- **Result:** **PASS**

### Report — Phase 9, Task 4: Measurement, Power & Energy Logging Integration Tests (2026-12-27)
- **Phase:** Phase 9 – Data Logging (Task 4)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; `tmp_path` temporary SQLite DBs only)
- **Commands Run:** `.\.venv\Scripts\python.exe -m pytest tests/unit/test_persistence_integration.py -v` and `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Results:** Focused suite **`6 passed in 1.57s`**; full regression suite **`328 passed in 4.05s`** (`0` failed). Verified end-to-end provider cycle persistence (`sensor_measurements`, `power_records`, `energy_records`), default dashboard startup wiring in `dashboard/state.py` via `SQLITE_DB_PATH`, automatic energy restoration **before** first new sample on fresh session startup, atomic rollback, failure isolation (both DB init failure and cycle write failure), multi-device recovery excluding `initialized`/`skipped` without double-counting, empty DB safety, and explicit disabled opt-out.
- **Note:** Cost/alert persistence wiring and historical dashboard analytics belong to Task 5.
- **Result:** **PASS**

### Report — Phase 9, Task 5: Cost, Alert History & Historical Data Integration Tests (2026-12-27)
- **Phase:** Phase 9 – Data Logging (Task 5)
- **Test Environment:** Windows / `.venv` (`Python 3.11.0`, `pytest 9.2.0`; `tmp_path` temporary SQLite DBs only)
- **Commands Run:** `.\.venv\Scripts\python.exe -m pytest tests/unit/test_cost_alert_history_integration.py -v` and `.\.venv\Scripts\python.exe -m pytest -q`
- **Actual Results:** Focused suite **`4 passed`**; full regression suite **`332 passed`** (`0` failed). Verified immutable tariff snapshot hashing & reuse, automatic daily cost summary persistence on eligible integrated cycles (zero writes on `tariff=None` or reruns), exact `Decimal` cost summary persistence & retrieval, alert lifecycle transition persistence (`created`, `acknowledged`, `updated`, `resolved`), restart restoration without duplicate events, corrupt DB restoration safety, and bounded historical retrieval.
- **Result:** **PASS**

### Report — Phase 9, Task 6: Final Phase 9 Checkpoint (2026-12-27)
- **Phase:** **Phase 9 – Data Logging Completed** (Tasks 1–6)
- **Commands Run:**
  - `.\.venv\Scripts\python.exe -m pytest tests/unit/test_database_schema.py tests/unit/test_measurement_repository.py tests/unit/test_power_repository.py tests/unit/test_energy_repository.py tests/unit/test_cost_repository.py tests/unit/test_alert_repository.py tests/unit/test_persistence_integration.py tests/unit/test_cost_alert_history_integration.py -q` → **`22 passed in 2.12s`**
  - `.\.venv\Scripts\python.exe -m pytest -q` → **`332 passed in 3.72s`** (`0` failed)
  - `.\.venv\Scripts\python.exe -m compileall -q backend dashboard python_simulation` → clean exit `0`
  - `git ls-files "*.db" "*.sqlite" "*.sqlite3" "*.db-wal" "*.db-shm"` → empty (no accidentally tracked DB files)
- **Manual Browser Verification:** Not performed inside sandbox (`DASH-001`).
- **Result:** **PASS** — **Phase 9 – Data Logging** officially completed; ready for **Phase 10 – GitHub Upload**.

---

## 3. Test Report Template (For Future Phases)

```markdown
### Report — <Phase / Feature Name> (YYYY-MM-DD)
- **Phase:** Phase X
- **Test Environment:** Simulation / Physical Hardware / Unit Test
- **Commands / Procedure Run:**
  - ...
- **Expected Result:**
  - ...
- **Actual Result:**
  - ...
- **Result:** PASS / FAIL / BLOCKED
- **Notes / Issues Logged:** Link to DEBUGGING_AND_KNOWN_ISSUES.md if applicable
```
