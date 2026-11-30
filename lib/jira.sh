# shellcheck shell=bash disable=SC2034 # variablene brukes av bin/sbx-jira-secret og bin/sbx-bygg-base
# Felles for Jira-oppsettet (bin/sbx-jira-secret og bin/sbx-bygg-base). Sources etter lib/felles.sh.
#
# Jira Cloud med token med scopes krever Basic-auth (base64 av "epost:token")
# mot api.atlassian.com. sbx-proxyen bytter bare ut en plassholder som står
# bokstavelig i en header, så vi bruker at base64 koder 3 og 3 byte: er
# "epost:" + k byte delelig med 3, blir base64(epost:token) =
# base64(epost:token[:k]) + base64(token[k:]). Sandkassen får en stub der
# base64(stub) er plassholderen, og proxyen bytter den mot base64(token[k:]).

JIRA_API_VERT=api.atlassian.com
JIRA_STUB=sbxJiraProxyToken0              # lengde delelig med 3
JIRA_PLASSHOLDER=c2J4SmlyYVByb3h5VG9rZW4w # base64 av JIRA_STUB
# Atlassian API-token starter alltid slik; de første k tegnene er derfor ikke hemmelige.
JIRA_TOKEN_PREFIKS=ATATT

# Antall tegn av tokenet som må med i sandkassen for at "epost:" + k skal være delelig med 3.
jira_prefiks_lengde() {
  local n
  n=$(printf '%s:' "$JIRA_LOGIN" | LC_ALL=C wc -c | tr -d ' ')
  echo $(( (3 - n % 3) % 3 ))
}

# Verdien JiraCLI bruker som api_token i sandkassen (ikke hemmelig).
jira_api_token_stub() {
  local k
  k=$(jira_prefiks_lengde)
  printf '%s%s' "${JIRA_TOKEN_PREFIKS:0:k}" "$JIRA_STUB"
}

jira_cloud_id() {
  curl -fsSL "https://$JIRA_SITE/_edge/tenant_info" | jq -r .cloudId
}
