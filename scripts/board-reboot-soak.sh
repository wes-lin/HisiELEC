#!/bin/bash
# Host-side repeated software-reboot regression for the HisiELEC board.
# Verifies, after every reboot: Kodi autostart, persisted settings,
# Wi-Fi auto-connect, idle display mode and absence of fatal kernel errors.
#
# Usage: board-reboot-soak.sh [cycles] [output-dir] [root@board-ip]
set -uo pipefail

CYCLES=${1:-5}
OUT=${2:-/home/wesl/histb/build/hisielec/logs/$(date +%Y%m%d)/reboot-x${CYCLES}}
TARGET=${3:-root@192.168.5.28}
KEY=${SSH_KEY:-$HOME/.ssh/id_ed25519_hisielec}
IFACE=${WIFI_IFACE:-wlx38839a920642}
EXPECT_IP=${WIFI_EXPECT_IP:-192.168.5.16}
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=accept-new -i "$KEY")

mkdir -p "$OUT"

log() { printf '%s %s\n' "$(date '+%F %T')" "$*" | tee -a "$OUT/run.log"; }
ssh_run() { ssh "${SSH_OPTS[@]}" "$TARGET" "$@"; }

wait_ssh_down() {
    local deadline=$((SECONDS + 90))
    while [ "$SECONDS" -lt "$deadline" ]; do
        if ! ssh "${SSH_OPTS[@]}" -o ConnectTimeout=3 "$TARGET" true >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    return 1
}

wait_ssh_up() {
    local deadline=$((SECONDS + 300))
    while [ "$SECONDS" -lt "$deadline" ]; do
        if ssh "${SSH_OPTS[@]}" -o ConnectTimeout=3 "$TARGET" true >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    return 1
}

wait_ready() {
    local deadline=$((SECONDS + 180)) probe
    while [ "$SECONDS" -lt "$deadline" ]; do
        probe=$(ssh_run "p=\$(/opt/hisielec/kodi-control JSONRPC.Ping 2>/dev/null || true); \
s=\$(wpa_cli -i $IFACE status 2>/dev/null | sed -n 's/^wpa_state=//p'); \
ip=\$(ip -4 -o addr show $IFACE 2>/dev/null | awk '{print \$4}'); \
echo \"\$p|\$s|\$ip\"" 2>/dev/null)
        case "$probe" in
            *pong*"COMPLETED"*"$EXPECT_IP"*) return 0 ;;
        esac
        sleep 3
    done
    return 1
}

snapshot() {
    ssh_run "
echo \"collected_at=\$(date -Is)\"
echo \"boot_id=\$(cat /proc/sys/kernel/random/boot_id)\"
echo \"uptime_since=\$(uptime -s)\"
echo \"kernel=\$(uname -r)\"
echo \"kodi_pid=\$(pgrep -x kodi-histb | head -1)\"
echo \"kodi_ping=\$(/opt/hisielec/kodi-control JSONRPC.Ping 2>/dev/null || echo fail)\"
echo \"volume=\$(/opt/hisielec/kodi-control Application.GetProperties '{\"properties\":[\"volume\"]}' 2>/dev/null || echo fail)\"
echo \"audio_device=\$(/opt/hisielec/kodi-control Settings.GetSettingValue '{\"setting\":\"audiooutput.audiodevice\"}' 2>/dev/null || echo fail)\"
echo \"gui_size=\$(cat /sys/class/graphics/fb0/virtual_size 2>/dev/null)\"
echo \"display_mode=\$(sed -n 's/.*Formt\\/DispMode *: *\\([^\\/]*\\).*/\\1/p' /proc/msp/disp1 2>/dev/null)\"
echo \"settings_sha256=\$(sed -E 's#<systemtotaluptime>[0-9]*</systemtotaluptime>#<systemtotaluptime>VOLATILE</systemtotaluptime>#' /var/lib/hisielec/userdata/guisettings.xml 2>/dev/null | sha256sum | awk '{print \$1}')\"
echo \"hisielec_active=\$(systemctl is-active hisielec.service 2>/dev/null)\"
echo \"hisielec_enabled=\$(systemctl is-enabled hisielec.service 2>/dev/null)\"
echo \"hisielec_nrestarts=\$(systemctl show -p NRestarts --value hisielec.service 2>/dev/null)\"
echo \"wifi_service=\$(systemctl is-active hisielec-wifi.service 2>/dev/null)\"
echo \"watchdog_timer=\$(systemctl is-active hisielec-wifi-watchdog.timer 2>/dev/null)\"
echo \"wpa_state=\$(wpa_cli -i $IFACE status 2>/dev/null | sed -n 's/^wpa_state=//p')\"
echo \"wifi_ipv4=\$(ip -4 -o addr show $IFACE 2>/dev/null | awk '{print \$4}')\"
echo \"wifi_gateway_ping=\$(ping -I $IFACE -c 2 -W 2 -q 192.168.5.1 2>/dev/null | awk -F', ' '/packet loss/{print \$3}')\"
echo \"cma_free_kb=\$(awk '/^CmaFree:/{print \$2}' /proc/meminfo)\"
echo \"mem_available_kb=\$(awk '/^MemAvailable:/{print \$2}' /proc/meminfo)\"
echo \"failed_units=\$(systemctl --failed --no-legend 2>/dev/null | wc -l)\"
echo \"dmesg_fatal=\$(dmesg 2>/dev/null | grep -Eic 'BUG:|Oops|Call trace|Out of memory|oom-kill|segfault' || true)\"
"
}

val() { sed -n "s/^$1=//p" "$2" | head -1; }

