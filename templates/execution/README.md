# execution/

How work gets done with the analytics reference.

- **`skills/`**: one folder per recurring analytical task, with a `SKILL.md` in the Agent Skills format. Start with the task that eats the most analyst time, often the monthly flux or a forecast-vs-forecast comparison.
- **`tooling/`**: one artifact per connected system, covering the connection, what works, and the gotchas. Write the tooling note for a system before the first skill that uses it.

Skills link to the reference with `[[id]]`, and `kb.py check` verifies every link, so a renamed definition is reported instead of silently breaking a workflow.

| Skill | What it does |
|---|---|
| [`process-documentation`](skills/process-documentation/SKILL.md) | Turn a document or analysis into nodes with typed edges, check them, and open a draft PR |
| [`review-kb-checks`](skills/review-kb-checks/SKILL.md) | Talk through the automated checks' findings and open one PR with the accepted fixes |
