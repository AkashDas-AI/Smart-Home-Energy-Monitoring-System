# Development Roadmap

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Roadmap Structure:** 10 Phases
- **Current Status:** Pre-Execution (Documentation Initialized)

> This document tracks the progression of the entire 10-phase roadmap. Statuses, completion dates, and validation notes will be updated as each phase begins and completes.

---

## Phase Overview

| Phase | Title | Primary Deliverable | Status | Validation Gate |
| :--- | :--- | :--- | :--- | :--- |
| Phase I | Architecture & Project Setup | Folder layout, config template, dependency plan, docs baseline | Documentation Only (Pending Execution) | Structure verified, config schema documented |
| Phase II | MQTT Broker & Communication Layer | Broker setup, topic taxonomy, JSON schema validation, pub/sub smoke test | Pending | Test messages published & received with valid schema |
| Phase III | Virtual Sensor Simulation | Python simulator producing realistic tagged `simulated` electrical data | Pending | Synthetic telemetry published to MQTT within realistic bounds |
| Phase IV | Electrical Calculations & Cost Engine | Active power, PF, kWh accumulation, and tariff cost estimator | Pending | Unit tests confirm math accuracy & kWh integration |
| Phase V | SQLite Database & Persistence Layer | Database schema, repository module, MQTT subscriber ingestion | Pending | Readings persisted accurately with `source` separation |
| Phase VI | Alert Generation System | Threshold/anomaly detection, severity levels, cooldown & DB logging | Pending | High-consumption test cases trigger expected alerts |
| Phase VII | Dashboard — Real-Time Monitoring | Live gauges/cards for V, I, P, PF, kWh, cost, and source badge | Pending | Dashboard updates smoothly with incoming telemetry |
| Phase VIII | Dashboard — Historical Graphs & Alerts | Time-series charts, daily/monthly aggregates, cost view, alert table | Pending | Historical queries match SQLite records and alerts display |
| Phase IX | Physical ESP32 Hardware Integration | Sensor selection finalization, wiring, ESP32 firmware, MQTT publishing | Pending | Live `hardware` readings calibrated & tagged separately |
| Phase X | End-to-End Testing, Calibration & Finalization | Integration tests, dual-mode validation, performance & final docs review | Pending | All test reports pass; documentation fully synchronized |

---

## Detailed Phase Notes

### Phase I — Architecture & Project Setup
- Establish project directory structure (keeping all docs inside `docs/`).
- Define environment variables, configuration file format, and dependency manifest.
- Confirm Python version and broker runtime environment.

### Phase II — MQTT Broker & Communication Layer
- Configure local or containerized MQTT broker.
- Implement topic structure, QoS levels, Last Will and Testament (LWT), and JSON payload contract.
- Document connection details in [MQTT_PROTOCOL_SPECIFICATION.md](MQTT_PROTOCOL_SPECIFICATION.md).

### Phase III — Virtual Sensor Simulation
- Build simulated household load generator (base load + appliance spikes + noise).
- Tag every payload with `"source": "simulated"`.
- Document generator parameters in [VIRTUAL_SENSOR_SIMULATION.md](VIRTUAL_SENSOR_SIMULATION.md).

### Phase IV — Electrical Calculations & Cost Engine
- Implement RMS/apparent/active power helpers, delta-time kWh accumulator, and tariff/slab cost calculator.
- Document formulas, edge cases, and units in [ELECTRICAL_CALCULATIONS_AND_BILLING.md](ELECTRICAL_CALCULATIONS_AND_BILLING.md).

### Phase V — SQLite Database & Persistence Layer
- Create SQLite tables, indexes, and retention helpers.
- Build MQTT ingestion service writing validated telemetry and cumulative energy rows.
- Update [DATABASE_DESIGN.md](DATABASE_DESIGN.md) with finalized DDL.

### Phase VI — Alert Generation System
- Implement configurable high-power, spike, and sustained-load detection rules.
- Add cooldown/deduplication logic and persist alerts to SQLite.
- Update [ALERT_GENERATION_SYSTEM.md](ALERT_GENERATION_SYSTEM.md).

### Phase VII — Dashboard — Real-Time Monitoring
- Build live view displaying voltage, current, active power, power factor, kWh, estimated cost, and connection/source indicator.
- Update [DASHBOARD_DESIGN.md](DASHBOARD_DESIGN.md).

### Phase VIII — Dashboard — Historical Graphs & Alerts
- Add historical time-series plots, period filters, energy/cost summaries, and alert management panel.
- Verify visual output matches stored SQLite data.

### Phase IX — Physical ESP32 Hardware Integration
- Finalize sensor module selection, wiring, voltage/current calibration, and safety verification.
- Flash ESP32 firmware publishing `"source": "hardware"` payloads to MQTT.
- Update [HARDWARE_AND_CIRCUIT_DESIGN.md](HARDWARE_AND_CIRCUIT_DESIGN.md) with actual pinouts, calibration constants, and diagrams.

### Phase X — End-to-End Testing, Calibration & Finalization
- Execute full test suite covering both Virtual Simulation and Physical ESP32 Hardware paths.
- Resolve known issues in [DEBUGGING_AND_KNOWN_ISSUES.md](DEBUGGING_AND_KNOWN_ISSUES.md).
- Finalize [TESTING_AND_VALIDATION_REPORTS.md](TESTING_AND_VALIDATION_REPORTS.md) and [EXECUTION_LOG.md](EXECUTION_LOG.md).

---

## Roadmap Change Log

| Date | Update | Author |
| :--- | :--- | :--- |
| 2026-12-27 | Initialized 10-phase roadmap documentation (pre-execution) | Akash Das / Documentation Setup |
