# 05 — System: keeping it alive

## The problem: knowledge bases go stale

Everything in `analytics-reference/` and `execution/` is a snapshot. Connecting an AI to all your systems (the warehouse, GitHub, the Airflow DAGs that build tables, Google Drive) lets it *read* that snapshot. It doesn't keep the snapshot true.

The business keeps moving. Every week, products launch, tables get deprecated, pipelines get re-architected, and people start analyzing data in new ways based on conversations the knowledge base never sees. Within weeks, a knowledge base that was accurate on day one is quietly wrong. An agent working from a stale knowledge base is worse than one with none, because it's confident.

**This is the problem Canonical exists to solve.** The solution is a set of automated checks that run on a schedule. At first they're **human-in-the-loop reviews**: they find problems and propose fixes, and people decide.

## The five checks

| # | Check | Cadence | Kind | Question |
|---|---|---|---|---|
| 1 | Schema integrity | daily | deterministic | Is everything the knowledge base mentions still live, and does it still hold together? |
| 2 | Semantic integrity | weekly | deterministic + agent | Does the knowledge base agree with itself? |
| 3 | Organizational cohesion & redundancy | weekly | deterministic + agent | Is it organized for fast retrieval, with no duplication? |
| 4 | Proactive enrichment | weekly | agent | What changed in the business that the knowledge base is missing? |
| 5 | Analytical gaps | weekly | agent | What are people analyzing that isn't captured yet? |

Checks 1–3 protect what's **already in** the knowledge base. Checks 4–5 bring **new knowledge in**. Together they make it recursive: the knowledge base keeps re-validating itself against reality and growing from the work people actually do.

---

### 1. Schema integrity (daily)

The basic layer. Through the warehouse MCP or CLI, run one `information_schema` query against Snowflake, Redshift, Supabase/Postgres, or whatever you use. Then deterministically verify:

