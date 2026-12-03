#!/bin/bash
# Delegate the complete 6.12 dependency build to the SDK.
set -euo pipefail
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
sdk=${HISTB_SDK_ROOT:-${HISIELEC_SDK:-$project/../HiSTBLinuxV100R005C00SPC060-6.12}}
exec bash "$sdk/build.sh" hisielec "$@"
