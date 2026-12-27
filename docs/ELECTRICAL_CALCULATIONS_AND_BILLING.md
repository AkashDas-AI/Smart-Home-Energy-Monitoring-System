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

## 7. Phase 5 — Energy Consumption Calculation (`backend/calculations/energy_*.py` — Tasks 2–5 Verified; `190/190` Tests Passing)

### 7.1 Existing Virtual Sensor Energy Integration (Inspected)
In `python_simulation/sensors/virtual_sensor.py` (`VirtualEnergySensor._update_energy`):
- Tracks `_energy_kwh`, `_last_timestamp`, and `_last_power_w` independently per sensor instance in memory.
- Uses trapezoidal integration: $\Delta E_{kWh} = \frac{P_{prev} + P_{curr}}{2} \times \frac{\Delta t_{s}}{3,600,000}$.
- Duplicate/out-of-order timestamps (`elapsed_s <= 0`) are ignored without advancing state.
- Oversized gaps (`elapsed_s > max_integration_gap_s`, default `60 s`) skip energy integration and advance state to resume cleanly on the next reading.
- **Limitations:** State resets to `initial_energy_kwh` (`0.0`) on restart (`SIM-001`); no backend household aggregation exists yet.

### 7.2 Energy Units & Formulas
| Unit | Meaning | Relationship |
| :--- | :--- | :--- |
| `W` | Instantaneous active power | From Phase 4 `PowerCalculationResult.active_power_w` |
| `kW` | Active power in kilowatts | $P_{kW} = P_W / 1000$ |
| `Wh` | Energy in watt-hours | $P_W \times t_{hours}$ |
| `kWh` | Energy in kilowatt-hours | Constant: $E_{kWh} = \frac{P_W \times t_{hours}}{1000}$; Variable: $\Delta E_{kWh} = \frac{P_1 + P_2}{2} \times \frac{\Delta t_s}{3,600,000}$ |

- **Household Total:** $E_{household} = \sum_{d \in devices} E_d$ (summing latest accumulated energy per unique `device_id` to prevent double counting).

### 7.3 Input & Proposed Output Models (Planned)
- **Input (from Phase 4 `PowerCalculationResult`):** `device_id`, `timestamp` (UTC ISO 8601), `active_power_w` (finite, non-negative `W`), `source`.
- **Proposed Output (`EnergyCalculationResult`):**
  - `device_id`, `timestamp`, `source`
  - `active_power_w`, `previous_active_power_w` (`float | None`)
  - `elapsed_seconds` (`float | None`)
  - `delta_energy_kwh` (`float`)
  - `accumulated_energy_kwh` (`float`)
  - `status` (`"initialized" | "integrated" | "skipped"`)
  - `warnings` (`tuple[str, ...]`)

### 7.4 Sampling, Validation & State Rules
- Timestamps must be timezone-aware UTC ISO 8601 strings.
- First measurement for a `device_id`: initializes state with `delta_energy_kwh = 0.0`, `elapsed_seconds = None`, `status = "initialized"`.
- Duplicate (`elapsed_s == 0`) or out-of-order (`elapsed_s < 0`) timestamps: `status = "skipped"`, state unchanged, no energy added.
- Excessive gap (`elapsed_s > max_integration_gap_s`, default `60.0 s`): `status = "skipped"`, warning recorded, no phantom energy added, baseline timestamp/power updated for next interval.
- Invalid inputs (`NaN`, `Inf`, negative power, empty `device_id`, invalid timestamp/source): raise `ValueError` without corrupting accumulated state.
- **Persistence Limitation:** Phase 5 maintains per-device state in memory; durable persistence is deferred to **Phase 9 – Data Logging** (SQLite).

### 7.5 Implemented Modules & Public API (Tasks 2–3)
- `backend/calculations/energy_calculator.py`:
  - `EnergyCalculationError(ValueError)`
  - `EnergyCalculationResult` (frozen dataclass with `status: "initialized" | "integrated" | "skipped"`)
  - `EnergyCalculator(max_integration_gap_s=60.0)` with `process(measurement)`, `get_energy(device_id)`, `energy_snapshot()`, and `reset(device_id=None)`.
- `backend/calculations/energy_processor.py`:
  - `EnergyBatchResult` (`results`, `skipped_count`, `errors`, `processed_count`, `status: "ok" | "partial" | "failed"`)
  - `EnergyCalculationProcessor(calculator, result_callback)` with `process_one()`, `process_batch()`, `handle_power_batch(power_batch)`, and `energy_snapshot()`.
  - Connects cleanly via `PowerCalculationSink(..., result_callback=energy_processor.handle_power_batch)` with **zero changes** to `PowerCalculationSink`, `DataCollectionManager`, or the 10-field MQTT schema.
