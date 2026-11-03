#!/bin/bash
# Shared SDK platform implementation; retain the HisiELEC output prefix.
set -euo pipefail
project=$(cd -- "$(dirname -- "$0")/.." && pwd)
sdk=${HISIELEC_SDK:-"$project/../HiSTBLinuxV100R005C00SPC060-6.12"}
export HISIELEC_WORK=${HISIELEC_WORK:-"$project/../build/hisielec"}
export HISIELEC_KERNEL_WIFI=${HISIELEC_KERNEL_WIFI:-0}
export HISTB_PLATFORM_RELEASE=-hisielec
if [ "$HISIELEC_KERNEL_WIFI" = 1 ]; then export HISTB_PLATFORM_RELEASE=-hisielec-wifi; fi
exec bash "$sdk/scripts/kernel612/build/platform.sh" "$@"
