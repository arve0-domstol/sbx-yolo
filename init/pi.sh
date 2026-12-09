#!/usr/bin/env bash
# Kjøres som agent-bruker inne i byggesandkassen: pi-agenten (https://pi.dev) med
# llama.cpp-serveren som standard leverandør. Krever node fra mise (init/mise.sh).
# Idempotent – trygt å kjøre flere ganger.
set -euo pipefail

if [ -z "${PI_LLAMA_URL:-}" ]; then
  echo "PI_LLAMA_URL er ikke satt, hopper over pi"
  exit 0
fi
: "${PI_MODEL:?}"

# Installatøren legger pi i ~/.local/bin når katalogen er i PATH, og trenger node/npm.
export PATH="$HOME/.local/bin:$HOME/.local/share/mise/shims:$PATH"

echo "==> Installerer pi"
# Uten TTY spør ikke installatøren; den installerer eller oppdaterer.
curl -fsSL https://pi.dev/install.sh | sh
pi --version

DIR="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"
echo "==> Skriver pi-konfig i $DIR (llama.cpp på $PI_LLAMA_URL, modell $PI_MODEL)"
install -d -m 700 "$DIR"

# Sandkassen er sikkerhetsgrensen, så prosjektressurser lastes uten spørsmål
# (tilsvarer yolo-modus for copilot).
jq -n --arg modell "$PI_MODEL" '{
  defaultProvider: "llama.cpp",
  defaultModel: $modell,
  defaultProjectTrust: "always"
}' > "$DIR/settings.json"

# Samme som "/login llama.cpp" uten API-nøkkel.
(umask 077; jq -n --arg url "$PI_LLAMA_URL" '{
  "llama.cpp": { type: "api_key", env: { LLAMA_BASE_URL: $url } }
}' > "$DIR/auth.json")

# llama.cpp-modellene oppdages av en innebygd utvidelse, som "pi update --models" ikke
# laster. RPC-modus oppdaterer katalogene ved oppstart, så vi holder stdin åpen til
# modellen er lagret i models-store.json (pi avslutter når stdin lukkes). Uten dette er
# standardmodellen ukjent ved første oppstart, og pi velger en annen leverandør.
echo "==> Henter modellkatalog fra $PI_LLAMA_URL"
STORE="$DIR/models-store.json"
har_modell() {
  jq -e --arg m "$PI_MODEL" '."llama.cpp".models[]? | select(.id == $m)' "$STORE" >/dev/null 2>&1
}
for _ in $(seq 30); do
  sleep 1
  har_modell && break
done | pi --mode rpc --no-session >/dev/null 2>&1 || true
if har_modell; then
  echo "Fant $PI_MODEL"
else
  echo "advarsel: fant ikke $PI_MODEL på $PI_LLAMA_URL. pi prøver igjen ved oppstart." >&2
fi

echo "pi.sh ferdig"
