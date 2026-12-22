---
id: metric.net-revenue-retention
type: metric
title: Net Revenue Retention (NRR)
owner: finance
status: reviewed
updated: 2026-10-19
unit: percent
grain: trailing 12 months, company
direction: up_is_good
computed_by: [query.fct-nrr-monthly]
derived_from: [metric.arr]
uses: [entity.customer]
tables: [analytics.fct_nrr_monthly]
cites: [source.salesforce]
see_also: [query.fct-arr-daily]
tags: [revenue, retention, board]
---

## Definition
Of the ARR we had from customers 12 months ago, what share do those same customers generate today, including expansion and net of contraction and churn?

## Formula
`NRR = ARR_today(cohort) / ARR_12mo_ago(cohort)`, where the cohort is every [[entity.customer]] active 12 months ago.

## Certified query
[[query.fct-nrr-monthly]], which reconciles to the board pack within ±0.3 points.

## Caveats
- New customers acquired in the window are **excluded** by construction.
- Merged accounts (see [[entity.customer]]) are treated as continuous, not as churn plus a new customer.
- **Expansion counts from the first paid month, not from signature.** A Launch Program add-on adds nothing to NRR during its free months ([[source.salesforce]]). An NRR built from Salesforce amounts, from `analytics.fct_arr_daily`, or from `analytics.fct_nrr_monthly_v2` counts them and overstates expansion. Use [[query.fct-nrr-monthly]].

## History
- **2026-10-19:** Expansion counts from the first paid month (Launch Program contracts, [[source.salesforce]]). [[query.fct-nrr-monthly]] was re-certified to match [[query.fct-arr-daily]].
- **2026-06-10:** Inherits the net-of-discount change in [[metric.arr]].
