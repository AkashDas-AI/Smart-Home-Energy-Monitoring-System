"""Unit tests for integrating power calculations with data collection.

Author: Akash Das
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json

import pytest

from backend.calculations import (
    PowerBatchResult,
    PowerCalculationProcessor,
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


def _sample_reading(
    device_id: str,
    voltage_v: float = 230.0,
    current_a: float = 5.0,
    power_factor: float = 0.9,
) -> dict:
    active_power_w = round(voltage_v * current_a * power_factor, 3)
    return {
        "device_id": device_id,
        "timestamp": "2026-12-27T07:30:00Z",
        "voltage_v": voltage_v,
        "current_a": current_a,
        "active_power_w": active_power_w,
        "energy_kwh": 0.1,
        "power_factor": power_factor,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": "simulation",
    }


def test_single_and_multi_measurement_processing_preserves_order() -> None:
    processor = PowerCalculationProcessor()
    r1 = _sample_reading("d1", voltage_v=230.0, current_a=1.0, power_factor=1.0)
    r2 = _sample_reading("d2", voltage_v=230.0, current_a=5.0, power_factor=0.9)
    snap1, snap2 = deepcopy(r1), deepcopy(r2)

    single = processor.process_one(r1)
    assert single.device_id == "d1"
    assert single.active_power_w == pytest.approx(230.0)
    assert r1 == snap1

    batch = processor.process_batch([r1, r2])
    assert batch.status == "ok"
    assert batch.processed_count == 2
    assert batch.errors == ()
    assert [res.device_id for res in batch.results] == ["d1", "d2"]
    assert batch.results[1].active_power_w == pytest.approx(1035.0)
    assert batch.results[1].apparent_power_va == pytest.approx(1150.0)
    assert r1 == snap1
    assert r2 == snap2


def test_empty_batch_and_repeated_processing() -> None:
    processor = PowerCalculationProcessor()
    empty = processor.process_batch([])
    assert empty.status == "ok"
    assert empty.processed_count == 0
    assert empty.results == ()
    assert empty.errors == ()

    reading = _sample_reading("d1")
    b1 = processor.process_batch([reading])
    b2 = processor.process_batch([reading])
    assert b1 == b2


def test_calculation_failure_isolated_and_original_reading_forwarded() -> None:
    bad = _sample_reading("bad-device")
    bad["power_factor"] = 1.5  # invalid for calculate_power
    good = _sample_reading("good-device", current_a=2.0, power_factor=0.8)
    bad_snapshot = deepcopy(bad)
    good_snapshot = deepcopy(good)

    captured_callbacks: list[PowerBatchResult] = []
    downstream = InMemorySink()
    sink = PowerCalculationSink(
        downstream=downstream,
        result_callback=captured_callbacks.append,
    )

    sink.handle([bad, good])

    assert sink.last_batch is not None
    assert sink.last_batch.status == "partial"
    assert len(sink.last_batch.errors) == 1
    assert sink.last_batch.errors[0][0] == "bad-device"
    assert len(sink.last_batch.results) == 1
    assert sink.last_batch.results[0].device_id == "good-device"
    assert len(captured_callbacks) == 1

    # Original readings are forwarded unchanged
    assert downstream.all_readings == [bad_snapshot, good_snapshot]


def test_integration_with_data_collection_and_mqtt_serialization() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    provider = VirtualSimulatorProvider(sim)
    downstream = InMemorySink()
    calc_sink = PowerCalculationSink(downstream=downstream)

    manager = DataCollectionManager(provider=provider, sink=calc_sink)
    manager.start()

    t0 = datetime(2026, 12, 27, 7, 30, 0, tzinfo=timezone.utc)
    res1 = manager.collect_once(t0)
    res2 = manager.collect_once(t0 + timedelta(seconds=2))

    assert res1.status == "ok"
    assert res2.status == "ok"
    assert len(calc_sink.batches) == 2
    assert calc_sink.last_batch is not None
    assert calc_sink.last_batch.status == "ok"
    assert len(calc_sink.last_batch.results) == 4
    assert len({r.device_id for r in calc_sink.last_batch.results}) == 4

    # Downstream original readings preserve exact 10-field MQTT schema
    for original in downstream.all_readings:
        assert tuple(original.keys()) == REQUIRED_FIELDS
        payload = serialize_measurement(original, expected_source="simulation")
        assert tuple(json.loads(payload).keys()) == REQUIRED_FIELDS
