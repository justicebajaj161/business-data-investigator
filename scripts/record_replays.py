"""LIVE: record the canonical real investigations (needs LLM_API_KEY in .env; costs a few API calls).

Cases (all real model calls):
  main-extended      "Why did net sales fall from August to September?"  on data/seed.sqlite (final DB)
  followup-segments  a segment follow-up to main-extended (uses the parent investigation as context)
  main-seed          the main question on the supplied seed DB tasks/data/seed.sqlite

Outputs:
  replays/<request_hash>.json     every real request/response (label "real", model, timestamp, prompt version)
  reports/<id>.json + <id>.md     the saved investigations (used by replay tests, the 5 checks and the UI)
  reports/index.json              case name -> investigation id
  reports/query_log.jsonl         every query attempt of these runs

Usage:  python scripts/record_replays.py [--clean]
Statuses are printed honestly. A case that is not complete is still saved, and the exit code is 1.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from investigator.agent import run_investigation  # noqa: E402
from investigator.config import load_settings  # noqa: E402
from investigator.llm import LiveClient  # noqa: E402
from investigator.prompts import PROMPT_VERSION  # noqa: E402
from investigator.report import render_markdown  # noqa: E402
from investigator.store import InvestigationStore  # noqa: E402

REPORTS = ROOT / "reports"
MAIN_QUESTION = "Why did net sales fall from August to September?"
FOLLOW_UP_QUESTION = "Break that change down by customer segment. Which segment drove the change in refunds?"
CASES = [
    {"case": "main-extended", "question": MAIN_QUESTION, "db": "data/seed.sqlite", "parent": None},
    {"case": "followup-segments", "question": FOLLOW_UP_QUESTION, "db": "data/seed.sqlite", "parent": "main-extended"},
    {"case": "main-seed", "question": MAIN_QUESTION, "db": "tasks/data/seed.sqlite", "parent": None},
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clean", action="store_true", help="delete existing replays/ and reports/ first")
    args = parser.parse_args()

    settings = dataclasses.replace(load_settings(), llm_mode="live")
    if not settings.llm_api_key:
        print("LLM_API_KEY is not set (add it to .env). Nothing recorded.", file=sys.stderr)
        return 2
    if args.clean:
        shutil.rmtree(settings.replay_dir, ignore_errors=True)
        shutil.rmtree(REPORTS, ignore_errors=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    store = InvestigationStore(REPORTS / ".log")  # only used for its query-log writer
    store.query_log = REPORTS / "query_log.jsonl"
    index: dict[str, dict] = {}
    saved: dict[str, dict] = {}
    all_complete = True

    for case in CASES:
        case_settings = dataclasses.replace(settings, db_path=(ROOT / case["db"]).resolve())
        parent = None
        if case["parent"]:
            # round-trip through JSON so the context is built exactly as it will be when replayed from the saved file
            parent = json.loads(json.dumps(saved[case["parent"]]))
        client = LiveClient(case_settings, prompt_version=PROMPT_VERSION)
        inv = run_investigation(case["question"], settings=case_settings, client=client, parent=parent)
        saved[case["case"]] = inv
        (REPORTS / f"{inv['id']}.json").write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding="utf-8")
        (REPORTS / f"{inv['id']}.md").write_text(render_markdown(inv), encoding="utf-8")
        store.log_queries(inv)
        index[case["case"]] = {"id": inv["id"], "question": case["question"], "db": case["db"],
                               "parent_case": case["parent"], "status": inv["status"]}
        ok = inv["status"] in ("complete", "complete_with_warnings")
        all_complete &= ok
        print(f"[{inv['status']}] {case['case']}: {inv['id']} ({len(inv['model_calls'])} model calls, "
              f"{inv['budget']['used']} query attempts)" + (f" -- {inv['status_reason']}" if inv.get("status_reason") else ""))

    # The request parameters are stored so replay/checks can rebuild byte-identical requests.
    request_settings = {"model": settings.llm_model, "temperature": settings.llm_temperature,
                        "max_tokens": settings.llm_max_tokens, "extra_body": settings.llm_extra_body,
                        "provider_host": settings.provider_host}
    (REPORTS / "index.json").write_text(json.dumps({"prompt_version": PROMPT_VERSION, "settings": request_settings,
                                                     "cases": index}, indent=1), encoding="utf-8")
    shutil.rmtree(REPORTS / ".log", ignore_errors=True)
    return 0 if all_complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
