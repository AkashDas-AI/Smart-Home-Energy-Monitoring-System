"""Unit tests for SqliteEnergyRepository (temporary DBs only).

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from backend.calculations import EnergyCalculationResult
from backend.database import (
    SqliteEnergyRepository,
    initialize_database,
    managed_connection,
)

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _energy(
    device_id: str,
    offset_s: int,
    *,
    status: str = "integrated",
    elapsed_s: float | None = 10.0,
    delta_kwh: float = 0.125,
    acc_kwh: float = 0.125,
) -> EnergyCalculationResult:
    return EnergyCalculationResult(
        device_id=device_id,
        timestamp=(T0 + timedelta(seconds=offset_s)).isoformat().replace("+00:00", "Z"),
        source="simulation",
        active_power_w=100.0,
        previous_active_power_w=100.0 if status == "integrated" else None,
        elapsed_seconds=elapsed_s if status == "integrated" else None,
        delta_energy_kwh=delta_kwh if status == "integrated" else 0.0,
        accumulated_energy_kwh=acc_kwh,
        status=status,  # type: ignore[arg-type]
    )


def test_energy_partial_uniqueness_totals_and_latest_state(tmp_path: Path) -> None:
    db = tmp_path / "e.db"
    initialize_database(db)
    with managed_connection(db) as conn:
        repo = SqliteEnergyRepository(conn)

        # Distinct initialized & skipped results accepted; exact replays return False
        assert repo.insert_energy_result(_energy("dev-a", 0, status="initialized", acc_kwh=0.0)) is True
        assert repo.insert_energy_result(_energy("dev-a", 0, status="initialized", acc_kwh=0.0)) is False
        assert repo.insert_energy_result(_energy("dev-a", 5, status="initialized", acc_kwh=0.0)) is True
        assert repo.insert_energy_result(_energy("dev-a", 10, status="skipped", acc_kwh=0.0)) is True
        assert repo.insert_energy_result(_energy("dev-a", 10, status="skipped", acc_kwh=0.0)) is False
        assert repo.insert_energy_result(_energy("dev-a", 15, status="skipped", acc_kwh=0.0)) is True

        # Adjacent integrated intervals sharing endpoint accepted; exact replay returns False
        assert repo.insert_energy_result(_energy("dev-a", 25, elapsed_s=10.0, delta_kwh=0.125, acc_kwh=0.125)) is True
        assert repo.insert_energy_result(_energy("dev-a", 25, elapsed_s=10.0, delta_kwh=0.125, acc_kwh=0.125)) is False
        assert repo.insert_energy_result(_energy("dev-a", 35, elapsed_s=10.0, delta_kwh=0.250, acc_kwh=0.375)) is True

        # Integrated-only query & total exclude initialized/skipped
        only_int = repo.get_energy_results(device_id="dev-a", integrated_only=True)
        assert len(only_int) == 2
        assert repo.get_total_integrated_energy_kwh(device_id="dev-a") == pytest.approx(0.375)

        latest = repo.get_latest_energy_result("dev-a")
        assert latest is not None
        assert latest.accumulated_energy_kwh == pytest.approx(0.375)
