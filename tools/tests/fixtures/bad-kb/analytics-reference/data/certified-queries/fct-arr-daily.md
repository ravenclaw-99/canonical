---
id: query.fct-arr-daily
type: query
title: Certified daily ARR by customer
owner: finance
status: reviewed
updated: 2026-10-19
certified_by: finance
certified_on: 2026-10-19
warehouse_object: analytics.fct_arr_daily
reads: [source.stripe]
---

## SQL
```sql
select * from analytics.stg_stripe__subscriptions_daily
```
