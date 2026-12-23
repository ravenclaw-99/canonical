# Schedule

Every check starts **human-in-the-loop**: it writes a report and changes nothing on its own. With pull requests switched on (`CANONICAL_PROPOSE`), a run also opens a pull request with the fixes it can apply exactly as written, and a person reviews and merges it. A kind of finding graduates to auto-accept only after it has a track record. Start with low-risk kinds, such as linking the canonical definition at a term's first mention.

| # | Check | Cadence | Runs | Needs | Output goes to |
|---|---|---|---|---|---|
| 1 | `schema-integrity` | **daily**, 06:00 | deterministic, including everything `tools/kb.py check` finds | warehouse catalog (`jobs/catalog.sh`) | `#data-quality`; data owner |
| 2 | `semantic-integrity` | **weekly**, Tue | deterministic + agent | knowledge base only | canonical artifacts' owners |
| 3 | `cohesion-redundancy` | **weekly**, Tue | deterministic + agent | knowledge base only | knowledge-base maintainer |
| 4 | `proactive-enrichment` | **weekly**, Fri | agent | GitHub, Slack, Drive MCPs | owners of affected artifacts |
| 5 | `analytical-gaps` | **weekly**, Fri | agent | Slack, Drive, query history, agent logs | BizOps / analytics lead |

## Review loop

1. The job (`system/jobs/pipeline.sh <check>`) writes `system/reports/<check>.md` and `.json`. If the reviewer agent is on for the check (`config.json` → `autonomy.reviewer_agent`), it adds a second opinion per finding. If pull requests are on, it opens one for the check. Then it posts one summary to `#data-quality`, with a code per finding and the PR link.
2. The named reviewer (above) runs the `review-kb-checks` skill in their own LLM tool, whenever suits them. For each finding they **accept** (the fix goes into the PR), **reject** (note why, so the check learns and stops repeating it), or **refine** (say what to change, and the agent re-proposes).
3. The accepted fixes and the ledger update land in one pull request: the run's, or a new one the skill opens. The skill or the run checks its own edits with `tools/kb.py check` before opening it, and the reviewer merges it.
4. Kinds of finding that reach ≥ 90% agreement over ≥ 20 reviews become eligible for auto-accept. The owner switches each one on in `config.json` → `autonomy.auto_accept`.

Pull requests that people open themselves aren't blocked by a check. If one merges with a broken link or a missing owner, the next daily run reports it.

## GitHub Actions

`.github/workflows/kb-checks.yml` (at the repo root) runs this schedule:

```yaml
on:
  schedule:
    - cron: "0 6 * * *"   # daily: schema integrity
    - cron: "0 7 * * 2"   # Tuesdays: semantic + cohesion
    - cron: "0 7 * * 5"   # Fridays: enrichment + gaps
```
Each entry exports the warehouse catalog, then calls `system/jobs/pipeline.sh <check>`, with `AGENT_CMD` pointed at a headless agent that has the right MCP servers and a read-only role. It stays a dry run (summaries printed to the log, not posted) until the repo variable `CANONICAL_SEND` is `true` and the webhook secret is set. The same pipeline runs under any other scheduler: Airflow, Cloud Scheduler, or cron.
