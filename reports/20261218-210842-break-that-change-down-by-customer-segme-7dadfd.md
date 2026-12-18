# Investigation: Break that change down by customer segment. Which segment drove the change in refunds?

- **Status:** Complete, with warnings (review below): 1 validation warning(s); review before relying on the report.
- **Investigation ID:** `20261218-210842-break-that-change-down-by-customer-segme-7dadfd` (follow-up of `20261218-210828-why-did-net-sales-fall-from-august-to-se-284624`)
- **Created (UTC):** 2026-12-18T21:08:28+00:00
- **Model responses:** real (real = live API call; replayed = saved real response; simulated = scripted failure)
- **Model:** `deepseek-flash` via api.deepseek.com, temperature 0.0, extra {'thinking': {'type': 'disabled'}}; prompt version `v2`
- **Database:** `data/seed.sqlite`, sha256 `114511e6bc4e93fd...`, rows {'customers': 10, 'orders': 30, 'refunds': 8}, coverage 2026-07-03 .. 2026-10-09
- **Query attempts used:** 5 of 6 (failed and rejected attempts count)

## Answer
The small segment drove the refund increase: its refunds rose by **+7,000 cents (+$70.00)** [Q3] of the **10,000 cents ($100.00)** [Q1] total September refunds, versus **+2,000 cents (+$20.00)** [Q3] from the large segment. Net sales fell in both segments, with the small segment accounting for **6,000 cents ($60.00)** [Q3] of the decline.

**Periods (UTC, half-open, start included, end excluded):** August 2026 = [2026-08-01, 2026-09-01); September 2026 = [2026-09-01, 2026-10-01)
**Unit:** integer USD cents (dollar values shown for readability).

## How gross sales and refunds contribute to the net change (app-verified)

| Metric | August 2026 | September 2026 | Change |
|---|---:|---:|---:|
| Gross sales | 54,000 cents ($540.00) | 55,500 cents ($555.00) | +1,500 cents (+$15.00) |
| Refunds | 1,000 cents ($10.00) | 10,000 cents ($100.00) | +9,000 cents (+$90.00) |
| Net sales | 53,000 cents ($530.00) | 45,500 cents ($455.00) | -7,500 cents (-$75.00) |

Net change = gross change - refunds change: +1,500 - (+9,000) = -7,500 cents (identity holds: True). Source: app verification query V1.

Company-wide, gross sales rose by **+1,000 cents (+$10.00)** [Q3] (small) plus **+500 cents (+$5.00)** [Q3] (large), while refunds rose by **+7,000 cents (+$70.00)** [Q3] (small) plus **+2,000 cents (+$20.00)** [Q3] (large). Net sales therefore changed by **-6,000 cents (-$60.00)** [Q3] in the small segment and **-1,500 cents (-$15.00)** [Q3] in the large segment. The small segment's refund increase of **+7,000 cents (+$70.00)** [Q3] is the dominant driver: it exceeds the small segment's own gross increase of **+1,000 cents (+$10.00)** [Q3] and accounts for the bulk of the company-wide refund rise from **1,000 cents ($10.00)** [Q1] to **10,000 cents ($100.00)** [Q1].

