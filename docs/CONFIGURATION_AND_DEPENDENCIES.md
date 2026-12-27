# Configuration and Dependencies

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Phase 1 – Environment Setup **Complete** (`.venv`, VS Code interpreter, dependencies, and config files audited & verified)

---

## 1. Installed Dependencies

### 1.1 Python Virtual Environment (`.venv`)

- **Python Version:** `3.11.0`
- **Virtual Environment Path:** `.venv/` (excluded from Git via `.gitignore`)
- **pip Version inside `.venv`:** `22.3`
- **Activation (Windows PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Deactivation:**
  ```powershell
  deactivate
  ```
- **Install from Manifest:**
  ```powershell
  .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  ```

### 1.2 Installed Primary Python Dependencies (Verified in `.venv`)

*Target stack confirmed: ESP32, PZEM-004T V3, Python, MQTT (Eclipse Mosquitto), SQLite, Streamlit, Plotly, Git/GitHub.*

| Package | Role | Spec (`requirements.txt`) | Installed Version | Installed? | Phase |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `paho-mqtt` | MQTT client for simulator & backend subscriber | `>=2.0,<3.0` | `2.2.0` | Yes (`.venv`) | Phase 1 / 3 |
| `streamlit` | Interactive monitoring dashboard | `>=1.35,<2.0` | `1.69.0` | Yes (`.venv`) | Phase 1 / 7 |
| `plotly` | Historical & interactive visualizations | `>=5.20,<7.0` | `6.9.0` | Yes (`.venv`) | Phase 1 / 7 |
| `pandas` | Time-series aggregation & chart data handling | `>=2.2,<3.0` | `2.3.3` | Yes (`.venv`) | Phase 1 / 7 |
| `python-dotenv` | Environment variable loading from `.env` | `>=1.0,<2.0` | `1.2.5` | Yes (`.venv`) | Phase 1 |
| `pytest` | Automated unit & integration testing | `>=8.0,<10.0` | `9.2.0` | Yes (`.venv`) | Phase 1 / 4 |

### 1.2 External Services & Firmware Libraries (Planned)

| Component | Role | Version | Installed? | Phase |
| :--- | :--- | :--- | :--- | :--- |
| Eclipse Mosquitto (planned) | Local MQTT broker | TBD | No | Phase II |
| ESP32 Arduino Core / PlatformIO (TBD) | Firmware build toolchain | TBD | No | Phase IX |
| `PubSubClient` (planned) | ESP32 MQTT client library | TBD | No | Phase IX |
| Sensor Library (e.g., `PZEM004Tv30`) | Hardware energy meter interface | TBD | No | Phase IX |

---

## 2. Planned Configuration Schema

All runtime parameters will be centralized in configuration (e.g., `.env` or `config.yaml` — finalized in Phase I).

| Category | Parameter Key (Planned) | Example Default | Description |
| :--- | :--- | :--- | :--- |
| **MQTT** | `MQTT_HOST` | `localhost` | Broker hostname or IP |
| **MQTT** | `MQTT_PORT` | `1883` | Broker port |
| **MQTT** | `MQTT_USERNAME` / `MQTT_PASSWORD` | `""` | Optional broker credentials |
| **MQTT** | `MQTT_TOPIC_PREFIX` | `smarthome/energy` | Root topic prefix |
| **Database** | `SQLITE_DB_PATH` | `data/energy_monitor.db` | Local SQLite database file path |
| **Simulation** | `SIM_DEVICE_ID` | `sim-node-01` | Virtual node identifier |
| **Simulation** | `SIM_INTERVAL_SECONDS` | `2` | Publish interval in seconds |
| **Simulation** | `SIM_NOMINAL_VOLTAGE` | `230.0` | Nominal simulated mains voltage |
| **Simulation** | `SIM_NOMINAL_FREQUENCY` | `50.0` | Nominal simulated frequency |
| **Billing** | `TARIFF_CURRENCY` | `INR` | Currency label for cost display |
| **Billing** | `TARIFF_MODEL` | `slab` / `flat` | Cost calculation model |
| **Billing** | `FLAT_RATE_PER_KWH` | `TBD` | Flat price per kWh |
| **Calculations** | `MAX_INTEGRATION_GAP_S` | `60` | Max gap allowed for kWh integration |
| **Alerts** | `ALERT_HIGH_POWER_W` | `2500` | Static warning threshold (W) |
| **Alerts** | `ALERT_CRITICAL_POWER_W` | `3500` | Static critical threshold (W) |
| **Alerts** | `ALERT_COOLDOWN_S` | `120` | Minimum seconds between repeat alerts |
| **Alerts** | `ALERT_MIN_VOLTAGE_V` | `200` | Low-voltage threshold (V) |
| **Alerts** | `ALERT_MAX_VOLTAGE_V` | `255` | High-voltage threshold (V) |

---

## 3. Environment Notes & Installed Tools

- **Operating System:** Windows
- **Workspace Root:** `d:\Projects\Internet of Things (IoT)\Smart Home Energy Monitoring System`
- **Documentation Root:** `docs/`
- **Python (Global & `.venv`):** `Python 3.11.0`
- **pip (Global):** `pip 26.1.1` (`pip 22.3` inside `.venv`)
- **Git:** `git version 2.51.0.windows.2`
- **Visual Studio Code:** `1.151.1` (`x64`)
- **Arduino IDE / `arduino-cli`:** Not detected (required only when physical ESP32 integration begins)
- **Eclipse Mosquitto:** Installed locally at `C:\Program Files\mosquitto\mosquitto.exe` (verified via temporary local integration smoke test on `127.0.0.1:18831`).
- **Gitignore Verification:** Confirmed `.venv/` and `.env` are ignored via `git check-ignore`.
- **VS Code Interpreter:** Configured in `.vscode/settings.json` (gitignored, local) using `${workspaceFolder}/.venv/Scripts/python.exe` with `python.terminal.activateEnvironment: true` (no machine-specific absolute paths).
- **Dependency Integrity:** `pip check` reported `No broken requirements found.`; `pip install --no-index -r requirements.txt` confirmed all declared dependencies are satisfied.
- **Tariff Configuration (`backend/calculations/tariff.py`):** Uses Python standard library `decimal.Decimal` (no new dependency). Constructed explicitly via `TariffConfig(...)` or `TariffConfig.from_mapping(...)`; does not read `.env` implicitly.
