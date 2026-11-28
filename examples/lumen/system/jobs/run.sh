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
#                    and has the read-only MCP servers this check needs, e.g. "claude -p --allowedTools Read,Grep,Glob"
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/_env.sh"

CHECK="${1:?usage: system/jobs/run.sh <check>}"
CATALOG="${CATALOG:-system/state/catalog.json}"

agent_pass() {  # agent_pass <check> [--merge]
  if [[ -z "${AGENT_CMD:-}" ]]; then
    echo "AGENT_CMD not set; skipping the agent pass for $1${2:+ (the deterministic report is in system/reports/)}." >&2
    return 0
  fi
  local prompt reply
  prompt="$("${CLI[@]}" check-prompt . "$1")"
  if ! reply="$(agent_run "$AGENT_CMD" "$prompt")"; then
    echo "agent pass for $1 failed${2:+; keeping the deterministic report}." >&2
    return 0
  fi
  printf '%s' "$reply" | "${CLI[@]}" ingest-findings . "$1" ${2:-} ||
    echo "couldn't read the $1 agent's reply${2:+; keeping the deterministic report}." >&2
}

case "$CHECK" in
  schema-integrity)
    # The catalog is one information_schema query (system/config.json → warehouse.catalog_query),
    # exported by your warehouse CLI or MCP before this runs.
    python3 "$TOOLS/checks/schema_integrity.py" . --catalog "$CATALOG"
    ;;
  semantic-integrity)
    python3 "$TOOLS/checks/semantic_integrity.py" .
    agent_pass semantic-integrity --merge
    ;;
  cohesion-redundancy)
    python3 "$TOOLS/kb.py" index .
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
