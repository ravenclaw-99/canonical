---
id: source.stripe
type: source
title: Stripe (billing)
owner: finance
status: reviewed
updated: 2026-11-16
system: Stripe
sync: Fivetran, every 6 hours, into raw_stripe.*
see_also: [source.product-events, metric.arr]
tags: [billing, revenue]
---

## Authoritative for
- Subscriptions, plan, price, and billing interval
- Invoices, payments, refunds
- The billing account (`stripe_customer_id`): the canonical grain of [[entity.customer]]

## Not authoritative for
- Product usage or seats in use (see [[source.product-events]])
- Sales-assisted contract terms before they're entered in Stripe

## Tables
- `raw_stripe.customers`: one row per billing account, with its billing address (`address_state`, `address_country`) and `tax_exempt`
- `raw_stripe.subscriptions`, `raw_stripe.subscription_items`, `raw_stripe.invoices`, `raw_stripe.refunds`, `raw_stripe.discounts` (coupons applied to subscriptions)

## Known issues
- **Refunds post on a ~2-day lag.** Month-end revenue figures move by up to 0.4% in the first week of the following month. Close the books on business day 3, not day 1.
- **Annual plans are billed upfront.** Never derive ARR from invoice amounts. Use subscription price × interval normalization (see [[metric.arr]]).
- **Free months are a coupon, not a trial.** Launch Program add-ons are `active` from the contract start, with a 100%-off `LAUNCH100` coupon for the free months in `raw_stripe.discounts`. The modeled subscription tables don't carry coupons, so they make a free add-on look fully paid. See [[metric.arr]].
- **The customer address is the billing address**, often a headquarters or AP office. It isn't where the customer's users are, which is what sales tax goes by, and `tax_exempt` was never maintained. For sales tax, use [[register.sales-tax]].
- **Two test-mode customers leaked into production in March 2025** (`cus_TEST*`). They're excluded in `stg_stripe__customers`.
