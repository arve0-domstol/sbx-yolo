#!/usr/bin/env bash
# Jira-token som custom secret på verten (spør hvis det mangler). Policyen for
# api.atlassian.com settes i 20-policy.sh, før nettverket åpnes.
set -euo pipefail

if [ -z "${JIRA_SITE:-}" ]; then
  echo "JIRA_SITE er ikke satt, hopper over Jira"
  exit 0
fi
"$SBX_DIR/bin/sbx-jira-secret" --hvis-mangler
