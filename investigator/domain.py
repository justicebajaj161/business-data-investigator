"""Fixed business rules of the fictional exercise (tasks/data/domain.md is the source of truth).

Everything the model is told about metrics, and everything the report states as a definition,
comes from the constants in this module, so the prompt, the report and the code cannot drift apart.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

ALLOWED_TABLES: tuple[str, ...] = ("customers", "orders", "refunds")

# Shown to the model in the system prompt AND copied into every exported report.
METRIC_DEFINITIONS: list[str] = [
    "Gross sales for a period = SUM(orders.amount_cents) for orders whose order_date falls in the period.",
    "Refunds for a period = SUM(refunds.amount_cents) for refunds whose refund_date falls in the period "
    "(a refund can belong to an order placed in an earlier period).",
    "Net sales = gross sales - refunds, for the same period.",
    "Periods are UTC calendar dates and half-open: start date included, end date excluded "
    "(date >= start AND date < end_exclusive).",
    "All money is integer USD cents. Never use floating-point arithmetic, division or ROUND on money.",
    "Aggregate orders and refunds separately (e.g. in separate CTEs or subqueries) and only then combine the totals. "
    "Never sum order amounts over a join with refunds: an order with several refunds would be counted several times.",
    "A refund is assigned to the segment of the customer on the original order (refunds -> orders -> customers).",
    "The records contain amounts and dates only. They do not record why a customer requested a refund.",
]

# Assumptions the app always makes. They are stated in every report (ambiguities are documented in the README).
STANDARD_ASSUMPTIONS: list[str] = [
    "Dates are stored as date-only text (YYYY-MM-DD) without a time zone; they are treated as UTC calendar dates.",
    "A month is the half-open calendar period [YYYY-MM-01, first day of the next month).",
    "Each customer has a single current segment and there is no segment history, so 'segment on the original order' "
    "uses the segment of the order's customer.",
    "Amounts are integer USD cents; dollar values are shown for readability only.",
]


@dataclass(frozen=True)
class Period:
    """A half-open date range [start, end_exclusive) using ISO dates."""

    label: str
    start: str
    end_exclusive: str

    def __post_init__(self) -> None:
        start = parse_iso_date(self.start)
        end = parse_iso_date(self.end_exclusive)
        if not start < end:
            raise ValueError(f"period {self.label!r}: start {self.start} must be before end_exclusive {self.end_exclusive}")

    def describe(self) -> str:
        return f"{self.label} = [{self.start}, {self.end_exclusive})"


def parse_iso_date(value: str) -> dt.date:
    """Parse a strict YYYY-MM-DD date (raises ValueError otherwise)."""
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError(f"not an ISO date (YYYY-MM-DD): {value!r}")
    return dt.date.fromisoformat(value)


def month_period(year: int, month: int) -> Period:
    """Calendar month as a half-open period, e.g. (2026, 9) -> [2026-09-01, 2026-10-01)."""
    start = dt.date(year, month, 1)
    end = dt.date(year + (month == 12), month % 12 + 1, 1)
    return Period(label=start.strftime("%B %Y"), start=start.isoformat(), end_exclusive=end.isoformat())


def format_cents(cents: int, *, signed: bool = False) -> str:
    """Format integer cents as dollars without floats: 530000 -> '$5,300.00'; signed=True adds '+'/'-'."""
    if not isinstance(cents, int) or isinstance(cents, bool):
        raise TypeError(f"money must be integer cents, got {type(cents).__name__}: {cents!r}")
    sign = "-" if cents < 0 else ("+" if signed and cents > 0 else "")
    dollars, rem = divmod(abs(cents), 100)
    return f"{sign}${dollars:,}.{rem:02d}"


def format_cents_with_unit(cents: int, *, signed: bool = False) -> str:
    """'53,000 cents ($530.00)'. Cents first, because cents are the unit of record."""
    sign = "+" if signed and cents > 0 else ""
    return f"{sign}{cents:,} cents ({format_cents(cents, signed=signed)})"
