# Virtual Sensor Simulation

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Implementation Mode:** Virtual Simulation (`"source": "simulation"`)
- **Status:** Phase 2 – Sensor Setup, Tasks 2 & 4 **Implemented & Validated** (`48/48` Python unit tests passing)

> **Separation Notice:** This document specifies **software-generated virtual electrical sensors** (`"source": "simulation"`) in `python_simulation/`. It is distinct from both the **ESP32 firmware mock adapter** (`"source": "firmware_mock"` in `arduino_code/`) and future **physical ESP32 + PZEM-004T V3 hardware** (`"source": "hardware"`). See [HARDWARE_AND_CIRCUIT_DESIGN.md](HARDWARE_AND_CIRCUIT_DESIGN.md).

---

## 1. Purpose

1. Enable full end-to-end development and validation across Phases 2–9 without requiring physical AC mains hardware.
2. Emulate realistic household electrical parameters matching the exact data structure produced by the physical ESP32 + PZEM-004T V3 node.
3. Provide deterministic scenarios for validating power calculations, kWh accumulation, billing, dashboard visualizations, and high-consumption alerts.

---

## 2. Virtual Sensor Requirements

### 2.1 Required Parameters
The virtual sensor module must generate all fields defined in the **Common Sensor Data Specification** (see [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md)):
- `device_id` (e.g., `sim-node-01`)
- `timestamp` (ISO 8601 UTC)
- `voltage_v` (`V`)
- `current_a` (`A`)
- `active_power_w` (`W`)
- `energy_kwh` (`kWh` cumulative)
- `power_factor` (`0.00–1.00`)
- `frequency_hz` (`Hz`)
- `appliance_status` (e.g., `idle`, `normal`, `high_load`, `overload`, or active appliance state)
- `source` (strictly `"simulation"`)

### 2.2 Configurable Measurement Ranges
All simulation bounds will be externalized in configuration:
| Parameter | Planned Default / Range | Notes |
| :--- | :--- | :--- |
| Nominal Voltage | `230.0 V` (±`5.0 V` normal variation; sag/surge modes optional) | Configurable for `120 V` or `230 V` regions |
| Nominal Frequency | `50.0 Hz` (±`0.2 Hz` jitter) | Configurable for `50 Hz` or `60 Hz` |
| Current Range | `0.0–25.0 A` (normal); higher for overload test | Derived from active appliance load profile |
| Power Factor Range | `0.70–1.00` | Dependent on simulated appliance mix |
| Publish Interval | `2` seconds (configurable) | Matches planned telemetry rate |

### 2.3 Appliance Profiles
| Profile | Typical Appliances | Power Range (`W`) | Power Factor | Pattern |
| :--- | :--- | :--- | :--- | :--- |
| **Base Load** | Wi-Fi router, standby devices, LED lights | `50–180 W` | `0.80–0.92` | Continuous with small ripple |
| **Cyclic Load** | Refrigerator compressor, water pump | `120–750 W` | `0.70–0.88` | Periodic ON/OFF duty cycle |
| **High-Power Load** | AC unit, geyser, kettle, iron | `1000–2500 W` | `0.85–1.00` | Burst / scheduled activation |
| **Overload / Anomaly** | Multiple heavy loads combined | `3000–5000+ W` | `0.80–0.95` | Controlled alert testing |

### 2.4 Measurement Variation & Realism
- Apply small controlled noise to voltage, current, frequency, and power factor so graphs behave realistically.
- Keep electrical quantities internally consistent ($P \approx V \times I \times PF$).
- Accumulate `energy_kwh` monotonically across simulation steps based on elapsed time.

### 2.5 Source Identification
Every simulated measurement payload, database record, alert, and dashboard view must carry `"source": "simulation"` so it is never confused with `"source": "hardware"`.

---

## 3. Implemented Python Modules (`python_simulation/`)

| File | Responsibility |
| :--- | :--- |
| `python_simulation/appliances/profiles.py` | `ApplianceProfile` dataclass (with validation, `turn_on`/`turn_off`, `status` property) and `build_default_appliances()` |
| `python_simulation/sensors/virtual_sensor.py` | `SimulationConfig` (validated config + optional `random_seed`) and `VirtualEnergySensor` (electrical consistency, trapezoidal energy accumulation, gap/duplicate guards, UTC ISO 8601 timestamps) |
| `python_simulation/sensors/measurement_validator.py` | `ValidationLimits`, `ValidationResult`, and `validate_measurement()` enforcing structural, numeric (`NaN`/`Inf`/range), `P = V * I * PF`, OFF zero-load, source, and sequential energy/timestamp rules without mutating readings |
| `python_simulation/simulator.py` | `VirtualHomeSimulator` coordinating all appliances with deterministic per-sensor seeding, optional `validate=True` check inside `sample_all()`, `run_steps()`, and runnable CLI demo |

### 3.1 Default Household Appliance Profiles (Illustrative Synthetic Parameters)
| `device_id` | Name | Rated Power (`W`) | Nominal `PF` | Load Variation | PF Variation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `sim-led-bulb-01` | LED Bulb | `10.0` | `0.92` | `±3%` | `±0.02` |
| `sim-ceiling-fan-01` | Ceiling Fan | `75.0` | `0.85` | `±6%` | `±0.03` |
| `sim-television-01` | Television | `120.0` | `0.90` | `±12%` | `±0.02` |
| `sim-electric-heater-01` | Electric Heater | `1500.0` | `0.99` | `±4%` | `±0.01` |

### 3.2 Electrical Consistency & Energy Accumulation
- When `ON`: voltage and frequency vary symmetrically within configured limits; power factor is clamped to `(0.01, 1.0]`; current is computed as `target_power / (voltage * power_factor)`; active power is recomputed as `voltage * current * power_factor` so $P = V \times I \times PF$ always holds.
- When `OFF`: `current_a = 0.0`, `active_power_w = 0.0`, `power_factor = 0.0`.
- Energy accumulation uses trapezoidal integration between consecutive UTC timestamps:
  `delta_kwh = ((P_prev + P_curr) / 2) * (elapsed_s / 3600) / 1000`.
- Duplicate/out-of-order timestamps (`elapsed_s <= 0`) and gaps exceeding `max_integration_gap_s` (default `60 s`) are skipped to avoid double-counting or phantom energy spikes.
- **Restart Behavior & Limitation:** Because no database is attached in Phase 2, `energy_kwh` resets to `initial_energy_kwh` (default `0.0`) whenever the simulator restarts. Persistent accumulation will be handled in Phase 9 (Data Logging).

- **Collection Integration:** Wrapped by `VirtualSimulatorProvider` (`python_simulation/collection/provider.py`) and orchestrated by `DataCollectionManager` (`python_simulation/collection/collector.py`) while preserving per-sensor energy accumulation state (implemented in Phase 3 Task 2). JSON serialization and MQTT publishing are not yet implemented.

### 3.3 Running the Simulator
```powershell
.\.venv\Scripts\python.exe -m python_simulation.simulator
```
