---
id: metric.d7-retention
type: metric
title: D7 User Retention
owner: product
status: reviewed
updated: 2026-10-06
unit: percent
grain: weekly first-use cohort, company
direction: up_is_good
reads: [source.product-events]
uses: [entity.engagement-event]
tables: [analytics.fct_user_activity_daily]
see_also: [metric.cohort-retention]
tags: [product, retention, engagement]
---

## Definition
Of the users who ran their first workflow in a given week, the share who ran at least one workflow again **on day 7**: the UTC calendar day seven days after their first run.

## Formula
`D7 = users active on first_active_date + 7 / users whose first_active_date is in the cohort week`

"Active" means at least one `workflow_run` that day ([[entity.engagement-event]]).

## Tables and filters
| | |
|---|---|
| Table | `analytics.fct_user_activity_daily`: one row per user per UTC day with at least one workflow run |
| Cohort | `first_active_date` in the week, Monday to Sunday (UTC) |
| Returned | a row where `activity_date = first_active_date + 7` and `workflow_runs > 0` |
| Exclude | `is_internal = true` (Lumen staff, and test and demo workspaces) |
| Report | only cohorts whose last user reached day 8, so the week is complete |

## Caveats
- **Day 7, not "any day in the first week".** "Active on any of days 1–7" runs about 20 points higher. It's what the product analytics tool's default retention chart shows, so people quote it. Say which one you mean.
- Activity is `workflow_run`, never `session_start`. Usage-alert emails log a `session_start` with no real use (see [[source.product-events]]).
- This is user retention. Whether *customers* stay is [[metric.cohort-retention]].
- API-triggered runs count, attributed to the API key's owner.

## History
- **2026-10-06:** Governed, from analytical-gaps finding `GAP-ffaf65`. Product and growth had been reporting D7 from different tools, with different windows (day 7 vs days 1–7), 19 points apart in the same weekly review.
