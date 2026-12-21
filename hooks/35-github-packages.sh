#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=../lib/felles.sh
source "$SBX_DIR/lib/felles.sh"

VERT=maven.pkg.github.com
ENV_NAVN=SBX_GITHUB_PACKAGES_BASIC_PLACEHOLDER
GH_TOKEN_BASE64_PREFIKS=Z2hvX # base64 av "gho_", et gh-token som kan utløpe

base64_uten_linjeskift() {
  base64 | tr -d '\n'
}
PLASSHOLDER=$(printf '%s' sbxMavenProxyToken | base64_uten_linjeskift)

# Kommando-secrets og egne PAT beholdes. Et fast gh-token byttes mot kommando under.
EKSISTERENDE=$(sbx secret ls --json --global --host "$VERT" --env-name "$ENV_NAVN" \
  | jq -c '.custom_secrets[0] // empty')
if [ -n "$EKSISTERENDE" ] &&
  ! jq -e --arg p "$GH_TOKEN_BASE64_PREFIKS" '(.secret // "") | startswith($p)' <<<"$EKSISTERENDE" >/dev/null; then
  exit 0
fi

if command -v gh >/dev/null &&
  gh auth status --hostname github.com --active --json hosts |
    jq -e 'any(.hosts["github.com"][]?;
      .active and .state == "success" and
      ((.scopes // "" | split(",") | map(gsub("^ +| +$"; ""))) | index("read:packages") != null))' >/dev/null; then
  # sbx kjører kommandoen på verten og fornyer verdien; gh fornyer tokenet selv når det utløper.
  sbx secret set-custom --host "$VERT" --env "$ENV_NAVN" --placeholder "$PLASSHOLDER" --refresh 55m \
    --command "$(printf '%q' "$(command -v gh)") auth token --hostname github.com | tr -d '\n' | base64 | tr -d '\n'"
  info "GitHub Packages-secret hentes fra aktiv gh-innlogging med read:packages"
  exit 0
fi

if ! { : </dev/tty; } 2>/dev/null; then
  advarsel "GitHub Packages-token mangler. Kjør sbx-bygg-base fra en terminal for å sette det opp."
  exit 0
fi
TOKEN=
if ! IFS= read -rs -p 'GitHub Packages-token (klassisk PAT med read:packages, Enter for å hoppe over): ' TOKEN </dev/tty; then
  printf '\n' >&2
  feil "klarte ikke å lese GitHub Packages-token"
fi
printf '\n' >&2
[ -n "$TOKEN" ] || { advarsel "Hopper over GitHub Packages-autentisering"; exit 0; }

printf '%s' "$TOKEN" | base64_uten_linjeskift \
  | sbx secret set-custom --host "$VERT" --env "$ENV_NAVN" --placeholder "$PLASSHOLDER" --value-stdin