## Observed facts (each figure is linked to an executed query)
- Company-wide, August 2026 gross sales were **54,000 cents ($540.00)** [Q1] on **9** [Q1] orders with refunds of **1,000 cents ($10.00)** [Q1] on **1** [Q1] refund, giving net sales of **53,000 cents ($530.00)** [Q1]; September 2026 gross sales were **55,500 cents ($555.00)** [Q1] on **11** [Q1] orders with refunds of **10,000 cents ($100.00)** [Q1] on **5** [Q1] refunds, giving net sales of **45,500 cents ($455.00)** [Q1]. _(queries: Q1)_
- Small-segment refunds rose from **1,000 cents ($10.00)** [Q3] on **1** [Q3] refund to **8,000 cents ($80.00)** [Q3] on **4** [Q3] refunds, a change of **+7,000 cents (+$70.00)** [Q3]. _(queries: Q3)_
- Large-segment refunds rose from **0 cents ($0.00)** [Q3] on **0** [Q3] refunds to **2,000 cents ($20.00)** [Q3] on **1** [Q3] refund, a change of **+2,000 cents (+$20.00)** [Q3]. _(queries: Q3)_
- Gross sales moved only slightly in both segments: small went from **18,000 cents ($180.00)** [Q3] to **19,000 cents ($190.00)** [Q3] (change **+1,000 cents (+$10.00)** [Q3]) and large from **36,000 cents ($360.00)** [Q3] to **36,500 cents ($365.00)** [Q3] (change **+500 cents (+$5.00)** [Q3]). _(queries: Q3)_
- Net sales fell in both segments: small from **17,000 cents ($170.00)** [Q3] to **11,000 cents ($110.00)** [Q3] (change **-6,000 cents (-$60.00)** [Q3]) and large from **36,000 cents ($360.00)** [Q3] to **34,500 cents ($345.00)** [Q3] (change **-1,500 cents (-$15.00)** [Q3]). _(queries: Q3)_
- Of the small segment's September refunds, **5,000 cents ($50.00)** [Q5] related to orders placed before September and **3,000 cents ($30.00)** [Q5] to orders placed within September; the large segment's September refunds were entirely on same-period orders (**2,000 cents ($20.00)** [Q5]). _(queries: Q5)_
- The largest single September refund was RF5 on order O15 (customer C4, small segment), **3,500 cents ($35.00)** [Q4] refunded on 2026-09-01 against an order of **3,500 cents ($35.00)** [Q4] placed 2026-08-28. _(queries: Q4)_
- Order O3 (customer C1, small segment) received two September refunds, RF2 of **2,000 cents ($20.00)** [Q4] and RF3 of **1,000 cents ($10.00)** [Q4], against a single order of **5,000 cents ($50.00)** [Q4] placed 2026-09-05; the only large-segment September refund was RF7 on order O20 (customer C7) for **2,000 cents ($20.00)** [Q4]. _(queries: Q4)_

## Not supported by the data (untested explanations)
The records contain amounts and dates only. They do not record why customers requested refunds. The statements below are possibilities, not findings.
- The small-segment refunds may reflect dissatisfaction with specific small-segment purchases, but the data records only amounts and dates, not refund reasons.
- The concentration of small-segment refunds on a few orders (O15, O3, O13) could indicate a product or fulfilment issue affecting particular orders, or simply normal return behavior for those customers; this is untested.
- The large segment's single September refund (RF7 on O20) might be an isolated event rather than a trend, but with only one refund in each period for that segment the data cannot distinguish these.

## Segment breakdown (app-verified, query V2)
| period | segment | gross_cents | refunds_cents | net_cents |
|---|---|---|---|---|
| August 2026 | large | 36000 | 0 | 36000 |
| August 2026 | small | 18000 | 1000 | 17000 |
| September 2026 | large | 36500 | 2000 | 34500 |
| September 2026 | small | 19000 | 8000 | 11000 |

Consistency (segments add up to the totals): OK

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
- (model) Periods are UTC calendar dates, half-open: August 2026 = [2026-08-01, 2026-09-01) and September 2026 = [2026-09-01, 2026-10-01); both fall fully inside the data coverage (orders 2026-07-03 to 2026-10-09, refunds 2026-07-25 to 2026-10-01), so neither period is partial.
- (model) The year 2026 was taken from the data coverage, as the question did not state a year.
- (model) All money is integer USD cents; no division, ROUND or floating-point arithmetic was used on money.
- (model) Refunds are assigned to the segment of the customer on the original order (refunds -> orders -> customers), and a refund is counted in the period of its refund_date, even when the order was placed earlier.
- (model) Orders and refunds were aggregated in separate CTEs before being combined; no order amount was summed over a join with refunds.
- (model) Segment totals were zero-filled across both periods so that a segment with no activity in a period appears with zero rather than being dropped.

## Limitations
- Only two segments exist in the data (small and large), so the breakdown cannot be refined further by segment.
- The large segment had no refunds in August, so its refund change is measured against a zero baseline and rests on a single September refund.
- Refund counts are very small ({{Q1.refund_count[0]}} in August, {{Q1.refund_count[1]}} in September), so a single large refund can dominate a segment's change.
- The data records amounts and dates only; it contains no reason codes, so no cause for the refunds can be established from these tables.

## Validation warnings
- number word(s) two in 'Order O3 (customer C1, small segment) received two September refunds, RF2 of {{Q': check that the figure comes from a query

