#!/bin/bash
# Download signed Debian 12 ARM64 client libraries into an isolated build view.
# Runtime copies are installed by Debian apt, not bundled from the SDK sysroot.
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
base="$HISIELEC_WORK/bookworm/network-deps"
keyring=${HISIELEC_DEBIAN_KEYRING:-$HISIELEC_WORK/debian-archive-keyring.gpg}
[[ -f "$keyring" ]] || keyring=/usr/share/keyrings/debian-archive-keyring.gpg
[[ -r "$keyring" ]] || { echo 'Debian archive keyring required' >&2; exit 1; }
mkdir -p "$base/apt/lists/partial" "$base/apt/archives/partial" "$base/packages"
touch "$base/apt/status"
cat > "$base/apt/sources.list" <<EOF
deb [arch=arm64 signed-by=$keyring] https://deb.debian.org/debian bookworm main
deb [arch=arm64 signed-by=$keyring] https://security.debian.org/debian-security bookworm-security main
EOF
options=(-o "Dir::Etc::sourcelist=$base/apt/sources.list" -o Dir::Etc::sourceparts=-
         -o "Dir::State::lists=$base/apt/lists" -o "Dir::State::status=$base/apt/status"
         -o "Dir::Cache::archives=$base/apt/archives"
         -o "Dir::Cache::pkgcache=$base/apt/pkgcache.bin"
         -o "Dir::Cache::srcpkgcache=$base/apt/srcpkgcache.bin" -o APT::Architecture=arm64
         -o Acquire::Languages=none -o APT::Get::List-Cleanup=0)
if [[ ! -f "$base/manifest.json" || ${HISIELEC_REFRESH_NETWORK_DEPS:-0} = 1 ]]; then
    apt-get "${options[@]}" update
    # Keep each refresh coherent; don't mix different security revisions.
    stage=$(mktemp -d "$base/packages.XXXXXX")
    trap 'rm -rf "$stage"' EXIT
    (cd "$stage"; apt-get "${options[@]}" download libsmbclient-dev:arm64 libsmbclient:arm64 libnfs-dev:arm64 libnfs13:arm64)
    rm -rf "$base/packages"
    mv "$stage" "$base/packages"
    trap - EXIT
    rm -rf "$base/sysroot"
    mkdir -p "$base/sysroot"
    for package in "$base/packages/"*.deb; do dpkg-deb -x "$package" "$base/sysroot"; done
    python3 - "$base" <<'PY'
from pathlib import Path
import hashlib,json,subprocess,sys
base=Path(sys.argv[1]);packages=[]
for p in sorted((base/'packages').glob('*.deb')):
    fields=subprocess.check_output(['dpkg-deb','-f',str(p),'Package','Version','Architecture'],text=True)
    if 'Architecture: arm64' not in fields:raise SystemExit('Non-ARM64 network library: '+str(p))
    packages.append(dict(file=p.name,control=fields.strip(),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
(base/'manifest.json').write_text(json.dumps(dict(distribution='Debian 12 bookworm',verification='APT signed repository metadata and package hashes',packages=packages),indent=2)+'\n')
PY
fi
python3 - "$base" <<'PY'
from pathlib import Path
import hashlib,json,sys
base=Path(sys.argv[1]);manifest=json.loads((base/'manifest.json').read_text())
for entry in manifest['packages']:
    if hashlib.sha256((base/'packages'/entry['file']).read_bytes()).hexdigest()!=entry['sha256']:
        raise SystemExit('Network dependency package checksum mismatch')
for name in ['libsmbclient.so','libnfs.so']:
    if not (base/'sysroot/usr/lib/aarch64-linux-gnu'/name).is_file():
        raise SystemExit('Missing network client library: '+name)
print(base/'sysroot')
PY
