#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
"$HISIELEC_ROOT/scripts/prepare-kodi.sh"
cd "$HISIELEC_WORK/sources/kodi/tools/depends"
mkdir -p "$HISIELEC_WORK/logs" "$HISIELEC_WORK/downloads"
./bootstrap
./configure --host=aarch64-linux-gnu --with-toolchain="$HISIELEC_TC" \
    --prefix="$HISIELEC_WORK/depends" --with-tarballs="$HISIELEC_WORK/downloads" \
    --with-platform=histb --with-rendersystem=gles --disable-debug --disable-ccache
# HTTPS mirror; upstream recipes verify SHA512 for every dependency archive.
make -j"${HISIELEC_JOBS:-4}" KODI_MIRROR=https://mirrors.kodi.tv
