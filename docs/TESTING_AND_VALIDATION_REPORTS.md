# Testing and Validation Reports

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Test Plan Initialized — No Application Tests Executed Yet

---

## 1. Testing Strategy Overview

Each phase of the 10-phase roadmap must pass its corresponding validation gate before proceeding. Both **Virtual Simulation** and **Physical ESP32 Hardware** paths will be validated independently and end-to-end.

| Test Category | Scope | Target Phase | Status |
| :--- | :--- | :--- | :--- |
| Documentation Structure Check | Verify `docs/` exists, all filenames uppercase without numeric prefixes, no stray source files | Pre-Execution | Passed (2026-12-27) |
| MQTT Smoke Test | Broker startup, publish/subscribe, LWT disconnect, JSON schema validation | Phase II | Pending |
| Virtual Simulator Tests | Value bounds, realistic load profiles, `"source": "simulated"` tagging, spike mode | Phase III | Pending |
| Electrical & Billing Unit Tests | $S$, $P$, $PF$, trapezoidal kWh integration, gap guards, flat & slab billing math | Phase IV | Pending |
| SQLite Persistence Tests | Schema creation, inserts, `source` filtering, indexes, WAL concurrent access | Phase V | Pending |
| Alert Engine Tests | Static thresholds, sustained load, spike detection, voltage bounds, cooldown suppression | Phase VI | Pending |
| Dashboard Real-Time Tests | Live KPI updates, source badge accuracy, offline/online status handling | Phase VII | Pending |
| Dashboard Historical Tests | Time-range chart accuracy vs. SQLite rows, cost summaries, alert table filtering | Phase VIII | Pending |
| ESP32 Hardware & Calibration Tests | Sensor wiring sanity, reference meter comparison, Wi-Fi reconnect, `"source": "hardware"` | Phase IX | Pending |
| End-to-End Dual-Mode Integration | Simultaneous/alternating simulation & hardware feeds with clean separation | Phase X | Pending |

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
  - Verified virtual sensor requirements and common measurement schema match across `SYSTEM_ARCHITECTURE.md`, `VIRTUAL_SENSOR_SIMULATION.md`, `DATA_FLOW_AND_COMMUNICATION.md`, and `MQTT_PROTOCOL_SPECIFICATION.md` (`"source": "simulation"` vs `"hardware"`).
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
