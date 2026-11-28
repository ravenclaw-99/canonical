#!/usr/bin/env bash
# One full scheduled run of a check. Execute from the KB root.
#
#   system/jobs/pipeline.sh <check> [--send] [--propose]
#
# 1. Check (system/jobs/run.sh): deterministic pass, then the agent pass if AGENT_CMD is set.
# 2. Level 1: if this check is listed in config.json → autonomy.reviewer_agent and AGENT_CMD is set,
#    a reviewer agent gives an independent opinion on every finding (system/reports/<check>.review.json).
# 3. With --propose: a fix agent applies the findings that can be fixed exactly as written, and
#    system/jobs/propose.sh opens ONE pull request for a person to review and merge (opt-in; needs a token).
# 4. Delivers one summary, linking the pull request if there is one. Without --send, or without
#    CANONICAL_SLACK_WEBHOOK_URL, it is only printed.
#
# Nothing here changes the default branch. A person merges, or doesn't.
#
# Environment: everything run.sh and propose.sh take, plus
#   CANONICAL_DELIVERY          stdout | slack          (default: slack, which dry-runs without --send)
#   CANONICAL_SLACK_WEBHOOK_URL Slack incoming-webhook URL (keep it in your scheduler's secrets)
#   CANONICAL_REPORT_URL_BASE / CANONICAL_RUN_URL   where the summary's "full report" link points
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/_env.sh"

CHECK="${1:?usage: system/jobs/pipeline.sh <check> [--send] [--propose]}"
shift
SEND="" PROPOSE=""
for arg in "$@"; do
  case "$arg" in
    --send) SEND=--send ;;
    --propose) PROPOSE=yes ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

"$HERE/run.sh" "$CHECK"

reviewer_on="$(python3 -c "import json,sys; c=json.load(open('system/config.json')); print('yes' if sys.argv[1] in c.get('autonomy',{}).get('reviewer_agent',[]) else 'no')" "$CHECK")"
if [[ "$reviewer_on" == "yes" ]]; then
  if [[ -n "${AGENT_CMD:-}" ]]; then
    echo "reviewer agent: reviewing $CHECK findings"
    agent_run "$AGENT_CMD" "$("${CLI[@]}" reviewer-prompt . "$CHECK")" | "${CLI[@]}" ingest-review . "$CHECK" ||
      echo "reviewer agent failed for $CHECK; the summary goes out without its opinions." >&2
  else
    echo "reviewer agent is on for $CHECK, but AGENT_CMD isn't set; skipping the second opinion." >&2
  fi
fi

PR_URL=""
if [[ -n "$PROPOSE" ]]; then
  PR_URL="$("$HERE/propose.sh" "$CHECK")" || {
    echo "couldn't open a pull request for $CHECK; the summary goes out without one." >&2
    PR_URL=""
  }
fi

"${CLI[@]}" notify . --check "$CHECK" --to "${CANONICAL_DELIVERY:-slack}" ${SEND:+--send} ${PR_URL:+--pr "$PR_URL"}
