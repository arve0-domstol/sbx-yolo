#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=../lib/felles.sh
source "$SBX_DIR/lib/felles.sh"

SECRET=$(sbx secret ls --json --global --service github |
  jq -c '[.secrets[]? | select(.name == "github" and .type == "service")] | first // empty')
if [ -n "$SECRET" ]; then
  # Faste verdier har feltet "secret"; kommando-secrets har det ikke.
  if jq -e 'has("secret")' <<<"$SECRET" >/dev/null; then
    info "Global GitHub-secret er en fast verdi. Er det et gh-token som utløper, bytt med: sbx secret rm github -f && sbx-bygg-base"
  fi
  exit 0
fi

if ! command -v gh >/dev/null ||
  ! gh auth status --hostname github.com --active >/dev/null 2>&1; then
  advarsel "Ingen global GitHub-secret eller aktiv gh-innlogging. Logg inn med gh eller bruk sbx secret set github."
  exit 0
fi

# sbx kjører kommandoen på verten og fornyer verdien; gh fornyer tokenet selv når det utløper.
sbx secret set github --no-input --refresh 55m \
  --command "$(printf '%q' "$(command -v gh)") auth token --hostname github.com"
info "Global GitHub-secret hentes fra aktiv gh-innlogging (gh auth token)"
