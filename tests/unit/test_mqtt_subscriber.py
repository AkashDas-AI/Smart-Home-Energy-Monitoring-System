"""Unit tests for the MQTT subscriber and validated measurement receiver.

Uses fake/mocked MQTT clients — no live broker connection required.

Author: Akash Das
"""

import json
from types import SimpleNamespace
from typing import Any

import paho.mqtt.client as mqtt
import pytest

from backend.mqtt import (
    MeasurementReceiver,
    MqttConfig,
    MqttError,
    MqttSubscriber,
    SubscriberConfig,
    build_subscription_topic,
    parse_telemetry_topic,
    serialize_measurement,
)
from python_simulation.collection import InMemorySink


def _valid_reading(
    device_id: str = "sim-led-bulb-01",
    timestamp: str = "2026-12-27T06:00:00Z",
    energy_kwh: float = 0.001,
    source: str = "simulation",
) -> dict[str, Any]:
    return {
        "device_id": device_id,
        "timestamp": timestamp,
        "voltage_v": 230.0,
        "current_a": 0.0473,
        "active_power_w": 10.009,
        "energy_kwh": energy_kwh,
        "power_factor": 0.92,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": source,
    }


class FakeSubscriberClient:
    def __init__(
        self,
        callback_api_version: Any,
        client_id: str,
        clean_session: bool,
        protocol: Any,
        connect_rc: int = 0,
        subscribe_rc: int = mqtt.MQTT_ERR_SUCCESS,
        reconnect_succeeds_on: int | None = 1,
    ) -> None:
        self.connect_rc = connect_rc
        self.subscribe_rc = subscribe_rc
        self.reconnect_succeeds_on = reconnect_succeeds_on
        self.on_connect = None
        self.on_disconnect = None
        self.on_message = None
        self.subscriptions: list[tuple[str, int]] = []
        self.loop_started = False
        self.loop_stopped = False
        self.disconnected = False
        self.reconnect_attempts = 0

    def username_pw_set(self, username: str, password: str | None = None) -> None:
        pass

    def tls_set(self) -> None:
        pass

    def connect(self, host: str, port: int, keepalive: int) -> None:
        if self.on_connect is not None:
            self.on_connect(self, None, None, self.connect_rc, None)

    def subscribe(self, topic: str, qos: int = 0) -> tuple[int, int]:
        self.subscriptions.append((topic, qos))
        return (self.subscribe_rc, 1)

    def reconnect(self) -> None:
        self.reconnect_attempts += 1
        if self.reconnect_succeeds_on == self.reconnect_attempts:
            if self.on_connect is not None:
                self.on_connect(self, None, None, 0, None)
        else:
            raise OSError("broker down")

    def loop_start(self) -> None:
        self.loop_started = True

    def loop_stop(self) -> None:
        self.loop_stopped = True

    def disconnect(self) -> None:
        self.disconnected = True
        if self.on_disconnect is not None:
            self.on_disconnect(self, None, None, 0, None)


class FailingSink:
    def handle(self, readings: list[dict[str, Any]]) -> None:
        raise RuntimeError("downstream failure")


def test_subscription_config_and_topic_parsing() -> None:
    cfg = SubscriberConfig(mqtt_config=MqttConfig())
    assert cfg.resolved_topic_filter == "smarthome/energy/+/+/telemetry"
    assert build_subscription_topic(source="simulation") == "smarthome/energy/simulation/+/telemetry"

    assert parse_telemetry_topic("smarthome/energy/simulation/sim-led-bulb-01/telemetry") == (
        "simulation",
        "sim-led-bulb-01",
    )

    with pytest.raises(ValueError):
        SubscriberConfig(mqtt_config=MqttConfig(), subscribe_qos=3)
    with pytest.raises(ValueError):
        SubscriberConfig(mqtt_config=MqttConfig(), topic_filter="smarthome/#")
    with pytest.raises(ValueError):
        parse_telemetry_topic("smarthome/energy/bad/sim-01/telemetry")
    with pytest.raises(ValueError):
        parse_telemetry_topic("wrong/prefix/simulation/sim-01/telemetry")


def test_receiver_accepts_valid_and_tracks_stats() -> None:
    sink = InMemorySink()
    receiver = MeasurementReceiver(sink=sink)
    reading = _valid_reading()
    topic = "smarthome/energy/simulation/sim-led-bulb-01/telemetry"

    ok = receiver.process_message(topic, serialize_measurement(reading).encode("utf-8"))
    assert ok is True
    assert len(sink.all_readings) == 1
    assert sink.all_readings[0] == reading
    assert receiver.stats.received_count == 1
    assert receiver.stats.decoded_count == 1
    assert receiver.stats.accepted_count == 1
    assert receiver.stats.rejected_count == 0


