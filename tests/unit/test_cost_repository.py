"""Unit tests for SqliteCostRepository (temporary DBs only).

Author: Akash Das
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from backend.calculations import BillingPeriodCostSummary, TariffConfig
from backend.database import (
    SqliteCostRepository,
    compute_tariff_hash,
    initialize_database,
    managed_connection,
)

T0 = datetime(2026, 12, 27, 0, 0, 0, tzinfo=timezone.utc)
T1 = datetime(2026, 12, 28, 0, 0, 0, tzinfo=timezone.utc)


def test_tariff_snapshot_and_cost_summary_decimal_precision(tmp_path: Path) -> None:
    db = tmp_path / "c.db"
    initialize_database(db)
    tariff = TariffConfig(
        name="Test Flat",
        rate_per_kwh=Decimal("7.35"),
        fixed_charge=Decimal("12.50"),
    )
    summary = BillingPeriodCostSummary(
        period_type="daily",
        period_start=T0.isoformat().replace("+00:00", "Z"),
        period_end=T1.isoformat().replace("+00:00", "Z"),
        total_energy_kwh=Decimal("3.333"),
        total_energy_cost=Decimal("24.49755"),
        display_total_energy_cost=Decimal("24.50"),
        fixed_charge=Decimal("12.50"),
        estimated_total_cost=Decimal("36.99755"),
        display_estimated_total_cost=Decimal("37.00"),
        currency="INR",
        currency_symbol="₹",
        display_precision=2,
        device_count=2,
        appliance_costs=(),
        included_interval_count=10,
        skipped_interval_count=0,
        generated_at=T1.isoformat().replace("+00:00", "Z"),
    )

    with managed_connection(db) as conn:
        repo = SqliteCostRepository(conn)
        h1 = repo.save_tariff_snapshot(tariff)
        h2 = repo.save_tariff_snapshot(tariff)
        assert h1 == h2 == compute_tariff_hash(tariff)

        restored = repo.get_tariff_snapshot(h1)
        assert restored == tariff
        assert restored is not None
        assert restored.rate_per_kwh == Decimal("7.35")

        assert repo.save_cost_summary(summary, h1) is True
        assert repo.save_cost_summary(summary, h1) is False  # duplicate period/tariff

        rows = repo.get_cost_summaries(period_type="daily", start_utc=T0, end_utc=T1)
        assert len(rows) == 1
        assert rows[0]["total_energy_cost"] == Decimal("24.49755")
        assert rows[0]["estimated_total_cost"] == Decimal("36.99755")

        # Duplicate snapshot did not create extra rows
        snap_count = conn.execute("SELECT COUNT(*) FROM tariff_snapshots;").fetchone()[0]
        assert snap_count == 1

        # Invalid tariff type rejected
        import pytest
        from backend.database import RepositoryError

        with pytest.raises(RepositoryError):
            repo.save_tariff_snapshot("not-a-tariff")  # type: ignore[arg-type]

        # Unrelated CHECK constraint failure is NOT suppressed by ON CONFLICT(tariff_hash)
        import sqlite3
        from dataclasses import replace

        bad_tariff = object.__new__(TariffConfig)
        for field in (
            "name",
            "rate_per_kwh",
            "currency",
            "currency_symbol",
            "display_precision",
            "fixed_charge",
            "fixed_charge_period",
            "effective_from",
            "effective_until",
        ):
            object.__setattr__(bad_tariff, field, getattr(tariff, field))
        object.__setattr__(bad_tariff, "display_precision", 99)  # violates CHECK (<= 6)

        with pytest.raises(sqlite3.IntegrityError):
            repo.save_tariff_snapshot(bad_tariff)
