"""Alerts page displaying active alerts, acknowledgements, and resolved history.

Author: Akash Das
"""

from __future__ import annotations

import streamlit as st

from backend.alerts import Alert, AlertSeverity, AlertStatus, AlertValidationError, format_utc_iso
from dashboard.components.kpi_cards import UNAVAILABLE_LABEL, render_status_banner
from dashboard.components.tables import render_appliance_table
from dashboard.state import get_or_create_provider


def _severity_badge(severity: AlertSeverity) -> str:
    if severity == AlertSeverity.CRITICAL:
        return "CRITICAL"
    if severity == AlertSeverity.WARNING:
        return "WARNING"
    return "INFO"


def _build_history_rows(history: tuple[Alert, ...]) -> list[dict[str, object]]:
    """Build clean table rows for resolved alert history."""
    rows: list[dict[str, object]] = []
    for alert in reversed(history):  # newest first
        rows.append(
            {
                "Title": alert.title,
                "Severity": _severity_badge(alert.severity),
                "Category": alert.category.value,
                "Target": alert.target_id,
                "First Detected (UTC)": format_utc_iso(alert.first_detected_at),
                "Last Seen (UTC)": format_utc_iso(alert.last_seen_at),
                "Resolved (UTC)": (
                    format_utc_iso(alert.resolved_at) if alert.resolved_at else UNAVAILABLE_LABEL
                ),
                "Occurrences": alert.occurrence_count,
            }
        )
    return rows


def render_alerts_page() -> None:
    """Render the Alerts monitoring page."""
    provider = get_or_create_provider()
    status = provider.get_status()
    summary = provider.get_alert_summary()
    active_alerts = provider.get_active_alerts()
    history = provider.get_alert_history()

    st.title("Alerts")
    render_status_banner(status)

    if summary["error"]:
        st.error(
            "The alert subsystem encountered a processing error. "
            "Normal simulation collection continues; check application logs for details."
        )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Active Alerts", str(summary["total_active"]), border=True)
    c2.metric("Critical", str(summary["critical"]), border=True)
    c3.metric("Warning", str(summary["warning"]), border=True)
    c4.metric("Info", str(summary["info"]), border=True)

    if summary["rules_configured"] == 0:
        st.info(
            "No alert rules are currently configured. Alerts will appear automatically "
            "after valid `AlertRule` definitions are supplied to the provider "
            "(no arbitrary electrical thresholds are enabled by default)."
        )

    st.divider()
    st.subheader("Active Alerts")
    if not active_alerts:
        st.info("No active alerts.")
    else:
        for alert in active_alerts:
            with st.container(border=True):
                header = f"**[{_severity_badge(alert.severity)}] {alert.title}** — `{alert.target_id}`"
                if alert.severity == AlertSeverity.CRITICAL:
                    st.error(header)
                elif alert.severity == AlertSeverity.WARNING:
                    st.warning(header)
                else:
                    st.info(header)

                st.write(alert.description)
                details: list[str] = [
                    f"Category: `{alert.category.value}`",
                    f"Status: `{alert.status.value}`",
                    f"Occurrences: **{alert.occurrence_count}**",
                    f"First detected: `{format_utc_iso(alert.first_detected_at)}`",
                    f"Last seen: `{format_utc_iso(alert.last_seen_at)}`",
                ]
                if alert.measured_value is not None:
                    details.append(f"Measured: `{alert.measured_value:.4g} {alert.unit}`")
                if alert.threshold is not None:
                    details.append(f"Threshold: `{alert.threshold:.4g} {alert.unit}`")
                elif alert.min_value is not None and alert.max_value is not None:
                    details.append(f"Range: `[{alert.min_value:.4g}, {alert.max_value:.4g}] {alert.unit}`")
                st.caption(" | ".join(details))

                if alert.status == AlertStatus.ACKNOWLEDGED:
                    ack_ts = (
                        format_utc_iso(alert.acknowledged_at)
                        if alert.acknowledged_at
                        else UNAVAILABLE_LABEL
                    )
                    st.caption(
                        f"Acknowledged by **{alert.acknowledged_by or UNAVAILABLE_LABEL}** at `{ack_ts}`. "
                        "Note: acknowledgement does not mean the underlying condition is safe or resolved."
                    )
                elif alert.status == AlertStatus.ACTIVE:
                    if st.button("Acknowledge", key=f"ack-{alert.alert_id}"):
                        try:
                            provider.acknowledge_alert(alert.alert_id, acknowledged_by="dashboard_user")
                            st.success(f"Alert `{alert.alert_id}` acknowledged.")
                            st.rerun()
                        except (KeyError, AlertValidationError) as exc:
                            st.error(f"Could not acknowledge alert: {exc}")

    st.divider()
    st.subheader("Resolved Alert History")
    render_appliance_table(
        _build_history_rows(history),
        empty_message="No resolved alert history yet.",
    )

    with st.expander("Persisted Alert History (SQLite)", expanded=False):
        persisted_hist = provider.get_historical_alerts(limit=200)
        if not persisted_hist:
            st.info("No persisted resolved alerts found in SQLite yet.")
        else:
            st.caption(
                f"Showing {len(persisted_hist)} persisted resolved alert(s) from SQLite."
            )
            render_appliance_table(
                _build_history_rows(tuple(reversed(persisted_hist))),
                empty_message="No persisted resolved alerts.",
            )
