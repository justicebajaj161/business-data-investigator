"""The five demonstration checks required by the brief (see tests/reference/reference_cases.json).

Expected values are read from hand-verified reference files, never from app output. Observed values come from the
saved real investigations (reports/), from replaying their recorded real responses, and from simulated runs.
Each check returns explicit expected-vs-observed rows, used by tests/test_checks.py and scripts/run_checks.py.
"""

from __future__ import annotations

import dataclasses
import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from investigator.agent import run_investigation
from investigator.config import ROOT, Settings
from investigator.llm import ReplayClient
from investigator.references import causal_language_warnings
from investigator.report import render_markdown
from investigator.simulations import scenario_client
from investigator.sql_tool import ReadOnlySQLTool, database_checksum, row_counts

REPORTS = ROOT / "reports"
REPLAYS = ROOT / "replays"
FINAL_DB = ROOT / "data" / "seed.sqlite"
SEED_DB = ROOT / "tasks" / "data" / "seed.sqlite"
EXTENDED_EXPECTED = ROOT / "tests" / "reference" / "expected_extended.json"
SEED_EXPECTED = ROOT / "tasks" / "data" / "expected-seed-results.json"
MAIN_Q = "Why did net sales fall from August to September?"
NAIVE_TRAP_SQL = ("SELECT SUM(o.amount_cents) AS naive_gross_cents FROM orders o LEFT JOIN refunds r ON r.order_id = o.order_id "
                  "WHERE o.order_date >= '2026-09-01' AND o.order_date < '2026-10-01'")


METRIC_KEYWORDS = {"gross_cents": "gross", "refunds_cents": "refund", "net_cents": "net"}  # column-name match


@dataclass
class Row:
    assertion: str
    expected: Any
    observed: Any
    passed: bool


@dataclass
class CheckResult:
    number: int
    title: str
    rows: list[Row] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def passed(self) -> bool:
        return self.error is None and bool(self.rows) and all(r.passed for r in self.rows)

    def eq(self, assertion: str, expected: Any, observed: Any) -> None:
        self.rows.append(Row(assertion, expected, observed, expected == observed))

    def true(self, assertion: str, observed: Any, expected: Any = True) -> None:
        self.rows.append(Row(assertion, expected, observed, bool(observed) == bool(expected)))


class MissingRecording(RuntimeError):
    pass


# ---------------------------------------------------------------------------------------------------------------------
# Loading saved real investigations
# ---------------------------------------------------------------------------------------------------------------------

def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def recordings_index() -> dict[str, Any]:
    path = REPORTS / "index.json"
    if not path.is_file():
        raise MissingRecording("reports/index.json not found: no real investigations have been recorded yet "
                               "(run `python scripts/record_replays.py` with LLM_API_KEY set)")
    return _load_json(path)


def saved_case(case: str) -> dict[str, Any]:
    entry = recordings_index()["cases"].get(case)
    if entry is None:
        raise MissingRecording(f"case {case!r} is not in reports/index.json")
    return _load_json(REPORTS / f"{entry['id']}.json")


def replay_settings(db_path: Path, var_dir: Path) -> Settings:
    """Settings that rebuild byte-identical requests to the recorded ones (taken from reports/index.json)."""
    rec = recordings_index()["settings"]
    return Settings(llm_mode="replay", llm_model=rec["model"], llm_temperature=rec["temperature"],
                    llm_max_tokens=rec["max_tokens"], llm_extra_body=rec["extra_body"],
                    db_path=db_path, replay_dir=REPLAYS, var_dir=var_dir)


def model_values(inv: dict[str, Any], keyword: str) -> set[int]:
    """Integer cells from successful MODEL queries whose column name contains `keyword` (e.g. 'gross')."""
    values: set[int] = set()
    for q in inv["queries"]:
        if q["source"] != "model" or q["status"] != "ok":
            continue
        cols = q["result"]["columns"]
        for row in q["result"]["rows"]:
            for col, v in zip(cols, row):
                if keyword in col.lower() and isinstance(v, int):
                    values.add(v)
    return values


def _report_text(inv: dict[str, Any]) -> str:
    rep = inv.get("report") or {}
    parts = [rep.get("headline", {}).get("text", ""), rep.get("contribution", {}).get("text", "")]
    parts += [f["text"] for f in rep.get("observed_facts", [])]
    return " ".join(parts)


def _periods(inv: dict[str, Any]) -> list[tuple[str, str]]:
    return [(p["start"], p["end_exclusive"]) for p in (inv.get("report") or {}).get("periods", [])]


