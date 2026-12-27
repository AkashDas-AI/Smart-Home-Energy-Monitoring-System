"""Deterministic unit tests for Phase 8 Task 2 alert enums, models, and rule config.

All numeric thresholds used in these tests are illustrative test fixtures only,
not electrical safety limits. Does not use ``AppTest``.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
import math

import pytest

from backend.alerts import (
    DEFAULT_ALERT_RULES,
    Alert,
    AlertCategory,
    AlertOperator,
    AlertRule,
    AlertScope,
    AlertSeverity,
    AlertStatus,
    AlertValidationError,
    validate_rule_set,
)

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)
T1 = T0 + timedelta(seconds=10)
T2 = T0 + timedelta(seconds=20)


def test_enum_values() -> None:
    assert [c.value for c in AlertCategory] == [
        "high_power",
        "high_energy",
        "voltage_anomaly",
        "abnormal_usage",
        "data_quality",
    ]
    assert [s.value for s in AlertSeverity] == ["INFO", "WARNING", "CRITICAL"]
    assert [st.value for st in AlertStatus] == [
        "pending",
        "active",
        "acknowledged",
        "resolved",
    ]


def test_default_alert_rules_is_empty() -> None:
    assert DEFAULT_ALERT_RULES == ()


def test_valid_high_power_and_voltage_and_data_quality_rules() -> None:
    hp = AlertRule(
        rule_id="demo-hp-01",
        name="Illustrative High Power",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.HOUSEHOLD,
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=1000.0,
        recovery_threshold=900.0,
        min_consecutive_readings=2,
        min_duration_s=5.0,
        cooldown_s=60.0,
    )
    assert hp.recovery_threshold == 900.0

    volt = AlertRule(
        rule_id="demo-v-01",
        name="Illustrative Voltage Band",
        category=AlertCategory.VOLTAGE_ANOMALY,
        scope=AlertScope.APPLIANCE,
        target_device_id="sim-heater-01",
        unit="V",
        operator=AlertOperator.OUTSIDE_RANGE,
        severity=AlertSeverity.WARNING,
        min_value=200.0,
        max_value=250.0,
        recovery_min_value=205.0,
        recovery_max_value=245.0,
    )
    assert volt.recovery_min_value == 205.0

    dq = AlertRule(
        rule_id="demo-dq-01",
        name="Stale Simulation Data",
        category=AlertCategory.DATA_QUALITY,
        scope=AlertScope.HOUSEHOLD,
        unit="s",
        operator=AlertOperator.GT,
        severity=AlertSeverity.INFO,
    )
    assert dq.threshold is None

    validated = validate_rule_set([hp, volt, dq])
    assert len(validated) == 3


def test_duplicate_rule_id_rejected() -> None:
    rule = AlertRule(
        rule_id="dup-1",
        name="Rule A",
        category=AlertCategory.HIGH_ENERGY,
        scope=AlertScope.HOUSEHOLD,
        unit="kWh",
        operator=AlertOperator.GTE,
        severity=AlertSeverity.INFO,
        threshold=1.5,
    )
    with pytest.raises(AlertValidationError, match="duplicate"):
        validate_rule_set([rule, rule])


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rule_id": "   "},
        {"name": ""},
        {"category": "unknown_category"},
        {"severity": "FATAL"},
        {"scope": "building"},
        {"scope": AlertScope.APPLIANCE, "target_device_id": None},
        {"scope": AlertScope.HOUSEHOLD, "target_device_id": "sim-led-bulb-01"},
        {"threshold": None},
        {"threshold": math.nan},
        {"threshold": math.inf},
        {"threshold": -10.0},
        {"unit": "V"},
        {"operator": AlertOperator.OUTSIDE_RANGE},
        {"min_consecutive_readings": 0},
        {"min_duration_s": -1.0},
        {"cooldown_s": math.inf},
        {"recovery_threshold": 1000.0},  # not < threshold for '>'
        {"recovery_threshold": 1200.0},  # contradictory
    ],
)
def test_invalid_high_power_rule_rejected(kwargs: dict) -> None:
    base = {
        "rule_id": "hp-test",
        "name": "Test Rule",
        "category": AlertCategory.HIGH_POWER,
        "scope": AlertScope.HOUSEHOLD,
        "unit": "W",
        "operator": AlertOperator.GT,
        "severity": AlertSeverity.WARNING,
        "threshold": 1000.0,
    }
    base.update(kwargs)
    with pytest.raises(AlertValidationError):
        AlertRule(**base)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_value": 240.0, "max_value": 220.0},
        {"min_value": 230.0, "max_value": 230.0},
        {"min_value": None, "max_value": 250.0},
        {"operator": AlertOperator.GT},
        {"recovery_min_value": 205.0},  # missing max
        {"recovery_min_value": 195.0, "recovery_max_value": 245.0},  # outside min
        {"recovery_min_value": 205.0, "recovery_max_value": 255.0},  # outside max
        {"recovery_min_value": 230.0, "recovery_max_value": 220.0},  # inverted
    ],
)
def test_invalid_voltage_rule_rejected(kwargs: dict) -> None:
    base = {
        "rule_id": "v-test",
        "name": "Voltage Test",
        "category": AlertCategory.VOLTAGE_ANOMALY,
        "scope": AlertScope.HOUSEHOLD,
        "unit": "V",
        "operator": AlertOperator.OUTSIDE_RANGE,
        "severity": AlertSeverity.CRITICAL,
        "min_value": 200.0,
        "max_value": 250.0,
    }
    base.update(kwargs)
    with pytest.raises(AlertValidationError):
        AlertRule(**base)


def test_rule_serialization_round_trip() -> None:
    rule = AlertRule(
        rule_id="demo-hp-rt",
        name="Round-Trip Rule",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.APPLIANCE,
        target_device_id="sim-tv-01",
        unit="W",
        operator=AlertOperator.GTE,
        severity=AlertSeverity.WARNING,
        threshold=200.0,
        recovery_threshold=180.0,
    )
    payload = rule.to_dict()
    assert payload["category"] == "high_power"
    assert payload["severity"] == "WARNING"
    restored = AlertRule.from_mapping(payload)
    assert restored == rule

    with pytest.raises(AlertValidationError, match="missing required"):
        AlertRule.from_mapping({"rule_id": "incomplete"})


def test_alert_model_validation_and_round_trip() -> None:
    alert = Alert(
        alert_id="alert-001",
        rule_id="demo-hp-01",
        category=AlertCategory.HIGH_POWER,
        severity=AlertSeverity.WARNING,
        status=AlertStatus.RESOLVED,
        target_id="household",
        title="High Power Detected",
        description="Illustrative test alert.",
        first_detected_at=T0,
        last_seen_at=T1,
        source="simulation",
        unit="W",
        measured_value=1200.0,
        threshold=1000.0,
        peak_value=1250.0,
        occurrence_count=2,
        acknowledged_at=T1,
        acknowledged_by="Akash Das",
        resolved_at=T2,
    )
    data = alert.to_dict()
    assert data["first_detected_at"] == "2026-12-27T12:00:00Z"
    assert data["resolved_at"] == "2026-12-27T12:00:20Z"
    assert data["status"] == "resolved"
    assert Alert.from_mapping(data) == alert


def test_invalid_alert_timestamps_and_status_combinations() -> None:
    # Naive datetime rejected
    with pytest.raises(AlertValidationError, match="timezone-aware"):
        Alert(
            alert_id="a1",
            rule_id="r1",
            category=AlertCategory.HIGH_POWER,
            severity=AlertSeverity.INFO,
            status=AlertStatus.ACTIVE,
            target_id="household",
            title="t",
            description="d",
            first_detected_at=datetime(2026, 12, 27, 12, 0, 0),
            last_seen_at=T1,
            source="simulation",
            unit="W",
        )

    # last_seen_at < first_detected_at rejected
    with pytest.raises(AlertValidationError, match="last_seen_at"):
        Alert(
            alert_id="a2",
            rule_id="r1",
            category=AlertCategory.HIGH_POWER,
            severity=AlertSeverity.INFO,
            status=AlertStatus.ACTIVE,
            target_id="household",
            title="t",
            description="d",
            first_detected_at=T1,
            last_seen_at=T0,
            source="simulation",
            unit="W",
        )

    # Acknowledged without acknowledged_at rejected
    with pytest.raises(AlertValidationError, match="acknowledged_at"):
        Alert(
            alert_id="a3",
            rule_id="r1",
            category=AlertCategory.HIGH_POWER,
            severity=AlertSeverity.WARNING,
            status=AlertStatus.ACKNOWLEDGED,
            target_id="household",
            title="t",
            description="d",
            first_detected_at=T0,
            last_seen_at=T1,
            source="simulation",
            unit="W",
        )

    # Active with resolved_at rejected
    with pytest.raises(AlertValidationError, match="non-resolved"):
        Alert(
            alert_id="a4",
            rule_id="r1",
            category=AlertCategory.HIGH_POWER,
            severity=AlertSeverity.WARNING,
            status=AlertStatus.ACTIVE,
            target_id="household",
            title="t",
            description="d",
            first_detected_at=T0,
            last_seen_at=T1,
            source="simulation",
            unit="W",
            resolved_at=T2,
        )
