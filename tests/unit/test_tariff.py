"""Unit tests for electricity tariff configuration and validity checks.

Author: Akash Das
"""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from backend.calculations import TariffConfig, TariffError


def test_valid_flat_tariff_defaults_and_decimal_precision() -> None:
    cfg = TariffConfig(rate_per_kwh=Decimal("7.35"))
    assert cfg.rate_per_kwh == Decimal("7.35")
    assert cfg.currency == "INR"
    assert cfg.currency_symbol == "₹"
    assert cfg.display_precision == 2
    assert cfg.fixed_charge == Decimal("0")
    assert cfg.fixed_charge_period == "billing_period"
    assert cfg.effective_from is None
    assert cfg.effective_until is None


def test_custom_currency_zero_rate_and_immutability() -> None:
    cfg = TariffConfig(
        rate_per_kwh="0",
        currency="USD",
        currency_symbol="$",
        display_precision=3,
        fixed_charge="12.50",
        fixed_charge_period="daily",
        name="Test Custom",
    )
    assert cfg.rate_per_kwh == Decimal("0")
    assert cfg.fixed_charge == Decimal("12.50")
    assert cfg.currency == "USD"
    assert cfg.currency_symbol == "$"
    assert cfg.display_precision == 3
    assert cfg.fixed_charge_period == "daily"

    with pytest.raises(FrozenInstanceError):
        cfg.rate_per_kwh = Decimal("5.00")  # type: ignore[misc]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rate_per_kwh": "-1.0"},
        {"rate_per_kwh": Decimal("NaN")},
        {"rate_per_kwh": Decimal("Infinity")},
        {"rate_per_kwh": float("inf")},
        {"rate_per_kwh": True},
        {"rate_per_kwh": "5.0", "fixed_charge": "-10"},
        {"rate_per_kwh": "5.0", "fixed_charge": Decimal("NaN")},
        {"rate_per_kwh": "5.0", "currency": "inr"},
        {"rate_per_kwh": "5.0", "currency": "IN"},
        {"rate_per_kwh": "5.0", "currency_symbol": "   "},
        {"rate_per_kwh": "5.0", "display_precision": -1},
        {"rate_per_kwh": "5.0", "display_precision": 7},
        {"rate_per_kwh": "5.0", "display_precision": True},
        {"rate_per_kwh": "5.0", "fixed_charge_period": "monthly"},
        {"rate_per_kwh": "5.0", "name": ""},
        {"rate_per_kwh": "5.0", "effective_from": datetime(2026, 1, 1)},
        {"rate_per_kwh": "5.0", "effective_until": datetime(2026, 12, 31)},
    ],
)
def test_invalid_tariff_config_raises(kwargs: dict) -> None:
    with pytest.raises(TariffError):
        TariffConfig(**kwargs)


def test_effective_date_ordering_and_half_open_boundaries() -> None:
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc)

    with pytest.raises(TariffError, match="precede"):
        TariffConfig(rate_per_kwh="6.50", effective_from=end, effective_until=start)

    cfg = TariffConfig(rate_per_kwh="6.50", effective_from=start, effective_until=end)
    assert cfg.is_effective_at(start - timedelta(seconds=1)) is False
    assert cfg.is_effective_at(start) is True  # inclusive start
    assert cfg.is_effective_at(end - timedelta(seconds=1)) is True
    assert cfg.is_effective_at(end) is False  # exclusive end

    with pytest.raises(TariffError):
        cfg.is_effective_at(datetime(2026, 1, 15))  # naive rejected


def test_from_mapping_conversion_and_missing_rate() -> None:
    cfg = TariffConfig.from_mapping(
        {
            "rate_per_kwh": "8.25",
            "fixed_charge": "50.00",
            "currency": "INR",
            "name": "Mapping Tariff",
        }
    )
    assert cfg.rate_per_kwh == Decimal("8.25")
    assert cfg.fixed_charge == Decimal("50.00")
    assert cfg.name == "Mapping Tariff"

    with pytest.raises(TariffError, match="rate_per_kwh"):
        TariffConfig.from_mapping({"currency": "INR"})
