"""Virtual energy sensor engine producing standardized simulated measurements.

All readings emitted by this module are synthetic and tagged with
``source = "simulation"``. No physical hardware, MQTT broker, or database
connection is used here.

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import random
from typing import Any

from python_simulation.appliances.profiles import ApplianceProfile

SIMULATION_SOURCE = "simulation"


@dataclass(frozen=True)
class SimulationConfig:
    """Configuration parameters for virtual electrical sensor generation.

    Attributes:
        nominal_voltage_v: Nominal single-phase RMS mains voltage (V).
        voltage_variation_v: Maximum symmetric voltage fluctuation (+/- V).
        nominal_frequency_hz: Nominal AC supply frequency (Hz).
        frequency_variation_hz: Maximum symmetric frequency fluctuation (+/- Hz).
        random_seed: Optional seed for repeatable simulation runs.
        max_integration_gap_s: Maximum elapsed time (seconds) accepted for
            a single energy integration step. Larger gaps are skipped to
            prevent phantom kWh spikes after pauses or restarts.
    """

    nominal_voltage_v: float = 230.0
    voltage_variation_v: float = 3.0
    nominal_frequency_hz: float = 50.0
    frequency_variation_hz: float = 0.15
    random_seed: int | None = None
    max_integration_gap_s: float = 60.0

    def __post_init__(self) -> None:
        if self.nominal_voltage_v <= 0:
            raise ValueError("nominal_voltage_v must be greater than 0.")
        if self.voltage_variation_v < 0 or self.voltage_variation_v >= self.nominal_voltage_v:
            raise ValueError(
                "voltage_variation_v must be >= 0 and less than nominal_voltage_v."
            )
        if self.nominal_frequency_hz <= 0:
            raise ValueError("nominal_frequency_hz must be greater than 0.")
        if (
            self.frequency_variation_hz < 0
            or self.frequency_variation_hz >= self.nominal_frequency_hz
        ):
            raise ValueError(
                "frequency_variation_hz must be >= 0 and less than nominal_frequency_hz."
            )
        if self.max_integration_gap_s <= 0:
            raise ValueError("max_integration_gap_s must be greater than 0.")


class VirtualEnergySensor:
    """Generates standardized electrical telemetry for one simulated appliance.

    Energy accumulation uses trapezoidal integration over elapsed time between
    consecutive timestamps (``delta_kwh = ((P_prev + P_curr) / 2) * dt_hours / 1000``).
    On simulator restart, ``energy_kwh`` starts at ``initial_energy_kwh`` (default ``0.0``)
    because no persistent database is attached in this phase.
    """

    def __init__(
        self,
        appliance: ApplianceProfile,
        config: SimulationConfig | None = None,
        initial_energy_kwh: float = 0.0,
    ) -> None:
        if initial_energy_kwh < 0:
            raise ValueError("initial_energy_kwh must be non-negative.")

        self.appliance = appliance
        self.config = config if config is not None else SimulationConfig()
        self._rng = random.Random(self.config.random_seed)
        self._energy_kwh: float = float(initial_energy_kwh)
        self._last_timestamp: datetime | None = None
        self._last_power_w: float | None = None

    @property
    def energy_kwh(self) -> float:
        """Current accumulated energy consumption in kWh."""
        return self._energy_kwh

    def _normalize_timestamp(self, timestamp: datetime | None) -> datetime:
        if timestamp is None:
            return datetime.now(timezone.utc)
        if timestamp.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware (UTC).")
        return timestamp.astimezone(timezone.utc)

    def _update_energy(self, current_ts: datetime, current_power_w: float) -> None:
        if self._last_timestamp is None or self._last_power_w is None:
            self._last_timestamp = current_ts
            self._last_power_w = current_power_w
            return

        elapsed_s = (current_ts - self._last_timestamp).total_seconds()
        if elapsed_s <= 0:
            # Ignore duplicate or out-of-order timestamps to prevent double-counting.
            return

        if elapsed_s <= self.config.max_integration_gap_s:
            avg_power_w = (self._last_power_w + current_power_w) / 2.0
            delta_kwh = (avg_power_w * (elapsed_s / 3600.0)) / 1000.0
            self._energy_kwh += max(delta_kwh, 0.0)

        self._last_timestamp = current_ts
        self._last_power_w = current_power_w

    def read(self, timestamp: datetime | None = None) -> dict[str, Any]:
        """Generate a single standardized virtual electrical measurement.

        Args:
            timestamp: Optional timezone-aware datetime. Defaults to current UTC time.

        Returns:
            Dictionary conforming to the project's Common Sensor Data Specification.
        """
        ts_utc = self._normalize_timestamp(timestamp)

        voltage_v = round(
            self.config.nominal_voltage_v
            + self._rng.uniform(
                -self.config.voltage_variation_v,
                self.config.voltage_variation_v,
            ),
            2,
        )
        frequency_hz = round(
            self.config.nominal_frequency_hz
            + self._rng.uniform(
                -self.config.frequency_variation_hz,
                self.config.frequency_variation_hz,
            ),
            2,
        )

        if self.appliance.is_on:
            pf_raw = self.appliance.power_factor + self._rng.uniform(
                -self.appliance.pf_variation,
                self.appliance.pf_variation,
            )
            power_factor = round(min(max(pf_raw, 0.01), 1.0), 3)

            target_power_w = self.appliance.rated_power_w * (
                1.0
                + self._rng.uniform(
                    -self.appliance.load_variation_pct,
                    self.appliance.load_variation_pct,
                )
            )
            # Derive current from target power, then recompute active power so
            # P = V * I * PF holds consistently within rounding tolerance.
            current_a = round(target_power_w / (voltage_v * power_factor), 4)
            active_power_w = round(voltage_v * current_a * power_factor, 3)
        else:
            power_factor = 0.0
            current_a = 0.0
            active_power_w = 0.0

        self._update_energy(ts_utc, active_power_w)

        return {
            "device_id": self.appliance.appliance_id,
            "timestamp": ts_utc.isoformat().replace("+00:00", "Z"),
            "voltage_v": voltage_v,
            "current_a": current_a,
            "active_power_w": active_power_w,
            "energy_kwh": round(self._energy_kwh, 6),
            "power_factor": power_factor,
            "frequency_hz": frequency_hz,
            "appliance_status": self.appliance.status,
            "source": SIMULATION_SOURCE,
        }
