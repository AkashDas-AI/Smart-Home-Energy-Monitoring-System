"""Simulation runner for generating readings across virtual household appliances.

Author: Akash Das
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any

from python_simulation.appliances.profiles import (
    ApplianceProfile,
    build_default_appliances,
)
from python_simulation.sensors.measurement_validator import (
    ValidationLimits,
    validate_measurement,
)
from python_simulation.sensors.virtual_sensor import (
    SIMULATION_SOURCE,
    SimulationConfig,
    VirtualEnergySensor,
)


class VirtualHomeSimulator:
    """Coordinates multiple virtual appliance sensors with repeatable timing."""

    def __init__(
        self,
        appliances: dict[str, ApplianceProfile] | None = None,
        config: SimulationConfig | None = None,
    ) -> None:
        self.config = config if config is not None else SimulationConfig()
        self.appliances = (
            appliances if appliances is not None else build_default_appliances()
        )
        self.sensors: dict[str, VirtualEnergySensor] = {}
        for index, (appliance_id, profile) in enumerate(self.appliances.items()):
            sensor_seed = (
                None
                if self.config.random_seed is None
                else self.config.random_seed + index
            )
            sensor_config = SimulationConfig(
                nominal_voltage_v=self.config.nominal_voltage_v,
                voltage_variation_v=self.config.voltage_variation_v,
                nominal_frequency_hz=self.config.nominal_frequency_hz,
                frequency_variation_hz=self.config.frequency_variation_hz,
                random_seed=sensor_seed,
                max_integration_gap_s=self.config.max_integration_gap_s,
            )
            self.sensors[appliance_id] = VirtualEnergySensor(
                appliance=profile,
                config=sensor_config,
            )

    def sample_all(
        self,
        timestamp: datetime | None = None,
        validate: bool = False,
        limits: ValidationLimits | None = None,
    ) -> list[dict[str, Any]]:
        """Generate one reading from every configured virtual appliance sensor."""
        sample_ts = timestamp if timestamp is not None else datetime.now(timezone.utc)
        readings: list[dict[str, Any]] = []
        for sensor in self.sensors.values():
            reading = sensor.read(sample_ts)
            if validate:
                result = validate_measurement(
                    reading,
                    limits=limits,
                    expected_source=SIMULATION_SOURCE,
                )
                if not result.is_valid:
                    raise ValueError(
                        f"Invalid simulated reading for {reading.get('device_id')}: "
                        f"{'; '.join(result.errors)}"
                    )
            readings.append(reading)
        return readings

    def run_steps(
        self,
        steps: int,
        interval_s: float = 2.0,
        start_time: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Run a finite sequence of simulated sampling steps.

        Args:
            steps: Number of sampling intervals to generate (must be >= 1).
            interval_s: Seconds elapsed between consecutive samples (must be > 0).
            start_time: Optional timezone-aware start timestamp (defaults to UTC now).

        Returns:
            Flat list of standardized reading dictionaries.
        """
        if steps < 1:
            raise ValueError("steps must be at least 1.")
        if interval_s <= 0:
            raise ValueError("interval_s must be greater than 0.")

        t0 = (
            start_time
            if start_time is not None
            else datetime.now(timezone.utc)
        )
        readings: list[dict[str, Any]] = []
        for step in range(steps):
            ts = t0 + timedelta(seconds=step * interval_s)
            readings.extend(self.sample_all(ts))
        return readings


if __name__ == "__main__":
    simulator = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    sample = simulator.sample_all()
    print(json.dumps(sample, indent=2))