- **Every table mentioned anywhere** in the knowledge base (references, certified queries, `tables` lists) still exists.
- **Every column documented** for a key table still exists.
- **Every column that exists** in a key table is documented somewhere. The key-tables register lists the tables where coverage must be complete ([its format](03-analytics-reference.md#the-key-tables-register)).
- **The graph still holds together.** Everything `kb.py check` finds that needs a person: broken links, plain files, missing owners, queries edited after certification, decisions past their review date, stale drafts. Nothing blocks a pull request, so this is where a problem that got merged shows up, with a code like any other finding.

When a table or column has disappeared, the check suggests the likely rename (`fct_nrr_monthly` → `fct_nrr_monthly_v2`). It runs daily because schema drift breaks things immediately.

`tools/checks/schema_integrity.py`

### 2. Semantic integrity (weekly)

Every governed concept (ARR, DAU, NRR) has **one canonical artifact**, declared in `system/config.json` → `canonical_terms`.

- **Known-claim consistency.** The deterministic pass finds every place a governed term appears. It flags *competing definitions* (text outside the canonical artifact that defines the term) and *unlinked mentions*. Whenever ARR or DAU is added anywhere new, it's checked against the validated definition.
- **Full-scan self-agreement.** The agent pass reads every usage of each term and checks that the *meaning* agrees: same inclusions, grain, events, and time zone. It then scans for contradictions anywhere (close calendar, thresholds, owners) and checks that certified SQL implements its prose definition.

Weekly is enough. Definitions don't change daily, and this pass reads the whole knowledge base.

`tools/checks/semantic_integrity.py` + `prompts/semantic-integrity.md`

### 3. Organizational cohesion & redundancy (weekly)

- **Cohesion.** Is everything stored where an agent will look for it? The deterministic pass checks folder conventions, oversized artifacts, and dead ends. The agent pass runs a **findability test**: it writes 15 realistic questions, answers each one starting from `AGENTS.md`, counts the files it had to open, and proposes the links or moves that would shorten the path.
- **Redundancy.** Is anything stored twice? The deterministic pass finds near-verbatim duplicates across files. The agent pass finds paraphrased duplicates, merge candidates, and skills that restate definitions. Every proposal says where the knowledge should live and how to replace the copies with links. This keeps the knowledge base from growing without limit.

`tools/checks/cohesion.py` + `prompts/cohesion-redundancy.md`

### 4. Proactive enrichment (weekly)

How knowledge gets *added* efficiently. Since the last run, the agent scans:

- **every PR merged to production** in the configured repos: DAGs, dbt models, migrations, tracking plans, feature flags. This catches launches and data-architecture changes.
- **Slack** conversations in configured channels: definitions agreed, decisions made.
- **key decks and running documents** in configured Drive folders.

For each signal, it checks whether the knowledge base already reflects it. If not, it proposes the smallest correct change, with the evidence link, grouped by the owner who should review it.

`prompts/proactive-enrichment.md`

### 5. Analytical gaps (weekly)

Looks at the analysis people are actually doing: questions in analytics channels, questions agents couldn't answer from governed definitions, recurring ad-hoc queries in warehouse history, new analysis docs. It asks: *is this documented anywhere?*

When several people keep working on a concept or task that isn't captured, it scores the gap (frequency, breadth, stakes, inconsistency). Then it drafts a stub metric or skill and a short message **asking the team** whether to adopt it. The message isn't sent until a person approves.

`prompts/analytical-gaps.md`

### When the knowledge base outgrows one prompt

Checks 2 and 3 read the whole knowledge base. Under about 100k tokens (Lumen is about 25k) that stays the rule. A larger base is not split into chunks: a chunk reads as much as a full read, and a redundant pair split across two chunks is never compared. Instead each run, `tools/runtime/scope.py`:

1. lists the pages changed since the commit recorded in `system/state/last-run.json` (`commits.<check>`, moved forward when the run's findings are ingested; no commit, or one that isn't in the checkout, means a full read);
2. for each changed passage, adds its context: for semantic integrity the typed dependents first (pages whose `uses`, `computed_by`, `reads`, `derived_from` or `cites` edge points at the changed page), then linked pages, then the pages across the whole base that best match the passage (BM25, 10 per passage);
3. writes each group as prompt text of at most 50k tokens, and `run.sh` sends the groups as parallel calls.

The deterministic scans in `tools/checks/` still read the whole base on every run and cost no model tokens. Thresholds live under `scope` in `system/config.json` (`full_read_tokens`, `group_tokens`, `search_matches`). A scoped run skips the findability test and the folder-structure review, which need the whole base.

A scoped run costs much less than a full read, but it can miss a duplicate that is worded very differently. The full read is the only complete check, so run one now and then: set `CANONICAL_FULL_READ=true`, or tick *full_read* when you start the workflow by hand.

---

## Human in the loop, then graduate

Every check writes `system/reports/<check>.md` (for people) and `.json` (for machines). Nothing is changed automatically:

1. Each finding gets a stable **reference code** (`SCH-3eb1e7`) and a recommended action. A summary per check goes to Slack, where everyone can see it.
2. When the knowledge-base owner is ready, they run the **`review-kb-checks` skill** in their own LLM tool. They talk each finding through, then **accept** it, **reject** it (with a reason), or **refine** it (say what to change, and the agent re-proposes).
3. Accepted fixes and the decisions go into one pull request, opened once `tools/kb.py check` passes. Optionally, the scheduled run opens that pull request itself, with the fixes it can apply exactly as written, and the owner reviews it the same way. A person always merges.
4. Every decision lands in the **review ledger**. Rejected findings stay hidden, reviewers' reasons become lessons the checks read, and recommendations are recalibrated toward what people actually decide.
5. Once a *kind* of finding has a strong record (≥ 90% agreement over ≥ 20 reviews, for example "link the canonical definition at the first mention"), it's ready to **take off the training wheels**: the owner can switch it to auto-accept. Definition changes and certifications stay human-approved permanently.

[06 — Runtime](06-runtime.md) covers how this works: delivery, the skill, the ledger, and the autonomy ladder.

## Running it

```bash
cd examples/lumen
CATALOG=system/fixtures/catalog.json system/jobs/pipeline.sh schema-integrity   # check → reviewer agent → Slack summary (dry run)
system/jobs/pipeline.sh semantic-integrity
system/jobs/pipeline.sh cohesion-redundancy
AGENT_CMD=system/fixtures/fake-agent.sh FAKE_AGENT_REPLY=system/fixtures/agent-replies/proactive-enrichment.json \
  system/jobs/pipeline.sh proactive-enrichment                       # the agent half, with a canned reply instead of an LLM
AGENT_CMD="claude -p --mcp-config=system/mcp.json --allowedTools=Read,Grep,Glob,mcp__github" \
  system/jobs/pipeline.sh proactive-enrichment                       # for real: your MCP servers (docs/06); any agent CLI works
python3 ../../tools/runtime/cli.py stats .                           # how often people agreed with the recommendations
```

See `examples/lumen/system/schedule.md` for cadences and reviewers, and `.github/workflows/kb-checks.yml` for the scheduled workflow.

Next: [06 — Runtime](06-runtime.md)
