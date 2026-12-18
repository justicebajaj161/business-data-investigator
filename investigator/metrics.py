"""Canonical metric SQL: the app's own, fixed verification queries.

After the model submits its report, the app runs these queries for the periods the model chose. They feed
the change table and the bridge chart and cross-check the model's evidence. They run through the same
ReadOnlySQLTool as the model's queries, and they are logged with source="app_verification" (they do not count
toward the model's per-question query budget; see README "Assumptions").

Every query aggregates orders and refunds in SEPARATE CTEs before combining (domain.md rule 3), so an order
with several refunds can never be counted more than once.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from investigator.domain import Period, parse_iso_date
from investigator.sql_tool import QueryOutcome, ReadOnlySQLTool, open_readonly


class MetricsError(RuntimeError):
    """A canonical query failed or returned something other than integer cents."""


@dataclass(frozen=True)
class PeriodTotals:
    period: Period
    gross_cents: int
    refunds_cents: int
    net_cents: int


@dataclass(frozen=True)
class SegmentTotals:
    period: Period
    segment: str
    gross_cents: int
    refunds_cents: int
    net_cents: int


@dataclass(frozen=True)
class Decomposition:
    """How gross and refunds contribute to the net change: net_change = gross_change - refunds_change."""

    baseline: PeriodTotals
    comparison: PeriodTotals
    gross_change_cents: int
    refunds_change_cents: int
    net_change_cents: int

    @property
    def identity_holds(self) -> bool:
        return self.net_change_cents == self.gross_change_cents - self.refunds_change_cents


def _periods_cte(periods: list[Period]) -> str:
    """VALUES list for the periods. Only re-validated ISO dates and integer ordinals are inlined (labels never are)."""
    if not periods:
        raise ValueError("at least one period is required")
    values = []
    for i, p in enumerate(periods, start=1):
        start, end = parse_iso_date(p.start).isoformat(), parse_iso_date(p.end_exclusive).isoformat()
        values.append(f"({i}, '{start}', '{end}')")
    return "periods(ord, start_date, end_exclusive) AS (VALUES " + ", ".join(values) + ")"


def totals_sql(periods: list[Period]) -> str:
    return f"""WITH {_periods_cte(periods)},
gross AS (
  SELECT p.ord, COALESCE(SUM(o.amount_cents), 0) AS gross_cents
  FROM periods p
  LEFT JOIN orders o ON o.order_date >= p.start_date AND o.order_date < p.end_exclusive
  GROUP BY p.ord
),
refunded AS (
  SELECT p.ord, COALESCE(SUM(r.amount_cents), 0) AS refunds_cents
  FROM periods p
  LEFT JOIN refunds r ON r.refund_date >= p.start_date AND r.refund_date < p.end_exclusive
  GROUP BY p.ord
)
SELECT p.ord, p.start_date, p.end_exclusive,
       g.gross_cents, r.refunds_cents, g.gross_cents - r.refunds_cents AS net_cents
FROM periods p
JOIN gross g ON g.ord = p.ord
JOIN refunded r ON r.ord = p.ord
ORDER BY p.ord"""


def segment_sql(periods: list[Period]) -> str:
    return f"""WITH {_periods_cte(periods)},
segments AS (SELECT DISTINCT segment FROM customers),
gross AS (
  SELECT p.ord, c.segment, SUM(o.amount_cents) AS gross_cents
  FROM periods p
  JOIN orders o ON o.order_date >= p.start_date AND o.order_date < p.end_exclusive
  JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.ord, c.segment
),
refunded AS (
  SELECT p.ord, c.segment, SUM(r.amount_cents) AS refunds_cents
  FROM periods p
  JOIN refunds r ON r.refund_date >= p.start_date AND r.refund_date < p.end_exclusive
  JOIN orders o ON o.order_id = r.order_id          -- refund -> original order
  JOIN customers c ON c.customer_id = o.customer_id -- -> segment of the customer on that order
  GROUP BY p.ord, c.segment
)
SELECT p.ord, s.segment,
       COALESCE(g.gross_cents, 0) AS gross_cents,
       COALESCE(r.refunds_cents, 0) AS refunds_cents,
       COALESCE(g.gross_cents, 0) - COALESCE(r.refunds_cents, 0) AS net_cents
FROM periods p
CROSS JOIN segments s
LEFT JOIN gross g ON g.ord = p.ord AND g.segment = s.segment
LEFT JOIN refunded r ON r.ord = p.ord AND r.segment = s.segment
ORDER BY p.ord, s.segment"""


def _require_ok(outcome: QueryOutcome, what: str) -> None:
    if not outcome.ok:
        raise MetricsError(f"{what} query failed: {outcome.error}")
    if outcome.truncated:
        raise MetricsError(f"{what} query result was truncated")
    for row in outcome.rows:
        for value in row[-3:]:
            if not isinstance(value, int):
                raise MetricsError(f"{what}: expected integer cents, got {value!r}")


def period_totals(tool: ReadOnlySQLTool, periods: list[Period]) -> tuple[list[PeriodTotals], QueryOutcome]:
    outcome = tool.run(totals_sql(periods))
    _require_ok(outcome, "period totals")
    result = [
        PeriodTotals(periods[row[0] - 1], gross_cents=row[3], refunds_cents=row[4], net_cents=row[5])
        for row in outcome.rows
    ]
    return result, outcome


def segment_breakdown(tool: ReadOnlySQLTool, periods: list[Period]) -> tuple[list[SegmentTotals], QueryOutcome]:
    outcome = tool.run(segment_sql(periods))
    _require_ok(outcome, "segment breakdown")
    result = [
        SegmentTotals(periods[row[0] - 1], segment=row[1], gross_cents=row[2], refunds_cents=row[3], net_cents=row[4])
        for row in outcome.rows
    ]
    return result, outcome


def decompose(baseline: PeriodTotals, comparison: PeriodTotals) -> Decomposition:
    return Decomposition(
        baseline=baseline,
        comparison=comparison,
        gross_change_cents=comparison.gross_cents - baseline.gross_cents,
        refunds_change_cents=comparison.refunds_cents - baseline.refunds_cents,
        net_change_cents=comparison.net_cents - baseline.net_cents,
    )


def consistency_problems(totals: list[PeriodTotals], segments: list[SegmentTotals]) -> list[str]:
    """Segment rows must add up to the period totals for gross, refunds and net (empty list = consistent)."""
    problems = []
    for t in totals:
        rows = [s for s in segments if s.period == t.period]
        for metric in ("gross_cents", "refunds_cents", "net_cents"):
            seg_sum = sum(getattr(s, metric) for s in rows)
            if seg_sum != getattr(t, metric):
                problems.append(f"{t.period.label}: segment {metric} sum {seg_sum} != total {getattr(t, metric)}")
    return problems


def data_coverage(db_path: Path) -> dict[str, str | int | None]:
    """First/last order and refund dates plus row counts. Stated in the prompt so the model can flag partial periods."""
    con = open_readonly(Path(db_path))
    try:
        o_min, o_max, o_n = con.execute("SELECT MIN(order_date), MAX(order_date), COUNT(*) FROM orders").fetchone()
        r_min, r_max, r_n = con.execute("SELECT MIN(refund_date), MAX(refund_date), COUNT(*) FROM refunds").fetchone()
        c_n = con.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    finally:
        con.close()
    return {
        "first_order_date": o_min, "last_order_date": o_max, "orders": o_n,
        "first_refund_date": r_min, "last_refund_date": r_max, "refunds": r_n,
        "customers": c_n,
    }
