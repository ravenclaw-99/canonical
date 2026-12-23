#!/usr/bin/env python3
"""Write the example's SIMULATED review history: system/state/review-ledger.jsonl.

Eight weeks of Lumen reviewing its checks (2026-09-28 to 2026-11-20), so `stats`, `autonomy`, and
`learn` have something to show. Every line is marked "simulated": true. Re-run it to regenerate:

    python3 system/fixtures/simulate_ledger.py        (from examples/lumen)

The people (all fictional):
    maya.chen   data lead, owns the knowledge base; reviews schema integrity and cohesion
    sam.ortiz   finance analytics; reviews semantic integrity (definitions)
    dev.patel   product analytics; reviews proactive enrichment and analytical gaps

Artifact paths are real files in this example. Warehouse tables and columns are the ones Lumen had
while each finding was open; the fixture catalog only holds today's warehouse.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KB = HERE.parent.parent
sys.path.insert(0, str(KB.parent.parent / "tools" / "runtime"))
from ledger import finding_ref  # noqa: E402

START = dt.date(2026, 9, 28)  # a Monday
PR_BASE = "https://github.com/lumen/analytics-kb/pull/"
REVIEWER_AGENT_FROM_WEEK = 3  # the reviewer agent was switched on for schema + semantic from week 4

# (week, check, kind, where, severity, recommended, confidence, human, note, reviewer agent opinion)
# note: the reason for a reject, or the refinement for a refine. Every refine is followed by an accept
# of the revised fix (history, not a second vote). "ra" is the reviewer agent's opinion once it's on.
D: list[tuple] = []


def add(week, check, kind, where, sev, rec, conf, human, note="", ra=None):
    D.append((week, check, kind, where, sev, rec, conf, human, note, ra))


S, M, C, E, G = ("schema-integrity", "semantic-integrity", "cohesion-redundancy",
                 "proactive-enrichment", "analytical-gaps")

# --- Schema integrity: undocumented key-table columns (22 votes: 20 refine, 2 reject) -----------
# The fix always needs a person to write the description, so humans "refine" with the description.
undocumented = [
    ("analytics.fct_arr_daily.snapshot_date", "Day of the snapshot, UTC. One row per customer per day."),
    ("analytics.fct_arr_daily.stripe_customer_id", "Billing account. This is the customer grain; link entity.customer."),
    ("analytics.fct_arr_daily.arr_usd", "ARR in USD, net of discounts. Only via query.fct-arr-daily."),
    ("analytics.fct_signup_funnel.account_id", "Trial account (one per signup, not per user)."),
    ("analytics.fct_signup_funnel.activated_at", "First time the account met activation (3 runs by 2 users in 14 days)."),
    ("analytics.fct_signup_funnel.converted_at", "First paid invoice; null if the trial never converted."),
    ("analytics.dim_workspace_customer.workspace_id", "Product workspace. Several can map to one billing account."),
    ("analytics.dim_workspace_customer.stripe_customer_id", "Billing account the workspace rolls up to."),
    ("analytics.fct_arr_daily.currency", "Billing currency (ISO code). arr_usd is already converted at the month's rate."),
    ("analytics.fct_arr_daily.billing_interval", "month or year. Annual rows are already divided by 12 before ×12."),
    ("analytics.fct_arr_daily.is_annual", "Convenience flag, same as billing_interval = 'year'. Dropped in the v3 model."),
    ("analytics.fct_arr_daily.region", "Billing country grouped into NA / EMEA / APAC, from the Stripe address."),
    ("analytics.fct_arr_daily.csm_owner", "CSM assigned in Salesforce at snapshot time. Not historical before 2026-05."),
    ("analytics.fct_signup_funnel.signup_source", "First-touch channel from the signup form: organic, paid, partner, sales."),
    ("analytics.fct_signup_funnel.employee_band", "Self-reported company size at signup. Unreliable for < 10."),
    ("analytics.fct_signup_funnel.first_workflow_at", "First workflow_run in the account. Feeds the activation step."),
    ("analytics.fct_signup_funnel.sales_assisted", "True if an AE touched the trial. Exclude from self-serve funnel views."),
    ("analytics.fct_signup_funnel.trial_length_days", "14 by default, 30 for partner trials. Use it, don't hard-code 14."),
    ("analytics.dim_workspace_customer.is_primary", "The workspace that holds the billing admin. Exactly one per customer."),
    ("analytics.dim_workspace_customer.linked_at", "When the workspace was attached to the billing account."),
]
for i, (where, desc) in enumerate(undocumented):
    add(i // 3, S, "undocumented_column", where, "medium", "refine", "high", "refine", f"Description: {desc}",
        ra=("refine" if i % 7 else "accept") if i // 3 >= REVIEWER_AGENT_FROM_WEEK else None)
add(1, S, "undocumented_column", "analytics.fct_arr_daily._fivetran_synced", "medium", "refine", "high", "reject",
    "Loader bookkeeping column; Fivetran adds it to every table. Don't ask us to document loader columns.")
add(4, S, "undocumented_column", "analytics.fct_signup_funnel._loaded_at", "medium", "refine", "high", "reject",
    "Same as the Fivetran columns: dbt stamps _loaded_at everywhere. Skip any column that starts with an underscore.",
    ra="reject")

# --- Schema integrity: missing columns (9 votes: 7 accept, 2 refine) ------------------------------
for week, where, human, note in [
    (0, "analytics.fct_arr_daily.mrr_usd", "accept", ""),
    (0, "analytics.dim_workspace_customer.customer_id", "accept", ""),
    (1, "analytics.fct_cohort_retention.cohort", "accept", ""),
    (2, "analytics.fct_daily_active_users.date", "accept", ""),
    (3, "analytics.fct_logo_churn_monthly.churned_pct", "refine",
     "Not a rename. churned_pct was revenue churn; churn_rate is logos. Point to metric.logo-churn-rate and flag it for finance."),
    (4, "analytics.fct_daily_active_users.active_users", "accept", ""),
    (5, "analytics.stg_stripe__subscriptions_daily.amount", "refine",
     "Renamed to unit_amount_net in the v3 model, not unit_amount. The suggested column is gross of discounts."),
    (6, "analytics.stg_stripe__subscriptions_daily.interval", "accept", ""),
    (7, "analytics.fct_cohort_retention.active", "accept", ""),
]:
    add(week, S, "missing_column", where, "high", "accept", "medium", human, note,
        ra=("accept" if human == "accept" else "refine") if week >= REVIEWER_AGENT_FROM_WEEK else None)

# --- Schema integrity: missing tables (6 votes: 4 accept, 2 refine) -------------------------------
for week, where, human, note in [
    (0, "analytics.fct_mrr_daily", "accept", ""),
    (1, "analytics.fct_trials", "accept", ""),
    (2, "analytics.dim_customer_workspace", "accept", ""),
    (4, "analytics.fct_retention_cohorts", "refine",
     "Replaced by fct_cohort_retention, not the stg_ table it suggested. Check the dbt changelog before proposing a rename."),
    (5, "analytics.fct_dau", "accept", ""),
    (6, "analytics.fct_churn_monthly", "refine",
     "It was split in two, logo and revenue churn. The KB only needs fct_logo_churn_monthly; drop the revenue reference."),
]:
    add(week, S, "missing_table", where, "high", "accept", "medium", human, note,
        ra=("accept" if human == "accept" else "refine") if week >= REVIEWER_AGENT_FROM_WEEK else None)

# --- Semantic integrity: competing definitions (12 votes, all refine) ------------------------------
# These never graduate: changing what a metric means is always the owner's call.
for week, where, note in [
    (0, "execution/skills/board-prep-pivot/SKILL.md",
     "Don't restate ARR in the skill. Link metric.arr and keep only the board-pack rounding rule."),
    (0, "analytics-reference/models/arr-bridge.md",
     "The bridge's 'ARR' excludes paused subscriptions, same as metric.arr. Replace the paragraph with a link."),
    (1, "execution/skills/month-end-flux/SKILL.md",
     "The skill's churn is revenue churn. Call it gross revenue churn and link metric.logo-churn-rate for logos."),
    (1, "analytics-reference/history/analyses/2026-09-churn-by-cohort.md",
     "Keep the analysis's definition as written (it's history) but add a note that metric.logo-churn-rate supersedes it."),
    (2, "analytics-reference/frameworks/growth-accounting.md",
     "Growth accounting's 'active' must be workflow_run, not session_start. Link metric.dau instead of defining it."),
    (3, "execution/skills/answer-metric-question/SKILL.md",
     "The example answer counted conversions within the 14-day trial. Our window is 30 days; link metric.trial-to-paid."),
    (3, "analytics-reference/models/operating-model.md",
     "The model's 'NRR' is forecast NRR. Rename it 'planned NRR' and link the governed metric for actuals."),
    (4, "execution/tooling/google-sheets.md",
     "The sheet template's ARR column includes one-time fees. Label it 'billings run-rate' and link metric.arr."),
    (5, "analytics-reference/frameworks/mix-shift.md",
     "Mix shift's ARR per customer is fine; it's the denominator that differs. Say 'paying customers' and link entity.customer."),
    (5, "analytics-reference/history/decisions/2026-04-usage-alerts.md",
     "The decision quoted DAU on logins, from before the definition change. Leave it, but add a pointer to metric.dau's history."),
    (6, "execution/skills/compare-forecast-versions/SKILL.md",
     "The planning tool's ARR includes one-time fees. Give it its own name in the skill and keep metric.arr for actuals."),
    (7, "analytics-reference/finance/expense-tracking.md",
     "The 'customer' here is a vendor's customer count, not ours. Rename to 'seats billed' so the checker stops matching it."),
]:
    add(week, M, "competing_definition", where, "high", "refine", "high", "refine", note,
        ra="refine" if week >= REVIEWER_AGENT_FROM_WEEK else None)

# --- Semantic integrity: unlinked mentions (24 votes: 23 accept, 1 reject) -------------------------
unlinked = [
    "analytics-reference/data/key-tables.md", "analytics-reference/metrics/logo-churn-rate.md",
    "analytics-reference/metrics/trial-to-paid.md", "analytics-reference/metrics/dau.md",
    "analytics-reference/data/entities/customer.md", "analytics-reference/data/sources/stripe.md",
    "analytics-reference/data/sources/product-events.md", "analytics-reference/finance/ap-ar.md",
    "analytics-reference/finance/vendors.md", "analytics-reference/frameworks/lmdi.md",
    "analytics-reference/frameworks/cohort-methods.md", "analytics-reference/models/operating-model.md",
    "analytics-reference/history/decisions/2026-10-annual-plan-discount.md",
    "analytics-reference/history/analyses/2026-07-usage-alerts-review.md",
    "execution/skills/answer-metric-question/SKILL.md", "execution/skills/month-end-flux/SKILL.md",
    "execution/skills/compare-forecast-versions/SKILL.md", "execution/skills/find-prior-analyses/SKILL.md",
    "execution/skills/shareable-dashboard/SKILL.md", "execution/skills/create-airflow-dag/SKILL.md",
    "execution/tooling/warehouse-mcp.md", "execution/tooling/html-dashboards.md",
    "execution/tooling/workspace-search.md",
]
for i, where in enumerate(unlinked):
    week = i // 3
    add(week, M, "unlinked_mention", where, "low", "accept", "high", "accept",
        ra="accept" if week >= REVIEWER_AGENT_FROM_WEEK else None)
add(5, M, "unlinked_mention", "analytics-reference/history/analyses/2026-09-churn-by-cohort.md", "low", "accept",
    "high", "reject", "The 'ARR' is inside a quoted customer email. Linking it would change the quote.", ra="accept")

# --- Cohesion & redundancy: near duplicates (14 votes: 4 accept, 10 refine) ------------------------
# Reviewers keep choosing where the one copy lives, so `learn` calibrates this kind to "refine".
A, X = "analytics-reference/", "execution/"
for week, pair, human, note in [
    (0, f"{A}data/entities/customer.md ↔ {A}data/sources/product-events.md", "refine",
     "Keep the workspace-vs-customer rule in entity.customer (finance owns the grain) and link it from the source."),
    (0, f"{A}metrics/arr.md ↔ {A}models/arr-bridge.md", "accept", ""),
    (1, f"{A}finance/ap-ar.md ↔ {A}finance/expense-tracking.md", "refine",
     "Accrual rules belong in register.ap-ar. Expense tracking keeps only its thresholds and links the rest."),
    (1, f"{X}skills/month-end-flux/SKILL.md ↔ {A}finance/expense-tracking.md", "refine",
     "The skill copied the category table. Delete the copy and link register.expense-tracking; the thresholds change monthly."),
    (2, f"{A}history/analyses/2026-07-usage-alerts-review.md ↔ {A}data/sources/product-events.md", "refine",
     "The known issue stays on the source. The analysis keeps one sentence and a link, since it's history."),
    (2, f"{X}tooling/warehouse-mcp.md ↔ {X}tooling/airflow.md", "accept", ""),
    (3, f"{A}frameworks/growth-accounting.md ↔ {A}models/arr-bridge.md", "refine",
     "Not the same thing: the bridge is ARR flows, growth accounting is users. Keep both, and cross-link the shared formula."),
    (3, f"{X}skills/board-prep-pivot/SKILL.md ↔ {X}skills/compare-forecast-versions/SKILL.md", "refine",
     "Pull the shared 'export identical cuts' steps into tooling.planning-mcp and link it from both skills."),
    (4, f"{A}metrics/cohort-retention.md ↔ {A}frameworks/cohort-methods.md", "refine",
     "The metric keeps the definition. The framework keeps the method and the 2025-Q2 exclusion, and links back."),
    (4, f"{A}history/decisions/2026-10-annual-plan-discount.md ↔ {A}history/analyses/2026-09-churn-by-cohort.md",
     "accept", ""),
    (5, f"{A}finance/vendors.md ↔ {A}finance/expense-tracking.md", "refine",
     "Renewal dates live in the vendor register only. Expense tracking links to it instead of listing them."),
    (6, f"{X}skills/answer-metric-question/SKILL.md ↔ {X}skills/find-prior-analyses/SKILL.md", "refine",
     "Both say 'search history first'. Keep it in AGENTS.md rule 5 and have both skills point there."),
    (6, f"{A}models/operating-model.md ↔ {X}skills/month-end-flux/SKILL.md", "accept", ""),
    (7, f"{A}metrics/net-revenue-retention.md ↔ {A}metrics/arr.md", "refine",
     "NRR shouldn't restate the discount rule. Keep it on metric.arr and say 'inherits' with a link."),
]:
    add(week, C, "near_duplicate", pair, "medium", "accept", "medium", human, note)

# --- Proactive enrichment (agent check, Fridays) --------------------------------------------------
for week, kind, where, sev, rec, conf, human, note in [
    (1, "pipeline_change", f"{A}data/sources/stripe.md#sync", "medium", "accept", "medium", "accept", ""),
    (1, "vendor", f"{A}finance/vendors.md#snowflake", "low", "accept", "high", "accept", ""),
    (2, "tracking_change", f"{A}product/engagement-mapping.md#template-used", "medium", "refine", "medium", "refine",
     "template_used isn't activity; it fires on preview. Map it under 'Template use', not 'Active user'."),
    (2, "contract_terms", f"{A}data/sources/salesforce.md#launch-program", "high", "refine", "high", "refine",
     "Put the rule on metric.arr and re-certify query.fct-arr-daily, not only a Salesforce note: free months aren't ARR."),
    (3, "definition_change", f"{A}metrics/trial-to-paid.md#window", "high", "refine", "high", "refine",
     "Growth agreed 21 days in Slack, but finance hasn't signed off. Add it as a proposed History line; the window stays 30 days."),
    (4, "product_launch", f"{A}data/entities/subscription.md#add-ons", "medium", "accept", "medium", "accept", ""),
    (5, "pipeline_change", f"{A}models/arr-bridge.md#hourly-build", "medium", "accept", "medium", "accept", ""),
    (6, "vendor", f"{A}finance/vendors.md#census", "low", "accept", "medium", "reject",
     "The tool was a two-week trial and we didn't buy it. No register row until there's a contract."),
    (6, "tax_rule", f"{A}finance/sales-tax.md", "high", "accept", "high", "accept", ""),
]:
    add(week, E, kind, where, sev, rec, conf, human, note)

# --- Analytical gaps (agent check, Fridays) -------------------------------------------------------
for week, kind, where, sev, human, note in [
    (0, "concept_gap", f"{A}metrics/d7-retention.md", "high", "accept", ""),
    (3, "skill_gap", f"{X}skills/board-prep-pivot/SKILL.md", "medium", "accept", ""),
    (5, "concept_gap", f"{A}metrics/cac-payback.md#by-cohort", "medium", "reject",
     "One-off: the board asked for payback by cohort once, in the Q3 pack. Not worth a governed split yet."),
    (5, "concept_gap", f"{A}metrics/sessions-per-user.md", "medium", "accept", ""),
]:
    add(week, G, kind, where, sev, "accept", "medium", human, note)

# --- Write it -------------------------------------------------------------------------------------
DAY = {S: 0, M: 2, C: 3, E: 0, G: 0}  # review day within the week: Mon schema, Wed semantic, Thu cohesion
WHO = {S: "maya.chen", M: "sam.ortiz", C: "maya.chen", E: "dev.patel", G: "dev.patel"}
# Fridays' checks are reviewed the following Monday.
LAG = {E: 7, G: 7}


def main() -> int:
    lines, sessions = [], {}
    pr_next = 131
    for n, (week, check, kind, where, sev, rec, conf, human, note, ra) in enumerate(D):
        day = START + dt.timedelta(days=7 * week + DAY[check] + LAG.get(check, 0))
        session = (day, WHO[check])
        if session not in sessions:
            sessions[session] = pr_next
            pr_next += 1
        minute = 9 * 60 + 10 + (n * 7) % 180
        ts = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
        ref = finding_ref(check, kind, where)
        base = {"ref": ref, "check": check, "kind": kind, "where": where, "severity": sev,
                "recommended_action": rec, "confidence": conf, "reviewer_agent_action": ra}
        mins = 1 + (n * 5) % 4 if human == "accept" else 3 + (n * 3) % 9
        pr = PR_BASE + str(sessions[session])
        lines.append({"ts": ts.strftime("%Y-%m-%dT%H:%M:00Z"), **base, "human_action": human,
                      "decided_by": WHO[check], "source": "human",
                      "reason": note if human == "reject" else "", "refinement": note if human == "refine" else "",
                      "pr": pr, "minutes": mins, "simulated": True})
        if human == "refine":  # the owner accepts the revised fix later in the same session
            later = ts + dt.timedelta(minutes=4 + n % 6)
            lines.append({"ts": later.strftime("%Y-%m-%dT%H:%M:00Z"), **base, "human_action": "accept",
                          "decided_by": WHO[check], "source": "human", "reason": "", "refinement": "",
                          "pr": pr, "minutes": 1, "simulated": True})
    lines.sort(key=lambda e: e["ts"])
    out = KB / "system" / "state" / "review-ledger.jsonl"
    out.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in lines), encoding="utf-8")
    print(f"wrote {out.relative_to(KB)}: {len(lines)} decisions, {len(D)} first reviews, "
          f"{len(sessions)} review sessions (PRs #131 to #{pr_next - 1})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
