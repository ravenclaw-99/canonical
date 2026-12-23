# Schema integrity report

_Run 2026-11-28 · 2 high · 3 medium · 1 low._

> **Human in the loop.** Nothing here has been changed. For each finding: **accept** the proposed fix, **reject** it (with a reason), or **refine** it (say what to change and the agent re-proposes). To act, run the `review-kb-checks` skill in your LLM tool and give it a finding's code.

### 1. `SCH-3eb1e7` [high] Documented column `analytics.fct_signup_funnel.trial_started_at` no longer exists

- **Where:** `analytics.fct_signup_funnel.trial_started_at`
- **Kind:** `missing_column`
- **Proposed fix:** Looks renamed to `trial_start_ts`; update the register and any queries.
- **Recommended action:** **accept** (medium confidence)
- **Evidence:**
  - documented in `analytics-reference/data/key-tables.md`

### 2. `SCH-902bfe` [high] `analytics.fct_nrr_monthly` is referenced in the knowledge base but no longer exists in the warehouse

- **Where:** `analytics.fct_nrr_monthly`
- **Kind:** `missing_table`
- **Proposed fix:** It looks like it was renamed to `analytics.fct_nrr_monthly_v2`. Update the references and re-validate. A certified query uses it, so its owner must re-certify: `analytics-reference/data/certified-queries/fct-nrr-monthly.md`.
- **Recommended action:** **refine** (high confidence)
- **Evidence:**
  - referenced at `analytics-reference/data/certified-queries/fct-nrr-monthly.md:11`
  - referenced at `analytics-reference/data/certified-queries/fct-nrr-monthly.md:20`
  - referenced at `analytics-reference/metrics/net-revenue-retention.md:14`

### 3. `SCH-36a9e9` [medium] `analytics-reference/metrics/cac-payback.md`: no owner (owner: unowned)

- **Where:** `analytics-reference/metrics/cac-payback.md`
- **Kind:** `owner`
- **Proposed fix:** Name the person or team accountable for it.
- **Recommended action:** **refine** (high confidence)
- **Evidence:**
  - `analytics-reference/metrics/cac-payback.md`: no owner (owner: unowned)

### 4. `SCH-04c433` [medium] Key table column `analytics.fct_arr_daily.plan_tier` exists in the warehouse but isn't documented anywhere

- **Where:** `analytics.fct_arr_daily.plan_tier`
- **Kind:** `undocumented_column`
- **Proposed fix:** Add a row for `plan_tier` under `### analytics.fct_arr_daily` in `analytics-reference/data/key-tables.md`, with a description.
- **Recommended action:** **refine** (high confidence)

### 5. `SCH-12a282` [medium] Key table column `analytics.fct_signup_funnel.trial_start_ts` exists in the warehouse but isn't documented anywhere

- **Where:** `analytics.fct_signup_funnel.trial_start_ts`
- **Kind:** `undocumented_column`
- **Proposed fix:** Add a row for `trial_start_ts` under `### analytics.fct_signup_funnel` in `analytics-reference/data/key-tables.md`, with a description.
- **Recommended action:** **refine** (high confidence)

### 6. `SCH-44f1e6` [low] `analytics-reference/metrics/cac-payback.md`: draft for 119 days; review or delete it

- **Where:** `analytics-reference/metrics/cac-payback.md`
- **Kind:** `stale_draft`
- **Proposed fix:** Its owner reviews it, or deletes it.
- **Recommended action:** **refine** (high confidence)
- **Evidence:**
  - `analytics-reference/metrics/cac-payback.md`: draft for 119 days; review or delete it
