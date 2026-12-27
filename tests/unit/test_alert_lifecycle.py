"""Deterministic unit tests for Phase 8 Task 4 AlertLifecycleManager.

Does not use real-time sleeps or Streamlit ``AppTest``.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone

import pytest

from backend.alerts import (
    DEFAULT_HISTORY_LIMIT,
    AlertCategory,
    AlertLifecycleManager,
    AlertOperator,
    AlertRule,
    AlertScope,
    AlertSeverity,
    AlertStatus,
    AlertValidationError,
    DetectionOutcome,
    DetectionResult,
)

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _ts(offset_s: int) -> datetime:
    return T0 + timedelta(seconds=offset_s)


def _rule(rule_id: str = "hp-1", cooldown_s: float = 0.0) -> AlertRule:
    return AlertRule(
        rule_id=rule_id,
        name="Illustrative High Power",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.APPLIANCE,
        target_device_id="*",
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=1000.0,
        cooldown_s=cooldown_s,
    )


def _det(
    outcome: DetectionOutcome,
    offset_s: int,
    *,
    rule_id: str = "hp-1",
    target_id: str = "dev-a",
    value: float = 1200.0,
) -> DetectionResult:
    return DetectionResult(
        rule_id=rule_id,
        category=AlertCategory.HIGH_POWER,
        severity=AlertSeverity.WARNING,
        target_id=target_id,
        outcome=outcome,
        timestamp=_ts(offset_s),
        source="simulation",
        unit="W",
        title="Illustrative High Power",
        description=f"{outcome.value} at {value} W",
        measured_value=value,
        threshold=1000.0,
    )


def test_init_defaults_and_invalid_history_limit() -> None:
    mgr = AlertLifecycleManager()
    assert mgr.history_limit == DEFAULT_HISTORY_LIMIT == 200
    assert mgr.active_alerts() == ()
    assert mgr.history() == ()
    assert mgr.suppressed_count == 0

    with pytest.raises(AlertValidationError):
        AlertLifecycleManager(history_limit=0)
    with pytest.raises(AlertValidationError):
        AlertLifecycleManager(history_limit=True)  # type: ignore[arg-type]


def test_pending_and_holding_and_trigger_updates() -> None:
    mgr = AlertLifecycleManager([_rule()])

    # Pending does not create active alert
    assert mgr.process(_det(DetectionOutcome.PENDING, 0)) is None
    assert mgr.active_alerts() == ()

    # Holding without active alert does nothing
    assert mgr.process(_det(DetectionOutcome.HOLDING, 2)) is None

    # First trigger creates active alert
    a1 = mgr.process(_det(DetectionOutcome.TRIGGERED, 5, value=1200.0))
    assert a1 is not None
    assert a1.status == AlertStatus.ACTIVE
    assert a1.first_detected_at == _ts(5)
    assert a1.last_seen_at == _ts(5)
    assert a1.peak_value == 1200.0
    assert a1.occurrence_count == 1

    # Repeated trigger updates existing alert (no duplicate!)
    a2 = mgr.process(_det(DetectionOutcome.TRIGGERED, 10, value=1500.0))
    assert a2 is not None
    assert a2.alert_id == a1.alert_id
    assert a2.first_detected_at == _ts(5)
    assert a2.last_seen_at == _ts(10)
    assert a2.peak_value == 1500.0
    assert a2.occurrence_count == 2
    assert len(mgr.active_alerts()) == 1

    # Holding updates last_seen_at without creating duplicate or incrementing occurrence_count
    a3 = mgr.process(_det(DetectionOutcome.HOLDING, 12, value=950.0))
    assert a3 is not None
    assert a3.alert_id == a1.alert_id
    assert a3.last_seen_at == _ts(12)
    assert a3.peak_value == 1500.0
    assert a3.occurrence_count == 2


def test_multi_device_and_multi_rule_isolation() -> None:
    mgr = AlertLifecycleManager([_rule("r1"), _rule("r2")])
    mgr.process_batch(
        [
            _det(DetectionOutcome.TRIGGERED, 0, rule_id="r1", target_id="dev-a"),
            _det(DetectionOutcome.TRIGGERED, 0, rule_id="r1", target_id="dev-b"),
            _det(DetectionOutcome.TRIGGERED, 0, rule_id="r2", target_id="dev-a"),
        ]
    )
    assert len(mgr.active_alerts()) == 3
    ids = {a.alert_id for a in mgr.active_alerts()}
    assert len(ids) == 3


def test_acknowledgement_semantics_and_errors() -> None:
    mgr = AlertLifecycleManager([_rule()])
    alert = mgr.process(_det(DetectionOutcome.TRIGGERED, 0, value=1200.0))
    assert alert is not None

    with pytest.raises(KeyError):
        mgr.acknowledge("unknown-id", "Akash Das", _ts(5))
    with pytest.raises(AlertValidationError):
        mgr.acknowledge(alert.alert_id, "   ", _ts(5))

    # Naive timestamp rejected
    with pytest.raises(AlertValidationError):
        mgr.acknowledge(alert.alert_id, "Akash Das", datetime(2026, 12, 27, 12, 0, 5))

    # Acknowledge keeps alert active in _active
    acked = mgr.acknowledge(alert.alert_id, "Akash Das", _ts(5))
    assert acked.status == AlertStatus.ACKNOWLEDGED
    assert acked.acknowledged_by == "Akash Das"
    assert acked.acknowledged_at == _ts(5)
    assert len(mgr.active_alerts()) == 1
    assert mgr.history() == ()

    # Repeated acknowledgement is idempotent
    acked_again = mgr.acknowledge(alert.alert_id, "Other User", _ts(8))
    assert acked_again == acked

    # Continued violation updates acknowledged alert without clearing acknowledgement
    updated = mgr.process(_det(DetectionOutcome.TRIGGERED, 10, value=1400.0))
    assert updated is not None
    assert updated.status == AlertStatus.ACKNOWLEDGED
    assert updated.acknowledged_by == "Akash Das"
    assert updated.peak_value == 1400.0
    assert updated.occurrence_count == 2

    # Cleared resolves acknowledged alert and moves it to history
    resolved = mgr.process(_det(DetectionOutcome.CLEARED, 20, value=500.0))
    assert resolved is not None
    assert resolved.status == AlertStatus.RESOLVED
    assert resolved.resolved_at == _ts(20)
    assert mgr.active_alerts() == ()
    assert len(mgr.history()) == 1

    # Cannot re-acknowledge resolved alert
    with pytest.raises(AlertValidationError, match="resolved"):
        mgr.acknowledge(alert.alert_id, "Akash Das", _ts(25))


def test_clear_without_active_and_cooldown_and_reactivation() -> None:
    mgr = AlertLifecycleManager([_rule("hp-cool", cooldown_s=30.0)])

    # Clear without active alert creates no history
    assert mgr.process(_det(DetectionOutcome.CLEARED, 0, rule_id="hp-cool")) is None
    assert mgr.history() == ()

    # Active -> repeat trigger (cooldown must NOT block active updates) -> resolve
    a1 = mgr.process(_det(DetectionOutcome.TRIGGERED, 0, rule_id="hp-cool"))
    assert a1 is not None
    a1_upd = mgr.process(_det(DetectionOutcome.TRIGGERED, 5, rule_id="hp-cool"))
    assert a1_upd is not None and a1_upd.occurrence_count == 2

    res = mgr.process(_det(DetectionOutcome.CLEARED, 10, rule_id="hp-cool"))
    assert res is not None and res.status == AlertStatus.RESOLVED

    # Repeated clear does not duplicate history
    assert mgr.process(_det(DetectionOutcome.CLEARED, 12, rule_id="hp-cool")) is None
    assert len(mgr.history()) == 1

    # Trigger during cooldown (10s + 20s = 30s -> at t=25 only 15s elapsed) is suppressed
    assert mgr.process(_det(DetectionOutcome.TRIGGERED, 25, rule_id="hp-cool")) is None
    assert mgr.suppressed_count == 1
    assert mgr.active_alerts() == ()

    # Trigger after cooldown expiry (t=40 -> 30s elapsed) creates NEW alert instance
    a2 = mgr.process(_det(DetectionOutcome.TRIGGERED, 40, rule_id="hp-cool"))
    assert a2 is not None
    assert a2.alert_id != a1.alert_id
    assert a2.status == AlertStatus.ACTIVE


def test_bounded_history_trims_oldest_and_preserves_active() -> None:
    mgr = AlertLifecycleManager([_rule()], history_limit=2)

    # Create and resolve 3 alerts for dev-a
    for idx in range(3):
        t = idx * 10
        mgr.process(_det(DetectionOutcome.TRIGGERED, t, target_id="dev-a", value=1100.0 + idx))
        mgr.process(_det(DetectionOutcome.CLEARED, t + 5, target_id="dev-a", value=500.0))

    # Keep an active alert on dev-b while history trims
    active_b = mgr.process(_det(DetectionOutcome.TRIGGERED, 40, target_id="dev-b", value=1500.0))
    assert active_b is not None

    hist = mgr.history()
    assert len(hist) == 2
    assert [h.peak_value for h in hist] == [1101.0, 1102.0]
    assert all(h.status == AlertStatus.RESOLVED for h in hist)
    assert mgr.active_alerts() == (active_b,)
    assert isinstance(hist, tuple)
    assert isinstance(mgr.active_alerts(), tuple)
