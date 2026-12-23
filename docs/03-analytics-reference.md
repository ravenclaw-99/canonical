# 03 — Analytics reference

The content house: everything the company knows about its own numbers, written so that a new analyst or an AI agent can do correct work on day one.

## What goes in it

Organize subfolders however suits your company. The checker finds artifacts at any depth. A typical layout:

| Folder | Contents | Example |
|---|---|---|
| `metrics/` | Governed definitions for every number that matters: revenue (ARR, NRR), retention (logo, cohort), funnel (signup → activated → paid), efficiency (CAC payback) | `metric.arr` |
| `data/certified-queries/` | SQL that's been validated and **certified** for a metric | `query.fct-arr-daily` |
| `data/sources/` | Every system of record, what it's authoritative for, and its **known issues** | `source.stripe` |
| `data/entities/` | Business objects and their grain: customer, subscription, user, workspace | `entity.customer` |
| `models/` | How metrics connect: ARR bridges, driver trees, how the financial model is built | `model.arr-bridge`, `model.operating-model` |
| `finance/` | Everything needed to calculate financial metrics: vendor register (every vendor, cycle, terms), AP/AR conventions, expense tracking (how spend is coded by category, department, and vendor), close calendar | `register.vendors`, `register.expense-tracking` |
| `product/` | Mapping of engagement and user data to product concepts: what "active" means, activation, seat utilization | `entity.engagement-event` |
| `frameworks/` | **Horizontal** methods that apply across domains: growth accounting, mix-shift analysis, LMDI decomposition, cohort methods | `framework.mix-shift`, `framework.lmdi` |
| `history/` | Analyses (question, method, finding, confidence) and decisions (expected outcome, review date) | `decision.2026-10-annual-plan-discount` |

### Frameworks worth writing down

A framework artifact records how *your* company applies a general method, so every analyst and agent does it the same way. The Lumen example has four:

| Framework | Answers | Example |
|---|---|---|
| Growth accounting | Which flows (new, expansion, contraction, churn) changed a stock? | `framework.growth-accounting` |
| Mix shift | Did a blended rate move because the segments changed, or because their weights did? | `framework.mix-shift` |
| LMDI (Logarithmic Mean Divisia Index) | How much of a change came from each of several multiplied factors (volume, mix, intensity, price), summing exactly with no residual? | `framework.lmdi` |
| Cohort methods | Are newer customers behaving differently, or did something happen this month? | `framework.cohort-methods` |

### The key-tables register

One register lists the tables that matter most, and every column in them. The daily check compares it with the warehouse, so its layout is fixed: a `### schema.table` heading per table, then one row per column, with the column name in backticks.

```markdown
### analytics.fct_arr_daily
One row per customer per day.

| Column | Description |
|---|---|
| `snapshot_date` | Day of the snapshot (UTC) |
| `arr_usd` | ARR in USD, net of discounts |
```

Any other layout is reported as `no_key_tables`, because the check can't read it. Start from `templates/blanks/key-tables.md`, and put its id in `system/config.json` → `key_tables_register`.

### Model build notes

Write down how the financial or operating model is built, not just its outputs: the blocks (revenue build, headcount, non-headcount opex, cash), where each driver comes from, how versions and scenarios are named, and when actuals load. Forecast comparisons and board prep depend on it. See `model.operating-model` in the example.

## Artifact format

Each artifact is one Markdown file with frontmatter. The reference tool parses a deliberately small YAML subset: `key: value` and inline lists `key: [a, b]`.

### Common fields

