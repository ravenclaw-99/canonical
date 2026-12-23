---
id: query.fct-arr-daily
type: query
title: Certified — daily ARR by customer
owner: finance
status: reviewed
updated: 2026-10-19
certified_by: finance
certified_on: 2026-10-19
certified_sha: 94fbd280219d
warehouse_object: analytics.fct_arr_daily
reads: [source.stripe]
uses: [entity.subscription, entity.customer]
tables: [analytics.stg_stripe__subscriptions_daily, raw_stripe.discounts]
see_also: [source.salesforce]
tags: [certified, revenue]
---

## What it returns
One row per [[entity.customer]] per day, with ARR (net of discounts). This is the **only** query that may be used to report [[metric.arr]] and the metrics derived from it.

## SQL
```sql
-- Certified 2026-10-19 (finance). Changes require re-certification.
select
  s.snapshot_date,
  s.stripe_customer_id,
  sum(
    s.unit_amount_net / 100.0
    * s.quantity
    * case s.billing_interval when 'year' then 1.0 / 12 else 1 end
  ) * 12 as arr_usd
from analytics.stg_stripe__subscriptions_daily s
left join raw_stripe.discounts d             -- free months: a 100%-off coupon (Launch Program)
  on d.subscription = s.subscription_id
 and d.percent_off = 100
 and s.snapshot_date >= d.start_date
 and (d.end_date is null or s.snapshot_date < d.end_date)
where s.status = 'active'
  and s.is_paid_plan
  and s.stripe_customer_id not like 'cus_TEST%'
  and d.id is null
group by 1, 2
```

## The materialized table
`analytics.fct_arr_daily` is still built from the version certified on 2026-06-10, so it counts Launch Program free months (lumen/data-pipelines#418 is open). **Until that ships, run the SQL above. Don't read the table for ARR.** The two agree everywhere except on subscriptions under a 100%-off coupon.

## Validation
- Reconciles to the Stripe MRR report within ±0.5% each month-end (see [[source.stripe]] known issues for the refund lag).
- Row count per day equals active paying customers in [[entity.customer]].

## History
- **2026-10-19:** Re-certified to exclude free months: subscriptions under a 100%-off coupon (Launch Program, [[source.salesforce]]). Validated against the Stripe MRR report for September and October.
