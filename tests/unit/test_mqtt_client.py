"""Unit tests for the Paho MQTT v2 publisher and collection sink adapter.

Uses fake/mocked MQTT clients — no live broker connection is required here.

Author: Akash Das
"""

from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import paho.mqtt.client as mqtt
import pytest

from backend.mqtt import (
    MqttConfig,
    MqttError,
    MqttMeasurementSink,
    MqttPublisher,
    SerializationError,
    build_telemetry_topic,
    deserialize_measurement,
)
from python_simulation.collection import (
    DataCollectionManager,
    VirtualSimulatorProvider,
)
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator


def _valid_reading(device_id: str = "sim-led-bulb-01", source: str = "simulation") -> dict:
    return {
        "device_id": device_id,
        "timestamp": "2026-12-27T06:00:00Z",
        "voltage_v": 230.0,
        "current_a": 0.0473,
        "active_power_w": 10.009,
        "energy_kwh": 0.001,
        "power_factor": 0.92,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": source,
    }


class FakeMqttClient:
    """Minimal in-memory fake mimicking Paho MQTT v2 Client callbacks."""

    def __init__(
        self,
        callback_api_version: Any,
        client_id: str,
        clean_session: bool,
        protocol: Any,
        connect_rc: int = 0,
        publish_rc: int = mqtt.MQTT_ERR_SUCCESS,
        auto_trigger_connect: bool = True,
        reconnect_succeeds_on: int | None = 1,
    ) -> None:
        self.callback_api_version = callback_api_version
        self.client_id = client_id
        self.clean_session = clean_session
        self.protocol = protocol
        self.connect_rc = connect_rc
        self.publish_rc = publish_rc
        self.auto_trigger_connect = auto_trigger_connect
        self.reconnect_succeeds_on = reconnect_succeeds_on

        self.on_connect = None
        self.on_disconnect = None
        self.credentials: tuple[str, str | None] | None = None
        self.tls_enabled = False
        self.loop_started = False
        self.loop_stopped = False
        self.disconnected = False
        self.published: list[dict[str, Any]] = []
        self.reconnect_attempts = 0

    def username_pw_set(self, username: str, password: str | None = None) -> None:
        self.credentials = (username, password)

    def tls_set(self) -> None:
        self.tls_enabled = True

    def connect(self, host: str, port: int, keepalive: int) -> None:
        if self.auto_trigger_connect and self.on_connect is not None:
            self.on_connect(self, None, None, self.connect_rc, None)

    def reconnect(self) -> None:
        self.reconnect_attempts += 1
        if self.reconnect_succeeds_on == self.reconnect_attempts:
            if self.on_connect is not None:
                self.on_connect(self, None, None, 0, None)
        else:
            raise OSError("broker unreachable")

    def loop_start(self) -> None:
        self.loop_started = True

    def loop_stop(self) -> None:
        self.loop_stopped = True

    def disconnect(self) -> None:
        self.disconnected = True
        if self.on_disconnect is not None:
            self.on_disconnect(self, None, None, 0, None)

    def publish(self, topic: str, payload: str, qos: int, retain: bool) -> SimpleNamespace:
        self.published.append(
            {"topic": topic, "payload": payload, "qos": qos, "retain": retain}
        )
        return SimpleNamespace(rc=self.publish_rc)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"broker_host": ""},
        {"broker_port": 0},
        {"broker_port": 70000},
        {"client_id": ""},
        {"keepalive": 0},
        {"connect_timeout": 0.0},
        {"publish_qos": 3},
        {"topic_prefix": "smarthome/+/bad"},
        {"max_reconnect_attempts": -1},
        {"reconnect_delay_s": -0.5},
    ],
)
def test_invalid_mqtt_config_raises(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        MqttConfig(**kwargs)


def test_topic_generation_and_safety_validation() -> None:
    assert (
        build_telemetry_topic("simulation", "sim-led-bulb-01")
        == "smarthome/energy/simulation/sim-led-bulb-01/telemetry"
    )
    assert (
        build_telemetry_topic("hardware", "esp32-node-01")
        == "smarthome/energy/hardware/esp32-node-01/telemetry"
    )
    with pytest.raises(ValueError):
        build_telemetry_topic("unknown", "sim-01")
    with pytest.raises(ValueError):
        build_telemetry_topic("simulation", "bad/device#id")
    with pytest.raises(ValueError):
        build_telemetry_topic("simulation", "sim+01")


def test_connect_success_publish_payload_qos_and_clean_shutdown() -> None:
    holder: dict[str, FakeMqttClient] = {}

    def factory(**kwargs: Any) -> FakeMqttClient:
        client = FakeMqttClient(**kwargs)
        holder["client"] = client
        return client

    cfg = MqttConfig(publish_qos=1, username="user", password="secret", tls_enabled=True)
    pub = MqttPublisher(config=cfg, client_factory=factory)
    pub.connect()

    fake = holder["client"]
    assert pub.is_connected is True
    assert fake.credentials == ("user", "secret")
    assert fake.tls_enabled is True
    assert fake.loop_started is True

    reading = _valid_reading()
    res = pub.publish_measurement(reading)
    assert res.success is True
    assert res.topic == "smarthome/energy/simulation/sim-led-bulb-01/telemetry"
    assert len(fake.published) == 1
    assert fake.published[0]["qos"] == 1
    assert deserialize_measurement(fake.published[0]["payload"]) == reading

    pub.disconnect()
    assert pub.is_connected is False
    assert fake.disconnected is True
    assert fake.loop_stopped is True


def test_connect_refused_and_timeout_failures() -> None:
    refused_pub = MqttPublisher(
        config=MqttConfig(connect_timeout=0.2),
        client_factory=lambda **kw: FakeMqttClient(connect_rc=5, **kw),
    )
    with pytest.raises(MqttError, match="refused"):
        refused_pub.connect()
    assert refused_pub.is_connected is False

    timeout_pub = MqttPublisher(
        config=MqttConfig(connect_timeout=0.05),
        client_factory=lambda **kw: FakeMqttClient(auto_trigger_connect=False, **kw),
    )
    with pytest.raises(MqttError, match="timed out"):
        timeout_pub.connect()
    assert timeout_pub.is_connected is False


def test_invalid_measurement_and_publish_failure_handling() -> None:
    pub = MqttPublisher(
        config=MqttConfig(),
        client_factory=lambda **kw: FakeMqttClient(publish_rc=mqtt.MQTT_ERR_QUEUE_SIZE, **kw),
    )
    pub.connect()

    bad = _valid_reading()
    bad["voltage_v"] = -10.0
    with pytest.raises(SerializationError):
        pub.publish_measurement(bad)

    res = pub.publish_measurement(_valid_reading())
    assert res.success is False
    assert res.rc == mqtt.MQTT_ERR_QUEUE_SIZE
    assert res.error is not None


def test_disconnect_and_bounded_reconnect() -> None:
    sleeps: list[float] = []
    pub = MqttPublisher(
        config=MqttConfig(max_reconnect_attempts=3, reconnect_delay_s=0.1),
        client_factory=lambda **kw: FakeMqttClient(reconnect_succeeds_on=2, **kw),
        sleep_fn=sleeps.append,
    )
    pub.connect()
    pub._on_disconnect(None, None, None, 1, None)
    assert pub.is_connected is False

    assert pub.reconnect() is True
    assert pub.is_connected is True
    assert sleeps == [0.1]


def test_mqtt_sink_integration_with_data_collection_manager() -> None:
    holder: dict[str, FakeMqttClient] = {}

    def factory(**kwargs: Any) -> FakeMqttClient:
        client = FakeMqttClient(**kwargs)
        holder["client"] = client
        return client

    pub = MqttPublisher(config=MqttConfig(publish_qos=1), client_factory=factory)
    pub.connect()
    sink = MqttMeasurementSink(publisher=pub, expected_source="simulation")

    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    provider = VirtualSimulatorProvider(sim)
    manager = DataCollectionManager(provider=provider, sink=sink)
    manager.start()

    res = manager.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))
    assert res.status == "ok"
    assert len(holder["client"].published) == 4
    assert all(
        msg["topic"].startswith("smarthome/energy/simulation/")
        and msg["topic"].endswith("/telemetry")
        for msg in holder["client"].published
    )
    pub.disconnect()
