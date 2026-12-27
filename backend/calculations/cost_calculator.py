"""Electricity cost calculation engine using ``decimal.Decimal``.

Consumes validated Phase 5 energy outputs (``ApplianceEnergySummary``,
``EnergyCalculationResult``, or ``HouseholdEnergySummary``) and a Phase 6
``TariffConfig``. Uses full ``Decimal`` precision internally and applies
``ROUND_HALF_UP`` only when producing ``display_*`` monetary values.

Does not maintain a second energy accumulator or implement billing-cycle
history (deferred to Task 4 / Phase 9).

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from backend.calculations.energy_analysis import (
    ApplianceEnergySummary,
    HouseholdEnergySummary,
)
from backend.calculations.energy_calculator import EnergyCalculationResult
from backend.calculations.tariff import TariffConfig, TariffError

EnergyInput = ApplianceEnergySummary | EnergyCalculationResult


class CostCalculationError(ValueError):
    """Raised when energy inputs or tariff validity prevent cost calculation."""


def _to_non_negative_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise CostCalculationError(f"{field_name} must not be a boolean")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, (int, float, str)):
        try:
            dec = Decimal(str(value))
        except InvalidOperation as exc:
            raise CostCalculationError(f"{field_name} is not a valid decimal: {value!r}") from exc
    else:
        raise CostCalculationError(f"{field_name} must be a numeric value")

    if not dec.is_finite():
        raise CostCalculationError(f"{field_name} must be finite (not NaN or Infinity)")
    if dec < Decimal("0"):
        raise CostCalculationError(f"{field_name} must be non-negative")
    return dec


def _round_money(amount: Decimal, precision: int) -> Decimal:
    quantum = Decimal("1") if precision == 0 else Decimal("1").scaleb(-precision)
    return amount.quantize(quantum, rounding=ROUND_HALF_UP)


def _parse_utc_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise CostCalculationError("timestamp must be a non-empty ISO 8601 UTC string")
    text = value.strip()
    if not (text.endswith("Z") or text.endswith("+00:00")):
        raise CostCalculationError("timestamp must be timezone-aware UTC ISO 8601")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CostCalculationError(f"invalid timestamp format: {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise CostCalculationError("timestamp must be timezone-aware UTC ISO 8601")
    return parsed.astimezone(timezone.utc)


def _validate_tariff(tariff: Any) -> TariffConfig:
    if not isinstance(tariff, TariffConfig):
        raise CostCalculationError("tariff must be a TariffConfig instance")
    return tariff


@dataclass(frozen=True)
class ApplianceCostResult:
    """Immutable electricity energy cost estimate for one appliance."""

    device_id: str
    consumed_energy_kwh: Decimal
    rate_per_kwh: Decimal
    energy_cost: Decimal
    display_energy_cost: Decimal
    currency: str
    currency_symbol: str
    display_precision: int
    timestamp: str | None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class HouseholdCostSummary:
    """Immutable household electricity cost estimate."""

    appliance_results: tuple[ApplianceCostResult, ...]
    total_energy_kwh: Decimal
    total_energy_cost: Decimal
    display_total_energy_cost: Decimal
    fixed_charge: Decimal
    estimated_total_cost: Decimal
    display_estimated_total_cost: Decimal
    currency: str
    currency_symbol: str
    display_precision: int
    device_count: int
    warnings: tuple[str, ...] = ()


def calculate_appliance_cost(
    energy_input: EnergyInput,
    tariff: TariffConfig,
) -> ApplianceCostResult:
    """Calculate the energy charge for one appliance from accumulated kWh."""
    cfg = _validate_tariff(tariff)

    if isinstance(energy_input, ApplianceEnergySummary):
        device_id = energy_input.device_id
        timestamp_str = energy_input.last_timestamp
        energy_raw = energy_input.accumulated_energy_kwh
        warnings = energy_input.warnings
    elif isinstance(energy_input, EnergyCalculationResult):
        device_id = energy_input.device_id
        timestamp_str = energy_input.timestamp
        energy_raw = energy_input.accumulated_energy_kwh
        warnings = energy_input.warnings
    else:
        raise CostCalculationError(
            "energy_input must be an ApplianceEnergySummary or EnergyCalculationResult"
        )

    if not isinstance(device_id, str) or not device_id.strip():
        raise CostCalculationError("device_id must be a non-empty string")

    consumed_kwh = _to_non_negative_decimal(energy_raw, "consumed_energy_kwh")

    if timestamp_str is not None:
        ts_utc = _parse_utc_timestamp(timestamp_str)
        try:
            effective = cfg.is_effective_at(ts_utc)
        except TariffError as exc:
            raise CostCalculationError(str(exc)) from exc
        if not effective:
            raise CostCalculationError(
                f"tariff '{cfg.name}' is not effective at {timestamp_str}"
            )

    energy_cost = consumed_kwh * cfg.rate_per_kwh
    display_cost = _round_money(energy_cost, cfg.display_precision)

    return ApplianceCostResult(
        device_id=device_id,
        consumed_energy_kwh=consumed_kwh,
        rate_per_kwh=cfg.rate_per_kwh,
        energy_cost=energy_cost,
        display_energy_cost=display_cost,
        currency=cfg.currency,
        currency_symbol=cfg.currency_symbol,
        display_precision=cfg.display_precision,
        timestamp=timestamp_str,
        warnings=warnings,
    )


def calculate_household_cost(
    appliance_inputs: Iterable[EnergyInput] | HouseholdEnergySummary,
    tariff: TariffConfig,
    *,
    billing_days: int = 1,
) -> HouseholdCostSummary:
    """Calculate household energy charge, fixed charge, and estimated total cost.

    Rejects duplicate ``device_id`` entries rather than double-counting energy.
    Applies ``tariff.fixed_charge`` once at the household level:
    - ``"billing_period"``: ``tariff.fixed_charge``
    - ``"daily"``: ``tariff.fixed_charge * Decimal(billing_days)``
    """
    cfg = _validate_tariff(tariff)
    if isinstance(billing_days, bool) or not isinstance(billing_days, int) or billing_days < 1:
        raise CostCalculationError("billing_days must be an integer >= 1")

    if isinstance(appliance_inputs, HouseholdEnergySummary):
        items: list[EnergyInput] = list(appliance_inputs.appliance_summaries)
        household_warnings: list[str] = list(appliance_inputs.warnings)
    else:
        items = list(appliance_inputs)
        household_warnings = []

    seen_ids: set[str] = set()
    appliance_results: list[ApplianceCostResult] = []
    total_kwh = Decimal("0")
    total_energy_cost = Decimal("0")

    for item in items:
        res = calculate_appliance_cost(item, cfg)
        if res.device_id in seen_ids:
            raise CostCalculationError(
                f"duplicate device_id in household cost calculation: {res.device_id}"
            )
        seen_ids.add(res.device_id)
        appliance_results.append(res)
        total_kwh += res.consumed_energy_kwh
        total_energy_cost += res.energy_cost

    if cfg.fixed_charge_period == "daily":
        applicable_fixed = cfg.fixed_charge * Decimal(billing_days)
    else:
        applicable_fixed = cfg.fixed_charge

    estimated_total = total_energy_cost + applicable_fixed

    return HouseholdCostSummary(
        appliance_results=tuple(appliance_results),
        total_energy_kwh=total_kwh,
        total_energy_cost=total_energy_cost,
        display_total_energy_cost=_round_money(total_energy_cost, cfg.display_precision),
        fixed_charge=applicable_fixed,
        estimated_total_cost=estimated_total,
        display_estimated_total_cost=_round_money(estimated_total, cfg.display_precision),
        currency=cfg.currency,
        currency_symbol=cfg.currency_symbol,
        display_precision=cfg.display_precision,
        device_count=len(appliance_results),
        warnings=tuple(household_warnings),
    )
