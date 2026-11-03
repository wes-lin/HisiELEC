#!/bin/bash
# Arm GCC8 with a complete SDK glibc2.22 header/start-file view.
set -euo pipefail
root=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)
source "$root/scripts/build-env.sh"
base="$HISIELEC_WORK/toolchains/gcc-arm-8.3-2019.03-x86_64-aarch64-linux-gnu"
sysroot="$HISIELEC_SDK/tools/linux/toolchains/aarch64-histbv100-linux/target"
name=$(basename "$0")
includes=()
case "$name" in
    *g++|*c++)
        includes+=(-D_GLIBCXX_HAVE_OBSOLETE_ISINF=1 -D_GLIBCXX_HAVE_OBSOLETE_ISNAN=1
                   -isystem "$base/aarch64-linux-gnu/include/c++/8.3.0"
                   -isystem "$base/aarch64-linux-gnu/include/c++/8.3.0/aarch64-linux-gnu"
                   -isystem "$base/aarch64-linux-gnu/include/c++/8.3.0/backward") ;;
esac
exec "$base/bin/$name" --sysroot="$sysroot" -nostdinc "${includes[@]}" \
    -isystem "$base/lib/gcc/aarch64-linux-gnu/8.3.0/include" \
    -isystem "$HISIELEC_WORK/depends/aarch64-linux-gnu-release/include" \
    -isystem "$HISIELEC_WORK/uapi/include" \
    -isystem "$sysroot/usr/include" \
    -isystem "$base/lib/gcc/aarch64-linux-gnu/8.3.0/include-fixed" "$@"
