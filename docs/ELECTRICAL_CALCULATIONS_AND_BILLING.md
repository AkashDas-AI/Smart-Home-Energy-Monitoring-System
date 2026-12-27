# Electrical Calculations and Billing

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Formula & Methodology Baseline (Not Yet Implemented)

---

## 1. Fundamental Electrical Measurements

| Quantity | Symbol | Unit | Source (Hardware) | Source (Simulated) |
| :--- | :--- | :--- | :--- | :--- |
| RMS Voltage | $V_{rms}$ | Volt (`V`) | Measured via voltage sensor / PZEM-004T | Generated around nominal mains voltage |
| RMS Current | $I_{rms}$ | Ampere (`A`) | Measured via CT / current sensor / PZEM-004T | Derived from active appliance load profiles |
| Frequency | $f$ | Hertz (`Hz`) | Measured by meter module / zero-crossing | Nominal line frequency ± small jitter |
| Apparent Power | $S$ | Volt-Ampere (`VA`) | $S = V_{rms} \times I_{rms}$ | $S = V_{rms} \times I_{rms}$ |
| Power Factor | $PF$ | Unitless (`0`–`1`) | Measured by energy IC or $\cos(\varphi)$ | Assigned per appliance/composite load |
| Active Power | $P$ | Watt (`W`) / (`kW`) | Measured directly or $P = V_{rms} \times I_{rms} \times PF$ | $P = V_{rms} \times I_{rms} \times PF$ |
| Cumulative Energy | $E$ | Kilowatt-hour (`kWh`) | Hardware meter register **or** backend integration | Backend time-delta integration |

---

## 2. Core Formulas

### 2.1 RMS Voltage & Current (Analog Hardware Sampling Path)
If analog waveform sampling is used on the ESP32 instead of a digital energy IC:

$$V_{rms} = \sqrt{\frac{1}{N} \sum_{k=1}^{N} v_k^2}$$

$$I_{rms} = \sqrt{\frac{1}{N} \sum_{k=1}^{N} i_k^2}$$

Where $N$ is the number of samples over an integer number of AC cycles, and $v_k, i_k$ are DC-bias-removed, calibrated instantaneous samples.

### 2.2 Apparent Power, Active Power, and Power Factor

$$S = V_{rms} \times I_{rms} \quad [\text{VA}]$$

$$P = V_{rms} \times I_{rms} \times PF \quad [\text{W}]$$

$$P_{kW} = \frac{P}{1000} \quad [\text{kW}]$$

$$PF = \frac{P}{S} \quad (0 \le PF \le 1,\; S > 0)$$

---

## 3. kWh Energy Accumulation Method

Energy is the integral of active power over time. Between consecutive readings at timestamps $t_{n-1}$ and $t_n$ (with $\Delta t = t_n - t_{n-1}$ in seconds):

### 3.1 Trapezoidal Integration (Recommended for Backend)

$$\Delta E_{kWh} = \frac{P_{n-1} + P_n}{2} \times \frac{\Delta t}{3600 \times 1000}$$

$$E_{total} = E_{previous} + \Delta E_{kWh}$$

### 3.2 Edge-Case Guards
- **Negative or Zero $\Delta t$:** Discard out-of-order or duplicate timestamps from energy integration.
- **Large Gap After Downtime:** If $\Delta t$ exceeds a configurable `max_integration_gap_s` (e.g., 60 seconds), do not integrate across the offline gap to avoid phantom kWh jumps.
- **Hardware Counter Alignment:** When using a sensor with a built-in cumulative energy register (like PZEM-004T), store both the device-reported `energy_kwh` and backend-integrated `calc_energy_kwh` or clearly designate the authoritative column during Phase IX.

---

## 4. Electricity Cost Estimation

Electricity cost is computed from accumulated kWh using configurable tariff settings stored in configuration/SQLite (currency configurable, e.g., INR `₹` or USD `$`).

### 4.1 Flat-Rate Model

$$\text{Cost} = E_{kWh} \times R_{flat}$$

Where $R_{flat}$ is the price per kWh.

### 4.2 Tiered / Slab-Rate Model (Supported in Design)
For progressive utility slabs (example structure — actual rates to be configured in Phase IV):

$$\text{Cost} = \sum_{j} \text{units\_in\_slab}_j \times \text{rate}_j$$

Optional future additions: fixed monthly service charge, tax/duty percentage, or time-of-use (ToU) peak/off-peak rates.

---

## 5. Planned Unit Test Cases (Phase IV)

- Constant `1000 W` load for `3600 s` (1 hour) must accumulate exactly `1.000 kWh`.
- Constant `500 W` load for `1800 s` (30 min) must accumulate `0.250 kWh`.
- `V = 230 V, I = 5 A, PF = 0.9` must yield `S = 1150 VA` and `P = 1035 W`.
- Zero current (`I = 0 A`) must produce `P = 0 W` and safe `PF` handling without division by zero.
- Oversized `delta_t` gap must be clamped/ignored per `max_integration_gap_s`.
- Slab-rate calculator must correctly split kWh across multiple tier boundaries.
