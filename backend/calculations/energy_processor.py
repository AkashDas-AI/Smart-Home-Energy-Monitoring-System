"""Integration processor connecting Phase 4 power results to Phase 5 energy calculation.

Plugs cleanly into ``PowerCalculationSink`` via its existing ``result_callback``
without altering ``PowerCalculationSink``, ``DataCollectionManager``, or the
10-field MQTT measurement payload.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
import logging
from typing import Callable, Literal

from backend.calculations.energy_calculator import (
    EnergyCalculationError,
    EnergyCalculationResult,
    EnergyCalculator,
)
from backend.calculations.power_calculator import PowerCalculationResult
from backend.calculations.processor import PowerBatchResult

EnergyBatchStatus = Literal["ok", "partial", "failed"]


@dataclass(frozen=True)
class EnergyBatchResult:
    """Summary of energy integration results for one batch of power results."""

    results: tuple[EnergyCalculationResult, ...]
    skipped_count: int
    errors: tuple[tuple[str, str], ...]
    processed_count: int
    status: EnergyBatchStatus


class EnergyCalculationProcessor:
    """Processes Phase 4 ``PowerCalculationResult`` objects into energy results."""

    def __init__(
        self,
        calculator: EnergyCalculator | None = None,
        result_callback: Callable[[EnergyBatchResult], None] | None = None,
    ) -> None:
        self.calculator = calculator if calculator is not None else EnergyCalculator()
        self.result_callback = result_callback
        self.last_batch: EnergyBatchResult | None = None
        self.batches: list[EnergyBatchResult] = []
        self._logger = logging.getLogger(__name__)

    def process_one(self, measurement: PowerCalculationResult) -> EnergyCalculationResult:
        """Integrate a single validated ``PowerCalculationResult``."""
        return self.calculator.process(measurement)

    def process_batch(
        self,
        measurements: Iterable[PowerCalculationResult],
    ) -> EnergyBatchResult:
        """Integrate a batch of power results, preserving order and isolating errors."""
        results: list[EnergyCalculationResult] = []
        errors: list[tuple[str, str]] = []
        skipped_count = 0
        count = 0

        for measurement in measurements:
            count += 1
            device_id = (
                measurement.device_id
                if isinstance(measurement, PowerCalculationResult)
                else "<unknown>"
            )
            try:
                res = self.process_one(measurement)
                results.append(res)
                if res.status == "skipped":
                    skipped_count += 1
            except EnergyCalculationError as exc:
                msg = str(exc)
                errors.append((device_id, msg))
                self._logger.warning("Energy calculation failed for %s: %s", device_id, msg)

        if not errors:
            status: EnergyBatchStatus = "ok"
        elif results:
            status = "partial"
        else:
            status = "failed"

        batch_result = EnergyBatchResult(
            results=tuple(results),
            skipped_count=skipped_count,
            errors=tuple(errors),
            processed_count=count,
            status=status,
        )
        self.last_batch = batch_result
        self.batches.append(batch_result)

        if self.result_callback is not None:
            self.result_callback(batch_result)

        return batch_result

    def handle_power_batch(self, power_batch: PowerBatchResult) -> EnergyBatchResult:
        """Callback adapter for ``PowerCalculationSink.result_callback``.

        Only ``power_batch.results`` (valid power calculation outputs) are passed
        to ``EnergyCalculator``; failed power calculations never enter energy integration.
        """
        return self.process_batch(power_batch.results)

    def energy_snapshot(self) -> dict[str, float]:
        """Return a shallow copy of accumulated per-device energy (kWh)."""
        return self.calculator.energy_snapshot()
