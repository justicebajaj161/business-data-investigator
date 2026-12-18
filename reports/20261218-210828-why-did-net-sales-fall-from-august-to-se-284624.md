# Investigation: Why did net sales fall from August to September?

- **Status:** Complete, with warnings (review below): 1 validation warning(s); review before relying on the report.
- **Investigation ID:** `20261218-210828-why-did-net-sales-fall-from-august-to-se-284624`
- **Created (UTC):** 2026-12-18T21:08:07+00:00
- **Model responses:** real (real = live API call; replayed = saved real response; simulated = scripted failure)
- **Model:** `deepseek-flash` via api.deepseek.com, temperature 0.0, extra {'thinking': {'type': 'disabled'}}; prompt version `v2`
- **Database:** `data/seed.sqlite`, sha256 `114511e6bc4e93fd...`, rows {'customers': 10, 'orders': 30, 'refunds': 8}, coverage 2026-07-03 .. 2026-10-09
- **Query attempts used:** 5 of 6 (failed and rejected attempts count)

## Answer
Net sales fell from August to September because refunds rose by **+9,000 cents (+$90.00)** [Q4], far outweighing a gross-sales increase of **+1,500 cents (+$15.00)** [Q4], for a net change of **-7,500 cents (-$75.00)** [Q4]. The refund increase was concentrated in the small segment and in a handful of specific orders.

**Periods (UTC, half-open, start included, end excluded):** August 2026 = [2026-08-01, 2026-09-01); September 2026 = [2026-09-01, 2026-10-01)
**Unit:** integer USD cents (dollar values shown for readability).

## How gross sales and refunds contribute to the net change (app-verified)

| Metric | August 2026 | September 2026 | Change |
|---|---:|---:|---:|
| Gross sales | 54,000 cents ($540.00) | 55,500 cents ($555.00) | +1,500 cents (+$15.00) |
| Refunds | 1,000 cents ($10.00) | 10,000 cents ($100.00) | +9,000 cents (+$90.00) |
| Net sales | 53,000 cents ($530.00) | 45,500 cents ($455.00) | -7,500 cents (-$75.00) |

Net change = gross change - refunds change: +1,500 - (+9,000) = -7,500 cents (identity holds: True). Source: app verification query V1.

Net change = gross change - refunds change: **+1,500 cents (+$15.00)** [Q4] - **+9,000 cents (+$90.00)** [Q4] = **-7,500 cents (-$75.00)** [Q4]. Gross sales were a small positive contributor (**+1,500 cents (+$15.00)** [Q4]), but the refund increase of **+9,000 cents (+$90.00)** [Q4] more than offset it, producing the net decline of **-7,500 cents (-$75.00)** [Q4]. Within refunds, the small segment moved from **1,000 cents ($10.00)** [Q2] to **8,000 cents ($80.00)** [Q2], and **5,000 cents ($50.00)** [Q2] of the September small-segment refunds came from orders placed in an earlier period.

