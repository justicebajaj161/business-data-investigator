# Investigation: Break that change down by customer segment. Which segment drove the change in refunds?

- **Status:** FAILED: partial results only: Invalid model output: still invalid after 2 repair request(s). Partial results are shown.
- **Investigation ID:** `20261218-210235-break-that-change-down-by-customer-segme-a20059` (follow-up of `20261218-210209-why-did-net-sales-fall-from-august-to-se-cd99d6`)
- **Created (UTC):** 2026-12-18T21:02:09+00:00
- **Model responses:** real (real = live API call; replayed = saved real response; simulated = scripted failure)
- **Model:** `deepseek-flash` via api.deepseek.com, temperature 0.0, extra {'thinking': {'type': 'disabled'}}; prompt version `v1`
- **Database:** `data/seed.sqlite`, sha256 `114511e6bc4e93fd...`, rows {'customers': 10, 'orders': 30, 'refunds': 8}, coverage 2026-07-03 .. 2026-10-09
- **Query attempts used:** 4 of 6 (failed and rejected attempts count)

## Metric definitions used
- Gross sales for a period = SUM(orders.amount_cents) for orders whose order_date falls in the period.
- Refunds for a period = SUM(refunds.amount_cents) for refunds whose refund_date falls in the period (a refund can belong to an order placed in an earlier period).
- Net sales = gross sales - refunds, for the same period.
- Periods are UTC calendar dates and half-open: start date included, end date excluded (date >= start AND date < end_exclusive).
- All money is integer USD cents. Never use floating-point arithmetic, division or ROUND on money.
- Aggregate orders and refunds separately (e.g. in separate CTEs or subqueries) and only then combine the totals. Never sum order amounts over a join with refunds: an order with several refunds would be counted several times.
- A refund is assigned to the segment of the customer on the original order (refunds -> orders -> customers).
- The records contain amounts and dates only. They do not record why a customer requested a refund.

## Assumptions
- Dates are stored as date-only text (YYYY-MM-DD) without a time zone; they are treated as UTC calendar dates.
- A month is the half-open calendar period [YYYY-MM-01, first day of the next month).
- Each customer has a single current segment and there is no segment history, so 'segment on the original order' uses the segment of the order's customer.
- Amounts are integer USD cents; dollar values are shown for readability only.

## Investigation log
- [model_message] Turn 1: I'll re-run the segment breakdown in this investigation so I can cite fresh query IDs.
- [model_message] Turn 2: The large segment's August row is missing (LEFT JOIN produced a NULL segment group). Let me fix that.
- [model_message] Turn 3: Now let me confirm the totals and the prior-period-order split for the small segment.
- [model_message] Turn 4: Now the individual September refunds with segment and order dates.
- [model_message] Turn 5: I have everything needed. Submitting the report.
- [invalid_output] Turn 5: report rejected: submit_report arguments were not valid JSON.
- [model_message] Turn 6: The JSON was truncated. Resubmitting the complete report.
- [invalid_output] Turn 6: report rejected: submit_report arguments were not valid JSON.
- [model_message] Turn 7: The JSON is being cut off. Let me submit a shorter, complete payload.
- [invalid_output] Turn 7: report rejected: submit_report arguments were not valid JSON.
- [failed] Invalid model output: still invalid after 2 repair request(s). Partial results are shown.

## Executed queries and results
Queries Q1..Q6 were written by the model and count toward the limit. V1 and V2 are the app's fixed verification queries.

### Q1 (model, attempt 1): ok
_Purpose:_ Re-run the segment-level gross/refunds/net breakdown for August vs September 2026 with month-over-month changes per segment.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
),
g AS (
  SELECT p.label, c.segment, COALESCE(SUM(o.amount_cents),0) AS gross_cents, COUNT(o.order_id) AS order_count
  FROM periods p
  LEFT JOIN orders o ON o.order_date >= p.start_d AND o.order_date < p.end_d
  LEFT JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.label, c.segment
),
r AS (
  SELECT p.label, c.segment, COALESCE(SUM(rf.amount_cents),0) AS refunds_cents, COUNT(rf.refund_id) AS refund_count
  FROM periods p
  LEFT JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  LEFT JOIN orders o ON o.order_id = rf.order_id
  LEFT JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.label, c.segment
),
comb AS (
  SELECT g.label, g.segment, g.gross_cents, g.order_count, r.refunds_cents, r.refund_count,
         g.gross_cents - r.refunds_cents AS net_cents
  FROM g JOIN r ON r.label = g.label AND r.segment = g.segment
)
SELECT label, segment, gross_cents, order_count, refunds_cents, refund_count, net_cents,
       gross_cents - LAG(gross_cents) OVER (PARTITION BY segment ORDER BY label) AS gross_change_cents,
       refunds_cents - LAG(refunds_cents) OVER (PARTITION BY segment ORDER BY label) AS refunds_change_cents,
       net_cents - LAG(net_cents) OVER (PARTITION BY segment ORDER BY label) AS net_change_cents
