#!/usr/bin/env bash
# Run one automated check. Execute from the knowledge-base root.
#
#   system/jobs/run.sh <check>
#
# checks: schema-integrity | semantic-integrity | cohesion-redundancy |
#         proactive-enrichment | analytical-gaps
#
# Checks 1-3 run deterministic code first. Checks 2-5 then run an agent pass: the agent reads the
# prompt, uses its read-only MCP servers, and PRINTS its findings as JSON. The runtime validates them
# and writes system/reports/<check>.json and .md (`cli.py ingest-findings`), so the agent needs no
# write access at all.
#
# Environment:
#   CANONICAL_TOOLS  path to Canonical's tools/ folder (see _env.sh for the default)
#   CATALOG          warehouse catalog JSON for schema checks (default: system/state/catalog.json)
#   AGENT_CMD        headless agent command that takes a prompt as its last argument, prints its reply,
#                    and has the read-only MCP servers this check needs, e.g. "claude -p --allowedTools=Read,Grep,Glob"
#                    (keep the "=": with a space, Claude Code reads the prompt as one more tool name)
#
# Exit code: 0 the check ran · 3 the agent pass failed (for checks 2-3 the deterministic report is still
# written) · anything else, the check itself failed.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"

CHECK="${1:?usage: system/jobs/run.sh <check>}"
CATALOG="${CATALOG:-system/state/catalog.json}"
AGENT_FAILED=no

agent_pass() {  # agent_pass <check> [--merge]
  if [[ -z "${AGENT_CMD:-}" ]]; then
    echo "AGENT_CMD not set; skipping the agent pass for $1${2:+ (the deterministic report is in system/reports/)}." >&2
    return 0
  fi
  local dir pids=() n
  dir="$(mktemp -d)"
  # One prompt, or for a large base one per group of changed pages (cli.py check-prompts); the calls run in parallel.
  "${CLI[@]}" check-prompts . "$1" "$dir/prompts" >&2
  for f in "$dir"/prompts/*.md; do
    [[ -e "$f" ]] || continue
    n="$(basename "$f" .md)"
    agent_run "$AGENT_CMD" "$(cat "$f")" >"$dir/$n.reply" &
    pids+=($!)
  done
  if [[ ${#pids[@]} -eq 0 ]]; then
    echo "no pages changed since the last $1 agent pass; nothing to send." >&2
    rm -rf "$dir"
    return 0
  fi
  local failed=no
  for pid in "${pids[@]}"; do wait "$pid" || failed=yes; done
  if [[ $failed == yes ]]; then
    echo "agent pass for $1 failed${2:+; keeping the deterministic report}." >&2
    AGENT_FAILED=yes
  elif ! "${CLI[@]}" ingest-findings . "$1" ${2:-} "$dir"/*.reply; then
    echo "couldn't read the $1 agent's reply${2:+; keeping the deterministic report}." >&2
    AGENT_FAILED=yes
  fi
  rm -rf "$dir"
}

case "$CHECK" in
  schema-integrity)
    # The catalog is one information_schema query (system/config.json → warehouse.catalog_query),
    # exported by system/jobs/catalog.sh before this runs. With no catalog, the check still reports on
    # the knowledge base itself and says that the warehouse wasn't checked.
    python3 "$TOOLS/checks/schema_integrity.py" . --catalog "$CATALOG"
    ;;
  semantic-integrity)
    python3 "$TOOLS/checks/semantic_integrity.py" .
    agent_pass semantic-integrity --merge
    ;;
  cohesion-redundancy)
    python3 "$TOOLS/kb.py" index . || echo "couldn't refresh the index; checking the pages that parse." >&2
    python3 "$TOOLS/checks/cohesion.py" .
    agent_pass cohesion-redundancy --merge
    ;;
  proactive-enrichment | analytical-gaps)
    agent_pass "$CHECK"
    ;;
  *)
    echo "unknown check: $CHECK" >&2
    exit 2
    ;;
esac

[[ $AGENT_FAILED == no ]] || exit 3
