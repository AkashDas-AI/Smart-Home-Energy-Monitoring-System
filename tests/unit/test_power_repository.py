"""Unit tests for SqlitePowerRepository and multi-repo rollback (temporary DBs only).

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from backend.calculations import PowerCalculationResult
from backend.database import (
    RepositoryError,
    SqliteMeasurementRepository,
    SqlitePowerRepository,
    initialize_database,
    managed_connection,
)

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _power(device_id: str, offset_s: int, watts: float = 230.0) -> PowerCalculationResult:
    return PowerCalculationResult(
        device_id=device_id,
        timestamp=(T0 + timedelta(seconds=offset_s)).isoformat().replace("+00:00", "Z"),
        source="simulation",
        voltage_v=230.0,
        current_a=watts / 230.0,
        reported_active_power_w=watts,
        active_power_w=watts,
        apparent_power_va=watts,
        reactive_power_var=0.0,
        power_factor=1.0,
        frequency_hz=50.0,
        power_difference_w=0.0,
        status="ok",
    )


def test_power_crud_latest_range_and_duplicates(tmp_path: Path) -> None:
    db = tmp_path / "p.db"
    initialize_database(db)
    with managed_connection(db) as conn:
        repo = SqlitePowerRepository(conn)
        assert repo.insert_power_result(_power("dev-a", 0, 100.0)) is True
        assert repo.insert_power_result(_power("dev-a", 0, 100.0)) is False  # duplicate
        assert repo.insert_power_result(_power("dev-a", 10, 250.0)) is True

        latest = repo.get_latest_power_result("dev-a")
        assert latest is not None and latest.active_power_w == pytest.approx(250.0)

        ranged = repo.get_power_results(device_id="dev-a", start_utc=T0, end_utc=T0 + timedelta(seconds=5))
        assert len(ranged) == 1
        assert ranged[0].active_power_w == pytest.approx(100.0)

        with pytest.raises(RepositoryError):
            repo.insert_power_result("not-a-result")  # type: ignore[arg-type]


def test_multi_repo_transaction_rollback(tmp_path: Path) -> None:
    db = tmp_path / "tx.db"
    initialize_database(db)
    with managed_connection(db) as conn:
        m_repo = SqliteMeasurementRepository(conn)
        p_repo = SqlitePowerRepository(conn)
        meas = {
            "device_id": "dev-a",
            "timestamp": T0.isoformat().replace("+00:00", "Z"),
            "voltage_v": 230.0,
            "current_a": 1.0,
            "active_power_w": 230.0,
            "energy_kwh": 0.01,
            "power_factor": 1.0,
            "frequency_hz": 50.0,
            "appliance_status": "ON",
            "source": "simulation",
        }
        conn.execute("BEGIN;")
        m_repo.insert_measurement(meas)
        conn.execute("ROLLBACK;")
        assert m_repo.get_measurements() == ()
        assert p_repo.get_power_results() == ()
