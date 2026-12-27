# Smart Home Energy Monitoring System

- **Author & Developer:** Akash Das
- **Current Phase:** Phase 1 – Environment Setup (Folder Structure Initialized)
- **License:** MIT

---

## Overview

An IoT-based **Smart Home Energy Monitoring System** supporting both:

- **Virtual Implementation:** Python-based sensor simulation (`simulated`) for hardware-free development, testing, and demonstration.
- **Physical Implementation:** ESP32 microcontroller with PZEM-004T V3 (or suitable AC measurement modules) (`hardware`) for real-time mains monitoring.

Planned technology stack: **ESP32**, **PZEM-004T V3**, **Python**, **MQTT (Eclipse Mosquitto)**, **SQLite**, **Streamlit**, **Plotly**, and **Git/GitHub**.

---

## Project Structure

- `arduino_code/` — Physical ESP32 firmware (`src/`, `include/`).
- `python_simulation/` — Virtual sensor simulator and household appliance profiles (`sensors/`, `appliances/`).
- `backend/` — MQTT ingestion, electrical calculations & billing, alerts, and SQLite database layer (`mqtt/`, `calculations/`, `alerts/`, `database/`).
- `dashboard/` — Streamlit monitoring UI and Plotly historical visualizations (`components/`, `pages/`).
- `config/` — Project configuration files and templates.
- `data/` — Local runtime SQLite storage (ignored by Git) and optional `sample/` fixtures.
- `outputs/` — Generated reports and exports (`reports/`).
- `images/` — Visual assets, screenshots, and diagrams for documentation.
- `circuit_diagram/` — Hardware schematics and ESP32 wiring diagrams.
- `tests/` — Automated unit and integration tests (`unit/`, `integration/`).
- `scripts/` — Utility, setup, and automation scripts.
- `docs/` — Complete technical documentation hub (start at [docs/INDEX.md](docs/INDEX.md)).

---

## Official 10-Phase Development Roadmap

1. **Phase 1 – Environment Setup** *(In Progress)*
2. **Phase 2 – Sensor Setup**
3. **Phase 3 – Data Collection**
4. **Phase 4 – Power Calculation**
5. **Phase 5 – Energy Consumption Calculation**
6. **Phase 6 – Cost Estimation**
7. **Phase 7 – Dashboard Integration**
8. **Phase 8 – Alert Generation**
9. **Phase 9 – Data Logging**
10. **Phase 10 – GitHub Upload**

For full technical details, architecture diagrams, formulas, MQTT specs, database design, execution logs, and version-control history, see [docs/INDEX.md](docs/INDEX.md).

---

## Project Screenshots

Verified manual screenshots captured from the software-simulated application (see [docs/PROJECT_SCREENSHOTS.md](docs/PROJECT_SCREENSHOTS.md) for full manifest and notes on unavailable items):

| View | Screenshot |
| :--- | :--- |
| Project Structure | ![Project Structure](images/01_PROJECT_STRUCTURE.png) |
| Virtual Sensor Output | ![Sensor Output](images/03_SENSOR_OUTPUT.png) |
| Dashboard Overview | ![Dashboard Overview](images/04_DASHBOARD_OVERVIEW.png) |
| Energy Analytics | ![Energy Analytics](images/05_ENERGY_ANALYTICS.png) |
| Alerts Screen | ![Alerts Screen](images/06_ALERT_SCREEN.png) |
| Energy & Cost Report | ![Energy and Cost Report](images/07_ENERGY_COST_REPORT.png) |
| SQLite Database Records | ![Database Records](images/09_DATABASE_RECORDS.png) |
| Test Results | ![Test Results](images/10_TEST_RESULTS.png) |
| Git History | ![Git History](images/11_GIT_HISTORY.png) |
| System Information | ![System Information](images/12_SYSTEM_INFORMATION.png) |
