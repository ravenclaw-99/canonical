---
id: entity.subscription
type: entity
title: Subscription
owner: finance
status: reviewed
updated: 2026-10-19
grain: One row per Stripe subscription per day (daily snapshot).
primary_key: subscription_id, snapshot_date
depends_on: [source.stripe, source.salesforce, entity.customer]
tags: [core, revenue]
---

## Definition
A recurring paid agreement for one plan. A [[entity.customer]] may have several at once (e.g. a base plan plus an add-on).

## Identifiers across sources
- `subscription_id` from [[source.stripe]]

## Edge cases
- Paused subscriptions count as **inactive** for ARR but are not churned until they're cancelled.
- **Active but free.** A Launch Program add-on is `active` from its contract start, but a 100%-off coupon (`raw_stripe.discounts`) makes its first months free ([[source.salesforce]]). It counts toward [[metric.arr]] from the first paid month. The status alone doesn't tell you this; check the coupon.
