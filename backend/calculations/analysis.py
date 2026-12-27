"""Power factor classification and electrical parameter analysis.

Consumes ``PowerCalculationResult`` objects without recalculating P, S, or Q
or mutating input results/measurements.

NOTE: Power factor thresholds in this module are project-defined indicative
categories for educational monitoring and do NOT represent formal regulatory
limits or prove appliance faults.

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Literal

from backend.calculations.power_calculator import PowerCalculationResult

PowerFactorCategory = Literal["no_load", "near_unity", "good", "moderate", "low"]
AnalysisStatus = Literal["ok", "warning"]

NEAR_UNITY_PF_THRESHOLD = 0.95
GOOD_PF_THRESHOLD = 0.85
MODERATE_PF_THRESHOLD = 0.70


def classify_power_factor(
    power_factor: float,
    *,
    apparent_power_va: float | None = None,
) -> PowerFactorCategory:
    """Classify a finite power factor value into an indicative project category.

    Thresholds (indicative only, not regulatory standards):
        - ``near_unity``: ``PF >= 0.95``
        - ``good``: ``0.85 <= PF < 0.95``
        - ``moderate``: ``0.70 <= PF < 0.85``
        - ``low``: ``PF < 0.70``
        - ``no_load``: returned when ``apparent_power_va == 0.0``
    """
    if isinstance(power_factor, bool) or not isinstance(power_factor, (int, float)):
        raise ValueError("power_factor must be a finite numeric value")
    pf = float(power_factor)
    if not math.isfinite(pf) or not (0.0 <= pf <= 1.0):
        raise ValueError("power_factor must be finite and between 0.0 and 1.0")

    if apparent_power_va is not None:
        if isinstance(apparent_power_va, bool) or not isinstance(
            apparent_power_va, (int, float)
        ):
            raise ValueError("apparent_power_va must be a finite numeric value")
        s_val = float(apparent_power_va)
        if not math.isfinite(s_val) or s_val < 0.0:
            raise ValueError("apparent_power_va must be finite and non-negative")
        if s_val == 0.0:
            return "no_load"

    if pf >= NEAR_UNITY_PF_THRESHOLD:
        return "near_unity"
    if pf >= GOOD_PF_THRESHOLD:
        return "good"
    if pf >= MODERATE_PF_THRESHOLD:
        return "moderate"
    return "low"


@dataclass(frozen=True)
class PowerAnalysisResult:
    """Immutable analysis summary derived from a ``PowerCalculationResult``."""

    device_id: str
    timestamp: str
    source: str
    active_power_w: float
    apparent_power_va: float
    reactive_power_var: float | None
    power_factor: float
    power_factor_classification: PowerFactorCategory
    status: AnalysisStatus
    observations: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


def analyze_power(result: PowerCalculationResult) -> PowerAnalysisResult:
    """Analyze calculated power parameters without recalculating P, S, or Q."""
    if not isinstance(result, PowerCalculationResult):
        raise TypeError("result must be a PowerCalculationResult instance")

    category = classify_power_factor(
        result.power_factor,
        apparent_power_va=result.apparent_power_va,
    )
    observations: list[str] = []
    warnings: list[str] = list(result.warnings)

    if category == "no_load":
        observations.append(
            "Zero apparent power (no load / OFF condition); power factor is not penalized."
        )
    elif category == "near_unity":
        observations.append(
            f"Near-unity power factor ({result.power_factor:.3f}); predominantly resistive load behavior."
        )
    elif category == "moderate":
        observations.append(
            f"Moderate power factor ({result.power_factor:.3f}); typical of inductive/reactive loads."
        )
    elif category == "low":
        warnings.append(
            f"Low indicative power factor ({result.power_factor:.3f} < {MODERATE_PF_THRESHOLD:.2f}); "
            "does not by itself confirm an appliance fault."
        )

    if result.reactive_power_var is None:
        warnings.append(
            "Reactive power magnitude is unavailable for this reading."
        )

    status: AnalysisStatus = "warning" if warnings else "ok"

    return PowerAnalysisResult(
        device_id=result.device_id,
        timestamp=result.timestamp,
        source=result.source,
        active_power_w=result.active_power_w,
        apparent_power_va=result.apparent_power_va,
        reactive_power_var=result.reactive_power_var,
        power_factor=result.power_factor,
        power_factor_classification=category,
        status=status,
        observations=tuple(observations),
        warnings=tuple(warnings),
    )
