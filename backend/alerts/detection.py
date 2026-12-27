"""Deterministic alert detection engine (Phase 8 Task 3).

Evaluates configured ``AlertRule`` objects against validated readings,
Phase 4 power results, Phase 5 energy results, and Phase 3 collection status.

Scope boundary:
    - Does **not** manage alert lifecycle transitions (acknowledgement,
      resolution timestamps, cooldowns, or history retention — Task 4).
    - Does **not** touch Streamlit session state, MQTT, or SQLite.
    - Preserves ``DEFAULT_ALERT_RULES = ()`` (zero implicit thresholds).

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import math
from typing import Any

from backend.alerts.config import DEFAULT_ALERT_RULES, AlertRule, validate_rule_set
from backend.alerts.models import (
    ALLOWED_SOURCES,
    AlertCategory,
    AlertOperator,
    AlertScope,
    AlertSeverity,
    AlertValidationError,
    format_utc_iso,
    require_utc_datetime,
)
from backend.calculations.energy_calculator import EnergyCalculationResult
from backend.calculations.power_calculator import PowerCalculationResult
from backend.calculations.processor import PowerBatchResult
from python_simulation.collection.collector import CollectionResult


class DetectionOutcome(str, Enum):
    """Outcome emitted by the detection engine for one rule/target evaluation."""

    TRIGGERED = "triggered"
    PENDING = "pending"
    HOLDING = "holding"
    CLEARED = "cleared"


@dataclass(frozen=True)
class DetectionResult:
    """Immutable outcome produced by ``AlertDetectionEngine.evaluate()``."""

    rule_id: str
    category: AlertCategory
    severity: AlertSeverity
    target_id: str
    outcome: DetectionOutcome
    timestamp: datetime
    source: str
    unit: str
    title: str
    description: str
    measured_value: float | None = None
    threshold: float | None = None
    min_value: float | None = None
    max_value: float | None = None
    consecutive_count: int = 0
    violation_duration_s: float = 0.0


@dataclass
class _RuleTargetState:
    last_timestamp: datetime | None = None
    first_violation_ts: datetime | None = None
    consecutive_count: int = 0
    in_violation: bool = False


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    num = float(value)
    return num if math.isfinite(num) else None


def _safe_parse_utc(value: Any) -> datetime | None:
    try:
        return require_utc_datetime(value, "timestamp")
    except AlertValidationError:
        return None


def _safe_source(value: Any) -> str:
    if isinstance(value, str) and value.strip() in ALLOWED_SOURCES:
        return value.strip()
    return "simulation"


def _compare_single(value: float, op: AlertOperator, threshold: float) -> bool:
    if op == AlertOperator.GT:
        return value > threshold
    if op == AlertOperator.GTE:
        return value >= threshold
    if op == AlertOperator.LT:
        return value < threshold
    if op == AlertOperator.LTE:
        return value <= threshold
    return False


def _is_recovered_single(value: float, rule: AlertRule) -> bool:
    assert rule.threshold is not None
    if rule.recovery_threshold is None:
        return not _compare_single(value, rule.operator, rule.threshold)
    if rule.operator in (AlertOperator.GT, AlertOperator.GTE):
        return value < rule.recovery_threshold
    return value > rule.recovery_threshold


def _is_violating_range(value: float, rule: AlertRule) -> bool:
    assert rule.min_value is not None and rule.max_value is not None
    return value < rule.min_value or value > rule.max_value


def _is_recovered_range(value: float, rule: AlertRule) -> bool:
    assert rule.min_value is not None and rule.max_value is not None
    if rule.recovery_min_value is not None and rule.recovery_max_value is not None:
        return rule.recovery_min_value <= value <= rule.recovery_max_value
    return rule.min_value <= value <= rule.max_value


def _convert_power_unit(watts: float, unit: str) -> float:
    return watts / 1000.0 if unit == "kW" else watts


class AlertDetectionEngine:
    """Stateless-friendly, rule-based alert detection engine.

    Maintains only minimal per-``(rule_id, target_id)`` evaluation state needed
    for consecutive-reading counts, timestamp-based duration checks, duplicate/
    out-of-order protection, hysteresis holding, and energy-record deduplication.
    """

    def __init__(self, rules: Iterable[AlertRule] = DEFAULT_ALERT_RULES) -> None:
        self._rules: tuple[AlertRule, ...] = validate_rule_set(rules)
        self._states: dict[tuple[str, str], _RuleTargetState] = {}
        self._seen_energy_keys: set[tuple[str, str]] = set()
        self._device_energy_kwh: dict[str, float] = {}

    @property
    def rules(self) -> tuple[AlertRule, ...]:
        """Configured immutable rules."""
        return self._rules

    def reset(self) -> None:
        """Clear all internal evaluation state and deduplication history."""
        self._states.clear()
        self._seen_energy_keys.clear()
        self._device_energy_kwh.clear()

    def _evaluate_condition(
        self,
        rule: AlertRule,
        target_id: str,
        timestamp: datetime,
        source: str,
        measured_value: float,
        *,
        violating: bool,
        recovered: bool,
        description_override: str | None = None,
    ) -> DetectionResult | None:
        key = (rule.rule_id, target_id)
        state = self._states.get(key)
        if state is None:
            state = _RuleTargetState()
            self._states[key] = state

        # Duplicate or out-of-order timestamp guard
        if state.last_timestamp is not None and timestamp <= state.last_timestamp:
            return None
        state.last_timestamp = timestamp

        if violating:
            if state.first_violation_ts is None:
                state.first_violation_ts = timestamp
            state.consecutive_count += 1
            duration_s = (timestamp - state.first_violation_ts).total_seconds()
            meets_sustained = (
                state.consecutive_count >= rule.min_consecutive_readings
                and duration_s >= rule.min_duration_s
            )
            if meets_sustained:
                state.in_violation = True
                outcome = DetectionOutcome.TRIGGERED
                desc = (
                    description_override
                    or f"{rule.name}: measured {measured_value:.4g} {rule.unit} "
                    f"violated rule for {target_id}."
                )
            else:
                outcome = DetectionOutcome.PENDING
                desc = (
                    f"{rule.name}: pending ({state.consecutive_count}/{rule.min_consecutive_readings} "
                    f"readings, {duration_s:.1f}/{rule.min_duration_s:.1f} s)."
                )
            return DetectionResult(
                rule_id=rule.rule_id,
                category=rule.category,
                severity=rule.severity,
                target_id=target_id,
                outcome=outcome,
                timestamp=timestamp,
                source=source,
                unit=rule.unit,
                title=rule.name,
                description=desc,
                measured_value=measured_value,
                threshold=rule.threshold,
                min_value=rule.min_value,
                max_value=rule.max_value,
                consecutive_count=state.consecutive_count,
                violation_duration_s=duration_s,
            )

        if recovered:
            was_active = state.in_violation or state.consecutive_count > 0
            state.first_violation_ts = None
            state.consecutive_count = 0
            state.in_violation = False
            if not was_active:
                return DetectionResult(
                    rule_id=rule.rule_id,
                    category=rule.category,
                    severity=rule.severity,
                    target_id=target_id,
                    outcome=DetectionOutcome.CLEARED,
                    timestamp=timestamp,
                    source=source,
                    unit=rule.unit,
                    title=rule.name,
                    description=f"{rule.name}: normal condition for {target_id}.",
                    measured_value=measured_value,
                    threshold=rule.threshold,
                    min_value=rule.min_value,
                    max_value=rule.max_value,
                    consecutive_count=0,
                    violation_duration_s=0.0,
                )
            return DetectionResult(
                rule_id=rule.rule_id,
                category=rule.category,
                severity=rule.severity,
                target_id=target_id,
                outcome=DetectionOutcome.CLEARED,
                timestamp=timestamp,
                source=source,
                unit=rule.unit,
                title=rule.name,
                description=f"{rule.name}: condition recovered for {target_id}.",
                measured_value=measured_value,
                threshold=rule.threshold,
                min_value=rule.min_value,
                max_value=rule.max_value,
                consecutive_count=0,
                violation_duration_s=0.0,
            )

        # Hysteresis deadband: neither newly violating nor recovered
        duration_s = (
            (timestamp - state.first_violation_ts).total_seconds()
            if state.first_violation_ts is not None
            else 0.0
        )
        return DetectionResult(
            rule_id=rule.rule_id,
            category=rule.category,
            severity=rule.severity,
            target_id=target_id,
            outcome=DetectionOutcome.HOLDING if state.in_violation else DetectionOutcome.CLEARED,
            timestamp=timestamp,
            source=source,
            unit=rule.unit,
            title=rule.name,
            description=(
                f"{rule.name}: value {measured_value:.4g} {rule.unit} remains within "
                f"hysteresis band for {target_id}."
            ),
            measured_value=measured_value,
            threshold=rule.threshold,
            min_value=rule.min_value,
            max_value=rule.max_value,
            consecutive_count=state.consecutive_count,
            violation_duration_s=duration_s,
        )

    def _extract_samples(
        self,
        readings: Iterable[Mapping[str, Any]],
        power_results: Iterable[PowerCalculationResult],
    ) -> list[dict[str, Any]]:
        samples: list[dict[str, Any]] = []
        seen_devices: set[str] = set()

        for pr in power_results:
            if not isinstance(pr, PowerCalculationResult):
                continue
            ts = _safe_parse_utc(pr.timestamp)
            if ts is None:
                continue
            samples.append(
                {
                    "device_id": pr.device_id,
                    "timestamp": ts,
                    "source": _safe_source(pr.source),
                    "active_power_w": _finite_number(pr.active_power_w),
                    "voltage_v": _finite_number(pr.voltage_v),
                }
            )
            seen_devices.add(pr.device_id)

        for reading in readings:
            if not isinstance(reading, Mapping):
                continue
            device_id = reading.get("device_id")
            if not isinstance(device_id, str) or not device_id.strip():
                continue
            if device_id in seen_devices:
                continue
            ts = _safe_parse_utc(reading.get("timestamp"))
            if ts is None:
                continue
            samples.append(
                {
                    "device_id": device_id.strip(),
                    "timestamp": ts,
                    "source": _safe_source(reading.get("source")),
                    "active_power_w": _finite_number(reading.get("active_power_w")),
                    "voltage_v": _finite_number(reading.get("voltage_v")),
                }
            )

        return samples

    def _ingest_energy_results(
        self,
        energy_results: Iterable[EnergyCalculationResult],
    ) -> tuple[list[tuple[str, datetime, str, float]], datetime | None, str]:
        """Deduplicate integrated energy results; exclude initialized/skipped."""
        new_entries: list[tuple[str, datetime, str, float]] = []
        latest_ts: datetime | None = None
        latest_source = "simulation"

        for res in energy_results:
            if not isinstance(res, EnergyCalculationResult):
                continue
            if res.status != "integrated":
                continue
            ts = _safe_parse_utc(res.timestamp)
            if ts is None:
                continue
            acc = _finite_number(res.accumulated_energy_kwh)
            if acc is None or acc < 0.0:
                continue
            key = (res.device_id, format_utc_iso(ts))
            if key in self._seen_energy_keys:
                continue
            self._seen_energy_keys.add(key)

            prev = self._device_energy_kwh.get(res.device_id, 0.0)
            self._device_energy_kwh[res.device_id] = max(prev, acc)
            src = _safe_source(res.source)
            new_entries.append((res.device_id, ts, src, self._device_energy_kwh[res.device_id]))
            if latest_ts is None or ts > latest_ts:
                latest_ts = ts
                latest_source = src

        return new_entries, latest_ts, latest_source

    def evaluate(
        self,
        *,
        readings: Iterable[Mapping[str, Any]] = (),
        power_results: Iterable[PowerCalculationResult] = (),
        energy_results: Iterable[EnergyCalculationResult] = (),
        collection_result: CollectionResult | None = None,
        power_batch: PowerBatchResult | None = None,
        timestamp: datetime | None = None,
        data_age_s: float | None = None,
    ) -> tuple[DetectionResult, ...]:
        """Evaluate all enabled rules against the supplied inputs."""
        if not self._rules:
            return ()

        samples = self._extract_samples(readings, power_results)
        energy_entries, energy_latest_ts, energy_source = self._ingest_energy_results(
            energy_results
        )

        outcomes: list[DetectionResult] = []
        fallback_ts = (
            require_utc_datetime(timestamp, "timestamp")
            if timestamp is not None
            else (
                _safe_parse_utc(collection_result.cycle_timestamp)
                if collection_result is not None
                else None
            )
        )

        for rule in self._rules:
            if not rule.enabled:
                continue

            if rule.category in (AlertCategory.HIGH_POWER, AlertCategory.ABNORMAL_USAGE):
                if rule.threshold is None or rule.unit not in ("W", "kW"):
                    continue
                if rule.scope == AlertScope.HOUSEHOLD:
                    valid_powers = [
                        s["active_power_w"]
                        for s in samples
                        if s["active_power_w"] is not None and s["active_power_w"] >= 0.0
                    ]
                    if not valid_powers:
                        continue
                    cycle_ts = max(s["timestamp"] for s in samples if s["active_power_w"] is not None)
                    src = samples[0]["source"]
                    val = _convert_power_unit(sum(valid_powers), rule.unit)
                    res = self._evaluate_condition(
                        rule,
                        "household",
                        cycle_ts,
                        src,
                        val,
                        violating=_compare_single(val, rule.operator, rule.threshold),
                        recovered=_is_recovered_single(val, rule),
                    )
                    if res is not None:
                        outcomes.append(res)
                else:
                    for s in samples:
                        if rule.target_device_id != "*" and s["device_id"] != rule.target_device_id:
                            continue
                        pw = s["active_power_w"]
                        if pw is None or pw < 0.0:
                            continue
                        val = _convert_power_unit(pw, rule.unit)
                        res = self._evaluate_condition(
                            rule,
                            s["device_id"],
                            s["timestamp"],
                            s["source"],
                            val,
                            violating=_compare_single(val, rule.operator, rule.threshold),
                            recovered=_is_recovered_single(val, rule),
                        )
                        if res is not None:
                            outcomes.append(res)

            elif rule.category == AlertCategory.VOLTAGE_ANOMALY:
                for s in samples:
                    v = s["voltage_v"]
                    if v is None or v < 0.0:
                        continue
                    if (
                        rule.scope == AlertScope.APPLIANCE
                        and rule.target_device_id != "*"
                        and s["device_id"] != rule.target_device_id
                    ):
                        continue
                    target = s["device_id"] if rule.scope == AlertScope.APPLIANCE else "household"
                    res = self._evaluate_condition(
                        rule,
                        target,
                        s["timestamp"],
                        s["source"],
                        v,
                        violating=_is_violating_range(v, rule),
                        recovered=_is_recovered_range(v, rule),
                    )
                    if res is not None:
                        outcomes.append(res)

            elif rule.category == AlertCategory.HIGH_ENERGY:
                if rule.threshold is None or not energy_entries:
                    continue
                if rule.scope == AlertScope.HOUSEHOLD and energy_latest_ts is not None:
                    total_kwh = sum(self._device_energy_kwh.values())
                    res = self._evaluate_condition(
                        rule,
                        "household",
                        energy_latest_ts,
                        energy_source,
                        total_kwh,
                        violating=_compare_single(total_kwh, rule.operator, rule.threshold),
                        recovered=_is_recovered_single(total_kwh, rule),
                    )
                    if res is not None:
                        outcomes.append(res)
                else:
                    for dev_id, ts, src, acc_kwh in energy_entries:
                        if rule.target_device_id != "*" and dev_id != rule.target_device_id:
                            continue
                        res = self._evaluate_condition(
                            rule,
                            dev_id,
                            ts,
                            src,
                            acc_kwh,
                            violating=_compare_single(acc_kwh, rule.operator, rule.threshold),
                            recovered=_is_recovered_single(acc_kwh, rule),
                        )
                        if res is not None:
                            outcomes.append(res)

            elif rule.category == AlertCategory.DATA_QUALITY:
                eval_ts = fallback_ts or (samples[0]["timestamp"] if samples else None)
                if eval_ts is None:
                    continue
                if rule.unit == "s" and rule.threshold is not None and data_age_s is not None:
                    age = _finite_number(data_age_s)
                    if age is not None and age >= 0.0:
                        res = self._evaluate_condition(
                            rule,
                            "household" if rule.scope == AlertScope.HOUSEHOLD else (rule.target_device_id or "household"),
                            eval_ts,
                            "simulation",
                            age,
                            violating=_compare_single(age, rule.operator, rule.threshold),
                            recovered=_is_recovered_single(age, rule),
                            description_override=(
                                f"{rule.name}: data age {age:.1f} s exceeds limit {rule.threshold:.1f} s."
                            ),
                        )
                        if res is not None:
                            outcomes.append(res)
                elif collection_result is not None or power_batch is not None:
                    err_count = 0
                    if collection_result is not None:
                        err_count += len(collection_result.errors) + len(
                            collection_result.rejected_readings
                        )
                        if collection_result.status == "failed" and err_count == 0:
                            err_count = 1
                    if power_batch is not None:
                        err_count += len(power_batch.errors)
                    threshold = rule.threshold if rule.threshold is not None else 0.0
                    violating = (
                        _compare_single(float(err_count), rule.operator, threshold)
                        if rule.threshold is not None
                        else err_count > 0
                    )
                    recovered = (
                        _is_recovered_single(float(err_count), rule)
                        if rule.threshold is not None
                        else err_count == 0
                    )
                    target = (
                        "household"
                        if rule.scope == AlertScope.HOUSEHOLD
                        else (rule.target_device_id or "household")
                    )
                    res = self._evaluate_condition(
                        rule,
                        target,
                        eval_ts,
                        "simulation",
                        float(err_count),
                        violating=violating,
                        recovered=recovered,
                    )
                    if res is not None:
                        outcomes.append(res)

        return tuple(outcomes)