## Observed facts (each figure is linked to an executed query)
- August 2026 gross sales were **54,000 cents ($540.00)** [Q1] on **9** [Q1] orders, with refunds of **1,000 cents ($10.00)** [Q1] on **1** [Q1] refund, giving net sales of **53,000 cents ($530.00)** [Q1]. _(queries: Q1)_
- September 2026 gross sales were **55,500 cents ($555.00)** [Q1] on **11** [Q1] orders, with refunds of **10,000 cents ($100.00)** [Q1] on **5** [Q1] refunds, giving net sales of **45,500 cents ($455.00)** [Q1]. _(queries: Q1)_
- Gross sales rose by **+1,500 cents (+$15.00)** [Q4] while refunds rose by **+9,000 cents (+$90.00)** [Q4], so net sales changed by **-7,500 cents (-$75.00)** [Q4]. _(queries: Q4)_
- In September the small segment accounted for **8,000 cents ($80.00)** [Q2] of refunds across **4** [Q2] refunds, versus **1,000 cents ($10.00)** [Q2] on **1** [Q2] refund in August; the large segment contributed **2,000 cents ($20.00)** [Q2] on **1** [Q2] refund. _(queries: Q2)_
- Of the September small-segment refunds, **5,000 cents ($50.00)** [Q2] related to orders placed before September and **3,000 cents ($30.00)** [Q2] to orders placed within September. _(queries: Q2)_
- Gross sales by segment barely moved: large went from **36,000 cents ($360.00)** [Q3] to **36,500 cents ($365.00)** [Q3] and small from **18,000 cents ($180.00)** [Q3] to **19,000 cents ($190.00)** [Q3], so the gross increase was not the driver of the net decline. _(queries: Q3)_
- The largest single September refund was RF5 on order O15 (customer C4, small segment), **3,500 cents ($35.00)** [Q5] refunded on 2026-09-01 against an order of **3,500 cents ($35.00)** [Q5] placed 2026-08-28. _(queries: Q5)_
- Order O3 (customer C1, small segment) received two September refunds, RF2 of **2,000 cents ($20.00)** [Q5] and RF3 of **1,000 cents ($10.00)** [Q5], against a single order of **5,000 cents ($50.00)** [Q5] placed 2026-09-05. _(queries: Q5)_

## Not supported by the data (untested explanations)
The records contain amounts and dates only. They do not record why customers requested refunds. The statements below are possibilities, not findings.
- The refund spike may reflect product quality problems or customer dissatisfaction in the small segment; the data records only amounts and dates, so this is untested.
- The concentration of refunds on a few orders (O15, O3) could indicate a shipping or fulfilment issue affecting specific deliveries; not verifiable from these tables.
- The two refunds on order O3 might reflect a partial-refund or replacement process rather than two separate complaints; the data does not record refund reasons.
- The small-segment gross increase alongside higher refunds could reflect a promotion that attracted orders later returned; no promotion data exists here.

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
- (model) Periods are UTC calendar months, half-open: August 2026 = [2026-08-01, 2026-09-01) and September 2026 = [2026-09-01, 2026-10-01).
- (model) The question states no year, so 2026 was used, matching the data coverage (orders 2026-07-03 to 2026-10-09; refunds 2026-07-25 to 2026-10-01).
- (model) Both periods fall fully inside the data coverage, so neither is partial.
- (model) All money is integer USD cents; no division, rounding or floating-point arithmetic was used on money.
- (model) Refunds are assigned to the segment of the customer on the original order (refunds -> orders -> customers).
- (model) Orders and refunds were aggregated in separate CTEs before being combined, so orders with multiple refunds were not double-counted.

## Limitations
- The data contains no reason codes, so the cause of the refund increase cannot be established from these tables.
- The dataset is small (see the order and refund counts in Q1), so single large refunds such as RF5 move the monthly totals substantially and month-to-month comparisons are volatile.
- Refunds are attributed to the period in which the refund occurred, not the period of the original order, so September's refund total includes refunds on August orders.
- No customer-level or product-level attributes beyond segment are available, limiting root-cause analysis.

## Validation warnings
- number word(s) two in 'Order O3 (customer C1, small segment) received two September refunds, RF2 of {{Q': check that the figure comes from a query

## Investigation log
- [model_message] Turn 1: I'll start by computing gross sales, refunds and net sales for August and September 2026.
- [model_message] Turn 2: Gross rose slightly but refunds jumped from 1 to 5. Let me break refunds down by segment and by whether the refunded order was placed in an earlier period.
- [model_message] Turn 3: Refunds concentrated in the "small" segment. Let me check gross sales by segment and the individual September refunds.
- [model_message] Turn 4: Now let me look at the individual September refunds and the change decomposition in one query.
- [model_message] Turn 5: Let me list the September refunds individually to identify the specific orders involved.
- [model_message] Turn 6: I have enough to report. The picture is clear: gross sales actually rose, but refunds jumped sharply, concentrated in the small segment and in a few specific orders.
- [invalid_output] Turn 6: report rejected: typed figure(s) 30, 8 in 'Only 30 orders and 8 refunds exist in total, so single large refunds (such as RF'; cite a query column with {{Qn.column}} instead
- [model_message] Turn 7: I need to remove the typed counts from the limitations. Let me fix that.