- Maintains independent in-memory state per device; **does not** read or double-count `VirtualEnergySensor`'s `energy_kwh` field.
- `backend/calculations/energy_analysis.py` *(Task 4)*:
  - `ApplianceEnergySummary` (frozen dataclass: `device_id`, `active_power_w`, `accumulated_energy_kwh`, `last_timestamp`, `integrated_interval_count`, `skipped_interval_count`, `warnings`).
  - `HouseholdEnergySummary` (frozen dataclass: `total_energy_kwh`, `device_count`, `appliance_summaries`, `generated_at`, `warnings`).
  - `aggregate_energy_snapshot(snapshot)` — sums unique device kWh without double counting.
  - `summarize_energy_results(source, *, snapshot=None, generated_at=None)` — consumes `EnergyBatchResult` or iterables of `EnergyCalculationResult`, tracks integrated/skipped counts (never counting `"initialized"`), propagates incomplete-coverage warnings.
  - `summarize_energy_by_period(source, *, period="hourly" | "daily")` — groups only `status == "integrated"` `delta_energy_kwh` into UTC buckets (`YYYY-MM-DDTHH:00:00Z` / `YYYY-MM-DD`), omitting missing buckets. *Limitation:* Intervals spanning a bucket boundary are attributed to their closing measurement timestamp.
- Electricity billing/cost estimation remains deferred to **Phase 6**.

### 7.6 Planned Unit Test Cases (Phase 5, Task 2)
- First measurement initialization (`delta = 0.0, status = "initialized"`).
- Constant `1000 W` for `3600 s` = `1.000 kWh`; `500 W` for `1800 s` = `0.250 kWh`.
- Variable power trapezoidal: `1000 W` → `2000 W` over `1800 s` = `0.750 kWh`.
- Zero power (`0 W`) adds `0.0 kWh`.
- Multi-device independent tracking & household sum with zero double counting.
- Duplicate, out-of-order, and excessive gap (`> 60 s`) skipping.
- Invalid power (`-10 W`, `NaN`, `Inf`), empty `device_id`, invalid timestamp rejection.
- State reset per device and full reset; input immutability.

---

## 8. Phase 6 — Cost Estimation (`tariff.py`, `cost_calculator.py` & `cost_analysis.py` Implemented)

### 8.1 Functional & Non-Functional Requirements
- Estimate electricity expenses from Phase 5 energy outputs (`kWh`) — **never** maintaining a second energy accumulator and **never** confusing cumulative lifetime energy with interval energy.
- Support per-appliance energy cost and total household energy cost.
- Support configurable tariff rates (no hardcoded utility provider tariff).
- Support configurable currency with **INR (`₹`)** as the initial default and configurable display precision (default `2` decimal places).
- Support billing-period cost estimates (daily, monthly, configurable cycle start day, partial periods).
- Clearly distinguish **energy charges** (and optional fixed charge) from a complete official utility bill (taxes, subsidies, meter rent, demand charges, fuel surcharges are out of scope unless explicitly added later).
- Propagate incomplete-coverage warnings from Phase 5 summaries transparently.
- Validate and reject negative, missing, non-finite (`NaN`/`Inf`), or inconsistent tariff configurations.

### 8.2 Proposed Tariff Configuration Architecture
- **Initial Priority:** Flat per-kWh tariff (`rate_per_kwh >= 0.0`).
- **Optional Fixed Charge:** `fixed_charge: float = 0.0` with explicit `fixed_charge_period: "billing_period" | "daily"` (applied only to household/billing-period totals — never multiplied per appliance).
- **Metadata:** `name`, `currency` (`"INR"`), `currency_symbol` (`"₹"`), `display_precision` (`2`), optional `effective_from` / `effective_to` UTC validity dates.
- **Future Extensibility:** Progressive slab-rate and Time-of-Use (peak/off-peak) structures are noted as future extensions and are **deferred** until exact utility data/requirements are supplied.

