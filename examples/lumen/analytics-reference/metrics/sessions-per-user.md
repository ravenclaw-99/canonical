---
id: metric.sessions-per-user
type: metric
title: Sessions per Weekly Active User
owner: product
status: draft
updated: 2026-11-10
unit: sessions per user
grain: weekly (Monday to Sunday, UTC), company
direction: up_is_good
reads: [source.product-events]
uses: [entity.engagement-event]
tables: [analytics.fct_sessions_daily]
see_also: [metric.dau]
tags: [product, engagement]
---

## Definition
*Draft, created from analytical-gaps finding `GAP-3441b3` on 2026-11-09. Product signs it off.* The average number of sessions in a week per user who had at least one session that week.

## Formula
`sessions in the week / distinct users with at least one session in the week`

A **session** is a run of one user's `workflow_run` events with no gap longer than 30 minutes ([[entity.engagement-event]]).

## Tables and filters
- `analytics.fct_sessions_daily`: one row per session. `session_start_ts` decides which week a session belongs to.
- Exclude `is_internal = true`.

## Open questions before review
- **The gap.** 30 minutes is product's default. Growth used 60 minutes in the onboarding work, which gives about 15% fewer sessions. Pick one.
- **API runs.** Should API-triggered runs make sessions? They inflate the number for accounts that automate heavily.

## Caveats
- Don't build sessions from `session_start`. Usage-alert emails create logins with no use ([[source.product-events]]).
- Not comparable with [[metric.dau]]: DAU counts people per day, this counts visits per weekly user.