| Field | Required | Description |
|---|---|---|
| `id` | yes | `<type>.<slug>`, globally unique |
| `type` | yes | see below |
| `title` | yes | Human-readable name |
| `owner` | yes | Person or team accountable. Use `unowned` honestly instead of guessing |
| `status` | yes | `draft` · `reviewed` · `deprecated` |
| `updated` | yes | ISO date of the last meaningful change |
| edges | by type | Typed relations to other nodes, and a `tables` list (see [The graph standard](#the-graph-standard)) |
| `tags` | no | Free-form |

### Types

Types are ordered from fundamental to derived. A node may only depend on (`uses`, `computed_by`, `reads`, `derived_from`, `cites`) the same level or a lower one.

| Level | Type | Extra required fields | Body sections |
|---|---|---|---|
| 0 | `source` | `system` | Authoritative for · Not authoritative for · Tables · Known issues |
| 0 | `register` | `system` | What this is · the register table · Rules |
| 0 | `tooling` | `system` | Connection · What works · Gotchas (lives in `execution/tooling/`) |
| 1 | `entity` | `grain`, `primary_key` | Definition · Identifiers across sources · Edge cases |
| 2 | `query` | `warehouse_object`, and once it's certified `certified_by`, `certified_on` and `certified_sha` (below) | What it returns · SQL · Validation |
| 3 | `metric` | `unit`, `grain` | Definition · Formula · Caveats · History |
| 4 | `model` | `kind` | Relationships · Assumptions · Sensitivities |
| 4 | `framework` | none | What it is · When to use it · How we apply it · Pitfalls |
| 5 | `analysis` | `question`, `confidence` | Question · Method · Findings · Conclusion · What this changes |
| 6 | `decision` | `decided_on`, `review_on`, `outcome` | Decision · Rationale · Expected outcome · Alternatives considered |

Blank artifacts for every type are in `templates/blanks/`.

Use `[[id]]` in body text to link anywhere. These are Obsidian-compatible wiki links, so the reference doubles as a browsable graph. Every link needs an edge behind it (below).

## The graph standard

The reference is a graph: **every Markdown file under `analytics-reference/` and `execution/` is a node**, and every relation between nodes is a **typed edge** written in frontmatter. Nothing enters the knowledge base as a plain file or a bare link, and `kb.py check` enforces it.

```mermaid
flowchart LR
  M[metric.arr] -- computed_by --> Q[query.fct-arr-daily]
  Q -- reads --> S[source.stripe]
  M -- cites --> S
  M -- uses --> E[entity.subscription]
  A[analysis.2026-07-usage-alerts-review] -- reviews --> D[decision.2026-04-usage-alerts]
```

What ARR's file looks like:

```yaml
---
id: metric.arr
type: metric
title: Annual Recurring Revenue (ARR)
owner: finance
status: reviewed
updated: 2026-10-19
unit: usd
grain: daily snapshot, company
computed_by: [query.fct-arr-daily]
uses: [entity.subscription, entity.customer]
cites: [source.stripe, source.salesforce]
---
```

### The node rule

- A node needs `id`, `type`, `title`, `owner`, `status` and `updated`, plus the extra fields of its type.
- **Exempt:** a folder's `README.md` guide, and files beside a skill's `SKILL.md` (`scripts/`, `references/`, `assets/` in the Agent Skills format). They belong to that skill.
- **Attachments:** a file that isn't Markdown (SQL, CSV, an image) is not a node. The check warns when no node mentions it.
- **`system/` is never scanned.** It holds prompts, configuration, jobs, reports and state, not knowledge.

### Relations

Eight relations. Six apply only to certain node types, so the check can catch a wrong one; `uses` and `see_also` cover every other pair.

| Relation | Means | From → to |
|---|---|---|
| `computed_by` | the certified query that computes it | metric → query |
| `reads` | the raw data it reads | metric or query → source |
| `derived_from` | built from another of its kind | metric → metric, query → query |
| `cites` | a caveat rests on this source's known issue | metric → source |
| `changes` | what a decision changed | decision → metric, model, register, framework, entity, query or source |
| `reviews` | a look back at a decision | analysis → decision |
| `uses` | any other dependency, at the same or a lower level | any → any |
| `see_also` | related, not a dependency | any → any |

`tables: [schema.table]` lists the warehouse tables a node reads. A query lists every table in its SQL. A metric with no certified query lists the tables it is computed from. A skill's `[[links]]` count as `uses`.

### Required edges

| Type | Needs at least one of |
|---|---|
| `metric` | `computed_by` or `tables` |
| `query` | `reads` or `tables`, and every table its SQL reads in `tables` |
| `entity`, `analysis`, `model` | `uses` |
| `decision` | `changes` or `uses` |

### Adding knowledge

Everyone, human or agent, adds knowledge through the [`process-documentation`](../examples/lumen/execution/skills/process-documentation/SKILL.md) skill: search the index, prefer an existing node, write the node with typed edges, run `kb.py check` to zero errors, open a draft pull request.

### Upgrading a knowledge base that uses `depends_on`

`depends_on` and `implementation` still work for one release, with a `depends_on` warning on each file. `python3 tools/kb.py migrate <kb_root>` rewrites them by the node types they join (a metric's `implementation` becomes `computed_by`, or `tables` when it names a table) and lists the `[[links]]` it can't type for a person to type. Plain Markdown files under the two folders are errors from the first run. A body link with no edge is a warning while any file in the base still holds `depends_on` or `implementation`, and an error once none does.

## Certification

Certification is a stamp of validation, and it's optional. A metric is governed once its owner has reviewed the definition. Some metrics also point at a **certified query** in `computed_by`; the rest list the `tables` they're computed from. In Lumen, ARR and NRR have the stamp, and DAU, D7 retention, logo churn, cohort retention and trial-to-paid don't. It's most useful for the numbers that go to leadership and the board.

When a metric has a certified query, use it instead of writing new SQL. Certifying a query means a named owner has reconciled it against an independent source (for example, ARR against the billing system's MRR report) and recorded the reconciliation under **Validation**. When you certify, record the SQL's fingerprint: `python3 tools/kb.py sql-hash <file>` prints it, and it goes in `certified_sha`. From then on the checker warns if the SQL changes at all, whether or not anyone bumped `updated`, until someone re-certifies it. It also warns when `updated` is later than `certified_on`, and when a query has no `certified_sha` yet.

An agent can draft a query: `status: draft`, with the three `certified_*` fields left empty. The owner fills them in and sets `reviewed` when they certify it. If a metric's `computed_by` points at a draft, the checker warns.

## What the checker enforces

`python3 tools/kb.py check <kb_root>`

Run it before you open a pull request; the `process-documentation` skill does. It isn't set up to block pull requests. The daily schema-integrity check runs the same rules and turns every error, and the warnings marked † below, into a finding with a code, so a problem that gets merged is reported the next morning.

- **Errors:**
  - `not_a_node`: a Markdown file without frontmatter, or frontmatter that doesn't parse.
  - `missing_field`: a required field absent, an unknown type, a bad status, a duplicate id.
  - `unknown_verb`: a frontmatter key that holds node ids but isn't one of the relations.
  - `bad_target`: a relation on a node type, or to a target type, it isn't allowed for.
  - `broken_edge`: an edge or `[[link]]` to a node that doesn't exist (including inside skills).
  - `missing_edge`: a required edge absent.
  - `level`: a dependency pointing up a level.
  - `undeclared_link`: a `[[link]]` in the text with no edge in either file (a warning while any file still holds `depends_on` or `implementation`).
  - `sql_edge_missing`: a table in a query's SQL that its `tables` list lacks.
- **Warnings:** `depends_on` (the deprecated keys, for one release), `deprecated_target`†, `unlinked_mention` (another node's title, over five characters, named in the text with no edge), `unlinked_attachment`†, `owner`† (unowned artifacts), `stale_draft`† (drafts older than 30 days), `certification`† (SQL changed since certification, or a metric computed by a draft query), `review_overdue`† (decisions past their review date), `review_missing`† (a decision with an outcome and no review analysis), `orphan` (nodes nothing links to).

Next: [04 — Execution](04-execution.md)