def test_receiver_rejects_malformed_invalid_and_mismatched_messages() -> None:
    sink = InMemorySink()
    receiver = MeasurementReceiver(sink=sink)
    good_topic = "smarthome/energy/simulation/sim-led-bulb-01/telemetry"

    # Malformed JSON
    assert receiver.process_message(good_topic, b"{broken") is False
    # Invalid UTF-8
    assert receiver.process_message(good_topic, b"\xff\xfe") is False
    # Invalid topic
    assert receiver.process_message("bad/topic", serialize_measurement(_valid_reading())) is False
    # Invalid measurement
    bad = _valid_reading()
    bad["voltage_v"] = -10.0
    assert receiver.process_message(good_topic, json.dumps(bad)) is False
    # Source mismatch (topic=simulation, payload=hardware)
    hw_reading = _valid_reading(source="hardware")
    assert receiver.process_message(good_topic, serialize_measurement(hw_reading)) is False
    # Device ID mismatch
    other_dev = _valid_reading(device_id="sim-television-01")
    assert receiver.process_message(good_topic, serialize_measurement(other_dev)) is False

    assert len(sink.all_readings) == 0
    assert receiver.stats.received_count == 6
    assert receiver.stats.rejected_count == 6
    assert receiver.stats.topic_mismatch_count == 2


def test_receiver_handles_duplicate_out_of_order_and_sink_failure() -> None:
    sink = InMemorySink()
    receiver = MeasurementReceiver(sink=sink)
    topic = "smarthome/energy/simulation/sim-led-bulb-01/telemetry"

    r1 = _valid_reading(timestamp="2026-12-27T06:00:02Z", energy_kwh=0.01)
    r_dup = _valid_reading(timestamp="2026-12-27T06:00:02Z", energy_kwh=0.01)
    r_old = _valid_reading(timestamp="2026-12-27T06:00:00Z", energy_kwh=0.005)
    r_next = _valid_reading(timestamp="2026-12-27T06:00:04Z", energy_kwh=0.02)

    assert receiver.process_message(topic, serialize_measurement(r1)) is True
    assert receiver.process_message(topic, serialize_measurement(r_dup)) is False
    assert receiver.process_message(topic, serialize_measurement(r_old)) is False
    assert receiver.process_message(topic, serialize_measurement(r_next)) is True
    assert receiver.stats.duplicate_count == 1
    assert receiver.stats.out_of_order_count == 1
    assert receiver.stats.accepted_count == 2

    failing_receiver = MeasurementReceiver(sink=FailingSink())
    assert failing_receiver.process_message(topic, serialize_measurement(r1)) is False
    assert failing_receiver.stats.processing_error_count == 1
    assert failing_receiver.stats.rejected_count == 1


def test_subscriber_connect_subscribe_message_reconnect_and_shutdown() -> None:
    holder: dict[str, FakeSubscriberClient] = {}

    def factory(**kwargs: Any) -> FakeSubscriberClient:
        client = FakeSubscriberClient(reconnect_succeeds_on=2, **kwargs)
        holder["client"] = client
        return client

    sink = InMemorySink()
    receiver = MeasurementReceiver(sink=sink)
    cfg = SubscriberConfig(
        mqtt_config=MqttConfig(
            client_id="sub-test",
            max_reconnect_attempts=3,
            reconnect_delay_s=0.0,
        ),
        subscribe_qos=1,
    )
    sub = MqttSubscriber(config=cfg, receiver=receiver, client_factory=factory)
    sub.connect()

    fake = holder["client"]
    assert sub.is_connected is True
    assert sub.is_subscribed is True
    assert fake.subscriptions == [("smarthome/energy/+/+/telemetry", 1)]

    reading = _valid_reading()
    msg = SimpleNamespace(
        topic="smarthome/energy/simulation/sim-led-bulb-01/telemetry",
        payload=serialize_measurement(reading).encode("utf-8"),
    )
    fake.on_message(fake, None, msg)
    assert len(sink.all_readings) == 1

    fake.on_disconnect(fake, None, None, 1, None)
    assert sub.is_connected is False
    assert sub.is_subscribed is False

    assert sub.reconnect() is True
    assert sub.is_connected is True
    assert sub.is_subscribed is True

    sub.disconnect()
    assert sub.is_connected is False
    assert fake.disconnected is True
    assert fake.loop_stopped is True


def test_subscriber_connect_and_subscribe_failures() -> None:
    refused = MqttSubscriber(
        config=SubscriberConfig(mqtt_config=MqttConfig(connect_timeout=0.1)),
        receiver=MeasurementReceiver(),
        client_factory=lambda **kw: FakeSubscriberClient(connect_rc=5, **kw),
    )
    with pytest.raises(MqttError, match="refused"):
        refused.connect()

    sub_fail = MqttSubscriber(
        config=SubscriberConfig(mqtt_config=MqttConfig(connect_timeout=0.1)),
        receiver=MeasurementReceiver(),
        client_factory=lambda **kw: FakeSubscriberClient(subscribe_rc=mqtt.MQTT_ERR_NO_CONN, **kw),
    )
    with pytest.raises(MqttError, match="subscription failed"):
        sub_fail.connect()
