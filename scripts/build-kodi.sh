#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
"$HISIELEC_ROOT/scripts/prepare-kodi.sh"
"$HISIELEC_ROOT/scripts/stage-vendor-egl.sh"
"$HISIELEC_ROOT/scripts/build-native-video.sh"
native="$HISIELEC_WORK/depends/x86_64-linux-gnu-native"
export PATH="$native/bin:$PATH"
export LD_LIBRARY_PATH="$native/lib:$LD_LIBRARY_PATH"
export KODI_MIRROR=https://mirrors.kodi.tv
# Fully built native tools have their own data directories. Do not retain the
# relocated bootstrap autoconf environment or cached host-tool locations.
unset AC_MACRODIR AUTOM4TE_CFG autom4te_perllibdir AUTOMAKE_LIBDIR automake_perllibdir trailer_m4
export AUTOM4TE="$native/bin/autom4te"
autotools=()
for name in AUTOCONF AUTOM4TE ACLOCAL AUTOHEADER AUTOMAKE AUTOPOINT AUTORECONF LIBTOOL LIBTOOLIZE; do
    tool=$(printf '%s' "$name" | tr '[:upper:]' '[:lower:]')
    autotools+=("-D$name=$native/bin/$tool")
done
cmake="$HISIELEC_HOST_CMAKE"
"$cmake" -S "$HISIELEC_WORK/sources/kodi" -B "$HISIELEC_WORK/kodi-build" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$HISIELEC_WORK/depends/aarch64-linux-gnu-release/share/Toolchain.cmake" \
    -DCMAKE_INSTALL_PREFIX=/root/histb612-audio-test/hisielec-prototype \
    -DCMAKE_BUILD_TYPE=Release -DKODI_MIRROR=https://mirrors.kodi.tv -DCORE_PLATFORM_NAME=histb -DAPP_RENDER_SYSTEM=gles \
    -DHISTB_VIDEO_ROOT="$HISIELEC_WORK/native-video" -DHISTB_VIDEO_INCLUDE="$HISIELEC_ROOT/native" \
    -DENABLE_INTERNAL_FFMPEG=OFF -DENABLE_INTERNAL_CROSSGUID=ON \
    -DENABLE_INTERNAL_FLATBUFFERS=ON -DENABLE_INTERNAL_FMT=ON \
    -DENABLE_INTERNAL_SPDLOG=ON -DENABLE_INTERNAL_RapidJSON=ON \
    -DENABLE_INTERNAL_PCRE=ON -DENABLE_INTERNAL_TAGLIB=ON -DENABLE_INTERNAL_TINYXML2=ON \
    -DENABLE_ALSA=ON -DENABLE_PULSEAUDIO=OFF -DENABLE_PIPEWIRE=OFF \
    -DENABLE_AVAHI=OFF -DENABLE_BLUETOOTH=OFF -DENABLE_CEC=OFF \
    -DENABLE_AIRTUNES=OFF -DENABLE_BLURAY=OFF \
    -DENABLE_LIRCCLIENT=OFF -DENABLE_LCMS2=OFF -DENABLE_NFS=OFF \
    -DENABLE_SMBCLIENT=OFF -DENABLE_MARIADBCLIENT=OFF -DENABLE_MYSQLCLIENT=OFF \
    -DSWIG_EXECUTABLE="$native/bin/swig" -DSWIG_DIR="$("$native/bin/swig" -swiglib)" \
    -DENABLE_TESTING=OFF -DADDONS_CONFIGURE_AT_STARTUP=OFF "${autotools[@]}" "$@"
"$cmake" --build "$HISIELEC_WORK/kodi-build" -j"${HISIELEC_JOBS:-4}"
DESTDIR="$HISIELEC_WORK/package" "$cmake" --install "$HISIELEC_WORK/kodi-build"
