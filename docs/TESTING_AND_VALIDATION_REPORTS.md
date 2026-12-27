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
