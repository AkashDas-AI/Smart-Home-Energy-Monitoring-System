"""Unit tests for the Phase 3 data collection engine.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from python_simulation.collection import (
    CollectionConfig,
    DataCollectionManager,
    InMemorySink,
    VirtualSimulatorProvider,
)
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator


def _make_reading(
    device_id: str,
    timestamp: str,
    power_w: float = 100.0,
    energy_kwh: float = 0.0,
    voltage_v: float = 230.0,
    power_factor: float = 1.0,
    source: str = "simulation",
) -> dict[str, Any]:
    current_a = round(power_w / (voltage_v * power_factor), 4)
    active_power_w = round(voltage_v * current_a * power_factor, 3)
    return {
        "device_id": device_id,
        "timestamp": timestamp,
        "voltage_v": voltage_v,
        "current_a": current_a,
        "active_power_w": active_power_w,
        "energy_kwh": energy_kwh,
        "power_factor": power_factor,
        "frequency_hz": 50.0,
        "appliance_status": "ON",
        "source": source,
    }


class StubProvider:
    """Deterministic test provider returning scripted batches or raising errors."""

    def __init__(
        self,
        devices: list[str],
        batches: list[list[dict[str, Any]] | Exception],
        source: str = "simulation",
    ) -> None:
        self._devices = devices
        self._batches = list(batches)
        self._source = source
        self.calls = 0

    def list_devices(self) -> list[str]:
        return list(self._devices)

    def collect(self, timestamp: datetime | None = None) -> list[dict[str, Any]]:
        item = self._batches[self.calls]
        self.calls += 1
        if isinstance(item, Exception):
            raise item
        return item

    def source_name(self) -> str:
        return self._source


class FailingSink:
    def handle(self, readings: list[dict[str, Any]]) -> None:
        raise RuntimeError("sink write failure")


def test_provider_lists_devices_and_returns_simulator_readings() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    provider = VirtualSimulatorProvider(sim)
    devices = provider.list_devices()
    assert len(devices) == 4
    assert provider.source_name() == "simulation"

    t0 = datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc)
    readings = provider.collect(t0)
    assert len(readings) == 4
    assert {r["device_id"] for r in readings} == set(devices)
    assert all(r["source"] == "simulation" for r in readings)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"interval_s": 0.0},
        {"interval_s": -1.0},
        {"max_consecutive_failures": 0},
        {"invalid_reading_policy": "ignore"},
        {"log_level": "VERBOSE"},
        {"enabled_devices": ()},
        {"enabled_devices": ("",)},
        {"enabled_devices": ("a", "a")},
    ],
)
def test_invalid_collection_config_raises(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        CollectionConfig(**kwargs)


def test_invalid_device_selection_raises() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=1))
    provider = VirtualSimulatorProvider(sim)
    with pytest.raises(ValueError, match="Unknown device IDs"):
        DataCollectionManager(
            provider=provider,
            config=CollectionConfig(enabled_devices=("nonexistent-device",)),
        )


def test_successful_multi_device_cycle_and_energy_preservation() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=42))
    provider = VirtualSimulatorProvider(sim)
    sink = InMemorySink()
    manager = DataCollectionManager(provider=provider, sink=sink)
    manager.start()

    t0 = datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc)
    res1 = manager.collect_once(t0)
    res2 = manager.collect_once(t0 + timedelta(seconds=10))

    assert res1.status == "ok"
    assert res2.status == "ok"
    assert res1.collected_count == 4
    assert len(res1.valid_readings) == 4
    assert res1.rejected_readings == []
    assert len(sink.batches) == 2

    heater_1 = next(r for r in res1.valid_readings if r["device_id"] == "sim-electric-heater-01")
    heater_2 = next(r for r in res2.valid_readings if r["device_id"] == "sim-electric-heater-01")
    assert heater_2["energy_kwh"] > heater_1["energy_kwh"]


def test_device_subset_selection_and_unavailable_device() -> None:
    ts = "2026-12-27T06:00:00Z"
    provider = StubProvider(
        devices=["d1", "d2"],
        batches=[[_make_reading("d1", ts)]],  # d2 missing during cycle
    )
    sink = InMemorySink()
    manager = DataCollectionManager(
        provider=provider,
        config=CollectionConfig(enabled_devices=("d1", "d2"), invalid_reading_policy="skip"),
        sink=sink,
    )
    manager.start()
    res = manager.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))

    assert res.status == "partial"
    assert len(res.valid_readings) == 1
    assert res.valid_readings[0]["device_id"] == "d1"
    assert any("d2" in e for e in res.errors)


def test_skip_and_stop_cycle_policies() -> None:
    ts = "2026-12-27T06:00:00Z"
    bad_reading = _make_reading("d1", ts)
    bad_reading["voltage_v"] = -230.0
    good_reading = _make_reading("d2", ts)

    # skip policy keeps valid d2 reading
    sink_skip = InMemorySink()
    mgr_skip = DataCollectionManager(
        provider=StubProvider(["d1", "d2"], [[bad_reading, good_reading]]),
        config=CollectionConfig(invalid_reading_policy="skip"),
        sink=sink_skip,
    )
    mgr_skip.start()
    r_skip = mgr_skip.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))
    assert r_skip.status == "partial"
    assert len(r_skip.rejected_readings) == 1
    assert [r["device_id"] for r in r_skip.valid_readings] == ["d2"]
    assert len(sink_skip.all_readings) == 1

    # stop_cycle policy aborts cycle and does not send partial batch to sink
    sink_stop = InMemorySink()
    mgr_stop = DataCollectionManager(
        provider=StubProvider(["d1", "d2"], [[bad_reading, good_reading]]),
        config=CollectionConfig(invalid_reading_policy="stop_cycle"),
        sink=sink_stop,
    )
    mgr_stop.start()
    r_stop = mgr_stop.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))
    assert r_stop.status == "failed"
    assert r_stop.consecutive_failures == 1
    assert len(sink_stop.batches) == 0


def test_per_device_previous_tracking_does_not_cross_contaminate() -> None:
    t1 = "2026-12-27T06:00:00Z"
    t2 = "2026-12-27T06:00:02Z"
    batch1 = [
        _make_reading("d1", t1, energy_kwh=5.0),
        _make_reading("d2", t1, energy_kwh=0.1),
    ]
    batch2 = [
        _make_reading("d1", t2, energy_kwh=5.01),
        _make_reading("d2", t2, energy_kwh=0.12),  # less than d1 (5.0), but > d2 (0.1)
    ]
    manager = DataCollectionManager(
        provider=StubProvider(["d1", "d2"], [batch1, batch2]),
        sink=InMemorySink(),
    )
    manager.start()
    r1 = manager.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))
    r2 = manager.collect_once(datetime(2026, 12, 27, 6, 0, 2, tzinfo=timezone.utc))
    assert r1.status == "ok"
    assert r2.status == "ok"
    assert len(r2.valid_readings) == 2


def test_provider_exception_and_consecutive_failure_stop() -> None:
    ts = "2026-12-27T06:00:00Z"
    provider = StubProvider(
        devices=["d1"],
        batches=[
            RuntimeError("boom 1"),
            [_make_reading("d1", ts)],  # resets consecutive_failures to 0
            RuntimeError("boom 2"),
            RuntimeError("boom 3"),
        ],
    )
    manager = DataCollectionManager(
        provider=provider,
        config=CollectionConfig(max_consecutive_failures=2),
        sink=InMemorySink(),
    )
    manager.start()

    r1 = manager.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))
    assert r1.status == "failed"
    assert r1.consecutive_failures == 1
    assert manager.is_running is True

    r2 = manager.collect_once(datetime(2026, 12, 27, 6, 0, 2, tzinfo=timezone.utc))
    assert r2.status == "ok"
    assert r2.consecutive_failures == 0

    r3 = manager.collect_once(datetime(2026, 12, 27, 6, 0, 4, tzinfo=timezone.utc))
    r4 = manager.collect_once(datetime(2026, 12, 27, 6, 0, 6, tzinfo=timezone.utc))
    assert r3.consecutive_failures == 1
    assert r4.status == "failed"
    assert r4.consecutive_failures == 2
    assert manager.is_running is False


def test_sink_exception_is_handled_as_failure() -> None:
    ts = "2026-12-27T06:00:00Z"
    manager = DataCollectionManager(
        provider=StubProvider(["d1"], [[_make_reading("d1", ts)]]),
        config=CollectionConfig(max_consecutive_failures=1),
        sink=FailingSink(),
    )
    manager.start()
    res = manager.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))
    assert res.status == "failed"
    assert any("sink error" in e for e in res.errors)
    assert manager.is_running is False


def test_stopped_manager_and_run_scheduling_without_real_sleep() -> None:
    sim = VirtualHomeSimulator(config=SimulationConfig(random_seed=99))
    provider = VirtualSimulatorProvider(sim)
    sink = InMemorySink()
    manager = DataCollectionManager(
        provider=provider,
        config=CollectionConfig(interval_s=2.0),
        sink=sink,
    )

    stopped_res = manager.collect_once(datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc))
    assert stopped_res.status == "stopped"

    sleeps: list[float] = []
    mono_values = iter([0.0, 0.25, 2.0, 2.1, 4.0, 4.2])
    t0 = datetime(2026, 12, 27, 6, 0, 0, tzinfo=timezone.utc)
    times = iter([t0, t0 + timedelta(seconds=2), t0 + timedelta(seconds=4)])

    results = manager.run(
        max_cycles=3,
        sleep_fn=sleeps.append,
        monotonic_fn=lambda: next(mono_values),
        clock_fn=lambda: next(times),
    )

    assert len(results) == 3
    assert all(r.status == "ok" for r in results)
    assert len(sleeps) == 2
    assert all(abs(s - expected) < 1e-6 for s, expected in zip(sleeps, [1.75, 1.9]))
    assert manager.is_running is False
