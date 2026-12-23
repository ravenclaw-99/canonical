---
id: metric.arr
type: metric
title: Annual Recurring Revenue (ARR)
owner: finance
status: reviewed
updated: 2026-10-19
unit: usd
grain: daily snapshot, company
direction: up_is_good
computed_by: [query.fct-arr-daily]
reads: [source.salesforce]
uses: [entity.subscription, entity.customer]
cites: [source.stripe]
tags: [revenue, board]
---

## Definition
The annualized value of all active, paid, recurring subscriptions on a given day, after discounts and excluding one-time fees.

## Formula
`ARR = Σ (monthly-normalized subscription price × quantity) × 12` over active subscriptions in [[entity.subscription]]. Computed **only** by the certified query [[query.fct-arr-daily]].

## Caveats
- Annual plans are normalized to monthly before ×12. Never use invoice amounts (see [[source.stripe]] known issues).
- Paused subscriptions are excluded.
- **Free months aren't ARR.** An add-on sold under the Launch Program has its first months free. Stripe shows it as `active` from the contract start, with a 100%-off coupon (`LAUNCH100`) for the free months, and Salesforce shows the full amount from signature ([[source.salesforce]]). It counts toward ARR from its first paid month. [[query.fct-arr-daily]] excludes the free months. The materialized `analytics.fct_arr_daily` doesn't yet, so don't read ARR from it (see the query).
- Bookings aren't ARR. Never compute ARR from Salesforce opportunity amounts.

## History
- **2026-10-19:** Free months are excluded, after the first Launch Program contract (Acme Logistics, [[source.salesforce]]). [[query.fct-arr-daily]] was re-certified to drop subscriptions under a 100%-off coupon. Nothing to restate: no earlier contract had free months.
- **2026-06-10:** Discounts are now netted in ARR (previously reported gross). Restated back to January 2025.
