"""Citation tokens: how every figure in a report is tied to an executed query result.

The model writes {{Q2.net_cents}} or {{Q2.net_cents[1]}} instead of typing numbers. This module
  * resolves each token to the exact cell of that executed, successful query,
  * rejects NULL cells and rows that belong to a different record than the ID named just before the token,
  * renders it (cents shown as "53,000 cents ($530.00)"),
  * rejects text that still contains bare numbers (other than ISO dates, years and record IDs),
  * flags number words and causal language as warnings for human review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from investigator.domain import format_cents_with_unit
from investigator.sql_tool import QueryOutcome

# {{Q2.net_cents}}, {{Q2.net_cents[1]}}, {{Q2.net_change_cents|abs}} (magnitude, for prose like "fell by ...")
TOKEN_RE = re.compile(r"\{\{\s*(Q\d+)\.([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[\s*(\d+)\s*\])?\s*(\|\s*abs\s*)?\}\}")

# Digits that are allowed in prose: ISO dates/months, years, record IDs (O3, C10, RF2, Q1, P1), and ordinal "1st"-style
# words are NOT allowed. Everything else containing a digit counts as a typed figure.
_ALLOWED_DIGIT_PATTERNS = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),   # 2026-09-01
    re.compile(r"\b\d{4}-\d{2}\b"),          # 2026-09
    # A year 2020-2039, never next to a currency or unit, so "2000 cents" or "$2026" still count as typed figures.
    # ("2026," and "2026." at the end of a clause are fine; "2026.5" and "2026,500" are not.)
    re.compile(r"(?<![$\d,.])\b20[23]\d\b(?!\d|[.,]\d|\s*(?:cents?|¢|usd|dollars?)\b)", re.IGNORECASE),
    re.compile(r"\b(?:RF|O|C|Q|P|V)\d+\b"),  # record / query IDs
]
_DIGIT_RE = re.compile(r"[-+]?\$?\d[\d,]*(?:\.\d+)?%?")
_RECORD_ID_RE = re.compile(r"\b(RF|O|C)(\d+)\b")  # refund / order / customer IDs as they appear in the data

NUMBER_WORDS = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twice|double[sd]?|tripled?|half|"
    r"hundreds?|thousands?|millions?|percent|percentage)\b",
    re.IGNORECASE,
)
# Customer-behavior vocabulary. The data cannot support these words, so in an observed fact they suggest an
# unsupported explanation. ("Net fell because refunds rose" is arithmetic and is deliberately NOT flagged.)
CAUSAL_WORDS = re.compile(
    r"\b(dissatisf\w*|unhappy|complain\w*|quality|defect\w*|faulty|disappoint\w*|churn\w*|promotion\w*|"
    r"reasons? for|customers? (?:wanted|decided|chose|preferred)|returned because|frustrat\w*)\b",
    re.IGNORECASE,
)


@dataclass
class Citation:
    token: str
    query_id: str
    column: str
    row: int
    value: Any
    display: str
    absolute: bool = False


@dataclass
class Rendered:
    """A text field after token resolution. `segments` lets the UI render citations as links safely."""

    template: str
    text: str
    segments: list[dict[str, Any]] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "template": self.template,
            "text": self.text,
            "segments": self.segments,
            "citations": [c.__dict__ for c in self.citations],
        }


def display_value(column: str, value: Any, *, absolute: bool = False) -> str:
    """Cents columns get units, change columns get an explicit sign (unless |abs); other values are shown as-is."""
    if isinstance(value, int) and not isinstance(value, bool) and absolute:
        value = abs(value)
    if isinstance(value, int) and not isinstance(value, bool) and column.endswith("_cents"):
        signed = not absolute and any(k in column for k in ("change", "diff", "delta", "increase", "decrease"))
        return format_cents_with_unit(value, signed=signed)
    if isinstance(value, int) and not isinstance(value, bool):
        return f"{value:,}"
    return "NULL" if value is None else str(value)


def resolve(template: str, results: dict[str, QueryOutcome]) -> Rendered:
    """Replace every {{Qn.col[row]}} with its executed value. Unknown or invalid references become problems."""
    rendered = Rendered(template=template, text="")
    parts: list[str] = []
    pos = 0
    for m in TOKEN_RE.finditer(template):
        pos_before = pos  # text between the previous token and this one (used for the row/ID check)
        if m.start() > pos:
            literal = template[pos:m.start()]
            parts.append(literal)
            rendered.segments.append({"type": "text", "text": literal})
        pos = m.end()
        qid, column, row = m.group(1), m.group(2), int(m.group(3) or 0)
        outcome = results.get(qid)
        problem = None
        if outcome is None:
            problem = f"{m.group(0)}: no executed query {qid}"
        elif not outcome.ok:
            problem = f"{m.group(0)}: {qid} failed ({outcome.error_type}); only successful queries can be cited"
        elif column not in outcome.columns:
            problem = f"{m.group(0)}: {qid} has no column {column!r} (columns: {', '.join(outcome.columns)})"
        elif row >= len(outcome.rows):
            problem = f"{m.group(0)}: {qid} has only {len(outcome.rows)} row(s); row index {row} is out of range"
        elif outcome.rows[row][outcome.columns.index(column)] is None:
            col = outcome.columns.index(column)
            non_null = [i for i, r in enumerate(outcome.rows) if r[col] is not None]
            problem = (f"{m.group(0)}: {qid}.{column} is NULL in row {row}, so it cannot be cited"
                       + (f"; non-NULL rows: {non_null[:10]}" if non_null else ""))
        else:
            problem = _row_id_mismatch(m.group(0), template[pos_before:m.start()], outcome, row)
        if problem:
            rendered.problems.append(problem)
            parts.append(m.group(0))
            rendered.segments.append({"type": "text", "text": m.group(0)})
            continue
        value = outcome.rows[row][outcome.columns.index(column)]
        absolute = bool(m.group(4))
        display = display_value(column, value, absolute=absolute)
        rendered.citations.append(Citation(m.group(0), qid, column, row, value, display, absolute))
        rendered.segments.append({"type": "ref", "query_id": qid, "column": column, "row": row, "value": value,
                                  "abs": absolute, "display": display})
        parts.append(display)
    if pos < len(template):
        parts.append(template[pos:])
        rendered.segments.append({"type": "text", "text": template[pos:]})
    rendered.text = "".join(parts)
    rendered.problems.extend(bare_number_problems(template))
    return rendered


def _row_id_mismatch(token: str, preceding_text: str, outcome: QueryOutcome, row: int) -> str | None:
    """Catch a cited row that belongs to a different record than the one named right before the token.

    Example (from a real run): "negative for C4 ({{Q5.net_cents[0]}})" where row 0 of Q5 is customer C9.
    The subject is the trailing run of IDs of the last-named kind since the previous token: "RF5 ({{..[0]}} on order
    O15, customer C4), RF6 ({{..[1]}}" -> [RF6]; "O2 and O4 had {{..[1]}} and {{..[3]}} respectively" -> [O2, O4] (the
    row must match one of them). If the row carries no ID of that kind (an aggregate row) nothing is compared.
    """
    ids = [(prefix, f"{prefix}{number}") for prefix, number in _RECORD_ID_RE.findall(preceding_text)]
    if not ids:
        return None
    kind = ids[-1][0]
    subject: list[str] = []
    for prefix, rid in reversed(ids):
        if prefix != kind:
            break
        subject.insert(0, rid)
    in_row = [v for v in outcome.rows[row] if isinstance(v, str) and (m := _RECORD_ID_RE.fullmatch(v)) and m.group(1) == kind]
    if not in_row or set(subject) & set(in_row):
        return None
    matching = {rid: [i for i, r in enumerate(outcome.rows) if rid in r][:10] for rid in dict.fromkeys(subject)}
    shown = ", ".join(f"{c}={v}" for c, v in zip(outcome.columns, outcome.rows[row]) if isinstance(v, str))
    return (f"{token} is cited right after {' / '.join(dict.fromkeys(subject))}, but row {row} of that query is "
            f"({shown}); rows for {'those IDs' if len(matching) > 1 else 'that ID'}: {matching}. Check the row index.")


def bare_number_problems(template: str) -> list[str]:
    """Typed figures left in the prose after removing tokens, dates, years and IDs."""
    stripped = TOKEN_RE.sub(" ", template)
    for pattern in _ALLOWED_DIGIT_PATTERNS:
        stripped = pattern.sub(" ", stripped)
    found = sorted(set(m.group(0) for m in _DIGIT_RE.finditer(stripped)))
    if not found:
        return []
    return [f"typed figure(s) {', '.join(found)} in {template[:80]!r}; cite a query column with {{{{Qn.column}}}} instead"]


def number_word_warnings(text: str) -> list[str]:
    words = sorted({m.group(0).lower() for m in NUMBER_WORDS.finditer(TOKEN_RE.sub(" ", text))})
    return [f"number word(s) {', '.join(words)} in {text[:80]!r}: check that the figure comes from a query"] if words else []


def causal_language_warnings(text: str) -> list[str]:
    words = sorted({m.group(0).lower() for m in CAUSAL_WORDS.finditer(text)})
    return [f"possible causal/behavioral claim ({', '.join(words)}) in an observed fact: {text[:80]!r}"] if words else []
