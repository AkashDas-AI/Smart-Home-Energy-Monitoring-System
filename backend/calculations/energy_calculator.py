"""Per-device electrical energy consumption calculator (kWh).

Consumes validated Phase 4 ``PowerCalculationResult`` instances and applies
trapezoidal integration over elapsed UTC time between consecutive readings:

    delta_kwh = ((P_previous + P_current) / 2) * (delta_t_seconds / 3_600_000)

Maintains independent in-memory state per device. Does NOT reuse or modify the
virtual sensor's internal ``energy_kwh`` field. Persistent storage is deferred
to Phase 9 (Data Logging / SQLite).

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Literal

from backend.calculations.power_calculator import PowerCalculationResult
from python_simulation.sensors.measurement_validator import ALLOWED_SOURCES

DEFAULT_MAX_INTEGRATION_GAP_S = 60.0
_SECONDS_PER_HOUR_WATTS_PER_KW = 3_600_000.0

EnergyStatus = Literal["initialized", "integrated", "skipped"]


class EnergyCalculationError(ValueError):
    """Raised when energy calculator configuration or inputs are invalid."""


@dataclass(frozen=True)
class EnergyCalculationResult:
    """Immutable result for a single energy integration step."""

    device_id: str
    timestamp: str
    source: str
    active_power_w: float
    previous_active_power_w: float | None
    elapsed_seconds: float | None
    delta_energy_kwh: float
    accumulated_energy_kwh: float
    status: EnergyStatus
    warnings: tuple[str, ...] = ()


@dataclass
class _DeviceEnergyState:
    last_timestamp: datetime
    last_power_w: float
    accumulated_kwh: float = 0.0


def _parse_utc_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise EnergyCalculationError("timestamp must be a non-empty ISO 8601 UTC string")
    text = value.strip()
    if not (text.endswith("Z") or text.endswith("+00:00")):
        raise EnergyCalculationError("timestamp must be timezone-aware UTC ISO 8601")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EnergyCalculationError(f"invalid timestamp format: {value!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise EnergyCalculationError("timestamp must be timezone-aware UTC ISO 8601")
    return parsed.astimezone(timezone.utc)


class EnergyCalculator:
    """Independent per-device trapezoidal kWh accumulator (in-memory)."""

    def __init__(
        self,
        *,
        max_integration_gap_s: float = DEFAULT_MAX_INTEGRATION_GAP_S,
    ) -> None:
        if (
            isinstance(max_integration_gap_s, bool)
            or not isinstance(max_integration_gap_s, (int, float))
            or not math.isfinite(max_integration_gap_s)
            or max_integration_gap_s <= 0.0
        ):
            raise EnergyCalculationError(
                "max_integration_gap_s must be finite and greater than 0"
            )
        self.max_integration_gap_s = float(max_integration_gap_s)
        self._state: dict[str, _DeviceEnergyState] = {}

    def process(self, measurement: PowerCalculationResult) -> EnergyCalculationResult:
        """Integrate one validated ``PowerCalculationResult`` into device energy."""
        if not isinstance(measurement, PowerCalculationResult):
            raise EnergyCalculationError(
                "measurement must be a PowerCalculationResult instance"
            )
        if not isinstance(measurement.device_id, str) or not measurement.device_id.strip():
            raise EnergyCalculationError("device_id must be a non-empty string")
        if not isinstance(measurement.source, str) or measurement.source not in ALLOWED_SOURCES:
            raise EnergyCalculationError(f"source must be one of {ALLOWED_SOURCES}")

        power_w = measurement.active_power_w
        if isinstance(power_w, bool) or not isinstance(power_w, (int, float)):
            raise EnergyCalculationError("active_power_w must be a finite numeric value")
        curr_power_w = float(power_w)
        if not math.isfinite(curr_power_w) or curr_power_w < 0.0:
            raise EnergyCalculationError(
                "active_power_w must be finite and non-negative"
            )

        curr_ts = _parse_utc_timestamp(measurement.timestamp)
        device_id = measurement.device_id
        state = self._state.get(device_id)

        if state is None:
            self._state[device_id] = _DeviceEnergyState(
                last_timestamp=curr_ts,
                last_power_w=curr_power_w,
                accumulated_kwh=0.0,
            )
            return EnergyCalculationResult(
                device_id=device_id,
                timestamp=measurement.timestamp,
                source=measurement.source,
                active_power_w=curr_power_w,
                previous_active_power_w=None,
                elapsed_seconds=None,
                delta_energy_kwh=0.0,
                accumulated_energy_kwh=0.0,
                status="initialized",
            )

        elapsed_s = (curr_ts - state.last_timestamp).total_seconds()
        prev_power_w = state.last_power_w

        if elapsed_s == 0.0:
            return EnergyCalculationResult(
                device_id=device_id,
                timestamp=measurement.timestamp,
                source=measurement.source,
                active_power_w=curr_power_w,
                previous_active_power_w=prev_power_w,
                elapsed_seconds=0.0,
                delta_energy_kwh=0.0,
                accumulated_energy_kwh=state.accumulated_kwh,
                status="skipped",
                warnings=("Duplicate timestamp; energy integration skipped.",),
            )

        if elapsed_s < 0.0:
            return EnergyCalculationResult(
                device_id=device_id,
                timestamp=measurement.timestamp,
                source=measurement.source,
                active_power_w=curr_power_w,
                previous_active_power_w=prev_power_w,
                elapsed_seconds=elapsed_s,
                delta_energy_kwh=0.0,
                accumulated_energy_kwh=state.accumulated_kwh,
                status="skipped",
                warnings=("Out-of-order timestamp; energy integration skipped.",),
            )

        if elapsed_s > self.max_integration_gap_s:
            # Do not fabricate energy for the gap, but advance baseline to resume cleanly.
            state.last_timestamp = curr_ts
            state.last_power_w = curr_power_w
            return EnergyCalculationResult(
                device_id=device_id,
                timestamp=measurement.timestamp,
                source=measurement.source,
                active_power_w=curr_power_w,
                previous_active_power_w=prev_power_w,
                elapsed_seconds=elapsed_s,
                delta_energy_kwh=0.0,
                accumulated_energy_kwh=state.accumulated_kwh,
                status="skipped",
                warnings=(
                    f"Sampling gap ({elapsed_s:.3f}s) exceeded max_integration_gap_s "
                    f"({self.max_integration_gap_s:.3f}s); baseline advanced without adding energy.",
                ),
            )

        delta_kwh = (
            ((prev_power_w + curr_power_w) / 2.0)
            * elapsed_s
            / _SECONDS_PER_HOUR_WATTS_PER_KW
        )
        state.accumulated_kwh += delta_kwh
        state.last_timestamp = curr_ts
        state.last_power_w = curr_power_w

        return EnergyCalculationResult(
            device_id=device_id,
            timestamp=measurement.timestamp,
            source=measurement.source,
            active_power_w=curr_power_w,
            previous_active_power_w=prev_power_w,
            elapsed_seconds=elapsed_s,
            delta_energy_kwh=delta_kwh,
            accumulated_energy_kwh=state.accumulated_kwh,
            status="integrated",
        )

    def get_energy(self, device_id: str) -> float:
        """Return accumulated energy (kWh) for a device, or 0.0 if unseen."""
        state = self._state.get(device_id)
        return 0.0 if state is None else state.accumulated_kwh

    def energy_snapshot(self) -> dict[str, float]:
        """Return a shallow copy mapping ``device_id -> accumulated_kwh``."""
        return {
            device_id: state.accumulated_kwh
            for device_id, state in self._state.items()
        }

    def restore_device_state(
        self,
        device_id: str,
        *,
        last_timestamp: str,
        last_power_w: float,
        accumulated_kwh: float,
    ) -> None:
        """Seed one device's baseline state from persisted integrated energy history."""
        if not isinstance(device_id, str) or not device_id.strip():
            raise EnergyCalculationError("device_id must be a non-empty string")
        if (
            isinstance(last_power_w, bool)
            or not isinstance(last_power_w, (int, float))
            or not math.isfinite(last_power_w)
            or last_power_w < 0.0
        ):
            raise EnergyCalculationError("last_power_w must be finite and non-negative")
        if (
            isinstance(accumulated_kwh, bool)
            or not isinstance(accumulated_kwh, (int, float))
            or not math.isfinite(accumulated_kwh)
            or accumulated_kwh < 0.0
        ):
            raise EnergyCalculationError("accumulated_kwh must be finite and non-negative")

        ts = _parse_utc_timestamp(last_timestamp)
        self._state[device_id] = _DeviceEnergyState(
            last_timestamp=ts,
            last_power_w=float(last_power_w),
            accumulated_kwh=float(accumulated_kwh),
        )

    def reset(self, device_id: str | None = None) -> None:
        """Clear accumulated state for one device, or all devices if ``None``."""
        if device_id is None:
            self._state.clear()
        else:
            self._state.pop(device_id, None)
