#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
archive="$HISIELEC_WORK/downloads/arm8.complete.tar.xz"
sha=8ce3e7688a47d8cd2d8e8323f147104ae1c8139520eca50ccf8a7fa933002731
url=https://developer.arm.com/-/media/Files/downloads/gnu-a/8.3-2019.03/binrel/gcc-arm-8.3-2019.03-x86_64-aarch64-linux-gnu.tar.xz
mkdir -p "$HISIELEC_WORK/downloads" "$HISIELEC_WORK/toolchains"
if [ ! -f "$archive" ]; then
    curl -fL --retry 3 --connect-timeout 15 "$url" -o "$archive.partial"
    printf '%s  %s\n' "$sha" "$archive.partial" | sha256sum -c -
    mv "$archive.partial" "$archive"
fi
printf '%s  %s\n' "$sha" "$archive" | sha256sum -c -
if [ ! -x "$HISIELEC_TC_BASE/bin/aarch64-linux-gnu-g++" ]; then
    tar -xf "$archive" -C "$HISIELEC_WORK/toolchains"
fi
"$HISIELEC_TC_BASE/bin/aarch64-linux-gnu-g++" --version

mkdir -p "$HISIELEC_TC/bin" "$HISIELEC_TC/aarch64-linux-gnu"
for tool in "$HISIELEC_TC_BASE"/bin/aarch64-linux-gnu-*; do
    name=$(basename "$tool")
    case "$name" in
      aarch64-linux-gnu-gcc|aarch64-linux-gnu-g++|aarch64-linux-gnu-c++)
        ln -sfn "$HISIELEC_ROOT/toolchain/compiler-wrapper.sh" "$HISIELEC_TC/bin/$name" ;;
      *) ln -sfn "$tool" "$HISIELEC_TC/bin/$name" ;;
    esac
done
ln -sfn "$HISIELEC_SDK/tools/linux/toolchains/aarch64-histbv100-linux/target" "$HISIELEC_TC/aarch64-linux-gnu/libc"
