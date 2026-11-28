---
id: query.fct-nrr-monthly
type: query
title: Certified — monthly NRR
owner: finance
status: reviewed
updated: 2026-06-10
certified_by: finance
certified_on: 2026-06-10
certified_sha: 1b599b482a79
warehouse_object: analytics.fct_nrr_monthly
depends_on: [query.fct-arr-daily, entity.customer]
tags: [certified, revenue, retention, board]
---

## What it returns
One row per month-end with the company's trailing-12-month [[metric.net-revenue-retention]]. It's built from [[query.fct-arr-daily]], so it inherits [[metric.arr]] (net of discounts), and it materializes as `analytics.fct_nrr_monthly`. This is the **only** query that may be used to report NRR.

## SQL
```sql
-- Certified 2026-06-10 (finance). Changes require re-certification.
with month_end as (
  select snapshot_date as month_end, stripe_customer_id, arr_usd
  from analytics.fct_arr_daily
  where snapshot_date = last_day(snapshot_date)
),
cohort as (  -- every customer with ARR on the month-end 12 months earlier
  select m.month_end, b.stripe_customer_id, b.arr_usd as arr_start
  from (select distinct month_end from month_end) m
  join month_end b
    on b.month_end = last_day(dateadd(month, -12, m.month_end))
  where b.arr_usd > 0
)
select
  c.month_end as month,
  sum(coalesce(t.arr_usd, 0)) / sum(c.arr_start) as nrr
from cohort c
left join month_end t
  on t.stripe_customer_id = c.stripe_customer_id
 and t.month_end = c.month_end
group by 1
order by 1
```

## Validation
- **Reconciles to the board pack.** Within ±0.3 percentage points of the NRR finance computes from the Stripe subscription export, at every quarter-end since 2025-Q1. The one time it missed (2025-Q3, 1.1 points), a merged account hadn't been remapped to its surviving `stripe_customer_id`; see [[entity.customer]].
- **Starting ARR ties out.** For each month, `sum(arr_start)` equals [[query.fct-arr-daily]] summed on the month-end 12 months earlier, to the dollar.
- **Big moves get explained first.** If NRR moves more than 3 points month over month, finance adds a line to the metric's history before the number is reported.
