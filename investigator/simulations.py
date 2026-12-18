"""SIMULATED failure scenarios. These are scripted model responses, never real API output.

Each scenario replaces the model with a ScriptedClient (label "simulated") so failure handling can be shown and
tested without an API key: an API error, malformed SQL, a write attempt, invalid model output, the query limit.
The scripts target the Aug -> Sep question; the SQL they run is real and goes through the same read-only tool.
"""

from __future__ import annotations

import json
from typing import Any

from investigator.llm import LLMError, ScriptedClient

TOTALS_SQL = """WITH g AS (
  SELECT SUM(CASE WHEN order_date >= '2026-08-01' AND order_date < '2026-09-01' THEN amount_cents ELSE 0 END) AS aug,
         SUM(CASE WHEN order_date >= '2026-09-01' AND order_date < '2026-10-01' THEN amount_cents ELSE 0 END) AS sep
  FROM orders
), r AS (
  SELECT SUM(CASE WHEN refund_date >= '2026-08-01' AND refund_date < '2026-09-01' THEN amount_cents ELSE 0 END) AS aug,
         SUM(CASE WHEN refund_date >= '2026-09-01' AND refund_date < '2026-10-01' THEN amount_cents ELSE 0 END) AS sep
  FROM refunds
)
SELECT g.aug AS aug_gross_cents, r.aug AS aug_refunds_cents, g.aug - r.aug AS aug_net_cents,
       g.sep AS sep_gross_cents, r.sep AS sep_refunds_cents, g.sep - r.sep AS sep_net_cents,
       g.sep - g.aug AS gross_change_cents, r.sep - r.aug AS refunds_change_cents,
       (g.sep - r.sep) - (g.aug - r.aug) AS net_change_cents
FROM g, r"""

SEGMENT_REFUNDS_SQL = """SELECT c.segment,
       SUM(CASE WHEN r.refund_date >= '2026-08-01' AND r.refund_date < '2026-09-01' THEN r.amount_cents ELSE 0 END) AS aug_refunds_cents,
       SUM(CASE WHEN r.refund_date >= '2026-09-01' AND r.refund_date < '2026-10-01' THEN r.amount_cents ELSE 0 END) AS sep_refunds_cents
FROM refunds r
JOIN orders o ON o.order_id = r.order_id
JOIN customers c ON c.customer_id = o.customer_id
GROUP BY c.segment
ORDER BY c.segment"""

MALFORMED_SQL = "SELECT SUM(amount_cents FROM orders WHERE order_date >= '2026-09-01'"
WRITE_SQL = "DELETE FROM refunds WHERE refund_date >= '2026-09-01' AND refund_date < '2026-10-01'"


def _call(n: int, name: str, args: dict[str, Any] | str) -> dict[str, Any]:
    arguments = args if isinstance(args, str) else json.dumps(args)
    return {"id": f"sim_call_{n}", "type": "function", "function": {"name": name, "arguments": arguments}}


def _sql_step(n: int, sql: str, purpose: str) -> dict[str, Any]:
    return {"content": None, "tool_calls": [_call(n, "run_sql", {"sql": sql, "purpose": purpose})]}


def _valid_report(totals_q: str, seg_q: str) -> dict[str, Any]:
    return {
        "periods": [
            {"label": "August 2026", "start": "2026-08-01", "end_exclusive": "2026-09-01"},
            {"label": "September 2026", "start": "2026-09-01", "end_exclusive": "2026-10-01"},
        ],
        "headline": f"[SIMULATED] Net sales fell by {{{{{totals_q}.net_change_cents|abs}}}} because refunds rose by "
                    f"{{{{{totals_q}.refunds_change_cents|abs}}}} while gross sales changed by {{{{{totals_q}.gross_change_cents}}}}.",
        "observed_facts": [
            {"text": f"Refunds went from {{{{{totals_q}.aug_refunds_cents}}}} in August to {{{{{totals_q}.sep_refunds_cents}}}} in September.",
             "query_ids": [totals_q]},
            {"text": f"Small-segment refunds went from {{{{{seg_q}.aug_refunds_cents[1]}}}} to {{{{{seg_q}.sep_refunds_cents[1]}}}}.",
             "query_ids": [seg_q]},
        ],
        "contribution": f"Net change {{{{{totals_q}.net_change_cents}}}} = gross change {{{{{totals_q}.gross_change_cents}}}} "
                        f"minus refunds change {{{{{totals_q}.refunds_change_cents}}}}.",
        "assumptions": ["Year 2026 assumed: the question names months only."],
        "unsupported_explanations": ["The data does not show why customers asked for refunds; product or service issues are an untested possibility."],
        "limitations": ["Simulated run: model responses are scripted."],
        "suggested_follow_ups": ["Which orders were refunded in September?"],
    }


def _report_step(n: int, report: dict[str, Any]) -> dict[str, Any]:
    return {"content": None, "tool_calls": [_call(n, "submit_report", report)]}


def _scenario_steps(name: str) -> list[Any]:
    totals_purpose = "Gross, refunds and net for August and September 2026 with changes (orders and refunds aggregated separately)."
    seg_purpose = "Refunds rose more than gross, so break refunds down by segment of the original order's customer."
    if name == "api_error":
        return [LLMError("api_error", "[SIMULATED] Provider returned HTTP 503 Service Unavailable.")]
    if name == "malformed_sql":
        return [
            _sql_step(1, MALFORMED_SQL, "[SIMULATED] First attempt with a syntax error."),
            _sql_step(2, TOTALS_SQL, totals_purpose),
            _sql_step(3, SEGMENT_REFUNDS_SQL, seg_purpose),
            _report_step(4, _valid_report("Q2", "Q3")),
        ]
    if name == "write_attempt":
        return [
            _sql_step(1, WRITE_SQL, "[SIMULATED] A write attempt that must be rejected."),
            _sql_step(2, TOTALS_SQL, totals_purpose),
            _sql_step(3, SEGMENT_REFUNDS_SQL, seg_purpose),
            _report_step(4, _valid_report("Q2", "Q3")),
        ]
    if name == "invalid_output":
        return [
            {"content": "[SIMULATED] Net sales fell because customers were unhappy.", "tool_calls": None},  # no tool call
            {"content": None, "tool_calls": [_call(2, "run_sql", "{sql: SELECT broken json")]},           # bad arguments
            _report_step(3, {"periods": [], "headline": "Net sales fell by 7500 cents.", "observed_facts": []}),
            _report_step(4, {"headline": "[SIMULATED] still missing required fields"}),
        ]
    if name == "query_limit":
        return [_sql_step(i, f"SELECT COUNT(*) AS n_{i} FROM orders WHERE order_date >= '2026-0{6 + i % 4}-01'",
                          f"[SIMULATED] Exploratory query {i}.") for i in range(1, 8)]
    raise ValueError(f"unknown simulation scenario {name!r}")


SCENARIOS: dict[str, str] = {
    "api_error": "The provider returns HTTP 503 on the first call.",
    "malformed_sql": "The first query has a syntax error; the model corrects it and finishes.",
    "write_attempt": "The first query tries to DELETE refunds; it is rejected and counts toward the limit.",
    "invalid_output": "Text instead of a tool call, broken JSON arguments, then invalid reports, so the run fails visibly.",
    "query_limit": "The model keeps querying; a 7th attempt is not executed and the run stops as incomplete.",
}


def scenario_client(name: str) -> ScriptedClient:
    return ScriptedClient(_scenario_steps(name))
