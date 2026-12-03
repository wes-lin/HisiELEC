#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
"$HISIELEC_ROOT/scripts/prepare-kodi.sh"
cd "$HISIELEC_WORK/sources/kodi/tools/depends"
mkdir -p "$HISIELEC_WORK/logs" "$HISIELEC_WORK/downloads"
# Regenerating Makefile.include invalidates every native and target dependency:
# each package Makefile lists it in $(DEPS) and its $(PLATFORM) rule starts with
# "rm -rf $(PLATFORM); mkdir; tar -xf; ./configure". Re-running bootstrap
# (which does a forced "autoconf -f") plus configure therefore forces a full
# rebuild of 26 native and 48 target packages on every invocation. Only
# reconfigure when the generated files are missing or an input is newer.
configure_inputs=(configure.ac Makefile.include.in download-files.include)
needs_configure=0
if [ ! -x ./configure ] || [ ! -f config.status ] || [ ! -f Makefile.include ] \
   || [ ! -f native/config.site.native ] || [ ! -f target/config.site ]; then
    needs_configure=1
elif [ -n "$(find "${configure_inputs[@]}" -newer config.status -print -quit 2>/dev/null)" ]; then
    needs_configure=1
fi
if [ "${HISTB_KODI_DEPENDS_FORCE_CONFIGURE:-0}" = "1" ]; then
    needs_configure=1
fi
if [ "$needs_configure" = "1" ]; then
    echo 'depends: (re)generating configure and Makefile.include'
    ./bootstrap
    ./configure --host=aarch64-linux-gnu --with-toolchain="$HISIELEC_TC" \
        --prefix="$HISIELEC_WORK/depends" --with-tarballs="$HISIELEC_WORK/downloads" \
        --with-platform=histb --with-rendersystem=gles --disable-debug --disable-ccache
else
    echo 'depends: reusing existing configure output (incremental native/target builds)'
fi
# HTTPS mirror; upstream recipes verify SHA512 for every dependency archive.
make -j"${HISIELEC_JOBS:-4}" KODI_MIRROR=https://mirrors.kodi.tv
