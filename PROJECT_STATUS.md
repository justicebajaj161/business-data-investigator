# Project status

> **Every session: read this first. After any change, update the "Current state", "Change log" and "Next steps" sections.**
> Last updated: 2026-12-18

## Current state
- **Milestone in progress:** M2 (read-only SQL tool + guardrails)
- **Works now:** the extended DB builds deterministically (10/30/8), and the independent expected values are cross-checked (seed + extended).
- **Tests:** none yet (start in M2)
- **Live LLM recordings:** none yet (M3; needs `LLM_API_KEY` in `.env`)

## Milestones
| # | Milestone | Status |
|---|---|---|
| 0 | Research + plan (Step 0) | done |
| 1 | Data: extended DB + independent expected values | done |
| 2 | Read-only SQL tool + guardrails + tests | in progress |
| 3 | LLM loop + replay recording (real calls) | todo |
| 4 | UI + report export | todo |
| 5 | 5 demonstration checks + CHECK_RESULTS.md | todo |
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
- **2026-12-18 M1:** added `data/extension_rows.json`, `scripts/build_db.py`, `scripts/compute_expected.py`, `tests/reference/expected_extended.json`, `data/DATA.md`, and built `data/seed.sqlite`. `compute_expected --check`: seed OK, extended OK. Added `.gitignore`, `requirements.txt`, `pyproject.toml`, `CLAUDE.md`, this file.
- **2026-12-18 M0:** `git init`. Commit `e063e35` = pristine starter pack.

## Known issues / limitations
- (none yet)

## Next steps
1. M2: `investigator/sql_tool.py` + `tests/test_sql_tool.py` (write rejection, checksum unchanged, malformed SQL, empty result, timeout, row cap).

## Time log (8-hour budget)
| Milestone | Approx. time |
|---|---|
| M0 research + plan | 0.5 h |
| M1 data | 0.5 h |
