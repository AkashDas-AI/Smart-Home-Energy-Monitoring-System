"""Reusable validator for standardized electrical sensor measurements.

Validates structural integrity, numeric finiteness and bounds, electrical
consistency (P = V * I * PF), energy monotonicity, timestamp ordering, and
source identification without mutating or silently correcting readings.

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Any

REQUIRED_FIELDS: tuple[str, ...] = (
    "device_id",
    "timestamp",
    "voltage_v",
    "current_a",
    "active_power_w",
    "energy_kwh",
    "power_factor",
    "frequency_hz",
    "appliance_status",
    "source",
)

ALLOWED_SOURCES: tuple[str, ...] = ("simulation", "firmware_mock", "hardware")
ALLOWED_STATUSES: tuple[str, ...] = ("ON", "OFF")


@dataclass(frozen=True)
class ValidationLimits:
    """Configurable operating limits and tolerances for measurement validation."""

    min_voltage_v: float = 80.0
    max_voltage_v: float = 260.0
    min_current_a: float = 0.0
    max_current_a: float = 100.0
    min_power_w: float = 0.0
    max_power_w: float = 23000.0
    min_frequency_hz: float = 45.0
    max_frequency_hz: float = 65.0
    power_abs_tolerance_w: float = 0.1
    power_rel_tolerance: float = 0.01
    max_integration_gap_s: float = 60.0
    allowed_sources: tuple[str, ...] = ALLOWED_SOURCES
    allowed_statuses: tuple[str, ...] = ALLOWED_STATUSES


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of validating a single electrical measurement."""

    is_valid: bool
    errors: tuple[str, ...] = field(default_factory=tuple)


def _is_finite_number(value: Any) -> bool:
    """Return True if value is a finite int/float (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def _parse_utc_iso_timestamp(value: Any) -> datetime | None:
    """Parse an ISO 8601 UTC timestamp string; return None if invalid."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if not (text.endswith("Z") or text.endswith("+00:00")):
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        return None
    return parsed.astimezone(timezone.utc)


def validate_measurement(
    reading: dict[str, Any],
    limits: ValidationLimits | None = None,
    previous: dict[str, Any] | None = None,
    expected_source: str | None = None,
) -> ValidationResult:
    """Validate a standardized electrical measurement dictionary.

    Args:
        reading: Measurement dictionary following the Common Sensor Data Specification.
        limits: Optional configurable validation limits. Defaults to ``ValidationLimits()``.
        previous: Optional previous valid measurement from the same device for
            energy monotonicity and timestamp ordering checks.
        expected_source: Optional source string that ``reading["source"]`` must match.

    Returns:
        ``ValidationResult`` with ``is_valid`` flag and descriptive error messages.
    """
    cfg = limits if limits is not None else ValidationLimits()
    errors: list[str] = []

    if not isinstance(reading, dict):
        return ValidationResult(False, ("measurement must be a dictionary",))

    # 1. Structural validation
    missing = [key for key in REQUIRED_FIELDS if key not in reading]
    if missing:
        errors.append(f"missing required fields: {', '.join(missing)}")
        return ValidationResult(False, tuple(errors))

    device_id = reading["device_id"]
    if not isinstance(device_id, str) or not device_id.strip():
        errors.append("device_id must be a non-empty string")

    ts_utc = _parse_utc_iso_timestamp(reading["timestamp"])
    if ts_utc is None:
        errors.append("timestamp must be a valid timezone-aware ISO 8601 UTC string")

    source = reading["source"]
    if not isinstance(source, str) or source not in cfg.allowed_sources:
        errors.append(f"source must be one of {cfg.allowed_sources}")
    elif expected_source is not None and source != expected_source:
        errors.append(f"source '{source}' does not match expected '{expected_source}'")

    status = reading["appliance_status"]
    if not isinstance(status, str) or status not in cfg.allowed_statuses:
        errors.append(f"appliance_status must be one of {cfg.allowed_statuses}")

    # 2. Numeric validation
    numeric_fields = (
        "voltage_v",
        "current_a",
        "active_power_w",
        "energy_kwh",
        "power_factor",
        "frequency_hz",
    )
    numeric_ok = True
    for key in numeric_fields:
        val = reading[key]
        if not _is_finite_number(val):
            errors.append(f"{key} must be a finite number")
            numeric_ok = False

    if numeric_ok:
        voltage = float(reading["voltage_v"])
        current = float(reading["current_a"])
        power = float(reading["active_power_w"])
        energy = float(reading["energy_kwh"])
        pf = float(reading["power_factor"])
        freq = float(reading["frequency_hz"])

        if voltage < 0:
            errors.append("voltage_v must not be negative")
        elif not (cfg.min_voltage_v <= voltage <= cfg.max_voltage_v):
            errors.append(
                f"voltage_v ({voltage}) outside configured range "
                f"[{cfg.min_voltage_v}, {cfg.max_voltage_v}]"
            )

        if current < 0:
            errors.append("current_a must not be negative")
        elif not (cfg.min_current_a <= current <= cfg.max_current_a):
            errors.append(
                f"current_a ({current}) outside configured range "
                f"[{cfg.min_current_a}, {cfg.max_current_a}]"
            )

        if power < 0:
            errors.append("active_power_w must not be negative")
        elif not (cfg.min_power_w <= power <= cfg.max_power_w):
            errors.append(
                f"active_power_w ({power}) outside configured range "
                f"[{cfg.min_power_w}, {cfg.max_power_w}]"
            )

        if energy < 0:
            errors.append("energy_kwh must not be negative")

        if not (0.0 <= pf <= 1.0):
            errors.append("power_factor must be between 0.0 and 1.0")

        if freq <= 0:
            errors.append("frequency_hz must be positive")
        elif not (cfg.min_frequency_hz <= freq <= cfg.max_frequency_hz):
            errors.append(
                f"frequency_hz ({freq}) outside configured range "
                f"[{cfg.min_frequency_hz}, {cfg.max_frequency_hz}]"
            )

        # 3. Electrical consistency
        if status == "OFF":
            if current != 0.0 or power != 0.0:
                errors.append(
                    "OFF appliance must report zero current_a and zero active_power_w"
                )
        elif status == "ON":
            expected_power = voltage * current * pf
            tolerance = max(
                cfg.power_abs_tolerance_w,
                cfg.power_rel_tolerance * expected_power,
            )
            if abs(power - expected_power) > tolerance:
                errors.append(
                    f"active_power_w ({power}) inconsistent with V*I*PF ({expected_power:.3f})"
                )

        # 4. Sequential energy & timestamp validation
        if previous is not None and ts_utc is not None:
            prev_ts = _parse_utc_iso_timestamp(previous.get("timestamp"))
            prev_energy_raw = previous.get("energy_kwh")
            if _is_finite_number(prev_energy_raw):
                prev_energy = float(prev_energy_raw)
                if energy < prev_energy:
                    errors.append(
                        f"energy_kwh decreased ({energy} < {prev_energy})"
                    )
                if prev_ts is not None:
                    elapsed_s = (ts_utc - prev_ts).total_seconds()
                    if elapsed_s < 0:
                        errors.append("timestamp is earlier than previous reading")
                    elif elapsed_s == 0 and energy > prev_energy:
                        errors.append(
                            "duplicate timestamp must not increase energy_kwh"
                        )
                    elif elapsed_s > cfg.max_integration_gap_s and energy > prev_energy:
                        errors.append(
                            f"excessive time gap ({elapsed_s}s > {cfg.max_integration_gap_s}s) "
                            "must not increase energy_kwh"
                        )

    return ValidationResult(len(errors) == 0, tuple(errors))
