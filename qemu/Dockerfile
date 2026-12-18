# Statisk qemu-x86_64 (linux-user) med patcher for ARM64-gjester med 16 KiB-sider,
# og et lite image som registrerer den som binfmt-handler. Se README.md
# ("x86-64-containere") og patchene i patcher/.
FROM debian:trixie AS bygg
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential ninja-build meson \
        python3 python3-venv pkg-config libglib2.0-dev flex bison curl ca-certificates \
        xz-utils patch \
    && rm -rf /var/lib/apt/lists/*

# Signert av QEMU (Michael Roth, CEACC9E15534EBABB82D3FA03353C9CEF108B584).
ARG QEMU_VERSJON=10.2.3
ARG QEMU_SHA256=2aa0e420e4ea89ea34a833f4c4eced96a35b51a9ee8568b232692729b60b064d
WORKDIR /src
RUN curl -fsSLo /tmp/qemu.tar.xz "https://download.qemu.org/qemu-${QEMU_VERSJON}.tar.xz" \
    && echo "${QEMU_SHA256}  /tmp/qemu.tar.xz" | sha256sum -c - \
    && tar xJf /tmp/qemu.tar.xz --strip-components=1 \
    && rm /tmp/qemu.tar.xz

COPY patcher/ /patcher/
RUN set -e; for p in /patcher/*.patch; do patch -p1 < "$p"; done

RUN ./configure --static --target-list=x86_64-linux-user --disable-system \
        --disable-tools --disable-docs --disable-werror \
    && ninja -C build qemu-x86_64 \
    && strip build/qemu-x86_64

FROM alpine:3.25
COPY --from=bygg /src/build/qemu-x86_64 /usr/local/bin/qemu-x86_64
COPY registrer.sh /usr/local/bin/registrer
ENTRYPOINT ["/usr/local/bin/registrer"]
