# AI workflow used during this exercise

The machine-readable record is [`manifest.json`](manifest.json). The narrative and the correction example are in
[`../LLM_USAGE.md`](../LLM_USAGE.md).

## Tools and models

**Development time**
- **Claude Code 2.1.352** (CLI) on Windows 11, model **Claude Opus 5.5** (`claude-opus-5-5`). The user-level settings
  select `model: "opus"` and effort `xhigh` (sanitized copy: [`claude-code/user-settings.sanitized.json`](claude-code/user-settings.sanitized.json)).
  Plan mode was used for the Step 0 research and plan ([`claude-code/plan-2026-12-18.md`](claude-code/plan-2026-12-18.md)).
- Built-in **web-fetch subagent**: used once, plus one follow-up message, to read the DeepSeek API docs before wiring the client.
- Bundled **`dataviz` skill**: invoked once before building the bridge chart.
- The pack's **`generate-assignment-data`** skill: read as guidance; not installed or invoked.
- Not AI: Python 3.12.10, git 2.56, headless Chrome for screenshots that the assistant then inspected.

**Run time (inside the application)**
- DeepSeek **`deepseek-flash`** via `https://api.deepseek.com` (OpenAI-compatible chat completions with tool calling).
- Parameters: thinking disabled (`extra_body {"thinking":{"type":"disabled"}}`), `temperature 0`, `max_tokens 8000`
  (2000 in the superseded first recording), 90 s timeout, one retry on 429/5xx/timeouts.
- App limits: 6 query attempts per question, 10 model turns, 2 repair turns, 2 s SQL timeout, 200 result rows.
- The exact settings of the saved recordings are in `reports/index.json`, and every `replays/*.json` holds its full request.

## Configuration files

| What | Path | Notes |
|---|---|---|
| Project instructions for Claude Code | `CLAUDE.md` | auto-loaded. Imports `PROJECT_STATUS.md`. Restore: keep it at the repo root. |
| Project status / session handoff | `PROJECT_STATUS.md` | status, decisions log, dated change log, known issues, next steps |
| Plan (plan mode) | `ai-workflow/claude-code/plan-2026-12-18.md` | snapshot of the approved plan |
| User-level Claude Code settings | `ai-workflow/claude-code/user-settings.sanitized.json` | applicable keys only. `theme` and `autoUpdatesChannel` omitted. To restore, merge into `~/.claude/settings.json`. |
| App system prompt (current) | `investigator/prompts/system_v2.md` | `PROMPT_VERSION = "v2"` in `investigator/prompts.py` |
| App system prompt (first version) | `investigator/prompts/system_v1.md` | used by the archived first recording; git commit `b3c109a` |
| App tool definitions | `investigator/prompts.py` (`TOOLS`) | `run_sql`, `submit_report` |
| App repair / validation messages | `investigator/agent.py`, `investigator/references.py` | what the model is told when a report is rejected |
| App model settings | `investigator/config.py`, `.env.example` | defaults, overridable by environment |
| Environment variable names | `.env.example`, `ai-workflow/.env.example` | names only |
| Skills | `skills/generate-assignment-data/SKILL.md` (pack), `dataviz` (bundled with Claude Code, not exportable) | |
| Hooks, plugins, MCP, custom subagents | none | `not-used` |

Earlier versions are preserved in git history: one commit per milestone, the first being the pristine starter pack
(`9b821b0`).

**Redactions:** `LLM_API_KEY` is never stored. The assistant only checked whether it was set and never printed the
value. Recordings contain the request body without the `Authorization` header. No personal data is included.

## One workflow example

**Instruction (from the brief I gave):**
> "Real model calls are required. Save every real request/response to disk (replay files) … REPLAY MODE … reproduces
> the same queries, results and report."

**Configuration that affected it:** `CLAUDE.md` invariants 5 and 7 ("The model never types figures"; "Never hand-edit
`replays/` … bump `PROMPT_VERSION` and re-record live"), `investigator/prompts/system_v1.md`, and `scripts/record_replays.py`.

**How the result was checked:** after the first live recording, the assistant did not stop at the status line. It read
the three Markdown reports against `tests/reference/expected_extended.json`. Two "complete" reports contained
`**NULL**` figures (a `LAG()` change cited from its NULL first row), and one showed customer C9's value labelled as C4:

```text
Net sales fell from August to September 2026 by **NULL** [Q1] even though gross sales rose by **NULL** [Q1] …
Customer-level net sales in September were negative for C4 (**2,000 cents ($20.00)** [Q5]) …   <- row 0 is C9
```

**Correction:** new validator rules (no NULL citations; the cited row must match the record ID named before the
token), tested first against the archived submissions, a truncation-specific repair message, `max_tokens` 8000, and
prompt **v2**. Then a full re-recording. The first recording is kept unchanged in
`docs/evidence/first-recording-2026-12-18/` with a README. Details: [`LLM_USAGE.md`](../LLM_USAGE.md).

## Reproduce or replay

Requirements: Python 3.12 and the packages in `requirements.txt`. No API key is needed for replay.

```bash
python -m venv .venv && .venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest                       # 97 offline tests
.venv/Scripts/python scripts/run_checks.py           # 5 checks -> CHECK_RESULTS.md (uses the saved real responses)
.venv/Scripts/python -m investigator --mode replay ask "Why did net sales fall from August to September?"
.venv/Scripts/python -m investigator serve           # page; replay mode is the default without .env
```

Replay looks up `replays/<sha256 of the canonical request>.json`. Each file is labeled `real` with its timestamp,
model, prompt version and full request/response. To make new real recordings, copy `.env.example` to `.env`, set
`LLM_API_KEY`, and run `scripts/record_replays.py --clean`. **No hooks run in this project.** The Claude Code
configuration (`CLAUDE.md`) only takes effect when Claude Code is opened in this folder.

## Decisions and limitations

- **Why this setup:** one capable coding assistant with project memory (`CLAUDE.md` + `PROJECT_STATUS.md`) fit an 8-hour,
  single-developer task. Subagents, hooks or plugins would have added configuration without changing the outcome.
  The docs fetch was the one place a subagent helped, by keeping a long web page out of the main context.
- **Verification over trust:** every number was produced by running code. Expected values are independent of the app,
  and the real recordings were read by hand. This is how the NULL and wrong-row citations were found.
- **What I would change:** add a project-level Claude Code hook that runs `pytest` before each commit, and record the
  development session's own model calls. The Claude Code conversation itself is not exportable as configuration, so
  the plan snapshot, the git history and `PROJECT_STATUS.md` are the durable record instead.
- **Statuses used here:** `used` (Claude Code, web-fetch subagent, dataviz, generate-assignment-data as guidance,
  CLAUDE.md, prompts, tools, env names), `redacted` (`LLM_API_KEY`), `not-used` (hooks, plugins, MCP, custom
  subagents), `not-exportable` (built-in subagent and bundled skill internals).
