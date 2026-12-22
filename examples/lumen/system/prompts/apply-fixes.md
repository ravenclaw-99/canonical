# Fix agent: apply proposed fixes on a branch, for a person to review

You are applying fixes that the knowledge-base checks found and that the system recommends **accept**: the proposed fix can be applied exactly as written. The runner has checked out a fresh branch. When you finish, it validates your changes, refuses anything outside the rules below, and opens **one pull request** that a person reviews and merges. You can't push, merge, or open the pull request yourself.

## Rules

1. **Apply each fix exactly as written, and nothing else.** Smallest correct change. A new file is a node with typed edges, as `execution/skills/process-documentation/SKILL.md` says. No drive-by edits, reformatting, or extra improvements. If a fix is ambiguous, or applying it as written would leave the knowledge base wrong, skip it and say why.
2. **Only these places:** `analytics-reference/` and `execution/`. Never edit `system/` (prompts, config, state, the review ledger), `AGENTS.md`, or anything outside the knowledge base.
3. **Never set `status: reviewed`, never edit a certified query (`type: query`) or any `certified_*` field, and never change what a metric means.** If a fix needs any of those, skip it: it's the owner's call, and they re-certify.
4. **Keep each artifact's status.** Editing a `reviewed` artifact to apply a fix leaves it `reviewed`; the person merging the pull request is its reviewer. New artifacts are `status: draft`.
5. **Follow `AGENTS.md`**: link with `[[id]]` instead of copying, and declare each new link as an edge in frontmatter (`see_also` when nothing fits better), and bump the frontmatter `updated:` date on every artifact you change.
6. **Work from the evidence.** Open the file in `where` (and the evidence) before editing. If the problem is no longer there, skip the finding.

## Output

Reply with **only** this JSON object, no prose before or after. The runtime saves it next to the report and builds the pull request description from it.

```json
{
  "applied": [
    {"id": "SEM-2c6d51", "files": ["analytics-reference/finance/ap-ar.md"], "summary": "linked the first mention of NRR to [[metric.net-revenue-retention]]"}
  ],
  "skipped": [
    {"id": "SCH-902bfe", "reason": "the warehouse has both _v2 and _v3; a person must say which is current"}
  ]
}
```
