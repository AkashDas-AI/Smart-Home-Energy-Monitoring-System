# Smart Home Energy Monitoring System — Technical Documentation Hub

- **Project Name:** Smart Home Energy Monitoring System
- **Project Author:** Akash Das
- **Documentation Root:** `docs/`
- **Current Phase:** **PROJECT STATUS: COMPLETED (10/10 Original Phases — Phase 10 – GitHub Upload Complete)**
- **Public Repository:** https://github.com/AkashDas-AI/Smart-Home-Energy-Monitoring-System (`main`, Public)
- **Date Initialized:** 2026-12-27
- **Application Status:** Simulation, validation, collection, JSON serialization, MQTT pub/sub, power/energy/cost calculations, 6-page Streamlit/Plotly dashboard, alert generation, SQLite persistence with restart recovery, 10 verified screenshots, and GitHub Actions CI (`332/332` tests passing) published on GitHub

---

## Purpose

This `docs/` folder is the single source of truth for all technical documentation of the **Smart Home Energy Monitoring System**. Every architectural decision, hardware connection, electrical formula, virtual simulation detail, MQTT contract, database schema, configuration value, dependency, execution log, test report, and known issue is maintained strictly inside this folder throughout the 10-phase development roadmap.

---

## Documentation Directory

| Document | Description | Status |
| :--- | :--- | :--- |
| [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) | Vision, objectives, scope, dual-mode design (Virtual vs. Hardware), and glossary | Initialized |
| [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) | 10-phase development roadmap, deliverables, and validation gates | Initialized |
| [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) | High-level system architecture, module breakdown, and component responsibilities | Initialized |
| [DATA_FLOW_AND_COMMUNICATION.md](DATA_FLOW_AND_COMMUNICATION.md) | End-to-end data flow diagrams and sequence flows across all layers | Initialized |
| [HARDWARE_AND_CIRCUIT_DESIGN.md](HARDWARE_AND_CIRCUIT_DESIGN.md) | Physical ESP32 hardware specs, sensor selection, wiring, safety, and circuit diagrams | Planned / Initialized |
| [VIRTUAL_SENSOR_SIMULATION.md](VIRTUAL_SENSOR_SIMULATION.md) | Virtual sensor simulator design, load profiles, and hardware vs. simulated separation | Planned / Initialized |
| [ELECTRICAL_CALCULATIONS_AND_BILLING.md](ELECTRICAL_CALCULATIONS_AND_BILLING.md) | Formulas for V, I, Active Power, Power Factor, kWh accumulation, and cost estimation | Initialized |
| [MQTT_PROTOCOL_SPECIFICATION.md](MQTT_PROTOCOL_SPECIFICATION.md) | MQTT broker topology, topics, QoS, LWT, and JSON telemetry schemas | Initialized |
| [DATABASE_DESIGN.md](DATABASE_DESIGN.md) | Complete Phase 9 SQLite architecture: 9 tables, partial unique indexes, 5 repositories, coordinator, restart recovery & history | Completed (Phase 9) |
| [DASHBOARD_DESIGN.md](DASHBOARD_DESIGN.md) | Streamlit/Plotly dashboard architecture, pages, analytics, manual refresh, and validation (`dashboard/README.md`) | Completed (Phase 7) |
| [ALERT_GENERATION_SYSTEM.md](ALERT_GENERATION_SYSTEM.md) | Complete Phase 8 alert system: enums, rules, detection engine, lifecycle, cooldown, dashboard integration & limits | Completed (Phase 8) |
| [CONFIGURATION_AND_DEPENDENCIES.md](CONFIGURATION_AND_DEPENDENCIES.md) | Installed dependencies, configuration schemas, and environment variables | Empty (Pre-Execution) |
| [EXECUTION_LOG.md](EXECUTION_LOG.md) | Chronological development log of all actions and phase progress | Active |
| [TESTING_AND_VALIDATION_REPORTS.md](TESTING_AND_VALIDATION_REPORTS.md) | Testing strategy, validation procedures, and recorded test results | Active (Awaiting Execution) |
| [DEBUGGING_AND_KNOWN_ISSUES.md](DEBUGGING_AND_KNOWN_ISSUES.md) | Known issues, debugging log, root-cause records, and troubleshooting guide | Active |
| [GIT_VERSION_CONTROL.md](GIT_VERSION_CONTROL.md) | Git repository details, commit conventions, workflow, and phase-wise commit history | Active |
| [PROJECT_SCREENSHOTS.md](PROJECT_SCREENSHOTS.md) | Verified manual project screenshot manifest and notes on unavailable items | Active |
| [GITHUB_ACTIONS_CI.md](GITHUB_ACTIONS_CI.md) | GitHub Actions CI workflow triggers, checks, permissions, and troubleshooting | Configured (Pending Remote Run) |

---

## Documentation Maintenance Rules

1. **Single Location:** All technical documentation files reside exclusively inside `docs/`.
2. **Naming Convention:** All file base names use `FULL_CAPITAL_LETTERS` with underscores and no numerical prefixes or assigned numbers.
3. **Source Clarity:** Virtual Simulation (`simulation`), ESP32 Firmware Mock (`firmware_mock`), and Physical ESP32 Hardware (`hardware`) details are always documented separately and clearly labeled.
4. **Live Updates:** Whenever a module, feature, sensor integration, MQTT topic, calculation, dashboard widget, alert rule, database table, or dependency changes, the corresponding document(s) and [EXECUTION_LOG.md](EXECUTION_LOG.md) must be updated in the same phase.
5. **Traceability:** Every implemented feature must include corresponding verification/validation steps in [TESTING_AND_VALIDATION_REPORTS.md](TESTING_AND_VALIDATION_REPORTS.md).
