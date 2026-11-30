#!/usr/bin/env bash
# Kjøres som agent-bruker inne i byggesandkassen: JiraCLI-konfig (tilsvarer jira init).
# Tokenet ligger ikke her: api_token er en stub som sbx-proxyen bytter ut (se lib/jira.sh).
# Idempotent – trygt å kjøre flere ganger.
set -euo pipefail

if [ -z "${JIRA_SITE:-}" ]; then
  echo "JIRA_SITE er ikke satt, hopper over Jira"
  exit 0
fi
: "${JIRA_LOGIN:?}" "${JIRA_API_TOKEN_STUB:?}"

CLOUD_ID="$(curl -fsSL "https://$JIRA_SITE/_edge/tenant_info" | jq -r .cloudId)"
[[ "$CLOUD_ID" =~ ^[0-9a-f-]{36}$ ]] || { echo "fant ikke cloudId for $JIRA_SITE" >&2; exit 1; }

DIR="${XDG_CONFIG_HOME:-$HOME/.config}/.jira"
FIL="$DIR/.config.yml"
echo "==> Skriver $FIL ($JIRA_SITE, cloudId $CLOUD_ID)"
install -d -m 700 "$DIR"
umask 077
cat > "$FIL" <<EOF
installation: Cloud
server: https://api.atlassian.com/ex/jira/$CLOUD_ID
browse_server: https://$JIRA_SITE
login: "$JIRA_LOGIN"
auth_type: basic
# Ikke et ekte token. sbx-proxyen bytter det ut på vei til api.atlassian.com.
api_token: "$JIRA_API_TOKEN_STUB"
project:
  key: "${JIRA_PROJECT:-}"
board: ""
EOF

echo "jira.sh ferdig"
