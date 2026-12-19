#!/bin/bash
# Fetch and stage the pinned Contuary skin with HisiELEC patches applied.
# The upstream checkout is verified against sources.lock.json and never edited;
# only the staged copy under $HISIELEC_WORK/contuary-build/addon is patched.
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
readarray -t pinned < <(python3 - "$HISIELEC_ROOT/sources.lock.json" <<'PY'
import json,sys
p=json.load(open(sys.argv[1]))['contuary_skin']
for k in ['url','branch','commit','version']:print(p[k])
PY
)
[[ ${#pinned[@]} = 4 ]]
url=${pinned[0]}; branch=${pinned[1]}; commit=${pinned[2]}; version=${pinned[3]}
src="$HISIELEC_WORK/sources/skin.contuary-$version"
work="$HISIELEC_WORK/contuary-build"
mkdir -p "$HISIELEC_WORK/sources" "$work"
if [[ ! -e "$src" ]]; then
  git clone --depth 1 --branch "$branch" "$url" "$src"
fi
# A shallow clone of a moving branch must still resolve the pinned commit.
if [[ $(git -C "$src" rev-parse HEAD) != "$commit" ]]; then
  git -C "$src" fetch --depth 1 origin "$commit" || true
fi
[[ $(git -C "$src" rev-parse HEAD) = "$commit" ]] || {
  echo "Contuary source is not at pinned commit $commit" >&2; exit 1; }
[[ -z $(git -C "$src" status --porcelain --untracked-files=no) ]] || {
  echo 'Contuary source has local changes; refusing to package' >&2; exit 1; }
stage=$(mktemp -d "$work/addon-stage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
[[ $stage = "$work"/addon-stage.* ]]
python3 "$HISIELEC_ROOT/scripts/skin-contuary.py" --source "$src" --destination "$stage/skin.contuary"
# Publish only after verification. No userdata, no device copy, no credentials.
python3 - "$stage/skin.contuary" "$work/addon" <<'PY'
from pathlib import Path
import shutil,sys
src,dst=map(Path,sys.argv[1:]);root=dst.parent.resolve()
assert dst.resolve()==root/'addon' and src.is_dir()
if dst.exists():shutil.rmtree(dst)
shutil.copytree(src,dst)
PY
echo "PASS: staged Contuary $version with HisiELEC patches; no user settings configured"
