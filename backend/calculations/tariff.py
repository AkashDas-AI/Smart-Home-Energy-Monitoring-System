"""Validated electricity tariff configuration for Phase 6 cost estimation.

Uses ``decimal.Decimal`` for monetary and tariff values to avoid binary
floating-point rounding drift. Does not implement cost calculation or read
environment files implicitly.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Literal

FixedChargePeriod = Literal["billing_period", "daily"]

_CURRENCY_CODE_RE = re.compile(r"^[A-Z]{3}$")
_ALLOWED_FIXED_CHARGE_PERIODS: tuple[str, ...] = ("billing_period", "daily")
_MAX_DISPLAY_PRECISION = 6


class TariffError(ValueError):
    """Raised when electricity tariff configuration or timestamps are invalid."""


def _to_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise TariffError(f"{field_name} must not be a boolean")
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise TariffError(f"{field_name} must not be empty")
        try:
            dec = Decimal(text)
        except InvalidOperation as exc:
            raise TariffError(f"{field_name} is not a valid decimal: {value!r}") from exc
    elif isinstance(value, float):
        try:
            dec = Decimal(str(value))
        except InvalidOperation as exc:
            raise TariffError(f"{field_name} is not a valid decimal: {value!r}") from exc
    else:
        raise TariffError(
            f"{field_name} must be a Decimal, int, float, or numeric string"
        )

    if not dec.is_finite():
        raise TariffError(f"{field_name} must be finite (not NaN or Infinity)")
    return dec


def _normalize_utc_datetime(value: Any, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TariffError(f"{field_name} must be a timezone-aware datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise TariffError(f"{field_name} must be timezone-aware (naive datetime rejected)")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class TariffConfig:
    """Immutable, validated flat per-kWh electricity tariff configuration.

    Effective window semantics:
        Half-open interval ``[effective_from, effective_until)``:
        - ``effective_from`` is **inclusive** (``ts >= effective_from``).
        - ``effective_until`` is **exclusive** (``ts < effective_until``).
        This allows adjacent tariffs to hand off cleanly without overlapping.
    """

    rate_per_kwh: Decimal
    currency: str = "INR"
    currency_symbol: str = "₹"
    display_precision: int = 2
    fixed_charge: Decimal = Decimal("0")
    fixed_charge_period: FixedChargePeriod = "billing_period"
    name: str = "Flat Tariff"
    effective_from: datetime | None = None
    effective_until: datetime | None = None

    def __post_init__(self) -> None:
        rate = _to_decimal(self.rate_per_kwh, "rate_per_kwh")
        if rate < Decimal("0"):
            raise TariffError("rate_per_kwh must be non-negative")
        object.__setattr__(self, "rate_per_kwh", rate)

        fixed = _to_decimal(self.fixed_charge, "fixed_charge")
        if fixed < Decimal("0"):
            raise TariffError("fixed_charge must be non-negative")
        object.__setattr__(self, "fixed_charge", fixed)

        if not isinstance(self.currency, str) or not _CURRENCY_CODE_RE.match(self.currency):
            raise TariffError(
                "currency must be a 3-letter uppercase ISO 4217 code (e.g., 'INR', 'USD')"
            )

        if not isinstance(self.currency_symbol, str) or not self.currency_symbol.strip():
            raise TariffError("currency_symbol must be a non-empty string")

        if (
            isinstance(self.display_precision, bool)
            or not isinstance(self.display_precision, int)
            or not (0 <= self.display_precision <= _MAX_DISPLAY_PRECISION)
        ):
            raise TariffError(
                f"display_precision must be an integer between 0 and {_MAX_DISPLAY_PRECISION}"
            )

        if self.fixed_charge_period not in _ALLOWED_FIXED_CHARGE_PERIODS:
            raise TariffError(
                f"fixed_charge_period must be one of {_ALLOWED_FIXED_CHARGE_PERIODS}"
            )

        if not isinstance(self.name, str) or not self.name.strip():
            raise TariffError("name must be a non-empty string")

        start_utc: datetime | None = None
        end_utc: datetime | None = None
        if self.effective_from is not None:
            start_utc = _normalize_utc_datetime(self.effective_from, "effective_from")
            object.__setattr__(self, "effective_from", start_utc)
        if self.effective_until is not None:
            end_utc = _normalize_utc_datetime(self.effective_until, "effective_until")
            object.__setattr__(self, "effective_until", end_utc)

        if start_utc is not None and end_utc is not None and end_utc < start_utc:
            raise TariffError("effective_until must not precede effective_from")

    def is_effective_at(self, timestamp: datetime) -> bool:
        """Return True if this tariff applies at ``timestamp`` (UTC-normalized)."""
        ts_utc = _normalize_utc_datetime(timestamp, "timestamp")
        if self.effective_from is not None and ts_utc < self.effective_from:
            return False
        if self.effective_until is not None and ts_utc >= self.effective_until:
            return False
        return True

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> "TariffConfig":
        """Build a ``TariffConfig`` from an explicit configuration mapping."""
        if not isinstance(data, Mapping):
            raise TariffError("tariff configuration must be a mapping")
        if "rate_per_kwh" not in data:
            raise TariffError("missing required tariff field: rate_per_kwh")

        kwargs: dict[str, Any] = {"rate_per_kwh": data["rate_per_kwh"]}
        for field_name in (
            "currency",
            "currency_symbol",
            "display_precision",
            "fixed_charge",
            "fixed_charge_period",
            "name",
            "effective_from",
            "effective_until",
        ):
            if field_name in data:
                kwargs[field_name] = data[field_name]
        return cls(**kwargs)
