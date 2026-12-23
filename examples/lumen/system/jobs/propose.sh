#!/usr/bin/env bash
# Open one pull request with the fixes a check can make exactly as written. Execute from the KB root.
#
#   system/jobs/propose.sh <check>     prints the PR's URL on stdout; prints nothing if no PR was opened
#
# Called by pipeline.sh --propose. Opt-in: it does nothing unless both of these are set:
#   FIX_AGENT_CMD (or AGENT_CMD)  an agent that may edit files in the checkout, e.g.
#                                 "claude -p --allowedTools=Read,Grep,Glob,Edit,Write"
#   CANONICAL_GH_TOKEN            a token that can push branches and open PRs (contents + pull-requests: write)
#
# What it guarantees:
#   - Only open findings the system recommends ACCEPT go to the fix agent, minus every kind that never
#     graduates (definition changes, certifications, gaps). Everything else is listed in the PR for a person.
#   - The agent never sees the token (agent_run removes it), so it can't push, merge or comment.
#   - `cli.py proposal-check` refuses the change set if it sets status: reviewed, touches a certification
#     field, or changes anything outside analytics-reference/, execution/, system/reports/, the index,
#     and the checks' watermark (system/state/last-run.json, committed so it moves forward when the PR merges).
#   - The fixes may not add a single `tools/kb.py check` error. Errors that were there before don't block them.
#   - At most one open PR per check. If last run's PR is still open, it links that one instead.
#   - It pushes a kb-checks/<check>-<date> branch and opens a PR against the base branch. A person merges.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"

CHECK="${1:?usage: system/jobs/propose.sh <check>}"
FIX_AGENT="${FIX_AGENT_CMD:-${AGENT_CMD:-}}"
BASE="${CANONICAL_BASE_BRANCH:-main}"
KB_PATHS=(analytics-reference execution)
log() { echo "propose ($CHECK): $*" >&2; }
gh_() { GH_TOKEN="$CANONICAL_GH_TOKEN" gh "$@"; }

[[ -n "$FIX_AGENT" ]] || { log "no FIX_AGENT_CMD or AGENT_CMD; not proposing fixes"; exit 0; }
[[ -n "${CANONICAL_GH_TOKEN:-}" ]] || { log "CANONICAL_GH_TOKEN isn't set; not opening a pull request"; exit 0; }

existing="$(gh_ pr list --state open --base "$BASE" --json url,headRefName \
  --jq "map(select(.headRefName | startswith(\"kb-checks/$CHECK-\"))) | .[0].url // \"\"")"
if [[ -n "$existing" ]]; then
  log "last run's pull request is still open ($existing); not opening another"
  echo "$existing"
  exit 0
fi

if [[ -n "$(git status --porcelain -- "${KB_PATHS[@]}")" ]]; then
  log "the knowledge base has uncommitted changes before the fix agent ran; refusing to mix them in"
  exit 1
fi

prompt="$("${CLI[@]}" fix-prompt . "$CHECK")"
if [[ -z "$prompt" ]]; then
  log "no open findings that can be fixed exactly as written; no pull request"
  exit 0
fi

undo() {  # put the knowledge base back the way it was; only the agent's edits are there (checked above)
  git restore --source=HEAD --worktree -- "${KB_PATHS[@]}"
  git clean -fdq -- "${KB_PATHS[@]}"
}

kb_errors() { { python3 "$TOOLS/kb.py" check . || true; } | grep '^error' | sort || true; }
before="$(kb_errors)"

agent_run "$FIX_AGENT" "$prompt" | "${CLI[@]}" ingest-fixes . "$CHECK" >&2 || { log "fix agent failed"; undo; exit 1; }
if [[ -z "$(git status --porcelain -- "${KB_PATHS[@]}")" ]]; then
  log "the fix agent changed nothing; no pull request"
  exit 0
fi
new_errors="$(comm -13 <(printf '%s\n' "$before") <(kb_errors))"
if [[ -n "$new_errors" ]]; then
  log "the fixes add tools/kb.py check errors; discarding them:"
  echo "$new_errors" >&2
  undo
  exit 1
fi
python3 "$TOOLS/kb.py" index . >/dev/null || log "couldn't refresh the index; leaving it as it was"
"${CLI[@]}" proposal-check . >&2 || { log "discarding the fixes"; undo; exit 1; }

branch="kb-checks/$CHECK-$(date -u +%Y-%m-%d)"
start="$(git rev-parse HEAD)"
git switch -q -c "$branch"
ADD=("${KB_PATHS[@]}" system/reports/"$CHECK".*)
for f in INDEX.md index.json system/state/last-run.json; do [[ -f "$f" ]] && ADD+=("$f"); done
git add -- "${ADD[@]}"
git -c user.name="${CANONICAL_GIT_NAME:-github-actions[bot]}" \
    -c user.email="${CANONICAL_GIT_EMAIL:-41898282+github-actions[bot]@users.noreply.github.com}" \
    commit -q -m "kb-checks: $CHECK fixes for review"
# The token goes to git through a one-off credential helper that reads it from the environment.
git -c credential.helper= \
    -c 'credential.helper=!f() { echo username=x-access-token; echo "password=$CANONICAL_GH_TOKEN"; }; f' \
    push -q origin "HEAD:refs/heads/$branch" >&2

body="$(mktemp)"
"${CLI[@]}" pr-body . "$CHECK" >"$body"
url="$(gh_ pr create --base "$BASE" --head "$branch" --body-file "$body" \
  --title "KB checks: $CHECK fixes for review ($(date -u +%Y-%m-%d))")"
rm -f "$body"

# Back to where we started, so the next check proposes from the base branch, not from this one.
# Keep this check's fresh reports in the working tree for the summary, and the watermark for the next run.
KEEP=(system/reports/)
[[ -f system/state/last-run.json ]] && KEEP+=(system/state/last-run.json)
git switch -q --detach "$start"
git checkout -q "$branch" -- "${KEEP[@]}"
git reset -q -- "${KEEP[@]}"
log "opened $url"
echo "$url"
