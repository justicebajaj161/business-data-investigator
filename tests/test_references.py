"""Citation tokens: resolution, the bare-number rule and review warnings."""

from __future__ import annotations

from investigator.references import (
    bare_number_problems,
    causal_language_warnings,
    number_word_warnings,
    resolve,
)
from investigator.sql_tool import QueryOutcome

RESULTS = {
    "Q1": QueryOutcome(ok=True, sql="...", columns=["net_change_cents", "refund_count", "segment"],
                       rows=[[-7500, 3, "small"], [2000, 1, "large"]], row_count=2),
    "Q2": QueryOutcome(ok=False, sql="...", error_type="sql_error", error="boom"),
}


def test_tokens_resolve_to_exact_cells_with_units_and_signs() -> None:
    r = resolve("Net changed by {{Q1.net_change_cents}}; second row {{Q1.net_change_cents[1]}}.", RESULTS)
    assert r.problems == []
    assert r.text == "Net changed by -7,500 cents (-$75.00); second row +2,000 cents (+$20.00)."
    assert [c.value for c in r.citations] == [-7500, 2000]
    assert [s["type"] for s in r.segments] == ["text", "ref", "text", "ref", "text"]


def test_abs_filter_shows_magnitude_only() -> None:
    r = resolve("Net sales fell by {{Q1.net_change_cents|abs}}.", RESULTS)
    assert r.problems == [] and r.text == "Net sales fell by 7,500 cents ($75.00)."
    assert r.citations[0].value == -7500  # the stored value is still the executed cell


def test_non_money_values_render_plainly() -> None:
    r = resolve("{{Q1.refund_count}} refunds in segment {{Q1.segment}}", RESULTS)
    assert r.text == "3 refunds in segment small" and r.problems == []


def test_invalid_references_are_problems() -> None:
    assert "no executed query" in resolve("{{Q9.x}}", RESULTS).problems[0]
    assert "only successful queries" in resolve("{{Q2.x}}", RESULTS).problems[0]
    assert "no column" in resolve("{{Q1.gross_cents}}", RESULTS).problems[0]
    assert "out of range" in resolve("{{Q1.segment[5]}}", RESULTS).problems[0]


def test_bare_numbers_are_rejected_but_dates_years_and_ids_are_allowed() -> None:
    assert bare_number_problems("Between 2026-08-01 and 2026-09-01 (2026), order O3 had refunds RF2 and RF3; see Q1.") == []
    assert bare_number_problems("Net fell by 7,500 cents") != []
    assert bare_number_problems("Net fell by $75.00") != []
    assert bare_number_problems("Refunds were 2000 cents") != []  # looks like a year but is an amount
    assert bare_number_problems("Refunds rose 900%") != []
    assert bare_number_problems("{{Q1.net_change_cents}} in September 2026") == []


def test_number_words_and_causal_language_are_flagged_for_review() -> None:
    assert number_word_warnings("Two refunds hit order O3") != []
    assert number_word_warnings("Refunds on order O3") == []
    assert causal_language_warnings("Customers were dissatisfied with quality") != []
    assert causal_language_warnings("Net fell because refunds rose") == []  # arithmetic, not behavior
