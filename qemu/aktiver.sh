#!/usr/bin/env bash
# Slår på x86-64-emulering i sandkassen: laster imaget som template-en har med seg og
# starter en container med --restart always som registrerer qemu-x86_64 som
# binfmt-handler ved hver oppstart. Docker-tilstanden følger ikke template-en, men
# overlever omstart av sandkassen. Idempotent; sbx-copilot og andre kjører det når de
# oppretter en sandkasse.
set -euo pipefail

DIR=/usr/local/lib/sbx-qemu
IMAGE="sbx-qemu-x86_64:$(cat "$DIR/versjon")"
CONTAINER=sbx-binfmt-x86_64

if [ "$(docker inspect -f '{{.Config.Image}} {{.State.Running}}' "$CONTAINER" 2>/dev/null)" = "$IMAGE true" ]; then
  exit 0
fi

docker load -q -i "$DIR/image.tar" >/dev/null
docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
docker run -d --name "$CONTAINER" --restart always --privileged --network none "$IMAGE" >/dev/null

for _ in $(seq 1 20); do
  docker logs "$CONTAINER" 2>&1 | grep -q '^registrerte' && exit 0
  sleep 0.5
done
echo "qemu-x86_64 ble ikke registrert, se: docker logs $CONTAINER" >&2
exit 1
