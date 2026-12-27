"""Configurable household appliance profiles for virtual simulation.

All values in this module are illustrative synthetic parameters for software
simulation only and do not represent physical hardware measurements.

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ApplianceProfile:
    """Electrical profile describing a simulated single-phase household appliance.

    Attributes:
        appliance_id: Unique identifier for the appliance (used as ``device_id``).
        name: Human-readable appliance name.
        rated_power_w: Nominal active power in watts when turned ON.
        power_factor: Nominal power factor in the range ``(0.0, 1.0]``.
        load_variation_pct: Fractional variation around rated power (e.g., ``0.05`` for +/-5%).
        pf_variation: Absolute variation allowed around nominal power factor.
        is_on: Current operational state (``True`` for ON, ``False`` for OFF).
    """

    appliance_id: str
    name: str
    rated_power_w: float
    power_factor: float
    load_variation_pct: float = 0.05
    pf_variation: float = 0.02
    is_on: bool = True

    def __post_init__(self) -> None:
        if not self.appliance_id or not self.appliance_id.strip():
            raise ValueError("appliance_id must be a non-empty string.")
        if not self.name or not self.name.strip():
            raise ValueError("name must be a non-empty string.")
        if self.rated_power_w <= 0:
            raise ValueError("rated_power_w must be greater than 0.")
        if not (0.0 < self.power_factor <= 1.0):
            raise ValueError("power_factor must be in the range (0.0, 1.0].")
        if not (0.0 <= self.load_variation_pct <= 0.5):
            raise ValueError("load_variation_pct must be between 0.0 and 0.5.")
        if not (0.0 <= self.pf_variation <= 0.25):
            raise ValueError("pf_variation must be between 0.0 and 0.25.")
        if not isinstance(self.is_on, bool):
            raise ValueError("is_on must be a boolean.")

    def turn_on(self) -> None:
        """Turn the simulated appliance ON."""
        self.is_on = True

    def turn_off(self) -> None:
        """Turn the simulated appliance OFF."""
        self.is_on = False

    @property
    def status(self) -> str:
        """Return standardized appliance status string."""
        return "ON" if self.is_on else "OFF"


def build_default_appliances() -> dict[str, ApplianceProfile]:
    """Create the default set of four simulated household appliances.

    Returns:
        Dictionary keyed by appliance slug containing configured profiles for:
        LED bulb, ceiling fan, television, and electric heater.
    """
    profiles = [
        ApplianceProfile(
            appliance_id="sim-led-bulb-01",
            name="LED Bulb",
            rated_power_w=10.0,
            power_factor=0.92,
            load_variation_pct=0.03,
            pf_variation=0.02,
            is_on=True,
        ),
        ApplianceProfile(
            appliance_id="sim-ceiling-fan-01",
            name="Ceiling Fan",
            rated_power_w=75.0,
            power_factor=0.85,
            load_variation_pct=0.06,
            pf_variation=0.03,
            is_on=True,
        ),
        ApplianceProfile(
            appliance_id="sim-television-01",
            name="Television",
            rated_power_w=120.0,
            power_factor=0.90,
            load_variation_pct=0.12,
            pf_variation=0.02,
            is_on=True,
        ),
        ApplianceProfile(
            appliance_id="sim-electric-heater-01",
            name="Electric Heater",
            rated_power_w=1500.0,
            power_factor=0.99,
            load_variation_pct=0.04,
            pf_variation=0.01,
            is_on=True,
        ),
    ]
    return {profile.appliance_id: profile for profile in profiles}
