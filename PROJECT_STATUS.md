# Project status

> **Every session: read this first. After any change, update the "Current state", "Change log" and "Next steps" sections.**
> Last updated: 2026-12-18

## Current state
- **Milestone in progress:** M3 live recording (blocked on `LLM_API_KEY` in `.env`) → then M5 results + M6 docs
- **Works now:** the DB build, the independent expected values, and the read-only SQL tool (4 layers). The full investigation loop runs with live/replay/scripted clients, plus citation tokens, app verification, 5 labeled simulations and the CLI (`python -m investigator ask|show|list|scenarios|serve`).
- **Tests:** 81 passing, 4 skipped. Checks 1/2/3/5 need the real recordings in `reports/` + `replays/`; they skip in pytest with the reason shown and FAIL in `run_checks.py` until recorded.
- **UI:** `python -m investigator serve` → http://127.0.0.1:8000. Checked by headless-Chrome screenshots in light and dark mode.
- **Live LLM recordings:** none yet. Run `python scripts/record_replays.py` once `.env` has `LLM_API_KEY`.

## Milestones
| # | Milestone | Status |
|---|---|---|
| 0 | Research + plan (Step 0) | done |
| 1 | Data: extended DB + independent expected values | done |
| 2 | Read-only SQL tool + guardrails + tests | done |
| 3 | LLM loop + replay recording (real calls) | in progress |
| 4 | UI + report export | done |
| 5 | 5 demonstration checks + CHECK_RESULTS.md | code done; awaiting real recordings |
| 6 | Docs (README, PRESENTATION, LLM_USAGE, ai-workflow) | todo |

## Decisions log (why things are the way they are)
| Date | Decision | Reason |
|---|---|---|
| 2026-12-18 | Default model `deepseek-flash` with thinking **disabled**, temperature 0 | DeepSeek's changelog said `deepseek-chat`/`deepseek-reasoner` would be discontinued on 2026-07-24, and neither is in the current model table. Non-thinking mode keeps temperature meaningful and avoids the `reasoning_content` passback rule. User-approved. |
| 2026-12-18 | Extend the seed to 10 customers / 30 orders / 8 refunds (hand-designed, deterministic) | Gives a richer refund-driven story plus boundary cases. User-approved. |
| 2026-12-18 | 6 query attempts per question. Each follow-up is a new question. App verification queries don't count but are labeled | Keeps the model's full budget while the app independently verifies totals. Documented assumption, user-approved. |
| 2026-12-18 | Git: first commit = pristine starter pack, then one commit per milestone. Unused `tasks/*` left untouched | Provenance. User-approved. |
| 2026-12-18 | Final DB at `data/seed.sqlite`. The supplied `tasks/data/seed.sqlite` is never modified | The brief asks for the "final seed.sqlite". Seed-only checks still need the original. |
| 2026-12-18 | Model figures only via `{{Qn.col[row]}}` refs resolved by the app | Enforces "every figure links to an executed result" and "no model arithmetic" in code. |

## Change log (newest first)
- **2026-12-18 M5 (code):** `investigator/checks.py` (5 checks as expected-vs-observed rows, using saved real reports, replay and simulations), `tests/reference/reference_cases.json`, `tests/test_checks.py` (+ a meta-test that check 4 fails if the checksum changes), `scripts/run_checks.py` → CHECK_RESULTS.md. `record_replays.py` now stores the request settings in `reports/index.json` so replay rebuilds identical requests. Check 4 passes. Fixed a sloppy keyword derivation (`"gross".rstrip("s")`) → explicit map.
- **2026-12-18 M4:** `investigator/web.py` (FastAPI: config, list, ask, get, export.md/json) + `static/{index.html,style.css,app.js}` (one page: ask + example and recorded chips, labeled simulation picker, status banner, budget meter, answer with clickable citation chips, KPI row + SVG bridge chart + change table, facts, "Not supported by the data" box, segment table, assumptions/definitions, limitations/warnings, query inspector, investigation log, follow-up, reproduce). Chart follows the dataviz skill (diverging blue/red pair validated for CVD in light and dark, 24px bars, 4px data-end, hairline grid, legend + direct labels, tooltip + keyboard focus, table twin). Screenshot review caught and fixed: `hidden` overridden by `display:flex`, bold subtitles, auto-scroll hiding the header, a literal "null" in the header, and a Cascadia ligature rendering SQL `>=` as `≥`. Agent/config now show the DB as a repo-relative path (both DB files are named seed.sqlite). Added `tests/test_web.py`.
- **2026-12-18 M3 (code):** added `prompts.py` + `prompts/system_v1.md`, `references.py` (citation tokens + `|abs`, bare-number rule, warnings), `llm.py` (Live/Replay/Scripted clients, request-hash recordings), `agent.py` (loop: 6-attempt budget, ≥2 successful queries, ≤2 repairs, ≤10 turns, app verification V1/V2, coverage limitations), `report.py` (pydantic submission + Markdown export), `store.py`, `service.py`, `simulations.py` (5 scenarios), `__main__.py` CLI, `scripts/record_replays.py`, `.env.example`. Bugs found by tests and fixed: (1) `build_request` aliased the live messages list, so stored request snapshots changed after the call; it now copies. (2) Blank `.env` values crashed or disabled defaults; blank now means default. (3) The year rule would have allowed "2000 cents"; years are narrowed to 2020–2039 and never next to a unit. Also narrowed the causal heuristic to customer-behavior words, because "fell because refunds rose" is arithmetic.
- **2026-12-18 M2:** added `investigator/{config,domain,sql_tool,metrics}.py` and `tests/{conftest,test_sql_tool,test_metrics}.py`. Found and fixed two issues in the smoke test: (1) the error said `LIMIT_VARIABLE_NUMBER` instead of `DELETE` because sqlite3 constants collide, fixed with an explicit action-code table; (2) recursive CTEs were blocked because SQLite reports a READ on the CTE name, fixed by denying only real non-business objects and `sqlite_*`/`pragma_*`. 44 tests pass.
- **2026-12-18 M1:** added `data/extension_rows.json`, `scripts/build_db.py`, `scripts/compute_expected.py`, `tests/reference/expected_extended.json`, `data/DATA.md`, and built `data/seed.sqlite`. `compute_expected --check`: seed OK, extended OK. Added `.gitignore`, `requirements.txt`, `pyproject.toml`, `CLAUDE.md`, this file.
- **2026-12-18 M0:** `git init`. Commit `e063e35` = pristine starter pack.

## Known issues / limitations
- (none yet)

## Next steps
1. User: create `.env` from `.env.example` with `LLM_API_KEY` (and `LLM_MODE=live` optional). Then run `python scripts/record_replays.py --clean` and inspect `reports/*.md`.
2. After recording: `python scripts/run_checks.py` → CHECK_RESULTS.md; inspect `reports/*.md` by hand.
3. M6 docs: README, PRESENTATION, LLM_USAGE, ai-workflow/manifest.json + README.md, docs/STARTER_PACK_README.md.

## Time log (8-hour budget)
| Milestone | Approx. time |
|---|---|
| M0 research + plan | 0.5 h |
| M1 data | 0.5 h |
| M2 SQL tool + metrics | 0.75 h |
| M3 LLM loop (code + tests) | 1.75 h |
| M4 UI + export | 1.25 h |
| M5 checks (code) | 0.5 h |
