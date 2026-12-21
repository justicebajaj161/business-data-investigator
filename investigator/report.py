"""Report data structures: validation of the model's submission, and the reproducible Markdown export."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from investigator.domain import Period, format_cents_with_unit


# ---------------------------------------------------------------------------------------------------------------------
# Model output (validated with pydantic; any error is sent back to the model as a repair request)
# ---------------------------------------------------------------------------------------------------------------------

class PeriodIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    start: str
    end_exclusive: str

    @model_validator(mode="after")
    def _valid_period(self) -> "PeriodIn":
        Period(self.label, self.start, self.end_exclusive)  # raises ValueError with a clear message
        return self

    def to_period(self) -> Period:
        return Period(self.label, self.start, self.end_exclusive)


class FactIn(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    query_ids: list[str] = Field(default_factory=list)


class Submission(BaseModel):
    periods: list[PeriodIn] = Field(min_length=1, max_length=2)
    headline: str = Field(min_length=1, max_length=600)
    observed_facts: list[FactIn] = Field(min_length=1, max_length=12)
    contribution: str = Field(default="", max_length=800)
    assumptions: list[str] = Field(default_factory=list, max_length=12)
    unsupported_explanations: list[str] = Field(min_length=1, max_length=8)
    limitations: list[str] = Field(default_factory=list, max_length=10)
    suggested_follow_ups: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("assumptions", "unsupported_explanations", "limitations", "suggested_follow_ups")
    @classmethod
    def _strip_empty(cls, items: list[str]) -> list[str]:
        return [s.strip() for s in items if s and s.strip()]


def validation_messages(exc: ValidationError) -> list[str]:
    return [f"{'.'.join(str(p) for p in e['loc']) or 'report'}: {e['msg']}" for e in exc.errors()]


# ---------------------------------------------------------------------------------------------------------------------
# Investigation records
# ---------------------------------------------------------------------------------------------------------------------

@dataclass
class QueryRecord:
    query_id: str                 # Q1..Q6 = model attempts; V1, V2 = app verification
    source: str                   # "model" | "app_verification"
    attempt: int | None           # model attempt number (counts toward the limit); None for app verification
    purpose: str
    sql: str
    status: str                   # ok | rejected | sql_error | timeout | not_executed | invalid_arguments
    result: dict[str, Any]        # QueryOutcome.to_dict() (or an error stub)
    triggered_by_label: str       # real | replayed | simulated | app
    executed_at: str


@dataclass
class ModelCallRecord:
    turn: int
    label: str
    request_hash: str
    recording: str | None
    recorded_at: str | None
    finish_reason: str | None
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: int | None = None
    tool_calls: list[str] = field(default_factory=list)


def records_to_dicts(items: list[Any]) -> list[dict[str, Any]]:
    return [asdict(i) for i in items]


# ---------------------------------------------------------------------------------------------------------------------
# Markdown export (works from the saved dict so exported files and the UI show the same thing)
# ---------------------------------------------------------------------------------------------------------------------

STATUS_TEXT = {
    "complete": "Complete",
    "complete_with_warnings": "Complete, with warnings (review below)",
    "incomplete": "INCOMPLETE: partial results only",
    "failed": "FAILED: partial results only",
}


def _md_table(columns: list[str], rows: list[list[Any]]) -> str:
    if not columns:
        return "_(no columns)_"
    esc = lambda v: ("NULL" if v is None else str(v)).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    lines = ["| " + " | ".join(esc(c) for c in columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(esc(v) for v in row) + " |" for row in rows]
    return "\n".join(lines) if rows else "\n".join(lines) + "\n\n_(0 rows)_"


def _md_rendered(r: dict[str, Any]) -> str:
    out = []
    for seg in r.get("segments", []):
        out.append(f"**{seg['display']}** [{seg['query_id']}]" if seg["type"] == "ref" else seg["text"])
    return "".join(out) or r.get("text", "")


def render_markdown(inv: dict[str, Any]) -> str:
    """Self-contained report: question, definitions, assumptions, queries, results, explanation, reproduction."""
    rep = inv.get("report")
    ver = inv.get("verification") or {}
    meta = inv["meta"]
    lines: list[str] = []
    a = lines.append

    a(f"# Investigation: {inv['question']}")
    a("")
    a(f"- **Status:** {STATUS_TEXT.get(inv['status'], inv['status'])}" + (f": {inv['status_reason']}" if inv.get("status_reason") else ""))
    a(f"- **Investigation ID:** `{inv['id']}`" + (f" (follow-up of `{inv['parent_id']}`)" if inv.get("parent_id") else ""))
    a(f"- **Created (UTC):** {inv['created_at']}")
    a(f"- **Model responses:** {', '.join(meta['labels']) or 'none'} (real = live API call; replayed = saved real response; simulated = scripted failure)")
    a(f"- **Model:** `{meta['settings']['model']}` via {meta['settings']['provider_host']}, temperature {meta['settings']['temperature']}, "
      f"extra {meta['settings']['extra_body'] or '{}'}; prompt version `{meta['prompt_version']}`")
    a(f"- **Database:** `{meta['db_file']}`, sha256 `{meta['db_sha256'][:16]}...`, rows {meta['row_counts']}, "
      f"coverage {meta['coverage']['first_order_date']} .. {max(meta['coverage']['last_order_date'] or '', meta['coverage']['last_refund_date'] or '')}")
    a(f"- **Query attempts used:** {inv['budget']['used']} of {inv['budget']['limit']} (failed and rejected attempts count)")
    if inv.get("simulation"):
        a(f"- **SIMULATION:** scenario `{inv['simulation']}`. Model responses are scripted, not real.")
    a("")

    if rep:
        a("## Answer")
        a(_md_rendered(rep["headline"]))
        a("")
        a("**Periods (UTC, half-open, start included, end excluded):** " + "; ".join(
            f"{p['label']} = [{p['start']}, {p['end_exclusive']})" for p in rep["periods"]))
        a("**Unit:** integer USD cents (dollar values shown for readability).")
        a("")
        if ver.get("decomposition"):
            d = ver["decomposition"]
            a("## How gross sales and refunds contribute to the net change (app-verified)")
            a("")
            a(f"| Metric | {d['baseline']['label']} | {d['comparison']['label']} | Change |")
            a("|---|---:|---:|---:|")
            for key, name in (("gross_cents", "Gross sales"), ("refunds_cents", "Refunds"), ("net_cents", "Net sales")):
                change = d["changes"][key]
                a(f"| {name} | {format_cents_with_unit(d['baseline'][key])} | {format_cents_with_unit(d['comparison'][key])} | "
                  f"{format_cents_with_unit(change, signed=True)} |")
            a("")
            a(f"Net change = gross change - refunds change: {d['changes']['gross_cents']:+,} - ({d['changes']['refunds_cents']:+,}) "
              f"= {d['changes']['net_cents']:+,} cents (identity holds: {d['identity_holds']}). Source: app verification query V1.")
            a("")
        if rep["contribution"]["template"]:
            a(_md_rendered(rep["contribution"]))
            a("")
        a("## Observed facts (each figure is linked to an executed query)")
        for f in rep["observed_facts"]:
            a(f"- {_md_rendered(f)} _(queries: {', '.join(f['query_ids'])})_")
        a("")
        a("## Not supported by the data (untested explanations)")
        a("The records contain amounts and dates only. They do not record why customers requested refunds. "
          "The statements below are possibilities, not findings.")
        for s in rep["unsupported_explanations"]:
            a(f"- {s}")
        a("")
        if ver.get("segments"):
            a("## Segment breakdown (app-verified, query V2)")
            a(_md_table(["period", "segment", "gross_cents", "refunds_cents", "net_cents"],
                        [[s["period"], s["segment"], s["gross_cents"], s["refunds_cents"], s["net_cents"]] for s in ver["segments"]]))
            a("")
            a("Consistency (segments add up to the totals): " + ("OK" if not ver.get("consistency_problems") else "; ".join(ver["consistency_problems"])))
            a("")

    a("## Metric definitions used")
    for d in inv["definitions"]:
        a(f"- {d}")
    a("")
    a("## Assumptions")
    for s in inv["standard_assumptions"]:
        a(f"- {s}")
    for s in (rep or {}).get("assumptions", []):
        a(f"- (model) {s}")
    a("")
    limitations = (rep or {}).get("limitations", []) + inv.get("app_limitations", [])
    if limitations:
        a("## Limitations")
        for s in limitations:
            a(f"- {s}")
        a("")
    if inv.get("warnings"):
        a("## Validation warnings")
        for w in inv["warnings"]:
            a(f"- {w}")
        a("")
    checks = inv.get("data_checks")  # absent in reports saved before data checks existed
    if checks:
        a("## Data checks (app, before the investigation)")
        a(f"{checks['passed']} of {checks['total']} passed. Fixed read-only queries on the database in use; "
          "they are not model attempts.")
        for c in checks["checks"]:
            detail = "" if c["ok"] else f": **FAILED** ({c['error'] or str(c['count']) + ' row(s)'})"
            a(f"- {'✓' if c['ok'] else '✗'} {c['name']}{detail}")
        a("")
    if inv.get("events"):
        a("## Investigation log")
        for e in inv["events"]:
            a(f"- [{e['kind']}] {e['message']}")
        a("")

    a("## Executed queries and results")
    a("Queries Q1..Q6 were written by the model and count toward the limit. V1 and V2 are the app's fixed verification queries.")
    a("")
    for q in inv["queries"]:
        res = q["result"]
        a(f"### {q['query_id']} ({q['source']}{', attempt ' + str(q['attempt']) if q['attempt'] else ''}): {q['status']}")
        if q["purpose"]:
            a(f"_Purpose:_ {q['purpose']}")
        a("```sql")
        a(q["sql"])
        a("```")
        if q["status"] == "ok":
            a(_md_table(res["columns"], res["rows"]))
            if res.get("truncated"):
                a("\n_(truncated)_")
            for w in res.get("warnings", []):
                a(f"\n> warning: {w}")
        else:
            a(f"> **{q['status']}:** {res.get('error')}")
        a("")

    if rep and rep.get("suggested_follow_ups"):
        a("## Suggested follow-up questions")
        for s in rep["suggested_follow_ups"]:
            a(f"- {s}")
        a("")

    a("## How to reproduce")
    a("1. `python scripts/build_db.py` rebuilds the database. Compare its content hash with data/DATA.md.")
    a("2. Re-run any query above with any SQLite client (read-only). The results should match exactly.")
    if inv.get("simulation"):
        a(f"3. Re-run the simulation: `python -m investigator ask \"{inv['question']}\" --simulate {inv['simulation']}`.")
    else:
        a(f"3. Replay without an API key: set `LLM_MODE=replay` and run `python -m investigator ask \"{inv['question']}\"`"
          + (" as a follow-up of the parent investigation" if inv.get("parent_id") else "")
          + ". The saved real responses for this run are: " + (", ".join(f"`replays/{c['recording']}`" for c in inv["model_calls"] if c.get("recording")) or "none") + ".")
    a("")
    return "\n".join(lines)
