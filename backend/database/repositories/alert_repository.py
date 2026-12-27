"""SQLite implementation of ``AlertRepository`` (latest state + lifecycle events).

Author: Akash Das
"""

from __future__ import annotations

from datetime import datetime
import sqlite3
from typing import Any

from backend.alerts.models import Alert
from backend.database.repositories._helpers import (
    RepositoryError,
    is_unique_violation,
    normalize_utc_iso,
    require_limit,
)


def _row_to_alert(row: sqlite3.Row) -> Alert:
    return Alert(
        alert_id=row["alert_id"],
        rule_id=row["rule_id"],
        category=row["category"],
        severity=row["severity"],
        status=row["status"],
        target_id=row["target_id"],
        title=row["title"],
        description=row["description"],
        first_detected_at=row["first_detected_at_utc"],
        last_seen_at=row["last_seen_at_utc"],
        source=row["source"],
        unit=row["unit"],
        measured_value=(
            float(row["measured_value"]) if row["measured_value"] is not None else None
        ),
        threshold=float(row["threshold"]) if row["threshold"] is not None else None,
        min_value=float(row["min_value"]) if row["min_value"] is not None else None,
        max_value=float(row["max_value"]) if row["max_value"] is not None else None,
        peak_value=float(row["peak_value"]) if row["peak_value"] is not None else None,
        occurrence_count=int(row["occurrence_count"]),
        acknowledged_at=row["acknowledged_at_utc"],
        acknowledged_by=row["acknowledged_by"],
        resolved_at=row["resolved_at_utc"],
    )


class SqliteAlertRepository:
    """SQLite repository for latest alert state and immutable lifecycle events."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def upsert_alert(self, alert: Alert) -> None:
        """Insert or update the latest state of an ``Alert`` by ``alert_id``."""
        if not isinstance(alert, Alert):
            raise RepositoryError("alert must be an Alert instance")

        first_iso = normalize_utc_iso(alert.first_detected_at, "first_detected_at")
        last_iso = normalize_utc_iso(alert.last_seen_at, "last_seen_at")
        ack_iso = (
            normalize_utc_iso(alert.acknowledged_at, "acknowledged_at")
            if alert.acknowledged_at is not None
            else None
        )
        res_iso = (
            normalize_utc_iso(alert.resolved_at, "resolved_at")
            if alert.resolved_at is not None
            else None
        )

        self._conn.execute(
            """
            INSERT INTO alerts (
                alert_id, rule_id, category, severity, status, target_id,
                source, unit, measured_value, threshold, min_value, max_value,
                peak_value, occurrence_count, title, description,
                first_detected_at_utc, last_seen_at_utc, acknowledged_at_utc,
                acknowledged_by, resolved_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(alert_id) DO UPDATE SET
                status = excluded.status,
                measured_value = excluded.measured_value,
                peak_value = excluded.peak_value,
                occurrence_count = excluded.occurrence_count,
                description = excluded.description,
                last_seen_at_utc = excluded.last_seen_at_utc,
                acknowledged_at_utc = excluded.acknowledged_at_utc,
                acknowledged_by = excluded.acknowledged_by,
                resolved_at_utc = excluded.resolved_at_utc;
            """,
            (
                alert.alert_id,
                alert.rule_id,
                alert.category.value,
                alert.severity.value,
                alert.status.value,
                alert.target_id,
                alert.source,
                alert.unit,
                alert.measured_value,
                alert.threshold,
                alert.min_value,
                alert.max_value,
                alert.peak_value,
                alert.occurrence_count,
                alert.title,
                alert.description,
                first_iso,
                last_iso,
                ack_iso,
                alert.acknowledged_by,
                res_iso,
            ),
        )

    def get_alert(self, alert_id: str) -> Alert | None:
        """Retrieve a single alert by ``alert_id``."""
        row = self._conn.execute(
            "SELECT * FROM alerts WHERE alert_id = ?;",
            (alert_id,),
        ).fetchone()
        return _row_to_alert(row) if row is not None else None

    def get_active_alerts(self) -> tuple[Alert, ...]:
        """Retrieve all persisted ``active`` and ``acknowledged`` alerts."""
        rows = self._conn.execute(
            """
            SELECT * FROM alerts
            WHERE status IN ('active', 'acknowledged')
            ORDER BY first_detected_at_utc ASC, alert_id ASC;
            """
        ).fetchall()
        return tuple(_row_to_alert(r) for r in rows)

    def get_resolved_history(self, *, limit: int = 200) -> tuple[Alert, ...]:
        """Retrieve bounded resolved alert history (newest resolved first)."""
        lim = require_limit(limit)
        rows = self._conn.execute(
            """
            SELECT * FROM alerts
            WHERE status = 'resolved'
            ORDER BY resolved_at_utc DESC, alert_id DESC
            LIMIT ?;
            """,
            (lim,),
        ).fetchall()
        return tuple(_row_to_alert(r) for r in rows)

    def append_alert_event(
        self,
        alert: Alert,
        *,
        event_type: str,
        event_timestamp_utc: datetime | str,
        actor: str | None = None,
    ) -> bool:
        """Append one deduplicated lifecycle event row; return ``False`` on exact duplicate."""
        if not isinstance(alert, Alert):
            raise RepositoryError("alert must be an Alert instance")
        if event_type not in ("created", "updated", "acknowledged", "resolved"):
            raise RepositoryError(f"unsupported alert event_type: {event_type!r}")
        ev_ts = normalize_utc_iso(event_timestamp_utc, "event_timestamp_utc")

        try:
            self._conn.execute(
                """
                INSERT INTO alert_events (
                    alert_id, event_type, event_timestamp_utc, actor,
                    status_after, measured_value, occurrence_count, description
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    alert.alert_id,
                    event_type,
                    ev_ts,
                    actor,
                    alert.status.value,
                    alert.measured_value,
                    alert.occurrence_count,
                    alert.description,
                ),
            )
            return True
        except sqlite3.IntegrityError as exc:
            if is_unique_violation(exc):
                return False
            raise RepositoryError(f"Alert event insert failed constraint: {exc}") from exc

    def get_alert_events(self, alert_id: str) -> tuple[dict[str, Any], ...]:
        """Retrieve chronological lifecycle events for one alert."""
        rows = self._conn.execute(
            """
            SELECT * FROM alert_events
            WHERE alert_id = ?
            ORDER BY event_timestamp_utc ASC, id ASC;
            """,
            (alert_id,),
        ).fetchall()
        return tuple(
            {
                "id": int(r["id"]),
                "alert_id": r["alert_id"],
                "event_type": r["event_type"],
                "event_timestamp_utc": r["event_timestamp_utc"],
                "actor": r["actor"],
                "status_after": r["status_after"],
                "measured_value": (
                    float(r["measured_value"]) if r["measured_value"] is not None else None
                ),
                "occurrence_count": int(r["occurrence_count"]),
                "description": r["description"],
            }
            for r in rows
        )
