# First real recording (prompt v1), kept as evidence

These are the **first real DeepSeek runs** of this project (2026-12-18, `deepseek-flash`, thinking disabled,
temperature 0, `max_tokens` 2000, prompt `v1`). They are **not used by the app**: replay mode reads only `replays/`
at the repository root. They are archived unchanged (never hand-edited) because they show the failures that led to
prompt `v2` and to stricter validation. See `LLM_USAGE.md` and `PROJECT_STATUS.md`.

| Case | Status | What went wrong |
|---|---|---|
| `main-extended` | complete (accepted) | **Wrong figures got through.** The model cited `{{Q1.net_change_cents}}` (row 0 by default), but `LAG()` leaves row 0 NULL, so the answer read "fell by **NULL**". It also wrote "negative for C4 ({{Q5.net_cents[0]}})", but row 0 of Q5 is customer C9, so the report showed C9's figure for C4 (and C6's for C9). |
| `followup-segments` | failed | `submit_report` was cut off at `max_tokens=2000` three times in a row (`finish_reason=length`). The repair message only said "not valid JSON", so the model could not tell why. |
| `main-seed` | complete_with_warnings (accepted) | **Same NULL problem:** the accepted answer reads "refunds rose by **NULL** … dropped by **NULL**". Before that, "in September 2026." was rejected as a typed figure because the year rule did not allow a year before a full stop (a validator bug, not a model error). The model also typed "Only 2 customers", which was correctly rejected. |

Fixes (all covered by tests named after these failures):
- `references.py`: NULL cells cannot be cited (the problem names the usable rows); the cited row must belong to the
  record ID named just before the token; a year may precede `.`/`,` at the end of a clause.
- `agent.py`: a cut-off `submit_report` gets a truncation-specific repair message.
- `config.py`: default `max_tokens` 2000 → 8000.
- `prompts/system_v2.md`: row-index and NULL rules, plus a length budget for the report.

Re-running the final validator over these v1 submissions flags the 12 NULL citations (9 main, 3 seed) and the two
wrong-row citations, and nothing else. Two earlier versions of the row rule rejected correct sentences ("O2 and O4
had A and B respectively"; "RF5 (…) on order O15 …, RF6 (…)"). They were found this way and fixed before re-recording.
