# Hardware and Circuit Design (Physical ESP32 Implementation)

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Implementation Mode:** Physical Hardware (`"source": "hardware"`)
- **Primary Sensor Module:** PZEM-004T V3 (Selected — Hardware Not Yet Connected)
- **Status:** Phase 2 – Sensor Setup, Task 3 **Hardware-Independent Firmware Interface Created** (No Physical Hardware Available; Not Yet Compiled)

> **Separation Notice:** This document covers **physical ESP32 hardware** and real AC mains measurement specifications only. The software-based virtual sensor subsystem is already implemented independently in `python_simulation/` and documented in [VIRTUAL_SENSOR_SIMULATION.md](VIRTUAL_SENSOR_SIMULATION.md).

---

## 1. Safety Warning

> [!CAUTION]
> **AC Mains Hazard:** Working with 110–240V AC mains electricity carries risk of severe electric shock, fire, and equipment damage. **Do not connect or test mains electricity during specification/software phases.** When physical assembly is eventually performed, always isolate mains power before wiring, use insulated enclosures, include inline fusing, follow local electrical standards, and use a non-invasive split-core current transformer (CT) around the **Live** conductor only.

---

## 2. Electrical Parameter Requirements

| Parameter | Unit | Purpose & Necessity |
| :--- | :--- | :--- |
| **Voltage** | Volt (`V`) | Monitors mains stability, detects brownouts/over-voltage, and feeds power calculation |
| **Current** | Ampere (`A`) | Tracks load draw and detects overcurrent/heavy appliance usage |
| **Active Power** | Watt (`W`) | Represents real power consumed by household loads (basis for real-time monitoring & alerts) |
| **Energy Consumption** | Kilowatt-hour (`kWh`) | Cumulative electrical energy used over time (basis for electricity billing/cost estimation) |
| **Power Factor** | Unitless (`0.0`–`1.0`) | Measures load efficiency (active vs. apparent power); distinguishes resistive vs. inductive loads |
| **Frequency** | Hertz (`Hz`) | Verifies AC grid supply frequency stability (typically `50 Hz` or `60 Hz`) |

---

## 3. Primary Physical Sensor Selection — PZEM-004T V3

**Selected Primary Module:** `PZEM-004T V3` (100A variant with split-core CT coil recommended for residential monitoring).

### 3.1 Specifications & Capabilities
| Attribute | Specification |
| :--- | :--- |
| **Measurement Parameters** | Voltage, Current, Active Power, Energy (kWh), Frequency, Power Factor |
| **Voltage Range & Resolution** | `80–260 V AC`, resolution `0.1 V` |
| **Current Range & Resolution** | `0–100 A` (with split-core CT), resolution `0.001 A` *(10 A built-in shunt variant also exists)* |
| **Active Power Range** | `0–23 kW`, resolution `0.1 W` |
| **Energy Range** | `0–9999.99 kWh` (internal cumulative register, resettable via command) |
| **Frequency Range** | `45–65 Hz`, resolution `0.1 Hz` |
| **Power Factor Range** | `0.00–1.00`, resolution `0.01` |
| **Communication Interface** | TTL Serial UART using Modbus-RTU protocol (`9600` baud, `8N1`) |
| **Isolation** | Optocoupler isolation between high-voltage AC measurement side and low-voltage TTL UART side |
| **Typical TTL Supply** | `5 V DC` (low-current optocoupler/logic interface; verify exact module revision before powering) |

### 3.2 Advantages for This Project
- Single integrated module provides all six required parameters directly over digital UART.
- Eliminates complex analog waveform sampling, DC-bias circuits, and manual phase-shift calibration on the ESP32.
- Built-in opto-isolation improves safety compared to bare analog voltage dividers.
- Supports non-invasive split-core CT coil (no cutting of the main Live conductor required).

### 3.3 Limitations
- Single-phase AC measurement only (one module per phase).
- Requires verifying TTL logic-level voltage (`5 V` vs `3.3 V`) before connecting to ESP32 GPIOs.
- Cannot operate below ~`80 V AC` supply on the measurement side (sensor derives power from AC line for measurement IC).
- Modbus-RTU polling introduces modest latency (typically ~0.5–1 s read cycle; suitable for smart home monitoring).

---

## 4. Alternative Sensors Evaluated (Not Required Alongside PZEM-004T V3)

| Module | Type | Role | Limitations | Selection Status |
| :--- | :--- | :--- | :--- | :--- |
| **ACS712** | Hall-effect analog current sensor | Inline AC/DC current sensing | Intrusive (series wiring with mains load), sensitive to stray magnetic noise, analog drift, outputs voltage requiring ADC calibration, **no voltage/PF/energy calculation** | Alternative only (not selected) |
| **ZMPT101B** | Miniature precision voltage transformer (analog) | Isolated AC voltage sensing | Analog output only, requires potentiometer & software RMS calibration, **no current/power/energy calculation**; pairing with ACS712 requires synchronized waveform sampling for real power & PF | Alternative only (not selected) |

