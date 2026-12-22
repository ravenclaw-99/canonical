---
id: register.key-tables
type: register
title: Key tables and their columns
owner: data
status: reviewed
updated: 2026-10-19
system: Snowflake
uses: [source.stripe, source.product-events]
see_also: [query.fct-arr-daily, entity.customer, metric.arr, metric.trial-to-paid, entity.engagement-event, analysis.2025-12-team-activation]
tags: [data, schema]
---

## What this is
The tables that matter most for analysis. **Every column in these tables must be documented here.** The daily schema-integrity check enforces this against the live warehouse.

### analytics.fct_arr_daily
Materialized from [[query.fct-arr-daily]] **as certified on 2026-06-10**. It doesn't exclude Launch Program free months yet (lumen/data-pipelines#418), so report ARR by running the query, not by reading this table. One row per customer per day.

| Column | Description |
|---|---|
| `snapshot_date` | Day of the snapshot (UTC) |
| `stripe_customer_id` | Billing account; see [[entity.customer]] |
| `arr_usd` | ARR in USD, net of discounts; see [[metric.arr]] |

### analytics.fct_signup_funnel
One row per trial account. Used by [[metric.trial-to-paid]].

| Column | Description |
|---|---|
| `account_id` | Trial account |
| `trial_started_at` | Trial start timestamp (UTC) |
| `activated_at` | The account's first `workflow_run`. A "first run" proxy, **not** activation as defined in [[entity.engagement-event]], which needs a second user. About 6 in 10 trials have it; fewer than 1 in 5 are activated. Compute activation from `raw_events.tracks` ([[analysis.2025-12-team-activation]]) |
| `converted_at` | First paid invoice; null if not converted |

### analytics.dim_workspace_customer
Maps product workspaces to billing accounts (one-to-many).

| Column | Description |
|---|---|
| `workspace_id` | Product workspace |
| `stripe_customer_id` | Billing account |
