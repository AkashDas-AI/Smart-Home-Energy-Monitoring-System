"""SQLite implementation of ``PowerRepository``.

Author: Akash Das
"""

from __future__ import annotations

from datetime import datetime
import json
import sqlite3
from typing import Any

from backend.calculations.power_calculator import PowerCalculationResult
from backend.database.repositories._helpers import (
    RepositoryError,
    is_unique_violation,
    normalize_utc_iso,
    upsert_device,
)


def _row_to_power_result(row: sqlite3.Row) -> PowerCalculationResult:
    warnings_list = json.loads(row["warnings_json"]) if row["warnings_json"] else []
    return PowerCalculationResult(
        device_id=row["device_id"],
        timestamp=row["timestamp_utc"],
        source=row["source"],
        voltage_v=float(row["voltage_v"]),
        current_a=float(row["current_a"]),
        reported_active_power_w=float(row["reported_active_power_w"]),
        active_power_w=float(row["active_power_w"]),
        apparent_power_va=float(row["apparent_power_va"]),
        reactive_power_var=(
            float(row["reactive_power_var"]) if row["reactive_power_var"] is not None else None
        ),
        power_factor=float(row["power_factor"]),
        frequency_hz=float(row["frequency_hz"]),
        power_difference_w=float(row["power_difference_w"]),
        status=row["status"],
        warnings=tuple(str(w) for w in warnings_list),
    )


class SqlitePowerRepository:
    """SQLite repository for Phase 4 ``PowerCalculationResult`` records."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def insert_power_result(
        self,
        result: PowerCalculationResult,
        *,
        auto_register_device: bool = True,
    ) -> bool:
        """Persist one ``PowerCalculationResult``; return ``False`` on exact duplicate."""
        if not isinstance(result, PowerCalculationResult):
            raise RepositoryError("result must be a PowerCalculationResult instance")

        ts_utc = normalize_utc_iso(result.timestamp, "timestamp")
        if auto_register_device:
            status_label = "ON" if result.active_power_w > 0.0 else "OFF"
            upsert_device(
                self._conn,
                device_id=result.device_id,
                source=result.source,
                appliance_status=status_label,
                last_seen_at_utc=ts_utc,
            )

        try:
            self._conn.execute(
                """
                INSERT INTO power_records (
                    device_id, timestamp_utc, source, voltage_v, current_a,
                    reported_active_power_w, active_power_w, apparent_power_va,
                    reactive_power_var, power_factor, frequency_hz,
                    power_difference_w, status, warnings_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    result.device_id,
                    ts_utc,
                    result.source,
                    result.voltage_v,
                    result.current_a,
                    result.reported_active_power_w,
                    result.active_power_w,
                    result.apparent_power_va,
                    result.reactive_power_var,
                    result.power_factor,
                    result.frequency_hz,
                    result.power_difference_w,
                    result.status,
                    json.dumps(list(result.warnings)),
                ),
            )
            return True
        except sqlite3.IntegrityError as exc:
            if is_unique_violation(exc):
                return False
            raise RepositoryError(f"Power result insert failed constraint: {exc}") from exc

    def get_power_results(
        self,
        *,
        device_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> tuple[PowerCalculationResult, ...]:
        """Retrieve persisted power calculation results ordered by UTC timestamp."""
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
            f"SELECT * FROM power_records {where} ORDER BY timestamp_utc ASC, id ASC;",
            params,
        ).fetchall()
        return tuple(_row_to_power_result(r) for r in rows)

    def get_latest_power_result(
        self,
        device_id: str,
        *,
        source: str | None = None,
    ) -> PowerCalculationResult | None:
        """Retrieve the latest power calculation result for a device."""
        if source is not None:
            row = self._conn.execute(
                """
                SELECT * FROM power_records
                WHERE device_id = ? AND source = ?
                ORDER BY timestamp_utc DESC, id DESC
                LIMIT 1;
                """,
                (device_id, source),
            ).fetchone()
        else:
            row = self._conn.execute(
                """
                SELECT * FROM power_records
                WHERE device_id = ?
                ORDER BY timestamp_utc DESC, id DESC
                LIMIT 1;
                """,
                (device_id,),
            ).fetchone()
        return _row_to_power_result(row) if row is not None else None
