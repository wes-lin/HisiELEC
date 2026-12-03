#!/bin/bash
# Build pinned IPTV Simple against the installed Kodi SDK, never board userdata.
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
readarray -t pinned < <(python3 - "$HISIELEC_ROOT/sources.lock.json" <<'PY'
import json,sys
p=json.load(open(sys.argv[1]))['iptv_simple']
for k in ['url','tag','commit','version','pugixml_url','pugixml_sha256','pugixml_version']:print(p[k])
PY
)
[[ ${#pinned[@]} = 7 ]]
url=${pinned[0]}; tag=${pinned[1]}; commit=${pinned[2]}; version=${pinned[3]}
pugi_url=${pinned[4]}; pugi_sha=${pinned[5]}; pugi_version=${pinned[6]}
src="$HISIELEC_WORK/sources/pvr.iptvsimple-$version"
work="$HISIELEC_WORK/iptv-build"
installed="$HISIELEC_WORK/package/root/histb612-audio-test/hisielec-prototype"
[[ -f "$installed/include/kodi/versions.h" ]] || { echo 'Install Kodi before building IPTV' >&2; exit 1; }
mkdir -p "$HISIELEC_WORK/sources" "$HISIELEC_WORK/downloads" "$work"
if [[ ! -e "$src" ]]; then git clone --depth 1 --branch "$tag" "$url" "$src"; fi
[[ $(git -C "$src" rev-parse HEAD) = "$commit" ]] || { echo 'Unexpected IPTV source commit' >&2; exit 1; }
[[ -z $(git -C "$src" status --porcelain --untracked-files=no) ]] || { echo 'IPTV source has local changes; refusing' >&2; exit 1; }
archive="$HISIELEC_WORK/downloads/pugixml-$pugi_version.tar.gz"
if [[ ! -e "$archive" ]]; then
  curl --fail --location --retry 3 --connect-timeout 30 --max-time 300 "$pugi_url" -o "$archive"
fi
printf '%s  %s\n' "$pugi_sha" "$archive" | sha256sum -c -
# Compile from the verified archive, not an unchecked pre-existing extracted tree.
pugi_stage=$(mktemp -d "$work/pugixml-source.XXXXXX")
stage=$(mktemp -d "$work/addon-stage.XXXXXX")
trap 'rm -rf -- "$pugi_stage" "$stage"' EXIT
[[ $pugi_stage = "$work"/pugixml-source.* && $stage = "$work"/addon-stage.* ]]
tar -xzf "$archive" -C "$pugi_stage"
cmake=$HISIELEC_HOST_CMAKE
toolchain="$HISIELEC_WORK/depends/aarch64-linux-gnu-release/share/Toolchain.cmake"
# A stable source path is needed by an incremental CMake build; use a fresh
# build directory inside this verified extraction for the small XML dependency.
"$cmake" -S "$pugi_stage/pugixml-$pugi_version" -B "$pugi_stage/build" -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$toolchain" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$work/deps" -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
  -DBUILD_SHARED_LIBS=OFF -DPUGIXML_BUILD_TESTS=OFF
"$cmake" --build "$pugi_stage/build" -j"${HISIELEC_JOBS:-4}"
"$cmake" --install "$pugi_stage/build"
"$cmake" -S "$src" -B "$work/client" -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$toolchain" -DCMAKE_BUILD_TYPE=Release \
  -DKodi_DIR="$installed/lib/kodi/cmake" -DKODI_PREFIX="$installed" \
  -DKODI_INCLUDE_DIR="$installed/include/kodi" -DCMAKE_MODULE_PATH="$installed/share/kodi/cmake" \
  -DPUGIXML_INCLUDE_DIRS="$work/deps/include" -DPUGIXML_LIBRARIES="$work/deps/lib/libpugixml.a" \
  -DCMAKE_INSTALL_PREFIX=/usr -DOVERRIDE_PATHS=ON -DCMAKE_SKIP_RPATH=ON
"$cmake" --build "$work/client" -j"${HISIELEC_JOBS:-4}"
python3 "$HISIELEC_ROOT/scripts/iptv-package.py" --source "$src" --build "$work/client" \
  --destination "$stage/pvr.iptvsimple" --strip "$HISIELEC_TC/bin/aarch64-linux-gnu-strip"
python3 "$HISIELEC_ROOT/scripts/check-runtime-abi.py" "$stage/pvr.iptvsimple"
# Publish only after checks. No playlist, instance settings or live-device copy.
python3 - "$stage/pvr.iptvsimple" "$work/addon" <<'PY'
from pathlib import Path
import shutil,sys
src,dst=map(Path,sys.argv[1:]);root=dst.parent.resolve()
assert dst.resolve()==root/'addon' and src.is_dir()
if dst.exists():shutil.rmtree(dst)
shutil.copytree(src,dst)
PY
echo "PASS: built IPTV Simple $version; no playlist configured"
