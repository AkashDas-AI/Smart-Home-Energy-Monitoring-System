"""Alert enums, UTC/numeric validation helpers, and immutable alert instance model.

Phase 8 Task 2 defines data contracts only — no alert detection, lifecycle
transitions, duplicate suppression, dashboard UI, or database persistence.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import math
from typing import Any


class AlertValidationError(ValueError):
    """Raised when an alert model or rule configuration is invalid."""


class AlertCategory(str, Enum):
    """Supported alert categories aligned with Phase 8 Task 1 architecture."""

    HIGH_POWER = "high_power"
    HIGH_ENERGY = "high_energy"
    VOLTAGE_ANOMALY = "voltage_anomaly"
    ABNORMAL_USAGE = "abnormal_usage"
    DATA_QUALITY = "data_quality"


class AlertSeverity(str, Enum):
    """Explicit alert severity levels assigned per rule."""

    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertStatus(str, Enum):
    """Stored alert instance lifecycle statuses."""

    PENDING = "pending"
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class AlertScope(str, Enum):
    """Target scope for an alert rule or alert instance."""

    HOUSEHOLD = "household"
    APPLIANCE = "appliance"


class AlertOperator(str, Enum):
    """Supported rule comparison operators."""

    GT = ">"
    GTE = ">="
    LT = "<"
    LTE = "<="
    OUTSIDE_RANGE = "outside_range"


ALLOWED_UNITS_BY_CATEGORY: dict[AlertCategory, frozenset[str]] = {
    AlertCategory.HIGH_POWER: frozenset({"W", "kW"}),
    AlertCategory.HIGH_ENERGY: frozenset({"kWh"}),
    AlertCategory.VOLTAGE_ANOMALY: frozenset({"V"}),
    AlertCategory.ABNORMAL_USAGE: frozenset({"W", "kW", "s", "ratio"}),
    AlertCategory.DATA_QUALITY: frozenset({"count", "s", "none"}),
}

ALLOWED_SOURCES: frozenset[str] = frozenset({"simulation", "firmware_mock", "hardware"})


def require_non_empty_str(value: Any, field_name: str) -> str:
    """Validate and strip a required non-empty string."""
    if not isinstance(value, str) or not value.strip():
        raise AlertValidationError(f"{field_name} must be a non-empty string")
    return value.strip()


def require_finite_float(
    value: Any,
    field_name: str,
    *,
    min_value: float | None = None,
) -> float:
    """Validate a finite numeric value (rejects bool, NaN, and Infinity)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AlertValidationError(f"{field_name} must be a finite numeric value")
    num = float(value)
    if not math.isfinite(num):
        raise AlertValidationError(f"{field_name} must be finite (not NaN or Infinity)")
    if min_value is not None and num < min_value:
        raise AlertValidationError(f"{field_name} must be >= {min_value}")
    return num


def require_utc_datetime(value: Any, field_name: str) -> datetime:
    """Validate and normalize a timezone-aware datetime (or ISO 8601 UTC string) to UTC."""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise AlertValidationError(f"{field_name} must not be empty")
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AlertValidationError(
                f"{field_name} is not a valid ISO 8601 datetime: {value!r}"
            ) from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise AlertValidationError(f"{field_name} must be timezone-aware UTC")
        return parsed.astimezone(timezone.utc)
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise AlertValidationError(
                f"{field_name} must be timezone-aware (naive datetime rejected)"
            )
        return value.astimezone(timezone.utc)
    raise AlertValidationError(
        f"{field_name} must be a timezone-aware datetime or ISO 8601 string"
    )


def format_utc_iso(dt: datetime) -> str:
    """Format a UTC-aware datetime as canonical ISO 8601 ending with ``Z``."""
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def coerce_enum(enum_cls: type[Enum], value: Any, field_name: str) -> Any:
    """Convert an enum instance or exact string value into ``enum_cls``."""
    if isinstance(value, enum_cls):
        return value
    if isinstance(value, str):
        try:
            return enum_cls(value.strip())
        except ValueError as exc:
            allowed = ", ".join(m.value for m in enum_cls)
            raise AlertValidationError(
                f"{field_name} must be one of [{allowed}], got {value!r}"
            ) from exc
    allowed = ", ".join(m.value for m in enum_cls)
    raise AlertValidationError(
        f"{field_name} must be a {enum_cls.__name__} or one of [{allowed}]"
    )


