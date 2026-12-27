"""Alert foundation package (Phase 8 Task 2: enums, models, rule config).

No alert detection engine, lifecycle manager, dashboard UI, or persistence is
implemented in Task 2.

Author: Akash Das
"""

from backend.alerts.config import (
    DEFAULT_ALERT_RULES,
    AlertRule,
    validate_rule_set,
)
from backend.alerts.detection import (
    AlertDetectionEngine,
    DetectionOutcome,
    DetectionResult,
)
from backend.alerts.lifecycle import (
    DEFAULT_HISTORY_LIMIT,
    AlertLifecycleManager,
)
from backend.alerts.models import (
    ALLOWED_SOURCES,
    ALLOWED_UNITS_BY_CATEGORY,
    Alert,
    AlertCategory,
    AlertOperator,
    AlertScope,
    AlertSeverity,
    AlertStatus,
    AlertValidationError,
    format_utc_iso,
)

__all__ = [
    "ALLOWED_SOURCES",
    "ALLOWED_UNITS_BY_CATEGORY",
    "DEFAULT_ALERT_RULES",
    "DEFAULT_HISTORY_LIMIT",
    "Alert",
    "AlertCategory",
    "AlertDetectionEngine",
    "AlertLifecycleManager",
    "AlertOperator",
    "AlertRule",
    "AlertScope",
    "AlertSeverity",
    "AlertStatus",
    "AlertValidationError",
    "DetectionOutcome",
    "DetectionResult",
    "format_utc_iso",
    "validate_rule_set",
]
