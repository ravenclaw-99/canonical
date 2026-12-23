# Example: Lumen

**Lumen** is a fictional B2B SaaS company: a workflow tool for operations teams, about $8M ARR, 70 employees, monthly and annual plans. All numbers and vendors are made up.

```
lumen/
  AGENTS.md                      Read first: ground rules for any AI agent
  analytics-reference/           The content house
    metrics/                     ARR, NRR, logo churn, cohort retention, D7 retention, trial-to-paid, …
    data/sources/                Stripe, product events, and their known issues
    data/entities/               Customer, subscription: grain and joins
    data/certified-queries/      SQL its owner has reconciled and certified
    models/                      ARR bridge, operating-model build notes
    frameworks/                  Horizontal methods: growth accounting, mix shift, LMDI, cohort methods
    finance/                     Vendor register, AP/AR conventions, expense tracking
    product/                     Engagement event → product concept mapping
    history/                     Analyses and decisions, with review dates
  execution/
    skills/                      Nine playbooks: forecast comparison, metric questions, month-end flux,
                                 board prep, finding prior analyses, dashboards, Airflow DAGs,
                                 reviewing check findings, processing documentation
    tooling/                     Warehouse, planning tool, Sheets, HTML dashboards, workspace search, Airflow
  system/                        The five checks: jobs, prompts, config, reports, review history
```

Worth looking at:
- `metric.arr` → `query.fct-arr-daily` and `metric.net-revenue-retention` → `query.fct-nrr-monthly`: definitions tied to certified queries, each with its reconciliation and a `certified_sha` that catches any edit to the SQL.
- `metric.d7-retention`: the tables and filters to report it, and the caveat that two tools disagree by 19 points. `metric.sessions-per-user` is still a draft, created from an analytical-gaps finding; it shows what an unreviewed metric looks like.
- `system/reports/`: what all five checks found this week. Checks 4 and 5 come from the canned agent replies in `system/fixtures/agent-replies/`, so you can read them without running an LLM.
- `history/`: `decision.2026-04-usage-alerts` has been reviewed, and its review analysis pushed a known issue back into `source.product-events`.
- `framework.lmdi`: a worked LMDI decomposition of a year's ARR change into customers, mix, seats, and price, adding up exactly, plus a hosting-cost example.
- `model.operating-model`: how the operating model is built (revenue build → headcount → opex → cash), which the `month-end-flux` and `board-prep-pivot` skills rely on.
- `execution/skills/`: each skill links to definitions and tooling instead of restating them. `month-end-flux` pulls its categories and thresholds from `register.expense-tracking`, for example.
- `metric.cac-payback`: deliberately unowned, so you can see what the checker warns about.

```bash
python3 ../../tools/kb.py check .
python3 ../../tools/kb.py index .
```
