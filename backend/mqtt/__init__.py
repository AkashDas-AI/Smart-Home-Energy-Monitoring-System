"""MQTT communication and payload serialization package.

Implements broker-independent JSON serialization/deserialization (Phase 3 Task 3)
and the configurable Paho MQTT v2 publisher and collection sink adapter
(Phase 3 Task 4). No database or dashboard logic is implemented here.

Author: Akash Das
"""

from backend.mqtt.client import (
    MqttConfig,
    MqttError,
    MqttMeasurementSink,
    MqttPublisher,
    PublishResult,
    build_telemetry_topic,
)
from backend.mqtt.subscriber import (
    MeasurementReceiver,
    MqttSubscriber,
    ReceiverStats,
    SubscriberConfig,
    build_subscription_topic,
    parse_telemetry_topic,
)
from backend.mqtt.serialization import (
    SerializationError,
    deserialize_measurement,
    serialize_measurement,
    serialize_measurements,
)

__all__ = [
    "MeasurementReceiver",
    "MqttConfig",
    "MqttError",
    "MqttMeasurementSink",
    "MqttPublisher",
    "MqttSubscriber",
    "PublishResult",
    "ReceiverStats",
    "SerializationError",
    "SubscriberConfig",
    "build_subscription_topic",
    "build_telemetry_topic",
    "deserialize_measurement",
    "parse_telemetry_topic",
    "serialize_measurement",
    "serialize_measurements",
]
