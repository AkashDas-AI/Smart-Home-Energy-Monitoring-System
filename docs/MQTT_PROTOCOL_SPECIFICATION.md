# MQTT Protocol Specification

- **Project:** Smart Home Energy Monitoring System
- **Author:** Akash Das
- **Status:** Phase 3, Task 5 – MQTT Publisher, Subscriber & Receiver Implemented (`107/107` mocked unit tests + live local Mosquitto E2E test passing)

---

## 1. Broker Configuration Plan

| Parameter | Planned Default | Notes |
| :--- | :--- | :--- |
| Broker Software | Eclipse Mosquitto (local / Docker) | To be decided in Phase II |
| Host | `localhost` (dev) / LAN IP (ESP32) | Externalized in config |
| Port | `1883` (plain TCP, local dev) | TLS (`8883`) optional for future hardening |
| Keep-Alive | `60` seconds | Standard MQTT heartbeat |
| Authentication | Configurable username/password | Recommended beyond local loopback |

---

## 2. Topic Hierarchy

Topics explicitly separate **simulated** and **hardware** sources at the topic level in addition to the JSON payload:

| Purpose | Topic Pattern | Publisher | Subscriber | QoS | Retain |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Simulated Telemetry | `smarthome/energy/simulation/{device_id}/telemetry` | Virtual Simulator | Python Backend | `1` | `false` |
| Hardware Telemetry | `smarthome/energy/hardware/{device_id}/telemetry` | ESP32 | Python Backend | `1` | `false` |
| Backend Wildcard Subscription | `smarthome/energy/+/+/telemetry` | — | Python Backend | `1` | — |
| Device Status / LWT | `smarthome/energy/{source}/{device_id}/status` | Edge Node / Broker LWT | Backend & Dashboard | `1` | `true` |
| Alert Events (optional pub) | `smarthome/energy/alerts/{device_id}` | Python Backend | Optional consumers | `1` | `false` |

---

## 3. Telemetry JSON Payload Schema

### 3.1 Field Definitions

| Field | Type | Required | Unit / Allowed Values | Description |
| :--- | :--- | :--- | :--- | :--- |
| `timestamp` | string (ISO 8601 UTC) | Yes | e.g., `2026-12-27T04:10:00Z` | Time measurement was taken |
| `device_id` | string | Yes | e.g., `sim-node-01`, `esp32-node-01` | Unique edge node identifier |
| `source` | string | Yes | `"simulation"`, `"firmware_mock"`, or `"hardware"` | Explicitly distinguishes data origin |
| `voltage_v` | float | Yes | Volts (`V`) | RMS mains voltage |
| `current_a` | float | Yes | Amperes (`A`) | RMS load current |
| `active_power_w` | float | Yes | Watts (`W`) | Real active power |
| `energy_kwh` | float | Yes | `kWh` | Cumulative energy consumption |
| `power_factor` | float | Yes | `0.0` to `1.0` | Ratio of active to apparent power |
| `frequency_hz` | float | Yes | Hertz (`Hz`) | Mains frequency (e.g., `50.0` or `60.0`) |
| `appliance_status` | string | Optional | e.g., `ON`, `OFF`, `idle`, `normal`, `high_load`, `overload` | Current load/appliance state |

### 3.2 Example Payload — Virtual Simulation

```json
{
  "timestamp": "2026-12-27T04:10:00Z",
  "device_id": "sim-node-01",
  "source": "simulation",
  "voltage_v": 230.4,
  "current_a": 4.25,
  "active_power_w": 881.3,
  "energy_kwh": 0.412,
  "power_factor": 0.90,
  "frequency_hz": 50.0,
  "appliance_status": "normal"
}
```

### 3.3 Example Payload — Physical ESP32 Hardware

```json
{
  "timestamp": "2026-12-27T04:10:05Z",
  "device_id": "esp32-node-01",
  "source": "hardware",
  "voltage_v": 229.8,
  "current_a": 3.12,
  "active_power_w": 660.0,
  "energy_kwh": 14.325,
  "power_factor": 0.92,
  "frequency_hz": 50.0,
  "appliance_status": "normal"
}
```

### 3.4 Status / LWT Payload

```json
{
  "timestamp": "2026-12-27T04:10:00Z",
  "device_id": "esp32-node-01",
  "source": "hardware",
  "status": "online"
}
```

On unexpected disconnect, the broker publishes `"status": "offline"` via the configured Last Will and Testament (LWT).

---

## 4. Validation Rules (Backend Subscriber)