log "cycles=$CYCLES target=$TARGET output=$OUT"
snapshot >"$OUT/baseline.txt" 2>&1
ssh_run "cat /var/lib/hisielec/userdata/guisettings.xml" >"$OUT/guisettings-baseline.xml" 2>/dev/null
BASE_BOOT=$(val boot_id "$OUT/baseline.txt")
BASE_HASH=$(val settings_sha256 "$OUT/baseline.txt")
BASE_VOLUME=$(val volume "$OUT/baseline.txt")
BASE_DEVICE=$(val audio_device "$OUT/baseline.txt")
BASE_GUI=$(val gui_size "$OUT/baseline.txt")
log "baseline boot=$BASE_BOOT hash=$BASE_HASH volume=$BASE_VOLUME gui=$BASE_GUI"

printf 'cycle\tboot_id\tdisplay\twpa\tip\tkodi\tsettings\tvolume\tfatal\tfailed\tresult\n' >"$OUT/summary.tsv"
PREV_BOOT=$BASE_BOOT
FAIL=0

for i in $(seq 1 "$CYCLES"); do
    log "--- cycle $i/$CYCLES pre-snapshot ---"
    snapshot >"$OUT/cycle-$i-pre.txt" 2>&1
    ssh_run "cat /var/lib/hisielec/userdata/guisettings.xml" >"$OUT/guisettings-$i-pre.xml" 2>/dev/null

    log "cycle $i: requesting software reboot"
    ssh_run "sync; systemctl reboot" >/dev/null 2>&1 || true

    if ! wait_ssh_down; then
        log "cycle $i: FAIL - SSH did not go down"
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
            "$i" "-" "-" "-" "-" "-" "-" "-" "-" "-" "FAIL-ssh-down" >>"$OUT/summary.tsv"
        FAIL=1
        break
    fi
    if ! wait_ssh_up; then
        log "cycle $i: FAIL - SSH did not return within 300s (manual check required)"
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
            "$i" "-" "-" "-" "-" "-" "-" "-" "-" "-" "FAIL-ssh-up" >>"$OUT/summary.tsv"
        FAIL=1
        break
    fi
    log "cycle $i: SSH back, waiting for Kodi + Wi-Fi"
    if ! wait_ready; then
        log "cycle $i: WARN - readiness not reached within 180s, collecting snapshot anyway"
    fi
    sleep 2

    snapshot >"$OUT/cycle-$i-post.txt" 2>&1
    ssh_run "cat /var/lib/hisielec/userdata/guisettings.xml" >"$OUT/guisettings-$i-post.xml" 2>/dev/null
    ssh_run "dmesg" >"$OUT/dmesg-$i.log" 2>/dev/null
    ssh_run "journalctl -b -p 3 --no-pager" >"$OUT/journal-err-$i.log" 2>/dev/null

    POST_BOOT=$(val boot_id "$OUT/cycle-$i-post.txt")
    MODE=$(val display_mode "$OUT/cycle-$i-post.txt")
    WPA=$(val wpa_state "$OUT/cycle-$i-post.txt")
    IP=$(val wifi_ipv4 "$OUT/cycle-$i-post.txt")
    PING=$(val kodi_ping "$OUT/cycle-$i-post.txt")
    HASH=$(val settings_sha256 "$OUT/cycle-$i-post.txt")
    VOL=$(val volume "$OUT/cycle-$i-post.txt")
    FATAL=$(val dmesg_fatal "$OUT/cycle-$i-post.txt")
    FAILED=$(val failed_units "$OUT/cycle-$i-post.txt")
    ACTIVE=$(val hisielec_active "$OUT/cycle-$i-post.txt")
    WIFISVC=$(val wifi_service "$OUT/cycle-$i-post.txt")

    RESULT=PASS
    [ "$POST_BOOT" = "$PREV_BOOT" ] && RESULT="FAIL-bootid"
    [ "$ACTIVE" != "active" ] && RESULT="FAIL-kodi-service"
    case "$PING" in *pong*) ;; *) RESULT="FAIL-kodi-rpc" ;; esac
    [ "$MODE" != "1080p60" ] && RESULT="FAIL-display"
    [ "$WPA" != "COMPLETED" ] && RESULT="FAIL-wifi-state"
    case "$IP" in "$EXPECT_IP"/*) ;; *) RESULT="FAIL-wifi-ip" ;; esac
    [ "$WIFISVC" != "active" ] && RESULT="FAIL-wifi-service"
    [ "$HASH" != "$BASE_HASH" ] && RESULT="FAIL-settings-hash"
    [ "$VOL" != "$BASE_VOLUME" ] && RESULT="FAIL-volume"
    [ "$FATAL" != "0" ] && RESULT="FAIL-kernel-fatal"
    [ "$FAILED" != "0" ] && RESULT="FAIL-failed-units"

    log "cycle $i: boot=$POST_BOOT mode=$MODE wifi=$WPA ip=$IP kodi=$PING settings=$HASH fatal=$FATAL failed=$FAILED -> $RESULT"
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$i" "$POST_BOOT" "$MODE" "$WPA" "$IP" "$PING" "$HASH" "$VOL" "$FATAL" "$FAILED" "$RESULT" >>"$OUT/summary.tsv"
    [ "$RESULT" = PASS ] || FAIL=1
    PREV_BOOT=$POST_BOOT
done

if [ "$FAIL" -eq 0 ]; then
    log "RESULT: PASS ($CYCLES/$CYCLES cycles)"
else
    log "RESULT: FAIL (see $OUT/summary.tsv)"
fi
column -t -s $'\t' "$OUT/summary.tsv" 2>/dev/null | tee -a "$OUT/run.log" || cat "$OUT/summary.tsv"
exit "$FAIL"
