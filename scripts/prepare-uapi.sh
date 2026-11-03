#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
make -C "$HISIELEC_SDK/source/kernel/linux-6.12.y" \
    O="$HISIELEC_WORK/uapi-build" ARCH=arm64 \
    INSTALL_HDR_PATH="$HISIELEC_WORK/uapi" headers_install
