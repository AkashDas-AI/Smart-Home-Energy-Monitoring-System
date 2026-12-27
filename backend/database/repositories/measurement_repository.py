"""SQLite implementation of ``MeasurementRepository``.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
import math
import sqlite3
from typing import Any

from backend.database.repositories._helpers import (
    RepositoryError,
    is_unique_violation,
    normalize_utc_iso,
    require_limit,
    upsert_device,
)
from python_simulation.sensors.measurement_validator import (
    ALLOWED_SOURCES,
    ALLOWED_STATUSES,
    REQUIRED_FIELDS,
)


def _row_to_measurement(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "device_id": row["device_id"],
        "timestamp": row["timestamp_utc"],
        "voltage_v": float(row["voltage_v"]),
        "current_a": float(row["current_a"]),
        "active_power_w": float(row["active_power_w"]),
        "energy_kwh": float(row["energy_kwh"]),
        "power_factor": float(row["power_factor"]),
        "frequency_hz": float(row["frequency_hz"]),
        "appliance_status": row["appliance_status"],
        "source": row["source"],
        "validation_status": row["validation_status"],
    }


class SqliteMeasurementRepository:
    """SQLite repository for validated sensor measurements."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def insert_measurement(
        self,
        measurement: Mapping[str, Any],
        *,
        validation_status: str = "valid",
        auto_register_device: bool = True,
    ) -> bool:
        """Persist one validated measurement; return ``False`` on exact duplicate."""
        if not isinstance(measurement, Mapping):
            raise RepositoryError("measurement must be a mapping")
        missing = [f for f in REQUIRED_FIELDS if f not in measurement]
        if missing:
            raise RepositoryError(f"measurement missing required field(s): {missing}")

        device_id = measurement["device_id"]
        if not isinstance(device_id, str) or not device_id.strip():
            raise RepositoryError("device_id must be a non-empty string")
        device_id = device_id.strip()

        source = str(measurement["source"]).strip()
        if source not in ALLOWED_SOURCES:
            raise RepositoryError(f"unsupported source: {source!r}")
        status = str(measurement["appliance_status"]).strip()
        if status not in ALLOWED_STATUSES:
            raise RepositoryError(f"unsupported appliance_status: {status!r}")
        if validation_status not in ("valid", "rejected"):
            raise RepositoryError(f"unsupported validation_status: {validation_status!r}")

        ts_utc = normalize_utc_iso(measurement["timestamp"], "timestamp")

        numeric: dict[str, float] = {}
        for field in (
            "voltage_v",
            "current_a",
            "active_power_w",
            "energy_kwh",
            "power_factor",
            "frequency_hz",
        ):
            val = measurement[field]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
                raise RepositoryError(f"{field} must be a finite numeric value")
            numeric[field] = float(val)

        if auto_register_device:
            upsert_device(
                self._conn,
                device_id=device_id,
                source=source,
                appliance_status=status,
                last_seen_at_utc=ts_utc,
            )

        try:
            self._conn.execute(
                """
                INSERT INTO sensor_measurements (
                    device_id, timestamp_utc, source, voltage_v, current_a,
                    active_power_w, energy_kwh, power_factor, frequency_hz,
                    appliance_status, validation_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    device_id,
                    ts_utc,
                    source,
                    numeric["voltage_v"],
                    numeric["current_a"],
                    numeric["active_power_w"],
                    numeric["energy_kwh"],
                    numeric["power_factor"],
                    numeric["frequency_hz"],
                    status,
                    validation_status,
                ),
            )
            return True
        except sqlite3.IntegrityError as exc:
            if is_unique_violation(exc):
                return False
            raise RepositoryError(f"Measurement insert failed constraint: {exc}") from exc

    def get_measurement(
        self,
        device_id: str,
        timestamp_utc: datetime | str,
        source: str = "simulation",
    ) -> dict[str, Any] | None:
        """Retrieve a single measurement by its natural identity."""
        ts = normalize_utc_iso(timestamp_utc, "timestamp_utc")
        row = self._conn.execute(
            """
            SELECT * FROM sensor_measurements
            WHERE device_id = ? AND timestamp_utc = ? AND source = ?;
            """,
            (device_id, ts, source),
        ).fetchone()
        return _row_to_measurement(row) if row is not None else None

    def get_measurements(
        self,
        *,
        device_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> tuple[dict[str, Any], ...]:
        """Retrieve persisted measurements ordered by UTC timestamp."""
        clauses: list[str] = []
        params: list[Any] = []
        if device_id is not None:
            clauses.append("device_id = ?")
            params.append(device_id)
        if start_utc is not None:
            clauses.append("timestamp_utc >= ?")
            params.append(normalize_utc_iso(start_utc, "start_utc"))
        if end_utc is not None:
            clauses.append("timestamp_utc < ?")
            params.append(normalize_utc_iso(end_utc, "end_utc"))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM sensor_measurements {where} ORDER BY timestamp_utc ASC, id ASC;",
            params,
        ).fetchall()
        return tuple(_row_to_measurement(r) for r in rows)

    def get_recent_measurements(
        self,
        *,
        device_id: str | None = None,
        limit: int = 100,
    ) -> tuple[dict[str, Any], ...]:
        """Retrieve the most recent measurements up to ``limit`` (newest first)."""
        lim = require_limit(limit)
        if device_id is not None:
            rows = self._conn.execute(
                """
                SELECT * FROM sensor_measurements
                WHERE device_id = ?
                ORDER BY timestamp_utc DESC, id DESC
                LIMIT ?;
                """,
                (device_id, lim),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT * FROM sensor_measurements
                ORDER BY timestamp_utc DESC, id DESC
                LIMIT ?;
                """,
                (lim,),
            ).fetchall()
        return tuple(_row_to_measurement(r) for r in rows)