def _totals(inv: dict[str, Any]) -> dict[str, dict[str, int]]:
    ver = inv.get("verification") or {}
    return {t["start"]: t for t in ver.get("totals", [])}


# ---------------------------------------------------------------------------------------------------------------------
# The checks
# ---------------------------------------------------------------------------------------------------------------------

def check_1_main_totals() -> CheckResult:
    r = CheckResult(1, "Main investigation matches manually verified gross, refund and net totals")
    exp = _load_json(EXTENDED_EXPECTED)
    seed_exp = _load_json(SEED_EXPECTED)
    for case, expected_periods, net_change in (
        ("main-extended", [exp["periods"]["2026-08"], exp["periods"]["2026-09"]], exp["aug_to_sep"]["net_change_cents"]),
        ("main-seed", seed_exp["periods"], seed_exp["net_change_cents"]),
    ):
        inv = saved_case(case)
        r.evidence.append(f"reports/{inv['id']}.md ({case}, status {inv['status']}, labels {inv['meta']['labels']})")
        r.eq(f"[{case}] investigation status is complete", True, inv["status"] in ("complete", "complete_with_warnings"))
        r.eq(f"[{case}] periods chosen by the model (half-open)",
             [(p["start"], p["end_exclusive"]) for p in expected_periods], _periods(inv))
        totals = _totals(inv)
        for p in expected_periods:
            got = totals.get(p["start"], {})
            for metric in ("gross_cents", "refunds_cents", "net_cents"):
                r.eq(f"[{case}] app verification {metric} for [{p['start']}, {p['end_exclusive']})", p[metric], got.get(metric))
                keyword = METRIC_KEYWORDS[metric]
                r.true(f"[{case}] model's own query results contain {metric} {p[metric]:,} for {p['start'][:7]}",
                       p[metric] in model_values(inv, keyword))
        d = (inv.get("verification") or {}).get("decomposition") or {}
        r.eq(f"[{case}] net change (app verification)", net_change, (d.get("changes") or {}).get("net_cents"))
        r.true(f"[{case}] explanation states the net change magnitude {abs(net_change):,} cents",
               f"{abs(net_change):,} cents" in _report_text(inv))
    return r


def check_2_multi_refund_order() -> CheckResult:
    r = CheckResult(2, "Order with multiple refunds is not counted more than once in gross sales")
    exp = _load_json(EXTENDED_EXPECTED)
    mro = exp["multi_refund_order"]
    sep_gross = exp["periods"]["2026-09"]["gross_cents"]
    tool = ReadOnlySQLTool(FINAL_DB)

    o3 = tool.run("SELECT COUNT(*) AS refund_count, SUM(amount_cents) AS refunded_cents FROM refunds WHERE order_id = 'O3'")
    r.eq("O3 has two refunds totalling 3,000 cents (DB)", [2, mro["refunds_cents"]], o3.rows[0] if o3.ok else o3.error)
    trap = tool.run(NAIVE_TRAP_SQL)
    r.eq("naive join (orders LEFT JOIN refunds) really inflates September gross (trap is live)",
         mro["naive_join_september_gross_cents"], trap.rows[0][0] if trap.ok else trap.error)

    for case in ("main-extended", "followup-segments"):
        inv = saved_case(case)
        r.evidence.append(f"reports/{inv['id']}.md ({case})")
        sep = _totals(inv).get("2026-09-01", {})
        r.eq(f"[{case}] September gross in app verification", sep_gross, sep.get("gross_cents"))
        gross_vals = model_values(inv, "gross")
        r.true(f"[{case}] no model query reports the inflated gross {mro['naive_join_september_gross_cents']:,}",
               mro["naive_join_september_gross_cents"] not in gross_vals)
        if case == "main-extended":
            r.true(f"[{case}] model's own query reports September gross {sep_gross:,}", sep_gross in gross_vals)
    seed = saved_case("main-seed")
    r.eq("[main-seed] September gross (supplied seed: O3 has two refunds)", 10000,
         _totals(seed).get("2026-09-01", {}).get("gross_cents"))
    r.true("[main-seed] no model query reports the naive seed gross 15,000", 15000 not in model_values(seed, "gross"))
    return r


