"""In-memory alert lifecycle manager (Phase 8 Task 4).

Consumes ``DetectionResult`` objects from ``AlertDetectionEngine`` and manages
immutable ``Alert`` instances: creation, repeated-trigger updates, duplicate
suppression, acknowledgement, auto-resolution, post-resolution cooldown, and
bounded resolved history.

Scope boundary:
    - In-memory only (persistent SQLite storage belongs to Phase 9).
    - Independent of Streamlit, MQTT, and live collection wiring.

Author: Akash Das
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timezone

from backend.alerts.config import DEFAULT_ALERT_RULES, AlertRule, validate_rule_set
from backend.alerts.detection import DetectionOutcome, DetectionResult
from backend.alerts.models import (
    Alert,
    AlertStatus,
    AlertValidationError,
    require_non_empty_str,
    require_utc_datetime,
)

DEFAULT_HISTORY_LIMIT = 200


class AlertLifecycleManager:
    """Manages active alerts, acknowledgements, resolutions, cooldown, and history."""

    def __init__(
        self,
        rules: Iterable[AlertRule] = DEFAULT_ALERT_RULES,
        *,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> None:
        if isinstance(history_limit, bool) or not isinstance(history_limit, int) or history_limit < 1:
            raise AlertValidationError("history_limit must be an integer >= 1")

        validated_rules = validate_rule_set(rules)
        self._rules_by_id: dict[str, AlertRule] = {r.rule_id: r for r in validated_rules}
        self._history_limit = history_limit
        self._active: dict[tuple[str, str], Alert] = {}
        self._history: deque[Alert] = deque(maxlen=history_limit)
        self._last_resolved_at: dict[tuple[str, str], datetime] = {}
        self._suppressed_count = 0
        self._seq = 0

    @property
    def history_limit(self) -> int:
        """Maximum number of resolved alerts retained in memory."""
        return self._history_limit

    @property
    def suppressed_count(self) -> int:
        """Number of ``TRIGGERED`` detections suppressed due to active cooldown."""
        return self._suppressed_count

    def active_alerts(self) -> tuple[Alert, ...]:
        """Return an immutable snapshot of active and acknowledged alerts."""
        return tuple(
            sorted(
                self._active.values(),
                key=lambda a: (a.first_detected_at, a.alert_id),
            )
        )

    def history(self) -> tuple[Alert, ...]:
        """Return an immutable snapshot of resolved alert history (oldest to newest)."""
        return tuple(self._history)

    def restore_state(
        self,
        *,
        active_alerts: Iterable[Alert] = (),
        resolved_history: Iterable[Alert] = (),
    ) -> None:
        """Restore persisted alert state without re-emitting lifecycle events.

        - Places ``active`` / ``acknowledged`` alerts into ``_active`` keyed by
          ``(rule_id, target_id)``.
        - Places ``resolved`` alerts into bounded ``_history`` and seeds
          ``_last_resolved_at`` so cooldown semantics remain intact.
        - Advances ``_seq`` past restored ``alert-NNNNNN`` IDs to avoid collisions.
        """
        max_seq = self._seq

        def _update_seq(alert_id: str) -> None:
            nonlocal max_seq
            if alert_id.startswith("alert-"):
                suffix = alert_id[len("alert-") :]
                if suffix.isdigit():
                    max_seq = max(max_seq, int(suffix))

        for alert in active_alerts:
            if not isinstance(alert, Alert):
                raise TypeError("active_alerts must contain Alert instances")
            if alert.status not in (AlertStatus.ACTIVE, AlertStatus.ACKNOWLEDGED):
                raise AlertValidationError(
                    f"Cannot restore {alert.status.value!r} alert as active"
                )
            self._active[(alert.rule_id, alert.target_id)] = alert
            _update_seq(alert.alert_id)

        for alert in resolved_history:
            if not isinstance(alert, Alert):
                raise TypeError("resolved_history must contain Alert instances")
            if alert.status != AlertStatus.RESOLVED:
                raise AlertValidationError(
                    f"Cannot restore {alert.status.value!r} alert into resolved history"
                )
            self._history.append(alert)
            if alert.resolved_at is not None:
                key = (alert.rule_id, alert.target_id)
                prev = self._last_resolved_at.get(key)
                if prev is None or alert.resolved_at > prev:
                    self._last_resolved_at[key] = alert.resolved_at
            _update_seq(alert.alert_id)

        self._seq = max_seq

    def reset(self) -> None:
        """Clear all active alerts, history, cooldown timestamps, and counters."""
        self._active.clear()
        self._history.clear()
        self._last_resolved_at.clear()
        self._suppressed_count = 0
        self._seq = 0

    def _next_alert_id(self) -> str:
        self._seq += 1
        return f"alert-{self._seq:06d}"

    def _cooldown_for(self, rule_id: str) -> float:
        rule = self._rules_by_id.get(rule_id)
        return rule.cooldown_s if rule is not None else 0.0

    def _update_peak(self, old_peak: float | None, new_value: float | None) -> float | None:
        if old_peak is None:
            return new_value
        if new_value is None:
            return old_peak
        return max(old_peak, new_value)

    def process(self, detection: DetectionResult) -> Alert | None:
        """Process one ``DetectionResult`` and return the created/updated ``Alert`` if any."""
        if not isinstance(detection, DetectionResult):
            raise TypeError("detection must be a DetectionResult instance")

        key = (detection.rule_id, detection.target_id)
        det_ts = require_utc_datetime(detection.timestamp, "detection.timestamp")
        existing = self._active.get(key)

        if detection.outcome == DetectionOutcome.PENDING:
            return None

        if detection.outcome == DetectionOutcome.TRIGGERED:
            if existing is not None:
                updated = replace(
                    existing,
                    last_seen_at=max(existing.last_seen_at, det_ts),
                    measured_value=detection.measured_value,
                    peak_value=self._update_peak(existing.peak_value, detection.measured_value),
                    occurrence_count=existing.occurrence_count + 1,
                    description=detection.description,
                )
                self._active[key] = updated
                return updated

            last_resolved = self._last_resolved_at.get(key)
            cooldown_s = self._cooldown_for(detection.rule_id)
            if last_resolved is not None and cooldown_s > 0.0:
                elapsed_s = (det_ts - last_resolved).total_seconds()
                if elapsed_s < cooldown_s:
                    self._suppressed_count += 1
                    return None

            created = Alert(
                alert_id=self._next_alert_id(),
                rule_id=detection.rule_id,
                category=detection.category,
                severity=detection.severity,
                status=AlertStatus.ACTIVE,
                target_id=detection.target_id,
                title=detection.title,
                description=detection.description,
                first_detected_at=det_ts,
                last_seen_at=det_ts,
                source=detection.source,
                unit=detection.unit,
                measured_value=detection.measured_value,
                threshold=detection.threshold,
                min_value=detection.min_value,
                max_value=detection.max_value,
                peak_value=detection.measured_value,
                occurrence_count=1,
            )
            self._active[key] = created
            return created

        if detection.outcome == DetectionOutcome.HOLDING:
            if existing is None:
                return None
            updated = replace(
                existing,
                last_seen_at=max(existing.last_seen_at, det_ts),
                measured_value=(
                    detection.measured_value
                    if detection.measured_value is not None
                    else existing.measured_value
                ),
                peak_value=self._update_peak(existing.peak_value, detection.measured_value),
            )
            self._active[key] = updated
            return updated

        if detection.outcome == DetectionOutcome.CLEARED:
            if existing is None:
                return None
            resolved = replace(
                existing,
                status=AlertStatus.RESOLVED,
                last_seen_at=max(existing.last_seen_at, det_ts),
                resolved_at=det_ts,
            )
            del self._active[key]
            self._history.append(resolved)
            self._last_resolved_at[key] = det_ts
            return resolved

        return None

    def process_batch(self, detections: Iterable[DetectionResult]) -> tuple[Alert, ...]:
        """Process a sequence of ``DetectionResult`` objects in order."""
        changed: list[Alert] = []
        for det in detections:
            result = self.process(det)
            if result is not None:
                changed.append(result)
        return tuple(changed)

    def acknowledge(
        self,
        alert_id: str,
        acknowledged_by: str,
        timestamp: datetime | None = None,
    ) -> Alert:
        """Acknowledge an active alert without resolving or disabling its rule.

        - Unknown ``alert_id`` raises ``KeyError``.
        - Already ``RESOLVED`` alert raises ``AlertValidationError``.
        - Repeated acknowledgement of an ``ACKNOWLEDGED`` alert is idempotent and
          returns the existing alert unchanged.
        """
        clean_id = require_non_empty_str(alert_id, "alert_id")
        clean_actor = require_non_empty_str(acknowledged_by, "acknowledged_by")
        ack_ts = (
            require_utc_datetime(timestamp, "timestamp")
            if timestamp is not None
            else datetime.now(timezone.utc)
        )

        for key, alert in self._active.items():
            if alert.alert_id == clean_id:
                if alert.status == AlertStatus.ACKNOWLEDGED:
                    return alert
                updated = replace(
                    alert,
                    status=AlertStatus.ACKNOWLEDGED,
                    acknowledged_at=ack_ts,
                    acknowledged_by=clean_actor,
                )
                self._active[key] = updated
                return updated

        for resolved in self._history:
            if resolved.alert_id == clean_id:
                raise AlertValidationError(
                    f"resolved alert {clean_id!r} cannot be acknowledged"
                )

        raise KeyError(f"unknown alert_id: {clean_id!r}")
