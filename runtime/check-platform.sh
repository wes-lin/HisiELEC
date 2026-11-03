#!/bin/sh
# Read-only preflight; safe before starting Kodi or loading GPU modules.
set -u
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
failures=0
check() {
    label=$1
    shift
    if "$@"; then printf 'OK   %s\n' "$label"; else printf 'FAIL %s\n' "$label"; failures=$((failures + 1)); fi
}
printf 'Kernel: %s\n' "$(uname -r)"
check 'matching prototype kernel' test "$(uname -r)" = "$(cat "$base/modules/kernel-release.txt")"
check 'framebuffer' test -c /dev/fb0
check 'ALSA PCM' test -c /dev/snd/pcmC0D0p
check 'ALSA configuration' test -f /usr/share/alsa/alsa.conf
check 'XKB data' test -d /usr/share/X11/xkb
check 'Compose data' test -f /usr/share/X11/locale/compose.dir
check 'system fonts' test -d /usr/share/fonts
check 'Mali device tree' sh -c 'find /sys/firmware/devicetree/base -name "gpu@9200000" -print | grep -q .'
check 'Debian media service' systemctl is-active --quiet hisilicon-modules.service
printf 'Failures: %s\n' "$failures"
test "$failures" = 0
