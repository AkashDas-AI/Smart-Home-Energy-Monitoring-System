"""SQLite implementation of ``CostRepository`` using exact Decimal TEXT storage.

Author: Akash Das
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import sqlite3
from typing import Any

from backend.calculations.cost_analysis import BillingPeriodCostSummary
from backend.calculations.tariff import TariffConfig
from backend.database.repositories._helpers import (
    RepositoryError,
    is_unique_violation,
    normalize_utc_iso,
)


def compute_tariff_hash(tariff: TariffConfig) -> str:
    """Compute a deterministic SHA-256 hash identifying an immutable tariff snapshot."""
    canonical = {
        "name": tariff.name,
        "rate_per_kwh": str(tariff.rate_per_kwh),
        "currency": tariff.currency,
        "currency_symbol": tariff.currency_symbol,
        "display_precision": tariff.display_precision,
        "fixed_charge": str(tariff.fixed_charge),
        "fixed_charge_period": tariff.fixed_charge_period,
        "effective_from": (
            normalize_utc_iso(tariff.effective_from, "effective_from")
            if tariff.effective_from is not None
            else None
        ),
        "effective_until": (
            normalize_utc_iso(tariff.effective_until, "effective_until")
            if tariff.effective_until is not None
            else None
        ),
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _row_to_tariff_config(row: sqlite3.Row) -> TariffConfig:
    return TariffConfig(
        name=row["name"],
        rate_per_kwh=Decimal(row["rate_per_kwh_text"]),
        currency=row["currency"],
        currency_symbol=row["currency_symbol"],
        display_precision=int(row["display_precision"]),
        fixed_charge=Decimal(row["fixed_charge_text"]),
        fixed_charge_period=row["fixed_charge_period"],
        effective_from=(
            datetime.fromisoformat(row["effective_from_utc"].replace("Z", "+00:00"))
            if row["effective_from_utc"] is not None
            else None
        ),
        effective_until=(
            datetime.fromisoformat(row["effective_until_utc"].replace("Z", "+00:00"))
            if row["effective_until_utc"] is not None
            else None
        ),
    )


def _row_to_cost_summary(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "period_type": row["period_type"],
        "period_start_utc": row["period_start_utc"],
        "period_end_utc": row["period_end_utc"],
        "tariff_hash": row["tariff_hash"],
        "total_energy_kwh": Decimal(row["total_energy_kwh_text"]),
        "total_energy_cost": Decimal(row["total_energy_cost_text"]),
        "fixed_charge": Decimal(row["fixed_charge_text"]),
        "estimated_total_cost": Decimal(row["estimated_total_cost_text"]),
        "currency": row["currency"],
        "included_interval_count": int(row["included_interval_count"]),
        "skipped_interval_count": int(row["skipped_interval_count"]),
        "generated_at_utc": row["generated_at_utc"],
    }


class SqliteCostRepository:
    """SQLite repository for immutable tariff snapshots and billing-period cost summaries."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def save_tariff_snapshot(self, tariff: TariffConfig) -> str:
        """Persist (or reuse) an immutable tariff snapshot and return its hash."""
        if not isinstance(tariff, TariffConfig):
            raise RepositoryError("tariff must be a TariffConfig instance")

        tariff_hash = compute_tariff_hash(tariff)
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        eff_from = (
            normalize_utc_iso(tariff.effective_from, "effective_from")
            if tariff.effective_from is not None
            else None
        )
        eff_until = (
            normalize_utc_iso(tariff.effective_until, "effective_until")
            if tariff.effective_until is not None
            else None
        )

        self._conn.execute(
            """
            INSERT INTO tariff_snapshots (
                tariff_hash, name, rate_per_kwh_text, currency, currency_symbol,
                display_precision, fixed_charge_text, fixed_charge_period,
                effective_from_utc, effective_until_utc, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(tariff_hash) DO NOTHING;
            """,
            (
                tariff_hash,
                tariff.name,
                str(tariff.rate_per_kwh),
                tariff.currency,
                tariff.currency_symbol,
                tariff.display_precision,
                str(tariff.fixed_charge),
                tariff.fixed_charge_period,
                eff_from,
                eff_until,
                created_at,
            ),
        )
        return tariff_hash

    def get_tariff_snapshot(self, tariff_hash: str) -> TariffConfig | None:
        """Retrieve an immutable ``TariffConfig`` snapshot by its hash."""
        row = self._conn.execute(
            "SELECT * FROM tariff_snapshots WHERE tariff_hash = ?;",
            (tariff_hash,),
        ).fetchone()
        return _row_to_tariff_config(row) if row is not None else None

    def save_cost_summary(
        self,
        summary: BillingPeriodCostSummary,
        tariff_hash: str,
    ) -> bool:
        """Insert a billing-period cost summary; return ``False`` if identical period/tariff exists."""
        if not isinstance(summary, BillingPeriodCostSummary):
            raise RepositoryError("summary must be a BillingPeriodCostSummary instance")

        period_start = normalize_utc_iso(summary.period_start, "period_start")
        period_end = normalize_utc_iso(summary.period_end, "period_end")
        generated_at = normalize_utc_iso(summary.generated_at, "generated_at")

        try:
            self._conn.execute(
                """
                INSERT INTO cost_summaries (
                    period_type, period_start_utc, period_end_utc, tariff_hash,
                    total_energy_kwh_text, total_energy_cost_text, fixed_charge_text,
                    estimated_total_cost_text, currency, included_interval_count,
                    skipped_interval_count, generated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    summary.period_type,
                    period_start,
                    period_end,
                    tariff_hash,
                    str(summary.total_energy_kwh),
                    str(summary.total_energy_cost),
                    str(summary.fixed_charge),
                    str(summary.estimated_total_cost),
                    summary.currency,
                    summary.included_interval_count,
                    summary.skipped_interval_count,
                    generated_at,
                ),
            )
            return True
        except sqlite3.IntegrityError as exc:
            if is_unique_violation(exc):
                return False
            raise RepositoryError(f"Cost summary insert failed constraint: {exc}") from exc

    def get_cost_summaries(
        self,
        *,
        period_type: str | None = None,
        start_utc: datetime | None = None,
        end_utc: datetime | None = None,
    ) -> tuple[dict[str, Any], ...]:
        """Retrieve persisted historical cost summaries ordered by period start."""
        clauses: list[str] = []
        params: list[Any] = []
        if period_type is not None:
            clauses.append("period_type = ?")
            params.append(period_type)
        if start_utc is not None:
            clauses.append("period_start_utc >= ?")
            params.append(normalize_utc_iso(start_utc, "start_utc"))
        if end_utc is not None:
            clauses.append("period_end_utc <= ?")
            params.append(normalize_utc_iso(end_utc, "end_utc"))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM cost_summaries {where} ORDER BY period_start_utc ASC, id ASC;",
            params,
        ).fetchall()
        return tuple(_row_to_cost_summary(r) for r in rows)
