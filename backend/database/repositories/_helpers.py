"""Shared SQLite repository helpers (UTC normalization, device upsert, errors).

Repositories operate on caller-owned ``sqlite3.Connection`` instances and never
commit or roll back transactions independently, enabling atomic multi-repository
writes inside a caller-managed transaction.

Author: Akash Das
"""

from __future__ import annotations

from datetime import datetime, timezone
import sqlite3
from typing import Any

from backend.database.database import DatabaseError


class RepositoryError(DatabaseError):
    """Raised when repository input validation or SQLite constraint checks fail."""


def normalize_utc_iso(value: datetime | str, field_name: str = "timestamp") -> str:
    """Validate and normalize a timezone-aware datetime or ISO 8601 string to UTC ``Z``."""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise RepositoryError(f"{field_name} must not be empty")
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise RepositoryError(f"{field_name} is not valid ISO 8601: {value!r}") from exc
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise RepositoryError(f"{field_name} must be a timezone-aware datetime or ISO string")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RepositoryError(f"{field_name} must be timezone-aware (naive datetime rejected)")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def is_unique_violation(exc: sqlite3.IntegrityError) -> bool:
    """Return True strictly for UNIQUE constraint violations (never FK or CHECK)."""
    return "UNIQUE constraint failed" in str(exc)


def upsert_device(
    conn: sqlite3.Connection,
    *,
    device_id: str,
    source: str,
    appliance_status: str,
    last_seen_at_utc: str,
) -> None:
    """Auto-register or update a device row inside the caller's active transaction."""
    conn.execute(
        """
        INSERT INTO devices (device_id, source, appliance_status, last_seen_at_utc)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(device_id) DO UPDATE SET
            last_seen_at_utc = CASE
                WHEN excluded.last_seen_at_utc > devices.last_seen_at_utc
                THEN excluded.last_seen_at_utc
                ELSE devices.last_seen_at_utc
            END,
            appliance_status = excluded.appliance_status;
        """,
        (device_id, source, appliance_status, last_seen_at_utc),
    )


def require_limit(limit: int) -> int:
    """Validate a positive integer query limit."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise RepositoryError("limit must be an integer >= 1")
    return limit
