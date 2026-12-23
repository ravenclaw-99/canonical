# 06 — Runtime: how the checks actually run

[05 — System](05-system.md) describes *what* the five checks look for. This page describes the machinery that runs them, tells people what they found, gets a human (and eventually an agent) to act on each finding, and learns from those decisions.

The runtime is **vendor-neutral**. Every layer is a small interface, and each one lists real tools that fit it. A reference implementation ships in this repo (`tools/runtime/`, `system/jobs/pipeline.sh`, `.github/workflows/kb-checks.yml`) and runs end to end on the example with no accounts and no API keys. A stand-in agent (`system/fixtures/fake-agent.sh`) prints canned replies, so even the LLM half can be exercised without a model.

> **One worked stack.** The author's own setup is GitHub Actions (scheduler and sandbox), Supabase/Postgres (warehouse), Vercel (hosting for anything web-facing), and a mix of open-source and frontier LLMs behind one agent command. It's named below as one example per layer, not a requirement.

## The pipeline

```mermaid
flowchart LR
    S[Scheduler] -->|on cadence| B[Sandbox]
    subgraph B[Sandbox: one fresh machine per run]
        direction TB
        K[Knowledge base<br/>checked out from Git] --> A
        A[Check: deterministic code<br/>+ agent with check prompt] <-->|read-only| M[MCP connections<br/>warehouse · GitHub · Slack · Drive]
        A --> RA[Reviewer agent<br/>second opinion]
        RA -.->|optional| F[Fix agent<br/>applies accept-recommended fixes]
    end
    B --> R[Report<br/>findings + codes + recommendations]
    F -.-> PR[Pull request from the run<br/>a person reviews and merges]
    R --> D[Slack summary<br/>notice board for everyone]
    PR -.-> D
    D -.->|owner picks it up later| H[review-kb-checks skill<br/>in the owner's own LLM tool]
    H -->|accept / refine| P[One PR: fixes + ledger]
    H -->|reject| P
    P --> L[Review ledger]
    L -->|learn| C[Calibration + lessons<br/>feed the next run]
    L -.->|track record| AU[Autonomy level<br/>per finding kind]
    C --> A
```

## The layers

| # | Layer | Interface | Real-world options | In this repo |
|---|---|---|---|---|
| 1 | **Scheduler** | Start `pipeline.sh <check>` on a cadence | **GitHub Actions `schedule`**, Airflow / Dagster, Google Cloud Scheduler, AWS EventBridge, cron, a managed agent platform's scheduled runs | `.github/workflows/kb-checks.yml` |
| 2 | **Sandbox** | A fresh machine per run with the repo checked out and read-only credentials | **GitHub-hosted runner**, a Docker container, Modal, E2B, Fly Machines, a short-lived VM | the Actions runner |
| 3 | **Agent** | Any command that takes a prompt as its last argument and prints a reply (`AGENT_CMD`; `FIX_AGENT_CMD` for the optional fix agent) | Frontier: **Claude Code** (`claude -p`), OpenAI Codex CLI (`codex exec`), Gemini CLI. Open-source: Llama, Qwen, or DeepSeek models via `llm`, Ollama, or vLLM behind an OpenAI-compatible endpoint | `system/jobs/run.sh`, `pipeline.sh` |
| 4 | **MCP connections** | Read-only access to the systems a check needs | Warehouse: **Supabase / Postgres MCP**, Snowflake, BigQuery, Redshift. GitHub MCP, Slack MCP, Google Drive MCP | scopes in `system/config.json` |
| 5 | **Report** | `system/reports/<check>.json` + `.md`, one shape for every check | n/a (plain files) | `tools/checks/common.py` |
| 6 | **Delivery** | Render one summary per check, send it somewhere | **Slack incoming webhook**; add-ons: Microsoft Teams, Discord, email, a GitHub issue | `tools/runtime/delivery.py` |
| 7 | **Review** | A conversation in which the owner decides on each finding, optionally starting from a pull request the run opened | The **`review-kb-checks` skill** in any LLM harness: Claude Code, Cursor, Codex, ChatGPT or Claude with repo access, an open-source agent | `execution/skills/review-kb-checks/` |
| 8 | **Ledger + learning** | Append-only decisions; agreement, autonomy, calibration computed from them | plain JSONL in Git (could be mirrored to a warehouse table, e.g. Supabase) | `tools/runtime/ledger.py`, `autonomy.py` |

Each layer can be swapped without touching the others. Moving from GitHub Actions to Airflow changes layer 1 only. Switching from a frontier model to an open-source one changes one variable.

