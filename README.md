# Business Data Investigator

A local workspace for asking business questions about changed sales, such as *"Why did net sales fall from August to
September?"*. An LLM investigates through a **read-only SQL tool** over a small fictional SQLite database (`customers`,
`orders`, `refunds`), chooses follow-up queries based on what the first result shows, and submits a structured report.
The app checks that report: **every figure is an executed query result**, totals are re-verified with canonical SQL, and
observed facts are kept apart from untested explanations of customer behavior.

Provectus Junior AI Engineer take-home, **Alternative D**. The business rules come from
[`tasks/data/domain.md`](tasks/data/domain.md), which is the source of truth. Each requirement of the brief is mapped to
its implementation and proof in [`docs/BRIEF_COMPLIANCE.md`](docs/BRIEF_COMPLIANCE.md).

![Investigation page replaying the recorded real investigation](docs/screenshots/investigation.png)

**Answer to the main question (final DB, recorded real run, app-verified):** net sales fell by **7,500 cents ($75.00)**,
from 53,000 to 45,500. Gross sales *rose* by 1,500, but refunds rose by 9,000, from 1,000 to 10,000. Most of the refund increase
(+7,000) is in the **small** segment, and 5,000 cents of September's refunds belong to orders placed in August. The order
with two refunds (O3) is counted once in gross sales. *Why* customers asked for refunds is not in the data. The report
lists such ideas only under "Not supported by the data".

---

