# Brief compliance: Alternative D, requirement by requirement

Each requirement of the Alternative D brief, where it is implemented, and how it is proven. Paths are repo-relative.
"Check N" means a row in [`CHECK_RESULTS.md`](../CHECK_RESULTS.md), produced by `scripts/run_checks.py`. Test names refer
to functions in `tests/`. Everything listed runs offline with `.venv/Scripts/python -m pytest`.

## Dataset

| Requirement | Where | Proof |
|---|---|---|
| Use `customers`, `orders`, `refunds` from `tasks/data/`; IDs link refunds → orders → customers | `tasks/data/schema.sql` (unchanged), `data/seed.sqlite` | `test_only_the_three_business_tables_are_readable`; data checks 1–2 |
| Gross by `order_date`, refunds by `refund_date`, net = gross − refunds; UTC, half-open periods | `investigator/domain.py`, `investigator/metrics.py`, prompt `investigator/prompts/system_v2.md` | `test_extended_db_monthly_totals`, `test_seed_db_matches_supplied_expected_results`, check 1 |
| Integer USD cents; aggregate orders and refunds separately before combining | `metrics.py` (separate CTEs), `domain.format_cents` (int only) | `test_canonical_sql_aggregates_separately_and_inlines_only_dates`, `test_money_formatting_is_integer_only`, `test_float_results_are_flagged`, check 2 |
| Refund segment = segment of the customer on the original order | `metrics.py` segment query, prompt rule | `test_extended_db_segments_match_and_add_up_to_totals`, check 3 |
| Extend toward 10 customers / 30 orders / 8 refunds, keep IDs, the refund-driven change and the multi-refund order | `data/extension_rows.json`, `scripts/build_db.py`, [`data/DATA.md`](../data/DATA.md) | `build_db.py` validates on build; `compute_expected.py --check` |
| Commit the final DB and generation method (random seed if used) | `data/seed.sqlite`, `scripts/build_db.py`; DATA.md: deterministic, no random seed | a rebuild produces a byte-identical file (same sha256), checked 2026-12-21 |
| Recalculate expected totals independently; never use the app as the answer key | `scripts/compute_expected.py` (pure Python, no SQL, no app imports) → `tests/reference/expected_extended.json` | `compute_expected.py --check` (seed + extended OK) |
| Five reference cases, verified by calculation before evaluating the app | `tests/reference/reference_cases.json` | checks 1–5 |
| State ambiguities instead of inventing policy | README → "Data, assumptions and ambiguities" (8 listed) | — |
| Label simulations; report failed checks | `investigator/simulations.py` (label `simulated`); CHECK_RESULTS.md shows pass/fail per check and per assertion | `test_simulated_run_save_load_and_export`, check 4 |

## Data processing

| Requirement | Where | Proof |
|---|---|---|
| **Validate key relationships and amount units** | `investigator/data_checks.py`: 8 read-only checks on the DB in use (orphans, integer non-negative cents, ISO dates, refunds ≤ order, segment), run before every investigation and by `python -m investigator check-data`; failures become warnings + a limitation | `tests/test_data_checks.py` (each injected problem fails exactly its check; both supplied DBs pass), `test_check_data_passes_on_the_final_db_and_fails_on_bad_data` |
| Give the model the schema and the metric definitions so familiar names don't override them | `investigator/prompts.py` + `prompts/system_v2.md` | `test_system_prompt_contains_schema_definitions_and_limits` |
| Read-only query tool returning columns, rows, and a clear error | `investigator/sql_tool.py` (`QueryOutcome`) | `test_select_returns_columns_and_rows`, `test_malformed_sql_returns_clear_sql_error`, `test_empty_result_is_a_success_with_zero_rows` |
| Retain every attempted query and its result or failure, linked to the question | each investigation's `queries` list (also failed/rejected/not executed) + append-only `var/query_log.jsonl` keyed by investigation ID and question (`investigator/store.py`) | `test_seventh_query_is_not_executed_and_run_is_incomplete`, `test_write_attempt_rejected_db_unchanged_and_counted` |

## Analytics and insights

| Requirement | Where | Proof |
|---|---|---|
| Model requests SQL through the tool and uses the first result to choose at least one follow-up | `investigator/agent.py` (two tools; a report before a second successful query is rejected) | `test_report_without_a_follow_up_query_is_rejected`; the 3 real reports in `reports/` |
| Totals computed in SQL/app; reported figures connected to executed results | citation tokens `{{Qn.col[row]}}` resolved by `investigator/references.py`; bare numbers rejected; app verification V1/V2 | `test_tokens_resolve_to_exact_cells_with_units_and_signs`, `test_typed_figures_are_rejected_then_repaired`, `test_null_and_wrong_row_citations_are_rejected_then_repaired` |
| Multiple refunds per order don't multiply order amounts | separate aggregation | `test_multi_refund_order_gross_counted_once`, check 2 |
| State date ranges, units and material assumptions | report header (periods, unit), standard + model assumptions, partial-period limitation | `test_partial_period_is_flagged`, check 3 |
| Explain how gross and refunds contribute; refunds don't establish *why*; name missing evidence | report `contribution` field, bridge chart, "Not supported by the data" section, causal-language warnings | `test_causal_claim_in_a_fact_is_flagged`, check 5 |

