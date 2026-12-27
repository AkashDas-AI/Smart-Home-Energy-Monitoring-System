# Electrical Calculations and Billing

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Phase 4, Task 5 – Calculations, Boundaries & MQTT Compatibility Verified (`162/162` tests passing; no defects found)

---

## 1. Existing Calculation Behavior (Inspected)

Currently, basic electrical relationships are computed inside the simulation layer only:
- `python_simulation/sensors/virtual_sensor.py`:
  - Computes `current_a = round(target_power_w / (voltage_v * power_factor), 4)` and recomputes `active_power_w = round(voltage_v * current_a * power_factor, 3)` when `ON` (`0.0` when `OFF`).
  - Accumulates `energy_kwh` in memory via trapezoidal integration (`Phase 2`).
- `python_simulation/sensors/measurement_validator.py`:
  - Verifies `|active_power_w - (voltage_v * current_a * power_factor)| <= max(0.1 W, 1% * expected_power)`.
- The backend `backend/calculations/` package does **not** yet have an implemented calculation engine (planned for Phase 4 Task 2).

---

## 2. Electrical Power Quantities & Formulas (Phase 4)

| Quantity | Symbol | Unit | Formula (Simplified Single-Phase Sinusoidal AC) | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Active Power** | $P$ | Watt (`W`) | $P = V_{RMS} \times I_{RMS} \times PF$ | Real power consumed by the appliance |
| **Apparent Power** | $S$ | Volt-Ampere (`VA`) | $S = V_{RMS} \times I_{RMS}$ | Product of RMS voltage and RMS current |
| **Reactive Power** | $Q$ | `var` | $Q = \sqrt{\max(0, S^2 - P^2)}$ | Valid **only** under simplified sinusoidal AC assumption (ignores harmonic distortion power $D$) |
| **Power Factor** | $PF$ | Unitless (`0`–`1`) | $PF = P / S$ ($S > 0$; `0.0` if $S = 0$) | Avoids division by zero for `OFF` / zero-current loads |
| **Energy** | $E$ | `kWh` | Time integral of active power | Cumulative quantity — **out of scope for Phase 4** (Phase 5 official roadmap phase) |

### Key Model Assumptions
- Single-phase sinusoidal AC waveforms with negligible harmonic distortion.
- `PF` is treated as unsigned magnitude in `[0.0, 1.0]` (leading vs. lagging sign is not tracked).
- Reactive power `Q` is derived only from valid, consistent inputs; it must not be computed when inputs are invalid or when $P > S$ beyond numerical tolerance.

---

## 3. Input & Proposed Output Models (Planned — Not Implemented)

### 3.1 Input Schema (Existing 10-Field Schema — Unchanged)
Consumes validated measurements from `MeasurementReceiver` / `DataCollectionManager`:
`device_id`, `timestamp`, `voltage_v`, `current_a`, `active_power_w`, `energy_kwh`, `power_factor`, `frequency_hz`, `appliance_status`, `source`.

### 3.2 Proposed Output Model (`PowerCalculationResult`)
| Field | Type | Description |
| :--- | :--- | :--- |
| `device_id` | `str` | Copied from input measurement |
| `timestamp` | `str` | ISO 8601 UTC copied from input measurement |
| `source` | `str` | `simulation`, `firmware_mock`, or `hardware` |
| `voltage_v` | `float` | Input RMS voltage (`V`) |
| `current_a` | `float` | Input RMS current (`A`) |
| `reported_active_power_w` | `float` | Active power reported in input measurement (`W`) |
| `active_power_w` | `float` | Calculated $V_{RMS} \times I_{RMS} \times PF$ (`W`) |
| `apparent_power_va` | `float` | Calculated $S = V_{RMS} \times I_{RMS}$ (`VA`) |
| `reactive_power_var` | `float \| None` | Calculated $Q = \sqrt{S^2 - P^2}$ (`var`), or `None` if unavailable/invalid |
| `power_factor` | `float` | Derived $P / S$ (`0.0` when $S = 0$) |
| `frequency_hz` | `float` | Input AC frequency (`Hz`) |
| `power_difference_w` | `float` | `reported_active_power_w - active_power_w` (`W`) |
| `status` | `"ok" \| "warning"` | Calculation status |
| `warnings` | `tuple[str, ...]` | Non-fatal consistency notes (e.g., tolerance drift) |

---

## 4. Validation & Mathematical Consistency Rules

- `voltage_v`, `current_a`, `active_power_w`, `frequency_hz` must be finite (`not NaN/Inf`) and non-negative (`frequency_hz > 0`).
- `power_factor` must be finite and within `[0.0, 1.0]`.
- `apparent_power_va` must be `>= 0.0`.
- Active power must satisfy $P \le S$ within tolerance (default `max(0.1 W, 1% * S)`); exceeding tolerance raises a clear error (never silently clamps invalid input measurements).
- Zero-current / `OFF` loads yield `S = 0.0`, `P = 0.0`, `Q = 0.0`, and `PF = 0.0` without division by zero.
- Source measurements are never mutated.

