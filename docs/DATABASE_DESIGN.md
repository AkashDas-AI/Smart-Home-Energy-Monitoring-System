# Database Design & Data Logging Architecture (SQLite)

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Phase:** **Phase 9 – Data Logging Completed** (Tasks 1–6)
- **Database Engine:** SQLite 3 (Python built-in `sqlite3`)
- **Status:** **Completed & Verified** (`332/332` full regression tests; `22/22` focused Phase 9 tests passing). Schema (9 tables, partial unique indexes, 7 query indexes), 5 SQLite repositories, `PersistenceCoordinator`, automatic default dashboard persistence, startup energy & alert restoration, automatic daily cost-summary persistence when tariff configured, and bounded historical dashboard views complete. Ready for **Phase 10 – GitHub Upload**.

---

## 1. Objectives & SQLite Rationale

Phase 9 introduces durable local persistence for the existing virtual-first monitoring system so readings, derived electrical calculations, cost snapshots, and alert lifecycles survive restarts and enable true multi-day/monthly analytics.

**Why SQLite 3?**
- Zero-server, built into Python standard library (zero new dependencies).
- Single portable local file suitable for a student/portfolio IoT system and future Raspberry Pi / edge deployment.
- ACID transactions, foreign-key enforcement (`PRAGMA foreign_keys = ON`), WAL mode (`PRAGMA journal_mode = WAL`) for safe concurrent reads/writes.
- No cloud database or hosted credentials required.

---

## 2. Proposed Module Layout (`backend/database/` — Planned, Not Implemented)

Reuses the existing `backend/database/` directory (instead of introducing a second `backend/storage/` package):

```text
backend/database/
├── __init__.py
├── database.py                        # Connection factory, WAL/FK pragmas, transaction helper
├── schema.py                          # Versioned DDL & schema_migrations table
└── repositories/
    ├── measurement_repository.py      # Raw validated sensor measurements
    ├── power_repository.py            # Phase 4 PowerCalculationResult records
    ├── energy_repository.py           # Phase 5 EnergyCalculationResult & period rollups
    ├── cost_repository.py             # Phase 6 immutable tariff snapshots & cost summaries
    └── alert_repository.py            # Phase 8 Alert instances & lifecycle history
```

---

## 3. Logical Entities & Relationship Design (Planned)

```mermaid
erDiagram
    DEVICES ||--o{ SENSOR_MEASUREMENTS : emits
    DEVICES ||--o{ POWER_RECORDS : calculates
    DEVICES ||--o{ ENERGY_RECORDS : integrates
    DEVICES ||--o{ ALERTS : triggers
    ALERTS ||--o{ ALERT_EVENTS : logs
    TARIFF_SNAPSHOTS ||--o{ COST_SUMMARIES : prices

    SCHEMA_MIGRATIONS {
        int version PK
        string applied_at_utc
        string description
    }
    DEVICES {
        string device_id PK
        string source
        string appliance_status
        string last_seen_at_utc
    }
    SENSOR_MEASUREMENTS {
        int id PK
        string device_id FK
        string timestamp_utc
        string source
        float voltage_v
        float current_a
        float active_power_w
        float energy_kwh
        float power_factor
        float frequency_hz
        string appliance_status
        string validation_status
    }
    POWER_RECORDS {
        int id PK
        string device_id FK
        string timestamp_utc
        string source
        float voltage_v
        float current_a
        float reported_active_power_w
        float active_power_w
        float apparent_power_va
        float reactive_power_var
        float power_factor
        float frequency_hz
        float power_difference_w
        string status
        string warnings_json
    }
    ENERGY_RECORDS {
        int id PK
        string device_id FK
        string timestamp_utc
        string interval_start_utc
        string interval_end_utc
        string source
        float active_power_w
        float previous_active_power_w
        float elapsed_seconds
        float delta_energy_kwh
        float accumulated_energy_kwh
        string status
        string warnings_json
    }
    TARIFF_SNAPSHOTS {
        string tariff_hash PK
        string name
        string rate_per_kwh_text
        string currency
        string currency_symbol
        int display_precision
        string fixed_charge_text
        string fixed_charge_period
        string effective_from_utc
        string effective_until_utc
        string created_at_utc
    }
    COST_SUMMARIES {
        int id PK
        string period_type
        string period_start_utc
        string period_end_utc
        string tariff_hash FK
        string total_energy_kwh_text
        string total_energy_cost_text
        string fixed_charge_text
        string estimated_total_cost_text
        string currency
        int included_interval_count
        int skipped_interval_count
        string generated_at_utc
    }
    ALERTS {
        string alert_id PK
        string rule_id
        string category
        string severity
        string status
        string target_id
        string source
        string unit
        float measured_value
        float threshold
        float min_value
        float max_value
        float peak_value
        int occurrence_count
        string title
        string description
        string first_detected_at_utc
        string last_seen_at_utc
        string acknowledged_at_utc
        string acknowledged_by
        string resolved_at_utc
    }
    ALERT_EVENTS {
        int id PK
        string alert_id FK
        string event_type
        string event_timestamp_utc
        string actor
        string status_after
        float measured_value
        int occurrence_count
        string description
    }
```

