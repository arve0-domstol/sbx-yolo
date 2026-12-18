#!/bin/sh
# Registrerer /usr/local/bin/qemu-x86_64 som binfmt-handler for x86-64-ELF og venter.
# Containeren kjører med --restart always, så Docker registrerer handleren ved hver
# oppstart av sandkassen. Containerens montering av binfmt_misc holder registreringen i
# live: stoppes containeren, forsvinner handleren hvis ingen andre har binfmt_misc montert.
set -eu

B=/proc/sys/fs/binfmt_misc
[ -e "$B/register" ] || mount -t binfmt_misc binfmt_misc "$B"
# Erstatt en eventuell eldre handler, f.eks. fra tonistiigi/binfmt.
[ ! -e "$B/qemu-x86_64" ] || echo -1 > "$B/qemu-x86_64"
# Magi og maske som i QEMUs scripts/qemu-binfmt-conf.sh; kjernen tolker \xHH selv.
# F: kjernen åpner tolken nå, så den virker i containere der fila ikke finnes.
printf '%s' ':qemu-x86_64:M::\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\x3e\x00:\xff\xff\xff\xff\xff\xfe\xfe\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff:/usr/local/bin/qemu-x86_64:POCF' \
  > "$B/register"
echo "registrerte qemu-x86_64: $(tr '\n' ' ' < "$B/qemu-x86_64")"

trap 'exit 0' TERM INT
while :; do
  sleep 86400 &
  wait $! || true
done
