---
id: metric.trial-to-paid
type: metric
title: Trial-to-Paid Conversion
owner: growth
status: reviewed
updated: 2026-10-26
unit: percent
grain: weekly signup cohort
direction: up_is_good
uses: [entity.engagement-event, entity.customer]
tables: [analytics.fct_signup_funnel]
tags: [funnel, growth]
---

## Definition
Of the accounts that start a trial in a given week, the share that become a paying [[entity.customer]] within 30 days.

## Formula
`accounts converted to paid within 30 days / trials started in week`

## Caveats
- Cohorts need 30 days to mature. Never report the last four weeks as final.
- Funnel steps (trial started → ran a workflow → activated → paid) use the definitions in [[entity.engagement-event]]. Activation needs a second user. Don't use `fct_signup_funnel.activated_at` for the activated step: it's only the first run ([[analysis.2025-12-team-activation]]).

## History
- **2026-10-26, proposed, not in force:** growth wants to shorten the window from 30 to 21 days (agreed in Slack). Finance hasn't signed off, so the window is still **30 days**.
