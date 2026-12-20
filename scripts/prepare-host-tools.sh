#!/bin/bash
# Install build tools into a private directory; no sudo or system package changes.
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
if ! python3 -c 'from PIL import Image' 2>/dev/null; then
    echo 'HisiELEC startup assets require host package python3-pil (Pillow).' >&2
    exit 1
fi
mkdir -p "$HISIELEC_WORK/host-debs" "$HISIELEC_WORK/host"
cd "$HISIELEC_WORK/host-debs"
apt-get download cmake cmake-data ninja-build autoconf automake autotools-dev \
    libtool libtool-bin gettext gettext-base nasm swig swig4.0 libpcre3 \
    libarchive13 libjsoncpp25 librhash0 libuv1 libcurl4-openssl-dev
for package in ./*.deb; do dpkg-deb -x "$package" "$HISIELEC_WORK/host"; done
# Debian's autoconf data file embeds its installed path. Relocate only our copy.
python3 - "$HISIELEC_HOST" <<'PY'
from pathlib import Path
import sys
root=Path(sys.argv[1]); p=root/'share/autoconf/autom4te.cfg'
s=p.read_text().replace("'/usr/share/autoconf'", "'"+str(root/'share/autoconf')+"'")
p.write_text(s)
PY
ln -sfn /lib/x86_64-linux-gnu/libcurl.so.4 "$HISIELEC_HOST/lib/x86_64-linux-gnu/libcurl.so"
python3 -m pip install --no-deps --target "$HISIELEC_WORK/host-cmake" cmake==3.26.4
sha256sum ./*.deb > "$HISIELEC_WORK/host-debs/SHA256SUMS.local"
cmake --version
autoconf --version | head -1