### Key Logging Scope Decisions
- **Sensor Measurements:** Persists the validated 10-field schema with `source` (`simulation` / `firmware_mock` / `hardware`).
- **Devices (Auto-Registration Approved):** `devices` rows are registered/upserted automatically on first valid observation using stable `device_id` and `source` values inside the same atomic transaction **before** inserting dependent records. No invented metadata (e.g., room/location) is fabricated.
- **Power Records:** Stores derived `PowerCalculationResult` separately so MQTT payloads stay untouched.
- **Energy Records:** Stores `EnergyCalculationResult` with exact `status` (`"initialized"` / `"integrated"` / `"skipped"`). For `integrated` results, `interval_start_utc` is derived deterministically from closing `timestamp - timedelta(seconds=elapsed_seconds)` and `interval_end_utc = timestamp`. For `initialized` and `skipped` records (where no integration interval exists), `interval_start_utc` is stored as empty string `""` (not `NULL`, because SQLite treats `NULL` values as distinct in `UNIQUE` indexes). Queries summing consumption **must** filter `WHERE status = 'integrated'`.
- **Tariff Snapshots & Cost Summaries:** Monetary/tariff `Decimal` values are stored as exact decimal **TEXT** strings (never binary `REAL` floats!) to preserve rounding integrity. Linking `COST_SUMMARIES` to an immutable `TARIFF_SNAPSHOTS` row ensures historical estimates **never silently change** when active tariffs are edited later.
- **Alerts & Alert Lifecycle Events:** `alerts` stores the **latest current state** per `alert_id` (upserted). A separate immutable **`alert_events`** table preserves meaningful lifecycle history (`created`, `updated`, `acknowledged`, `resolved`) with `event_timestamp_utc`, `actor`, `status_after`, `measured_value`, `occurrence_count`, and `description` — separating current state from historical transitions without generating rows for repeated dashboard reruns or snapshots.

---

## 4. Integration Boundary & Write Flow (Planned)

```text
VirtualHomeSimulator
  → VirtualSimulatorProvider
  → DataCollectionManager
  → PowerCalculationSink
      ├── [original readings] → MqttMeasurementSink (unchanged)
      └── [validated readings + PowerBatchResult + EnergyBatchResult]
            → AlertDetectionEngine → AlertLifecycleManager
            → PersistenceCoordinator (planned: synchronous transactional write)
                  → backend/database/repositories/*
                  → SQLite (.db file in data/)
  → DashboardDataProvider (reads live session state + historical queries from repositories)
```

- **Synchronous First:** Simple transactional SQLite writes per cycle are sufficient for 2-second sampling and avoid premature background-thread complexity.
- **Zero UI Writes:** Streamlit pages never execute SQL directly.
- **Fault Isolation:** Failed DB writes log an error, roll back the transaction, surface a status warning, and **never** stop live simulation, calculations, or alert evaluation.

---

## 5. Duplicate Prevention, Timestamps & Transactions

| Entity | Deterministic Uniqueness Key | Handling |
| :--- | :--- | :--- |
| `devices` | `(device_id)` | Upsert `last_seen_at_utc` |
| `sensor_measurements` | `(device_id, timestamp_utc, source)` | `INSERT OR IGNORE` |
| `power_records` | `(device_id, timestamp_utc, source)` | `INSERT OR IGNORE` |
| `energy_records` (`integrated`) | Partial unique index on `(device_id, source, interval_start_utc, interval_end_utc)` `WHERE status = 'integrated'` | `INSERT OR IGNORE` (accepts adjacent intervals sharing an endpoint; rejects exact replays) |
| `energy_records` (`initialized` / `skipped`) | Partial unique index on `(device_id, source, status, timestamp_utc)` `WHERE status IN ('initialized', 'skipped')` | `INSERT OR IGNORE` (allows distinct timestamps per device/source/status; rejects exact replays) |
| `tariff_snapshots` | `(tariff_hash)` | `INSERT ... ON CONFLICT(tariff_hash) DO NOTHING` (reuses identical snapshot; CHECK/NOT NULL errors remain visible) |
| `cost_summaries` | `(period_type, period_start_utc, period_end_utc, tariff_hash)` | Upsert summary |
| `alerts` | `(alert_id)` | Upsert latest lifecycle state |
| `alert_events` | `(alert_id, event_type, event_timestamp_utc, occurrence_count)` | `INSERT OR IGNORE` (prevents duplicate event rows on replay/rerun) |

- **Timestamps:** Canonical UTC ISO 8601 strings ending in `Z` (`YYYY-MM-DDTHH:MM:SS.ffffffZ` or `Z` normalized to UTC) for lexical ordering and timezone safety.
- **Atomic Transactions:** One logical collection cycle writes measurements, power, energy, and updated alerts within a single `with conn:` transaction.
- **Foreign Keys:** `PRAGMA foreign_keys = ON` enforced on every connection.

---

## 6. Restart Recovery & Resolving Phase 8 In-Memory Limitations

