#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-env.sh"
out="$HISIELEC_WORK/native-video"
mkdir -p "$out"
cd "$HISIELEC_SDK"
cc="$HISIELEC_SDK/tools/linux/toolchains/aarch64-histbv100-linux/bin/aarch64-histbv100-linux-gcc"
libs="$HISIELEC_SDK/out/hi3798mv200/hi3798mv2dmo/lib64/share"
flags=(-O2 -g -fPIC -Wall -Wextra -D_GNU_SOURCE -DCHIP_TYPE_hi3798mv200
    -DHI_VDEC_USERDATA_CC_SUPPORT=1 -DHI_VDEC_USERDATA_CC_BUFSIZE=0xC000
    -DHI_VDEC_DFS_SUPPORT=1 -DHI_VDEC_REG_CODEC_SUPPORT=1 -DHI_VDEC_MJPEG_SUPPORT=0
    -I source/common/include -I source/common/api/include -I source/common/drv/include
    -I source/msp/include -I source/msp/api/include -I source/msp/drv/include
    -I source/msp/drv/vdec/vdec_v2.0 -I source/msp/drv/vfmw/vfmw_v5.0/adapter
    -I out/hi3798mv200/hi3798mv2dmo/include)
for name in hi_codec mpi_vdec_adapter mpi_vdec; do
    "$cc" "${flags[@]}" -c "source/msp/api/vdec/vdec_v2.0/$name.c" -o "$out/$name.o"
done
"$cc" "${flags[@]}" -c "$HISIELEC_ROOT/native/histb-video.c" -o "$out/histb-video.o"
"$cc" "${flags[@]}" -I source/msp/drv/hdmi/hdmi_2_0 \
    -c "$HISIELEC_ROOT/native/histb-display.c" -o "$out/histb-display.o"
"$cc" -shared -Wl,-Bsymbolic-functions -Wl,-soname,libhisielec-video.so \
    "$out/histb-video.o" "$out/histb-display.o" "$out/hi_codec.o" "$out/mpi_vdec_adapter.o" "$out/mpi_vdec.o" \
    -L "$libs" -Wl,--no-as-needed -lhi_msp -lhi_common -ljpeg -lpthread -ldl -lrt -lm \
    -o "$out/libhisielec-video.so"
"$cc" -O2 -I "$HISIELEC_ROOT/native" "$HISIELEC_ROOT/native/display-probe.c" \
    -L "$out" -lhisielec-video -Wl,--allow-shlib-undefined -o "$out/display-probe"
