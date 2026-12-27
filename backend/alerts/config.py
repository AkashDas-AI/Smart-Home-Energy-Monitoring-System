"""Validated alert rule configuration and empty default rule collection.

Phase 8 Task 2 defines rule configuration contracts only — no detection,
evaluation, lifecycle management, or database persistence.

Note: ``DEFAULT_ALERT_RULES`` is intentionally empty (``()``). No arbitrary
high-power, energy, or voltage safety limits are activated automatically.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from backend.alerts.models import (
    ALLOWED_UNITS_BY_CATEGORY,
    AlertCategory,
    AlertOperator,
    AlertScope,
    AlertSeverity,
    AlertValidationError,
    coerce_enum,
    require_finite_float,
    require_non_empty_str,
)


@dataclass(frozen=True)
class AlertRule:
    """Immutable, validated alert detection rule configuration.

    Optional recovery hysteresis fields:
        - ``recovery_threshold``: Used for single-threshold rules (``>`, ``>=``
          require ``recovery_threshold < threshold``; ``<``, ``<=`` require
          ``recovery_threshold > threshold``).
        - ``recovery_min_value`` / ``recovery_max_value``: Used for
          ``voltage_anomaly`` range rules. Must lie strictly inside the trigger
          band: ``min_value < recovery_min_value < recovery_max_value < max_value``.
    When hysteresis fields are omitted, recovery evaluates directly against the
    inverse of the trigger condition in later lifecycle/detection tasks.
    """

    rule_id: str
    name: str
    category: AlertCategory
    scope: AlertScope
    unit: str
    operator: AlertOperator
    severity: AlertSeverity
    enabled: bool = True
    target_device_id: str | None = None
    threshold: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    min_consecutive_readings: int = 1
    min_duration_s: float = 0.0
    cooldown_s: float = 0.0
    recovery_threshold: float | None = None
    recovery_min_value: float | None = None
    recovery_max_value: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "rule_id", require_non_empty_str(self.rule_id, "rule_id"))
        object.__setattr__(self, "name", require_non_empty_str(self.name, "name"))

        cat = coerce_enum(AlertCategory, self.category, "category")
        scope = coerce_enum(AlertScope, self.scope, "scope")
        op = coerce_enum(AlertOperator, self.operator, "operator")
        sev = coerce_enum(AlertSeverity, self.severity, "severity")
        object.__setattr__(self, "category", cat)
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "operator", op)
        object.__setattr__(self, "severity", sev)

        if not isinstance(self.enabled, bool):
            raise AlertValidationError("enabled must be a boolean")

        unit = require_non_empty_str(self.unit, "unit")
        if unit not in ALLOWED_UNITS_BY_CATEGORY[cat]:
            allowed = sorted(ALLOWED_UNITS_BY_CATEGORY[cat])
            raise AlertValidationError(
                f"unit {unit!r} is not supported for category {cat.value!r} (allowed: {allowed})"
            )
        object.__setattr__(self, "unit", unit)

        # Scope / target_device_id validation
        if scope == AlertScope.APPLIANCE:
            if self.target_device_id is None:
                raise AlertValidationError(
                    "target_device_id is required when scope is 'appliance' (use '*' for all devices)"
                )
            object.__setattr__(
                self,
                "target_device_id",
                require_non_empty_str(self.target_device_id, "target_device_id"),
            )
        else:
            if self.target_device_id is not None:
                raise AlertValidationError(
                    "target_device_id must be None when scope is 'household'"
                )

        # Consecutive readings, duration, cooldown
        if (
            isinstance(self.min_consecutive_readings, bool)
            or not isinstance(self.min_consecutive_readings, int)
            or self.min_consecutive_readings < 1
        ):
            raise AlertValidationError("min_consecutive_readings must be an integer >= 1")
        object.__setattr__(
            self, "min_duration_s", require_finite_float(self.min_duration_s, "min_duration_s", min_value=0.0)
        )
        object.__setattr__(
            self, "cooldown_s", require_finite_float(self.cooldown_s, "cooldown_s", min_value=0.0)
        )

        # Normalize optional numeric fields
        threshold = (
            require_finite_float(self.threshold, "threshold", min_value=0.0)
            if self.threshold is not None
            else None
        )
        min_val = (
            require_finite_float(self.min_value, "min_value", min_value=0.0)
            if self.min_value is not None
            else None
        )
        max_val = (
            require_finite_float(self.max_value, "max_value", min_value=0.0)
            if self.max_value is not None
            else None
        )
        rec_thr = (
            require_finite_float(self.recovery_threshold, "recovery_threshold", min_value=0.0)
            if self.recovery_threshold is not None
            else None
        )
        rec_min = (
            require_finite_float(self.recovery_min_value, "recovery_min_value", min_value=0.0)
            if self.recovery_min_value is not None
            else None
        )
        rec_max = (
            require_finite_float(self.recovery_max_value, "recovery_max_value", min_value=0.0)
            if self.recovery_max_value is not None
            else None
        )

        object.__setattr__(self, "threshold", threshold)
        object.__setattr__(self, "min_value", min_val)
        object.__setattr__(self, "max_value", max_val)
        object.__setattr__(self, "recovery_threshold", rec_thr)
        object.__setattr__(self, "recovery_min_value", rec_min)
        object.__setattr__(self, "recovery_max_value", rec_max)

        # Category-specific threshold & operator validation
        if cat == AlertCategory.VOLTAGE_ANOMALY:
            if op != AlertOperator.OUTSIDE_RANGE:
                raise AlertValidationError(
                    "voltage_anomaly rules must use operator 'outside_range'"
                )
            if min_val is None or max_val is None:
                raise AlertValidationError(
                    "voltage_anomaly rules require both min_value and max_value"
                )
            if min_val >= max_val:
                raise AlertValidationError("min_value must be strictly less than max_value")
            if threshold is not None or rec_thr is not None:
                raise AlertValidationError(
                    "voltage_anomaly rules must not define threshold or recovery_threshold"
                )
            if (rec_min is None) != (rec_max is None):
                raise AlertValidationError(
                    "both recovery_min_value and recovery_max_value must be provided together"
                )
            if rec_min is not None and rec_max is not None:
                if not (min_val < rec_min < rec_max < max_val):
                    raise AlertValidationError(
                        "recovery hysteresis band must satisfy "
                        "min_value < recovery_min_value < recovery_max_value < max_value"
                    )
        else:
            if op == AlertOperator.OUTSIDE_RANGE:
                raise AlertValidationError(
                    f"operator 'outside_range' is only supported for voltage_anomaly, not {cat.value!r}"
                )
            if min_val is not None or max_val is not None or rec_min is not None or rec_max is not None:
                raise AlertValidationError(
                    f"{cat.value} rules must not define min_value/max_value or range recovery bounds"
                )
            if cat in (AlertCategory.HIGH_POWER, AlertCategory.HIGH_ENERGY, AlertCategory.ABNORMAL_USAGE):
                if threshold is None:
                    raise AlertValidationError(f"{cat.value} rules require a threshold value")
                if rec_thr is not None:
                    if op in (AlertOperator.GT, AlertOperator.GTE) and rec_thr >= threshold:
                        raise AlertValidationError(
                            "recovery_threshold must be strictly less than threshold for '>' / '>=' rules"
                        )
                    if op in (AlertOperator.LT, AlertOperator.LTE) and rec_thr <= threshold:
                        raise AlertValidationError(
                            "recovery_threshold must be strictly greater than threshold for '<' / '<=' rules"
                        )
            elif cat == AlertCategory.DATA_QUALITY:
                # Data-quality rules do not require electrical thresholds
                if rec_thr is not None and threshold is None:
                    raise AlertValidationError(
                        "recovery_threshold requires threshold to be set"
                    )
                if rec_thr is not None and threshold is not None:
                    if op in (AlertOperator.GT, AlertOperator.GTE) and rec_thr >= threshold:
                        raise AlertValidationError(
                            "recovery_threshold must be strictly less than threshold for '>' / '>=' rules"
                        )
                    if op in (AlertOperator.LT, AlertOperator.LTE) and rec_thr <= threshold:
                        raise AlertValidationError(
                            "recovery_threshold must be strictly greater than threshold for '<' / '<=' rules"
                        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize rule configuration to a deterministic JSON-compatible dictionary."""
        return {
            "rule_id": self.rule_id,
            "name": self.name,
            "category": self.category.value,
            "scope": self.scope.value,
            "unit": self.unit,
            "operator": self.operator.value,
            "severity": self.severity.value,
            "enabled": self.enabled,
            "target_device_id": self.target_device_id,
            "threshold": self.threshold,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "min_consecutive_readings": self.min_consecutive_readings,
            "min_duration_s": self.min_duration_s,
            "cooldown_s": self.cooldown_s,
            "recovery_threshold": self.recovery_threshold,
            "recovery_min_value": self.recovery_min_value,
            "recovery_max_value": self.recovery_max_value,
        }

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> AlertRule:
        """Deserialize an ``AlertRule`` from a validated mapping."""
        if not isinstance(data, Mapping):
            raise AlertValidationError("alert rule payload must be a mapping")
        required = ("rule_id", "name", "category", "scope", "unit", "operator", "severity")
        missing = [k for k in required if k not in data]
        if missing:
            raise AlertValidationError(f"missing required rule field(s): {missing}")

        return cls(
            rule_id=data["rule_id"],
            name=data["name"],
            category=data["category"],
            scope=data["scope"],
            unit=data["unit"],
            operator=data["operator"],
            severity=data["severity"],
            enabled=data.get("enabled", True),
            target_device_id=data.get("target_device_id"),
            threshold=data.get("threshold"),
            min_value=data.get("min_value"),
            max_value=data.get("max_value"),
            min_consecutive_readings=data.get("min_consecutive_readings", 1),
            min_duration_s=data.get("min_duration_s", 0.0),
            cooldown_s=data.get("cooldown_s", 0.0),
            recovery_threshold=data.get("recovery_threshold"),
            recovery_min_value=data.get("recovery_min_value"),
            recovery_max_value=data.get("recovery_max_value"),
        )


def validate_rule_set(rules: Iterable[AlertRule]) -> tuple[AlertRule, ...]:
    """Validate that a rule collection contains unique ``AlertRule`` IDs."""
    validated: list[AlertRule] = []
    seen_ids: set[str] = set()
    for rule in rules:
        if not isinstance(rule, AlertRule):
            raise AlertValidationError("rule set entries must be AlertRule instances")
        if rule.rule_id in seen_ids:
            raise AlertValidationError(f"duplicate rule_id detected: {rule.rule_id!r}")
        seen_ids.add(rule.rule_id)
        validated.append(rule)
    return tuple(validated)


# Intentionally empty: no arbitrary electrical thresholds are enabled by default.
DEFAULT_ALERT_RULES: tuple[AlertRule, ...] = ()
