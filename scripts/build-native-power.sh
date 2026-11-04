#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Build the two small helpers used by the standby/wake path.
set -euo pipefail
source "$(dirname "$0")/build-env.sh"

out="$HISIELEC_WORK/native-power"
mkdir -p "$out"

cc="$HISIELEC_SDK/tools/linux/toolchains/aarch64-histbv100-linux/bin/aarch64-histbv100-linux-gcc"
cd "$HISIELEC_SDK"
flags=(-O2 -g -Wall -Wextra -D_GNU_SOURCE -DCHIP_TYPE_hi3798mv200
    -I source/common/include -I source/common/api/include -I source/common/drv/include
    -I source/msp/include -I source/msp/api/include -I source/msp/drv/include
    -I source/msp/drv/hdmi/hdmi_2_0
    -I out/hi3798mv200/hi3798mv2dmo/include)

"$cc" "${flags[@]}" "$HISIELEC_ROOT/native/hisielec-hdmi.c" -o "$out/hisielec-hdmi"
"$cc" -O2 -g -Wall -Wextra -D_GNU_SOURCE \
    "$HISIELEC_ROOT/native/hisielec-powerd.c" -o "$out/hisielec-powerd"

file "$out/hisielec-hdmi" "$out/hisielec-powerd"
