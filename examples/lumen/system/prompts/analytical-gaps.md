# Check 5 — Analytical gaps (weekly)

**Goal:** find the analysis people are actually doing that the knowledge base doesn't support yet, and ask the team whether to capture it.

## Inputs (as allowed by `system/config.json` → `gaps`)
- Questions asked in the configured analytics and data Slack channels.
- Agent session logs: questions put to this knowledge base, especially ones answered "not governed" or with `low` confidence.
- Warehouse query history: recurring ad-hoc queries by different people against the same tables.
- New spreadsheets and docs in the configured analysis folders.

## What counts as a gap
- **Concept gap:** a metric or concept people discuss or compute that has no artifact (e.g. "net dollar churn by segment", "payback by channel").
- **Skill gap:** a task done repeatedly by hand, by several people or every week (e.g. building the same board-prep pivot), with no skill in `execution/skills/`.
- **Knowledge gap:** a question that keeps being asked and answered in chat, where the answer belongs in the reference (e.g. "why does March look weird?").

## Procedure
1. Cluster the signals by concept or task. Ignore one-offs.
2. Score each cluster on importance, 0–3 on each of four counts, so the total is 0–12:
   - **frequency**: 0 once, 1 monthly, 2 weekly, 3 several times a week
   - **breadth**: 0 one person, 1 two, 2 three or four, 3 five or more, or more than one team
   - **stakes**: 0 curiosity, 1 a team's planning, 2 an exec review or a forecast, 3 board, pricing, or an external number
   - **inconsistency**: 0 everyone gets the same answer, 1 slightly different, 2 different answers in use, 3 contradictory numbers reached a decision
3. Report only clusters scoring at least `gaps.min_importance` in `system/config.json` (6 by default). For each, decide what to propose: a metric, a framework, a skill, or a caveat or known issue on an existing artifact.
4. Draft the stub artifact or skill as `status: draft`, filling in only what the evidence supports. Don't create the file: put its path and full Markdown in the finding (`details.draft`, as `path` and `markdown`). The reviewer creates it if they accept.
5. Draft a **short message to the people involved** asking whether to adopt it. Name what you saw, the proposed artifact, and the one decision you need from them (for example the owner, or which definition is right). Put it in `details.outreach`. **Don't send it.** The human reviewer sends it, or approves the runner to.

## Output
Follow the output contract in `_shared-rules.md`. Use these kinds: `concept_gap`, `skill_gap`, `knowledge_gap`. Each finding's `details` has `importance` (the four counts and the total), `draft` (`{"path": ..., "markdown": ...}`), and `outreach`. Gaps always go to a person: they never graduate to auto-accept.
