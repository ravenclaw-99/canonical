---
id: analysis.2025-12-team-activation
type: analysis
title: Which trials pay? Solo vs. team accounts
owner: product
status: reviewed
updated: 2025-12-16
question: About 60% of trials run a workflow, but only about 7% pay. What separates the trials that pay from the ones that don't?
confidence: high
uses: [entity.engagement-event, metric.trial-to-paid, source.product-events]
see_also: [register.key-tables]
tags: [funnel, activation, product]
---

## Question
The growth dashboard counted an account as activated at its first `workflow_run` (`analytics.fct_signup_funnel.activated_at`). About 60% of trials got there, but trial-to-paid stayed near 7%. A product analyst asked an agent what actually predicts payment. This is its write-up, reviewed by product.

## Method
For June–November 2025 sign-ups, compared accounts that paid within 30 days with those that didn't. We looked at the number of runs, the templates used, time to first run, and the number of distinct users running workflows in the first 14 days. `raw_events.tracks` has `user_id` on every `workflow_run`.

## Findings
1. **The second person is what matters.** Accounts where at least two people ran workflows within 14 days paid at about 50%. Single-user accounts paid at about 2%, however much that one person used the product. Lumen is bought by teams.
2. Run volume adds little once you control for team size. A solo account with 20 runs pays about as often as one with 3.
3. "First workflow run" doesn't predict payment by itself, so it's a poor activation metric.

## Conclusion
Activation should require a second user. Confidence is high: the gap (50% vs. 2%) holds in every monthly cohort and every template.

## What this changes
- [[entity.engagement-event]]: an **activated account** is ≥ 3 `workflow_run` by ≥ 2 users within 14 days of signup.
- [[register.key-tables]]: `activated_at` is documented as a "first run" proxy, not activation. Rebuilding it (lumen/data-pipelines#401) was deprioritized.
- The growth team's onboarding goal moved from "first run" to "second teammate running a workflow".