@dataclass(frozen=True)
class Alert:
    """Immutable alert instance representing one detected condition episode."""

    alert_id: str
    rule_id: str
    category: AlertCategory
    severity: AlertSeverity
    status: AlertStatus
    target_id: str
    title: str
    description: str
    first_detected_at: datetime
    last_seen_at: datetime
    source: str
    unit: str = "none"
    measured_value: float | None = None
    threshold: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    peak_value: float | None = None
    occurrence_count: int = 1
    acknowledged_at: datetime | None = None
    acknowledged_by: str | None = None
    resolved_at: datetime | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "alert_id", require_non_empty_str(self.alert_id, "alert_id"))
        object.__setattr__(self, "rule_id", require_non_empty_str(self.rule_id, "rule_id"))
        cat = coerce_enum(AlertCategory, self.category, "category")
        sev = coerce_enum(AlertSeverity, self.severity, "severity")
        stat = coerce_enum(AlertStatus, self.status, "status")
        object.__setattr__(self, "category", cat)
        object.__setattr__(self, "severity", sev)
        object.__setattr__(self, "status", stat)
        object.__setattr__(self, "target_id", require_non_empty_str(self.target_id, "target_id"))
        object.__setattr__(self, "title", require_non_empty_str(self.title, "title"))
        object.__setattr__(
            self, "description", require_non_empty_str(self.description, "description")
        )

        src = require_non_empty_str(self.source, "source")
        if src not in ALLOWED_SOURCES:
            raise AlertValidationError(
                f"source must be one of {sorted(ALLOWED_SOURCES)}, got {src!r}"
            )
        object.__setattr__(self, "source", src)

        unit = require_non_empty_str(self.unit, "unit")
        if unit not in ALLOWED_UNITS_BY_CATEGORY[cat]:
            allowed = sorted(ALLOWED_UNITS_BY_CATEGORY[cat])
            raise AlertValidationError(
                f"unit {unit!r} is not supported for category {cat.value!r} (allowed: {allowed})"
            )
        object.__setattr__(self, "unit", unit)

        first_dt = require_utc_datetime(self.first_detected_at, "first_detected_at")
        last_dt = require_utc_datetime(self.last_seen_at, "last_seen_at")
        if last_dt < first_dt:
            raise AlertValidationError("last_seen_at must not be earlier than first_detected_at")
        object.__setattr__(self, "first_detected_at", first_dt)
        object.__setattr__(self, "last_seen_at", last_dt)

        for field_name in ("measured_value", "threshold", "min_value", "max_value", "peak_value"):
            val = getattr(self, field_name)
            if val is not None:
                object.__setattr__(self, field_name, require_finite_float(val, field_name))

        if self.min_value is not None and self.max_value is not None:
            if self.min_value >= self.max_value:
                raise AlertValidationError("min_value must be strictly less than max_value")

        if isinstance(self.occurrence_count, bool) or not isinstance(self.occurrence_count, int):
            raise AlertValidationError("occurrence_count must be an integer >= 1")
        if self.occurrence_count < 1:
            raise AlertValidationError("occurrence_count must be >= 1")

        ack_dt: datetime | None = None
        if self.acknowledged_at is not None:
            ack_dt = require_utc_datetime(self.acknowledged_at, "acknowledged_at")
            if ack_dt < first_dt:
                raise AlertValidationError(
                    "acknowledged_at must not be earlier than first_detected_at"
                )
            object.__setattr__(self, "acknowledged_at", ack_dt)

        ack_by: str | None = None
        if self.acknowledged_by is not None:
            ack_by = require_non_empty_str(self.acknowledged_by, "acknowledged_by")
            object.__setattr__(self, "acknowledged_by", ack_by)

        res_dt: datetime | None = None
        if self.resolved_at is not None:
            res_dt = require_utc_datetime(self.resolved_at, "resolved_at")
            if res_dt < first_dt:
                raise AlertValidationError(
                    "resolved_at must not be earlier than first_detected_at"
                )
            object.__setattr__(self, "resolved_at", res_dt)

        # Status / timestamp consistency checks
        if stat == AlertStatus.ACKNOWLEDGED and ack_dt is None:
            raise AlertValidationError("acknowledged alert must include acknowledged_at")
        if stat == AlertStatus.RESOLVED and res_dt is None:
            raise AlertValidationError("resolved alert must include resolved_at")
        if stat != AlertStatus.RESOLVED and res_dt is not None:
            raise AlertValidationError("non-resolved alert must not include resolved_at")
        if stat in (AlertStatus.PENDING, AlertStatus.ACTIVE) and (ack_dt is not None or ack_by is not None):
            raise AlertValidationError(
                f"{stat.value} alert must not include acknowledgement fields"
            )
        if ack_by is not None and ack_dt is None:
            raise AlertValidationError("acknowledged_by requires acknowledged_at")

    def to_dict(self) -> dict[str, Any]:
        """Serialize alert instance to a deterministic JSON-compatible dictionary."""
        return {
            "alert_id": self.alert_id,
            "rule_id": self.rule_id,
            "category": self.category.value,
            "severity": self.severity.value,
            "status": self.status.value,
            "target_id": self.target_id,
            "title": self.title,
            "description": self.description,
            "first_detected_at": format_utc_iso(self.first_detected_at),
            "last_seen_at": format_utc_iso(self.last_seen_at),
            "source": self.source,
            "unit": self.unit,
            "measured_value": self.measured_value,
            "threshold": self.threshold,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "peak_value": self.peak_value,
            "occurrence_count": self.occurrence_count,
            "acknowledged_at": format_utc_iso(self.acknowledged_at) if self.acknowledged_at else None,
            "acknowledged_by": self.acknowledged_by,
            "resolved_at": format_utc_iso(self.resolved_at) if self.resolved_at else None,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> Alert:
        """Deserialize an ``Alert`` from a validated mapping."""
        if not isinstance(data, Mapping):
            raise AlertValidationError("alert payload must be a mapping")
        required = (
            "alert_id",
            "rule_id",
            "category",
            "severity",
            "status",
            "target_id",
            "title",
            "description",
            "first_detected_at",
            "last_seen_at",
            "source",
        )
        missing = [k for k in required if k not in data]
        if missing:
            raise AlertValidationError(f"missing required alert field(s): {missing}")

        return cls(
            alert_id=data["alert_id"],
            rule_id=data["rule_id"],
            category=data["category"],
            severity=data["severity"],
            status=data["status"],
            target_id=data["target_id"],
            title=data["title"],
            description=data["description"],
            first_detected_at=data["first_detected_at"],
            last_seen_at=data["last_seen_at"],
            source=data["source"],
            unit=data.get("unit", "none"),
            measured_value=data.get("measured_value"),
            threshold=data.get("threshold"),
            min_value=data.get("min_value"),
            max_value=data.get("max_value"),
            peak_value=data.get("peak_value"),
            occurrence_count=data.get("occurrence_count", 1),
            acknowledged_at=data.get("acknowledged_at"),
            acknowledged_by=data.get("acknowledged_by"),
            resolved_at=data.get("resolved_at"),
        )
