# Virtual Sensor Simulation

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Implementation Mode:** Virtual Simulation (`"source": "simulation"`)
- **Status:** Phase 2 – Sensor Setup (Requirements Defined; No Simulator Code Yet)

> **Separation Notice:** This document specifies **software-generated virtual electrical sensors** for hardware-free development, testing, and demonstration. Physical ESP32 + PZEM-004T V3 specifications are documented separately in [HARDWARE_AND_CIRCUIT_DESIGN.md](HARDWARE_AND_CIRCUIT_DESIGN.md).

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
