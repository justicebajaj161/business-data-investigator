"""The investigation loop: question -> model <-> read-only SQL tool -> validated report -> app verification.

Rules enforced here, in code rather than in the prompt:
  * at most `max_query_attempts` run_sql attempts per question. Failed, rejected and malformed attempts count.
    Another attempt after the limit is NOT executed and the investigation stops as "incomplete".
  * at least one follow-up query (2+ successful queries) before a report is accepted, unless the budget is spent.
  * the report must pass schema validation and citation checks (every figure resolves to an executed result).
    Invalid output gets at most `max_repair_turns` repair requests, then the investigation fails visibly.
  * after acceptance, the app re-computes the totals for the chosen periods with its own canonical SQL.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import uuid
from typing import Any

from pydantic import ValidationError

from investigator import __version__
from investigator.config import Settings
from investigator.data_checks import failure_messages, run_data_checks
from investigator.domain import METRIC_DEFINITIONS, STANDARD_ASSUMPTIONS, Period
from investigator.llm import ChatClient, ChatResult, LLMError, build_request
from investigator.metrics import (
    MetricsError,
    consistency_problems,
    data_coverage,
    decompose,
    period_totals,
    segment_breakdown,
)
from investigator.prompts import PROMPT_VERSION, TOOLS, build_system_prompt, build_user_message
from investigator.references import (
    TOKEN_RE,
    causal_language_warnings,
    number_word_warnings,
    resolve,
)
from investigator.report import ModelCallRecord, QueryRecord, Submission, records_to_dicts, validation_messages
from investigator.sql_tool import QueryOutcome, ReadOnlySQLTool, database_checksum, row_counts

MAX_QUESTION_CHARS = 500


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _new_id(question: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")[:40].strip("-") or "question"
    return f"{dt.datetime.now(dt.timezone.utc):%Y%m%d-%H%M%S}-{slug}-{uuid.uuid4().hex[:6]}"


def _tool_message(call_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    # sort_keys -> byte-identical content on replay
    return {"role": "tool", "tool_call_id": call_id, "content": json.dumps(payload, sort_keys=True, ensure_ascii=False)}


def build_parent_context(parent: dict[str, Any]) -> dict[str, Any]:
    """Deterministic summary of a previous investigation, built from its saved dict (so replays match)."""
    rep = parent.get("report") or {}
    return {
        "question": parent["question"],
        "status": parent["status"],
        "periods": rep.get("periods", []),
        "answer": (rep.get("headline") or {}).get("text"),
        "observed_facts": [f["text"] for f in rep.get("observed_facts", [])],
        "app_verified_totals": (parent.get("verification") or {}).get("totals", []),
        "queries": [
            {
                "id": "P" + q["query_id"][1:],
                "purpose": q["purpose"],
                "sql": q["sql"],
                "columns": q["result"].get("columns", []),
                "rows": q["result"].get("rows", [])[:20],
            }
            for q in parent["queries"]
            if q["source"] == "model" and q["status"] == "ok"
        ],
    }


class _Run:
    """Mutable state of one investigation (kept small and explicit for readability)."""

    def __init__(self, question: str, settings: Settings, client: ChatClient, parent: dict | None, simulation: str | None):
        self.question = question
        self.settings = settings
        self.client = client
        self.parent = parent
        self.simulation = simulation
        self.tool = ReadOnlySQLTool(settings.db_path, timeout_s=settings.sql_timeout_s, max_rows=settings.max_result_rows)
        self.queries: list[QueryRecord] = []
        self.calls: list[ModelCallRecord] = []
        self.events: list[dict[str, str]] = []
        self.results: dict[str, QueryOutcome] = {}
        self.attempts = 0
        self.repairs = 0
        self.submission: Submission | None = None
        self.status: str | None = None
        self.reason: str | None = None
        self.data_checks: dict[str, Any] = {}

    def event(self, kind: str, message: str) -> None:
        self.events.append({"kind": kind, "message": message})

    def stop(self, status: str, reason: str) -> None:
        self.status, self.reason = status, reason
        self.event(status, reason)


def run_investigation(
    question: str,
    *,
    settings: Settings,
    client: ChatClient,
    parent: dict[str, Any] | None = None,
    simulation: str | None = None,
) -> dict[str, Any]:
    """Run one investigation end to end and return its full record as a dict (see README, "How it works")."""
    question = (question or "").strip()
    if not question:
        raise ValueError("question is empty")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError(f"question is longer than {MAX_QUESTION_CHARS} characters")

    run = _Run(question, settings, client, parent, simulation)
    created_at = _now()
    # Validate key relationships, amount units and dates of the DB actually in use (app queries, not model attempts).
    run.data_checks = run_data_checks(run.tool)
    for line in failure_messages(run.data_checks):
        run.event("data_check_failed", line)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": build_system_prompt(settings.db_path, max_queries=settings.max_query_attempts,
                                                           max_rows=settings.max_result_rows)},
        {"role": "user", "content": build_user_message(question, build_parent_context(parent) if parent else None)},
    ]

    for turn in range(1, settings.max_model_turns + 1):
        try:
            res = client.chat(build_request(settings, messages, TOOLS))
        except LLMError as exc:
            run.stop("failed", f"Model/API error ({exc.category}): {exc.message}")
            break
        _record_call(run, turn, res)
        messages.append(res.message)
        if _handle_turn(run, turn, res, messages):
            break
    else:
        run.stop("incomplete", f"Model turn limit ({settings.max_model_turns}) reached before a valid report was "
                               "submitted. Partial results are shown.")

    return _finalize(run, created_at)


def _record_call(run: _Run, turn: int, res: ChatResult) -> None:
    names = [tc["function"]["name"] for tc in res.message.get("tool_calls") or []]
    run.calls.append(ModelCallRecord(turn, res.label, res.request_hash, res.recording, res.recorded_at,
                                     res.finish_reason, res.usage, res.latency_ms, names))
    if res.message.get("content"):
        run.event("model_message", f"Turn {turn}: {str(res.message['content'])[:400]}")


def _handle_turn(run: _Run, turn: int, res: ChatResult, messages: list[dict[str, Any]]) -> bool:
    """Process one assistant message. Returns True when the loop must stop (report accepted, limit, failure)."""
    s = run.settings
    tool_calls = res.message.get("tool_calls") or []
    if not tool_calls:
        return _repair(run, messages, None, f"Turn {turn}: the model replied with text instead of calling a tool.",
                       "Your reply did not call a tool. Use run_sql to investigate or submit_report to finish. "
                       "Do not answer in plain text.")

    for call in tool_calls:
        name = call["function"]["name"]
        args = _parse_args(call["function"].get("arguments"))

        if name == "run_sql":
            sql = args.get("sql") if isinstance(args, dict) else None
            purpose = str(args.get("purpose", "")) if isinstance(args, dict) else ""
            if run.attempts >= s.max_query_attempts:
                n = run.attempts + 1
                run.queries.append(QueryRecord(f"Q{n}", "model", n, purpose, str(sql or ""), "not_executed",
                                               {"ok": False, "error": "Query limit reached; this attempt was not executed."},
                                               res.label, _now()))
                run.stop("incomplete", f"Query limit reached: the model tried a query attempt number {n}, but only "
                                       f"{s.max_query_attempts} are allowed per question. That attempt was not executed. "
                                       "Partial results are shown.")
                return True
            run.attempts += 1
            qid = f"Q{run.attempts}"
            if not isinstance(sql, str):
                outcome = QueryOutcome(ok=False, sql=str(call["function"].get("arguments"))[:2000], error_type="invalid_arguments",
                                       error="run_sql arguments were not valid JSON with a 'sql' string.")
            else:
                outcome = run.tool.run(sql)
            run.results[qid] = outcome
            status = "ok" if outcome.ok else str(outcome.error_type)
            run.queries.append(QueryRecord(qid, "model", run.attempts, purpose, outcome.sql, status, outcome.to_dict(), res.label, _now()))
            if not outcome.ok:
                run.event("query_failed", f"{qid} {outcome.error_type}: {outcome.error}")
            elif outcome.row_count == 0:
                run.event("empty_result", f"{qid} returned no rows.")
            left = s.max_query_attempts - run.attempts
            payload: dict[str, Any] = {"query_id": qid, "attempts_used": run.attempts, "attempts_left": left, **outcome.for_model()}
            if left == 0:
                payload["note"] = "No query attempts left. Your next call must be submit_report."
            messages.append(_tool_message(call["id"], payload))

        elif name == "submit_report":
            if args is None and res.finish_reason == "length":
                problems, submission = [TRUNCATED_REPORT], None
            else:
                problems, submission = _validate_submission(run, args)
            if problems:
                if _repair(run, messages, call["id"], f"Turn {turn}: report rejected: " + "; ".join(problems[:6]),
                           {"ok": False, "error": "Report rejected. Fix these problems and call submit_report again.",
                            "problems": problems}):
                    return True
                continue
            run.submission = submission
            messages.append(_tool_message(call["id"], {"ok": True}))
            return True  # any later tool calls in the same message are ignored

        else:
            if _repair(run, messages, call["id"], f"Turn {turn}: unknown tool {name!r}.",
                       {"ok": False, "error": f"Unknown tool {name!r}. Available tools: run_sql, submit_report."}):
                return True
    return False


TRUNCATED_REPORT = ("Your submit_report call was cut off at the output token limit (finish_reason=length), so its JSON "
                    "is incomplete. Call submit_report again with a SHORTER report: at most 6 observed facts of one "
                    "sentence each, at most 3 items in each list, no repeated figures.")


def _repair(run: _Run, messages: list[dict[str, Any]], call_id: str | None, event: str, feedback: Any) -> bool:
    """Count a repair turn and send feedback. Returns True if the repair budget is exhausted (investigation fails)."""
    run.repairs += 1
    run.event("invalid_output", event)
    if run.repairs > run.settings.max_repair_turns:
        run.stop("failed", f"Invalid model output: still invalid after {run.settings.max_repair_turns} repair request(s). "
                           "Partial results are shown.")
        return True
    if call_id is None:
        messages.append({"role": "user", "content": feedback})
    else:
        messages.append(_tool_message(call_id, feedback))
    return False


def _parse_args(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _validate_submission(run: _Run, args: dict[str, Any] | None) -> tuple[list[str], Submission | None]:
    if args is None:
        return ["submit_report arguments were not valid JSON."], None
    try:
        sub = Submission.model_validate(args)
    except ValidationError as exc:
        return validation_messages(exc), None

    problems: list[str] = []
    successful = [q for q, o in run.results.items() if o.ok]
    if len(successful) < 2 and run.attempts < run.settings.max_query_attempts:
        problems.append(f"Only {len(successful)} successful query so far. Run at least one follow-up query based on "
                        "the first result before submitting.")
    texts = [sub.headline, sub.contribution, *(f.text for f in sub.observed_facts),
             *sub.unsupported_explanations, *sub.assumptions, *sub.limitations]
    for text in texts:
        problems.extend(resolve(text, run.results).problems)
    for i, fact in enumerate(sub.observed_facts):
        cited = set(fact.query_ids) | {m.group(1) for m in TOKEN_RE.finditer(fact.text)}
        unknown = [q for q in fact.query_ids if q not in run.results or not run.results[q].ok]
        if unknown:
            problems.append(f"observed_facts[{i}] lists query_ids that are not successful executed queries: {unknown}")
        if not any(q in run.results and run.results[q].ok for q in cited):
            problems.append(f"observed_facts[{i}] must cite at least one successful query (query_ids or tokens).")
    return problems, (None if problems else sub)


# ---------------------------------------------------------------------------------------------------------------------
# Finalization: verification, warnings, record
# ---------------------------------------------------------------------------------------------------------------------

def _verify(run: _Run, periods: list[Period]) -> dict[str, Any] | None:
    """App verification (fixed canonical SQL, logged as V1/V2; not counted toward the model's query limit)."""
    try:
        totals, out1 = period_totals(run.tool, periods)
        segments, out2 = segment_breakdown(run.tool, periods)
    except MetricsError as exc:
        run.event("verification_failed", str(exc))
        return None
    for qid, purpose, out in (("V1", "App verification: gross, refunds and net per period (canonical SQL).", out1),
                              ("V2", "App verification: the same metrics per customer segment (canonical SQL).", out2)):
        run.queries.append(QueryRecord(qid, "app_verification", None, purpose, out.sql, "ok", out.to_dict(), "app", _now()))

    def tot(t) -> dict[str, Any]:
        return {"label": t.period.label, "start": t.period.start, "end_exclusive": t.period.end_exclusive,
                "gross_cents": t.gross_cents, "refunds_cents": t.refunds_cents, "net_cents": t.net_cents}

    decomposition = None
    if len(totals) == 2:
        d = decompose(totals[0], totals[1])
        decomposition = {
            "baseline": tot(d.baseline),
            "comparison": tot(d.comparison),
            "changes": {"gross_cents": d.gross_change_cents, "refunds_cents": d.refunds_change_cents, "net_cents": d.net_change_cents},
            "identity_holds": d.identity_holds,
        }
    return {
        "totals": [tot(t) for t in totals],
        "segments": [{"period": s.period.label, "segment": s.segment, "gross_cents": s.gross_cents,
                      "refunds_cents": s.refunds_cents, "net_cents": s.net_cents} for s in segments],
        "decomposition": decomposition,
        "consistency_problems": consistency_problems(totals, segments),
        "query_ids": ["V1", "V2"],
    }


def _coverage_limitations(periods: list[Period], coverage: dict[str, Any]) -> list[str]:
    first = min(d for d in (coverage["first_order_date"], coverage["first_refund_date"]) if d) if coverage["orders"] else None
    last = max(d for d in (coverage["last_order_date"], coverage["last_refund_date"]) if d) if coverage["orders"] else None
    notes = []
    for p in periods:
        if last and (dt.date.fromisoformat(p.end_exclusive) - dt.timedelta(days=1)).isoformat() > last:
            notes.append(f"{p.describe()} extends past the last record in the data ({last}), so it may be only partially covered.")
        if first and p.start < first:
            notes.append(f"{p.describe()} starts before the first record in the data ({first}), so it may be only partially covered.")
    return notes


def _finalize(run: _Run, created_at: str) -> dict[str, Any]:
    s = run.settings
    coverage = data_coverage(s.db_path)
    report: dict[str, Any] | None = None
    verification: dict[str, Any] | None = None
    warnings: list[str] = failure_messages(run.data_checks)
    app_limitations: list[str] = []

    if run.submission is not None:
        sub = run.submission
        periods = [p.to_period() for p in sub.periods]

        def r(text: str) -> dict[str, Any]:
            return resolve(text, run.results).to_dict()

        report = {
            "periods": [{"label": p.label, "start": p.start, "end_exclusive": p.end_exclusive} for p in periods],
            "headline": r(sub.headline),
            "observed_facts": [{**r(f.text), "query_ids": sorted(set(f.query_ids) | {m.group(1) for m in TOKEN_RE.finditer(f.text)})}
                               for f in sub.observed_facts],
            "contribution": r(sub.contribution),
            "assumptions": sub.assumptions,
            "unsupported_explanations": sub.unsupported_explanations,
            "limitations": sub.limitations,
            "suggested_follow_ups": sub.suggested_follow_ups,
        }
        verification = _verify(run, periods)
        if verification is None:
            warnings.append("App verification failed; totals could not be cross-checked (see investigation log).")
        else:
            warnings.extend(f"Segment totals do not add up: {p}" for p in verification["consistency_problems"])
            if verification["decomposition"] and not verification["decomposition"]["identity_holds"]:
                warnings.append("Net change != gross change - refunds change in app verification.")
        app_limitations = _coverage_limitations(periods, coverage)
        for text in [sub.headline, sub.contribution, *(f.text for f in sub.observed_facts)]:
            warnings.extend(number_word_warnings(text))
        for text in [sub.headline, *(f.text for f in sub.observed_facts)]:
            warnings.extend(causal_language_warnings(text))
        if not run.data_checks["ok"]:
            app_limitations.append("Data checks failed (see the validation warnings), so figures from this database may be "
                                   "unreliable until the data is corrected.")
        if run.status is None:
            run.status = "complete_with_warnings" if warnings else "complete"
            run.reason = f"{len(warnings)} validation warning(s); review before relying on the report." if warnings else None

    labels = sorted({c.label for c in run.calls})
    return {
        "id": _new_id(run.question),
        "question": run.question,
        "parent_id": (run.parent or {}).get("id"),
        "created_at": created_at,
        "status": run.status,
        "status_reason": run.reason,
        "simulation": run.simulation,
        "meta": {
            "app_version": __version__,
            "labels": labels,
            "prompt_version": PROMPT_VERSION,
            "settings": s.public_summary(),
            "db_file": s.db_label,
            "db_sha256": database_checksum(s.db_path),
            "row_counts": row_counts(s.db_path),
            "coverage": coverage,
        },
        "budget": {"limit": s.max_query_attempts, "used": run.attempts},
        "definitions": METRIC_DEFINITIONS,
        "standard_assumptions": STANDARD_ASSUMPTIONS,
        "report": report,
        "verification": verification,
        "data_checks": run.data_checks,
        "warnings": warnings,
        "app_limitations": app_limitations,
        "events": run.events,
        "queries": records_to_dicts(run.queries),
        "model_calls": records_to_dicts(run.calls),
    }
