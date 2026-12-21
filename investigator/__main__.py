"""Command line interface.

  python -m investigator ask "Why did net sales fall from August to September?" [--parent ID] [--simulate NAME]
  python -m investigator show ID          print a saved investigation as Markdown
  python -m investigator list             list saved investigations
  python -m investigator scenarios        list simulated failure scenarios
  python -m investigator check-data       validate relationships, integer cents and dates of the DB in use
  python -m investigator serve            start the web UI (http://127.0.0.1:8000)

Global options --mode live|replay and --db PATH override LLM_MODE and DB_PATH from the environment/.env.
"""

from __future__ import annotations

import argparse
import dataclasses
import sys
from pathlib import Path

from investigator.config import ROOT, load_settings
from investigator.data_checks import failure_messages, run_data_checks
from investigator.report import render_markdown
from investigator.service import default_store, investigate
from investigator.simulations import SCENARIOS
from investigator.sql_tool import ReadOnlySQLTool


def main(argv: list[str] | None = None) -> int:
    # Reports contain characters such as "−", "≤" and "✓". On Windows, redirected or piped output defaults to cp1252,
    # which cannot encode them, so always write UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="python -m investigator", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["live", "replay"], help="override LLM_MODE")
    parser.add_argument("--db", type=Path, help="override DB_PATH")
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("ask", help="run an investigation")
    ask.add_argument("question")
    ask.add_argument("--parent", help="investigation id to follow up on")
    ask.add_argument("--simulate", choices=sorted(SCENARIOS), help="run a SIMULATED failure scenario")
    show = sub.add_parser("show", help="print a saved investigation as Markdown")
    show.add_argument("id")
    sub.add_parser("list", help="list saved investigations")
    sub.add_parser("scenarios", help="list simulated failure scenarios")
    sub.add_parser("check-data", help="validate key relationships, integer cents and dates of the DB in use")
    serve = sub.add_parser("serve", help="start the web UI")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    settings = load_settings()
    overrides = {}
    if args.mode:
        overrides["llm_mode"] = args.mode
    if args.db:
        overrides["db_path"] = args.db.resolve()
    settings = dataclasses.replace(settings, **overrides)

    if args.command == "ask":
        inv = investigate(args.question, settings=settings, parent_id=args.parent, simulate=args.simulate)
        sys.stdout.write(render_markdown(inv) + "\n")
        saved = (settings.var_dir / "investigations" / f"{inv['id']}.json").resolve()
        shown = saved.relative_to(ROOT).as_posix() if saved.is_relative_to(ROOT) else str(saved)
        sys.stdout.write(f"\nSaved: {shown} (status: {inv['status']})\n")
        return 0 if inv["status"] in ("complete", "complete_with_warnings") else 2
    if args.command == "show":
        inv = default_store(settings).load(args.id)
        if inv is None:
            sys.stderr.write(f"no investigation {args.id!r}\n")
            return 1
        sys.stdout.write(render_markdown(inv) + "\n")
        return 0
    if args.command == "list":
        for item in default_store(settings).list():
            sys.stdout.write(f"{item['created_at']}  {item['status']:<24} {item['id']}  {item['question']}\n")
        return 0
    if args.command == "scenarios":
        for name, desc in SCENARIOS.items():
            sys.stdout.write(f"{name:<16} {desc}\n")
        return 0
    if args.command == "check-data":
        summary = run_data_checks(ReadOnlySQLTool(settings.db_path))
        sys.stdout.write(f"Data checks on {settings.db_label}: {summary['passed']} of {summary['total']} passed\n")
        for c in summary["checks"]:
            sys.stdout.write(f"  {'PASS' if c['ok'] else 'FAIL'}  {c['name']}\n")
        for line in failure_messages(summary):
            sys.stdout.write(f"  - {line}\n")
        return 0 if summary["ok"] else 1
    if args.command == "serve":
        import os

        import uvicorn

        if args.mode:
            os.environ["LLM_MODE"] = args.mode
        if args.db:
            os.environ["DB_PATH"] = str(args.db.resolve())
        uvicorn.run("investigator.web:app", host=args.host, port=args.port)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