## Investigation log
- [model_message] Turn 1: I'll re-run the core period totals and then break the change down by segment.
- [model_message] Turn 2: The large segment has no August row (no refunds, and apparently no orders matched). Let me get a complete segment matrix with explicit zero-filling and per-segment changes.
- [model_message] Turn 3: Now let me identify the individual refunds behind the small-segment increase.
- [model_message] Turn 4: I have everything needed. Submitting the report.

## Executed queries and results
Queries Q1..Q6 were written by the model and count toward the limit. V1 and V2 are the app's fixed verification queries.

### Q1 (model, attempt 1): ok
_Purpose:_ Re-establish August and September 2026 gross, refunds and net totals in separate CTEs as the baseline for the segment breakdown.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
),
g AS (
  SELECT p.label, COALESCE(SUM(o.amount_cents),0) AS gross_cents, COUNT(o.order_id) AS order_count
  FROM periods p
  LEFT JOIN orders o ON o.order_date >= p.start_d AND o.order_date < p.end_d
  GROUP BY p.label
),
r AS (
  SELECT p.label, COALESCE(SUM(rf.amount_cents),0) AS refunds_cents, COUNT(rf.refund_id) AS refund_count
  FROM periods p
  LEFT JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  GROUP BY p.label
)
SELECT g.label, g.gross_cents, g.order_count, r.refunds_cents, r.refund_count,
       g.gross_cents - r.refunds_cents AS net_cents
FROM g JOIN r ON r.label = g.label
ORDER BY g.label;
```
| label | gross_cents | order_count | refunds_cents | refund_count | net_cents |
|---|---|---|---|---|---|
| August 2026 | 54000 | 9 | 1000 | 1 | 53000 |
| September 2026 | 55500 | 11 | 10000 | 5 | 45500 |

### Q2 (model, attempt 2): ok
_Purpose:_ Break gross sales, refunds and net sales down by customer segment for both periods, aggregating orders and refunds in separate CTEs.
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
SELECT label, segment, gross_cents, order_count, refunds_cents, refund_count, net_cents
FROM comb
ORDER BY segment, label;
```
| label | segment | gross_cents | order_count | refunds_cents | refund_count | net_cents |
|---|---|---|---|---|---|---|
| September 2026 | large | 36500 | 4 | 2000 | 1 | 34500 |
| August 2026 | small | 18000 | 5 | 1000 | 1 | 17000 |
| September 2026 | small | 19000 | 7 | 8000 | 4 | 11000 |

### Q3 (model, attempt 3): ok
_Purpose:_ Build a zero-filled segment matrix for both periods and compute per-segment gross, refunds and net changes to identify which segment drove the refund increase.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
),
segs AS (SELECT DISTINCT segment FROM customers),
g AS (
  SELECT p.label, c.segment, COALESCE(SUM(o.amount_cents),0) AS gross_cents, COUNT(o.order_id) AS order_count
  FROM periods p
  JOIN orders o ON o.order_date >= p.start_d AND o.order_date < p.end_d
  JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.label, c.segment
),
r AS (
  SELECT p.label, c.segment, COALESCE(SUM(rf.amount_cents),0) AS refunds_cents, COUNT(rf.refund_id) AS refund_count
  FROM periods p
  JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  JOIN orders o ON o.order_id = rf.order_id
  JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.label, c.segment
),
grid AS (
  SELECT p.label, s.segment FROM periods p CROSS JOIN segs s
),
comb AS (
  SELECT gr.label, gr.segment,
         COALESCE(g.gross_cents,0) AS gross_cents,
         COALESCE(g.order_count,0) AS order_count,
         COALESCE(r.refunds_cents,0) AS refunds_cents,
         COALESCE(r.refund_count,0) AS refund_count,
         COALESCE(g.gross_cents,0) - COALESCE(r.refunds_cents,0) AS net_cents
  FROM grid gr
  LEFT JOIN g ON g.label = gr.label AND g.segment = gr.segment
  LEFT JOIN r ON r.label = gr.label AND r.segment = gr.segment
)
SELECT a.segment,
       a.gross_cents AS aug_gross_cents,
       b.gross_cents AS sep_gross_cents,
       b.gross_cents - a.gross_cents AS gross_change_cents,
       a.refunds_cents AS aug_refunds_cents,
       b.refunds_cents AS sep_refunds_cents,
       b.refunds_cents - a.refunds_cents AS refunds_change_cents,
       a.refund_count AS aug_refund_count,
       b.refund_count AS sep_refund_count,
       a.net_cents AS aug_net_cents,
       b.net_cents AS sep_net_cents,
       b.net_cents - a.net_cents AS net_change_cents