FROM comb
ORDER BY segment, label;
```
| label | segment | gross_cents | order_count | refunds_cents | refund_count | net_cents | gross_change_cents | refunds_change_cents | net_change_cents |
|---|---|---|---|---|---|---|---|---|---|
| September 2026 | large | 36500 | 4 | 2000 | 1 | 34500 | NULL | NULL | NULL |
| August 2026 | small | 18000 | 5 | 1000 | 1 | 17000 | NULL | NULL | NULL |
| September 2026 | small | 19000 | 7 | 8000 | 4 | 11000 | 1000 | 7000 | -6000 |

### Q2 (model, attempt 2): ok
_Purpose:_ Fix the missing large-segment August row by driving from a segment list, then recompute per-segment gross, refunds, net and month-over-month changes.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
),
segs(segment) AS (VALUES ('large'),('small')),
g AS (
  SELECT p.label, s.segment, COALESCE(SUM(o.amount_cents),0) AS gross_cents, COUNT(o.order_id) AS order_count
  FROM periods p CROSS JOIN segs s
  LEFT JOIN (SELECT o.*, c.segment FROM orders o JOIN customers c ON c.customer_id = o.customer_id) o
    ON o.segment = s.segment AND o.order_date >= p.start_d AND o.order_date < p.end_d
  GROUP BY p.label, s.segment
),
r AS (
  SELECT p.label, s.segment, COALESCE(SUM(rf.amount_cents),0) AS refunds_cents, COUNT(rf.refund_id) AS refund_count
  FROM periods p CROSS JOIN segs s
  LEFT JOIN (SELECT rf.refund_id, rf.amount_cents, rf.refund_date, c.segment
             FROM refunds rf JOIN orders o ON o.order_id = rf.order_id
             JOIN customers c ON c.customer_id = o.customer_id) rf
    ON rf.segment = s.segment AND rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  GROUP BY p.label, s.segment
),
comb AS (
  SELECT g.label, g.segment, g.gross_cents, g.order_count, r.refunds_cents, r.refund_count,
         g.gross_cents - r.refunds_cents AS net_cents
  FROM g JOIN r ON r.label = g.label AND r.segment = g.segment
)
SELECT label, segment, gross_cents, order_count, refunds_cents, refund_count, net_cents,
       gross_cents - LAG(gross_cents) OVER (PARTITION BY segment ORDER BY label) AS gross_change_cents,
       refunds_cents - LAG(refunds_cents) OVER (PARTITION BY segment ORDER BY label) AS refunds_change_cents,
       net_cents - LAG(net_cents) OVER (PARTITION BY segment ORDER BY label) AS net_change_cents
FROM comb
ORDER BY segment, label;
```
| label | segment | gross_cents | order_count | refunds_cents | refund_count | net_cents | gross_change_cents | refunds_change_cents | net_change_cents |
|---|---|---|---|---|---|---|---|---|---|
| August 2026 | large | 36000 | 4 | 0 | 0 | 36000 | NULL | NULL | NULL |
| September 2026 | large | 36500 | 4 | 2000 | 1 | 34500 | 500 | 2000 | -1500 |
| August 2026 | small | 18000 | 5 | 1000 | 1 | 17000 | NULL | NULL | NULL |
| September 2026 | small | 19000 | 7 | 8000 | 4 | 11000 | 1000 | 7000 | -6000 |

### Q3 (model, attempt 3): ok
_Purpose:_ Confirm overall August vs September totals and changes, and split each segment's refunds by whether the refunded order was placed before the refund period.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
),
g AS (
  SELECT p.label, COALESCE(SUM(o.amount_cents),0) AS gross_cents, COUNT(o.order_id) AS order_count
  FROM periods p LEFT JOIN orders o ON o.order_date >= p.start_d AND o.order_date < p.end_d
  GROUP BY p.label
),
r AS (
  SELECT p.label, COALESCE(SUM(rf.amount_cents),0) AS refunds_cents, COUNT(rf.refund_id) AS refund_count
  FROM periods p LEFT JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  GROUP BY p.label
),
comb AS (
  SELECT g.label, g.gross_cents, g.order_count, r.refunds_cents, r.refund_count,
         g.gross_cents - r.refunds_cents AS net_cents
  FROM g JOIN r ON r.label = g.label
),
tot AS (
  SELECT label, gross_cents, order_count, refunds_cents, refund_count, net_cents,
         gross_cents - LAG(gross_cents) OVER (ORDER BY label) AS gross_change_cents,
         refunds_cents - LAG(refunds_cents) OVER (ORDER BY label) AS refunds_change_cents,
         net_cents - LAG(net_cents) OVER (ORDER BY label) AS net_change_cents
  FROM comb
),
seg AS (
  SELECT p.label, c.segment,
         COALESCE(SUM(rf.amount_cents),0) AS seg_refunds_cents,
         COALESCE(SUM(CASE WHEN o.order_date < p.start_d THEN rf.amount_cents ELSE 0 END),0) AS prior_order_refunds_cents,
         COALESCE(SUM(CASE WHEN o.order_date >= p.start_d THEN rf.amount_cents ELSE 0 END),0) AS same_order_refunds_cents
  FROM periods p
  JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  JOIN orders o ON o.order_id = rf.order_id
  JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.label, c.segment
)
SELECT t.label, t.gross_cents, t.order_count, t.refunds_cents, t.refund_count, t.net_cents,
       t.gross_change_cents, t.refunds_change_cents, t.net_change_cents,
       s.segment, s.seg_refunds_cents, s.prior_order_refunds_cents, s.same_order_refunds_cents
