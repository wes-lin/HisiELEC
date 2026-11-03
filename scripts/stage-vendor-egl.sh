#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
include="$HISIELEC_SDK/sample/qt-player/build/gpu/include"
mali="$HISIELEC_WORK/audit/libMali.board.so"
prefix="$HISIELEC_WORK/depends/aarch64-linux-gnu-release"
test -r "$include/EGL/fbdev_window.h"
test -r "$mali"
mkdir -p "$prefix/include" "$prefix/lib/pkgconfig"
for folder in EGL GLES2 KHR; do cp -a "$include/$folder" "$prefix/include/"; done
# GLES3 headers would falsely advertise GLES3 support in Kodi's finder.
install -m 755 "$mali" "$prefix/lib/libMali.so"
for lib in libEGL.so libEGL.so.1 libGLESv2.so libGLESv2.so.2; do
    ln -sfn libMali.so "$prefix/lib/$lib"
done
for module in egl glesv2; do
    if [ "$module" = egl ]; then name=EGL; version=1.4; else name=GLESv2; version=2.0; fi
    cat > "$prefix/lib/pkgconfig/$module.pc" <<PC
prefix=$prefix
libdir=\${prefix}/lib
includedir=\${prefix}/include
Name: $name
Description: HiSTB vendor Mali fbdev $name
Version: $version
Libs: -L\${libdir} -l$name
Cflags: -I\${includedir}
PC
done
