#!/bin/bash
# Prepare the pinned Kodi tree and apply project-owned adaptations.
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
kodi="$HISIELEC_WORK/sources/kodi"
expected=a3a448d26b8d560a65655dab2cd122994dc4e146
mkdir -p "$HISIELEC_WORK/sources"
if [ ! -d "$kodi/.git" ]; then
    git clone --depth 1 --branch 21.3-Omega https://github.com/xbmc/xbmc.git "$kodi"
fi
[ "$(git -C "$kodi" rev-parse HEAD)" = "$expected" ] || {
    echo 'Unexpected Kodi revision; preserve the checkout and investigate.' >&2; exit 1;
}
for patch in "$HISIELEC_ROOT"/patches/kodi/*.patch; do
    if git -C "$kodi" apply --reverse --check "$patch" 2>/dev/null; then
        continue
    fi
    git -C "$kodi" apply --check "$patch"
    git -C "$kodi" apply "$patch"
done
cp -a "$HISIELEC_ROOT/overlay/kodi/." "$kodi/"
