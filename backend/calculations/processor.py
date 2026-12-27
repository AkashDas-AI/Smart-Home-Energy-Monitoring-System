"""Integration processor connecting validated measurements to power calculations.

Wraps the existing ``calculate_power()`` engine without duplicating formulas or
mutating original 10-field measurement payloads destined for MQTT transport.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import logging
from typing import Any, Callable, Literal

from backend.calculations.power_calculator import (
    DEFAULT_ABS_TOLERANCE_W,
    DEFAULT_REL_TOLERANCE,
    PowerCalculationError,
    PowerCalculationResult,
    calculate_power,
)
from python_simulation.collection.collector import MeasurementSink

BatchStatus = Literal["ok", "partial", "failed"]


@dataclass(frozen=True)
class PowerBatchResult:
    """Summary of power calculations performed for a batch of measurements."""

    results: tuple[PowerCalculationResult, ...]
    errors: tuple[tuple[str, str], ...]
    processed_count: int
    status: BatchStatus


class PowerCalculationProcessor:
    """Processes validated measurement dicts into ``PowerCalculationResult`` objects."""

    def __init__(
        self,
        *,
        abs_tolerance_w: float = DEFAULT_ABS_TOLERANCE_W,
        rel_tolerance: float = DEFAULT_REL_TOLERANCE,
    ) -> None:
        self.abs_tolerance_w = abs_tolerance_w
        self.rel_tolerance = rel_tolerance
        self._logger = logging.getLogger(__name__)

    def process_one(self, measurement: Mapping[str, Any]) -> PowerCalculationResult:
        """Calculate power for one measurement without mutating it."""
        return calculate_power(
            measurement,
            abs_tolerance_w=self.abs_tolerance_w,
            rel_tolerance=self.rel_tolerance,
        )

    def process_batch(
        self,
        measurements: Iterable[Mapping[str, Any]],
    ) -> PowerBatchResult:
        """Process a batch of measurements, preserving order and isolating errors."""
        results: list[PowerCalculationResult] = []
        errors: list[tuple[str, str]] = []
        count = 0

        for measurement in measurements:
            count += 1
            device_id = (
                str(measurement.get("device_id", "<unknown>"))
                if isinstance(measurement, Mapping)
                else "<unknown>"
            )
            try:
                results.append(self.process_one(measurement))
            except PowerCalculationError as exc:
                error_msg = str(exc)
                errors.append((device_id, error_msg))
                self._logger.warning(
                    "Power calculation failed for %s: %s",
                    device_id,
                    error_msg,
                )

        if not errors:
            status: BatchStatus = "ok"
        elif results:
            status = "partial"
        else:
            status = "failed"

        return PowerBatchResult(
            results=tuple(results),
            errors=tuple(errors),
            processed_count=count,
            status=status,
        )


class PowerCalculationSink:
    """``MeasurementSink`` wrapper exposing derived power results separately.

    Forwards the **original, unmodified** measurement batch to an optional
    downstream sink (e.g., ``MqttMeasurementSink`` or ``InMemorySink``) even if
    a power calculation error occurs, ensuring valid MQTT measurements are never
    altered or silently dropped.
    """

    def __init__(
        self,
        processor: PowerCalculationProcessor | None = None,
        downstream: MeasurementSink | None = None,
        result_callback: Callable[[PowerBatchResult], None] | None = None,
    ) -> None:
        self.processor = processor if processor is not None else PowerCalculationProcessor()
        self.downstream = downstream
        self.result_callback = result_callback
        self.batches: list[PowerBatchResult] = []
        self.last_batch: PowerBatchResult | None = None

    def handle(self, readings: list[dict[str, Any]]) -> None:
        """Compute power results separately and forward original readings unchanged."""
        batch_result = self.processor.process_batch(readings)
        self.last_batch = batch_result
        self.batches.append(batch_result)

        if self.result_callback is not None:
            self.result_callback(batch_result)

        if self.downstream is not None:
            self.downstream.handle(readings)
