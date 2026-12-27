"""Deterministic unit tests for Phase 9 Task 2 SQLite foundation & schema.

Uses ``tmp_path`` temporary SQLite files only — never touches any real project
database file.

Author: Akash Das
"""

from pathlib import Path
import sqlite3

import pytest

from backend.database import (
    CURRENT_SCHEMA_VERSION,
    DB_PATH_ENV_VAR,
    DEFAULT_BUSY_TIMEOUT_MS,
    DEFAULT_DB_RELATIVE_PATH,
    SCHEMA_MIGRATIONS,
    AlertRepository,
    CostRepository,
    DatabaseError,
    EnergyRepository,
    MeasurementRepository,
    PowerRepository,
    apply_migrations,
    connect_sqlite,
    get_schema_version,
    initialize_database,
    managed_connection,
    resolve_database_path,
    verify_integrity,
)

EXPECTED_TABLES = {
    "schema_migrations",
    "devices",
    "sensor_measurements",
    "power_records",
    "energy_records",
    "tariff_snapshots",
    "cost_summaries",
    "alerts",
    "alert_events",
}


def test_path_configuration_defaults_env_relative_absolute_and_invalid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(DB_PATH_ENV_VAR, raising=False)
    default_resolved = resolve_database_path(project_root=tmp_path)
    assert default_resolved == (tmp_path / DEFAULT_DB_RELATIVE_PATH).resolve()

    # Whitespace env falls back to default
    monkeypatch.setenv(DB_PATH_ENV_VAR, "   ")
    assert resolve_database_path(project_root=tmp_path) == default_resolved

    # Env override (relative path resolved against project_root)
    monkeypatch.setenv(DB_PATH_ENV_VAR, "custom/test.db")
    assert resolve_database_path(project_root=tmp_path) == (tmp_path / "custom" / "test.db").resolve()

    # Explicit absolute path
    abs_path = (tmp_path / "abs.db").resolve()
    assert resolve_database_path(abs_path, project_root=tmp_path) == abs_path

    # Importing / resolving must NOT create the database file
    assert not default_resolved.exists()
    assert not abs_path.exists()

    # Invalid paths
    with pytest.raises(DatabaseError):
        resolve_database_path("", project_root=tmp_path)
    with pytest.raises(DatabaseError):
        resolve_database_path("bad\x00path.db", project_root=tmp_path)
    with pytest.raises(DatabaseError):
        resolve_database_path(tmp_path, project_root=tmp_path)


