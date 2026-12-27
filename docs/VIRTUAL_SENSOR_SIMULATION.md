# Virtual Sensor Simulation

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Implementation Mode:** Virtual Simulation (`"source": "simulated"`)
- **Status:** Design Baseline (No Simulator Code Implemented Yet)

> **Separation Notice:** This document describes **synthetic, software-generated electrical telemetry** used for development, testing, and demonstration without physical AC hardware. Real ESP32 sensor measurements are documented separately in [HARDWARE_AND_CIRCUIT_DESIGN.md](HARDWARE_AND_CIRCUIT_DESIGN.md).

---

## 1. Purpose of Virtual Simulation

1. Enable full end-to-end development and validation of the MQTT broker, Python backend, SQLite database, cost estimator, alert engine, and dashboard before connecting AC mains hardware.
2. Reproduce realistic household electrical patterns (base load, cyclic appliances, peak surges, and sensor noise).
3. Deterministically trigger edge cases (e.g., voltage sags, power spikes, sustained overload, sudden drops) to verify the Alert Generation System.

---

## 2. Strict Distinction from Physical Hardware

| Field / Attribute | Virtual Simulation | Physical ESP32 Hardware |
| :--- | :--- | :--- |
| JSON `source` field | `"simulated"` | `"hardware"` |
| `device_id` prefix (planned) | `sim-node-XX` | `esp32-node-XX` |
| MQTT topic (planned) | `smarthome/energy/simulated/<device_id>/telemetry` | `smarthome/energy/hardware/<device_id>/telemetry` |
| Database `source` column | `'simulated'` | `'hardware'` |
| Dashboard indicator | Distinct `SIMULATED` badge | Distinct `HARDWARE` badge |

---

## 3. Planned Simulation Model (Phase III)

### 3.1 Baseline Parameters (Configurable)
- **Nominal Mains Voltage:** e.g., `230.0 V` (or `120.0 V` depending on region config) with small random fluctuation (e.g., ±2–4 V).
- **Nominal Frequency:** `50.0 Hz` (or `60.0 Hz` depending on region config) with small jitter.
- **Sampling / Publish Interval:** Configurable (e.g., every 2–5 seconds).

### 3.2 Household Load Profiles
The simulator will combine multiple virtual appliance states to compute instantaneous load:

| Load Type | Example Appliances | Typical Power Range | Typical Power Factor | Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **Always-On Base Load** | Router, refrigerator standby, clocks | 50–180 W | 0.80–0.92 | Continuous with mild ripple |
| **Cyclic Load** | Refrigerator compressor, water pump | 120–750 W | 0.70–0.88 | Periodic ON/OFF duty cycle |
| **High-Power Appliance** | AC unit, geyser, electric kettle, iron | 1000–2500 W | 0.85–1.00 | Scheduled or burst spikes |
| **Peak / Anomaly Scenario** | Multiple heavy loads simultaneously | 3000–5000+ W | 0.80–0.95 | Controlled test trigger for alerts |

### 3.3 Signal Noise & Realism
- Small Gaussian/uniform noise applied to voltage, current, and power factor.
- Optional scenario modes: `normal`, `peak_hour`, `spike_test`, `overload_test`, `voltage_sag`.
- Power computed consistently from simulated voltage, current, and power factor so downstream calculations remain physically coherent.

---

## 4. Planned Validation Checks (Phase III)

1. Confirm generated values stay within configured physical bounds (`V > 0`, `I >= 0`, `0 < PF <= 1`).
2. Confirm every emitted MQTT payload includes `"source": "simulated"`.
3. Verify spike/overload scenarios reliably produce high-power readings suitable for testing [ALERT_GENERATION_SYSTEM.md](ALERT_GENERATION_SYSTEM.md).
4. Verify energy ($P$) increases consistently with current ($I$) at nominal voltage ($V$).