FROM comb a
JOIN comb b ON b.segment = a.segment AND a.label = 'August 2026' AND b.label = 'September 2026'
ORDER BY refunds_change_cents DESC;
```
| segment | aug_gross_cents | sep_gross_cents | gross_change_cents | aug_refunds_cents | sep_refunds_cents | refunds_change_cents | aug_refund_count | sep_refund_count | aug_net_cents | sep_net_cents | net_change_cents |
|---|---|---|---|---|---|---|---|---|---|---|---|
| small | 18000 | 19000 | 1000 | 1000 | 8000 | 7000 | 1 | 4 | 17000 | 11000 | -6000 |
| large | 36000 | 36500 | 500 | 0 | 2000 | 2000 | 0 | 1 | 36000 | 34500 | -1500 |

### Q4 (model, attempt 4): ok
_Purpose:_ List the individual September refunds with segment and order timing, since Q3 showed the small segment drove most of the refund increase.
```sql
SELECT rf.refund_id, rf.refund_date, rf.order_id, o.order_date, o.amount_cents AS order_amount_cents,
       rf.amount_cents AS refund_amount_cents, c.customer_id, c.segment,
       CASE WHEN o.order_date < '2026-09-01' THEN 'prior_period_order' ELSE 'same_period_order' END AS order_timing
FROM refunds rf
JOIN orders o ON o.order_id = rf.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE rf.refund_date >= '2026-09-01' AND rf.refund_date < '2026-10-01'
ORDER BY rf.amount_cents DESC, rf.refund_id;
```
| refund_id | refund_date | order_id | order_date | order_amount_cents | refund_amount_cents | customer_id | segment | order_timing |
|---|---|---|---|---|---|---|---|---|
| RF5 | 2026-09-01 | O15 | 2026-08-28 | 3500 | 3500 | C4 | small | prior_period_order |
| RF2 | 2026-09-20 | O3 | 2026-09-05 | 5000 | 2000 | C1 | small | same_period_order |
| RF7 | 2026-09-28 | O20 | 2026-09-12 | 14000 | 2000 | C7 | large | same_period_order |
| RF6 | 2026-09-02 | O13 | 2026-08-19 | 2000 | 1500 | C9 | small | prior_period_order |
| RF3 | 2026-09-21 | O3 | 2026-09-05 | 5000 | 1000 | C1 | small | same_period_order |

### Q5 (model, attempt 5): ok
_Purpose:_ Split each segment's refunds by whether the refunded order was placed before the refund period, to see if the small-segment increase came from older orders.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
)
SELECT p.label, c.segment,
       SUM(rf.amount_cents) AS refunds_cents,
       COUNT(rf.refund_id) AS refund_count,
       SUM(CASE WHEN o.order_date < p.start_d THEN rf.amount_cents ELSE 0 END) AS prior_period_order_refunds_cents,
       SUM(CASE WHEN o.order_date >= p.start_d THEN rf.amount_cents ELSE 0 END) AS same_period_order_refunds_cents
FROM periods p
JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
JOIN orders o ON o.order_id = rf.order_id
JOIN customers c ON c.customer_id = o.customer_id
GROUP BY p.label, c.segment
ORDER BY p.label, c.segment;
```
| label | segment | refunds_cents | refund_count | prior_period_order_refunds_cents | same_period_order_refunds_cents |
|---|---|---|---|---|---|
| August 2026 | small | 1000 | 1 | 0 | 1000 |
| September 2026 | large | 2000 | 1 | 0 | 2000 |
| September 2026 | small | 8000 | 4 | 5000 | 3000 |

