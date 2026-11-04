#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
out="$HISIELEC_WORK/startup"
mkdir -p "$out"
cc="$HISIELEC_SDK/tools/linux/toolchains/aarch64-histbv100-linux/bin/aarch64-histbv100-linux-gcc"
libs="$HISIELEC_SDK/out/hi3798mv200/hi3798mv2dmo/lib64/share"
"$cc" -O2 -Wall -Wextra -Werror -I "$HISIELEC_SDK/source/common/include" \
    -I "$HISIELEC_SDK/source/msp/include" -I "$HISIELEC_SDK/source/msp/api/include" \
    -I "$HISIELEC_SDK/source/msp/drv/include" -I "$HISIELEC_SDK/source/msp/drv/hifb/include" \
    "$HISIELEC_ROOT/native/fb-startup.c" -L "$libs" -Wl,--no-as-needed \
    -lhi_msp -lhi_common -ljpeg -lpthread -ldl -lrt -lm -o "$out/fb-startup"
python3 - "$HISIELEC_WORK" <<'PY'
from pathlib import Path
from PIL import Image
import sys
work=Path(sys.argv[1])
source=work/'package/root/histb612-audio-test/hisielec-prototype/share/kodi/media/splash.jpg'
Image.open(source).convert('RGB').save(work/'startup/splash.ppm')
PY
