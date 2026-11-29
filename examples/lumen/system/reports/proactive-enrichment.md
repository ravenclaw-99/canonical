# Proactive enrichment report

_Run 2026-11-28 · 3 high · 1 medium · 1 low._

> **Human in the loop.** Nothing here has been changed. For each finding: **accept** the proposed fix, **reject** it (with a reason), or **refine** it (say what to change and the agent re-proposes). To act, run the `review-kb-checks` skill in your LLM tool and give it a finding's code.

### 1. `ENR-27def0` [high] Finance agreed in #finance to take design-partner pilots out of NRR's starting cohort from FY27 Q1, and the NRR definition doesn't say so.

- **Where:** `analytics-reference/metrics/net-revenue-retention.md#design-partner-pilots`
- **Kind:** `definition_change`
- **Found by:** the agent pass
- **Proposed fix:** Finance confirms the start date, then adds to History: "2027-02-01: design-partner pilots (90-day, $0 invoices, `is_design_partner` in Salesforce) leave the starting cohort." The certified NRR query then needs re-certifying, because the cohort changes.
- **Recommended action:** **refine** (high confidence)
- **Evidence:**
  - #finance, 2026-11-18, thread "Q4 board pack: NRR". CFO: "From FY27 Q1 we take the design-partner pilots out of the NRR base. They were never priced."
  - Same thread, data lead: "Pilots are flagged is_design_partner in Salesforce only, not in Stripe. We'd need the join."
  - [[query.fct-nrr-monthly]] builds the cohort from every customer with ARR > 0, so pilots on $0 invoices drop out already; pilots on discounted paid plans don't.

### 2. `ENR-f29c54` [high] lumen/data-pipelines#412 rebuilt NRR as analytics.fct_nrr_monthly_v2 and dropped the old table, but the certified query and the NRR metric still point at analytics.fct_nrr_monthly. The rebuild also uses the June ARR logic, so it counts Launch Program free months.

- **Where:** `analytics-reference/data/certified-queries/fct-nrr-monthly.md#v2-rebuild`
- **Kind:** `pipeline_change`
- **Found by:** the agent pass
- **Proposed fix:** Don't re-certify v2 as it stands. Data rebuilds it on the 2026-10-19 SQL of query.fct-arr-daily (with lumen/data-pipelines#418), then finance re-certifies it with the same ±0.3-point board-pack test, and the metric's implementation moves to the new table. Until then, report NRR by running query.fct-nrr-monthly. Same root cause as SCH-902bfe; resolve the two together.
- **Recommended action:** **refine** (high confidence)
- **Evidence:**
  - https://github.com/lumen/data-pipelines/pull/412, merged 2026-11-17: "Rebuild NRR directly on stg_stripe__subscriptions_daily. fct_nrr_monthly is dropped after 2026-11-20."
  - The PR's SQL: `where status = 'active' and is_paid_plan`, with no join to `raw_stripe.discounts`. [[query.fct-arr-daily]], re-certified 2026-10-19, leaves out subscriptions under a 100%-off coupon.
  - [[source.salesforce]]: Acme Logistics' Launch Program add-on ($216K a year) has been on a 100%-off coupon since 2026-10-15, so v2's October NRR includes it.
  - analytics-reference/metrics/net-revenue-retention.md: "implementation: analytics.fct_nrr_monthly"

### 3. `ENR-572a35` [high] Scheduled workflows now fire workflow_run (with trigger = 'schedule'), so DAU, D7 retention, and sessions all count users whose workflows ran while they were away.

- **Where:** `analytics-reference/product/engagement-mapping.md#scheduled-runs`
- **Kind:** `tracking_change`
- **Found by:** the agent pass
- **Proposed fix:** Product decides whether scheduled runs count as activity. If they don't, filter trigger != 'schedule' in the Active user row and in metric.dau, metric.d7-retention, and metric.sessions-per-user. Until then, add a caveat to metric.dau: "From 2026-11-18, includes scheduled runs (about 6% of runs)."
- **Recommended action:** **refine** (medium confidence)
- **Evidence:**
  - https://github.com/lumen/app/pull/2231, merged 2026-11-18: "Fire workflow_run for scheduled executions; new property trigger: manual | api | schedule"
  - #product-launches, 2026-11-18: "Scheduled workflows are GA. Early accounts schedule about 6% of their runs."

### 4. `ENR-76f4f0` [medium] The Teams plan launched on 2026-11-19 behind the teams_plan flag, so subscriptions can now be on plan tier `teams`, which the subscription entity doesn't mention.

- **Where:** `analytics-reference/data/entities/subscription.md#teams-plan`
- **Kind:** `product_launch`
- **Found by:** the agent pass
- **Proposed fix:** Add to Edge cases: "`teams` plan (since 2026-11-19, flag `teams_plan`): per seat with a 3-seat minimum, monthly or annual. It's an ordinary paid subscription for ARR."
- **Recommended action:** **accept** (medium confidence)
- **Evidence:**
  - #product-launches, 2026-11-19: "Teams is live for 25% of new signups (flag teams_plan). 3-seat minimum, monthly or annual, Stripe prices price_teams_m and price_teams_y."

### 5. `ENR-cba664` [low] Lumen signed an annual Hex contract ($18K a year, first invoice due 2026-12-15), and the vendor register, which needs a row before the first payment, has none.

- **Where:** `analytics-reference/finance/vendors.md#hex`
- **Kind:** `vendor`
- **Found by:** the agent pass
- **Proposed fix:** Add a row: `| Hex | G&A: data tooling | annual | net 30 | data | 2027-11-20 |`
- **Recommended action:** **accept** (high confidence)
- **Evidence:**
  - #bizops, 2026-11-20, procurement thread: "Hex is signed. Annual, $18K, net 30, starts 11/20. First invoice mid-December."
  - register.vendors: "New vendors over $10K/yr need a row here before the first payment."