### V1 (app_verification): ok
_Purpose:_ App verification: gross, refunds and net per period (canonical SQL).
```sql
WITH periods(ord, start_date, end_exclusive) AS (VALUES (1, '2026-08-01', '2026-09-01'), (2, '2026-09-01', '2026-10-01')),
gross AS (
  SELECT p.ord, COALESCE(SUM(o.amount_cents), 0) AS gross_cents
  FROM periods p
  LEFT JOIN orders o ON o.order_date >= p.start_date AND o.order_date < p.end_exclusive
  GROUP BY p.ord
),
refunded AS (
  SELECT p.ord, COALESCE(SUM(r.amount_cents), 0) AS refunds_cents
  FROM periods p
  LEFT JOIN refunds r ON r.refund_date >= p.start_date AND r.refund_date < p.end_exclusive
  GROUP BY p.ord
)
SELECT p.ord, p.start_date, p.end_exclusive,
       g.gross_cents, r.refunds_cents, g.gross_cents - r.refunds_cents AS net_cents
FROM periods p
JOIN gross g ON g.ord = p.ord
JOIN refunded r ON r.ord = p.ord
ORDER BY p.ord
```
| ord | start_date | end_exclusive | gross_cents | refunds_cents | net_cents |
|---|---|---|---|---|---|
| 1 | 2026-08-01 | 2026-09-01 | 54000 | 1000 | 53000 |
| 2 | 2026-09-01 | 2026-10-01 | 55500 | 10000 | 45500 |

### V2 (app_verification): ok
_Purpose:_ App verification: the same metrics per customer segment (canonical SQL).
```sql
WITH periods(ord, start_date, end_exclusive) AS (VALUES (1, '2026-08-01', '2026-09-01'), (2, '2026-09-01', '2026-10-01')),
segments AS (SELECT DISTINCT segment FROM customers),
gross AS (
  SELECT p.ord, c.segment, SUM(o.amount_cents) AS gross_cents
  FROM periods p
  JOIN orders o ON o.order_date >= p.start_date AND o.order_date < p.end_exclusive
  JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.ord, c.segment
),
refunded AS (
  SELECT p.ord, c.segment, SUM(r.amount_cents) AS refunds_cents
  FROM periods p
  JOIN refunds r ON r.refund_date >= p.start_date AND r.refund_date < p.end_exclusive
  JOIN orders o ON o.order_id = r.order_id          -- refund -> original order
  JOIN customers c ON c.customer_id = o.customer_id -- -> segment of the customer on that order
  GROUP BY p.ord, c.segment
)
SELECT p.ord, s.segment,
       COALESCE(g.gross_cents, 0) AS gross_cents,
       COALESCE(r.refunds_cents, 0) AS refunds_cents,
       COALESCE(g.gross_cents, 0) - COALESCE(r.refunds_cents, 0) AS net_cents
FROM periods p
CROSS JOIN segments s
LEFT JOIN gross g ON g.ord = p.ord AND g.segment = s.segment
LEFT JOIN refunded r ON r.ord = p.ord AND r.segment = s.segment
ORDER BY p.ord, s.segment
```
| ord | segment | gross_cents | refunds_cents | net_cents |
|---|---|---|---|---|
| 1 | large | 36000 | 0 | 36000 |
| 1 | small | 18000 | 1000 | 17000 |
| 2 | large | 36500 | 2000 | 34500 |
| 2 | small | 19000 | 8000 | 11000 |

## Suggested follow-up questions
- Break the small-segment refunds down by customer (C1, C4, C9) to see whether the increase is concentrated in one customer.
- Compare refunded amounts to original order amounts for the small segment to check whether refunds are partial or full reversals.
- Extend the window to July and October 2026 to see whether the small-segment refund level in September is a spike or a sustained shift.

## How to reproduce
1. `python scripts/build_db.py` rebuilds the database. Compare its content hash with data/DATA.md.
2. Re-run any query above with any SQLite client (read-only). The results should match exactly.
3. Replay without an API key: set `LLM_MODE=replay` and run `python -m investigator ask "Break that change down by customer segment. Which segment drove the change in refunds?"` as a follow-up of the parent investigation. The saved real responses for this run are: `replays/fee57a19b71e8cb253797031aced67d91ab0a5f2b7896c71ad0bf528289bd503.json`, `replays/dd6b9120edd6f1b177d5894b5662bcbfc684f2564fa4681aa8c0cd5ade406c76.json`, `replays/cb4b765785edef865a12fe8ceb92aec5b13e61a33b06a05e1e86a0133c87f04b.json`, `replays/55b885a5150127dc54293a79d7d5884b0498e65b37ab9f35a02590c3d327ee00.json`.
