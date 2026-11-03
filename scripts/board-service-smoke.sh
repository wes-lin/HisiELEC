#!/bin/bash
# Board-side service lifecycle and persistent-setting smoke test.
set -euo pipefail
control=/opt/hisielec/kodi-control
expected_volume=$("$control" Application.GetProperties '{"properties":["volume"]}')
expected_device=$("$control" Settings.GetSettingValue '{"setting":"audiooutput.audiodevice"}')
case "$expected_device" in *'ALSA:sysdefault:CARD=HISIAIAO'*) ;; *) echo "$expected_device"; exit 1;; esac
printf 'Settings before restart: %s\n' "$expected_volume"
# Reserve the three permitted starts for this deliberate lifecycle test;
# earlier development restarts may already have consumed the rate limit.
systemctl reset-failed hisielec.service
for round in 1 2 3; do
    systemctl stop hisielec.service
    test "$(systemctl show hisielec.service -p ExecMainStatus --value)" = 0
    systemctl start hisielec.service
    ready=no
    for attempt in $(seq 1 30); do
        if "$control" JSONRPC.Ping >/dev/null 2>&1; then ready=yes; break; fi
        sleep 1
    done
    test "$ready" = yes
    test "$(cat /sys/class/graphics/fb0/virtual_size)" = "${HISIELEC_EXPECT_GUI_SIZE:-1920,2160}"
    volume=$("$control" Application.GetProperties '{"properties":["volume"]}')
    device=$("$control" Settings.GetSettingValue '{"setting":"audiooutput.audiodevice"}')
    test "$volume" = "$expected_volume" || { echo "$volume"; exit 1; }
    test "$device" = "$expected_device" || { echo "$device"; exit 1; }
    printf 'Round %s: start/stop PASS; GUI size, volume and ALSA device persisted\n' "$round"
done
echo 'PASS: three service cycles; Kodi remains running'