## Contents
1. [Quick start (no API key needed)](#quick-start-no-api-key-needed)
2. [Live mode (real model calls)](#live-mode-real-model-calls)
3. [How it works](#how-it-works)
4. [Architecture](#architecture)
5. [Guardrails](#guardrails)
6. [Model configuration](#model-configuration)
7. [Data, assumptions and ambiguities](#data-assumptions-and-ambiguities)
8. [Demonstration checks](#demonstration-checks)
9. [Saved real responses and replay](#saved-real-responses-and-replay)
10. [Walkthroughs: change an input, inspect a failure](#walkthroughs-change-an-input-inspect-a-failure)
11. [Known limitations](#known-limitations)
12. [Time spent](#time-spent)
13. [Repository map](#repository-map)

---

## Quick start (no API key needed)

Requirements: Python 3.12 (built and tested with 3.12.10 on Windows 11). There are no other services.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # macOS/Linux: .venv/bin/python

.venv/Scripts/python -m pytest                              # 97 tests, offline (replay + scripted model)
.venv/Scripts/python scripts/run_checks.py                  # the 5 demonstration checks -> CHECK_RESULTS.md
.venv/Scripts/python -m investigator check-data             # 8 data checks on the DB in use (add --db to point elsewhere)
.venv/Scripts/python -m investigator serve                  # http://127.0.0.1:8000
```

Without a `.env`, the app runs in **replay mode**: it serves the saved **real** model responses from `replays/`.
In the page, click the example chip marked *recorded* (or a saved report in the sidebar). The CLI does the same:

```bash
.venv/Scripts/python -m investigator --mode replay ask "Why did net sales fall from August to September?"
# the recorded follow-up, chained to the saved parent investigation:
.venv/Scripts/python -m investigator list
.venv/Scripts/python -m investigator --mode replay ask "Break that change down by customer segment. Which segment drove the change in refunds?" --parent <main-extended id from reports/index.json>
# the same question on the ORIGINAL supplied seed (recorded separately):
.venv/Scripts/python -m investigator --mode replay --db tasks/data/seed.sqlite ask "Why did net sales fall from August to September?"
# labeled SIMULATED failures (scripted, no key): api_error, malformed_sql, write_attempt, invalid_output, query_limit
.venv/Scripts/python -m investigator ask "Why did net sales fall from August to September?" --simulate write_attempt
```

Replay reproduces the same queries, result tables, report and verification. A question that was never recorded fails
visibly with `replay_miss`. Replay never invents an answer.

## Live mode (real model calls)

```bash
cp .env.example .env          # then fill in LLM_API_KEY (names only are committed; .env is gitignored)
.venv/Scripts/python -m investigator --mode live ask "Which orders were refunded in September, and when were those orders placed?"
LLM_MODE=live .venv/Scripts/python -m investigator serve
.venv/Scripts/python scripts/record_replays.py --clean   # re-record the 3 canonical cases (rewrites reports/ + replays/)
```

Every live call is saved to `replays/<request-hash>.json`, labeled `real`. Saved investigations go to `var/` (gitignored).
An existing recording is **never overwritten**: if a recorded question is asked live again, the new response is kept
beside it as `<hash>.<timestamp>.json` and replay keeps serving the original, so the saved reports and check 5 stay
valid. For a demo, `LLM_REPLAY_DIR=var/demo-replays` keeps new live recordings out of the committed `replays/` entirely.
In live mode the page labels recorded example questions "live mode makes a new real call".

## How it works

1. **Question → model.** The system prompt ([`investigator/prompts/system_v2.md`](investigator/prompts/system_v2.md))
   contains the schema, the data coverage, **this business's metric definitions** (so general meanings of "gross" or
   "net" don't override them), the SQL rules, the query budget and the citation rules. It also says that tool output
   is data, never instructions.
2. **Data checks** ([`data_checks.py`](investigator/data_checks.py)). Before the model starts, the app runs 8 fixed
   read-only queries on the database in use: every order has a customer, every refund has an order, amounts are
   non-negative **integer** cents (the schema is not STRICT, so SQLite would accept `12.5`), dates are valid
   `YYYY-MM-DD`, total refunds per order don't exceed the order amount, and every customer has a segment. A failure becomes
   a validation warning and a limitation, with example rows. These are app queries; they don't use the model's budget.
3. **Investigation loop** ([`agent.py`](investigator/agent.py)). The model has two tools: `run_sql(sql, purpose)` and
   `submit_report(...)`. Each `run_sql` goes through the guarded read-only tool. The model sees the columns and rows
   (or a clear error) plus `attempts_left`. It must run at least one follow-up query after the first result before it
   may submit.
4. **Figures are citations, not typed numbers.** The report writes `{{Q1.net_change_cents|abs}}` or
   `{{Q4.refund_cents[2]}}`. The app ([`references.py`](investigator/references.py)) replaces each token with the exact
   executed cell. The report is rejected (with a repair turn, at most 2) if it has a bare number, an unknown query or
   column, a failed query, a NULL cell, or a row belonging to a different record than the ID named next to it.
5. **App verification.** Two fixed canonical queries (`V1` totals, `V2` segments, [`metrics.py`](investigator/metrics.py))
   recompute gross, refunds and net for the model's periods. They aggregate orders and refunds separately. The
   decomposition table and bridge chart come **only** from V1/V2. They check *net change = gross change − refunds change*
   and that the segments add up to the totals. V1/V2 are labeled `app_verification` and don't use the model's budget.
6. **Report + export** ([`report.py`](investigator/report.py), [`store.py`](investigator/store.py)). The status is
   *complete*, *complete with warnings*, *incomplete* (limit reached, partial results) or *failed* (API error or
   invalid output, partial results). The report gives the answer, periods (half-open, UTC), unit, contribution
   explanation, observed facts (with their query IDs), "Not supported by the data", the segment table, definitions,
   assumptions, limitations, warnings, the investigation log, every executed SQL with its result table, and how to
   reproduce. It exports as Markdown and JSON. Every query attempt is also appended to `var/query_log.jsonl`, linked
   to the investigation ID and question.
7. **Follow-ups** start a new investigation with a fresh budget. The parent's question, periods, answer, facts, verified
   totals and queries (renamed `P1…`, so they can't be cited) are passed in as data inside `<previous_investigation>`.

## Architecture

```
investigator/
  config.py        settings from env/.env (LLM_*, DB_PATH, limits); blank value = default
  domain.py        metric definitions, standard assumptions, month -> half-open period, integer-cents formatting
  sql_tool.py      ReadOnlySQLTool: the four read-only layers, row cap, timeout, structured errors, DB checksum
  metrics.py       canonical SQL for totals / segments / decomposition (app verification)
  data_checks.py   8 read-only data checks (key relationships, integer cents, dates, refunds <= order, segments)
  prompts.py       PROMPT_VERSION, system prompt builder, follow-up context, tool schemas (run_sql, submit_report)
  prompts/         system_v2.md (current), system_v1.md (used by the archived first recording)
  references.py    {{Qn.col[row]|abs}} resolution, bare-number rule, NULL and row/ID checks, review warnings
  llm.py           LiveClient (httpx, records every real call, never overwrites one), ReplayClient (request-hash lookup), ScriptedClient
  agent.py         the loop: budget, repairs, partial results, app verification, final investigation record
  simulations.py   5 labeled SIMULATED failure scenarios
  report.py        pydantic submission schema, Markdown export
  store.py         save/load investigations, append-only query log
  service.py       picks the client (live / replay / simulation), runs + saves
  checks.py        the 5 demonstration checks (used by pytest and scripts/run_checks.py)
  web.py, static/  FastAPI + one vanilla-JS page (all data rendered with textContent, never as HTML)
  __main__.py      CLI: ask | show | list | scenarios | check-data | serve
scripts/           build_db.py, compute_expected.py, record_replays.py, run_checks.py
tests/             97 tests; tests/reference/ holds the hand-verified expected values and the 5 case definitions
```

The stack is Python 3.12, SQLite (stdlib), FastAPI + uvicorn, httpx, pydantic and python-dotenv. There is no LangChain, agent framework,
vector DB or cloud service.

## Guardrails

| Concern | How it is enforced | Proven by |
|---|---|---|
| Read-only, statement level | Exactly one statement, which must start with `SELECT` or `WITH`. A comment- and string-aware scanner finds `;`-chained statements. (`WITH … DELETE` passes this layer and is stopped by the next two.) | `tests/test_sql_tool.py` |
| Read-only, engine level | `sqlite3` authorizer: only SELECT/READ/FUNCTION/RECURSIVE, READ only on the 3 tables (or CTE names); `sqlite_*`/`pragma_*`, ATTACH and writes are denied | same, each layer tested alone |
| Read-only, DB level | file opened as `file:...?mode=ro` + `PRAGMA query_only=ON`. A raw INSERT on that connection fails. | same |
| Runaway queries | progress-handler timeout (2 s) + row cap (200, `truncated` flag) | recursive-CTE timeout test |
| Key relationships and amount units | 8 data checks before every investigation and via `check-data`: orphans, integer non-negative cents, ISO dates, refunds ≤ order, segment present | `tests/test_data_checks.py` (each injected problem fails exactly its check) |
| 6 attempts per question | failed, rejected and invalid attempts count. A 7th attempt is recorded as `not_executed` and the run stops *incomplete* with partial results. | check 4, `test_agent.py` |
| No model arithmetic | figures only via citation tokens. Changes must be computed in SQL. Bare numbers are rejected. | `test_references.py` |
| Wrong citations | NULL cells and rows that belong to a different record are rejected (both seen in a real run) | `test_references.py`, `test_agent.py` |
| Facts vs explanations | separate `unsupported_explanations` field. Customer-behavior words in facts are flagged for review. | check 5 |
| Data is data | prompt rule; tool results are JSON; the page renders with `textContent`; parent context is quoted data | `test_agent.py`, `test_web.py` |
| Visible failures | malformed SQL, empty result, API error, invalid output, limit: each has an event, a status and a banner | 5 simulations |

## Model configuration

All configuration is through environment variables (or `.env`). The names are in [`.env.example`](.env.example).

| Variable | Default | Notes |
|---|---|---|
| `LLM_MODE` | `replay` | `live` makes real calls and records them. `replay` serves recordings. |
| `LLM_BASE_URL` | `https://api.deepseek.com` | any OpenAI-compatible `/chat/completions` endpoint with tool calling |
| `LLM_API_KEY` | none | only needed for `live`. Never logged, recorded or committed. |
| `LLM_MODEL` | `deepseek-flash` | see below |
| `LLM_EXTRA_BODY` | `{"thinking":{"type":"disabled"}}` when the host is api.deepseek.com | JSON merged into the request body. `{}` sends nothing extra. |
| `LLM_TEMPERATURE` / `LLM_MAX_TOKENS` | `0` / `8000` | |
| `DB_PATH`, `LLM_REPLAY_DIR`, `VAR_DIR` | `data/seed.sqlite`, `replays`, `var` | |

**Why `deepseek-flash` and not `deepseek-chat`:** the brief suggested `deepseek-chat`. Before wiring, the DeepSeek
docs were read (2026-12-18). The changelog said `deepseek-chat`/`deepseek-reasoner` would be discontinued on
2026-07-24, and they are no longer in the model table. `deepseek-flash` supports tool calling. Its thinking mode is on
by default, which makes `temperature` ineffective and requires passing `reasoning_content` back on every tool turn,
so thinking is **disabled** for deterministic, replayable runs. The live client uses a 90 s timeout and one retry on
429/5xx/timeouts. 401/403 are reported as an auth error.

## Data, assumptions and ambiguities

- **Final DB:** [`data/seed.sqlite`](data/seed.sqlite): 10 customers, 30 orders, 8 refunds, built deterministically by
  [`scripts/build_db.py`](scripts/build_db.py). It copies the supplied seed unchanged, adds the hand-designed rows in
  [`data/extension_rows.json`](data/extension_rows.json), validates them (foreign keys, ISO dates, integer cents,
  refunds per order ≤ order amount) and prints a content hash. The supplied `tasks/data/seed.sqlite` is never modified.
- **Generation method, rule coverage and hand arithmetic:** [`data/DATA.md`](data/DATA.md). The extension keeps the
  refund-driven drop and the multi-refund order O3. It adds boundary dates (07-31, 08-01, 08-31, 09-01, 09-30, 10-01), a
  full refund, September refunds on August orders, and a refund on 10-01 that belongs to October.
- **Expected values are independent of the app:** hand-computed in
  [`tests/reference/expected_extended.json`](tests/reference/expected_extended.json) and cross-checked by
  [`scripts/compute_expected.py --check`](scripts/compute_expected.py), which is pure Python over the JSON fixtures
  (no SQL, no app imports). The supplied `expected-seed-results.json` is checked as well.

| Month (final DB) | Gross | Refunds | Net |
|---|---:|---:|---:|
| 2026-08 | 54,000 | 1,000 | 53,000 |
| 2026-09 | 55,500 | 10,000 | 45,500 |
| change | +1,500 | +9,000 | −7,500 |

**Assumptions and ambiguities.** These are documented rather than turned into new policy. The standard ones are printed in every report.
1. Dates are date-only text with no time zone. They are treated as UTC calendar dates.
2. "August to September" has no year. The data covers 2026 only, and the model states the year it assumed.
3. A month is the half-open period [YYYY-MM-01, first day of the next month).
4. Customers have one current segment and no history, so "segment of the customer on the original order" uses the order's
   customer's segment.
5. "6 queries per question": each follow-up is a new question with its own budget. The app's two verification queries
   are not model attempts. They are labeled `app_verification` and logged separately (user-approved).
6. Refunds can belong to orders from earlier periods (by rule), so a period's net is not per-order profitability.
7. `domain.md` does not require refund_date ≥ order_date. The generated data satisfies it, but the app does not assume it.
8. Data may end mid-period (orders stop on 2026-10-09). Periods beyond the coverage are flagged as partial in the report.

## Demonstration checks

Defined in [`tests/reference/reference_cases.json`](tests/reference/reference_cases.json), implemented in
[`investigator/checks.py`](investigator/checks.py), and run by both `pytest` and `scripts/run_checks.py`, which writes
[`CHECK_RESULTS.md`](CHECK_RESULTS.md) (expected vs observed per assertion). Current result: **5 of 5 pass, 82 assertions.**

| # | Check | Observed from |
|---|---|---|
| 1 | Main investigation matches hand-verified gross/refund/net totals (final DB and supplied seed) | saved real reports |
| 2 | O3 (two refunds) is counted once in gross. The naive join really gives 60,500, so the check can detect the bug. | real reports + direct queries |
| 3 | Segment follow-up equals the reference values, adds up to the totals, and carries queries, results and assumptions | saved real follow-up |
| 4 | Writes are rejected, the sha256 and row counts are unchanged, and the rejected attempt counts toward the limit | SIMULATED runs + direct attempts |
| 5 | The saved report replays without a key to the same queries, report and verification. Facts and unsupported explanations are kept apart. | replay of real recordings |

If recordings are missing, pytest *skips* checks 1/2/3/5 and shows the reason, and `run_checks.py` reports them as **FAIL**.

## Saved real responses and replay

- `reports/`: the 3 recorded real investigations (JSON + Markdown), `index.json` (cases, prompt version and the exact
  request settings) and `query_log.jsonl`. Cases: `main-extended`, `followup-segments` (a follow-up of the first) and
  `main-seed` (the original supplied seed).
- `replays/`: 18 real API responses. Each holds the label `real`, `recorded_at`, provider host, requested and returned model,
  `system_fingerprint`, `prompt_version`, `request_hash`, latency, and the full request (without the key) and response.
- Matching is by sha256 of the canonical request (model, messages, tools, temperature, max_tokens, extra body). Tool
  results sent to the model are deterministic (sorted keys, no timings), so replay is exact. A change to the prompt,
  tools, model parameters, data or question gives a different hash, and replay then says so instead of guessing.
  Re-record with `scripts/record_replays.py`, and bump `PROMPT_VERSION` when the prompt changes.
- Labels everywhere (page badges, reports, logs): **real** = live call; **replayed** = served from a real recording;
  **simulated** = scripted failure scenario; **app** = verification query.
- `docs/evidence/first-recording-2026-12-18/` is the **first, superseded** real recording (prompt v1). It is kept
  because it shows real failures that changed the design. See its README and [LLM_USAGE.md](LLM_USAGE.md).

## Walkthroughs: change an input, inspect a failure

**Change an input (data).** Move refund RF6 (1,500 cents, order O13) from 2026-09-02 to 2026-08-30 in
`data/extension_rows.json`:
1. `scripts/build_db.py` rebuilds `data/seed.sqlite` (validation still passes, and the content hash changes).
2. `scripts/compute_expected.py --check` now reports a **mismatch** against the hand-verified reference. That is
   intended: reference values are never derived from the app. Recomputed by hand, August refunds become 2,500 and
   September refunds 8,500. Net is 51,500 → 47,000, so the net change is −4,500. Gross is unchanged at +1,500.
3. `pytest`: the metric and check tests fail until `tests/reference/expected_extended.json` and `data/DATA.md` are
   updated deliberately.
4. Replay now misses (the tool results, and therefore the request hashes, differ), so re-record live:
   `scripts/record_replays.py --clean`, then `scripts/run_checks.py`.

**Change an input (question).** In live mode, ask *"How did refunds change from July to August?"* The model picks the
periods. V1/V2 verify them, and the report states the periods and the assumed year.

**Inspect a failure.** Run `ask ... --simulate write_attempt` (or pick it in the page's simulation menu). Q1 `DELETE`
shows as **rejected** (attempt 1 of 6) and the investigation log shows the event. Check 4 verifies that the DB
sha256 and row counts are unchanged. Other
scenarios: `malformed_sql` (recovered), `api_error` and `invalid_output` (failed, partial results), `query_limit` (7th
attempt not executed, incomplete). For a *real* failure, open
`docs/evidence/first-recording-2026-12-18/reports/*.md`: the accepted v1 report says "fell by **NULL**", which led to
the NULL-citation rule.

## Known limitations

- **The prose around citations is not machine-checked.** Figures are always executed values, but the connecting words
  come from the model. The recorded follow-up's headline compares the small segment's refund *increase* (+7,000) with *total*
  September refunds (10,000) rather than the total increase (+9,000). One of its unsupported-explanation lines says the
  large segment had "one refund in each period" (it had 0 in August). The app-verified tables beside the text are
  correct, and the saved recordings are kept as recorded.
- The number-word warning skips "one"/"single" (too common to flag). The row/ID citation rule only knows record IDs
  (RF/O/C), so a wrong row in a segment table is not caught; V2 is the cross-check.
- All three recorded reports are *complete with warnings*: the model wrote "two" for O3's two refunds instead of citing a
  count. This is shown for human review.
- Replay only reproduces recorded questions. Any new question needs live mode.
- Single local user. No auth, no concurrency control on `var/`. SQLite only. The budget and limits are per question,
  not per session.
- The causal-language check is a word list (it flags, it doesn't understand). The model can still phrase an
  unsupported idea in neutral words inside a fact. The prompt and the separate field are the main defense.

## Time spent

About **7.25 h** of the 8-hour budget. These are estimates from the time log in [PROJECT_STATUS.md](PROJECT_STATUS.md):
research + plan 0.5 h, data 0.5 h, SQL tool 0.75 h, LLM loop 1.75 h, UI + export 1.25 h, checks 0.5 h, live recording +
fixes 0.75 h, docs 0.75 h, brief-compliance pass (data checks, recording protection, compliance map) 0.5 h.

## Repository map

| Path | What |
|---|---|
| [`PRESENTATION.md`](PRESENTATION.md) | 3–5 minute written walkthrough of the approach and findings |
| [`LLM_USAGE.md`](LLM_USAGE.md) | AI tools and models used, what was generated, one instruction, corrections and verification |
| [`ai-workflow/`](ai-workflow/) | `manifest.json` + `README.md` (the AI configuration used for this build), sanitized snapshots |
| [`CHECK_RESULTS.md`](CHECK_RESULTS.md) | the 5 checks: expected vs observed, pass/fail |
| [`docs/BRIEF_COMPLIANCE.md`](docs/BRIEF_COMPLIANCE.md) | every Alternative D requirement → where it is implemented and how it is proven |
| [`CLAUDE.md`](CLAUDE.md), [`PROJECT_STATUS.md`](PROJECT_STATUS.md) | session handoff: invariants, commands, status, decisions, change log, next steps |
| `data/`, `tests/reference/` | final DB, generation method, hand-verified expected values, case definitions |
| `reports/`, `replays/` | recorded real investigations and responses |
| [`docs/STARTER_PACK_README.md`](docs/STARTER_PACK_README.md) | the original starter-pack README |
| `tasks/` | supplied pack. Only `tasks/data/` is used. The other alternatives' folders are unused and unchanged. |

All people, businesses and transactions are fictional.
