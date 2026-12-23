---
id: metric.cac-payback
type: metric
title: CAC Payback (months)
owner: unowned
status: draft
updated: 2026-08-01
unit: months
grain: quarterly, company
direction: down_is_good
derived_from: [metric.arr]
uses: [query.fct-arr-daily]
tables: [analytics.stg_stripe__subscriptions_daily, raw_stripe.discounts]
tags: [efficiency]
---

## Definition
*Draft.* Months of gross-margin-adjusted new ARR needed to recover sales and marketing spend.

## Formula
To be agreed. The ARR side is new ARR by month from the certified query [[query.fct-arr-daily]] (see [[metric.arr]]), not the materialized `analytics.fct_arr_daily`, which still counts Launch Program free months. No table holds sales and marketing spend yet. Open question: should it be fully loaded S&M, or paid acquisition only?

## Caveats
- No owner yet. Finance and growth disagree on the numerator. Don't report this to the board until it's reviewed.

## History
