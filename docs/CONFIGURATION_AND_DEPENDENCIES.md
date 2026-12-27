# Configuration and Dependencies

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Pre-Execution — No Dependencies Installed Yet

---

## 1. Installed Dependencies

*No dependencies have been installed yet. This table will be updated strictly as packages are installed during execution phases.*

### 1.1 Python Backend & Simulator Dependencies (Planned)

| Package | Role | Version | Installed? | Phase |
| :--- | :--- | :--- | :--- | :--- |
| `paho-mqtt` (planned) | MQTT client for simulator & backend subscriber | TBD | No | Phase II |
| `streamlit` / dashboard framework (TBD) | Interactive monitoring dashboard | TBD | No | Phase VII |
| `pandas` (planned) | Time-series aggregation & chart data handling | TBD | No | Phase VII |
| `pytest` (planned) | Automated unit & integration testing | TBD | No | Phase IV |
| `python-dotenv` / YAML parser (TBD) | Configuration loading | TBD | No | Phase I |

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

## 3. Environment Notes

- **Operating System:** Windows
- **Workspace Root:** `d:\Projects\Internet of Things (IoT)\Smart Home Energy Monitoring System`
- **Documentation Root:** `docs/`
