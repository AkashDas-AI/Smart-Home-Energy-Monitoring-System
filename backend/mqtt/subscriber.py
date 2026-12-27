"""Reusable Paho MQTT v2 subscriber and validated measurement receiver.

Reuses ``MqttConfig``, ``deserialize_measurement()``, and ``validate_measurement()``
without duplicating serialization or validation rules. No database or dashboard
logic is implemented here.

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import re
import threading
import time
from typing import Any, Callable

import paho.mqtt.client as mqtt

from backend.mqtt.client import MqttConfig, MqttError
from backend.mqtt.serialization import SerializationError, deserialize_measurement
from python_simulation.collection.collector import MeasurementSink
from python_simulation.sensors.measurement_validator import (
    ALLOWED_SOURCES,
    ValidationLimits,
    validate_measurement,
)

_SAFE_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def build_subscription_topic(
    topic_prefix: str = "smarthome/energy",
    source: str = "+",
    device_id: str = "+",
) -> str:
    """Build a scoped telemetry subscription topic filter.

    Default pattern: ``smarthome/energy/+/+/telemetry``.
    """
    prefix = topic_prefix.strip("/")
    if not prefix or "+" in prefix or "#" in prefix or "//" in prefix:
        raise ValueError(f"Invalid MQTT topic_prefix: {topic_prefix!r}")
    if source != "+" and source not in ALLOWED_SOURCES:
        raise ValueError(f"Invalid MQTT subscription source: {source!r}")
    if device_id != "+" and not _SAFE_DEVICE_ID_RE.match(device_id):
        raise ValueError(f"Invalid MQTT subscription device_id: {device_id!r}")
    return f"{prefix}/{source}/{device_id}/telemetry"


def parse_telemetry_topic(
    topic: str,
    topic_prefix: str = "smarthome/energy",
) -> tuple[str, str]:
    """Parse ``{topic_prefix}/{source}/{device_id}/telemetry`` into ``(source, device_id)``.

    Raises ``ValueError`` if the topic does not strictly match the expected structure.
    """
    if not isinstance(topic, str) or not topic or "+" in topic or "#" in topic:
        raise ValueError(f"Invalid MQTT topic: {topic!r}")
    prefix = topic_prefix.strip("/")
    expected_prefix_parts = prefix.split("/")
    parts = topic.split("/")
    if len(parts) != len(expected_prefix_parts) + 3:
        raise ValueError(f"Unexpected topic structure: {topic!r}")
    if parts[: len(expected_prefix_parts)] != expected_prefix_parts:
        raise ValueError(f"Topic prefix mismatch: {topic!r}")
    source, device_id, leaf = parts[len(expected_prefix_parts) :]
    if leaf != "telemetry":
        raise ValueError(f"Unexpected topic leaf segment: {leaf!r}")
    if source not in ALLOWED_SOURCES:
        raise ValueError(f"Invalid source in topic: {source!r}")
    if not _SAFE_DEVICE_ID_RE.match(device_id):
        raise ValueError(f"Invalid device_id in topic: {device_id!r}")
    return source, device_id


def _parse_ts(ts_str: str) -> datetime:
    return datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(timezone.utc)


@dataclass
class ReceiverStats:
    """In-memory activity counters for ``MeasurementReceiver``."""

    received_count: int = 0
    decoded_count: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    topic_mismatch_count: int = 0
    duplicate_count: int = 0
    out_of_order_count: int = 0
    processing_error_count: int = 0
    last_error: str | None = None


class MeasurementReceiver:
    """Processes incoming MQTT messages safely and delivers valid readings to a sink."""

    def __init__(
        self,
        sink: MeasurementSink | None = None,
        topic_prefix: str = "smarthome/energy",
        validation_limits: ValidationLimits | None = None,
    ) -> None:
        self.sink = sink
        self.topic_prefix = topic_prefix
        self.validation_limits = validation_limits
        self.stats = ReceiverStats()
        self._last_by_device: dict[str, dict[str, Any]] = {}
        self._logger = logging.getLogger(__name__)

    def _reject(self, message: str, *, mismatch: bool = False, duplicate: bool = False, out_of_order: bool = False, proc_error: bool = False) -> None:
        self.stats.rejected_count += 1
        if mismatch:
            self.stats.topic_mismatch_count += 1
        if duplicate:
            self.stats.duplicate_count += 1
        if out_of_order:
            self.stats.out_of_order_count += 1
        if proc_error:
            self.stats.processing_error_count += 1
        self.stats.last_error = message
        self._logger.warning("Rejected MQTT message: %s", message)

    def process_message(self, topic: str, payload: str | bytes) -> bool:
        """Validate, check topic/payload consistency, and forward one MQTT message.

        Returns ``True`` if accepted and delivered (or validated with no sink attached),
        ``False`` otherwise. Never raises on malformed messages.
        """
        self.stats.received_count += 1

        try:
            topic_source, topic_device_id = parse_telemetry_topic(
                topic,
                topic_prefix=self.topic_prefix,
            )
        except ValueError as exc:
            self._reject(str(exc))
            return False

        try:
            reading = deserialize_measurement(
                payload,
                limits=self.validation_limits,
            )
        except SerializationError as exc:
            self._reject(f"deserialization failed on {topic}: {exc}")
            return False

        self.stats.decoded_count += 1

        if reading["source"] != topic_source:
            self._reject(
                f"topic source '{topic_source}' != payload source '{reading['source']}'",
                mismatch=True,
            )
            return False

        if reading["device_id"] != topic_device_id:
            self._reject(
                f"topic device_id '{topic_device_id}' != payload device_id '{reading['device_id']}'",
                mismatch=True,
            )
            return False

        previous = self._last_by_device.get(topic_device_id)
        if previous is not None:
            curr_ts = _parse_ts(reading["timestamp"])
            prev_ts = _parse_ts(previous["timestamp"])
            if curr_ts == prev_ts:
                self._reject(
                    f"duplicate measurement timestamp {reading['timestamp']} for {topic_device_id}",
                    duplicate=True,
                )
                return False
            if curr_ts < prev_ts:
                self._reject(
                    f"out-of-order timestamp {reading['timestamp']} for {topic_device_id}",
                    out_of_order=True,
                )
                return False

            seq_check = validate_measurement(
                reading,
                limits=self.validation_limits,
                previous=previous,
                expected_source=topic_source,
            )
            if not seq_check.is_valid:
                self._reject(
                    f"sequence validation failed for {topic_device_id}: {'; '.join(seq_check.errors)}"
                )
                return False

        if self.sink is not None:
            try:
                self.sink.handle([reading])
            except Exception as exc:
                self._reject(
                    f"receiver sink error for {topic_device_id}: {exc}",
                    proc_error=True,
                )
                return False

        self._last_by_device[topic_device_id] = reading
        self.stats.accepted_count += 1
        return True


@dataclass(frozen=True)
class SubscriberConfig:
    """Subscriber-specific settings composing the existing ``MqttConfig``."""

    mqtt_config: MqttConfig
    topic_filter: str | None = None
    subscribe_qos: int = 1

    def __post_init__(self) -> None:
        if self.subscribe_qos not in (0, 1, 2):
            raise ValueError("subscribe_qos must be 0, 1, or 2.")
        resolved_topic = (
            build_subscription_topic(self.mqtt_config.topic_prefix)
            if self.topic_filter is None
            else self.topic_filter
        )
        if not resolved_topic or not resolved_topic.strip() or "#" in resolved_topic:
            raise ValueError(
                f"topic_filter must be non-empty and scoped without '#' wildcard: {resolved_topic!r}"
            )

    @property
    def resolved_topic_filter(self) -> str:
        """Return explicit topic filter or default scoped wildcard filter."""
        if self.topic_filter is not None:
            return self.topic_filter
        return build_subscription_topic(self.mqtt_config.topic_prefix)


class MqttSubscriber:
    """Reusable Paho MQTT v2 subscriber feeding a ``MeasurementReceiver``."""

    def __init__(
        self,
        config: SubscriberConfig,
        receiver: MeasurementReceiver,
        client_factory: Callable[..., Any] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.receiver = receiver
        self._sleep_fn = sleep_fn
        self._logger = logging.getLogger(__name__)
        self._connected_event = threading.Event()
        self._connected: bool = False
        self._subscribed: bool = False
        self._last_connect_rc: int | None = None

        mc = self.config.mqtt_config
        factory = client_factory if client_factory is not None else mqtt.Client
        self._client = factory(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=mc.client_id,
            clean_session=mc.clean_session,
            protocol=mqtt.MQTTv311,
        )

        if mc.username is not None:
            self._client.username_pw_set(mc.username, mc.password)
        if mc.tls_enabled:
            self._client.tls_set()

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    def _subscribe(self) -> bool:
        topic_filter = self.config.resolved_topic_filter
        try:
            result = self._client.subscribe(topic_filter, qos=self.config.subscribe_qos)
            rc = result[0] if isinstance(result, tuple) else result
            if int(rc) == mqtt.MQTT_ERR_SUCCESS:
                self._subscribed = True
                self._logger.info("Subscribed to MQTT topic filter: %s", topic_filter)
                return True
            self._subscribed = False
            self._logger.error(
                "MQTT subscription failed for %s (rc=%s)",
                topic_filter,
                rc,
            )
            return False
        except Exception as exc:
            self._subscribed = False
            self._logger.error("MQTT subscribe exception for %s: %s", topic_filter, exc)
            return False

    def _on_connect(
        self,
        client: Any,
        userdata: Any,
        flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        rc_val = int(getattr(reason_code, "value", reason_code))
        self._last_connect_rc = rc_val
        if rc_val == 0:
            self._connected = True
            self._subscribe()
        else:
            self._connected = False
            self._subscribed = False
            self._logger.error(
                "MQTT subscriber connection refused (reason_code=%s)",
                reason_code,
            )
        self._connected_event.set()

    def _on_disconnect(
        self,
        client: Any,
        userdata: Any,
        disconnect_flags: Any,
        reason_code: Any,
        properties: Any = None,
    ) -> None:
        self._connected = False
        self._subscribed = False
        self._connected_event.clear()
        self._logger.warning(
            "MQTT subscriber disconnected (reason_code=%s)",
            reason_code,
        )

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        self.receiver.process_message(msg.topic, msg.payload)

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def is_subscribed(self) -> bool:
        return self._subscribed

    def connect(self) -> None:
        """Connect to the broker and subscribe with bounded timeout."""
        mc = self.config.mqtt_config
        self._connected_event.clear()
        self._last_connect_rc = None
        try:
            self._client.connect(mc.broker_host, mc.broker_port, keepalive=mc.keepalive)
            self._client.loop_start()
        except Exception as exc:
            raise MqttError(f"MQTT subscriber connect failed: {exc}") from exc

        if not self._connected_event.wait(timeout=mc.connect_timeout):
            self._safe_stop_loop()
            raise MqttError(
                f"MQTT subscriber connection timed out after {mc.connect_timeout}s"
            )

        if not self._connected:
            self._safe_stop_loop()
            raise MqttError(
                f"MQTT subscriber connection refused (rc={self._last_connect_rc})"
            )

        if not self._subscribed:
            self.disconnect()
            raise MqttError("MQTT topic subscription failed")

    def reconnect(self) -> bool:
        """Attempt bounded reconnection and re-subscription."""
        mc = self.config.mqtt_config
        for attempt in range(1, mc.max_reconnect_attempts + 1):
            try:
                self._client.reconnect()
                self._connected_event.wait(timeout=mc.connect_timeout)
                if self._connected and self._subscribed:
                    return True
            except Exception as exc:
                self._logger.warning(
                    "MQTT subscriber reconnect attempt %d/%d failed: %s",
                    attempt,
                    mc.max_reconnect_attempts,
                    exc,
                )
            if attempt < mc.max_reconnect_attempts and mc.reconnect_delay_s > 0:
                self._sleep_fn(mc.reconnect_delay_s)
        return False

    def _safe_stop_loop(self) -> None:
        try:
            self._client.loop_stop()
        except Exception:
            pass

    def disconnect(self) -> None:
        """Cleanly disconnect and stop the subscriber network loop."""
        try:
            self._client.disconnect()
        except Exception as exc:
            self._logger.warning("Error during MQTT subscriber disconnect: %s", exc)
        finally:
            self._safe_stop_loop()
            self._connected = False
            self._subscribed = False
            self._connected_event.clear()
