#!/bin/sh
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
expected=$(cat "$base/modules/kernel-release.txt")
[ "$(uname -r)" = "$expected" ] || { echo 'Kernel release differs from the tested prototype' >&2; exit 1; }
test -c /dev/fb0 || { echo 'Verified display stack must be initialized first' >&2; exit 1; }
load() {
    module=$1
    file=$2
    if [ ! -d "/sys/module/$module" ]; then insmod "$base/modules/$file"; fi
}
# Debian's boot service owns the matching media modules.
for module in hi_adsp hi_aiao hi_adec hi_vfmw hi_vpss hi_vdec; do
    if [ ! -d "/sys/module/$module" ]; then modprobe "$module"; fi
done
if [ ! -d /sys/firmware/devicetree/base/soc/gpu@9200000 ] && \
   ! find /sys/firmware/devicetree/base -name 'gpu@9200000' -print | grep -q .; then
    echo 'Kernel device tree has no Mali GPU node; use the matching HisiELEC kernel candidate' >&2
    exit 1
fi
load hi3798mv200_gpu_regulator hi3798mv200-gpu-regulator.ko
load clk_hi3798mv200_gpu clk-hi3798mv200-gpu.ko
load mali mali.ko
test -c /dev/mali || { echo 'GPU platform probe did not produce /dev/mali' >&2; exit 1; }
