# Data: generation method and hand-verified expected values

| File | What it is |
|---|---|
| `tasks/data/seed.sqlite`, `seed.json` | **Supplied** seed (2 customers, 4 orders, 3 refunds). Never modified. |
| `tasks/data/expected-seed-results.json` | **Supplied** expected values. Valid for the seed DB only. |
| `data/extension_rows.json` | Rows **added** by this submission (8 customers, 26 orders, 5 refunds). Hand-designed. |
| `data/seed.sqlite` | **Final DB** used by the app by default (10 customers, 30 orders, 8 refunds). Built by `scripts/build_db.py`. |
| `tests/reference/expected_extended.json` | Hand-verified expected values for the final DB (stored separately from any app output). |

## Generation method

```
python scripts/build_db.py                 # copy supplied seed -> insert extension rows -> validate -> report
python scripts/compute_expected.py --check # recompute answers from JSON in plain Python; compare with reference files
```

- **Deterministic.** No random generation, so no random seed is needed. Every added row was chosen by hand to exercise a rule (see the coverage table below).
- **Seed preserved.** `build_db.py` first checks that the supplied `seed.sqlite` equals `seed.json`. It then inserts only new IDs (C3–C10, O5–O30, RF4–RF8). Seed IDs and relationships are unchanged.
- **Validated on build.** Foreign keys (`PRAGMA foreign_key_check`), real ISO calendar dates, integer non-negative cents, and *total refunds per order ≤ order amount* (domain.md, "Extend the starter").
- **Content hash** (sha256 of the canonical JSON of all rows): `5302cab4ad58022861420ea1d6c26d92789aa121964a8c0ee82c4c092c34574a`. Rebuild and compare to confirm you have identical data.
- **Answer key independence.** The expected values were first worked out by hand (below), then cross-checked by `compute_expected.py`. That script reads only JSON, uses plain loops rather than SQL, and imports nothing from the app. The app computes the same numbers with SQL, so agreement between the two is a real check.

## Rule coverage (why each added row exists)

| Case | Rows | Rule exercised |
|---|---|---|
| Refund-driven net drop, Aug → Sep | all Aug/Sep rows | Net falls even though gross rises |
| Order with multiple refunds | O3 → RF2 + RF3 (seed) | Gross for O3 counted once (5,000), not once per refund |
| Refund in a later month than its order | RF5 (O15, Aug order, refunded 09-01), RF6 (O13, Aug order, refunded 09-02) | Refunds go in the period of `refund_date` |
| Full refund | RF5 = O15's whole 3,500 | Refunds per order ≤ order amount (equality allowed) |
| Half-open start included | O10 08-01, O17 09-01, RF5 09-01 | `start <= date` |
| Half-open end excluded | O9 07-31 (not Aug), O26 10-01 (not Sep), RF8 10-01 (not Sep) | `date < end_exclusive` |
| Last day included | O16 08-31, O25 09-30 | |
| Segment via the original order | RF5 (C4 small), RF6 (C9 small), RF7 (C7 large) | Refund segment = segment of the customer on the order |
| Partial period | Oct orders end 10-09 | The app must flag that October is incomplete |

Segments: **small** = C1, C3, C4, C5, C6, C9 · **large** = C2, C7, C8, C10. Segment labels are opaque; nothing in the data defines them.

## Hand arithmetic (integer USD cents)

**August 2026 = [2026-08-01, 2026-09-01)**
- Orders, small: O1 5,000 + O10 4,500 + O11 3,000 + O13 2,000 + O15 3,500 = **18,000**
- Orders, large: O2 5,000 + O12 15,000 + O14 9,000 + O16 7,000 = **36,000**
- Gross = 18,000 + 36,000 = **54,000**
- Refunds: RF1 1,000 (O1, small) = **1,000** (small 1,000 / large 0)
- Net = 54,000 − 1,000 = **53,000**

**September 2026 = [2026-09-01, 2026-10-01)**
- Orders, small: O3 5,000 + O17 2,500 + O18 3,000 + O19 2,500 + O21 2,000 + O23 2,000 + O25 2,000 = **19,000**
- Orders, large: O4 5,000 + O20 14,000 + O22 10,000 + O24 7,500 = **36,500**
- Gross = 19,000 + 36,500 = **55,500** (O26 on 10-01 excluded)
- Refunds, small: RF2 2,000 + RF3 1,000 (both O3) + RF5 3,500 (O15) + RF6 1,500 (O13) = **8,000**
- Refunds, large: RF7 2,000 (O20) = **2,000**
- Refunds = **10,000** (RF8 on 10-01 excluded)
- Net = 55,500 − 10,000 = **45,500**. Small 11,000, large 34,500.

**Change, August → September**
- Gross +1,500, refunds +9,000, net −7,500 (check: 1,500 − 9,000 = −7,500).
- Small accounts for 7,000 of the refund increase (1,000 → 8,000) and large for 2,000 (0 → 2,000).
- 5,000 of September's refunds (RF5, RF6) are on **August** orders.

**July 2026:** gross O5 4,000 + O6 2,500 + O7 12,000 + O8 3,500 + O9 8,000 = 30,000. Refunds RF4 500. Net 29,500.
**October 2026 (partial, data ends 10-09):** gross O26 6,000 + O27 1,500 + O28 3,000 + O29 8,000 + O30 4,000 = 22,500. Refunds RF8 500. Net 22,000.

**The trap:** `SELECT SUM(o.amount_cents) FROM orders o LEFT JOIN refunds r ON r.order_id = o.order_id WHERE <September>` returns **60,500**, not 55,500, because O3 appears once per refund (+5,000). On the supplied seed the same mistake gives 15,000 instead of 10,000.

## Observations that are *not* domain rules (reported, not enforced by the app)
- Every generated refund has `refund_date >= order_date`. domain.md does not require this, so the app does not assume it.
- Data coverage is 2026-07-03 .. 2026-10-09 across orders and refunds.
