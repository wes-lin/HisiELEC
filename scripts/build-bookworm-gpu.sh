#!/bin/bash
# Shared SDK platform implementation; retain the HisiELEC output prefix.
set -euo pipefail
project=$(cd -- "$(dirname -- "$0")/.." && pwd)
sdk=${HISIELEC_SDK:-"$project/../HiSTBLinuxV100R005C00SPC060-6.12"}
export HISIELEC_WORK=${HISIELEC_WORK:-"$project/../build/hisielec"}
exec bash "$sdk/scripts/kernel612/build/platform-gpu.sh" "$@"
