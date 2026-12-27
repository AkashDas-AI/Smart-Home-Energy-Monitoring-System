"""Configurable Paho MQTT v2 publisher and collection sink adapter.

Uses ``paho-mqtt`` v2 (``CallbackAPIVersion.VERSION2``) and reuses the existing
``serialize_measurement()`` serializer from ``backend.mqtt.serialization``.

No database or dashboard logic is implemented here.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import logging
import os
import re
import threading
import time
from typing import Any, Callable

import paho.mqtt.client as mqtt

from backend.mqtt.serialization import SerializationError, serialize_measurement
from python_simulation.sensors.measurement_validator import (
    ALLOWED_SOURCES,
    ValidationLimits,
)

_SAFE_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class MqttError(RuntimeError):
    """Raised when MQTT connection, reconnection, or publishing fails."""


def build_telemetry_topic(
    source: str,
    device_id: str,
    topic_prefix: str = "smarthome/energy",
) -> str:
    """Build a safe, validated MQTT telemetry topic matching the project spec.

    Format: ``{topic_prefix}/{source}/{device_id}/telemetry``
    """
    if source not in ALLOWED_SOURCES:
        raise ValueError(f"Invalid MQTT topic source: {source!r}")
    if not isinstance(device_id, str) or not _SAFE_DEVICE_ID_RE.match(device_id):
        raise ValueError(
            f"Invalid device_id for MQTT topic (allowed [A-Za-z0-9._-]): {device_id!r}"
        )
    prefix = topic_prefix.strip("/")
    if not prefix or "+" in prefix or "#" in prefix or "//" in prefix:
        raise ValueError(f"Invalid MQTT topic_prefix: {topic_prefix!r}")
    return f"{prefix}/{source}/{device_id}/telemetry"


def _parse_bool_env(value: str | None, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class MqttConfig:
    """Validated MQTT broker and publisher configuration."""

    broker_host: str = "localhost"
    broker_port: int = 1883
    client_id: str = "smarthome-energy-publisher"
    keepalive: int = 60
    connect_timeout: float = 5.0
    publish_qos: int = 1
    topic_prefix: str = "smarthome/energy"
    clean_session: bool = True
    username: str | None = None
    password: str | None = None
    tls_enabled: bool = False
    max_reconnect_attempts: int = 3
    reconnect_delay_s: float = 0.5

    def __post_init__(self) -> None:
        if not self.broker_host or not self.broker_host.strip():
            raise ValueError("broker_host must be a non-empty string.")
        if not (1 <= self.broker_port <= 65535):
            raise ValueError("broker_port must be between 1 and 65535.")
        if not self.client_id or not self.client_id.strip():
            raise ValueError("client_id must be a non-empty string.")
        if self.keepalive < 1:
            raise ValueError("keepalive must be at least 1 second.")
        if self.connect_timeout <= 0:
            raise ValueError("connect_timeout must be greater than 0.")
        if self.publish_qos not in (0, 1, 2):
            raise ValueError("publish_qos must be 0, 1, or 2.")
        prefix = self.topic_prefix.strip("/")
        if not prefix or "+" in prefix or "#" in prefix or "//" in prefix:
            raise ValueError("topic_prefix must be valid and contain no wildcards.")
        if self.max_reconnect_attempts < 0:
            raise ValueError("max_reconnect_attempts must be non-negative.")
        if self.reconnect_delay_s < 0:
            raise ValueError("reconnect_delay_s must be non-negative.")

    @classmethod
    def from_env(cls) -> "MqttConfig":
        """Build an ``MqttConfig`` from environment variables without hardcoding secrets."""
        username = os.getenv("MQTT_USERNAME") or None
        password = os.getenv("MQTT_PASSWORD") or None
        return cls(
            broker_host=os.getenv("MQTT_HOST", "localhost"),
            broker_port=int(os.getenv("MQTT_PORT", "1883")),
            client_id=os.getenv("MQTT_CLIENT_ID", "smarthome-energy-publisher"),
            keepalive=int(os.getenv("MQTT_KEEPALIVE", "60")),
            connect_timeout=float(os.getenv("MQTT_CONNECT_TIMEOUT", "5.0")),
            publish_qos=int(os.getenv("MQTT_PUBLISH_QOS", "1")),
            topic_prefix=os.getenv("MQTT_TOPIC_PREFIX", "smarthome/energy"),
            clean_session=_parse_bool_env(os.getenv("MQTT_CLEAN_SESSION"), True),
            username=username,
            password=password,
            tls_enabled=_parse_bool_env(os.getenv("MQTT_TLS_ENABLED"), False),
        )


@dataclass(frozen=True)
class PublishResult:
    """Outcome of publishing one electrical measurement over MQTT."""

    success: bool
    topic: str
    payload: str
    rc: int | None = None
    error: str | None = None


class MqttPublisher:
    """Reusable Paho MQTT v2 client for publishing validated energy measurements."""

    def __init__(
        self,
        config: MqttConfig | None = None,
        client_factory: Callable[..., Any] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config if config is not None else MqttConfig()
        self._sleep_fn = sleep_fn
        self._logger = logging.getLogger(__name__)
        self._connected_event = threading.Event()
        self._connected: bool = False
        self._last_connect_rc: int | None = None

        factory = client_factory if client_factory is not None else mqtt.Client
        self._client = factory(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=self.config.client_id,
            clean_session=self.config.clean_session,
            protocol=mqtt.MQTTv311,
        )

        if self.config.username is not None:
            # Never log credentials.
            self._client.username_pw_set(self.config.username, self.config.password)
        if self.config.tls_enabled:
            self._client.tls_set()

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect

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
            self._logger.info(
                "Connected to MQTT broker %s:%d as %s",
                self.config.broker_host,
                self.config.broker_port,
                self.config.client_id,
            )
        else:
            self._connected = False
            self._logger.error(
                "MQTT connection refused by broker %s:%d (reason_code=%s)",
                self.config.broker_host,
                self.config.broker_port,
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
        self._connected_event.clear()
        self._logger.warning(
            "Disconnected from MQTT broker %s:%d (reason_code=%s)",
            self.config.broker_host,
            self.config.broker_port,
            reason_code,
        )

    @property
    def is_connected(self) -> bool:
        """Return True if the client currently reports an active broker connection."""
        return self._connected

    def connect(self) -> None:
        """Connect to the configured MQTT broker with bounded timeout."""
        self._connected_event.clear()
        self._last_connect_rc = None
        try:
            self._client.connect(
                self.config.broker_host,
                self.config.broker_port,
                keepalive=self.config.keepalive,
            )
            self._client.loop_start()
        except Exception as exc:
            self._logger.error(
                "Failed to connect to MQTT broker %s:%d: %s",
                self.config.broker_host,
                self.config.broker_port,
                exc,
            )
            raise MqttError(f"MQTT connect failed: {exc}") from exc

        if not self._connected_event.wait(timeout=self.config.connect_timeout):
            self._safe_stop_loop()
            self._logger.error(
                "MQTT connection timeout after %.1fs for %s:%d",
                self.config.connect_timeout,
                self.config.broker_host,
                self.config.broker_port,
            )
            raise MqttError(
                f"MQTT connection timed out after {self.config.connect_timeout}s"
            )

        if not self._connected:
            self._safe_stop_loop()
            raise MqttError(
                f"MQTT connection refused (rc={self._last_connect_rc})"
            )

    def reconnect(self) -> bool:
        """Attempt bounded reconnection to the broker. Returns True on success."""
        for attempt in range(1, self.config.max_reconnect_attempts + 1):
            try:
                self._client.reconnect()
                self._connected_event.wait(timeout=self.config.connect_timeout)
                if self._connected:
                    self._logger.info("MQTT reconnected on attempt %d", attempt)
                    return True
            except Exception as exc:
                self._logger.warning(
                    "MQTT reconnect attempt %d/%d failed: %s",
                    attempt,
                    self.config.max_reconnect_attempts,
                    exc,
                )
            if attempt < self.config.max_reconnect_attempts and self.config.reconnect_delay_s > 0:
                self._sleep_fn(self.config.reconnect_delay_s)
        return False

    def _safe_stop_loop(self) -> None:
        try:
            self._client.loop_stop()
        except Exception:
            pass

    def disconnect(self) -> None:
        """Disconnect cleanly and stop the MQTT network loop."""
        try:
            self._client.disconnect()
        except Exception as exc:
            self._logger.warning("Error during MQTT disconnect: %s", exc)
        finally:
            self._safe_stop_loop()
            self._connected = False
            self._connected_event.clear()

    def publish_measurement(
        self,
        measurement: Mapping[str, Any],
        limits: ValidationLimits | None = None,
        expected_source: str | None = None,
    ) -> PublishResult:
        """Validate/serialize one measurement and publish it to its device topic."""
        # Reuse existing serializer (validates schema, numeric rules, unexpected keys).
        payload = serialize_measurement(
            measurement,
            limits=limits,
            expected_source=expected_source,
        )
        topic = build_telemetry_topic(
            source=str(measurement["source"]),
            device_id=str(measurement["device_id"]),
            topic_prefix=self.config.topic_prefix,
        )

        if not self._connected:
            return PublishResult(
                success=False,
                topic=topic,
                payload=payload,
                rc=mqtt.MQTT_ERR_NO_CONN,
                error="MQTT client is not connected",
            )

        try:
            info = self._client.publish(
                topic=topic,
                payload=payload,
                qos=self.config.publish_qos,
                retain=False,
            )
        except Exception as exc:
            self._logger.error("MQTT publish exception on %s: %s", topic, exc)
            return PublishResult(
                success=False,
                topic=topic,
                payload=payload,
                rc=None,
                error=str(exc),
            )

        rc = int(getattr(info, "rc", mqtt.MQTT_ERR_UNKNOWN))
        if rc != mqtt.MQTT_ERR_SUCCESS:
            error_msg = f"MQTT publish failed (rc={rc})"
            self._logger.error("%s on topic %s", error_msg, topic)
            return PublishResult(
                success=False,
                topic=topic,
                payload=payload,
                rc=rc,
                error=error_msg,
            )

        return PublishResult(success=True, topic=topic, payload=payload, rc=rc)

    def publish_measurements(
        self,
        measurements: Iterable[Mapping[str, Any]],
        limits: ValidationLimits | None = None,
        expected_source: str | None = None,
    ) -> list[PublishResult]:
        """Publish multiple validated measurements, each to its device-specific topic."""
        return [
            self.publish_measurement(
                measurement,
                limits=limits,
                expected_source=expected_source,
            )
            for measurement in measurements
        ]


class MqttMeasurementSink:
    """Adapter connecting ``DataCollectionManager`` to ``MqttPublisher``."""

    def __init__(
        self,
        publisher: MqttPublisher,
        limits: ValidationLimits | None = None,
        expected_source: str | None = None,
    ) -> None:
        self.publisher = publisher
        self.limits = limits
        self.expected_source = expected_source
        self.last_results: list[PublishResult] = []

    def handle(self, readings: list[dict[str, Any]]) -> None:
        """Publish validated readings and raise ``MqttError`` on any failure."""
        try:
            results = self.publisher.publish_measurements(
                readings,
                limits=self.limits,
                expected_source=self.expected_source,
            )
        except SerializationError as exc:
            raise MqttError(f"failed to serialize reading for MQTT: {exc}") from exc

        self.last_results = results
        failures = [res for res in results if not res.success]
        if failures:
            details = "; ".join(f"{r.topic}: {r.error}" for r in failures)
            raise MqttError(f"MQTT publish failed for {len(failures)} reading(s): {details}")