> **Design Decision:** `PZEM-004T V3` alone satisfies all six electrical measurement requirements. `ACS712` and `ZMPT101B` are **not** required in addition to `PZEM-004T V3` and are documented strictly as alternatives.

---

## 5. Proposed ESP32 Sensor Interface Design

### 5.1 UART Configuration
- **Peripheral:** `HardwareSerial(2)` (`UART2` on ESP32)
- **Baud Rate:** `9600` bps
- **Frame Format:** `SERIAL_8N1` (8 data bits, no parity, 1 stop bit)
- **Protocol:** Modbus-RTU (default slave address `0xF8` broadcast or assigned `0x01`)

### 5.2 Proposed GPIO Pin Assignments
| ESP32 Pin | Signal Direction | PZEM-004T V3 Pin | Electrical / Safety Requirement |
| :--- | :--- | :--- | :--- |
| `GPIO16` (`RX2`) | Input (ESP32) | `TX` | **Use 5V → 3.3V logic-level shifter or resistive voltage divider** if PZEM TX outputs 5V |
| `GPIO17` (`TX2`) | Output (ESP32) | `RX` | Verify whether 3.3V HIGH reliably drives PZEM optocoupler; use level shifter if required |
| `5V` (`VIN` / Regulated 5V) | Power | `5V` (`VCC`) | Confirm exact board revision voltage requirement before wiring |
| `GND` | Reference | `GND` | Common low-voltage ground between ESP32 and PZEM TTL side only |

> **Important Pre-Wiring Verification:** Confirm the exact PZEM-004T V3 PCB revision's TTL voltage specification (`5V` vs `3.3V`). **Never connect a 5V TX signal directly to an ESP32 GPIO (3.3V max tolerant).**

### 5.3 Communication Architecture Diagram

```mermaid
flowchart LR
    MAINS["AC Mains\n(Live & Neutral)"]
    CT["Split-Core CT Coil\n(Live Wire Only)"]
    PZEM["PZEM-004T V3\n(Opto-Isolated UART)"]
    LVL["Logic-Level Shifter /\nVoltage Divider (if 5V TTL)"]
    ESP["ESP32 Microcontroller\n(UART2: GPIO16/17, Wi-Fi)"]
    BROKER["Eclipse Mosquitto\nMQTT Broker"]

    MAINS --> PZEM
    CT --> PZEM
    PZEM -->|"TTL TX/RX (9600 8N1)"| LVL
    LVL -->|"3.3V Safe UART"| ESP
    ESP -->|"JSON (source: hardware)"| BROKER
```

---

## 6. Hardware-Independent Firmware Architecture (`arduino_code/`)

Because no physical ESP32 or PZEM-004T V3 hardware is currently available, the firmware is structured behind an abstract sensor interface so hardware-independent code can be swapped cleanly onto real hardware later:

| File | Responsibility | Source Identifier |
| :--- | :--- | :--- |
| `arduino_code/include/energy_measurement.h` | Common `EnergyMeasurement` struct, `SensorError` enum, and strengthened `is_valid()` (`std::isfinite`, allowed `source` & `ON`/`OFF` status, OFF zero-load, and `P = V * I * PF` tolerance check) | — |
| `arduino_code/include/energy_sensor_interface.h` | Abstract `IEnergySensor` interface (`begin`, `is_available`, `read`, `last_error`, `source_name`) | — |
| `arduino_code/include/esp32_config.h` | Future ESP32 UART2 (`GPIO16`/`GPIO17`, `9600 8N1`), sampling, and error-handling constants (unverified plan) | — |
| `arduino_code/include/mock_pzem_sensor.h` & `src/mock_pzem_sensor.cpp` | `MockPzemSensor` simulating PZEM-004T V3 behavior (ON/OFF, noise, $P = V \times I \times PF$, elapsed-time kWh) | `"firmware_mock"` |
| `arduino_code/include/pzem_hardware_adapter.h` | Explicit `Pzem004tV3Adapter` placeholder returning `HARDWARE_UNAVAILABLE` (never fabricates `"hardware"` data) | `"hardware"` |
| `arduino_code/src/main.ino` | Arduino sketch skeleton selecting `MockPzemSensor` via `USE_MOCK_PZEM` flag (MQTT deferred to Phase 3) | — |

### 6.1 Firmware Validation Limitations
- No host C++ compiler (`g++`, `clang++`, `cl`, `pio`) or Arduino IDE / `arduino-cli` is currently installed on this machine.
- Therefore, **neither host C++ unit compilation nor ESP32 Arduino firmware compilation has been verified**.
- No UART communication, physical sensor read, or mains test has been performed.

---

## 7. Calibration & Future Hardware Verification (Deferred)

Physical hardware is **not yet assumed available**. When hardware assembly begins:
1. Inspect module PCB revision and confirm TTL voltage levels with a multimeter.
2. Perform initial UART communication test using a bench low-voltage/isolated setup before any mains test.
3. Verify readings against a calibrated clamp meter / reference power meter.
4. Record finalized calibration/verification results in [TESTING_AND_VALIDATION_REPORTS.md](TESTING_AND_VALIDATION_REPORTS.md).
