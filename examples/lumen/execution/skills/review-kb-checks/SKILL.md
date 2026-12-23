---
name: review-kb-checks
description: Walk the knowledge-base owner through the latest automated-check findings one at a time (explain, discuss, accept, refine, or reject), record every decision in the review ledger, and land the accepted fixes in one pull request, either a new one or the one a scheduled run already opened. Use when someone says "review the KB checks", pastes a finding code like SCH-3eb1e7 from the Slack summary, links a kb-checks pull request, or asks what the checks found.
---

# Review knowledge-base check findings

The scheduled checks post a summary to Slack with a code for each finding. This skill is how the owner acts on them: a conversation, not a form. You explain each finding in plain language, help the owner decide, record the decision, and turn the accepted fixes into a single pull request.

## Inputs
- **Which findings**: one or more codes (e.g. `SCH-3eb1e7`), a check name, "all open", or a pull request the scheduled run opened (a `kb-checks/<check>-<date>` branch). The default is all open findings, highest severity first.
- **Reviewer name**: who is deciding. Ask once if you don't know.

In the commands below, `canonical` is the Canonical runtime: `python3 <tools>/runtime/cli.py`, run from the knowledge-base root. `<tools>` is where Canonical's `tools/` folder lives: `.canonical/tools` in most knowledge bases, `../../tools` in Canonical's own Lumen example. Write it out in full, or define `canonical() { python3 <tools>/runtime/cli.py "$@"; }` first.

## Steps

1. **Get the latest reports.**
   - **Starting from a run's pull request:** check out its branch (`gh pr checkout <number>`). The reports and the fixes the run already applied are on it. Its description lists which codes were applied and which need input.
   - **Otherwise:** pull the default branch. If the reports are attached to a CI run instead of committed, download them into `system/reports/` (for GitHub Actions: `gh run download --name kb-check-reports`).
2. **List what's waiting.** Run `canonical findings .`. Tell the owner how many findings are open, by severity, and which are auto-accepted.
3. **Auto-accepted findings first.** If any are listed as auto-accepted (Level 2), show them as a short list and ask: "Apply all of these, or pull any out for discussion?" Record each one you apply with `--source auto`. Anything pulled out goes into the normal flow below.
4. **One finding at a time.** For each finding, run `canonical show . <REF>`, then:
   - **Explain it plainly**: what's wrong, where, why it matters, and who could be misled. Open the file in `where` and show the relevant lines. Don't just repeat the message.
   - **Give both opinions**: the system's recommendation and confidence, and the reviewer agent's opinion if there is one. Mention any past decision on the same code.
   - **Discuss.** Answer the owner's questions. Check the warehouse or related artifacts if they ask. Never push them toward an answer.
   - **Decide.** The owner chooses one of:
     - **accept**: the fix is right as written
     - **refine**: the owner says what to change. Revise the fix, show the exact edit, and ask again (accept, refine more, or reject)
     - **reject / ignore**: ask for one sentence on why. The reason is how the check learns, and a rejected finding stays hidden on later runs
5. **Record every decision as it's made**, before moving on:
   - `canonical record . <REF> accept --by <name> --minutes <n> --pr <branch>` (`kb-review/<YYYY-MM-DD>`, or the run's `kb-checks/...` branch)
   - `canonical record . <REF> refine --by <name> --refinement "<what to change>"`, then a second `record` with the final accept or reject
   - `canonical record . <REF> reject --by <name> --reason "<why>"`
6. **Apply the accepted fixes.** On a run's pull request, work on its branch: a change the run already made stays if accepted, is reverted if rejected, and is edited if refined. Otherwise create a branch named `kb-review/<YYYY-MM-DD>`. Follow `AGENTS.md`: smallest correct change, links instead of copies. New artifacts are `status: draft`, and edited ones keep their status, unless the owner explicitly says to mark something reviewed.
7. **Validate.** Run `python3 <tools>/kb.py check .`. It must show 0 errors. Fix anything you broke.
8. **Update what the system learned.** Run `canonical learn .` so the next run uses the new decisions.
9. **One pull request**, after showing the owner the summary and getting a yes. Commit the fixes, `system/state/review-ledger.jsonl`, `calibration.json`, and `review-lessons.md` together, so the decisions and the fixes merge (or get reverted) as one unit. On a run's pull request, push to its branch and add a comment listing every code with its decision. Otherwise open a new PR whose body lists them. A session that only rejected findings still lands the ledger and lessons this way. The owner merges; you don't.
10. **Wrap up.** Run `canonical stats .` and tell the owner the agreement rate for the kinds they just reviewed, and whether any kind is now eligible for auto-accept.

## Rules
- **The owner decides.** You explain and draft. You never accept, reject, or refine on their behalf, except for findings already auto-accepted under Level 2.
- **Definition changes and certifications are the artifact owner's call.** If a fix changes what a metric means or certifies a query and the person reviewing isn't that artifact's `owner`, record it as refine with "needs <owner>", and don't apply it.
- **One finding at a time.** Don't batch normal findings into a single question.
- **Plain language.** The owner may not be technical. Explain table and column names in terms of what they're used for.
- **Ask before anything leaves the machine**: pushing a branch, opening a PR, or posting to Slack.

## Output contract
For each finding reviewed, a ledger line. One pull request (with the owner's OK) containing the accepted fixes and the updated `system/state/` files. Finish with a short summary: decisions by type, the PR link, and the stats from step 10.