def test_initialize_creates_parent_tables_version_and_is_idempotent(tmp_path: Path) -> None:
    db_file = tmp_path / "nested" / "dir" / "monitoring.db"
    assert not db_file.parent.exists()

    resolved = initialize_database(db_file)
    assert resolved == db_file.resolve()
    assert db_file.exists()

    with managed_connection(db_file) as conn:
        tables = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%';"
            ).fetchall()
        }
        assert EXPECTED_TABLES.issubset(tables)
        assert get_schema_version(conn) == CURRENT_SCHEMA_VERSION
        assert verify_integrity(conn) is True

        # Check pragmas on connection
        assert conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout;").fetchone()[0] == DEFAULT_BUSY_TIMEOUT_MS
        assert str(conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower() == "wal"

    # Repeated initialization is idempotent and does not reapply migration
    initialize_database(db_file)
    with managed_connection(db_file) as conn:
        count = conn.execute("SELECT COUNT(*) FROM schema_migrations;").fetchone()[0]
        assert count == len(SCHEMA_MIGRATIONS)


def test_foreign_keys_unique_constraints_and_checks(tmp_path: Path) -> None:
    db_file = tmp_path / "constraints.db"
    initialize_database(db_file)

    with managed_connection(db_file) as conn:
        # FK rejects measurement for unregistered device
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO sensor_measurements
                (device_id, timestamp_utc, source, voltage_v, current_a, active_power_w,
                 energy_kwh, power_factor, frequency_hz, appliance_status)
                VALUES ('missing-dev', '2026-12-27T12:00:00Z', 'simulation',
                        230.0, 1.0, 230.0, 0.0, 1.0, 50.0, 'ON');
                """
            )

        # Register device
        conn.execute(
            "INSERT INTO devices (device_id, source, appliance_status, last_seen_at_utc) "
            "VALUES ('dev-a', 'simulation', 'ON', '2026-12-27T12:00:00Z');"
        )

        # Valid adjacent energy intervals sharing endpoint timestamp are BOTH accepted
        conn.execute(
            """
            INSERT INTO energy_records
            (device_id, timestamp_utc, interval_start_utc, interval_end_utc, source,
             active_power_w, previous_active_power_w, elapsed_seconds,
             delta_energy_kwh, accumulated_energy_kwh, status)
            VALUES ('dev-a', '2026-12-27T12:00:10Z', '2026-12-27T12:00:00Z',
                    '2026-12-27T12:00:10Z', 'simulation', 100.0, 100.0, 10.0, 0.001, 0.001, 'integrated');
            """
        )
        conn.execute(
            """
            INSERT INTO energy_records
            (device_id, timestamp_utc, interval_start_utc, interval_end_utc, source,
             active_power_w, previous_active_power_w, elapsed_seconds,
             delta_energy_kwh, accumulated_energy_kwh, status)
            VALUES ('dev-a', '2026-12-27T12:00:20Z', '2026-12-27T12:00:10Z',
                    '2026-12-27T12:00:20Z', 'simulation', 100.0, 100.0, 10.0, 0.001, 0.002, 'integrated');
            """
        )

        # Duplicate exact interval is REJECTED
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO energy_records
                (device_id, timestamp_utc, interval_start_utc, interval_end_utc, source,
                 active_power_w, previous_active_power_w, elapsed_seconds,
                 delta_energy_kwh, accumulated_energy_kwh, status)
                VALUES ('dev-a', '2026-12-27T12:00:10Z', '2026-12-27T12:00:00Z',
                        '2026-12-27T12:00:10Z', 'simulation', 100.0, 100.0, 10.0, 0.001, 0.001, 'integrated');
                """
            )

        # Invalid interval boundary (start >= end) is REJECTED
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO energy_records
                (device_id, timestamp_utc, interval_start_utc, interval_end_utc, source,
                 active_power_w, previous_active_power_w, elapsed_seconds,
                 delta_energy_kwh, accumulated_energy_kwh, status)
                VALUES ('dev-a', '2026-12-27T12:00:30Z', '2026-12-27T12:00:30Z',
                        '2026-12-27T12:00:30Z', 'simulation', 100.0, 100.0, 0.0, 0.0, 0.002, 'integrated');
                """
            )

        # Invalid status is REJECTED
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO energy_records
                (device_id, timestamp_utc, interval_start_utc, interval_end_utc, source,
                 active_power_w, previous_active_power_w, elapsed_seconds,
                 delta_energy_kwh, accumulated_energy_kwh, status)
                VALUES ('dev-a', '2026-12-27T12:00:30Z', '',
                        '2026-12-27T12:00:30Z', 'simulation', 100.0, NULL, NULL, 0.0, 0.002, 'bogus');
                """
            )

        # Multiple distinct initialized & skipped records for same device/source ACCEPTED
        for status in ("initialized", "skipped"):
            for ts in ("2026-12-27T12:01:00Z", "2026-12-27T12:02:00Z"):
                conn.execute(
                    """
                    INSERT INTO energy_records
                    (device_id, timestamp_utc, interval_start_utc, interval_end_utc, source,
                     active_power_w, previous_active_power_w, elapsed_seconds,
                     delta_energy_kwh, accumulated_energy_kwh, status)
                    VALUES ('dev-a', ?, '', ?, 'simulation', 100.0, NULL, NULL, 0.0, 0.002, ?);
                    """,
                    (ts, ts, status),
                )
            # Replaying exact same initialized/skipped timestamp is REJECTED
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO energy_records
                    (device_id, timestamp_utc, interval_start_utc, interval_end_utc, source,
                     active_power_w, previous_active_power_w, elapsed_seconds,
                     delta_energy_kwh, accumulated_energy_kwh, status)
                    VALUES ('dev-a', '2026-12-27T12:01:00Z', '', '2026-12-27T12:01:00Z',
                            'simulation', 100.0, NULL, NULL, 0.0, 0.002, ?);
                    """,
                    (status,),
                )

        # Alert + alert_events uniqueness
        conn.execute(
            """
            INSERT INTO alerts
            (alert_id, rule_id, category, severity, status, target_id, source, unit,
             occurrence_count, title, description, first_detected_at_utc, last_seen_at_utc)
            VALUES ('alert-1', 'r1', 'high_power', 'WARNING', 'active', 'dev-a', 'simulation',
                    'W', 1, 'High Power', 'Test', '2026-12-27T12:00:00Z', '2026-12-27T12:00:00Z');
            """
        )
        conn.execute(
            """
            INSERT INTO alert_events
            (alert_id, event_type, event_timestamp_utc, status_after, occurrence_count, description)
            VALUES ('alert-1', 'created', '2026-12-27T12:00:00Z', 'active', 1, 'Created');
            """
        )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO alert_events
                (alert_id, event_type, event_timestamp_utc, status_after, occurrence_count, description)
                VALUES ('alert-1', 'created', '2026-12-27T12:00:00Z', 'active', 1, 'Duplicate');
                """
            )


def test_failed_migration_rolls_back_and_unsupported_version_raises() -> None:
    conn = connect_sqlite(":memory:")
    try:
        bad_migrations = (
            (1, "Valid v1", "CREATE TABLE t1 (id INTEGER PRIMARY KEY);"),
            (2, "Broken v2", "INVALID SQL SYNTAX HERE;"),
        )
        with pytest.raises(DatabaseError, match="rolled back"):
            apply_migrations(conn, migrations=bad_migrations)
        # v1 succeeded, v2 must NOT be recorded
        assert get_schema_version(conn) == 1

        # Higher version than supported must raise clear error
        conn.execute(
            "INSERT INTO schema_migrations (version, description, applied_at_utc) "
            "VALUES (99, 'Future', '2026-12-27T12:00:00Z');"
        )
        with pytest.raises(DatabaseError, match="Unsupported database schema version 99"):
            apply_migrations(conn)
    finally:
        conn.close()


def test_repository_contracts_are_importable() -> None:
    assert MeasurementRepository is not None
    assert PowerRepository is not None
    assert EnergyRepository is not None
    assert CostRepository is not None
    assert AlertRepository is not None
