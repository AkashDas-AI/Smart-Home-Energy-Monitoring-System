"""Configurable multi-device data collection manager.

Coordinates measurement acquisition from a ``SensorDataProvider``, validates
readings using the existing Phase 2 validator, tracks per-device history for
energy/timestamp checks, and hands validated batches off to a ``MeasurementSink``.

No JSON serialization, MQTT publishing, database storage, or dashboard logic
is implemented here.

Author: Akash Das
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import time
from typing import Any, Callable, Literal, Protocol

from python_simulation.collection.provider import SensorDataProvider
from python_simulation.sensors.measurement_validator import (
    ValidationLimits,
    validate_measurement,
)

InvalidReadingPolicy = Literal["skip", "stop_cycle"]
CollectionStatus = Literal["ok", "partial", "failed", "stopped"]

_ALLOWED_POLICIES: tuple[str, ...] = ("skip", "stop_cycle")
_ALLOWED_LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


@dataclass(frozen=True)
class CollectionConfig:
    """Validated configuration options for ``DataCollectionManager``."""

    interval_s: float = 2.0
    enabled_devices: tuple[str, ...] | None = None
    max_consecutive_failures: int = 5
    invalid_reading_policy: InvalidReadingPolicy = "skip"
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if self.interval_s <= 0:
            raise ValueError("interval_s must be greater than 0.")
        if self.max_consecutive_failures < 1:
            raise ValueError("max_consecutive_failures must be at least 1.")
        if self.invalid_reading_policy not in _ALLOWED_POLICIES:
            raise ValueError(
                f"invalid_reading_policy must be one of {_ALLOWED_POLICIES}."
            )
        if self.log_level.upper() not in _ALLOWED_LOG_LEVELS:
            raise ValueError(f"log_level must be one of {_ALLOWED_LOG_LEVELS}.")
        if self.enabled_devices is not None:
            if len(self.enabled_devices) == 0:
                raise ValueError("enabled_devices must not be empty when specified.")
            if any(not isinstance(d, str) or not d.strip() for d in self.enabled_devices):
                raise ValueError("enabled_devices entries must be non-empty strings.")
            if len(set(self.enabled_devices)) != len(self.enabled_devices):
                raise ValueError("enabled_devices must not contain duplicate IDs.")


@dataclass
class CollectionResult:
    """Outcome summary produced by one collection cycle."""

    cycle_timestamp: str
    collected_count: int = 0
    valid_readings: list[dict[str, Any]] = field(default_factory=list)
    rejected_readings: list[tuple[str, tuple[str, ...]]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    consecutive_failures: int = 0
    status: CollectionStatus = "ok"


class MeasurementSink(Protocol):
    """Generic downstream handoff interface for validated measurement batches."""

    def handle(self, readings: list[dict[str, Any]]) -> None:
        """Consume a list of validated electrical measurement dictionaries."""
        ...


class InMemorySink:
    """Simple in-memory sink useful for testing and pre-MQTT inspection."""

    def __init__(self) -> None:
        self.batches: list[list[dict[str, Any]]] = []

    def handle(self, readings: list[dict[str, Any]]) -> None:
        """Store a shallow copy of each received batch."""
        self.batches.append(list(readings))

    @property
    def all_readings(self) -> list[dict[str, Any]]:
        """Return a flat list of all accepted readings."""
        return [item for batch in self.batches for item in batch]


class DataCollectionManager:
    """Coordinates periodic acquisition, validation, and handoff of readings.

    Failure-counting policy:
    - ``"ok"`` and ``"partial"`` cycles (at least one valid reading collected and
      delivered without provider/sink failure) reset ``consecutive_failures`` to ``0``.
    - ``"failed"`` cycles (provider error, sink error, aborted cycle under
      ``"stop_cycle"``, or zero valid readings delivered) increment
      ``consecutive_failures``. Reaching ``max_consecutive_failures`` stops the
      session cleanly.
    """

    def __init__(
        self,
        provider: SensorDataProvider,
        config: CollectionConfig | None = None,
        sink: MeasurementSink | None = None,
        validation_limits: ValidationLimits | None = None,
    ) -> None:
        self.provider = provider
        self.config = config if config is not None else CollectionConfig()
        self.sink = sink
        self.validation_limits = validation_limits
        self._logger = logging.getLogger(__name__)
        self._logger.setLevel(getattr(logging, self.config.log_level.upper()))

        self._validate_selected_devices()
        self._previous_by_device: dict[str, dict[str, Any]] = {}
        self._consecutive_failures: int = 0
        self._running: bool = False

    def _validate_selected_devices(self) -> None:
        if self.config.enabled_devices is None:
            return
        available = set(self.provider.list_devices())
        unknown = [d for d in self.config.enabled_devices if d not in available]
        if unknown:
            raise ValueError(
                f"Unknown device IDs in enabled_devices: {', '.join(unknown)}"
            )

    @property
    def is_running(self) -> bool:
        """Return True when the collection session is active."""
        return self._running

    @property
    def consecutive_failures(self) -> int:
        """Current count of consecutive failed collection cycles."""
        return self._consecutive_failures

    def start(self) -> None:
        """Start a collection session and reset the failure counter."""
        self._validate_selected_devices()
        self._consecutive_failures = 0
        self._running = True

    def stop(self) -> None:
        """Stop the active collection session cleanly."""
        self._running = False

    def _record_failure(self, result: CollectionResult, message: str) -> CollectionResult:
        result.errors.append(message)
        self._consecutive_failures += 1
        result.consecutive_failures = self._consecutive_failures
        result.status = "failed"
        self._logger.error(message)
        if self._consecutive_failures >= self.config.max_consecutive_failures:
            self._running = False
            self._logger.error(
                "Collection session stopped after %d consecutive failures.",
                self._consecutive_failures,
            )
        return result

    def collect_once(self, timestamp: datetime | None = None) -> CollectionResult:
        """Execute a single collection, validation, and handoff cycle."""
        ts_utc = (
            datetime.now(timezone.utc)
            if timestamp is None
            else timestamp.astimezone(timezone.utc)
            if timestamp.tzinfo is not None
            else None
        )
        if ts_utc is None:
            raise ValueError("timestamp must be timezone-aware (UTC).")

        iso_ts = ts_utc.isoformat().replace("+00:00", "Z")
        result = CollectionResult(
            cycle_timestamp=iso_ts,
            consecutive_failures=self._consecutive_failures,
        )

        if not self._running:
            result.status = "stopped"
            result.errors.append("collection session is not running")
            return result

        try:
            raw_readings = self.provider.collect(ts_utc)
        except Exception as exc:
            return self._record_failure(result, f"provider error: {exc}")

        if self.config.enabled_devices is not None:
            enabled_set = set(self.config.enabled_devices)
            filtered = [r for r in raw_readings if r.get("device_id") in enabled_set]
            seen_ids = {r.get("device_id") for r in filtered}
            missing = [d for d in self.config.enabled_devices if d not in seen_ids]
            for device_id in missing:
                msg = f"enabled device unavailable in cycle: {device_id}"
                result.errors.append(msg)
                self._logger.warning(msg)
            batch = filtered
        else:
            batch = raw_readings

        result.collected_count = len(batch)
        expected_source = self.provider.source_name()
        aborted = False

        for reading in batch:
            device_id = str(reading.get("device_id", "<unknown>"))
            previous = self._previous_by_device.get(device_id)
            validation = validate_measurement(
                reading,
                limits=self.validation_limits,
                previous=previous,
                expected_source=expected_source,
            )
            if validation.is_valid:
                result.valid_readings.append(reading)
            else:
                result.rejected_readings.append((device_id, validation.errors))
                self._logger.warning(
                    "Rejected reading for %s: %s",
                    device_id,
                    "; ".join(validation.errors),
                )
                if self.config.invalid_reading_policy == "stop_cycle":
                    aborted = True
                    break

        if aborted:
            return self._record_failure(
                result,
                "cycle aborted due to invalid_reading_policy='stop_cycle'",
            )

        if not result.valid_readings:
            return self._record_failure(
                result,
                "no valid readings collected in cycle",
            )

        if self.sink is not None:
            try:
                self.sink.handle(result.valid_readings)
            except Exception as exc:
                return self._record_failure(result, f"sink error: {exc}")

        for reading in result.valid_readings:
            self._previous_by_device[reading["device_id"]] = reading

        self._consecutive_failures = 0
        result.consecutive_failures = 0
        if result.rejected_readings or result.errors:
            result.status = "partial"
        else:
            result.status = "ok"
        return result

    def run(
        self,
        max_cycles: int | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
        clock_fn: Callable[[], datetime] | None = None,
    ) -> list[CollectionResult]:
        """Run a controlled collection session until stopped or ``max_cycles`` completes."""
        if max_cycles is not None and max_cycles < 1:
            raise ValueError("max_cycles must be at least 1 when specified.")

        now_fn = clock_fn if clock_fn is not None else (lambda: datetime.now(timezone.utc))
        results: list[CollectionResult] = []
        self.start()

        while self._running:
            cycle_start = monotonic_fn()
            result = self.collect_once(timestamp=now_fn())
            results.append(result)

            if max_cycles is not None and len(results) >= max_cycles:
                self.stop()
                break

            if not self._running:
                break

            elapsed = monotonic_fn() - cycle_start
            wait_s = max(self.config.interval_s - elapsed, 0.0)
            if wait_s > 0.0:
                sleep_fn(wait_s)

        return results
