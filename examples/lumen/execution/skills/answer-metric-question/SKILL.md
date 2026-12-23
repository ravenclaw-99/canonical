---
name: answer-metric-question
description: Answer a question about a business metric ("what's our NRR?", "how many active customers?") using the governed definitions in analytics-reference, and their certified queries where they exist. Use for any quantitative question about Lumen's metrics.
---

# Answer a metric question

1. **Resolve the metric.** Find it in `analytics-reference/metrics/`. If it isn't there, say it isn't governed, offer the closest governed metric, and propose a draft definition. **Never invent a definition.**
2. **Read the whole artifact**, especially **Caveats** and **History**. Then read the caveats on everything it `uses`, `reads`, `cites` or is `derived_from`, including the known issues of its sources (for example [[source.stripe]]).
3. **Use the certified query, if there is one**, named in `computed_by` (for example [[query.fct-arr-daily]]). Run it through [[tooling.warehouse-mcp]]. Don't write fresh SQL for a metric that has one.
   If the metric has no `computed_by`, follow its Formula and filters on the tables in its `tables` list, and show the SQL you ran.
4. **Check for prior work** in `analytics-reference/history/` on the same question.
5. **Answer** in this format:
   - **Number**, with as-of date and grain
   - **Definition used** (artifact id), and the certified query if it has one
   - **Caveats that apply** to this specific answer
   - **Confidence**: low / medium / high, with a reason
