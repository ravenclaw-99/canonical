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
tables: [analytics.fct_arr_daily]
tags: [efficiency]
---

## Definition
*Draft.* Months of gross-margin-adjusted new ARR needed to recover sales and marketing spend.

## Formula
To be agreed. The ARR side is computed from `analytics.fct_arr_daily` (new ARR by month, through [[metric.arr]]); no table holds sales and marketing spend yet. Open question: should it be fully loaded S&M, or paid acquisition only?

## Caveats
- No owner yet. Finance and growth disagree on the numerator. Don't report this to the board until it's reviewed.

## History
