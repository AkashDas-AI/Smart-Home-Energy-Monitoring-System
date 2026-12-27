"""MQTT communication and payload serialization package.

NOTE: Only broker-independent JSON serialization/deserialization is implemented
in Phase 3 Task 3. MQTT client publishing and subscribing are deferred to later
Phase 3 tasks.

Author: Akash Das
"""

from backend.mqtt.serialization import (
    SerializationError,
    deserialize_measurement,
    serialize_measurement,
    serialize_measurements,
)

__all__ = [
    "SerializationError",
    "deserialize_measurement",
    "serialize_measurement",
    "serialize_measurements",
]
