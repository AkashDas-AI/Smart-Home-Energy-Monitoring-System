# Project Screenshots & Visual Documentation Manifest

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Images Directory:** `images/` (already exists; contains `.gitkeep` only)
- **Baseline Commit:** `f966bc2` (`docs(phase9): finalize data logging documentation and completion`)
- **Capture Status:** **Manual capture required** (0 of 12 PNG screenshots captured automatically in the restricted sandbox)

> **Why no placeholder images were committed:** In accordance with project integrity rules, no AI-generated, mocked, or synthetic UI screenshots were created. All 12 screenshots below must be captured directly from your local machine using the exact commands provided.

---

## 1. Screenshot Manifest

| Filename | Intended Content | Source Type | Status | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `images/01_PROJECT_STRUCTURE.png` | VS Code / File Explorer showing `backend/`, `dashboard/`, `docs/`, `python_simulation/`, `tests/`, `circuit_diagram/`, `images/` | Local IDE / OS | Manual capture required | No GUI screenshot tool in sandbox |
| `images/02_CIRCUIT_DIAGRAM.png` | Circuit diagram (ESP32 + PZEM-004T V3 design) | Hardware design | Missing source asset | `circuit_diagram/` currently contains `.gitkeep` only (no diagram image/PDF yet) |
| `images/03_SENSOR_OUTPUT.png` | Terminal output from `VirtualHomeSimulator` (simulated values) | Virtual simulation | Manual capture required | Run simulation command below |
| `images/04_DASHBOARD_OVERVIEW.png` | Streamlit **Household Overview** with collected samples | Virtual simulation | Manual capture required | Sandbox server unreachable from browser |
| `images/05_ENERGY_ANALYTICS.png` | Streamlit **Energy Analytics** charts & UTC grouping | Virtual simulation / SQLite | Manual capture required | Collect ≥2 samples spaced ≥2 s apart |
| `images/06_ALERT_SCREEN.png` | Streamlit **Alerts** page (default empty-rules state, or isolated demo rule) | Virtual simulation | Manual capture required | `DEFAULT_ALERT_RULES = ()` (do not alter defaults permanently) |
| `images/07_ENERGY_COST_REPORT.png` | Streamlit **Cost Analytics** (`Unavailable` with `tariff=None`, or isolated demo tariff) | Virtual simulation | Manual capture required | Default `tariff=None` (do not invent permanent rates) |
| `images/08_CSV_LOGS.png` | Sample CSV view (only if exported separately) | Not implemented | Manual / optional | Project uses **SQLite**; no built-in CSV export feature exists |
| `images/09_DATABASE_RECORDS.png` | SQLite Viewer / `sqlite3` showing the 9 tables | SQLite (read-only / temp DB) | Manual capture required | Do not expose secrets or alter real DB |
| `images/10_TEST_RESULTS.png` | Terminal output of full `pytest` run (`332 passed`) | Automated tests | Manual capture required | Run pytest command below |
| `images/11_GIT_HISTORY.png` | VS Code Source Control / `git log` showing `main` and `f966bc2` | Local Git | Manual capture required | No remote configured (`origin` absent) |
| `images/12_SYSTEM_INFORMATION.png` | Streamlit **System Information** page | Virtual simulation | Manual capture required | Shows source, persistence & manual refresh mode |

---

## 2. Manual Capture Commands (Run Locally in Windows PowerShell)

### A. Launch Streamlit Dashboard (`04`, `05`, `06`, `07`, `12`)
```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```
1. Click **Collect Sample Now** in the sidebar at least twice (wait ≥ 2 seconds between clicks so integrated kWh energy and charts populate).
2. Capture each page at 16:9 maximized resolution using **`Win + Shift + S`** (Snipping Tool) and save under `images/`.
3. Clearly note in captions that data is **virtual simulation**, not physical ESP32/PZEM hardware.

### B. Capture Virtual Sensor Simulation Output (`03_SENSOR_OUTPUT.png`)
```powershell
.\.venv\Scripts\python.exe -c "import json; from python_simulation.simulator import VirtualHomeSimulator; s = VirtualHomeSimulator(); print(json.dumps(s.sample_all(), indent=2))"
```

### C. Capture Full Test Results (`10_TEST_RESULTS.png`)
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

### D. Capture Git History (`11_GIT_HISTORY.png`)
```powershell
git log --oneline --decorate -n 20
```
*(Or open VS Code Source Control Graph showing `main` and `f966bc2`.)*

### E. Inspect SQLite Database Safely (`09_DATABASE_RECORDS.png`)
Open a temporary or read-only copy of `data/energy_monitoring.db` in DB Browser for SQLite / VS Code SQLite Viewer (or run `python -c "import sqlite3; ..."` read-only) showing `devices`, `sensor_measurements`, `power_records`, `energy_records`, `tariff_snapshots`, `cost_summaries`, `alerts`, and `alert_events`.

### F. Circuit Diagram (`02_CIRCUIT_DIAGRAM.png`)
Add your genuine ESP32 + PZEM-004T V3 schematic/diagram file to `circuit_diagram/` first, then copy/export a PNG into `images/02_CIRCUIT_DIAGRAM.png` without altering the original.
