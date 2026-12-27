"""Deterministic tests for Phase 8 Task 5 dashboard alert integration.

All numeric thresholds are illustrative test fixtures only, not electrical
safety limits. Does not use real-time sleeps or Streamlit ``AppTest``.

Author: Akash Das
"""

from datetime import datetime, timedelta, timezone

import pytest

from backend.alerts import (
    DEFAULT_ALERT_RULES,
    AlertCategory,
    AlertOperator,
    AlertRule,
    AlertScope,
    AlertSeverity,
    AlertStatus,
)
from dashboard.data_provider import LocalSimulationDataProvider
from dashboard.pages.alerts import _build_history_rows, render_alerts_page
from python_simulation.sensors import SimulationConfig
from python_simulation.simulator import VirtualHomeSimulator

T0 = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _demo_rule(rule_id: str = "demo-hp", threshold: float = 1.0) -> AlertRule:
    return AlertRule(
        rule_id=rule_id,
        name="Illustrative Low Threshold",
        category=AlertCategory.HIGH_POWER,
        scope=AlertScope.HOUSEHOLD,
        unit="W",
        operator=AlertOperator.GT,
        severity=AlertSeverity.WARNING,
        threshold=threshold,
    )


def test_default_provider_has_empty_rules_and_no_alerts() -> None:
    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
    )
    assert provider.alert_rules == DEFAULT_ALERT_RULES == ()
    assert provider.alert_engine.rules == ()
    assert provider.sample_if_due(force=True) is True
    assert provider.get_active_alerts() == ()
    assert provider.get_alert_history() == ()

    summary = provider.get_alert_summary()
    assert summary["rules_configured"] == 0
    assert summary["total_active"] == 0
    assert summary["critical"] == 0
    assert summary["warning"] == 0
    assert summary["info"] == 0
    assert summary["error"] is None


def test_provider_wires_rules_to_engine_and_manager_and_deduplicates_reruns() -> None:
    mono = [0.0]
    clock = [T0]
    rule = _demo_rule(threshold=1.0)

    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        alert_rules=[rule],
        refresh_interval_s=2.0,
        monotonic_fn=lambda: mono[0],
        clock_fn=lambda: clock[0],
    )
    assert provider.alert_engine.rules == (rule,)
    assert provider.alert_manager._rules_by_id[rule.rule_id] == rule

    assert provider.sample_if_due() is True
    active = provider.get_active_alerts()
    assert len(active) == 1
    assert active[0].status == AlertStatus.ACTIVE
    assert active[0].occurrence_count == 1

    # Ordinary rerun before refresh interval must NOT re-evaluate alerts
    mono[0] = 0.5
    assert provider.sample_if_due(force=False) is False
    assert provider.get_active_alerts()[0].occurrence_count == 1

    # Acknowledgement updates correct alert without resolving
    acked = provider.acknowledge_alert(active[0].alert_id, acknowledged_by="dashboard_user", timestamp=T0 + timedelta(seconds=1))
    assert acked.status == AlertStatus.ACKNOWLEDGED
    assert acked.acknowledged_by == "dashboard_user"

    # Next eligible sample updates occurrence count while remaining acknowledged
    mono[0] = 2.0
    clock[0] = T0 + timedelta(seconds=2)
    assert provider.sample_if_due() is True
    assert provider.get_active_alerts()[0].status == AlertStatus.ACKNOWLEDGED
    assert provider.get_active_alerts()[0].occurrence_count == 2


def test_independent_providers_have_isolated_alert_state() -> None:
    p1 = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        alert_rules=[_demo_rule(threshold=1.0)],
    )
    p2 = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        alert_rules=[_demo_rule(threshold=1.0)],
    )
    p1.sample_if_due(force=True)
    assert len(p1.get_active_alerts()) == 1
    assert p2.get_active_alerts() == ()


def test_alert_processing_error_does_not_crash_collection() -> None:
    provider = LocalSimulationDataProvider(
        simulator=VirtualHomeSimulator(config=SimulationConfig(random_seed=42)),
        alert_rules=[_demo_rule(threshold=1.0)],
    )

    def _boom(**kwargs):
        raise RuntimeError("alert boom")

    provider.alert_engine.evaluate = _boom  # type: ignore[method-assign]

    # Collection must still succeed!
    assert provider.sample_if_due(force=True) is True
    assert provider.sample_count == 1
    assert provider.get_status()["alert_error"] is not None
    assert "alert boom" in provider.get_status()["alert_error"]
    assert provider.get_alert_summary()["error"] is not None


def test_session_state_preserves_alert_manager_and_history_rows_helper(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    import dashboard.state as state_module

    monkeypatch.setenv("SQLITE_DB_PATH", str(tmp_path / "alert_session.db"))
    fake_session: dict[str, object] = {}
    monkeypatch.setattr(state_module.st, "session_state", fake_session)

    first = state_module.get_or_create_provider()
    second = state_module.get_or_create_provider()
    assert first.alert_manager is second.alert_manager
    assert first.alert_engine is second.alert_engine
    assert callable(render_alerts_page)
    assert _build_history_rows(()) == []
