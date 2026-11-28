#!/usr/bin/env bash
# A stand-in for AGENT_CMD, so CI (and you) can exercise the agent path without an LLM or API key.
# It ignores the prompt it's given and prints a canned reply.
#
#   AGENT_CMD=system/fixtures/fake-agent.sh FAKE_AGENT_REPLY=system/fixtures/agent-replies/analytical-gaps.json \
#     system/jobs/run.sh analytical-gaps
#
# The replies in agent-replies/ are what a real agent might have printed for Lumen's week of
# 2026-11-16 (fictional signals). They're also what produced the committed sample reports.
set -euo pipefail
cat "${FAKE_AGENT_REPLY:?set FAKE_AGENT_REPLY to a canned reply file}"
