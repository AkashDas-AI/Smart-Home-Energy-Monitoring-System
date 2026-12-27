"""Electrical calculation modules for the Smart Home Energy Monitoring System.

Phase 4 implements instantaneous AC power calculations only (active, apparent,
reactive magnitude, and power factor). Energy accumulation (Phase 5) and
electricity billing (Phase 6) are deferred to their respective roadmap phases.

Author: Akash Das
"""

from backend.calculations.analysis import (
    GOOD_PF_THRESHOLD,
    MODERATE_PF_THRESHOLD,
    NEAR_UNITY_PF_THRESHOLD,
    PowerAnalysisResult,
    analyze_power,
    classify_power_factor,
)
from backend.calculations.energy_calculator import (
    DEFAULT_MAX_INTEGRATION_GAP_S,
    EnergyCalculationError,
    EnergyCalculationResult,
    EnergyCalculator,
)
from backend.calculations.energy_processor import (
    EnergyBatchResult,
    EnergyCalculationProcessor,
)
from backend.calculations.power_calculator import (
    DEFAULT_ABS_TOLERANCE_W,
    DEFAULT_REL_TOLERANCE,
    PowerCalculationError,
    PowerCalculationResult,
    calculate_power,
)
from backend.calculations.processor import (
    PowerBatchResult,
    PowerCalculationProcessor,
    PowerCalculationSink,
)

__all__ = [
    "DEFAULT_ABS_TOLERANCE_W",
    "DEFAULT_MAX_INTEGRATION_GAP_S",
    "DEFAULT_REL_TOLERANCE",
    "EnergyBatchResult",
    "EnergyCalculationError",
    "EnergyCalculationProcessor",
    "EnergyCalculationResult",
    "EnergyCalculator",
    "GOOD_PF_THRESHOLD",
    "MODERATE_PF_THRESHOLD",
    "NEAR_UNITY_PF_THRESHOLD",
    "PowerAnalysisResult",
    "PowerBatchResult",
    "PowerCalculationError",
    "PowerCalculationProcessor",
    "PowerCalculationResult",
    "PowerCalculationSink",
    "analyze_power",
    "calculate_power",
    "classify_power_factor",
]
