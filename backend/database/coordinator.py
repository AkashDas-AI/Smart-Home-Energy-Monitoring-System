"""Transactional SQLite persistence coordinator for measurements, power & energy.

Phase 9 Task 4 scope:
    - Persists validated sensor measurements, ``PowerCalculationResult`` objects,
      and ``EnergyCalculationResult`` objects inside ONE atomic transaction per
      collection cycle.
    - Restores ``EnergyCalculator`` per-device state strictly from persisted
      ``status = 'integrated'`` rows (never ``initialized`` or ``skipped``).
    - Isolates database failures so live collection, calculations, alerts, and
      dashboard updates continue unaffected.
    - Does **not** persist costs or alerts (deferred to Task 5).

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Any, Literal

from backend.calculations.energy_calculator import EnergyCalculator, EnergyCalculationResult
from backend.calculations.power_calculator import PowerCalculationResult
from backend.database.database import managed_connection, resolve_database_path
from backend.database.repositories.energy_repository import SqliteEnergyRepository
from backend.database.repositories.measurement_repository import SqliteMeasurementRepository
from backend.database.repositories.power_repository import SqlitePowerRepository
from backend.database.schema import initialize_database

PersistenceStatus = Literal["idle", "ok", "failed"]


@dataclass(frozen=True)
class PersistenceCycleResult:
    """Summary returned after attempting to persist one monitoring cycle."""

    status: Literal["ok", "failed"]
    measurements_inserted: int = 0
    power_inserted: int = 0
    energy_inserted: int = 0
    error: str | None = None


class PersistenceCoordinator:
    """Coordinates atomic cycle persistence and energy restart recovery."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        project_root: Path | None = None,
        auto_initialize: bool = True,
    ) -> None:
        self._db_path = resolve_database_path(db_path, project_root=project_root)
        self._project_root = project_root
        self._logger = logging.getLogger(__name__)
        self._last_error: str | None = None
        self._last_status: PersistenceStatus = "idle"
        self._persisted_cycles = 0

        if auto_initialize:
            initialize_database(self._db_path, project_root=project_root)

    @property
    def db_path(self) -> Path:
        """Resolved SQLite database path."""
        return self._db_path

    @property
    def last_error(self) -> str | None:
        """Most recent persistence or restoration error message, or ``None``."""
        return self._last_error

    @property
    def last_status(self) -> PersistenceStatus:
        """Most recent persistence health state (``'idle'``, ``'ok'``, ``'failed'``)."""
        return self._last_status

    @property
    def persisted_cycles(self) -> int:
        """Number of cycles successfully committed to SQLite."""
        return self._persisted_cycles

    def persist_cycle(
        self,
        *,
        measurements: Iterable[Mapping[str, Any]] = (),
        power_results: Iterable[PowerCalculationResult] = (),
        energy_results: Iterable[EnergyCalculationResult] = (),
    ) -> PersistenceCycleResult:
        """Persist one cycle atomically inside a single caller-owned transaction.

        If any repository write raises, the entire transaction is rolled back so
        no partial measurement/power/energy records remain. Never raises to
        avoid breaking live monitoring.
        """
        m_list = list(measurements)
        p_list = list(power_results)
        e_list = list(energy_results)

        try:
            with managed_connection(self._db_path, project_root=self._project_root) as conn:
                m_repo = SqliteMeasurementRepository(conn)
                p_repo = SqlitePowerRepository(conn)
                e_repo = SqliteEnergyRepository(conn)

                m_count = 0
                p_count = 0
                e_count = 0

                conn.execute("BEGIN;")
                try:
                    for meas in m_list:
                        if m_repo.insert_measurement(meas):
                            m_count += 1
                    for pr in p_list:
                        if p_repo.insert_power_result(pr):
                            p_count += 1
                    for er in e_list:
                        if e_repo.insert_energy_result(er):
                            e_count += 1
                    conn.execute("COMMIT;")
                except Exception:
                    conn.execute("ROLLBACK;")
                    raise

            self._last_error = None
            self._last_status = "ok"
            self._persisted_cycles += 1
            return PersistenceCycleResult(
                status="ok",
                measurements_inserted=m_count,
                power_inserted=p_count,
                energy_inserted=e_count,
            )
        except Exception as exc:
            msg = f"Persistence cycle failed and rolled back: {exc}"
            self._last_error = msg
            self._last_status = "failed"
            self._logger.error(msg)
            return PersistenceCycleResult(status="failed", error=msg)

    def restore_energy_calculator(self, calculator: EnergyCalculator) -> dict[str, float]:
        """Restore per-device accumulated energy strictly from ``integrated`` records.

        - Excludes ``initialized`` and ``skipped`` records from accumulated energy.
        - Avoids double-counting by summing persisted ``delta_energy_kwh`` once per
          unique integrated interval.
        - Handles empty databases and database errors gracefully without crashing.
        """
        restored: dict[str, float] = {}
        try:
            with managed_connection(self._db_path, project_root=self._project_root) as conn:
                e_repo = SqliteEnergyRepository(conn)
                integrated_rows = e_repo.get_energy_results(integrated_only=True)
                if not integrated_rows:
                    return {}

                latest_by_device: dict[str, EnergyCalculationResult] = {}
                for row in integrated_rows:
                    latest_by_device[row.device_id] = row

                for device_id, latest in latest_by_device.items():
                    total_kwh = e_repo.get_total_integrated_energy_kwh(device_id=device_id)
                    calculator.restore_device_state(
                        device_id,
                        last_timestamp=latest.timestamp,
                        last_power_w=latest.active_power_w,
                        accumulated_kwh=total_kwh,
                    )
                    restored[device_id] = total_kwh

            return restored
        except Exception as exc:
            msg = f"Energy restoration failed: {exc}"
            self._last_error = msg
            self._last_status = "failed"
            self._logger.error(msg)
            return {}