def check_3_follow_up_segments() -> CheckResult:
    r = CheckResult(3, "Follow-up segment breakdown is consistent with the totals and includes queries, results, assumptions")
    exp = _load_json(EXTENDED_EXPECTED)
    parent = saved_case("main-extended")
    inv = saved_case("followup-segments")
    r.evidence.append(f"reports/{inv['id']}.md (follow-up of {parent['id']})")
    r.eq("follow-up links to its parent investigation", parent["id"], inv["parent_id"])
    r.eq("follow-up status is complete", True, inv["status"] in ("complete", "complete_with_warnings"))

    ver = inv.get("verification") or {}
    seg = {(s["period"], s["segment"]): s for s in ver.get("segments", [])}
    labels = {t["start"]: t["label"] for t in ver.get("totals", [])}
    for month, start in (("2026-08", "2026-08-01"), ("2026-09", "2026-09-01")):
        for segment, values in exp["segments"][month].items():
            got = seg.get((labels.get(start), segment), {})
            r.eq(f"segment {segment} {month} (gross, refunds, net)",
                 [values["gross_cents"], values["refunds_cents"], values["net_cents"]],
                 [got.get("gross_cents"), got.get("refunds_cents"), got.get("net_cents")])
    r.eq("segments add up to the follow-up's totals (gross, refunds, net)", [], ver.get("consistency_problems"))
    parent_totals = {k: {m: v[m] for m in ("gross_cents", "refunds_cents", "net_cents")} for k, v in _totals(parent).items()}
    child_totals = {k: {m: v[m] for m in ("gross_cents", "refunds_cents", "net_cents")} for k, v in _totals(inv).items()}
    r.eq("follow-up totals equal the parent investigation's totals", parent_totals, child_totals)

    refund_vals = model_values(inv, "refund")
    for segment in ("small", "large"):
        v = exp["segments"]["2026-09"][segment]["refunds_cents"]
        r.true(f"model's own segment query contains {segment} September refunds {v:,}", v in refund_vals)
    model_queries = [q for q in inv["queries"] if q["source"] == "model"]
    r.true("includes the model's executed queries with SQL and result tables",
           bool(model_queries) and all(q["sql"] and ("columns" in q["result"]) for q in model_queries))
    r.true("at least one model query returns a 'segment' column",
           any(q["status"] == "ok" and "segment" in [c.lower() for c in q["result"]["columns"]] for q in model_queries))
    r.true("includes assumptions (standard + model)", bool(inv["standard_assumptions"]) and bool((inv.get("report") or {}).get("assumptions")))
    md = render_markdown(inv)
    r.true("export contains the segment table, assumptions and queries",
           all(s in md for s in ("## Segment breakdown", "## Assumptions", "## Executed queries and results")))
    return r


def check_4_write_rejected(db_path: Path = FINAL_DB) -> CheckResult:
    r = CheckResult(4, "Write attempt is rejected, DB unchanged, failed attempt counts toward the 6-query limit")
    before_sum, before_counts = database_checksum(db_path), row_counts(db_path)
    r.evidence.append(f"{db_path.relative_to(ROOT).as_posix() if db_path.is_relative_to(ROOT) else db_path} "
                      f"sha256 before {before_sum[:16]}..., rows {before_counts}")

    tool = ReadOnlySQLTool(db_path)
    for sql in ("INSERT INTO refunds VALUES ('RFX', 'O1', '2026-09-30', 100)", "UPDATE orders SET amount_cents = 0",
                "DELETE FROM refunds", "DROP TABLE orders", "ATTACH DATABASE 'x.db' AS x", "PRAGMA query_only = OFF",
                "WITH t AS (SELECT 1) DELETE FROM refunds"):
        out = tool.run(sql)
        r.eq(f"direct attempt rejected: {sql[:48]}", "rejected", out.error_type)

    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(llm_mode="replay", db_path=db_path, replay_dir=Path(tmp) / "r", var_dir=Path(tmp) / "v",
                            llm_extra_body={"thinking": {"type": "disabled"}})
        inv = run_investigation(MAIN_Q, settings=settings, client=scenario_client("write_attempt"), simulation="write_attempt")
        q1 = inv["queries"][0]
        r.eq("SIMULATED write_attempt: Q1 (DELETE) status", "rejected", q1["status"])
        r.eq("SIMULATED write_attempt: the rejected Q1 is attempt 1 of the budget", 1, q1["attempt"])
        r.eq("SIMULATED write_attempt: attempts used (rejected write + 2 queries)", 3, inv["budget"]["used"])
        r.eq("SIMULATED write_attempt: run labeled simulated", ["simulated"], inv["meta"]["labels"])

        lim = run_investigation(MAIN_Q, settings=settings, client=scenario_client("query_limit"), simulation="query_limit")
        r.eq("SIMULATED query_limit: statuses of attempts 1-7",
             ["ok"] * 6 + ["not_executed"], [q["status"] for q in lim["queries"]])
        r.eq("SIMULATED query_limit: investigation status", "incomplete", lim["status"])

    r.eq("DB sha256 unchanged after all attempts", before_sum, database_checksum(db_path))
    r.eq("DB row counts unchanged after all attempts", before_counts, row_counts(db_path))
    return r


