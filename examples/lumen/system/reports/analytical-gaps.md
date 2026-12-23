# Analytical gaps report

_Run 2026-11-28 · 1 high · 2 medium · 0 low._

> **Human in the loop.** Nothing here has been changed. For each finding: **accept** the proposed fix, **reject** it (with a reason), or **refine** it (say what to change and the agent re-proposes). To act, run the `review-kb-checks` skill in your LLM tool and give it a finding's code.

### 1. `GAP-22adaa` [high] Four people compute CAC payback by acquisition channel by hand every week, and two answers for paid search (14 and 19 months) are in circulation, one of them in the FY27 budget draft.

- **Where:** `analytics-reference/metrics/cac-payback.md#by-channel`
- **Kind:** `concept_gap`
- **Found by:** the agent pass
- **Proposed fix:** Give metric.cac-payback an owner (finance) and agree its numerator first; the owners already disagree on it. Then add a by-channel section to that metric rather than a new one.
- **Recommended action:** **refine** (high confidence)
- **Evidence:**
  - #ask-data, 2026-11-03 to 2026-11-20: 7 questions about payback by channel, from the growth lead, two demand-gen managers, and FP&A.
  - #finance, 2026-11-14: "Paid search payback is 19 months on fully loaded S&M." #growth, 2026-11-17: "Paid search pays back in 14."
  - Drive: Finance/Board/FY27 budget draft, slide 9, uses 14 months.
  - metric.cac-payback is a draft with no owner: "Finance and growth disagree on the numerator."
- **Importance:** frequency: 3 · breadth: 3 · stakes: 2 · inconsistency: 3 · total: 11
- **Draft:**
  - path: analytics-reference/metrics/cac-payback.md (new section)
  - markdown:

    ````markdown
    ## By acquisition channel
    *Draft.* Same formula as the company metric, with S&M spend and new ARR split by `signup_source`.
    Open question for the owner: fully loaded S&M or paid acquisition only. Paid search is 19 months one way and 14 the other.
    ````

- **Outreach:** Hi both: payback by channel came up 7 times in #ask-data in three weeks, and two numbers for paid search (19 and 14 months) are in use, one in the FY27 budget draft. Could finance own metric.cac-payback and pick the numerator (fully loaded or paid only)? Once that's settled, I'll add the channel split.

### 2. `GAP-69e047` [medium] Five people asked why NRR jumped in October. It didn't: the dashboard they read counts Launch Program free months, and Slack is passing around a different, wrong explanation.

- **Where:** `analytics-reference/metrics/net-revenue-retention.md#history`
- **Kind:** `knowledge_gap`
- **Found by:** the agent pass
- **Proposed fix:** Add to Caveats in metric.net-revenue-retention: "October 2026 did not jump. The certified query gives 102.7% for September and 102.5% for October. A dashboard built on `analytics.fct_arr_daily` shows 105.9% for October, because it counts Launch Program free months ([[source.salesforce]])."
- **Recommended action:** **accept** (medium confidence)
- **Evidence:**
  - #ask-data and #bizops, 2026-11-02 to 2026-11-19: the same question from the CEO, two AEs, BizOps, and board prep.
  - #finance, 2026-11-04, the answer people got: "October NRR is +3.2 pts, and most of it is annual renewals that came early to get the 17% discount."
  - [[query.fct-nrr-monthly]], run for both months: 102.7% in September, 102.5% in October. The same calculation on `analytics.fct_arr_daily` gives 105.9% for October.
  - metric.net-revenue-retention, Caveats: an NRR built from `analytics.fct_arr_daily` counts free months "and overstates expansion."
- **Importance:** frequency: 2 · breadth: 3 · stakes: 3 · inconsistency: 3 · total: 11
- **Outreach:** Finance: the October NRR question keeps coming back, and the 11/4 answer in #finance explains a jump that the certified query doesn't show (102.7% to 102.5%). OK to put that in the NRR metric's caveats, and to point the dashboard at the certified query?

### 3. `GAP-e5c62d` [medium] Every Monday, BizOps builds the weekly business review's ARR bridge by hand in Sheets, from the same three queries.

- **Where:** `execution/skills/wbr-arr-bridge/SKILL.md`
- **Kind:** `skill_gap`
- **Found by:** the agent pass
- **Proposed fix:** Adopt the drafted skill, which links model.arr-bridge and tooling.google-sheets instead of restating them.
- **Recommended action:** **accept** (medium confidence)
- **Evidence:**
  - Drive: Exec/Weekly Business Review, 11 weekly copies of "WBR ARR bridge" since 2026-09-01, each built by one of two BizOps analysts.
  - Warehouse query history: the same three queries against analytics.fct_arr_daily every Monday morning.
- **Importance:** frequency: 2 · breadth: 1 · stakes: 2 · inconsistency: 1 · total: 6
- **Draft:**
  - path: execution/skills/wbr-arr-bridge/SKILL.md
  - markdown:

    ````markdown
    ---
    name: wbr-arr-bridge
    description: Build the weekly business review's ARR bridge (new, expansion, contraction, churn) for the week just ended, in the standard Sheets layout. Use on Mondays, or when someone asks for this week's ARR bridge.
    ---
    
    # Weekly ARR bridge
    
    1. Pull last week's and this week's ARR from [[query.fct-arr-daily]].
    2. Classify each customer's change as in [[model.arr-bridge]].
    3. Write it to the WBR sheet following [[tooling.google-sheets]].
    ````

- **Outreach:** BizOps: you've rebuilt the WBR ARR bridge by hand 11 Mondays running. Want a skill for it? The draft is attached. The one thing I need is whether the bridge should match the board pack's rounding.
