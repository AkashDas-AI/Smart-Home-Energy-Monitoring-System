"""Unit tests for SqliteMeasurementRepository (temporary DBs only).

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
import math
from pathlib import Path

import pytest

from backend.database import (
    RepositoryError,
    SqliteMeasurementRepository,
    initialize_database,
    managed_connection,
)

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _meas(device_id: str, offset_s: int, power_w: float = 100.0) -> dict:
    return {
        "device_id": device_id,
        "timestamp": (T0 + timedelta(seconds=offset_s)).isoformat().replace("+00:00", "Z"),
        "voltage_v": 230.0,
        "current_a": power_w / 230.0,
        "active_power_w": power_w,
        "energy_kwh": 0.01,
        "power_factor": 1.0,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": "simulation",
    }


def test_measurement_crud_range_recent_and_duplicates(tmp_path: Path) -> None:
    db = tmp_path / "m.db"
    initialize_database(db)
    with managed_connection(db) as conn:
        repo = SqliteMeasurementRepository(conn)
        assert repo.insert_measurement(_meas("dev-a", 0, 100.0)) is True
        assert repo.insert_measurement(_meas("dev-a", 0, 100.0)) is False  # duplicate
        assert repo.insert_measurement(_meas("dev-a", 10, 200.0)) is True
        assert repo.insert_measurement(_meas("dev-a", 20, 300.0)) is True

        one = repo.get_measurement("dev-a", T0, "simulation")
        assert one is not None
        assert one["active_power_w"] == pytest.approx(100.0)
        assert one["timestamp"] == "2026-12-27T12:00:00Z"

        ranged = repo.get_measurements(device_id="dev-a", start_utc=T0, end_utc=T0 + timedelta(seconds=15))
        assert [r["active_power_w"] for r in ranged] == [100.0, 200.0]

        recent = repo.get_recent_measurements(device_id="dev-a", limit=2)
        assert [r["active_power_w"] for r in recent] == [300.0, 200.0]


def test_measurement_validation_and_fk_not_swallowed(tmp_path: Path) -> None:
    db = tmp_path / "m_err.db"
    initialize_database(db)
    with managed_connection(db) as conn:
        repo = SqliteMeasurementRepository(conn)
        with pytest.raises(RepositoryError):
            repo.insert_measurement({"device_id": "dev-a"})

        bad = _meas("dev-a", 0)
        bad["voltage_v"] = math.nan
        with pytest.raises(RepositoryError):
            repo.insert_measurement(bad)

        # FK failure when auto_register_device=False must raise RepositoryError (not return False!)
        with pytest.raises(RepositoryError, match="constraint"):
            repo.insert_measurement(_meas("unregistered", 0), auto_register_device=False)
