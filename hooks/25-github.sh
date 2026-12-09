#!/usr/bin/env bash
set -euo pipefail

# shellcheck source=../lib/felles.sh
source "$SBX_DIR/lib/felles.sh"

ANTALL=$(sbx secret ls --json --global --service github |
  jq '[.secrets[]? | select(.name == "github" and .type == "service")] | length')
[ "$ANTALL" -eq 0 ] || exit 0

if ! command -v gh >/dev/null ||
  ! gh auth status --hostname github.com --active >/dev/null 2>&1; then
  advarsel "Ingen global GitHub-secret eller aktiv gh-innlogging. Logg inn med gh eller bruk sbx secret set github."
  exit 0
fi

TOKEN=$(gh auth token --hostname github.com) || feil "klarte ikke å hente GitHub-token fra gh"
[ -n "$TOKEN" ] || feil "gh returnerte et tomt GitHub-token"
printf '%s\n' "$TOKEN" | sbx secret set github --no-input
info "Global GitHub-secret satt opp fra aktiv gh-innlogging"
