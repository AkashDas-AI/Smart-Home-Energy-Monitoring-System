"""Deterministic unit tests for Phase 8 Task 3 AlertDetectionEngine.

All numeric thresholds are illustrative test fixtures only, not electrical
safety limits. Does not use real-time sleeps or Streamlit ``AppTest``.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
import math

import pytest

from backend.alerts import (
    DEFAULT_ALERT_RULES,
    AlertCategory,
    AlertDetectionEngine,
    AlertOperator,
    AlertRule,
    AlertScope,
    AlertSeverity,
    DetectionOutcome,
)
from backend.calculations import EnergyCalculationResult
from python_simulation.collection.collector import CollectionResult

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _ts(offset_s: int) -> str:
    return (T0 + timedelta(seconds=offset_s)).isoformat().replace("+00:00", "Z")


def _reading(
    device_id: str,
    offset_s: int,
    *,
    power_w: float = 100.0,
    voltage_v: float = 230.0,
    source: str = "simulation",
) -> dict:
    return {
        "device_id": device_id,
        "timestamp": _ts(offset_s),
        "active_power_w": power_w,
        "voltage_v": voltage_v,
        "source": source,
    }


def _energy_res(
    device_id: str,
    offset_s: int,
    *,
    acc_kwh: float,
    delta_kwh: float = 0.1,
    status: str = "integrated",
) -> EnergyCalculationResult:
    return EnergyCalculationResult(
        device_id=device_id,
        timestamp=_ts(offset_s),
        source="simulation",
        active_power_w=100.0,
        previous_active_power_w=100.0 if status == "integrated" else None,
        elapsed_seconds=10.0 if status == "integrated" else None,
        delta_energy_kwh=delta_kwh,
        accumulated_energy_kwh=acc_kwh,
        status=status,  # type: ignore[arg-type]
    )


def test_empty_default_rules_produce_no_detections() -> None:
    engine = AlertDetectionEngine(DEFAULT_ALERT_RULES)
    assert engine.rules == ()
    out = engine.evaluate(readings=[_reading("dev-a", 0, power_w=5000.0)])
    assert out == ()


def test_high_power_gt_and_gte_operators_and_household_scope() -> None:
    gt_rule = AlertRule(
        rule_id="hp-gt",
        name="High Power GT",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.HOUSEHOLD,
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=1000.0,
    )
    gte_rule = AlertRule(
        rule_id="hp-gte",
        name="High Power GTE",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.HOUSEHOLD,
        unit="W",
        operator=AlertOperator.GTE,
        severity=AlertSeverity.WARNING,
        threshold=1000.0,
    )
    engine = AlertDetectionEngine([gt_rule, gte_rule])
    out = engine.evaluate(readings=[_reading("dev-a", 0, power_w=400.0), _reading("dev-b", 0, power_w=600.0)])
    by_rule = {r.rule_id: r.outcome for r in out}
    assert by_rule["hp-gt"] == DetectionOutcome.CLEARED
    assert by_rule["hp-gte"] == DetectionOutcome.TRIGGERED


def test_appliance_filtering_and_multi_device_isolation() -> None:
    rule = AlertRule(
        rule_id="dev-a-hp",
        name="Dev A High Power",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.APPLIANCE,
        target_device_id="dev-a",
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=500.0,
    )
    engine = AlertDetectionEngine([rule])
    out = engine.evaluate(readings=[_reading("dev-a", 0, power_w=600.0), _reading("dev-b", 0, power_w=900.0)])
    assert len(out) == 1
    assert out[0].target_id == "dev-a"
    assert out[0].outcome == DetectionOutcome.TRIGGERED


def test_consecutive_readings_reset_and_duration_and_duplicates() -> None:
    rule = AlertRule(
        rule_id="sustained-hp",
        name="Sustained High Power",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.APPLIANCE,
        target_device_id="dev-a",
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=500.0,
        min_consecutive_readings=2,
        min_duration_s=10.0,
    )
    engine = AlertDetectionEngine([rule])

    # 1st reading -> PENDING (1/2, 0s/10s)
    r1 = engine.evaluate(readings=[_reading("dev-a", 0, power_w=600.0)])[0]
    assert r1.outcome == DetectionOutcome.PENDING
    assert r1.consecutive_count == 1

    # Duplicate timestamp ignored -> does NOT increment count
    assert engine.evaluate(readings=[_reading("dev-a", 0, power_w=600.0)]) == ()
    # Out-of-order timestamp ignored
    assert engine.evaluate(readings=[_reading("dev-a", -5, power_w=600.0)]) == ()

    # Normal reading resets consecutive counter
    rc = engine.evaluate(readings=[_reading("dev-a", 5, power_w=100.0)])[0]
    assert rc.outcome == DetectionOutcome.CLEARED
    assert rc.consecutive_count == 0

    # New violation at t=10 -> PENDING (1/2)
    rp = engine.evaluate(readings=[_reading("dev-a", 10, power_w=600.0)])[0]
    assert rp.outcome == DetectionOutcome.PENDING
    assert rp.consecutive_count == 1

    # 2nd violating reading at t=15 -> still PENDING (duration 5s < 10s)
    rp2 = engine.evaluate(readings=[_reading("dev-a", 15, power_w=600.0)])[0]
    assert rp2.outcome == DetectionOutcome.PENDING
    assert rp2.violation_duration_s == pytest.approx(5.0)

    # 3rd violating reading at t=20 -> TRIGGERED (duration 10s >= 10s)
    rt = engine.evaluate(readings=[_reading("dev-a", 20, power_w=600.0)])[0]
    assert rt.outcome == DetectionOutcome.TRIGGERED
    assert rt.consecutive_count == 3


def test_hysteresis_single_threshold_and_voltage_band() -> None:
    hp_rule = AlertRule(
        rule_id="hp-hyst",
        name="HP Hysteresis",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.APPLIANCE,
        target_device_id="dev-a",
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=1000.0,
        recovery_threshold=900.0,
    )
    v_rule = AlertRule(
        rule_id="v-hyst",
        name="Voltage Band",
        category=AlertCategory.VOLTAGE_ANOMALY,
        scope=AlertScope.APPLIANCE,
        target_device_id="dev-a",
        unit="V",
        operator=AlertOperator.OUTSIDE_RANGE,
        severity=AlertSeverity.CRITICAL,
        min_value=200.0,
        max_value=250.0,
        recovery_min_value=205.0,
        recovery_max_value=245.0,
    )
    engine = AlertDetectionEngine([hp_rule, v_rule])

    # Trigger both (power > 1000, voltage < 200)
    out1 = {r.rule_id: r.outcome for r in engine.evaluate(readings=[_reading("dev-a", 0, power_w=1100.0, voltage_v=195.0)])}
    assert out1 == {"hp-hyst": DetectionOutcome.TRIGGERED, "v-hyst": DetectionOutcome.TRIGGERED}

    # Inside hysteresis deadband -> HOLDING
    out2 = {r.rule_id: r.outcome for r in engine.evaluate(readings=[_reading("dev-a", 5, power_w=950.0, voltage_v=202.0)])}
    assert out2 == {"hp-hyst": DetectionOutcome.HOLDING, "v-hyst": DetectionOutcome.HOLDING}

    # Back inside recovery range -> CLEARED
    out3 = {r.rule_id: r.outcome for r in engine.evaluate(readings=[_reading("dev-a", 10, power_w=850.0, voltage_v=230.0)])}
    assert out3 == {"hp-hyst": DetectionOutcome.CLEARED, "v-hyst": DetectionOutcome.CLEARED}

    # Above max voltage -> TRIGGERED
    out4 = {r.rule_id: r.outcome for r in engine.evaluate(readings=[_reading("dev-a", 15, power_w=100.0, voltage_v=260.0)])}
    assert out4["v-hyst"] == DetectionOutcome.TRIGGERED


def test_invalid_non_finite_measurements_ignored_safely() -> None:
    rule = AlertRule(
        rule_id="v-check",
        name="Voltage Check",
        category=AlertCategory.VOLTAGE_ANOMALY,
        scope=AlertScope.APPLIANCE,
        target_device_id="dev-a",
        unit="V",
        operator=AlertOperator.OUTSIDE_RANGE,
        severity=AlertSeverity.WARNING,
        min_value=200.0,
        max_value=250.0,
    )
    engine = AlertDetectionEngine([rule])
    out = engine.evaluate(
        readings=[
            _reading("dev-a", 0, voltage_v=math.nan),
            _reading("dev-a", 5, voltage_v=math.inf),
        ]
    )
    assert out == ()


def test_high_energy_uses_integrated_results_and_deduplicates() -> None:
    rule = AlertRule(
        rule_id="he-hh",
        name="Session High Energy",
        category=AlertCategory.HIGH_ENERGY,
        scope=AlertScope.HOUSEHOLD,
        unit="kWh",
        operator=AlertOperator.GTE,
        severity=AlertSeverity.INFO,
        threshold=1.0,
    )
    engine = AlertDetectionEngine([rule])

    # Instantaneous power alone must NOT trigger high-energy
    assert engine.evaluate(readings=[_reading("dev-a", 0, power_w=5000.0)]) == ()

    # Initialized / skipped energy results excluded
    assert engine.evaluate(energy_results=[_energy_res("dev-a", 0, acc_kwh=2.0, status="initialized")]) == ()
    assert engine.evaluate(energy_results=[_energy_res("dev-a", 5, acc_kwh=2.0, status="skipped")]) == ()

    # Integrated readings below threshold -> CLEARED
    r1 = engine.evaluate(energy_results=[_energy_res("dev-a", 10, acc_kwh=0.6)])[0]
    assert r1.outcome == DetectionOutcome.CLEARED

    # Repeating identical energy record must NOT re-evaluate
    assert engine.evaluate(energy_results=[_energy_res("dev-a", 10, acc_kwh=0.6)]) == ()

    # Second device brings household sum to 1.1 kWh -> TRIGGERED
    r2 = engine.evaluate(energy_results=[_energy_res("dev-b", 20, acc_kwh=0.5)])[0]
    assert r2.outcome == DetectionOutcome.TRIGGERED
    assert r2.measured_value == pytest.approx(1.1)


def test_abnormal_usage_and_data_quality_and_reset() -> None:
    abnormal_rule = AlertRule(
        rule_id="abn-power",
        name="Abnormal Power Draw",
        category=AlertCategory.ABNORMAL_USAGE,
        scope=AlertScope.APPLIANCE,
        target_device_id="dev-a",
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=800.0,
    )
    dq_rule = AlertRule(
        rule_id="dq-err",
        name="Collection Errors",
        category=AlertCategory.DATA_QUALITY,
        scope=AlertScope.HOUSEHOLD,
        unit="count",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=0.0,
    )
    stale_rule = AlertRule(
        rule_id="dq-stale",
        name="Stale Data",
        category=AlertCategory.DATA_QUALITY,
        scope=AlertScope.HOUSEHOLD,
        unit="s",
        operator=AlertOperator.GT,
        severity=AlertSeverity.INFO,
        threshold=6.0,
    )
    engine = AlertDetectionEngine([abnormal_rule, dq_rule, stale_rule])

    coll = CollectionResult(
        cycle_timestamp=_ts(0),
        collected_count=1,
        valid_readings=[],
        rejected_readings=[("dev-a", ("bad reading",))],
        errors=[],
        consecutive_failures=0,
        status="partial",
    )
    out = engine.evaluate(
        readings=[_reading("dev-a", 0, power_w=950.0)],
        collection_result=coll,
        data_age_s=10.0,
    )
    by_id = {r.rule_id: r.outcome for r in out}
    assert by_id == {
        "abn-power": DetectionOutcome.TRIGGERED,
        "dq-err": DetectionOutcome.TRIGGERED,
        "dq-stale": DetectionOutcome.TRIGGERED,
    }

    engine.reset()
    # After reset, same timestamp is accepted cleanly again
    out_after_reset = engine.evaluate(readings=[_reading("dev-a", 0, power_w=950.0)])
    assert len(out_after_reset) == 1
    assert out_after_reset[0].outcome == DetectionOutcome.TRIGGERED