---

## 5. Implemented Module (`backend/calculations/`)

```text
backend/
└── calculations/
    ├── __init__.py          # Public exports
    ├── power_calculator.py  # PowerCalculationError, PowerCalculationResult, calculate_power()
    ├── processor.py         # PowerBatchResult, PowerCalculationProcessor, PowerCalculationSink
    └── analysis.py          # classify_power_factor(), PowerAnalysisResult, analyze_power()
```

### Power Factor Classification & Analysis (`analysis.py`)
- **Project-defined indicative thresholds** *(not regulatory standards; do not prove appliance faults)*:
  - `near_unity`: `PF >= 0.95`
  - `good`: `0.85 <= PF < 0.95`
  - `moderate`: `0.70 <= PF < 0.85`
  - `low`: `PF < 0.70` (emits indicative warning)
  - `no_load`: returned when `apparent_power_va == 0.0` (`OFF` / zero-current loads are never penalized)
- **`analyze_power(result: PowerCalculationResult) -> PowerAnalysisResult`:** Consumes `PowerCalculationResult` without recalculating `P`, `S`, or `Q`, propagates calculation warnings, warns if `reactive_power_var is None`, and attaches non-alarmist observations. Kept cleanly independent of `PowerCalculationProcessor` and `PowerCalculationSink`.

- **Public API:** `calculate_power(measurement, *, abs_tolerance_w=0.1, rel_tolerance=0.01) -> PowerCalculationResult`.
- **Integration API (`processor.py`):**
  - `PowerCalculationProcessor.process_one(measurement)` / `.process_batch(measurements) -> PowerBatchResult` (isolates errors per device, preserves order, never mutates inputs).
  - `PowerCalculationSink(processor, downstream, result_callback)` wraps any `MeasurementSink`, records `last_batch` / `batches` separately, invokes optional callback, and **always forwards the original, unmodified 10-field measurements** downstream (preserving full MQTT serialization compatibility even on calculation errors).
- **Immutability:** Never mutates the input mapping; returns a frozen `PowerCalculationResult` dataclass.
- **Validation & Warnings:** Raises `PowerCalculationError(ValueError)` on invalid/missing/non-finite fields, `OFF` non-zero load, or calculated $P > S$ beyond tolerance. Mismatches between reported and calculated active power preserve both values, set `status = "warning"`, and attach descriptive messages in `warnings`.
- **Future Integration Boundary:** `MqttSubscriber` → `MeasurementReceiver` → Validated Measurement → `calculate_power()` → `PowerCalculationResult` (integration deferred to a later task).

---

## 6. Planned Automated Test Strategy (Phase 4, Task 2)

| Case | Example Input | Expected Outcome |
| :--- | :--- | :--- |
| Valid active power | `V=230, I=5, PF=0.9` | `P = 1035.0 W` (±`0.01 W`) |
| Apparent power | `V=230, I=5` | `S = 1150.0 VA` (±`0.01 VA`) |
| Reactive power | `S=1150, P=1035` | `Q ≈ 501.47 var` (±`0.1 var`) |
| Power factor | `P=1035, S=1150` | `PF = 0.900` (±`0.001`) |
| Zero current | `V=230, I=0, P=0, PF=0` | `S=0, P=0, Q=0, PF=0` (no div-by-zero) |
| OFF appliance | `appliance_status="OFF", I=0, P=0` | `S=0, P=0, Q=0, PF=0` |
| Invalid V / I / PF / NaN / Inf | Negative or non-finite values | Raises `ValueError` |
| $P > S$ beyond tolerance | `V=230, I=1, P=300` | Raises `ValueError` (no Q computed) |
| Floating-point tolerance | Tiny rounding drift (`P = S + 0.001`) | Accepted within tolerance |
| Reported vs calculated mismatch | Input `P` differs from `V*I*PF` | Flagged in `power_difference_w` / `warnings` |

---

## 7. Future Energy & Billing Phases (Deferred)
- **Phase 5 – Energy Consumption Calculation:** Backend trapezoidal kWh integration ($\Delta E_{kWh} = \frac{P_{n-1} + P_n}{2} \times \frac{\Delta t}{3600 \times 1000}$) with duplicate and gap guards (`max_integration_gap_s = 60 s`).
- **Phase 6 – Cost Estimation:** Configurable flat-rate ($\text{Cost} = E_{kWh} \times R_{flat}$) and tiered slab-rate billing models.
