---
id: query.fct-nrr-monthly
type: query
title: Certified — monthly NRR
owner: finance
status: reviewed
updated: 2026-10-19
certified_by: finance
certified_on: 2026-10-19
certified_sha: 8495312cfb91
warehouse_object: analytics.fct_nrr_monthly
derived_from: [query.fct-arr-daily]
uses: [entity.customer]
tables: [analytics.stg_stripe__subscriptions_daily, raw_stripe.discounts]
see_also: [metric.arr, source.salesforce]
tags: [certified, revenue, retention, board]
---

## What it returns
One row per month-end with the company's trailing-12-month [[metric.net-revenue-retention]]. It's built from the SQL of [[query.fct-arr-daily]] (not the materialized table), so it inherits [[metric.arr]]: net of discounts, free months excluded, and it materializes as `analytics.fct_nrr_monthly`. This is the **only** query that may be used to report NRR.

## SQL
```sql
-- Certified 2026-10-19 (finance). Changes require re-certification.
with month_end as (  -- query.fct-arr-daily, on month-ends only
  select s.snapshot_date as month_end, s.stripe_customer_id,
         sum(s.unit_amount_net / 100.0 * s.quantity
             * case s.billing_interval when 'year' then 1.0 / 12 else 1 end) * 12 as arr_usd
  from analytics.stg_stripe__subscriptions_daily s
  left join raw_stripe.discounts d
    on d.subscription = s.subscription_id
   and d.percent_off = 100
   and s.snapshot_date >= d.start_date
   and (d.end_date is null or s.snapshot_date < d.end_date)
  where s.status = 'active'
    and s.is_paid_plan
    and s.stripe_customer_id not like 'cus_TEST%'
    and d.id is null
    and s.snapshot_date = last_day(s.snapshot_date)
  group by 1, 2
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

## History
- **2026-10-19:** Re-certified on the [[query.fct-arr-daily]] SQL instead of the `analytics.fct_arr_daily` table, so Launch Program free months stay out of expansion ([[source.salesforce]]).
