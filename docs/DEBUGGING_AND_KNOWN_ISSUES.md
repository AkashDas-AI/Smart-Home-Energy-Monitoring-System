# Debugging and Known Issues

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Active Tracker (No Runtime Issues — Execution Not Started)

---

## 1. Known Issues Tracker

| Issue ID | Phase | Component | Description | Severity | Status | Resolution |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| ENV-001 | Phase 1 | Hardware Tooling | Arduino IDE / `arduino-cli` not detected in PATH or default install paths. | Low | Open | Defer installation until physical ESP32 firmware phase; virtual simulation path is unaffected. |
| ENV-002 | Phase 1 | Python `.venv` | Bundled `pip` inside `.venv` is `22.3` (notice shown that newer pip is available). | Info | Open | Functional as-is; optional upgrade (`python -m pip install --upgrade pip`) can be run later if needed. |
| ENV-003 | Phase 1 | VS Code Config | `.vscode/settings.json` is excluded from Git via `.gitignore` (intentional to avoid committing local IDE settings). | Info | Resolved | Each collaborator can create `.vscode/settings.json` with `${workspaceFolder}/.venv/Scripts/python.exe` as documented. |
| SIM-001 | Phase 2 | Virtual Sensor | In-memory `energy_kwh` resets to `initial_energy_kwh` (`0.0`) on simulator restart; backend `EnergyCalculator` accumulated state **is** now persisted & restored via Phase 9 SQLite (`energy_records`). | Info | Partially Resolved | `EnergyCalculator` recovers integrated energy on startup; virtual sensor's own internal counter remains in-memory. |
| FW-001 | Phase 2 | ESP32 Firmware | No host C++ compiler (`g++`/`clang++`/`cl`) or Arduino IDE/PlatformIO installed; firmware syntax/compilation (including updated `energy_measurement.h`) not yet verified. | Low | Open | Compile `mock_pzem_sensor.cpp` / `main.ino` once a toolchain is installed. |
| FW-002 | Phase 2 | Physical Hardware | No ESP32 or PZEM-004T V3 hardware available; `Pzem004tV3Adapter` returns `HARDWARE_UNAVAILABLE`. | Info | Expected | Physical integration deferred until hardware is available. |
| MQTT-001 | Phase 3 | MQTT Security | Local Mosquitto E2E tests used unauthenticated localhost (`allow_anonymous true`); broker auth/TLS not yet verified against a secured broker. | Info | Open | Configure credentials and TLS before any non-localhost/LAN deployment. |
| ENG-001 | Phase 5 | Time Bucketing | `summarize_energy_by_period()` attributes intervals spanning an hour/day boundary to the closing UTC measurement timestamp. | Info | Expected | Documented design behavior; split-interval interpolation not required for current phase. |
| COST-001 | Phase 6 | Tariff Validation | `TariffConfig.currency` validates 3-letter uppercase format (`^[A-Z]{3}$`), not full ISO 4217 currency membership. | Info | Expected | Documented contract; full ISO registry lookup not added without requirement. |
| COST-002 | Phase 6 | Billing Scope | Daily fixed-charge policy uses `ceil(duration_days)` (duration-based, not calendar-day); slab/ToU tariffs and taxes/subsidies/meter rent are excluded; historical monthly accuracy depends on Phase 9 SQLite persistence. | Info | Expected | Documented scope boundary for Phase 6 estimates. |
| DASH-001 | Phase 7 | Dashboard Testing | `streamlit.testing.v1.AppTest.from_file()` hung in the restricted Windows sandbox environment during automated pytest run. | Low | Open | Replaced with deterministic non-blocking AST/import and helper unit tests; local browser verification completed by user (8/8 checks confirmed). |
| DASH-002 | Phase 7 | Dashboard Refresh | Dashboard UI refresh is manual / on-demand; the `2.0 s` setting controls sampling eligibility only, not automatic browser rerun. | Info | Expected | Documented in `dashboard/README.md` and `DASHBOARD_DESIGN.md`; no auto-refresh dependency or blocking sleep loop added. |
| DASH-003 | Phase 7 | Tariff & History Scope | No default electricity tariff is configured (`tariff=None`, cost shows `Unavailable`). Session history is bounded in memory (`deque(maxlen=300)` power / `1200` energy results). | Info | Expected | Durable historical persistence is deferred to Phase 9 (SQLite). |
| ALERT-001 | Phase 8 | Alert Configuration | `DEFAULT_ALERT_RULES = ()`; no arbitrary electrical thresholds are active by default. | Info | Expected | Users supply explicit validated `AlertRule` instances; no unsafe hardcoded defaults. |
| ALERT-002 | Phase 8 | Abnormal Usage Scope | `abnormal_usage` currently uses deterministic power threshold checks; rolling-baseline ratio and continuous-ON duration checks require additional rule fields not present in current `AlertRule`. | Info | Open | Documented limitation; keep rule schema stable until explicitly extended. |
| ALERT-003 | Phase 8 | Alert State & Deduplication Lifetime | Active/acknowledged alerts and resolved history are now persisted & restored via Phase 9 SQLite (`alerts` + `alert_events`); `_seen_energy_keys` in `AlertDetectionEngine` remains in-memory for the engine instance lifetime. | Info | Partially Resolved | SQLite backs durable alert state & history; engine dedup set remains instance-scoped. |

---

## 2. Pre-Emptive Troubleshooting Checklist

### 2.1 MQTT Broker & Connectivity
- Verify broker service is running and listening on the configured host/port (`1883` default).
- For ESP32 connections, ensure the broker binds to LAN IP (not only `127.0.0.1`) and firewall allows inbound TCP traffic on port `1883`.
- Confirm topic prefix and wildcard subscriptions match [MQTT_PROTOCOL_SPECIFICATION.md](MQTT_PROTOCOL_SPECIFICATION.md).

### 2.2 Virtual Sensor Simulation
- Confirm `"source": "simulation"` is present in every Python simulator payload (and `"firmware_mock"` in C++ mock adapter output).
- Check system clock sync (UTC ISO 8601 timestamps) if backend rejects out-of-order messages.

### 2.3 Physical ESP32 Hardware
- Never use `ADC2` pins on ESP32 for analog sensors while Wi-Fi is active; use `ADC1` pins (`GPIO32`–`GPIO39`).
- Verify logic-level compatibility (`3.3V` vs `5V`) on UART/analog sensor outputs before connecting to ESP32.
- Confirm CT clamp orientation and that it surrounds **only the Live conductor** (not both Live and Neutral).

### 2.4 SQLite Database
- If `database is locked` errors occur during concurrent backend writes and dashboard reads, verify `PRAGMA journal_mode=WAL;` and reasonable busy timeout are enabled.
- Inspect `telemetry_readings` row counts and timestamps when troubleshooting blank dashboard charts.

### 2.5 Electrical Calculations & Alerts
- Check `delta_t` handling if kWh jumps unexpectedly after a restart (verify `max_integration_gap_s`).
- If alerts fire repeatedly, verify cooldown window tracking per `(device_id, alert_type)`.

---

## 3. Debugging Entry Template

```markdown
### Issue: <Short Title> (YYYY-MM-DD)
- **Phase / Component:** Phase X / <Module>
- **Mode:** Simulated / Hardware / Both
- **Symptom:** ...
- **Root Cause:** ...
- **Fix Applied:** ...
- **Verification:** ...
```
