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


ROWS = {
    "Q5": QueryOutcome(ok=True, sql="...", columns=["label", "customer_id", "net_cents", "net_change_cents"],
                       rows=[["August 2026", "C9", 2000, None], ["August 2026", "C4", 3500, None],
                             ["September 2026", "C4", -1500, -5000]], row_count=3),
    "Q4": QueryOutcome(ok=True, sql="...", columns=["refund_id", "order_id", "refund_cents"],
                       rows=[["RF5", "O15", 3500], ["RF6", "O13", 1500]], row_count=2),
    "Q6": QueryOutcome(ok=True, sql="...", columns=["order_id", "refunded_cents"],
                       rows=[["O1", 1000], ["O2", 0], ["O3", 3000], ["O4", 0]], row_count=4),
}


def test_null_cell_cannot_be_cited_and_the_problem_names_usable_rows() -> None:
    """Real failure: LAG() leaves row 0 NULL; the first recording rendered 'fell by NULL'."""
    r = resolve("Net fell by {{Q5.net_change_cents|abs}}.", ROWS)
    assert len(r.problems) == 1 and "is NULL in row 0" in r.problems[0] and "non-NULL rows: [2]" in r.problems[0]
    assert resolve("Net fell by {{Q5.net_change_cents[2]|abs}}.", ROWS).problems == []


def test_row_must_belong_to_the_record_named_before_the_token() -> None:
    """Real failure: 'negative for C4 ({{Q5.net_cents[0]}})' where row 0 is customer C9."""
    r = resolve("September net was negative for C4 ({{Q5.net_cents[0]}}).", ROWS)
    assert len(r.problems) == 1 and "C4" in r.problems[0] and "{'C4': [1, 2]}" in r.problems[0]
    assert resolve("September net was negative for C4 ({{Q5.net_cents[2]}}).", ROWS).problems == []


def test_row_id_rule_uses_the_trailing_subject_and_allows_respectively() -> None:
    # IDs after a token describe that token's record; the subject of the next token is RF6 only
    ok = "RF5 ({{Q4.refund_cents[0]}} on order O15), RF6 ({{Q4.refund_cents[1]}} on order O13)."
    assert resolve(ok, ROWS).problems == []
    # "X and Y had A and B respectively" (real seed report) is fine
    resp = "Orders O2 and O4 had {{Q6.refunded_cents[1]}} and {{Q6.refunded_cents[3]}} refunded respectively."
    assert resolve(resp, ROWS).problems == []
    # a row without IDs of the named kind (an aggregate) is never compared
    assert resolve("Order O3 contributes to {{Q4.refund_cents[0]}}.", {"Q4": QueryOutcome(
        ok=True, sql="...", columns=["refund_cents"], rows=[[3000]], row_count=1)}).problems == []


def test_year_before_sentence_punctuation_is_allowed_but_not_decimal_or_thousands() -> None:
    """Real failure: 'in September 2026.' was rejected as a typed figure."""
    assert bare_number_problems("Net fell in September 2026. In August 2026, gross rose.") == []
    assert bare_number_problems("Gross was 2026.5 dollars") != []
    assert bare_number_problems("Gross was 2026,500") != []
