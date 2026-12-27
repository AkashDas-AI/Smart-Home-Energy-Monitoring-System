"""Versioned SQLite schema, migrations, initialization, and integrity checks.

Phase 9 Task 2 creates the schema foundation only — full repository CRUD
implementations and live pipeline persistence belong to Tasks 3–5.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from backend.database.database import DatabaseError, managed_connection, resolve_database_path

Migration = tuple[int, str, str]  # (version, description, sql_ddl)

_SCHEMA_MIGRATIONS_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at_utc TEXT NOT NULL
);
"""

_V1_SCHEMA_DDL = """
CREATE TABLE devices (
    device_id TEXT PRIMARY KEY,
    source TEXT NOT NULL CHECK (source IN ('simulation', 'firmware_mock', 'hardware')),
    appliance_status TEXT NOT NULL CHECK (appliance_status IN ('ON', 'OFF')),
    last_seen_at_utc TEXT NOT NULL
);

CREATE TABLE sensor_measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulation', 'firmware_mock', 'hardware')),
    voltage_v REAL NOT NULL CHECK (voltage_v >= 0.0),
    current_a REAL NOT NULL CHECK (current_a >= 0.0),
    active_power_w REAL NOT NULL CHECK (active_power_w >= 0.0),
    energy_kwh REAL NOT NULL CHECK (energy_kwh >= 0.0),
    power_factor REAL NOT NULL CHECK (power_factor >= 0.0 AND power_factor <= 1.0),
    frequency_hz REAL NOT NULL CHECK (frequency_hz >= 0.0),
    appliance_status TEXT NOT NULL CHECK (appliance_status IN ('ON', 'OFF')),
    validation_status TEXT NOT NULL DEFAULT 'valid' CHECK (validation_status IN ('valid', 'rejected')),
    FOREIGN KEY (device_id) REFERENCES devices(device_id) ON DELETE RESTRICT,
    UNIQUE (device_id, timestamp_utc, source)
);

CREATE TABLE power_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulation', 'firmware_mock', 'hardware')),
    voltage_v REAL NOT NULL CHECK (voltage_v >= 0.0),
    current_a REAL NOT NULL CHECK (current_a >= 0.0),
    reported_active_power_w REAL NOT NULL CHECK (reported_active_power_w >= 0.0),
    active_power_w REAL NOT NULL CHECK (active_power_w >= 0.0),
    apparent_power_va REAL NOT NULL CHECK (apparent_power_va >= 0.0),
    reactive_power_var REAL CHECK (reactive_power_var IS NULL OR reactive_power_var >= 0.0),
    power_factor REAL NOT NULL CHECK (power_factor >= 0.0 AND power_factor <= 1.0),
    frequency_hz REAL NOT NULL CHECK (frequency_hz >= 0.0),
    power_difference_w REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'warning')),
    warnings_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY (device_id) REFERENCES devices(device_id) ON DELETE RESTRICT,
    UNIQUE (device_id, timestamp_utc, source)
);

CREATE TABLE energy_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    interval_start_utc TEXT NOT NULL,
    interval_end_utc TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulation', 'firmware_mock', 'hardware')),
    active_power_w REAL NOT NULL CHECK (active_power_w >= 0.0),
    previous_active_power_w REAL CHECK (previous_active_power_w IS NULL OR previous_active_power_w >= 0.0),
    elapsed_seconds REAL CHECK (elapsed_seconds IS NULL OR elapsed_seconds >= 0.0),
    delta_energy_kwh REAL NOT NULL CHECK (delta_energy_kwh >= 0.0),
    accumulated_energy_kwh REAL NOT NULL CHECK (accumulated_energy_kwh >= 0.0),
    status TEXT NOT NULL CHECK (status IN ('initialized', 'integrated', 'skipped')),
    warnings_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY (device_id) REFERENCES devices(device_id) ON DELETE RESTRICT,
    CHECK (
        (status = 'integrated' AND interval_start_utc != '' AND interval_start_utc < interval_end_utc)
        OR (status IN ('initialized', 'skipped') AND interval_start_utc = '')
    )
);

CREATE TABLE tariff_snapshots (
    tariff_hash TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    rate_per_kwh_text TEXT NOT NULL,
    currency TEXT NOT NULL,
    currency_symbol TEXT NOT NULL,
    display_precision INTEGER NOT NULL CHECK (display_precision >= 0 AND display_precision <= 6),
    fixed_charge_text TEXT NOT NULL,
    fixed_charge_period TEXT NOT NULL CHECK (fixed_charge_period IN ('billing_period', 'daily')),
    effective_from_utc TEXT,
    effective_until_utc TEXT,
    created_at_utc TEXT NOT NULL
);

CREATE TABLE cost_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_type TEXT NOT NULL CHECK (period_type IN ('daily', 'monthly', 'custom')),
    period_start_utc TEXT NOT NULL,
    period_end_utc TEXT NOT NULL,
    tariff_hash TEXT NOT NULL,
    total_energy_kwh_text TEXT NOT NULL,
    total_energy_cost_text TEXT NOT NULL,
    fixed_charge_text TEXT NOT NULL,
    estimated_total_cost_text TEXT NOT NULL,
    currency TEXT NOT NULL,
    included_interval_count INTEGER NOT NULL CHECK (included_interval_count >= 0),
    skipped_interval_count INTEGER NOT NULL CHECK (skipped_interval_count >= 0),
    generated_at_utc TEXT NOT NULL,
    FOREIGN KEY (tariff_hash) REFERENCES tariff_snapshots(tariff_hash) ON DELETE RESTRICT,
    CHECK (period_start_utc < period_end_utc),
    UNIQUE (period_type, period_start_utc, period_end_utc, tariff_hash)
);

CREATE TABLE alerts (
    alert_id TEXT PRIMARY KEY,
    rule_id TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('high_power', 'high_energy', 'voltage_anomaly', 'abnormal_usage', 'data_quality')),
    severity TEXT NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL')),
    status TEXT NOT NULL CHECK (status IN ('pending', 'active', 'acknowledged', 'resolved')),
    target_id TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulation', 'firmware_mock', 'hardware')),
    unit TEXT NOT NULL,
    measured_value REAL,
    threshold REAL,
    min_value REAL,
    max_value REAL,
    peak_value REAL,
    occurrence_count INTEGER NOT NULL CHECK (occurrence_count >= 1),
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    first_detected_at_utc TEXT NOT NULL,
    last_seen_at_utc TEXT NOT NULL,
    acknowledged_at_utc TEXT,
    acknowledged_by TEXT,
    resolved_at_utc TEXT
);

CREATE TABLE alert_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('created', 'updated', 'acknowledged', 'resolved')),
    event_timestamp_utc TEXT NOT NULL,
    actor TEXT,
    status_after TEXT NOT NULL CHECK (status_after IN ('pending', 'active', 'acknowledged', 'resolved')),
    measured_value REAL,
    occurrence_count INTEGER NOT NULL CHECK (occurrence_count >= 1),
    description TEXT NOT NULL,
    FOREIGN KEY (alert_id) REFERENCES alerts(alert_id) ON DELETE CASCADE,
    UNIQUE (alert_id, event_type, event_timestamp_utc, occurrence_count)
);

CREATE UNIQUE INDEX idx_energy_unique_integrated
    ON energy_records(device_id, source, interval_start_utc, interval_end_utc)
    WHERE status = 'integrated';
CREATE UNIQUE INDEX idx_energy_unique_non_integrated
    ON energy_records(device_id, source, status, timestamp_utc)
    WHERE status IN ('initialized', 'skipped');
CREATE INDEX idx_measurements_device_ts ON sensor_measurements(device_id, timestamp_utc);
CREATE INDEX idx_power_device_ts ON power_records(device_id, timestamp_utc);
CREATE INDEX idx_energy_device_interval ON energy_records(device_id, interval_end_utc);
CREATE INDEX idx_energy_status_interval ON energy_records(status, interval_end_utc);
CREATE INDEX idx_cost_summaries_period ON cost_summaries(period_type, period_start_utc, period_end_utc);
CREATE INDEX idx_alerts_status_severity ON alerts(status, severity);
CREATE INDEX idx_alert_events_alert_ts ON alert_events(alert_id, event_timestamp_utc);
"""