## Executed queries and results
Queries Q1..Q6 were written by the model and count toward the limit. V1 and V2 are the app's fixed verification queries.

### Q1 (model, attempt 1): ok
_Purpose:_ Compute gross sales, refunds and net sales for August and September 2026 in separate CTEs.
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
SELECT g.label,
       g.gross_cents,
       g.order_count,
       r.refunds_cents,
       r.refund_count,
       g.gross_cents - r.refunds_cents AS net_cents
FROM g JOIN r ON r.label = g.label
ORDER BY g.label;
```
| label | gross_cents | order_count | refunds_cents | refund_count | net_cents |
|---|---|---|---|---|---|
| August 2026 | 54000 | 9 | 1000 | 1 | 53000 |
| September 2026 | 55500 | 11 | 10000 | 5 | 45500 |

### Q2 (model, attempt 2): ok
_Purpose:_ Break September's refund spike down by customer segment and by whether the refunded order was placed before the refund period.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
),
r AS (
  SELECT p.label,
         c.segment,
         SUM(rf.amount_cents) AS refunds_cents,
         COUNT(rf.refund_id) AS refund_count,
         SUM(CASE WHEN o.order_date < p.start_d THEN rf.amount_cents ELSE 0 END) AS prior_period_order_refunds_cents,
         SUM(CASE WHEN o.order_date >= p.start_d THEN rf.amount_cents ELSE 0 END) AS same_period_order_refunds_cents
  FROM periods p
  JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  JOIN orders o ON o.order_id = rf.order_id
  JOIN customers c ON c.customer_id = o.customer_id
  GROUP BY p.label, c.segment
)
SELECT label, segment, refunds_cents, refund_count,
       prior_period_order_refunds_cents, same_period_order_refunds_cents
FROM r
ORDER BY label, segment;
```
| label | segment | refunds_cents | refund_count | prior_period_order_refunds_cents | same_period_order_refunds_cents |
|---|---|---|---|---|---|
| August 2026 | small | 1000 | 1 | 0 | 1000 |
| September 2026 | large | 2000 | 1 | 0 | 2000 |
| September 2026 | small | 8000 | 4 | 5000 | 3000 |

### Q3 (model, attempt 3): ok
_Purpose:_ Check whether gross sales moved by segment, to see if the small segment also drove the gross change.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
)
SELECT p.label, c.segment,
       COALESCE(SUM(o.amount_cents),0) AS gross_cents,
       COUNT(o.order_id) AS order_count
FROM periods p
LEFT JOIN orders o ON o.order_date >= p.start_d AND o.order_date < p.end_d
LEFT JOIN customers c ON c.customer_id = o.customer_id
GROUP BY p.label, c.segment
ORDER BY p.label, c.segment;
```
| label | segment | gross_cents | order_count |
|---|---|---|---|
| August 2026 | large | 36000 | 4 |
| August 2026 | small | 18000 | 5 |
| September 2026 | large | 36500 | 4 |
| September 2026 | small | 19000 | 7 |

### Q4 (model, attempt 4): ok
_Purpose:_ Decompose the August-to-September net sales change into gross change and refunds change.
```sql
WITH periods(label, start_d, end_d) AS (
  VALUES ('August 2026','2026-08-01','2026-09-01'),
         ('September 2026','2026-09-01','2026-10-01')
),
g AS (
  SELECT p.label, COALESCE(SUM(o.amount_cents),0) AS gross_cents
  FROM periods p LEFT JOIN orders o ON o.order_date >= p.start_d AND o.order_date < p.end_d
  GROUP BY p.label
),
r AS (
  SELECT p.label, COALESCE(SUM(rf.amount_cents),0) AS refunds_cents
  FROM periods p LEFT JOIN refunds rf ON rf.refund_date >= p.start_d AND rf.refund_date < p.end_d
  GROUP BY p.label
),
t AS (
  SELECT g.label, g.gross_cents, r.refunds_cents, g.gross_cents - r.refunds_cents AS net_cents
  FROM g JOIN r ON r.label = g.label
)
SELECT
  (SELECT gross_cents FROM t WHERE label='September 2026') - (SELECT gross_cents FROM t WHERE label='August 2026') AS gross_change_cents,
  (SELECT refunds_cents FROM t WHERE label='September 2026') - (SELECT refunds_cents FROM t WHERE label='August 2026') AS refunds_change_cents,
  (SELECT net_cents FROM t WHERE label='September 2026') - (SELECT net_cents FROM t WHERE label='August 2026') AS net_change_cents;
