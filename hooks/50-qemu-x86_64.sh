#!/usr/bin/env bash
# Lar ARM64-sandkasser kjøre linux/amd64-containere, f.eks. SQL Server. Bygger en patchet
# qemu-x86_64 fra qemu/ i byggesandkassen og legger imaget og qemu/aktiver.sh i
# /usr/local/lib/sbx-qemu. Docker-tilstanden følger ikke template-en, så sbx-copilot
# og de andre kjører aktiver når de oppretter en sandkasse. Se README.md.
# sbx-nøkkel: cat "$SBX_DIR"/qemu/*.sh "$SBX_DIR"/qemu/Dockerfile "$SBX_DIR"/qemu/patcher/*.patch
set -euo pipefail

B="$SBX_BUILD_NAME"
DIR=/usr/local/lib/sbx-qemu

if [ "$(sbx exec "$B" uname -m)" != aarch64 ]; then
  echo "Sandkassen er ikke ARM64 – hopper over qemu-x86_64"
  exit 0
fi

VERSJON="$(cat "$SBX_DIR"/qemu/*.sh "$SBX_DIR"/qemu/Dockerfile "$SBX_DIR"/qemu/patcher/*.patch \
  | shasum -a 256 | cut -c1-16)"

echo "Bygger sbx-qemu-x86_64:$VERSJON (patchet qemu-x86_64) i $B"
sbx exec -u root "$B" rm -rf /tmp/qemu
sbx cp "$SBX_DIR/qemu" "$B:/tmp/qemu"
sbx exec -i -u root -e HOME=/root -e "VERSJON=$VERSJON" -e "DIR=$DIR" "$B" bash -s <<'EOF'
set -euo pipefail
IMAGE="sbx-qemu-x86_64:$VERSJON"
docker build -q -t "$IMAGE" /tmp/qemu >/dev/null
rm -rf "$DIR"
mkdir -p "$DIR"
docker save -o "$DIR/image.tar" "$IMAGE"
install -m 755 /tmp/qemu/aktiver.sh "$DIR/aktiver"
printf '%s\n' "$VERSJON" > "$DIR/versjon"
chmod 644 "$DIR/image.tar" "$DIR/versjon"
rm -rf /tmp/qemu

# Røyktest som i en ny sandkasse: en amd64-container skal kjøre via handleren.
docker rmi "$IMAGE" >/dev/null
docker builder prune -af >/dev/null
"$DIR/aktiver"
ARK="$(docker run --rm -q --pull always --platform linux/amd64 alpine uname -m)"
docker rm -f sbx-binfmt-x86_64 >/dev/null
docker rmi alpine "$IMAGE" >/dev/null
[ "$ARK" = x86_64 ] || { echo "amd64-container ga '$ARK', ikke x86_64" >&2; exit 1; }
echo "qemu-x86_64 er klar i $DIR"
EOF
