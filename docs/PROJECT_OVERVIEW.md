# Project Overview

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** **PROJECT STATUS: COMPLETED (10/10 Original Phases)** — Public repository: https://github.com/AkashDas-AI/Smart-Home-Energy-Monitoring-System (`main`, Public)

---

## 1. Objective

The **Smart Home Energy Monitoring System** is an end-to-end Internet of Things (IoT) platform designed to measure, transmit, store, analyze, and visualize residential electrical energy consumption in real time. It calculates cumulative energy usage (kWh), estimates electricity costs, and alerts users to unusually high power consumption.

## 2. Core Goals

1. **Accurate Electrical Monitoring:** Capture or simulate RMS voltage ($V$), RMS current ($I$), active power ($P$), power factor ($PF$), frequency, and cumulative energy ($kWh$).
2. **Dual-Mode Operation:** Support both a **Virtual Sensor Simulation** mode (for hardware-free development, testing, and demonstration) and a **Physical ESP32 Hardware** mode (for live AC mains monitoring).
3. **Reliable Telemetry Transport:** Use MQTT as a decoupled publish/subscribe messaging layer between edge nodes (ESP32 or Virtual Simulator) and the Python backend.
4. **Persistent Historical Storage:** Store time-series telemetry, aggregated energy totals, alert events, and tariff settings in SQLite.
5. **Cost & Billing Estimation:** Translate accumulated kWh into estimated electricity costs using configurable tariff rates or slabs.
6. **Anomaly Detection & Alerts:** Automatically detect unusually high power draw, spikes, or sustained overloads and log/display alerts.
7. **Interactive Visualization:** Present live electrical metrics, historical consumption graphs, cost breakdowns, source indicators, and alerts on a dashboard.

## 3. Dual-Mode Implementation Separation

A foundational rule of this project is strict separation between simulated and physical measurements:

| Aspect | Virtual Sensor Simulation | Physical ESP32 Hardware |
| :--- | :--- | :--- |
| **Data Source** | Python simulator module | ESP32 microcontroller + AC energy sensors |
| **Source Tag** | `simulation` (Python) / `firmware_mock` (C++ interface mock) | `hardware` |
| **Measurement Nature** | Synthetic signals modeled on household appliance load profiles | Real electrical measurements sampled from AC mains |
| **Calibration Required** | No (mathematically generated) | Yes (voltage/current divider & sensor calibration constants) |
| **Documentation File** | [VIRTUAL_SENSOR_SIMULATION.md](VIRTUAL_SENSOR_SIMULATION.md) | [HARDWARE_AND_CIRCUIT_DESIGN.md](HARDWARE_AND_CIRCUIT_DESIGN.md) |

## 4. Scope & Technology Stack

- **Current Scope:** All 10 official roadmap phases are **COMPLETED** and published on GitHub (`python_simulation/`, `backend/mqtt/`, `backend/calculations/`, `backend/alerts/`, `backend/database/`, `dashboard/`, `arduino_code/` interfaces/mock, `tests/`, `docs/`, `images/`, `.github/workflows/ci.yml`). Any subsequent work is optional post-project enhancement outside the original 10-phase scope.
- **Confirmed Stack:** ESP32, PZEM-004T V3 (or suitable AC measurement modules), Python, MQTT (Eclipse Mosquitto), SQLite, Streamlit, Plotly, and Git/GitHub.
- **Root-Level Structure:** Separate directories for `arduino_code/`, `python_simulation/`, `backend/`, `dashboard/`, `config/`, `data/`, `outputs/`, `images/`, `circuit_diagram/`, `tests/`, `scripts/`, and `docs/`.

## 5. Key Terminology

- **RMS (Root Mean Square):** Effective value of an alternating current or voltage waveform.
- **Active Power ($P$):** Real power consumed by a load, measured in watts ($W$) or kilowatts ($kW$).
- **Apparent Power ($S$):** Product of RMS voltage and RMS current, measured in volt-amperes ($VA$).
- **Power Factor ($PF$):** Ratio of active power to apparent power ($P / S$), dimensionless between `0` and `1`.
- **kWh (Kilowatt-Hour):** Unit of cumulative electrical energy consumption equal to 1 kW sustained for 1 hour.
- **MQTT:** Lightweight publish/subscribe messaging protocol ideal for IoT telemetry.
- **Broker:** Central MQTT server (e.g., Eclipse Mosquitto) routing messages between publishers and subscribers.
