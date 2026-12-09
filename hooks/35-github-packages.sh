#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=../lib/felles.sh
source "$SBX_DIR/lib/felles.sh"

VERT=maven.pkg.github.com
ENV_NAVN=SBX_GITHUB_PACKAGES_BASIC_PLACEHOLDER
ANTALL=$(sbx secret ls --json --global --host "$VERT" --env-name "$ENV_NAVN" \
  | jq '.custom_secrets | length')
[ "$ANTALL" -eq 0 ] || exit 0

TOKEN=
if command -v gh >/dev/null &&
  gh auth status --hostname github.com --active --json hosts |
    jq -e 'any(.hosts["github.com"][]?;
      .active and .state == "success" and
      ((.scopes // "" | split(",") | map(gsub("^ +| +$"; ""))) | index("read:packages") != null))' >/dev/null; then
  TOKEN=$(gh auth token --hostname github.com) || feil "klarte ikke å hente token fra gh"
  [ -n "$TOKEN" ] || feil "gh returnerte et tomt token"
  info "Bruker aktivt gh-token med read:packages for GitHub Packages"
else
  if ! { : </dev/tty; } 2>/dev/null; then
    advarsel "GitHub Packages-token mangler. Kjør sbx-bygg-base fra en terminal for å sette det opp."
    exit 0
  fi
  if ! IFS= read -rs -p 'GitHub Packages-token (klassisk PAT med read:packages, Enter for å hoppe over): ' TOKEN </dev/tty; then
    printf '\n' >&2
    feil "klarte ikke å lese GitHub Packages-token"
  fi
  printf '\n' >&2
  [ -n "$TOKEN" ] || { advarsel "Hopper over GitHub Packages-autentisering"; exit 0; }
fi

base64_uten_linjeskift() {
  base64 | tr -d '\n'
}

printf '%s' "$TOKEN" | base64_uten_linjeskift \
  | sbx secret set-custom --host "$VERT" --env "$ENV_NAVN" \
      --placeholder "$(printf '%s' sbxMavenProxyToken | base64_uten_linjeskift)" --value-stdin
