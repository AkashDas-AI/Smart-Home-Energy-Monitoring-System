"""SQLite implementation of ``EnergyRepository`` respecting partial unique indexes.

Author: Akash Das
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
import sqlite3
from typing import Any

from backend.calculations.energy_calculator import EnergyCalculationResult
from backend.database.repositories._helpers import (
    RepositoryError,
    is_unique_violation,
    normalize_utc_iso,
    upsert_device,
)


def _derive_interval_bounds(result: EnergyCalculationResult) -> tuple[str, str]:
    closing_iso = normalize_utc_iso(result.timestamp, "timestamp")
    closing_dt = datetime.fromisoformat(closing_iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    if result.status == "integrated":
        if result.elapsed_seconds is None or not math.isfinite(result.elapsed_seconds) or result.elapsed_seconds <= 0:
            raise RepositoryError(
                "integrated EnergyCalculationResult requires elapsed_seconds > 0"
            )
        start_dt = closing_dt - timedelta(seconds=float(result.elapsed_seconds))
        start_iso = start_dt.isoformat().replace("+00:00", "Z")
        return start_iso, closing_iso
    return "", closing_iso


def _row_to_energy_result(row: sqlite3.Row) -> EnergyCalculationResult:
    warnings_list = json.loads(row["warnings_json"]) if row["warnings_json"] else []
    return EnergyCalculationResult(
        device_id=row["device_id"],
        timestamp=row["timestamp_utc"],
        source=row["source"],
        active_power_w=float(row["active_power_w"]),
        previous_active_power_w=(
            float(row["previous_active_power_w"])
            if row["previous_active_power_w"] is not None
            else None
        ),
        elapsed_seconds=(
            float(row["elapsed_seconds"]) if row["elapsed_seconds"] is not None else None
        ),
        delta_energy_kwh=float(row["delta_energy_kwh"]),
        accumulated_energy_kwh=float(row["accumulated_energy_kwh"]),
        status=row["status"],
        warnings=tuple(str(w) for w in warnings_list),
    )


class SqliteEnergyRepository:
    """SQLite repository for Phase 5 ``EnergyCalculationResult`` intervals."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def insert_energy_result(
        self,
        result: EnergyCalculationResult,
        *,
        auto_register_device: bool = True,
    ) -> bool:
        """Persist one ``EnergyCalculationResult``; return ``False`` on exact duplicate."""
        if not isinstance(result, EnergyCalculationResult):
            raise RepositoryError("result must be an EnergyCalculationResult instance")

        interval_start_utc, interval_end_utc = _derive_interval_bounds(result)

        if auto_register_device:
            status_label = "ON" if result.active_power_w > 0.0 else "OFF"
            upsert_device(
                self._conn,
                device_id=result.device_id,
                source=result.source,
                appliance_status=status_label,
                last_seen_at_utc=interval_end_utc,
            )

        try:
            self._conn.execute(
                """
                INSERT INTO energy_records (
                    device_id, timestamp_utc, interval_start_utc, interval_end_utc,
                    source, active_power_w, previous_active_power_w, elapsed_seconds,
                    delta_energy_kwh, accumulated_energy_kwh, status, warnings_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    result.device_id,
                    interval_end_utc,
                    interval_start_utc,
                    interval_end_utc,
                    result.source,
                    result.active_power_w,
                    result.previous_active_power_w,
                    result.elapsed_seconds,
                    result.delta_energy_kwh,
                    result.accumulated_energy_kwh,
                    result.status,
                    json.dumps(list(result.warnings)),
                ),
            )
            return True
        except sqlite3.IntegrityError as exc:
            if is_unique_violation(exc):
                return False
            raise RepositoryError(f"Energy result insert failed constraint: {exc}") from exc

    def get_latest_energy_result(
        self,
        device_id: str,
        *,
        source: str | None = None,
    ) -> EnergyCalculationResult | None:
        """Retrieve the latest persisted energy record for restart recovery."""
        if source is not None:
            row = self._conn.execute(
                """
                SELECT * FROM energy_records
                WHERE device_id = ? AND source = ?
                ORDER BY interval_end_utc DESC, id DESC
                LIMIT 1;
                """,
                (device_id, source),
            ).fetchone()
        else:
            row = self._conn.execute(
                """
                SELECT * FROM energy_records
                WHERE device_id = ?
                ORDER BY interval_end_utc DESC, id DESC
                LIMIT 1;
                """,
                (device_id,),
            ).fetchone()
        return _row_to_energy_result(row) if row is not None else None

    def get_energy_results(
        self,
        *,
        device_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
        integrated_only: bool = True,
    ) -> tuple[EnergyCalculationResult, ...]:
        """Retrieve persisted energy records ordered by closing UTC timestamp."""
        clauses: list[str] = []
        params: list[Any] = []
        if integrated_only:
            clauses.append("status = 'integrated'")
        if device_id is not None:
            clauses.append("device_id = ?")
            params.append(device_id)
        if start_utc is not None:
            clauses.append("interval_end_utc >= ?")
            params.append(normalize_utc_iso(start_utc, "start_utc"))
        if end_utc is not None:
            clauses.append("interval_end_utc < ?")
            params.append(normalize_utc_iso(end_utc, "end_utc"))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM energy_records {where} ORDER BY interval_end_utc ASC, id ASC;",
            params,
        ).fetchall()
        return tuple(_row_to_energy_result(r) for r in rows)

    def get_total_integrated_energy_kwh(
        self,
        *,
        device_id: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> float:
        """Sum ``delta_energy_kwh`` strictly across ``status = 'integrated'`` rows."""
        clauses: list[str] = ["status = 'integrated'"]
        params: list[Any] = []
        if device_id is not None:
            clauses.append("device_id = ?")
            params.append(device_id)
        if start_utc is not None:
            clauses.append("interval_end_utc >= ?")
            params.append(normalize_utc_iso(start_utc, "start_utc"))
        if end_utc is not None:
            clauses.append("interval_end_utc < ?")
            params.append(normalize_utc_iso(end_utc, "end_utc"))
        where = " AND ".join(clauses)
        row = self._conn.execute(
            f"SELECT COALESCE(SUM(delta_energy_kwh), 0.0) AS total_kwh FROM energy_records WHERE {where};",
            params,
        ).fetchone()
        return float(row["total_kwh"]) if row is not None else 0.0
