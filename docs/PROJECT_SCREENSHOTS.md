# Project Screenshots & Visual Documentation Manifest

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Images Directory:** `images/`
- **Baseline Commit:** `f966bc2` (`docs(phase9): finalize data logging documentation and completion`)
- **Capture Status:** **10 of 12 screenshots manually captured & verified** (`PNG`, non-empty, valid via Pillow); **2 items unavailable** (not fabricated)

---

## 1. Screenshot Manifest

| Filename | Dimensions | Size | Demonstrates | Source Type | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `images/01_PROJECT_STRUCTURE.png` | `945 × 1015` | `66,898 B` | Project directory structure (`backend/`, `dashboard/`, `docs/`, `python_simulation/`, `tests/`, `circuit_diagram/`, `images/`) | Local IDE / Explorer | **Captured (Manual)** |
| `images/02_CIRCUIT_DIAGRAM.png` | — | — | Circuit diagram (ESP32 + PZEM-004T V3) | Hardware design | **Unavailable** (`circuit_diagram/` contains `.gitkeep` only — no diagram file exists) |
| `images/03_SENSOR_OUTPUT.png` | `1920 × 1020` | `124,194 B` | `VirtualHomeSimulator` electrical output | Virtual simulation | **Captured (Manual)** |
| `images/04_DASHBOARD_OVERVIEW.png` | `1920 × 1080` | `135,070 B` | Streamlit **Household Overview** with live simulation samples | Virtual simulation | **Captured (Manual)** |
| `images/05_ENERGY_ANALYTICS.png` | `1920 × 1080` | `158,757 B` | Streamlit **Energy Analytics** charts & UTC grouping | Virtual simulation / SQLite | **Captured (Manual)** |
| `images/06_ALERT_SCREEN.png` | `1920 × 1080` | `114,974 B` | Streamlit **Alerts** page | Virtual simulation | **Captured (Manual)** |
| `images/07_ENERGY_COST_REPORT.png` | `1920 × 1080` | `147,885 B` | Streamlit **Cost Analytics** page | Virtual simulation | **Captured (Manual)** |
| `images/08_CSV_LOGS.png` | — | — | Sample CSV log export | Not implemented | **Unavailable** (no CSV export feature exists; SQLite is the implemented persistence layer) |
| `images/09_DATABASE_RECORDS.png` | `1920 × 1020` | `214,904 B` | SQLite database tables & records | SQLite | **Captured (Manual)** |
| `images/10_TEST_RESULTS.png` | `1920 × 1020` | `85,890 B` | Full `pytest` regression run output | Automated tests | **Captured (Manual)** |
| `images/11_GIT_HISTORY.png` | `1920 × 1020` | `149,465 B` | Local Git history (`main`, Phase 9 checkpoint `f966bc2`) | Local Git | **Captured (Manual)** |
| `images/12_SYSTEM_INFORMATION.png` | `1920 × 1080` | `149,711 B` | Streamlit **System Information** page | Virtual simulation | **Captured (Manual)** |

---

## 2. Notes on Unavailable Items

- **`02_CIRCUIT_DIAGRAM.png`:** The existing `circuit_diagram/` folder contains only `.gitkeep`. No hardware schematic was invented or fabricated.
- **`08_CSV_LOGS.png`:** The project does not currently implement a CSV export feature; **SQLite** (`backend/database/`) is the implemented persistence mechanism. No fake CSV artifact was created.

> All dashboard and sensor screenshots reflect **virtual Python simulation data**, not physical ESP32 or PZEM-004T V3 hardware measurements.
