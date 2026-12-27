"""Electrical power calculation engine for simplified single-phase AC loads.

Calculates:
    - Apparent power: ``S = V_RMS * I_RMS`` (VA)
    - Active power: ``P = V_RMS * I_RMS * PF`` (W)
    - Reactive power magnitude: ``Q = sqrt(S^2 - P^2)`` (var) under the simplified
      sinusoidal AC assumption (harmonic distortion power is not modeled; leading
      vs. lagging sign is not determined).
    - Power factor: ``PF = P / S`` (``0.0`` when ``S == 0.0``).

Independent of MQTT, SQLite, dashboard, energy accumulation (Phase 5), and
electricity billing (Phase 6).

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Literal

from python_simulation.sensors.measurement_validator import (
    ALLOWED_SOURCES,
    ALLOWED_STATUSES,
    REQUIRED_FIELDS,
)

DEFAULT_ABS_TOLERANCE_W = 0.1
DEFAULT_REL_TOLERANCE = 0.01
_FLOAT_SQ_EPSILON = 1e-6

CalculationStatus = Literal["ok", "warning"]


class PowerCalculationError(ValueError):
    """Raised when input measurements cannot produce a valid power calculation."""


@dataclass(frozen=True)
class PowerCalculationResult:
    """Immutable result of instantaneous AC power calculation."""

    device_id: str
    timestamp: str
    source: str
    voltage_v: float
    current_a: float
    reported_active_power_w: float
    active_power_w: float
    apparent_power_va: float
    reactive_power_var: float | None
    power_factor: float
    frequency_hz: float
    power_difference_w: float
    status: CalculationStatus
    warnings: tuple[str, ...] = ()


def _require_finite_number(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PowerCalculationError(f"{field_name} must be a finite numeric value")
    num = float(value)
    if not math.isfinite(num):
        raise PowerCalculationError(f"{field_name} must be finite (not NaN or Infinity)")
    return num


def _validate_utc_timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PowerCalculationError("timestamp must be a non-empty ISO 8601 UTC string")
    text = value.strip()
    if not (text.endswith("Z") or text.endswith("+00:00")):
        raise PowerCalculationError("timestamp must be timezone-aware UTC ISO 8601")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PowerCalculationError(f"invalid timestamp format: {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise PowerCalculationError("timestamp must be timezone-aware UTC ISO 8601")
    return text


def calculate_power(
    measurement: Mapping[str, Any],
    *,
    abs_tolerance_w: float = DEFAULT_ABS_TOLERANCE_W,
    rel_tolerance: float = DEFAULT_REL_TOLERANCE,
) -> PowerCalculationResult:
    """Calculate active, apparent, reactive magnitude, and power factor.

    Does not mutate ``measurement``. Raises ``PowerCalculationError`` on invalid
    inputs or mathematically impossible conditions. Reports mismatches between
    ``reported_active_power_w`` and independently calculated ``active_power_w``
    via ``status = "warning"`` while preserving both values.
    """
    if not isinstance(measurement, Mapping):
        raise PowerCalculationError("measurement must be a mapping")
    if abs_tolerance_w < 0 or not math.isfinite(abs_tolerance_w):
        raise PowerCalculationError("abs_tolerance_w must be finite and non-negative")
    if rel_tolerance < 0 or not math.isfinite(rel_tolerance):
        raise PowerCalculationError("rel_tolerance must be finite and non-negative")

    missing = [key for key in REQUIRED_FIELDS if key not in measurement]
    if missing:
        raise PowerCalculationError(f"missing required fields: {', '.join(missing)}")

    device_id = measurement["device_id"]
    if not isinstance(device_id, str) or not device_id.strip():
        raise PowerCalculationError("device_id must be a non-empty string")

    timestamp = _validate_utc_timestamp(measurement["timestamp"])

    source = measurement["source"]
    if not isinstance(source, str) or source not in ALLOWED_SOURCES:
        raise PowerCalculationError(f"source must be one of {ALLOWED_SOURCES}")

    status_label = measurement["appliance_status"]
    if not isinstance(status_label, str) or status_label not in ALLOWED_STATUSES:
        raise PowerCalculationError(
            f"appliance_status must be one of {ALLOWED_STATUSES}"
        )

    voltage_v = _require_finite_number(measurement["voltage_v"], "voltage_v")
    current_a = _require_finite_number(measurement["current_a"], "current_a")
    reported_power_w = _require_finite_number(
        measurement["active_power_w"], "active_power_w"
    )
    input_pf = _require_finite_number(measurement["power_factor"], "power_factor")
    frequency_hz = _require_finite_number(measurement["frequency_hz"], "frequency_hz")

    if voltage_v < 0.0:
        raise PowerCalculationError("voltage_v must be non-negative")
    if current_a < 0.0:
        raise PowerCalculationError("current_a must be non-negative")
    if reported_power_w < 0.0:
        raise PowerCalculationError("active_power_w must be non-negative")
    if not (0.0 <= input_pf <= 1.0):
        raise PowerCalculationError("power_factor must be between 0.0 and 1.0")
    if frequency_hz <= 0.0:
        raise PowerCalculationError("frequency_hz must be positive")

    if status_label == "OFF" and (current_a != 0.0 or reported_power_w != 0.0):
        raise PowerCalculationError(
            "OFF appliance must have zero current_a and zero active_power_w"
        )

    apparent_power_va = voltage_v * current_a
    if apparent_power_va == 0.0:
        active_power_w = 0.0
        reactive_power_var: float | None = 0.0
        derived_pf = 0.0
    else:
        active_power_w = apparent_power_va * input_pf
        power_tol = max(abs_tolerance_w, rel_tolerance * apparent_power_va)
        if active_power_w > apparent_power_va + power_tol:
            raise PowerCalculationError(
                f"calculated active power ({active_power_w:.4f} W) exceeds "
                f"apparent power ({apparent_power_va:.4f} VA)"
            )
        diff_sq = (apparent_power_va * apparent_power_va) - (
            active_power_w * active_power_w
        )
        if diff_sq >= 0.0:
            reactive_power_var = math.sqrt(diff_sq)
        elif abs(diff_sq) <= _FLOAT_SQ_EPSILON * max(
            1.0, apparent_power_va * apparent_power_va
        ):
            reactive_power_var = 0.0
        else:
            raise PowerCalculationError(
                "cannot compute reactive power: S^2 - P^2 is materially negative"
            )
        derived_pf = active_power_w / apparent_power_va

    power_difference_w = reported_power_w - active_power_w
    warnings: list[str] = []

    compare_tol = max(abs_tolerance_w, rel_tolerance * active_power_w)
    if abs(power_difference_w) > compare_tol:
        warnings.append(
            f"reported active_power_w ({reported_power_w:.3f} W) differs from "
            f"calculated active_power_w ({active_power_w:.3f} W) by "
            f"{power_difference_w:+.3f} W"
        )
    if reported_power_w > apparent_power_va + max(
        abs_tolerance_w, rel_tolerance * apparent_power_va
    ):
        warnings.append(
            f"reported active_power_w ({reported_power_w:.3f} W) exceeds "
            f"apparent_power_va ({apparent_power_va:.3f} VA)"
        )

    result_status: CalculationStatus = "warning" if warnings else "ok"

    return PowerCalculationResult(
        device_id=device_id,
        timestamp=timestamp,
        source=source,
        voltage_v=voltage_v,
        current_a=current_a,
        reported_active_power_w=reported_power_w,
        active_power_w=active_power_w,
        apparent_power_va=apparent_power_va,
        reactive_power_var=reactive_power_var,
        power_factor=derived_pf,
        frequency_hz=frequency_hz,
        power_difference_w=power_difference_w,
        status=result_status,
        warnings=tuple(warnings),
    )
