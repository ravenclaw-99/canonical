---
id: entity.engagement-event
type: entity
title: Engagement events → product concepts
owner: data
status: reviewed
updated: 2026-11-14
grain: One row per tracked event.
primary_key: event_id
uses: [source.product-events, entity.customer, register.key-tables, entity.subscription]
tags: [product, engagement]
---

## Definition
Maps raw tracked events to the product concepts analysts actually use.

| Concept | Event(s) | Notes |
|---|---|---|
| **Active user** | `workflow_run` | **Not** `session_start`; see the known issues in [[source.product-events]]. Daily count is [[metric.dau]] |
| **Ran a workflow** | the account's first `workflow_run` | First step after sign-up in the trial funnel |
| **Activated account** | ≥ 3 `workflow_run` by **≥ 2 distinct users** within 14 days of signup | The second person is the point: solo trials almost never pay ([[analysis.2025-12-team-activation]]). Not the same as `fct_signup_funnel.activated_at` (see [[register.key-tables]]) |
| **Power user** | ≥ 20 `workflow_run` in a trailing 7 days | |
| **Session** | consecutive `workflow_run` events by one user, no gap over 30 minutes | Used by [[metric.sessions-per-user]] (draft) |
| **First use** | a user's first `workflow_run` (`first_active_date`) | Starts the cohort for [[metric.d7-retention]] |
| **Seat utilization** | distinct active users / paid seats | Joins to [[entity.subscription]] for seats |

Used by [[metric.trial-to-paid]]. The trial funnel is: trial started → ran a workflow → activated account (a second person is using it) → paid within 30 days.

## Edge cases
- API-triggered runs count as activity, but they're attributed to the API key's owner.
- **Invites aren't tracked in product events.** The auth service sends them. Count people by distinct `user_id` on `workflow_run`.
