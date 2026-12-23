# Shared setup for the job scripts. Sourced by run.sh, pipeline.sh and propose.sh; not run directly.
# Run every job from the knowledge-base root.
#
# Where Canonical's tools/ folder is, first match wins:
#   1. $CANONICAL_TOOLS                (set it in your scheduler)
#   2. .canonical/tools                (Canonical vendored into your KB repo; see docs/07-adoption.md)
#   3. ../../tools                     (this repo's example, run from examples/lumen)
if [[ -n "${CANONICAL_TOOLS:-}" ]]; then
  TOOLS="$CANONICAL_TOOLS"
elif [[ -f .canonical/tools/kb.py ]]; then
  TOOLS=.canonical/tools
elif [[ -f ../../tools/kb.py ]]; then
  TOOLS=../../tools
else
  echo "can't find Canonical's tools/ folder. Set CANONICAL_TOOLS, or vendor it at .canonical/tools (docs/07-adoption.md)." >&2
  exit 2
fi
[[ -f "$TOOLS/kb.py" ]] || { echo "CANONICAL_TOOLS=$TOOLS has no kb.py" >&2; exit 2; }

CLI=(python3 "$TOOLS/runtime/cli.py")

# Vendored tools live inside your repo. Without this, Python leaves __pycache__ folders there, and
# `cli.py proposal-check` refuses a pull request that would carry them.
export PYTHONDONTWRITEBYTECODE=1

# Run an agent command with a prompt. The GitHub token used to open pull requests is removed from its
# environment, so no agent can push, merge, or comment, whatever tools it has.
#   agent_run "$AGENT_CMD" "$prompt"
agent_run() {
  local cmd="$1"
  shift
  # shellcheck disable=SC2086  # the command is deliberately word-split: "claude -p --allowedTools=Read"
  env -u CANONICAL_GH_TOKEN -u GH_TOKEN -u GITHUB_TOKEN $cmd "$@"
}