SCHEMA_MIGRATIONS: tuple[Migration, ...] = (
    (1, "Initial Phase 9 monitoring schema", _V1_SCHEMA_DDL),
)

CURRENT_SCHEMA_VERSION = SCHEMA_MIGRATIONS[-1][0]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def get_schema_version(conn: sqlite3.Connection) -> int:
    """Return the highest applied migration version, or ``0`` if uninitialized."""
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations';"
    ).fetchone()
    if row is None:
        return 0
    ver_row = conn.execute("SELECT MAX(version) AS max_ver FROM schema_migrations;").fetchone()
    if ver_row is None or ver_row["max_ver"] is None:
        return 0
    return int(ver_row["max_ver"])


def apply_migrations(
    conn: sqlite3.Connection,
    migrations: Sequence[Migration] = SCHEMA_MIGRATIONS,
) -> int:
    """Apply pending schema migrations atomically in ascending version order."""
    if not migrations:
        raise DatabaseError("migrations sequence must not be empty")

    ordered = sorted(migrations, key=lambda m: m[0])
    max_supported = ordered[-1][0]

    conn.execute(_SCHEMA_MIGRATIONS_DDL)
    current_version = get_schema_version(conn)
    if current_version > max_supported:
        raise DatabaseError(
            f"Unsupported database schema version {current_version}; "
            f"maximum supported version is {max_supported}"
        )

    applied_rows = conn.execute("SELECT version FROM schema_migrations;").fetchall()
    applied_versions = {int(r["version"]) for r in applied_rows}

    for version, description, ddl in ordered:
        if version in applied_versions:
            continue
        try:
            conn.execute("BEGIN;")
            for statement in ddl.split(";"):
                stmt = statement.strip()
                if stmt:
                    conn.execute(stmt)
            conn.execute(
                "INSERT INTO schema_migrations (version, description, applied_at_utc) "
                "VALUES (?, ?, ?);",
                (version, description, _utc_now_iso()),
            )
            conn.execute("COMMIT;")
        except sqlite3.Error as exc:
            conn.execute("ROLLBACK;")
            raise DatabaseError(
                f"Migration v{version} ({description}) failed and was rolled back: {exc}"
            ) from exc

    return get_schema_version(conn)


def verify_integrity(conn: sqlite3.Connection) -> bool:
    """Run SQLite ``PRAGMA integrity_check;`` and return ``True`` only if ``'ok'``."""
    row = conn.execute("PRAGMA integrity_check;").fetchone()
    return row is not None and str(row[0]).lower() == "ok"


def initialize_database(
    db_path: str | Path | None = None,
    *,
    project_root: Path | None = None,
    migrations: Sequence[Migration] = SCHEMA_MIGRATIONS,
) -> Path:
    """Explicitly initialize the SQLite database file, schema, and integrity check."""
    resolved = resolve_database_path(db_path, project_root=project_root)
    with managed_connection(
        resolved,
        project_root=project_root,
        create_parent=True,
    ) as conn:
        expected_version = max(m[0] for m in migrations)
        actual_version = apply_migrations(conn, migrations=migrations)
        if actual_version != expected_version:
            raise DatabaseError(
                f"Schema version mismatch after initialization: expected {expected_version}, got {actual_version}"
            )
        if not verify_integrity(conn):
            raise DatabaseError("SQLite integrity check failed after initialization")
    return resolved
