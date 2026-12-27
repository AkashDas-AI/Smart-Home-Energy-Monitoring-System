"""Per-appliance, household, and time-based energy analysis.

Consumes existing ``EnergyCalculationResult`` objects, ``EnergyBatchResult``,
or ``EnergyCalculator.energy_snapshot()`` without recalculating energy or
mutating input data.

Note: Electricity billing/tariff estimation is intentionally excluded and
belongs to Phase 6.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Literal

from backend.calculations.energy_calculator import EnergyCalculationResult
from backend.calculations.energy_processor import EnergyBatchResult

SummaryPeriod = Literal["hourly", "daily"]


@dataclass(frozen=True)
class ApplianceEnergySummary:
    """Immutable energy summary for one tracked appliance."""

    device_id: str
    active_power_w: float
    accumulated_energy_kwh: float
    last_timestamp: str
    integrated_interval_count: int
    skipped_interval_count: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class HouseholdEnergySummary:
    """Immutable household-level energy summary across tracked appliances."""

    total_energy_kwh: float
    device_count: int
    appliance_summaries: tuple[ApplianceEnergySummary, ...]
    generated_at: str
    warnings: tuple[str, ...] = ()


def _require_non_negative_finite(value: float, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite numeric value")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{label} must be finite and non-negative")
    return num


def _parse_utc_ts(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("timestamp must be a non-empty ISO 8601 UTC string")
    text = value.strip()
    if not (text.endswith("Z") or text.endswith("+00:00")):
        raise ValueError("timestamp must be timezone-aware UTC ISO 8601")
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("timestamp must be timezone-aware UTC ISO 8601")
    return parsed.astimezone(timezone.utc)


def _extract_results(
    source: Iterable[EnergyCalculationResult] | EnergyBatchResult,
) -> list[EnergyCalculationResult]:
    if isinstance(source, EnergyBatchResult):
        return list(source.results)
    return list(source)


def aggregate_energy_snapshot(snapshot: Mapping[str, float]) -> float:
    """Sum accumulated energy (kWh) from a device->kWh snapshot without double-counting."""
    total = 0.0
    for device_id, energy_kwh in snapshot.items():
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError("device_id in snapshot must be a non-empty string")
        total += _require_non_negative_finite(energy_kwh, f"energy_kwh[{device_id}]")
    return total


def summarize_energy_results(
    source: Iterable[EnergyCalculationResult] | EnergyBatchResult,
    *,
    snapshot: Mapping[str, float] | None = None,
    generated_at: str | None = None,
) -> HouseholdEnergySummary:
    """Build per-appliance and household summaries from energy calculation results.

    - Uses the latest accumulated energy per unique ``device_id`` (or ``snapshot``
      when provided) so repeated results never double-count energy.
    - Counts only ``status == "integrated"`` in ``integrated_interval_count`` and
      only ``status == "skipped"`` in ``skipped_interval_count``.
    """
    items = _extract_results(source)
    gen_ts = (
        generated_at
        if generated_at is not None
        else datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    )

    per_device: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, EnergyCalculationResult):
            raise TypeError("items must be EnergyCalculationResult instances")
        _require_non_negative_finite(item.accumulated_energy_kwh, "accumulated_energy_kwh")
        _require_non_negative_finite(item.delta_energy_kwh, "delta_energy_kwh")
        ts = _parse_utc_ts(item.timestamp)

        entry = per_device.get(item.device_id)
        if entry is None:
            entry = {
                "active_power_w": item.active_power_w,
                "accumulated_energy_kwh": item.accumulated_energy_kwh,
                "last_timestamp": item.timestamp,
                "last_dt": ts,
                "integrated": 0,
                "skipped": 0,
                "warnings": [],
            }
            per_device[item.device_id] = entry
        elif ts >= entry["last_dt"]:
            entry["active_power_w"] = item.active_power_w
            entry["accumulated_energy_kwh"] = max(
                entry["accumulated_energy_kwh"],
                item.accumulated_energy_kwh,
            )
            entry["last_timestamp"] = item.timestamp
            entry["last_dt"] = ts

        if item.status == "integrated":
            entry["integrated"] += 1
        elif item.status == "skipped":
            entry["skipped"] += 1

        entry["warnings"].extend(item.warnings)

    summaries: list[ApplianceEnergySummary] = []
    household_warnings: list[str] = []

    for device_id in sorted(per_device.keys()):
        entry = per_device[device_id]
        warnings = list(entry["warnings"])
        if entry["skipped"] > 0:
            warnings.append(
                f"Incomplete coverage: {entry['skipped']} skipped interval(s)."
            )
            household_warnings.append(
                f"Device {device_id} has {entry['skipped']} skipped interval(s)."
            )

        energy_val = (
            _require_non_negative_finite(snapshot[device_id], f"snapshot[{device_id}]")
            if snapshot is not None and device_id in snapshot
            else entry["accumulated_energy_kwh"]
        )
        summaries.append(
            ApplianceEnergySummary(
                device_id=device_id,
                active_power_w=entry["active_power_w"],
                accumulated_energy_kwh=energy_val,
                last_timestamp=entry["last_timestamp"],
                integrated_interval_count=entry["integrated"],
                skipped_interval_count=entry["skipped"],
                warnings=tuple(warnings),
            )
        )

    if snapshot is not None:
        total_energy = aggregate_energy_snapshot(snapshot)
        device_count = max(len(summaries), len(snapshot))
    else:
        total_energy = sum(s.accumulated_energy_kwh for s in summaries)
        device_count = len(summaries)

    return HouseholdEnergySummary(
        total_energy_kwh=total_energy,
        device_count=device_count,
        appliance_summaries=tuple(summaries),
        generated_at=gen_ts,
        warnings=tuple(household_warnings),
    )


def summarize_energy_by_period(
    source: Iterable[EnergyCalculationResult] | EnergyBatchResult,
    *,
    period: SummaryPeriod = "hourly",
) -> dict[str, float]:
    """Group incremental ``delta_energy_kwh`` of integrated results into UTC buckets.

    - ``"hourly"`` -> ``YYYY-MM-DDTHH:00:00Z``
    - ``"daily"``  -> ``YYYY-MM-DD``

    Only ``status == "integrated"`` entries are summed. ``initialized`` and
    ``skipped`` results do not contribute energy, and missing buckets are omitted.
    Note: An interval spanning a boundary is attributed to its closing timestamp.
    """
    if period not in ("hourly", "daily"):
        raise ValueError("period must be 'hourly' or 'daily'")

    buckets: dict[str, float] = {}
    for item in _extract_results(source):
        if not isinstance(item, EnergyCalculationResult):
            raise TypeError("items must be EnergyCalculationResult instances")
        delta = _require_non_negative_finite(item.delta_energy_kwh, "delta_energy_kwh")
        if item.status != "integrated":
            continue
        ts = _parse_utc_ts(item.timestamp)
        key = (
            ts.strftime("%Y-%m-%dT%H:00:00Z")
            if period == "hourly"
            else ts.strftime("%Y-%m-%d")
        )
        buckets[key] = buckets.get(key, 0.0) + delta

    return dict(sorted(buckets.items()))
