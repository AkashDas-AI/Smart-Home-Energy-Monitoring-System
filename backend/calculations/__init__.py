"""Electrical calculation modules for the Smart Home Energy Monitoring System.

Phase 4 implements instantaneous AC power calculations only (active, apparent,
reactive magnitude, and power factor). Energy accumulation (Phase 5) and
electricity billing (Phase 6) are deferred to their respective roadmap phases.

Author: Akash Das
"""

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
    "DEFAULT_REL_TOLERANCE",
    "PowerBatchResult",
    "PowerCalculationError",
    "PowerCalculationProcessor",
    "PowerCalculationResult",
    "PowerCalculationSink",
    "calculate_power",
]
