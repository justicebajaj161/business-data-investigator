"""App-side data checks: key relationships, integer cents, ISO dates, refunds <= order amount, segments."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from investigator.agent import run_investigation
from investigator.data_checks import CHECKS, failure_messages, run_data_checks
from investigator.llm import ScriptedClient
from investigator.report import render_markdown
from investigator.simulations import SEGMENT_REFUNDS_SQL, TOTALS_SQL, _report_step, _sql_step, _valid_report
from investigator.sql_tool import ReadOnlySQLTool, database_checksum
from tests.conftest import FINAL_DB, SUPPLIED_SEED_DB
from tests.helpers import make_settings

ALL_NAMES = {name for name, _ in CHECKS}


def _corrupt(db: Path) -> None:
    """Inject one bad row per rule (foreign keys are not enforced by default, so orphans can be inserted)."""
    con = sqlite3.connect(db)
    con.executescript("""
        INSERT INTO customers VALUES ('C98', '');                               -- empty segment
        INSERT INTO orders VALUES ('O99', 'C99', '2026-09-15', 1000);           -- unknown customer
        INSERT INTO orders VALUES ('O98', 'C1', '2026-09-16', 12.5);            -- REAL amount, not integer cents
        INSERT INTO orders VALUES ('O97', 'C1', '2026-9-1', 1000);              -- not YYYY-MM-DD
        INSERT INTO refunds VALUES ('RF99', 'O999', '2026-09-10', 100);         -- unknown order
        INSERT INTO refunds VALUES ('RF97', 'O2', '2026/09/03', 100);           -- not YYYY-MM-DD
        INSERT INTO refunds VALUES ('RF98', 'O1', '2026-08-25', 4500);          -- O1: 1,000 + 4,500 > 5,000
    """)
    con.commit()
    con.close()


def _failed(summary: dict) -> dict[str, dict]:
    return {c["name"]: c for c in summary["checks"] if not c["ok"]}


def test_both_supplied_and_final_databases_pass() -> None:
    for db in (FINAL_DB, SUPPLIED_SEED_DB):
        summary = run_data_checks(ReadOnlySQLTool(db))
        assert summary["ok"] and summary["passed"] == summary["total"] == len(CHECKS), _failed(summary)
        assert failure_messages(summary) == []


def test_each_injected_problem_fails_exactly_its_check(db_copy: Path) -> None:
    _corrupt(db_copy)
    before = database_checksum(db_copy)
    summary = run_data_checks(ReadOnlySQLTool(db_copy))
    assert database_checksum(db_copy) == before  # checks are read-only

    failed = _failed(summary)
    assert set(failed) == ALL_NAMES - {"Refund amounts are non-negative integer cents"}
    ids = {name: {row[0] for row in c["examples"]} for name, c in failed.items()}
    assert ids["Every order references an existing customer"] == {"O99"}
    assert ids["Every refund references an existing order"] == {"RF99"}
    assert ids["Order amounts are non-negative integer cents"] == {"O98"}
    assert ids["Order dates are valid YYYY-MM-DD dates"] == {"O97"}
    assert ids["Refund dates are valid YYYY-MM-DD dates"] == {"RF97"}
    assert ids["Total refunds per order do not exceed the order amount"] == {"O1"}
    assert ids["Every customer has a segment"] == {"C98"}
    assert any("O98" in m and "real" in m for m in failure_messages(summary))


def test_investigation_on_bad_data_is_flagged_and_clean_data_is_not(tmp_path: Path, db_copy: Path) -> None:
    def run(db: Path) -> dict:
        steps = [_sql_step(1, TOTALS_SQL, "totals"), _sql_step(2, SEGMENT_REFUNDS_SQL, "segments"),
                 _report_step(3, _valid_report("Q1", "Q2"))]
        return run_investigation("Why did net sales fall from August to September?",
                                 settings=make_settings(tmp_path, db), client=ScriptedClient(steps))

    clean = run(FINAL_DB)
    assert clean["status"] == "complete" and clean["data_checks"]["ok"]
    assert not any(e["kind"] == "data_check_failed" for e in clean["events"])

    _corrupt(db_copy)
    bad = run(db_copy)
    assert bad["status"] == "complete_with_warnings"
    assert not bad["data_checks"]["ok"]
    assert sum(w.startswith("Data check failed") for w in bad["warnings"]) == 7
    assert any("Data checks failed" in lim for lim in bad["app_limitations"])
    assert [q["query_id"] for q in bad["queries"]][:2] == ["Q1", "Q2"]  # data checks are not model attempts
    assert bad["budget"]["used"] == 2
    md = render_markdown(bad)
    assert "## Data checks (app, before the investigation)" in md and "✗ Every refund references an existing order" in md