## Dashboard / visualization

| Requirement | Where | Proof |
|---|---|---|
| One investigation page: question input, concise explanation, table or chart | `investigator/web.py`, `investigator/static/` (answer, KPI row, bridge chart + table, segment table) | `test_page_and_config`; screenshot `docs/screenshots/investigation.png` |
| Inspect executed SQL and result tables | "Executed SQL and results" panel; citation chips jump to the query | `test_web.py` (API returns queries + results); screenshot |
| Follow-up question using the investigation's context | "Ask a follow-up"; parent context passed as quoted data, fresh 6-query budget | `test_follow_up_carries_parent_context_as_data`, `test_follow_up_links_to_parent`, check 3 |
| Save or export question, definitions, assumptions, queries, results, explanation | JSON + Markdown export (`export.md` and `export.json` endpoints, CLI `show`), saved under `var/investigations/`; DB checksum + rerun command in "Reproduce" | `test_simulated_run_save_load_and_export` |

## Technical implementation

| Requirement | Where | Proof |
|---|---|---|
| At most 6 query attempts per question, errors and retries included; stop with partial results | `agent.py` budget; a 7th attempt is recorded `not_executed`, status `incomplete` | `test_seventh_query_is_not_executed_and_run_is_incomplete`, check 4 |
| Query time and result-size limits | `sql_tool.py`: progress-handler timeout (2 s), row cap (200, `truncated`) | `test_timeout_stops_runaway_query`, `test_row_cap_truncates_and_warns` |
| Read-only through DB or tool permissions; reject writes; only the 3 tables | four layers in `sql_tool.py`: statement check, sqlite3 authorizer, `mode=ro` + `query_only`, limits | `test_write_and_admin_statements_are_rejected`, `test_layer2_authorizer_blocks_writes_even_on_a_writable_connection`, `test_layer3_database_level_readonly_without_validator_or_authorizer`, check 4 |
| Malformed SQL, empty results, model/API failures handled visibly | events, statuses and banners; 5 labeled simulations | `test_malformed_sql_is_reported_and_the_model_can_recover`, `test_api_error_fails_visibly`, `test_invalid_output_fails_after_repair_budget`, `test_http_errors_map_to_categories` |
| Save actual responses, model/prompt configuration and results for replay; label incomplete runs | `investigator/llm.py` records every live call to `replays/<hash>.json` (never overwritten); `reports/` + `reports/index.json` (settings); `ReplayClient` | `test_record_then_replay_reproduces_the_investigation`, `test_a_live_rerun_never_overwrites_an_existing_recording`, `test_replay_miss_is_a_clear_failure`, check 5 |

## Minimum demonstration

All five pass; see [`CHECK_RESULTS.md`](../CHECK_RESULTS.md) (expected vs observed per assertion), produced by
`scripts/run_checks.py` from `investigator/checks.py` and also run by `tests/test_checks.py`.

## Code generation, model integration and AI setup

| Requirement | Where |
|---|---|
| One example of giving an AI tool a task, checking and correcting the output | [`LLM_USAGE.md`](../LLM_USAGE.md) (the v1 "fell by NULL" and wrong-row citations, found by checking a real run, fixed in code, re-recorded) |
| Working programmatic model integration + saved real responses | `investigator/llm.py` (`LiveClient`, DeepSeek OpenAI-compatible API); `replays/` (18 real responses), `reports/` (3 real investigations) |
| Label cached responses and simulated failures | labels `real` / `replayed` / `simulated` / `app` on every model call, query and page banner |
| Credentials out of the repo | `.env` gitignored; `.env.example` and `ai-workflow/.env.example` list names only; keys never written to recordings (`test_record_then_replay_reproduces_the_investigation`, `test_api_key_is_never_in_repr_or_public_summary`) |
| AI setup: manifest.json + README.md, sanitized config, earlier versions | [`ai-workflow/`](../ai-workflow/) (manifest, README, sanitized settings and plan snapshot), `CLAUDE.md`, `PROJECT_STATUS.md`; prompt v1 kept beside v2; archived v1 recording in `docs/evidence/` |

## Submission

| Item | Where |
|---|---|
| Git repository with solution, dependencies, small sample and replay files, no sensitive data | this repository; `requirements.txt`, `pyproject.toml` |
| Dataset and starter material, additions, generation method, assumptions, five checked reference cases | `tasks/data/` (unchanged), `data/`, `scripts/`, `tests/reference/` |
| README: setup, run, architecture, model configuration, data assumptions, time spent, limitations, keyless replay | [`README.md`](../README.md) |
| Brief presentation | [`PRESENTATION.md`](../PRESENTATION.md) (written walkthrough) |
| LLM usage note | [`LLM_USAGE.md`](../LLM_USAGE.md) |
| AI configuration | [`ai-workflow/`](../ai-workflow/) |
| Check results | [`CHECK_RESULTS.md`](../CHECK_RESULTS.md) |

## Optional enhancements

Not attempted; the required flow came first. The closest existing pieces: the model picks the periods from the question (any
month pair works), and the saved reports can be replayed and exported.

## Known gaps

The words around cited figures are written by the model and are not machine-checked. See README → Known limitations for
the two wording errors in the recorded follow-up, kept as recorded.
