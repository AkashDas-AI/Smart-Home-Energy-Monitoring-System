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
from backend.calculations.cost_analysis import (
    BillingPeriodCostSummary,
    PeriodType,
    calculate_daily_cost,
    calculate_monthly_cost,
    calculate_period_cost,
    daily_bounds_utc,
    month_bounds_utc,
)
from backend.calculations.cost_calculator import (
    ApplianceCostResult,
    CostCalculationError,
    HouseholdCostSummary,
    calculate_appliance_cost,
    calculate_household_cost,
)
from backend.calculations.energy_analysis import (
    ApplianceEnergySummary,
    HouseholdEnergySummary,
    aggregate_energy_snapshot,
    summarize_energy_by_period,
    summarize_energy_results,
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
from backend.calculations.tariff import (
    FixedChargePeriod,
    TariffConfig,
    TariffError,
)

__all__ = [
    "ApplianceCostResult",
    "ApplianceEnergySummary",
    "BillingPeriodCostSummary",
    "CostCalculationError",
    "DEFAULT_ABS_TOLERANCE_W",
    "DEFAULT_MAX_INTEGRATION_GAP_S",
    "DEFAULT_REL_TOLERANCE",
    "EnergyBatchResult",
    "EnergyCalculationError",
    "EnergyCalculationProcessor",
    "EnergyCalculationResult",
    "EnergyCalculator",
    "FixedChargePeriod",
    "GOOD_PF_THRESHOLD",
    "HouseholdCostSummary",
    "HouseholdEnergySummary",
    "MODERATE_PF_THRESHOLD",
    "NEAR_UNITY_PF_THRESHOLD",
    "PeriodType",
    "PowerAnalysisResult",
    "PowerBatchResult",
    "PowerCalculationError",
    "PowerCalculationProcessor",
    "PowerCalculationResult",
    "PowerCalculationSink",
    "TariffConfig",
    "TariffError",
    "aggregate_energy_snapshot",
    "analyze_power",
    "calculate_appliance_cost",
    "calculate_daily_cost",
    "calculate_household_cost",
    "calculate_monthly_cost",
    "calculate_period_cost",
    "calculate_power",
    "classify_power_factor",
    "daily_bounds_utc",
    "month_bounds_utc",
    "summarize_energy_by_period",
    "summarize_energy_results",
]
