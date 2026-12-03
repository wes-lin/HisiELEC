#!/bin/bash
# Board-side preparation only: preserve the running kernel and boot partition.
set -euo pipefail
[[ $(id -u) = 0 && $# = 1 ]] || { echo "Usage (root): $0 KERNEL_CANDIDATE_DIRECTORY" >&2; exit 2; }
candidate=$(realpath "$1")
cd "$candidate"
sha256sum -c SHA256SUMS
release=$(cat kernel-release.txt)
# All systems consume the common SDK release.
[[ $release =~ ^6\.12\.0-[0-9]{8}$ ]] || exit 1
[[ $(uname -r) != "$release" ]] || { echo 'Refusing to replace modules for the running kernel' >&2; exit 1; }
destination="/usr/lib/modules/$release"
[[ ! -e "$destination" ]] || { echo "Already staged: $destination" >&2; exit 1; }
mkdir -p "$destination/kernel/drivers/histb612"
cp modules/*.ko "$destination/kernel/drivers/histb612/"
mkdir -p "$destination/kernel/drivers/histb-gpu"
cp gpu/*.ko "$destination/kernel/drivers/histb-gpu/"
cp -a firmware/. /lib/firmware/
cp -a in-tree/. "$destination/kernel/"
cp modules.builtin modules.builtin.modinfo modules.order "$destination/"
depmod -a "$release"
mkdir -p "/boot/hisielec/$release"
cp hi_kernel.bin kernel.config System.map hi3798mv200-hisielec.dtb candidate.json SHA256SUMS "/boot/hisielec/$release/"
cp emmc_bootargs.txt bootargs.bin "/boot/hisielec/$release/"
echo "Staged $release. Running kernel and eMMC boot partition are unchanged."
