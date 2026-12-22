# Presentation: Business Data Investigator (written walkthrough, about 4 minutes to read)

The brief accepts "a 3–5-minute recording, a few slides, or a written walkthrough". This is the written walkthrough.
The findings come from the saved real investigations in `reports/`, and every number was checked by hand against
independently computed expected values.

![The investigation page showing the recorded real investigation](docs/screenshots/investigation.png)

## 1. The problem (30 s)

A manager asks: *"Why did net sales fall from August to September?"* The data is three small tables: customers,
orders and refunds. Two things make this harder than it looks:

- The metrics have **this business's** definitions. Gross is counted by order date, refunds by refund date, and net is
  gross minus refunds. Periods are half-open UTC dates and money is integer cents. A model with general knowledge of
  "net sales" will happily use its own definition.
- There is a trap. One order (O3) has **two refunds**. Joining refunds to orders and summing the order amounts counts O3
  twice, and September gross jumps from 55,500 to 60,500.

So I built the tool to make the LLM *investigate*, while the app makes sure every number is **true and traceable**.

## 2. The approach (90 s)

**The model asks; SQL answers; the app checks.**

1. Before the model starts, the app validates the database itself with 8 read-only checks: every order has a
   customer, every refund has an order, amounts are non-negative whole cents, dates are valid, and no order is refunded
   beyond its amount. A failure becomes a visible warning with example rows.
2. The model gets the schema, the data coverage and the metric definitions in its prompt, plus two tools: `run_sql` and
   `submit_report`.
3. `run_sql` is read-only in four independent layers: a statement check, a SQLite authorizer allowing only the 3
   tables, a database opened `mode=ro` + `query_only`, and a timeout plus row cap. There are 6 attempts per question,
   and failures count. Every attempt is logged against the question.
4. The model **never types a figure**. It writes citation tokens like `{{Q4.refunds_change_cents}}`, and the app
   replaces each one with the exact executed cell. A bare number, a NULL cell, a failed query or a row from the wrong
   record is rejected, and the model gets a repair turn.
5. After the model submits, the app runs its **own** canonical queries for the same periods. The decomposition
   (net change = gross change − refunds change), the bridge chart and the segment table come only from these.
6. The report separates **observed facts**, each linked to queries, from a box titled **"Not supported by the data"**:
   refund reasons are not recorded, so ideas like "quality problems" are listed there as untested possibilities.

Every real model response is recorded, so **anyone can replay the exact investigation without an API key**. Simulated
failures (API error, malformed SQL, write attempt, invalid output, query limit) are scripted and labeled *simulated*.

## 3. What the investigation found (60 s)

On the extended dataset (10 customers, 30 orders, 8 refunds, built from the supplied seed):

| | August | September | Change |
|---|---:|---:|---:|
| Gross sales | 54,000 | 55,500 | **+1,500** |
| Refunds | 1,000 | 10,000 | **+9,000** |
| Net sales | 53,000 | 45,500 | **−7,500** |

- Net fell **even though gross rose**. The drop is entirely refund-driven.
- The **small** segment accounts for +7,000 of the +9,000 refund increase (8,000 vs 1,000). Large added 2,000.
- **5,000 cents** of September's refunds are on orders placed in August (RF5 is a full refund of O15, plus RF6). They
  reduce September's net without any September gross to offset them.
- O3's two refunds (2,000 + 1,000) are counted **once** in gross. The model's own queries aggregate orders and refunds
  separately, and the app's check would catch the 60,500 trap.
- On the original seed, the same question gives net 9,000 → 7,000 (−2,000), matching the supplied expected results.

The model followed up on its own: after seeing refunds jump, it broke refunds down by segment and by whether the
refunded order was older, then listed the individual refunds.

## 4. What went wrong, and how I knew (45 s)

The **first real recording** got wrong numbers past validation. The model cited a `LAG()` change from row 0, which is
NULL, so the accepted report said net sales "fell by **NULL**". It also wrote "negative for C4 ({{Q5.net_cents[0]}})",
but row 0 was customer C9. A third run was cut off at the output-token limit three times and failed.

I found these by reading the reports against the hand-verified values, not by trusting "complete". I then added two
validator rules (no NULL citations; the cited row must belong to the ID named next to it), a truncation-specific repair
message and a higher token limit, and a prompt v2. Before re-recording, I re-ran the new validator over the old
submissions. It flagged those errors (and NULLs in the seed report too). The first two versions of the row rule also rejected
correct sentences, so I refined it before spending another API call.
In the re-recording the model hit the NULL rule live and corrected itself. The failed run is archived as evidence.

## 5. Proof and limits (30 s)

- **5 of 5 demonstration checks pass** (82 expected-vs-observed assertions in `CHECK_RESULTS.md`). Expected values are
  hand-computed and cross-checked by a separate pure-Python script; they are never taken from app output. There are
  97 offline tests.
- **Limits:** figures are guaranteed, but the *words* between them are still the model's. The recorded follow-up
  compares a +7,000 increase with a 10,000 total, and one untested-explanation line miscounts the large segment's
  refunds. The tables next to them are correct. Next, I would add checks for that kind of comparison, and segment-row
  citations.

## 6. See it yourself (about 2 minutes, no API key)

After the setup in [README → Quick start](README.md#quick-start-no-api-key-needed):

```bash
.venv/Scripts/python -m investigator serve          # open http://127.0.0.1:8000 and click a saved report in the sidebar
.venv/Scripts/python scripts/run_checks.py          # the 5 demonstration checks -> CHECK_RESULTS.md
.venv/Scripts/python -m investigator ask "Why did net sales fall from August to September?" --simulate write_attempt
```

In the page, click any underlined figure to jump to the query that produced it. The last command shows a labeled
*simulated* write attempt being rejected and counted against the 6-query limit. Every requirement of the brief is mapped
to its code and proof in [docs/BRIEF_COMPLIANCE.md](docs/BRIEF_COMPLIANCE.md).
