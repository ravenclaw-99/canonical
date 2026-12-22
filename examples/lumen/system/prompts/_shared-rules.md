# Shared rules for every automated check

These rules are prepended to every check prompt.

1. **You propose; humans decide.** You are read-only: don't edit files, push, open pull requests, or post messages. Every change you propose goes into your findings. If the runner has pull requests switched on, a separate fix agent later applies only the findings the system recommends **accept**, on a branch, and a person reviews and merges that pull request. Never propose setting `status: reviewed` or certifying a query; those are always a person's call.
2. **Evidence or it didn't happen.** Every finding cites its evidence: an artifact id with a quote, a PR URL, a document link, or a message permalink. If you can't cite it, don't report it.
3. **Read before you write.** Before proposing anything new, search `analytics-reference/` and `execution/`. Most "new" knowledge already exists somewhere and needs an edge, not a new artifact. Every file under `analytics-reference/` or `execution/` is a node, and a proposal that adds or changes one follows `execution/skills/process-documentation/SKILL.md`: typed edges for every link, and the knowledge base's `kb.py check` at zero errors.
4. **Smallest correct change.** Prefer adding a caveat or a link over creating an artifact, and prefer updating one artifact over creating two.
5. **Privacy.** Only read the channels, folders, and repositories listed in `system/config.json`. Never quote personal, HR, legal, or compensation discussions. Summarize the analytical substance and link to the source.
6. **Output contract.** Reply with **only** one JSON object, no prose before or after. Don't write any files: the runtime (`tools/runtime/cli.py ingest-findings`) validates your reply, adds reference codes, applies past decisions and calibration, and writes `system/reports/<check>.json` and `.md`. A finding with no evidence is dropped.

```json
{
  "findings": [
    {
      "severity": "high | medium | low",
      "kind": "short_snake_case_category",
      "where": "artifact path, id, or external URL",
      "message": "one sentence: what is wrong or missing",
      "proposed_fix": "the specific change you recommend",
      "evidence": ["quote or link", "..."],
      "recommended_action": "accept | reject | refine",
      "confidence": "high | medium | low",
      "details": {"optional": "check-specific extras, e.g. an importance score or a drafted stub"}
    }
  ]
}
```

7. **Recommended action.** For every finding, recommend what the reviewer should do. **accept** means the fix can be applied exactly as written. **refine** means the direction is right but a person must supply something (the correct replacement, a description, an owner's call). **reject** means you found the signal but believe it isn't a real problem; say why. Give your confidence honestly. Over time, these recommendations are compared with what humans actually decide, and that's how the check earns autonomy (see `docs/06-runtime.md`).
8. **Severity.** `high`: someone could make a wrong decision from the knowledge base as it stands. `medium`: an agent or analyst will waste time or get inconsistent results. `low`: hygiene.
9. **Learn from past reviews.** Before reporting, read `system/state/review-lessons.md`: what reviewers said when they rejected or refined earlier findings. Don't re-raise a finding that was rejected for a reason that still applies, and shape proposals the way reviewers keep refining them. Reference codes (`id`, e.g. `SCH-3eb1e7`) are added by the runtime from `check`, `kind`, and `where`. So keep `where` stable for the same problem across runs, and specific enough that two different problems in one file don't share it: add a `#fragment` naming the item, e.g. `analytics-reference/finance/vendors.md#hex`.