FROM tot t
LEFT JOIN seg s ON s.label = t.label
ORDER BY t.label, s.seg_refunds_cents DESC;
```
| label | gross_cents | order_count | refunds_cents | refund_count | net_cents | gross_change_cents | refunds_change_cents | net_change_cents | segment | seg_refunds_cents | prior_order_refunds_cents | same_order_refunds_cents |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| August 2026 | 54000 | 9 | 1000 | 1 | 53000 | NULL | NULL | NULL | small | 1000 | 0 | 1000 |
| September 2026 | 55500 | 11 | 10000 | 5 | 45500 | 1500 | 9000 | -7500 | small | 8000 | 5000 | 3000 |
| September 2026 | 55500 | 11 | 10000 | 5 | 45500 | 1500 | 9000 | -7500 | large | 2000 | 0 | 2000 |

### Q4 (model, attempt 4): ok
_Purpose:_ List the individual September refunds with segment, order date and amount to identify which refunds make up the small-segment increase.
```sql
SELECT rf.refund_id, rf.refund_date, rf.amount_cents AS refund_cents,
       o.order_id, o.order_date, o.amount_cents AS order_cents,
       c.customer_id, c.segment,
       CASE WHEN o.order_date < '2026-09-01' THEN 'prior_period_order' ELSE 'same_period_order' END AS order_timing
FROM refunds rf
JOIN orders o ON o.order_id = rf.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE rf.refund_date >= '2026-09-01' AND rf.refund_date < '2026-10-01'
ORDER BY rf.refund_date;
```
| refund_id | refund_date | refund_cents | order_id | order_date | order_cents | customer_id | segment | order_timing |
|---|---|---|---|---|---|---|---|---|
| RF5 | 2026-09-01 | 3500 | O15 | 2026-08-28 | 3500 | C4 | small | prior_period_order |
| RF6 | 2026-09-02 | 1500 | O13 | 2026-08-19 | 2000 | C9 | small | prior_period_order |
| RF2 | 2026-09-20 | 2000 | O3 | 2026-09-05 | 5000 | C1 | small | same_period_order |
| RF3 | 2026-09-21 | 1000 | O3 | 2026-09-05 | 5000 | C1 | small | same_period_order |
| RF7 | 2026-09-28 | 2000 | O20 | 2026-09-12 | 14000 | C7 | large | same_period_order |

## How to reproduce
1. `python scripts/build_db.py` rebuilds the database. Compare its content hash with data/DATA.md.
2. Re-run any query above with any SQLite client (read-only). The results should match exactly.
3. Replay without an API key: set `LLM_MODE=replay` and run `python -m investigator ask "Break that change down by customer segment. Which segment drove the change in refunds?"` as a follow-up of the parent investigation. The saved real responses for this run are: `replays/df1dbf036c8c8986e2e109dea5ab187569e1000c9c830f454fce19399cf161ed.json`, `replays/d2b891f319ebb308cca3b01ef2e8d8f3a42bb3b9bbf5204cc43ec250a035a2e4.json`, `replays/181436d3f313fb011e0afbabd37c8c057c154b845e1c663724b0dd66d91ecb31.json`, `replays/40f0d0d4b26897e7b4710e233b1588fd72d0f6b2c3dd73b92db6c5e555db40c8.json`, `replays/ec605f53fb3dc9172ff1a6b8087cb149f9e93e0a27b699c6f0866eafab322864.json`, `replays/6c32da0aebc5bb59cee49f880b9d1a573e3c74614f1bfa844dec29b10d85f5db.json`, `replays/6186b602597a5caa3a5677959862238a5275b82039be07ca804f9a0562508ee5.json`.
