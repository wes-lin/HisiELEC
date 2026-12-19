#!/bin/bash
# HisiELEC rootfs = Debian base + common platform + the built application.
set -euo pipefail
project=$(cd -- "$(dirname -- "$0")/.." && pwd)
root=${HISTB_WORK_ROOT:-$(dirname "$project")}
sdk=${HISIELEC_SDK:-${HISTB_SDK_ROOT:-$root/HiSTBLinuxV100R005C00SPC060-6.12}}
debian=${HISIELEC_DEBIAN_PROJECT:-$root/debian-for-hi3798}
work=${HISIELEC_WORK:-$root/build/hisielec}
base=${HISIELEC_BASE_IMAGE:-$root/artifacts/hisielec-base/bookworm-arm64.img}
platform=${HISTB_PLATFORM_WORK:-$sdk/out/hi3798mv200_6.12/platform}/bookworm/kernel-candidate
[[ -f $base ]] || { echo "Missing HisiELEC base: $base; run bash ../HiSTBLinuxV100R005C00SPC060-6.12/build.sh hisielec-base first" >&2; exit 1; }
python3 "$sdk/scripts/kernel612/build/common-profile.py" check --candidate "$platform"
python3 "$project/scripts/check-product-defaults.py" "$work/bookworm/prototype"
mkdir -p "$work"
workspace=$(mktemp -d "$work/image-overlay.XXXXXX")
trap 'rm -rf "$workspace"' EXIT
python3 "$project/scripts/prepare-image-overlay.py" --base "$base" \
  --application "$work/bookworm/prototype" --platform "$platform" --output "$workspace/overlay"
python3 "$project/scripts/check-image-defaults.py" "$workspace/overlay"
slim=()
# `--slim "$@"` would expand to a bare `--slim` when no arguments are passed,
# silently forcing slim mode on every image.  Pass it only when asked.
if [[ ${HISTB_HISIELEC_SLIM:-1} != 0 ]]; then
  slim+=(--slim)
fi
HISTB_SDK_ROOT="$sdk" python3 "$debian/scripts/adapt_debian_rootfs.py" \
  --system hisielec --kernel-profile 6.12 --image "$base" --overlay "$workspace/overlay" \
  --tree "$work/rootfs-review" \
  --raw-output "$work/rootfs-adapted.img" --output "$root/artifacts/images/hisielec" "${slim[@]}" "$@"