### 8.3 Cost Calculation Formulas & Rounding Policy
- **Energy Charge:** $\text{energy\_cost} = E_{kWh} \times R_{per\_kWh}$
- **Household Energy Charge:** $\text{household\_energy\_cost} = \sum_{d=1}^{n} \text{energy\_cost}_d$ (using unique device accumulated totals or `HouseholdEnergySummary`, never double-counting).
- **Estimated Total (with optional fixed charge):** $\text{estimated\_total} = \text{household\_energy\_cost} + \text{applicable\_fixed\_charge}$
- **Rounding Policy:** Keep full floating-point precision during internal intermediate calculations and apply `round(value, display_precision)` only when formatting displayed monetary values.

#### Hand-Calculated Examples (Illustrative Tariff: `INR 8.00 / kWh`, Fixed Charge `INR 100.00 / billing_period`)
| Scenario | Consumed Energy (`kWh`) | Energy Charge (`INR`) | Fixed Charge (`INR`) | Estimated Total (`INR`) |
| :--- | :--- | :--- | :--- | :--- |
| Appliance A | `1.25 kWh` | `10.00` | N/A (household-level) | `10.00` |
| Appliance B | `0.75 kWh` | `6.00` | N/A (household-level) | `6.00` |
| Household (energy only) | `2.00 kWh` | `16.00` | `0.00` | `16.00` |
| Household (with fixed charge) | `2.00 kWh` | `16.00` | `100.00` | `116.00` |

### 8.4 Module Layout (`tariff.py` Implemented Task 2; Others Planned)
```text
backend/calculations/
├── tariff.py           # [Implemented] TariffConfig (Decimal, frozen), TariffError, is_effective_at(), from_mapping()
├── cost_calculator.py  # [Implemented] CostCalculationError, ApplianceCostResult, HouseholdCostSummary, calculate_appliance_cost(), calculate_household_cost()
└── cost_analysis.py    # [Implemented] BillingPeriodCostSummary, daily_bounds_utc(), month_bounds_utc(), calculate_period_cost(), calculate_daily_cost(), calculate_monthly_cost()
```
- `cost_analysis.py` evaluates UTC half-open periods `[period_start, period_end)`, sums **only** `status == "integrated"` `delta_energy_kwh`, deduplicates `(device_id, timestamp)` integrated entries, rejects mixed-tariff periods where `tariff` does not cover the full window, applies fixed charges (`"billing_period"` once; `"daily"` × `ceil(duration_days)`), and emits incomplete-coverage warnings without fabricating missing history.
- `TariffConfig` uses `decimal.Decimal` for `rate_per_kwh` and `fixed_charge`, defaults to `INR` (`₹`) with `display_precision = 2` and `fixed_charge_period = "billing_period"`, validates `currency` as a **3-letter uppercase ASCII format** (`^[A-Z]{3}$`, not full ISO 4217 membership lookup), normalizes timezone-aware `effective_from` / `effective_until` to UTC, and evaluates validity using the half-open interval `[effective_from, effective_until)` (`effective_from` inclusive, `effective_until` exclusive).
- `TariffConfig.from_mapping()` constructs from an explicit mapping without implicitly reading `.env`.
- `calculate_appliance_cost()` / `calculate_household_cost()` consume Phase 5 `ApplianceEnergySummary`, `EnergyCalculationResult`, or `HouseholdEnergySummary`, keep full `Decimal` precision internally, round only `display_*` fields via `ROUND_HALF_UP`, reject duplicate `device_id`s, apply fixed charges once at household level (`"billing_period"` or `"daily" * billing_days`), and verify `tariff.is_effective_at()`.
- Planned integration flow: `EnergyCalculator / EnergyCalculationProcessor / EnergyAnalysis → Cost Estimation → Cost Summaries`.
- Existing 10-field MQTT schema, Phase 4 power formulas, and Phase 5 energy formulas remain unchanged.

### 8.5 Billing-Period Design & Limitations
- **Daily Estimates:** Can be derived directly from `summarize_energy_by_period(..., period="daily")` (UTC day buckets).
- **Monthly / Custom Billing Cycles:** Group daily UTC buckets by configurable cycle start day (`1..28`).
- **Partial Periods & Coverage:** Flag partial periods clearly when coverage is incomplete or skipped intervals exist; never fabricate missing consumption as zero cost.
- **Devices Without Recent Readings:** Retains prior snapshot kWh when passed via `HouseholdEnergySummary` / `snapshot`.
- **Persistence Limitation:** Phase 5 energy state is in memory (`SIM-001`); durable multi-day/monthly billing history requires **Phase 9 – Data Logging** (SQLite).
- **UTC Limitation:** Daily/hourly buckets follow Phase 5 closing-timestamp UTC attribution (`ENG-001`). Local utility timezone alignment is deferred until required.
