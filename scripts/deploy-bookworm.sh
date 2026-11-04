#!/bin/bash
# Verify and install a Debian 12 bundle. Never flashes or reboots the board.
set -euo pipefail
project=$(cd -- "$(dirname -- "$0")/.." && pwd)
bundle=$(cd -- "$project/.." && pwd)
check_only=no
install_deps=no
enable=no
while [[ $# -gt 0 ]]; do
    case "$1" in
        --bundle) bundle=$(realpath "$2"); shift 2;;
        --check) check_only=yes; shift;;
        --install-deps) install_deps=yes; shift;;
        --enable) enable=yes; shift;;
        *) echo "Usage: $0 [--bundle DIRECTORY] [--check] [--install-deps] [--enable]" >&2; exit 2;;
    esac
done
[[ $(id -u) = 0 && $(uname -m) = aarch64 ]] || { echo 'Run on the target board as root' >&2; exit 1; }
. /etc/os-release
[[ $ID = debian && $VERSION_ID = 12 ]] || { echo 'Expected Debian 12' >&2; exit 1; }
cd "$bundle"
sha256sum -c SHA256SUMS
for file in hisielec-kodi21.3-bookworm.tar.gz board-support.tar.gz; do
    [[ -f $file ]] || exit 1
done
missing=()
for package in libasound2-data xkb-data libx11-data fonts-dejavu-core fonts-wqy-microhei systemd-timesyncd libstdc++6 libgcc-s1 libatomic1 libsmbclient libnfs13; do
    if [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || :) != 'install ok installed' ]]; then missing+=("$package"); fi
done
if [[ ${#missing[@]} -gt 0 ]]; then
    if [[ $install_deps = yes && $check_only = no ]]; then
        apt-get update
        apt-get install -y --no-install-recommends "${missing[@]}"
    else
        printf 'Missing Debian packages: %s\n' "${missing[*]}" >&2
        exit 1
    fi
fi
stage=$(mktemp -d /var/tmp/hisielec-deploy.XXXXXX)
trap 'rm -rf "$stage"' EXIT
tar xzf board-support.tar.gz -C "$stage"
release=$(cat "$stage/kernel-candidate/kernel-release.txt")
if [[ $(uname -r) != "$release" ]]; then
    if [[ $check_only = no && ! -e /usr/lib/modules/$release ]]; then
        bash "$project/scripts/stage-bookworm-kernel.sh" "$stage/kernel-candidate"
    fi
    echo "Running kernel differs from $release. Candidate prepared; complete the approved kernel switch before deploying Kodi." >&2
    exit 3
fi
image="$stage/kernel-candidate/hi_kernel.bin"
expected=$(sha256sum "$image" | cut -d' ' -f1)
actual=$(head -c "$(stat -c%s "$image")" /dev/mmcblk0p6 | sha256sum | cut -d' ' -f1)
[[ $actual = "$expected" ]] || { echo 'Boot kernel partition differs from the bundle; existing Kodi was not stopped' >&2; exit 3; }
if [[ $check_only = yes ]]; then
    echo "Bundle, dependencies and boot kernel OK: $release"
    exit 0
fi
was_active=no
if systemctl is-active --quiet hisielec.service; then was_active=yes; fi
if systemctl cat hisielec.service >/dev/null 2>&1; then systemctl stop hisielec.service; fi
bash "$project/scripts/install-bookworm.sh" "$bundle/hisielec-kodi21.3-bookworm.tar.gz" "$stage/gpu/modules"
if [[ $enable = yes ]]; then systemctl enable hisielec.service hisielec-power.service; fi
if [[ $was_active = yes || $enable = yes ]]; then
    systemctl start hisielec.service
    ready=no
    for attempt in $(seq 1 30); do
        if /opt/hisielec/kodi-control JSONRPC.Ping >/dev/null 2>&1; then ready=yes; break; fi
        sleep 1
    done
    [[ $ready = yes ]] || { echo 'Kodi did not become ready; inspect journalctl -u hisielec.service' >&2; exit 1; }
fi
echo 'Deployment complete; existing /var/lib/hisielec settings retained.'
