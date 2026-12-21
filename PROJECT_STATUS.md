# Project status

> **Every session: read this first. After any change, update the "Current state", "Change log" and "Next steps" sections.**
> Last updated: 2026-12-21 (brief-compliance pass: data checks, recording protection, GitHub push prep)

## Current state
- **Milestone in progress:** none. M0–M6 are done, plus a brief-compliance pass (M7). Every required deliverable is in the repo; [docs/BRIEF_COMPLIANCE.md](docs/BRIEF_COMPLIANCE.md) maps each requirement to code and proof. New work = features or the optional items in Next steps.
- **Works now:** everything required. The DB build, the independent expected values, and the read-only SQL tool (4 layers). The full investigation loop runs with live/replay/scripted clients, plus citation tokens, app verification, 5 labeled simulations, 8 app-side data checks before every investigation, and the CLI (`python -m investigator ask|show|list|scenarios|check-data|serve`).
- **Tests:** 97 passing, 0 skipped (offline). `scripts/run_checks.py`: **5/5 checks PASS** (82 assertions) → CHECK_RESULTS.md.
- **UI:** `python -m investigator serve` → http://127.0.0.1:8000. Checked by headless-Chrome screenshots in light and dark mode, and again with the real recorded investigation (`docs/screenshots/investigation.png`).
- **Docs:** README.md (setup, how it works, architecture, guardrails, model config, data + 8 ambiguities, checks, replay, walkthroughs, limitations, time), PRESENTATION.md, LLM_USAGE.md, ai-workflow/{manifest.json, README.md, .env.example, claude-code/ snapshots}, docs/BRIEF_COMPLIANCE.md (requirement → evidence), docs/STARTER_PACK_README.md (original pack README).
- **Live LLM recordings:** 3 real investigations with prompt **v2** in `reports/` (main-extended, followup-segments, main-seed; all `complete_with_warnings`, each warning = the word "two" for O3's two refunds) + 18 real responses in `replays/`. All replay without a key (CLI, web, check 5). The first (v1) recording is archived in `docs/evidence/first-recording-2026-12-18/` with a README of what failed.
- **`.env`** exists with `LLM_API_KEY` (gitignored). The user first pasted the bare key; it was prefixed with `LLM_API_KEY=` without printing it.

## Milestones
| # | Milestone | Status |
|---|---|---|
| 0 | Research + plan (Step 0) | done |
| 1 | Data: extended DB + independent expected values | done |
| 2 | Read-only SQL tool + guardrails + tests | done |
| 3 | LLM loop + replay recording (real calls) | done (prompt v2) |
| 4 | UI + report export | done |
| 5 | 5 demonstration checks + CHECK_RESULTS.md | done (5/5 PASS) |
| 6 | Docs (README, PRESENTATION, LLM_USAGE, ai-workflow) | done |
| 7 | Brief-compliance pass + GitHub push | done (push pending user sign-in) |

## Decisions log (why things are the way they are)
| Date | Decision | Reason |
|---|---|---|
| 2026-12-18 | Default model `deepseek-flash` with thinking **disabled**, temperature 0 | DeepSeek's changelog said `deepseek-chat`/`deepseek-reasoner` would be discontinued on 2026-07-24, and neither is in the current model table. Non-thinking mode keeps temperature meaningful and avoids the `reasoning_content` passback rule. User-approved. |
| 2026-12-18 | Extend the seed to 10 customers / 30 orders / 8 refunds (hand-designed, deterministic) | Gives a richer refund-driven story plus boundary cases. User-approved. |
| 2026-12-18 | 6 query attempts per question. Each follow-up is a new question. App verification queries don't count but are labeled | Keeps the model's full budget while the app independently verifies totals. Documented assumption, user-approved. |
| 2026-12-18 | Git: first commit = pristine starter pack, then one commit per milestone. Unused `tasks/*` left untouched | Provenance. User-approved. |
| 2026-12-18 | Final DB at `data/seed.sqlite`. The supplied `tasks/data/seed.sqlite` is never modified | The brief asks for the "final seed.sqlite". Seed-only checks still need the original. |
| 2026-12-18 | Model figures only via `{{Qn.col[row]}}` refs resolved by the app | Enforces "every figure links to an executed result" and "no model arithmetic" in code. |
| 2026-12-18 | Prompt v2, `max_tokens` 8000, NULL and row/ID citation rules | The first real recording got wrong figures past validation (NULL from LAG row 0; C9's value shown for C4) and one run was cut off at 2000 tokens. Fixed in code first, then re-recorded. |
| 2026-12-18 | Archive the failed v1 recording in `docs/evidence/` instead of deleting it | Honest evidence for LLM_USAGE.md; replay only reads `replays/`, so it cannot affect results. |
| 2026-12-21 | Data checks are app queries stored outside `queries`; failures warn, they don't block | Keeps replays, saved reports and check 5 valid with no prompt change; a bad DB still shows its figures, with the problem rows named. |
| 2026-12-21 | Public GitHub repo `justicebajaj161/business-data-investigator`; history rewritten to the GitHub noreply email | The brief asks for a Git repository; user asked for public. The noreply address keeps the personal email out of public commit metadata. |
| 2026-12-21 | Video narration file kept outside the repo | User asked for it not to be pushed. |

## Change log (newest first)
- **2026-12-21 M7 brief-compliance pass:** Re-read the official brief (Alternative D) line by line. One gap found: "validate key relationships and amount units" was only done at build time. Added `investigator/data_checks.py` (8 read-only checks through the guarded tool: orphan orders/refunds, integer non-negative cents via `typeof` since the schema is not STRICT, ISO dates via `date(x) IS NOT x`, refunds per order ≤ order amount, non-empty segment). They run before every investigation (top-level `data_checks` key, not in `queries`, so the replays, saved reports and check 5 are unaffected; no prompt change). Failures → warnings + a limitation; report section; UI line; `check-data` CLI. Demo safety: `LiveClient._record` never overwrites an existing recording (new one kept as `<hash>.<timestamp>.json`); live-mode chips say "live mode makes a new real call"; the page shows the replay dir. Bugs found on the way: (1) `ask` crashed with `UnicodeEncodeError` when output was redirected on Windows (cp1252 pipe vs "−"); the CLI now writes UTF-8, and `tests/test_cli.py` reproduces it (verified to fail without the fix). (2) `build_db.py --out` crashed printing a path outside the repo, or any relative path; it now resolves the path (rebuild still byte-identical, same sha256). (3) The data-checks summary wrapped under its ▸ marker (seen in a screenshot); fixed with a shrinkable span. (4) The two saved "Why did net sales fall…" reports looked identical in the sidebar; reports run on another DB now carry a badge ("original seed DB"). (5) `ask` printed `Saved: var/investigations/…` even when `VAR_DIR` pointed elsewhere; it now prints the real path (test added). New `docs/BRIEF_COMPLIANCE.md`; README, CLAUDE.md updated. Git history rewritten to the GitHub noreply email before the first public push (trees, dates and messages identical per commit; commit IDs cited in docs updated). Live dry run of the demo question "How did net sales change from September to October?" with `LLM_REPLAY_DIR=var/demo-replays`: complete, 6/6 queries, 0 warnings, partial October flagged by both the model and the app; figures match V1 (Sep 55,500/10,000/45,500; Oct 22,500/500/22,000). `replays/` unchanged. Tests 91 → 97.
- **2026-12-18 M6 docs:** New README.md (the pack README moved to docs/STARTER_PACK_README.md), PRESENTATION.md, LLM_USAGE.md; ai-workflow templates renamed to manifest.json + README.md and completed (9 categories, 13 records; sanitized user settings + plan snapshot in ai-workflow/claude-code/); ai-workflow/.env.example lists the real names; README screenshot of the real investigation. Every documented command was run first (replay main/seed/follow-up via CLI, replay miss, simulations). Corrections made while writing: the README first claimed the statement check scans for write keywords (it does not; the authorizer stops `WITH … DELETE`), and the NULL count / false-positive history was corrected after re-checking the archived reports. Link, env-name and manifest-path checks pass.
- **2026-12-18 M3 recording + M5 results:** The first live recording (prompt v1) surfaced 4 problems: (1) `{{Q1.net_change_cents}}` cited LAG's NULL row 0, so the accepted report said "fell by NULL"; (2) "negative for C4 ({{Q5.net_cents[0]}})" showed C9's value; (3) the follow-up's `submit_report` was cut off at `max_tokens` 2000 three times and failed; (4) a validator bug rejected "September 2026." (year before a full stop). Fixes: `references.py` rejects NULL cells and rows whose record ID (RF/O/C) doesn't match the ID named just before the token (trailing-subject rule, so "O2 and O4 … respectively" passes; a first, stricter version had false positives on real text and was refined before re-recording); year rule allows trailing `.`/`,`; `agent.py` sends a truncation-specific repair on `finish_reason=length`; `ScriptedClient` steps can set `_finish`; default `max_tokens` 8000; `prompts/system_v2.md` + `PROMPT_VERSION="v2"`. +6 tests from the real failures. Re-recorded: 3/3 complete_with_warnings, the v2 seed run hit the NULL rule live and self-repaired. All reports checked by hand against the reference values. `run_checks.py`: 5/5 PASS.
- **2026-12-18 M5 (code):** `investigator/checks.py` (5 checks as expected-vs-observed rows, using saved real reports, replay and simulations), `tests/reference/reference_cases.json`, `tests/test_checks.py` (+ a meta-test that check 4 fails if the checksum changes), `scripts/run_checks.py` → CHECK_RESULTS.md. `record_replays.py` now stores the request settings in `reports/index.json` so replay rebuilds identical requests. Check 4 passes. Fixed a sloppy keyword derivation (`"gross".rstrip("s")`) → explicit map.
- **2026-12-18 M4:** `investigator/web.py` (FastAPI: config, list, ask, get, export.md/json) + `static/{index.html,style.css,app.js}` (one page: ask + example and recorded chips, labeled simulation picker, status banner, budget meter, answer with clickable citation chips, KPI row + SVG bridge chart + change table, facts, "Not supported by the data" box, segment table, assumptions/definitions, limitations/warnings, query inspector, investigation log, follow-up, reproduce). Chart follows the dataviz skill (diverging blue/red pair validated for CVD in light and dark, 24px bars, 4px data-end, hairline grid, legend + direct labels, tooltip + keyboard focus, table twin). Screenshot review caught and fixed: `hidden` overridden by `display:flex`, bold subtitles, auto-scroll hiding the header, a literal "null" in the header, and a Cascadia ligature rendering SQL `>=` as `≥`. Agent/config now show the DB as a repo-relative path (both DB files are named seed.sqlite). Added `tests/test_web.py`.
- **2026-12-18 M3 (code):** added `prompts.py` + `prompts/system_v1.md`, `references.py` (citation tokens + `|abs`, bare-number rule, warnings), `llm.py` (Live/Replay/Scripted clients, request-hash recordings), `agent.py` (loop: 6-attempt budget, ≥2 successful queries, ≤2 repairs, ≤10 turns, app verification V1/V2, coverage limitations), `report.py` (pydantic submission + Markdown export), `store.py`, `service.py`, `simulations.py` (5 scenarios), `__main__.py` CLI, `scripts/record_replays.py`, `.env.example`. Bugs found by tests and fixed: (1) `build_request` aliased the live messages list, so stored request snapshots changed after the call; it now copies. (2) Blank `.env` values crashed or disabled defaults; blank now means default. (3) The year rule would have allowed "2000 cents"; years are narrowed to 2020–2039 and never next to a unit. Also narrowed the causal heuristic to customer-behavior words, because "fell because refunds rose" is arithmetic.
- **2026-12-18 M2:** added `investigator/{config,domain,sql_tool,metrics}.py` and `tests/{conftest,test_sql_tool,test_metrics}.py`. Found and fixed two issues in the smoke test: (1) the error said `LIMIT_VARIABLE_NUMBER` instead of `DELETE` because sqlite3 constants collide, fixed with an explicit action-code table; (2) recursive CTEs were blocked because SQLite reports a READ on the CTE name, fixed by denying only real non-business objects and `sqlite_*`/`pragma_*`. 44 tests pass.
- **2026-12-18 M1:** added `data/extension_rows.json`, `scripts/build_db.py`, `scripts/compute_expected.py`, `tests/reference/expected_extended.json`, `data/DATA.md`, and built `data/seed.sqlite`. `compute_expected --check`: seed OK, extended OK. Added `.gitignore`, `requirements.txt`, `pyproject.toml`, `CLAUDE.md`, this file.
- **2026-12-18 M0:** `git init`. Commit `9b821b0` = pristine starter pack.

## Known issues / limitations
- **Prose around tokens is not machine-checked.** Figures are always executed values, but the words connecting them come from the model. In the recorded follow-up: (a) the headline compares the small segment's refund *increase* (+7,000) with *total* September refunds (10,000) instead of the total increase (+9,000); (b) an unsupported-explanation line says the large segment had "only one refund in each period" (it had 0 in August, 1 in September). Both are in the saved report as recorded (replays are never edited).
- Number-word warnings skip "one"/"single" (too common to flag), so (b) was not caught.
- The row/ID citation rule only knows record IDs (RF/O/C). A wrong row in a segment-level table (e.g. citing the `large` row after writing "small") is not caught; the app-verified segment table (V2) is the cross-check.
- All three saved reports are `complete_with_warnings` because the model typed "two" (O3's two refunds) instead of citing a count. That is correct and shown for human review.

## Next steps
1. (User) Record the 3–5 minute video (the narration script lives outside the repo, in the user's Documents folder), upload it unlisted, and add the link to README + PRESENTATION.md.
2. Optional improvements (budget left ≈ 1.25 h): (a) row/ID rule for segment names (`small`/`large`); (b) a review warning when a sentence compares a `*_change_cents` token with a level token; (c) add "one" to number-word warnings only in "one refund/order" phrases; (d) a project hook running pytest before commits. Any prompt change → bump PROMPT_VERSION, re-record, re-run checks, update docs (README, LLM_USAGE, ai-workflow/manifest.json).

## Time log (8-hour budget)
| Milestone | Approx. time |
|---|---|
| M0 research + plan | 0.5 h |
| M1 data | 0.5 h |
| M2 SQL tool + metrics | 0.75 h |
| M3 LLM loop (code + tests) | 1.75 h |
| M4 UI + export | 1.25 h |
| M5 checks (code) | 0.5 h |
| M3 live recording + fixes + M5 results | 0.75 h |
| M6 docs | 0.75 h |
| M7 brief-compliance pass | 0.5 h |
| **Total (estimate)** | **≈ 7.25 h** |