| Current Limitation | How Phase 9 Will Address It (Planned) |
| :--- | :--- |
| `EnergyCalculator` resets on restart (`SIM-001`) | Seed per-device last timestamp, power, and `accumulated_kwh` from latest `energy_records` row on startup |
| Alert state/history lost on restart (`ALERT-003`) | Reload `status IN ('active', 'acknowledged')` rows into `AlertLifecycleManager` and serve history from `alerts` table |
| `_seen_energy_keys` grows unboundedly in memory (`ALERT-003`) | Back duplicate protection with SQLite `UNIQUE(device_id, timestamp_utc, source)` constraint |
| Partial session-only monthly/daily analytics (`DASH-003`) | Query full UTC ranges directly from `energy_records` and `cost_summaries` |
| Manual dashboard refresh (`DASH-002`) | Independent of persistence; historical views remain valid whenever sampled |

---

## 7. Retention, Security & Privacy

- **Growth Estimate (Illustrative):** 4 devices × 1 sample / 2 s = `~172,800` measurement rows/day (~15–30 MB/day with indexes). Configurable retention windows will be added later (e.g., keep raw rows for N days, retain rollups/alerts longer). **No automatic cleanup** in Task 1.
- **Git Exclusion Verified:** `.gitignore` already excludes `*.db`, `*.db-shm`, `*.db-wal`, `*.sqlite`, `*.sqlite3`, `*.log`, and `data/*` (preserving `.gitkeep`).
- **Path Safety & Privacy:** Approved default DB path is **`data/energy_monitoring.db`**, configured via environment variable **`SQLITE_DB_PATH`** (falls back to `data/energy_monitoring.db` when unset). Paths are resolved and validated safely prior to opening; no database file is created during Task 1. Parameterized SQL only; no secrets or full PII logged.
- **Backup:** Copy the SQLite file safely via SQLite's backup API (or while stopped / after WAL checkpoint).

---

## 8. Planned Testing Strategy (Temporary Test DBs Only)

Future Phase 9 tests must use `tmp_path` SQLite files (never the user's real DB) covering:
1. Database initialization, WAL/FK pragmas, and schema migration versioning.
2. CRUD round-trips for all 5 repositories.
3. Transaction rollback on simulated failure.
4. Duplicate prevention across repeated writes (including UTC normalization).
5. `Decimal` exactness via `TEXT` storage for tariffs and cost summaries.
6. Foreign-key enforcement.
7. Restart recovery (energy totals, active alerts, resolved history).
8. Exclusion of `initialized` and `skipped` energy records from consumption sums.
9. Historical UTC queries across day/month boundaries.
10. Full Phase 1–8 regression compatibility (`310+` tests).

---

## 9. Approved Architecture Decisions & Task Boundaries

### Approved Decisions
- **Database Path & Env Var:** Default `data/energy_monitoring.db`; override via `SQLITE_DB_PATH` (fallback to default when unset; safe path resolution/validation; no DB file created in Task 1).
- **Device Registration:** Automatic upsert on first valid observation inside the same transaction before inserting dependent records (no invented metadata).
- **Alert History Separation:** `alerts` holds latest state per `alert_id`; `alert_events` preserves immutable lifecycle history (`created`, `updated`, `acknowledged`, `resolved`).
- **Energy Interval Identity:** Derived `(device_id, source, interval_start_utc, interval_end_utc, status)` prevents rejecting adjacent intervals while blocking duplicate replays across restarts.

### Approved Task Division
- **Task 2 – Database Schema and Repository Design (**Implemented**):**
  - `backend/database/database.py` — `SQLITE_DB_PATH` resolution/validation (`data/energy_monitoring.db` default), `connect_sqlite()` (FKs, busy timeout, WAL mode), `managed_connection()`.
  - `backend/database/schema.py` — `schema_migrations`, v1 DDL for all 9 tables, constraints, CHECKs, 7 query indexes, atomic `apply_migrations()`, `verify_integrity()`, and explicit `initialize_database()`.
  - `backend/database/interfaces.py` — `Protocol` contracts (`MeasurementRepository`, `PowerRepository`, `EnergyRepository`, `CostRepository`, `AlertRepository`).
  - `backend/database/__init__.py` — Clean public exports with zero import-time filesystem side effects.
- **Task 3 – SQLite Storage Layer Implementation (**Implemented**):**
  - `backend/database/repositories/_helpers.py` — `RepositoryError`, `normalize_utc_iso()`, `is_unique_violation()` (strictly `UNIQUE` only; FK/CHECK errors raise), `upsert_device()`, `require_limit()`.
  - `SqliteMeasurementRepository`, `SqlitePowerRepository`, `SqliteEnergyRepository`, `SqliteCostRepository` (with `compute_tariff_hash()`), `SqliteAlertRepository` — all accept caller-owned `sqlite3.Connection` and never commit/rollback independently.
  - Exported via `backend/database/repositories/__init__.py` and `backend/database/__init__.py`.
  - Temporary-DB test suites covering all 5 repositories and multi-repository rollback.
