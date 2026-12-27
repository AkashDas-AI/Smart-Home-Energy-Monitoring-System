"""Unit tests for SqliteAlertRepository and lifecycle events (temporary DBs only).

Author: Akash Das
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.alerts import Alert, AlertCategory, AlertSeverity, AlertStatus
from backend.database import (
    SqliteAlertRepository,
    initialize_database,
    managed_connection,
)

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _alert(alert_id: str = "alert-001") -> Alert:
    return Alert(
        alert_id=alert_id,
        rule_id="r1",
        category=AlertCategory.HIGH_POWER,
        severity=AlertSeverity.WARNING,
        status=AlertStatus.ACTIVE,
        target_id="dev-a",
        title="High Power",
        description="Initial trigger",
        first_detected_at=T0,
        last_seen_at=T0,
        source="simulation",
        unit="W",
        measured_value=1200.0,
        threshold=1000.0,
        peak_value=1200.0,
        occurrence_count=1,
    )


def test_alert_upsert_events_active_and_bounded_resolved_history(tmp_path: Path) -> None:
    db = tmp_path / "a.db"
    initialize_database(db)
    with managed_connection(db) as conn:
        repo = SqliteAlertRepository(conn)

        a1 = _alert("alert-001")
        repo.upsert_alert(a1)
        assert repo.append_alert_event(a1, event_type="created", event_timestamp_utc=T0) is True
        assert repo.append_alert_event(a1, event_type="created", event_timestamp_utc=T0) is False  # dup

        acked = replace(
            a1,
            status=AlertStatus.ACKNOWLEDGED,
            acknowledged_at=T0 + timedelta(seconds=5),
            acknowledged_by="Akash Das",
        )
        repo.upsert_alert(acked)
        assert repo.append_alert_event(
            acked,
            event_type="acknowledged",
            event_timestamp_utc=T0 + timedelta(seconds=5),
            actor="Akash Das",
        ) is True

        active = repo.get_active_alerts()
        assert len(active) == 1
        assert active[0].status == AlertStatus.ACKNOWLEDGED
        assert active[0].acknowledged_by == "Akash Das"

        resolved = replace(
            acked,
            status=AlertStatus.RESOLVED,
            resolved_at=T0 + timedelta(seconds=20),
            last_seen_at=T0 + timedelta(seconds=20),
        )
        repo.upsert_alert(resolved)
        assert repo.append_alert_event(
            resolved,
            event_type="resolved",
            event_timestamp_utc=T0 + timedelta(seconds=20),
        ) is True

        assert repo.get_active_alerts() == ()
        hist = repo.get_resolved_history(limit=10)
        assert len(hist) == 1
        assert hist[0].status == AlertStatus.RESOLVED

        events = repo.get_alert_events("alert-001")
        assert [e["event_type"] for e in events] == ["created", "acknowledged", "resolved"]