```
| gross_change_cents | refunds_change_cents | net_change_cents |
|---|---|---|
| 1500 | 9000 | -7500 |

### Q5 (model, attempt 5): ok
_Purpose:_ List the individual September refunds with their orders, customers and segments to identify the largest contributors.
```sql
SELECT rf.refund_id, rf.refund_date, rf.order_id, o.order_date, o.amount_cents AS order_amount_cents,
       rf.amount_cents AS refund_amount_cents, c.customer_id, c.segment
FROM refunds rf
JOIN orders o ON o.order_id = rf.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE rf.refund_date >= '2026-09-01' AND rf.refund_date < '2026-10-01'
ORDER BY rf.amount_cents DESC, rf.refund_id;
```
| refund_id | refund_date | order_id | order_date | order_amount_cents | refund_amount_cents | customer_id | segment |
|---|---|---|---|---|---|---|---|
| RF5 | 2026-09-01 | O15 | 2026-08-28 | 3500 | 3500 | C4 | small |
| RF2 | 2026-09-20 | O3 | 2026-09-05 | 5000 | 2000 | C1 | small |
| RF7 | 2026-09-28 | O20 | 2026-09-12 | 14000 | 2000 | C7 | large |
| RF6 | 2026-09-02 | O13 | 2026-08-19 | 2000 | 1500 | C9 | small |
| RF3 | 2026-09-21 | O3 | 2026-09-05 | 5000 | 1000 | C1 | small |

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
- Check whether the small segment's refund rate (refunds as a share of gross) has been rising across July, August and September.
- Review the full order history of customers C4 and C1 to see whether they are repeat refunders.
- Compare refund amounts to original order amounts to distinguish full from partial refunds.

## How to reproduce
1. `python scripts/build_db.py` rebuilds the database. Compare its content hash with data/DATA.md.
2. Re-run any query above with any SQLite client (read-only). The results should match exactly.
3. Replay without an API key: set `LLM_MODE=replay` and run `python -m investigator ask "Why did net sales fall from August to September?"`. The saved real responses for this run are: `replays/c7441aaeaa53f2a6e142b68bb849c6913d62f8c399087e79a85617b094ae4ff3.json`, `replays/3cc410f1e04e53a42f9634ca16d1c404f25ab76c66888dde282f64f2bdfe61e6.json`, `replays/ea5d0809e22383a71e4eca67e1db732c663019260c97f4f2056263bdff277b9d.json`, `replays/f8e6ecda53bd85c87739860b409ebd29387b0db0e4b1f57764bb95e9a0dc08eb.json`, `replays/e8b6194607a6255b92f6038df049474e568d5a84bad16b05cbbd428fb4b4ed35.json`, `replays/adbfa05f3136353017f20554b9ec2fe7990c9cacc69771195d7af8d75e60c328.json`, `replays/b9658a3603b68755b03122b56b0b1bd3105501b8f56e4495c5cffc75dadfe19c.json`.
