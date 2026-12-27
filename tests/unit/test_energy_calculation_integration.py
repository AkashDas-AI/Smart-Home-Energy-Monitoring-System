"""Unit tests for integrating Phase 5 energy calculation with data collection.

Author: Akash Das
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json

import pytest

from backend.calculations import (
    EnergyBatchResult,
    EnergyCalculationProcessor,
    EnergyCalculator,
    PowerCalculationResult,
    PowerCalculationSink,
)
from backend.mqtt import serialize_measurement
from python_simulation.collection import (
    DataCollectionManager,
    InMemorySink,
    VirtualSimulatorProvider,
)
from python_simulation.sensors import SimulationConfig
from python_simulation.sensors.measurement_validator import REQUIRED_FIELDS
from python_simulation.simulator import VirtualHomeSimulator


def _power_result(
    device_id: str,
    timestamp: str,
    active_power_w: float,
) -> PowerCalculationResult:
    return PowerCalculationResult(
        device_id=device_id,
        timestamp=timestamp,
        source="simulation",
        voltage_v=230.0,
        current_a=active_power_w / 230.0 if active_power_w > 0 else 0.0,
        reported_active_power_w=active_power_w,
        active_power_w=active_power_w,
        apparent_power_va=active_power_w,
        reactive_power_var=0.0,
        power_factor=1.0 if active_power_w > 0 else 0.0,
        frequency_hz=50.0,
        power_difference_w=0.0,
        status="ok",
        warnings=(),
    )


def test_single_and_multi_device_batch_processing() -> None:
    processor = EnergyCalculationProcessor(
        calculator=EnergyCalculator(max_integration_gap_s=3600.0)
    )
    p1 = _power_result("d1", "2026-12-27T09:00:00Z", 1000.0)
    p2 = _power_result("d2", "2026-12-27T09:00:00Z", 500.0)
    snap1 = deepcopy(p1)

    b1 = processor.process_batch([p1, p2])
    assert b1.status == "ok"
    assert b1.processed_count == 2
    assert b1.skipped_count == 0
    assert [r.device_id for r in b1.results] == ["d1", "d2"]
    assert all(r.status == "initialized" for r in b1.results)
    assert p1 == snap1

    b2 = processor.process_batch(
        [
            _power_result("d1", "2026-12-27T10:00:00Z", 1000.0),
            _power_result("d2", "2026-12-27T09:30:00Z", 500.0),
        ]
    )
    assert b2.status == "ok"
    assert b2.results[0].delta_energy_kwh == pytest.approx(1.0)
    assert b2.results[1].delta_energy_kwh == pytest.approx(0.25)

    snap = processor.energy_snapshot()
    snap["d1"] = 999.0
    assert processor.calculator.get_energy("d1") == pytest.approx(1.0)


def test_empty_batch_and_skipped_and_partial_errors() -> None:
    callbacks: list[EnergyBatchResult] = []
    processor = EnergyCalculationProcessor(
        calculator=EnergyCalculator(max_integration_gap_s=60.0),
        result_callback=callbacks.append,
    )

    empty = processor.process_batch([])
    assert empty.status == "ok"
    assert empty.processed_count == 0
    assert len(callbacks) == 1

    # Initialize d1
    processor.process_batch([_power_result("d1", "2026-12-27T09:00:00Z", 1000.0)])

    # Batch with duplicate d1 (skipped), invalid power d2 (error), and new valid d3
    mixed = processor.process_batch(
        [
            _power_result("d1", "2026-12-27T09:00:00Z", 1000.0),
            _power_result("d2", "2026-12-27T09:00:00Z", -100.0),
            _power_result("d3", "2026-12-27T09:00:00Z", 200.0),
        ]
    )
    assert mixed.status == "partial"
    assert mixed.skipped_count == 1
    assert len(mixed.errors) == 1
    assert mixed.errors[0][0] == "d2"
    assert [r.device_id for r in mixed.results] == ["d1", "d3"]


def test_full_pipeline_with_power_sink_and_mqtt_compatibility() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    downstream = InMemorySink()
    energy_processor = EnergyCalculationProcessor()
    power_sink = PowerCalculationSink(
        downstream=downstream,
        result_callback=energy_processor.handle_power_batch,
    )
    manager = DataCollectionManager(
        provider=VirtualSimulatorProvider(sim),
        sink=power_sink,
    )
    manager.start()

    t0 = datetime(2026, 12, 27, 9, 0, 0, tzinfo=timezone.utc)
    r1 = manager.collect_once(t0)
    r2 = manager.collect_once(t0 + timedelta(seconds=10))
    assert r1.status == "ok"
    assert r2.status == "ok"

    assert len(energy_processor.batches) == 2
    assert all(r.status == "initialized" for r in energy_processor.batches[0].results)
    assert all(r.status == "integrated" for r in energy_processor.batches[1].results)
    assert energy_processor.calculator.get_energy("sim-electric-heater-01") > 0.0

    # Original readings reach downstream sink unchanged with exact 10-field MQTT schema
    for reading in downstream.all_readings:
        assert tuple(reading.keys()) == REQUIRED_FIELDS
        payload = serialize_measurement(reading, expected_source="simulation")
        assert tuple(json.loads(payload).keys()) == REQUIRED_FIELDS