Messages are rejected and logged if:
- Payload is not valid JSON.
- Any required field is missing or null.
- `source` is not `"simulation"`, `"firmware_mock"`, or `"hardware"`.
- `appliance_status` is not `"ON"` or `"OFF"`.
- Any numeric field is `NaN`, infinite, non-numeric, negative (or `frequency_hz <= 0`), or violates `power_factor` in `[0.0, 1.0]`.
- `OFF` reading reports non-zero `current_a` or `active_power_w`, or `ON` reading violates `P = V × I × PF` beyond tolerance.

---

## 5. Implemented JSON Serialization Layer (`backend/mqtt/serialization.py`)

Implemented in Phase 3, Task 3 (completely broker-independent; **no MQTT client or broker connection yet**):

- **`serialize_measurement(measurement, limits=None, expected_source=None) -> str`**
  - Rejects unexpected keys (strict schema policy) and validates via `validate_measurement()`.
  - Emits deterministic, compact UTF-8 JSON (`allow_nan=False`, canonical `REQUIRED_FIELDS` key order) without mutating the caller's mapping or recalculating electrical values.
- **`serialize_measurements(measurements, limits=None, expected_source=None) -> str`**
  - Validates every entry and emits a JSON array preserving input order; raises `SerializationError` on any invalid item (never returns partial batches).
- **`deserialize_measurement(payload: str | bytes, limits=None, expected_source=None) -> dict`**
  - Strictly decodes UTF-8 `bytes` or `str`, rejects malformed JSON, non-object JSON, non-standard constants (`NaN`, `Infinity`, `-Infinity`), unexpected keys, and invalid measurements.
- **Exception Type:** `SerializationError(ValueError)`.
- **Future MQTT Integration Boundary:** A future MQTT `MeasurementSink` will call `serialize_measurement()` on each validated reading returned by `DataCollectionManager` before publishing over Eclipse Mosquitto.

---

## 6. Implemented MQTT Publisher & Sink (`backend/mqtt/client.py`)

- **Library & API:** `paho-mqtt 2.2.0` using `CallbackAPIVersion.VERSION2` (`MQTTv311`).
- **Configuration (`MqttConfig` / `MqttConfig.from_env()`):**
  - `MQTT_HOST` (`localhost`), `MQTT_PORT` (`1883`), `MQTT_CLIENT_ID` (`smarthome-energy-publisher`), `MQTT_KEEPALIVE` (`60`), `MQTT_CONNECT_TIMEOUT` (`5.0`), `MQTT_PUBLISH_QOS` (`1`), `MQTT_CLEAN_SESSION` (`true`), `MQTT_USERNAME`, `MQTT_PASSWORD`, `MQTT_TLS_ENABLED` (`false`), `MQTT_TOPIC_PREFIX` (`smarthome/energy`).
  - Passwords are never hardcoded or logged.
- **Topic Builder (`build_telemetry_topic`):** Produces `{topic_prefix}/{source}/{device_id}/telemetry`, validating `source` and allowing only `[A-Za-z0-9._-]` in `device_id`.
- **Publishing & Error Handling:** `MqttPublisher.publish_measurement()` reuses `serialize_measurement()`, publishes with configured QoS (`retain=False`), checks `info.rc == MQTT_ERR_SUCCESS`, and returns `PublishResult`. Supports bounded `reconnect()` and clean `disconnect()`.
- **Collection Integration:** `MqttMeasurementSink` implements `MeasurementSink`, publishes validated batches from `DataCollectionManager`, and raises `MqttError` on failure.

---

## 7. Implemented MQTT Subscriber & Receiver (`backend/mqtt/subscriber.py`)

- **Subscription Filter (`build_subscription_topic` / `SubscriberConfig`):** Defaults to `{topic_prefix}/+/+/telemetry` (`smarthome/energy/+/+/telemetry`), rejecting overly broad `#` wildcards. Reuses `MqttConfig`.
- **Topic Parsing (`parse_telemetry_topic`):** Strictly validates `{topic_prefix}/{source}/{device_id}/telemetry` and extracts `(source, device_id)`.
- **Validated Reception (`MeasurementReceiver`):**
  - Safely parses topic, deserializes via `deserialize_measurement()`, verifies topic `source` and `device_id` match payload fields, rejects duplicate (`curr_ts == prev_ts`) and out-of-order (`curr_ts < prev_ts`) timestamps per device, re-checks energy sequence rules via `validate_measurement(..., previous=...)`, and forwards valid readings to its sink.
  - Never crashes on malformed JSON, invalid UTF-8, mismatches, or sink errors.
- **In-Memory Activity Counters (`ReceiverStats`):** `received_count`, `decoded_count`, `accepted_count`, `rejected_count`, `topic_mismatch_count`, `duplicate_count`, `out_of_order_count`, `processing_error_count`, and `last_error`.
- **Subscriber (`MqttSubscriber`):** Paho MQTT v2 client that automatically subscribes on connect/reconnect and supports clean `disconnect()`.