### 1. Scheduler
Decides **when**, nothing else. Schema integrity runs daily. The rest run weekly (see `system/schedule.md`). It calls `system/jobs/pipeline.sh <check>`.

### 2. Sandbox
Each run gets a **fresh, isolated machine** that is thrown away afterwards. Nothing carries over between runs except what's committed to the repo (`system/state/`, and reports if you choose to commit them). One exception: `system/state/last-run.json`, which records what the checks have already read. The reference workflow keeps it in the Actions cache, because a dry run commits nothing. On another scheduler, keep that file somewhere between runs.
- It checks out the knowledge-base repo.
- It receives **only the credentials this check needs**, all read-only.
- By default it writes only to `system/reports/`, and the reports are attached to the run as an artifact.
- **Optionally, it opens a pull request** (`CANONICAL_PROPOSE=true`; see [Pull requests from the run](#pull-requests-from-the-run)). The only write credential is a GitHub token that pushes a `kb-checks/…` branch and opens the PR. No agent ever sees it, and nothing merges without a person.

### 3. Agent
Inside the sandbox, an LLM agent runs the check. The prompt is `system/prompts/_shared-rules.md` + `system/prompts/<check>.md`.
- For checks 1–3, the **deterministic code** in `tools/checks/` runs first: cheap, exact, repeatable. The LLM is used only for judgment: do these two definitions *mean* the same thing? Could an agent find this quickly?
- For checks 4–5, the agent *is* the check.
- The agent **prints** its findings as one JSON object and writes nothing. `cli.py ingest-findings` validates the reply (a finding without evidence is dropped), merges it with the deterministic findings, adds reference codes, and applies past decisions and calibration. So the agent can run with read-only tools, such as `claude -p --allowedTools=Read,Grep,Glob` plus its MCP servers.
- `AGENT_CMD` is the only coupling. Leave it unset and the deterministic passes still run.
- With Claude Code, keep the `=` in `--allowedTools=…`. With a space instead, it reads the prompt as one more tool name and fails.
- **If an agent fails, you find out.** The summary says which part failed, the other checks still run, and the scheduled run ends red.

### 4. MCP connections
Everything is read-only.

| Check | Warehouse | GitHub | Slack | Drive | Other |
|---|---|---|---|---|---|
| 1. Schema integrity | ✓ `information_schema` | ✓ the knowledge base | | | |
| 2. Semantic integrity | (optional: run certified SQL) | ✓ the knowledge base | | | |
| 3. Cohesion & redundancy | | ✓ the knowledge base | | | |
| 4. Proactive enrichment | | ✓ merged PRs in configured repos | ✓ configured channels | ✓ configured folders | |
| 5. Analytical gaps | ✓ query history | ✓ the knowledge base | ✓ configured channels | ✓ analysis folders | agent session logs |

For schema integrity, the sandbox **actually queries the warehouse** (one `information_schema` query, in `system/config.json`) instead of trusting the documentation. `system/jobs/catalog.sh` does that: with the secret `WAREHOUSE_URL` it queries Postgres or Supabase, and with the variable `CATALOG_CMD` it runs any command that prints the catalog as JSON. Without either, it uses the example's simulated catalog if there is one. Otherwise the check reports `no_catalog` and still checks the knowledge base itself.

#### MCP servers in the scheduled run

Checks 4–5 read GitHub, Slack and Drive through MCP servers. On your laptop your agent already has them; a fresh runner has none, so give it a config file. For Claude Code, commit `system/mcp.json`, with the names of environment variables instead of tokens:

```json
{
  "mcpServers": {
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp/readonly",
      "headers": { "Authorization": "Bearer ${MCP_GITHUB_TOKEN}" }
    }
  }
}
```

Then point `AGENT_CMD` at it and allow each server by name:

```
claude -p --mcp-config=system/mcp.json --allowedTools=Read,Grep,Glob,mcp__github
```

1. Add a secret called `MCP_GITHUB_TOKEN`: a fine-grained token with read-only access to the repositories in `system/config.json` → `enrichment.github_repos`. The workflow already passes it on. Don't name it `GITHUB_TOKEN` or `GH_TOKEN`: `agent_run` removes those from every agent.
2. Add your Slack, Drive and warehouse servers to the same file, using their vendors' instructions. Give each a read-only token, add its secret to the workflow's `env:` block, and add `mcp__<name>` to `--allowedTools`.
3. A server you don't list in `--allowedTools` is refused, and the agent can only report what it could read. Start one check by hand (`workflow_dispatch`) and read its log before you trust the schedule.

Other agent CLIs have their own config file for MCP servers; the rest is the same.

### 5. Report
Every check produces the same structure. Each finding has:

| Field | Meaning |
|---|---|
| `id` | A **reference code** such as `SCH-3eb1e7`. It's stable: the same problem in the same place gets the same code on every run, so last week's decision still applies |
| `severity` | high · medium · low |
| `message` | What's wrong, in one sentence |
| `evidence` | Quotes, file locations, links |
| `proposed_fix` | The specific change |
| `recommended_action` | **accept** · **reject** · **refine**: what the system thinks the reviewer should do |
| `confidence` | high · medium · low: how sure it is about that recommendation |
| `basis` | Where the recommendation came from: the built-in default, the check itself, or **calibrated** from past human decisions |
| `status` | open · accepted · refined. Findings a reviewer rejected are moved to `suppressed` and don't come back |
| `origin` | `code` (the deterministic pass) or `agent` (the LLM pass) |
| `details` | Check-specific extras, such as an analytical gap's importance score, drafted stub, and outreach message |

### 6. Delivery: Slack is the notice board
When a run finishes, **one summary message per check** is posted where everyone can see it:

```
*Knowledge-base check · Schema integrity* · 2026-11-22
🔴 2 high · 🟠 3 medium · ⚪ 1 low   (6 awaiting review)
• `SCH-3eb1e7` 🔴 Documented column `analytics.fct_signup_funnel.trial_started_at` no longer exists → *accept* (medium)
• `SCH-902bfe` 🔴 `analytics.fct_nrr_monthly` is referenced in the knowledge base but no longer exists → *refine* (high)
• `SCH-36a9e9` 🟠 `analytics-reference/metrics/cac-payback.md`: no owner (owner: unowned) → *refine* (high)
• `SCH-04c433` 🟠 Key table column `analytics.fct_arr_daily.plan_tier` … isn't documented anywhere → *refine* (high)
Full report: system/reports/schema-integrity.md
To act on a finding, run the `review-kb-checks` skill in your LLM tool and give it the code (or say "all open").
```

When the run opened a pull request, the summary also says `Proposed fixes: <link> (a person reviews and merges it)`.

Slack is for **awareness**, not for deciding. Nobody clicks buttons in Slack. The codes are how people point at a finding later.

**Safety:** a message is posted only when the command runs with `--send` **and** `CANONICAL_SLACK_WEBHOOK_URL` is set. Otherwise it is printed. A webhook belongs to one Slack channel, so you choose the channel when you create the webhook. The reference workflow stays a dry run until you set the repo variable `CANONICAL_SEND=true`.

### 7. Review: a conversation, then a pull request
When the knowledge-base owner is ready, they open **their own LLM tool** and run the **`review-kb-checks` skill** (`execution/skills/review-kb-checks/SKILL.md`), giving it a code from Slack or "all open". The skill:

1. lists what's waiting, and applies anything already auto-accepted (Level 2) after one confirmation
2. takes **one finding at a time**: explains it in plain language, shows the evidence, gives both opinions (the check's and the reviewer agent's), and answers questions
3. lets the owner **accept**, **refine** ("it's `_v3`, not `_v2`"; the agent revises the fix and asks again), or **reject / ignore** (with a one-line reason, so the check learns)
4. records each decision in the ledger as it's made
5. applies the accepted fixes on a branch, runs `tools/kb.py check`, and opens **one pull request** containing the fixes *and* the ledger update, so decisions and changes merge together

| Action | What happens |
|---|---|
| **Accept** | The fix goes into the review PR |
| **Refine** | The owner says what's wrong with the proposal. The agent revises it, and the owner accepts or rejects the revision |
| **Reject** | Closed with a reason. The finding stays hidden on later runs, and the reason goes into the lessons every check reads |

Under the hood the skill calls `tools/runtime/cli.py` (`findings`, `show`, `record`, `learn`, `stats`), so the same flow works from a terminal.

### Pull requests from the run

Instead of waiting for the owner to start a review, a scheduled run can open the pull request itself. It's off by default. Turn it on with the repo variable `CANONICAL_PROPOSE=true`, a `FIX_AGENT_CMD` that may edit files (for example `claude -p --allowedTools=Read,Grep,Glob,Edit,Write`), and a `CANONICAL_PR_TOKEN` secret (or the workflow's own token).

`system/jobs/propose.sh` then:

1. gives a **fix agent** (`system/prompts/apply-fixes.md`) only the open findings the system recommends **accept**, minus every kind that never graduates. Refine-recommended findings, definition changes, certifications and gaps aren't sent; they're listed in the PR for a person.
2. refuses the fixes if they add any `tools/kb.py check` error, then runs `cli.py proposal-check`, which refuses the whole change set if it sets `status: reviewed`, edits a certified query, or touches anything outside `analytics-reference/`, `execution/`, `system/reports/`, the index, and the checks' watermark.
3. pushes a `kb-checks/<check>-<date>` branch and opens **one PR per check**. Its description lists every code: what was applied, and what needs the owner's input. If last run's PR for that check is still open, it links that one instead of opening another.

The owner reviews the PR with the same `review-kb-checks` skill. Accept keeps a change, reject reverts it with a reason, and refine edits it. The skill records each decision in the ledger on that branch, so the decisions merge with the fixes, and the owner merges. Applying a fix to a branch isn't accepting it: agreement and autonomy still count only people's decisions.

The agent never sees the token: `agent_run` removes it from every agent's environment, the checkout doesn't keep credentials, and only `propose.sh` pushes. Protect the default branch so that pull requests need a review.

### 8. The review ledger
`system/state/review-ledger.jsonl`, one line per decision:

```json
{"ts": "2026-11-23T09:14:00Z", "ref": "SCH-902bfe", "check": "schema-integrity", "kind": "missing_table",
 "where": "analytics.fct_nrr_monthly", "severity": "high", "recommended_action": "refine", "confidence": "high",
 "reviewer_agent_action": "refine", "human_action": "refine", "decided_by": "maya.chen", "source": "human",
 "reason": "", "refinement": "It's _v2. Finance re-certifies the NRR query on _v2 before the metric moves.",
 "pr": "kb-review/2026-11-23", "minutes": 6}
```

It's append-only. **Agreement** counts only the *first* human decision on each finding, because that's the moment a person judged the system's original recommendation. A later accept after a refine is history, not a second vote.

```bash
python3 tools/runtime/cli.py stats examples/lumen
```
```
CHECK / KIND                                   VOTES  AGREE  ACC REJ REF  LVL  NOTE
cohesion-redundancy/near_duplicate                14    29%    4   0  10    0  needs 6 more decisions
schema-integrity/undocumented_column              22    91%    0   2  20    1  humans agree, but its fixes need a person to supply something (refine), so it can't auto-accept
semantic-integrity/competing_definition           12   100%    0   0  12    1  never graduates (changes a definition or certification, or needs the team's say)
semantic-integrity/unlinked_mention               24    96%   23   1   0    1  READY to take off the training wheels: add it to autonomy.auto_accept to auto-accept
```

An excerpt. The example ships with eight weeks of **simulated** decisions by three fictional reviewers, every line marked `"simulated": true`, so these commands have something to show. `system/fixtures/simulate_ledger.py` generates them; delete the ledger to start fresh.

## The learning loop

Every review makes the next run better, in three ways:

1. **Rejected findings stay rejected.** A finding whose latest decision is *reject* is moved to `suppressed` on every later run, so the check stops repeating itself. Record a new decision to bring it back.
2. **Lessons.** `cli.py learn` writes `system/state/review-lessons.md`: what reviewers said when they rejected or refined, grouped by kind. Every check prompt and the reviewer agent read it before reporting (`_shared-rules.md`, rule 9).
3. **Calibration.** When humans clearly and repeatedly choose a different action than the built-in default for a kind (at least 60% of at least 10 reviews), `learn` writes `system/state/calibration.json`, and the next run recommends what people actually do. In the example, reviewers keep *refining* near-duplicate merges ("keep the caveat in the finance register"), so `near_duplicate` now recommends **refine**. Its `basis` says why.

## The autonomy ladder

For each **finding kind** (for example `semantic-integrity / unlinked_mention`), the ledger measures how often the system's recommendation matched what the human did.

| Level | Who reviews | How it's reached |
|---|---|---|
| **0. Human in the loop** | A person reviews every finding | Starting point for every check |
| **1. Agent pre-review** | A **reviewer agent** (`system/prompts/reviewer.md`: separate prompt, separate context, and it doesn't see the check's recommendation) independently says accept, reject, or refine. The person sees both opinions and decides | List the check in `autonomy.reviewer_agent` in `system/config.json` |
| **2. Auto-accept: taking off the training wheels** | For that kind, findings that pass every gate below are accepted without asking. The skill applies them after one confirmation, and people spot-check | The kind is **eligible** (≥ 90% agreement over ≥ 20 reviews, counting the last 50) **and** the owner switches it on in `autonomy.auto_accept` |
| **3. Self-maintaining** | The check runs itself. People see only escalations | Every kind in the check that can graduate is at Level 2 |

**Eligible isn't on.** The system tells you when a kind has earned it. You decide when you're comfortable. If agreement later drops below the bar (the business changed in a way the check doesn't understand), the kind **drops back automatically**, even if it was switched on.

A single finding is auto-accepted only when **all** of these hold:
- its kind is at Level 2
- the check recommends **accept** with **high** confidence
- the reviewer agent independently also says **accept**
- its fix doesn't touch a definition or a certification

**Some kinds never graduate**, whatever their record: anything that changes what a metric means (`competing_definition`, `conflicting_usage`, `definition_change`, …), certifies a query, or needs the team's say (`concept_gap`, `skill_gap`). Neither does anything high severity with low confidence. A kind whose fixes usually need a person to supply something (*refine*, such as writing a column description) can be trusted but not automated. Those always go to a person.

The thresholds are suggestions, all in `system/config.json → autonomy`.

## Running it locally

Works in bash and zsh:

```bash
cd examples/lumen
canonical() { python3 ../../tools/runtime/cli.py "$@"; }

CATALOG=system/fixtures/catalog.json system/jobs/pipeline.sh schema-integrity   # check → reviewer → summary (dry run)
system/jobs/pipeline.sh semantic-integrity
canonical findings .                        # what's waiting, with codes
canonical show . SCH-902bfe                 # one finding, both opinions, history
canonical record . SCH-902bfe refine --by maya.chen --refinement "It's _v2, and finance re-certifies the query first"
canonical learn .                           # update calibration + lessons
canonical stats .                           # agreement per check and kind
canonical autonomy .                        # levels, and what would auto-accept now

# The agent half, without an LLM: a stand-in agent prints a canned reply
AGENT_CMD=system/fixtures/fake-agent.sh FAKE_AGENT_REPLY=system/fixtures/agent-replies/analytical-gaps.json \
  system/jobs/run.sh analytical-gaps
```

Set `AGENT_CMD="claude -p --allowedTools=Read,Grep,Glob"` (or any other agent command) to run the real agent passes and the reviewer agent. Add `--send` plus `CANONICAL_SLACK_WEBHOOK_URL` to post for real, and `--propose` plus `CANONICAL_GH_TOKEN` to open a pull request.

These commands rewrite the committed reports and `INDEX.md` with today's date, and `record` appends to the ledger. To go back to the example as shipped: `git checkout -- examples/lumen`.

## Mapping to this repo

| Layer | Where |
|---|---|
| Scheduler + sandbox | `.github/workflows/kb-checks.yml` (dry run by default) · cadences in `system/schedule.md` |
| Job entry points | `system/jobs/run.sh <check>` (one check) · `system/jobs/pipeline.sh <check>` (check → reviewer → optional PR → delivery) · `system/jobs/propose.sh <check>` (the PR) · `system/jobs/catalog.sh` (the warehouse catalog) |
| Check prompts | `system/prompts/` |
| Deterministic passes | `tools/checks/` |
| Report format | `tools/checks/common.py` (`Finding`) |
| Connections and scopes | `system/config.json` |
| Delivery | `tools/runtime/delivery.py` |
| Review skill | `execution/skills/review-kb-checks/SKILL.md` |
| Check agents (checks 2–5) | `system/prompts/<check>.md` · `cli.py check-prompt` / `check-prompts` / `ingest-findings` |
| Reviewer agent (Level 1) | `system/prompts/reviewer.md` · `cli.py reviewer-prompt` / `ingest-review` |
| Fix agent and the run's PR | `system/prompts/apply-fixes.md` · `cli.py fix-prompt` / `ingest-fixes` / `proposal-check` / `pr-body` |
| Ledger, learning, autonomy | `system/state/review-ledger.jsonl` · `tools/runtime/ledger.py`, `autonomy.py` · `cli.py` |

**Not built yet:** the jobs run the five checks, not your skills. Checks 4–5 haven't been run against live GitHub, Slack, and Drive; their sample reports come from canned replies. Auto-accepted (Level 2) fixes are still applied by the review skill after one confirmation, not merged by the run. Delivery adapters beyond Slack (Teams, email, GitHub issue) are one function each, but none are written.

Next: [07 — Adoption](07-adoption.md)