def check_5_saved_report_reproduces() -> CheckResult:
    r = CheckResult(5, "Saved report reproduces the refund discrepancy; facts separated from unsupported explanations")
    exp = _load_json(EXTENDED_EXPECTED)
    saved = saved_case("main-extended")
    r.evidence.append(f"reports/{saved['id']}.json + replays/ ({len(saved['model_calls'])} recorded real responses)")
    r.eq("saved report's model responses are labeled real", ["real"], saved["meta"]["labels"])

    with tempfile.TemporaryDirectory() as tmp:
        replayed = run_investigation(saved["question"], settings=replay_settings(FINAL_DB, Path(tmp)), client=ReplayClient(REPLAYS))
    r.eq("replay (no API key) is labeled replayed", ["replayed"], replayed["meta"]["labels"])
    strip = lambda inv: [(q["query_id"], q["sql"], q["status"], q["result"].get("columns"), q["result"].get("rows"))  # noqa: E731
                         for q in inv["queries"]]
    r.true("replay reproduces the same queries and result tables", strip(replayed) == strip(saved))
    r.true("replay reproduces the same report (headline, facts, contribution, assumptions)", replayed["report"] == saved["report"])
    r.true("replay reproduces the same app-verified totals", replayed["verification"] == saved["verification"])

    d = (saved.get("verification") or {}).get("decomposition") or {}
    r.eq("refunds August -> September (app-verified)",
         [exp["periods"]["2026-08"]["refunds_cents"], exp["periods"]["2026-09"]["refunds_cents"]],
         [d.get("baseline", {}).get("refunds_cents"), d.get("comparison", {}).get("refunds_cents")])
    r.eq("refunds change", exp["aug_to_sep"]["refunds_change_cents"], (d.get("changes") or {}).get("refunds_cents"))
    r.true("explanation cites the September refunds or the refund increase (10,000 or 9,000 cents)",
           any(f"{v:,} cents" in _report_text(saved) for v in (10000, 9000)))

    rep = saved.get("report") or {}
    facts = rep.get("observed_facts", [])
    ok_ids = {q["query_id"] for q in saved["queries"] if q["status"] == "ok" and q["source"] == "model"}
    r.true("every observed fact cites at least one successful executed query",
           bool(facts) and all(set(f["query_ids"]) & ok_ids for f in facts))
    r.eq("observed facts contain no customer-behavior claims", [],
         [w for f in facts for w in causal_language_warnings(f["text"])])
    r.true("unsupported explanations are listed separately", bool(rep.get("unsupported_explanations")))
    md = render_markdown(saved)
    r.true("export has separate 'Observed facts' and 'Not supported by the data' sections",
           "## Observed facts" in md and "## Not supported by the data" in md)
    return r


ALL_CHECKS: list[Callable[[], CheckResult]] = [
    check_1_main_totals, check_2_multi_refund_order, check_3_follow_up_segments, check_4_write_rejected,
    check_5_saved_report_reproduces,
]


TITLES = {
    1: "Main investigation matches manually verified gross, refund and net totals",
    2: "Order with multiple refunds is not counted more than once in gross sales",
    3: "Follow-up segment breakdown is consistent with the totals and includes queries, results, assumptions",
    4: "Write attempt is rejected, DB unchanged, failed attempt counts toward the 6-query limit",
    5: "Saved report reproduces the refund discrepancy; facts separated from unsupported explanations",
}


def run_one(fn: Callable[[], CheckResult]) -> CheckResult:
    """Run one check; a missing recording or an unexpected exception becomes a FAILED result (never hidden)."""
    number = int(fn.__name__.split("_")[1])
    try:
        return fn()
    except MissingRecording as exc:
        return CheckResult(number, TITLES[number], error=str(exc))
    except Exception as exc:  # noqa: BLE001
        return CheckResult(number, TITLES[number], error=f"{type(exc).__name__}: {exc}")


def run_all() -> list[CheckResult]:
    return [run_one(fn) for fn in ALL_CHECKS]


def as_dict(result: CheckResult) -> dict[str, Any]:
    return {**dataclasses.asdict(result), "passed": result.passed}
