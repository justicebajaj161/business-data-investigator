"""Canonical metric SQL vs independently verified expected values (seed and extended DB)."""

from __future__ import annotations

import pytest

from investigator.domain import Period, format_cents, format_cents_with_unit, month_period
from investigator.metrics import (
    consistency_problems,
    data_coverage,
    decompose,
    period_totals,
    segment_breakdown,
    segment_sql,
    totals_sql,
)
from investigator.sql_tool import ReadOnlySQLTool
from tests.conftest import FINAL_DB, SUPPLIED_SEED_DB

AUG, SEP = month_period(2026, 8), month_period(2026, 9)

# The classic mistake: join raw refund rows to orders, then sum order amounts.
NAIVE_TRAP_SQL = (
    "SELECT SUM(o.amount_cents) FROM orders o LEFT JOIN refunds r ON r.order_id = o.order_id "
    "WHERE o.order_date >= '2026-09-01' AND o.order_date < '2026-10-01'"
)


def _as_dict(t) -> dict:
    return {"gross_cents": t.gross_cents, "refunds_cents": t.refunds_cents, "net_cents": t.net_cents}


def test_seed_db_matches_supplied_expected_results(expected_seed: dict) -> None:
    tool = ReadOnlySQLTool(SUPPLIED_SEED_DB)
    totals, _ = period_totals(tool, [AUG, SEP])
    for got, exp in zip(totals, expected_seed["periods"]):
        assert (got.period.start, got.period.end_exclusive) == (exp["start"], exp["end_exclusive"])
        assert _as_dict(got) == {k: exp[k] for k in ("gross_cents", "refunds_cents", "net_cents")}
    assert decompose(*totals).net_change_cents == expected_seed["net_change_cents"]

    segments, _ = segment_breakdown(tool, [SEP])
    assert {s.segment: _as_dict(s) for s in segments} == expected_seed["september_segments"]


@pytest.mark.parametrize("month", ["2026-07", "2026-08", "2026-09", "2026-10"])
def test_extended_db_monthly_totals(expected_extended: dict, month: str) -> None:
    exp = expected_extended["periods"][month]
    period = Period(month, exp["start"], exp["end_exclusive"])
    (got,), _ = period_totals(ReadOnlySQLTool(FINAL_DB), [period])
    assert _as_dict(got) == {k: exp[k] for k in ("gross_cents", "refunds_cents", "net_cents")}


def test_extended_db_aug_to_sep_decomposition(expected_extended: dict) -> None:
    totals, _ = period_totals(ReadOnlySQLTool(FINAL_DB), [AUG, SEP])
    d = decompose(*totals)
    exp = expected_extended["aug_to_sep"]
    assert (d.gross_change_cents, d.refunds_change_cents, d.net_change_cents) == (
        exp["gross_change_cents"], exp["refunds_change_cents"], exp["net_change_cents"],
    )
    assert d.identity_holds


def test_extended_db_segments_match_and_add_up_to_totals(expected_extended: dict) -> None:
    tool = ReadOnlySQLTool(FINAL_DB)
    totals, _ = period_totals(tool, [AUG, SEP])
    segments, _ = segment_breakdown(tool, [AUG, SEP])
    for period, key in ((AUG, "2026-08"), (SEP, "2026-09")):
        got = {s.segment: _as_dict(s) for s in segments if s.period == period}
        assert got == expected_extended["segments"][key]
    assert consistency_problems(totals, segments) == []


def test_multi_refund_order_gross_counted_once(expected_extended: dict) -> None:
    exp = expected_extended["multi_refund_order"]
    tool = ReadOnlySQLTool(FINAL_DB)
    (sep,), _ = period_totals(tool, [SEP])
    assert sep.gross_cents == expected_extended["periods"]["2026-09"]["gross_cents"]

    # The trap query really does inflate the total, so this test would catch the bug if canonical SQL used it.
    trap = tool.run(NAIVE_TRAP_SQL)
    assert trap.ok and trap.rows[0][0] == exp["naive_join_september_gross_cents"]
    assert trap.rows[0][0] != sep.gross_cents


def test_consistency_check_detects_a_mismatch() -> None:
    tool = ReadOnlySQLTool(FINAL_DB)
    totals, _ = period_totals(tool, [SEP])
    segments, _ = segment_breakdown(tool, [SEP])
    broken = segments[:-1]  # drop one segment row
    assert consistency_problems(totals, broken)


def test_canonical_sql_aggregates_separately_and_inlines_only_dates() -> None:
    sql = totals_sql([Period("x'); DROP TABLE orders; --", "2026-09-01", "2026-10-01")])
    assert "DROP" not in sql  # labels are never inlined
    assert "gross AS" in sql and "refunded AS" in sql
    with pytest.raises(ValueError):
        segment_sql([Period("bad", "2026-09-01'; --", "2026-10-01")])


def test_period_validation() -> None:
    with pytest.raises(ValueError):
        Period("backwards", "2026-10-01", "2026-09-01")
    with pytest.raises(ValueError):
        Period("not a date", "2026/09/01", "2026-10-01")
    assert month_period(2026, 12) == Period("December 2026", "2026-12-01", "2027-01-01")


def test_money_formatting_is_integer_only() -> None:
    assert format_cents(5300000) == "$53,000.00"
    assert format_cents(-7500) == "-$75.00"
    assert format_cents(9000, signed=True) == "+$90.00"
    assert format_cents_with_unit(-7500) == "-7,500 cents (-$75.00)"
    with pytest.raises(TypeError):
        format_cents(75.0)  # type: ignore[arg-type]


def test_data_coverage() -> None:
    cov = data_coverage(FINAL_DB)
    assert cov["first_order_date"] == "2026-07-03" and cov["last_order_date"] == "2026-10-09"
    assert (cov["customers"], cov["orders"], cov["refunds"]) == (10, 30, 8)
