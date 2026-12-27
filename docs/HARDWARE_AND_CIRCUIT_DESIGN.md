# Hardware and Circuit Design (Physical ESP32 Implementation)

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Implementation Mode:** Physical Hardware (`"source": "hardware"`)
- **Status:** Planning / Not Yet Wired or Flashed

> **Separation Notice:** This document covers **physical ESP32 hardware** and real AC mains measurements only. For synthetic/simulated data generation, see [VIRTUAL_SENSOR_SIMULATION.md](VIRTUAL_SENSOR_SIMULATION.md).

---

## 1. Safety Warning

> [!CAUTION]
> **AC Mains Hazard:** Working with 110–240V AC mains electricity carries risk of severe electric shock, fire, and equipment damage. Always isolate mains power before wiring, use properly rated enclosures, prefer non-invasive split-core current transformers (CT) or opto-isolated modules, include fusing, and follow local electrical safety standards. Never touch exposed mains conductors while energized.

---

## 2. Target Hardware Components (Selection Pending Phase IX)

Exact part numbers and calibration constants will be finalized during **Phase IX (Physical ESP32 Hardware Integration)**.

| Component | Candidate Options | Purpose | Status |
| :--- | :--- | :--- | :--- |
| **Microcontroller** | ESP32 DevKit V1 / ESP32-WROOM-32 | Sensor sampling, RMS/power processing, Wi-Fi & MQTT publishing | Candidate |
| **Integrated Energy Meter Module** | PZEM-004T v3.0 (UART, isolated) | Direct measurement of V, I, Active Power, Energy (kWh), Frequency, PF | Candidate (Recommended) |
| **Voltage Sensor (Analog Option)** | ZMPT101B AC Voltage Sensor | Isolated AC mains voltage sensing for ESP32 ADC | Alternative Candidate |
| **Current Sensor (Analog Option)** | SCT-013-000 (CT clamp) or ACS712 | Non-invasive AC current sensing (with burden resistor & DC bias for SCT-013) | Alternative Candidate |
| **Power Supply** | Regulated 5V DC USB / HLK-PM01 (isolated) | Powering the ESP32 and low-voltage logic | Candidate |
| **Protection & Prototyping** | Inline fuse, terminal blocks, insulated enclosure | Overcurrent safety & safe mounting | Required |

---

## 3. Conceptual Connection Block Diagram

```mermaid
flowchart LR
    MAINS["AC Mains Supply\n(Live & Neutral)"]
    LOAD["Home Appliance /\nDistribution Load"]
    CT["Current Sensor / CT Clamp\n(Non-Invasive on Live Wire)"]
    VSENS["Voltage Sensor / PZEM-004T\n(Isolated Measurement)"]
    ESP["ESP32 Microcontroller\n(3.3V Logic / Wi-Fi)"]
    BROKER["MQTT Broker\n(Local Network)"]

    MAINS --> LOAD
    MAINS --> VSENS
    MAINS --> CT
    VSENS -->|"UART (3.3V Level-Shifted)\nor Conditioned ADC"| ESP
    CT -->|"Analog Signal\n(with DC Bias)"| ESP
    ESP -->|"Wi-Fi / MQTT JSON\n(source: hardware)"| BROKER
```

---

## 4. Pin Mapping Table (To Be Finalized in Phase IX)

| ESP32 Pin | Connected To | Signal Type | Logic Level | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `TBD (e.g., GPIO16 / RX2)` | PZEM-004T TX | UART RX | 3.3V (confirm level shifting) | Pending hardware lock |
| `TBD (e.g., GPIO17 / TX2)` | PZEM-004T RX | UART TX | 3.3V | Pending hardware lock |
| `TBD (e.g., GPIO34 / ADC1)` | ZMPT101B OUT (if used) | Analog Input | 0–3.3V | Use ADC1 when Wi-Fi is active |
| `TBD (e.g., GPIO35 / ADC1)` | SCT-013 Conditioning (if used) | Analog Input | 0–3.3V (1.65V mid-bias) | Use ADC1 when Wi-Fi is active |
| `3V3` / `5V` | Sensor Module VCC | Power | Regulated | Verify module voltage rating |
| `GND` | Common Ground | Ground | 0V | Low-voltage side only |

---

## 5. Circuit Diagram Placeholder

*ASCII or schematic image exports will be placed here during Phase IX once the exact sensor module is selected and wired.*

```text
[ AC Mains L/N ] ---> [ Fuse ] ---> [ PZEM-004T / Voltage Sensor ] ---> [ Load ]
                                           |
                                    (CT Clamp around Live wire)
                                           |
                                    [ ESP32 UART / ADC1 ] ---> [ Wi-Fi ] ---> [ MQTT Broker ]
```

---

## 6. Calibration Procedure (Phase IX)

When physical hardware is connected:
1. Measure true line voltage and load current using a calibrated reference multimeter / clamp meter.
2. Record raw sensor readings over a stable resistive load (e.g., incandescent bulb or heater).
3. Compute calibration multipliers for voltage, current, and phase offset (if using analog sensors).
4. Record finalized calibration constants in this document and in firmware configuration.
5. Verify calculated active power and kWh accumulation against reference readings and log results in [TESTING_AND_VALIDATION_REPORTS.md](TESTING_AND_VALIDATION_REPORTS.md).
