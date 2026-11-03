#!/bin/bash
# Run a 30-minute Wi-Fi load + hardware-decode playback observation on the board.
# Usage: board-wifi-load.sh <duration-seconds> <output-dir> <media-file> [interface]
set -uo pipefail

DURATION=${1:-1800}
OUT=${2:?output directory required}
MEDIA=${3:?media file required}
IF=${4:-wlx38839a920642}
DOWNLOAD_URL=${5:-}
DOWNLOAD_IP=${6:-}

mkdir -p "$OUT"
START=$(date +%s)
echo "$START" >"$OUT/start.epoch"
dmesg >"$OUT/dmesg-before.log" 2>/dev/null || true

dump_net() {
    local target=$1
    {
        echo "epoch=$(date +%s)"
        for name in rx_bytes tx_bytes rx_packets tx_packets rx_errors tx_errors \
                    rx_dropped tx_dropped rx_crc_errors multicast; do
            value=$(cat "/sys/class/net/$IF/statistics/$name" 2>/dev/null || echo 0)
            echo "$name=$value"
        done
        echo "eth0_rx_bytes=$(cat /sys/class/net/eth0/statistics/rx_bytes 2>/dev/null || echo 0)"
        echo "eth0_tx_bytes=$(cat /sys/class/net/eth0/statistics/tx_bytes 2>/dev/null || echo 0)"
        iw dev "$IF" link 2>/dev/null | sed 's/^/link: /'
    } >"$target"
}

dump_net "$OUT/net-start.txt"

echo "elapsed_s,epoch,load1,mem_available_kb,cma_free_kb,kodi_rss_kb,wifi_rx_bytes,wifi_tx_bytes,wifi_rx_packets,wifi_tx_packets,wifi_rx_errors,wifi_tx_errors,wifi_rx_dropped,wifi_tx_dropped,eth0_rx_bytes,eth0_tx_bytes,temp_millic,kodi_cpu_jiffies" \
    >"$OUT/samples.csv"

(
    while :; do
        now=$(date +%s)
        elapsed=$((now - START))
        [ "$elapsed" -gt "$DURATION" ] && break
        pid=$(pgrep -x kodi-histb | head -1)
        rss=0
        jiffies=0
        if [ -n "${pid:-}" ]; then
            rss=$(awk '/^VmRSS:/{print $2}' "/proc/$pid/status" 2>/dev/null || echo 0)
            jiffies=$(awk '{print $14 + $15}' "/proc/$pid/stat" 2>/dev/null || echo 0)
        fi
        mem_available=$(awk '/^MemAvailable:/{print $2}' /proc/meminfo 2>/dev/null || echo 0)
        cma_free=$(awk '/^CmaFree:/{print $2}' /proc/meminfo 2>/dev/null || echo 0)
        temp=$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 0)
        load1=$(awk '{print $1}' /proc/loadavg)
        rx_bytes=$(cat "/sys/class/net/$IF/statistics/rx_bytes" 2>/dev/null || echo 0)
        tx_bytes=$(cat "/sys/class/net/$IF/statistics/tx_bytes" 2>/dev/null || echo 0)
        rx_packets=$(cat "/sys/class/net/$IF/statistics/rx_packets" 2>/dev/null || echo 0)
        tx_packets=$(cat "/sys/class/net/$IF/statistics/tx_packets" 2>/dev/null || echo 0)
        rx_errors=$(cat "/sys/class/net/$IF/statistics/rx_errors" 2>/dev/null || echo 0)
        tx_errors=$(cat "/sys/class/net/$IF/statistics/tx_errors" 2>/dev/null || echo 0)
        rx_dropped=$(cat "/sys/class/net/$IF/statistics/rx_dropped" 2>/dev/null || echo 0)
        tx_dropped=$(cat "/sys/class/net/$IF/statistics/tx_dropped" 2>/dev/null || echo 0)
        eth0_rx=$(cat /sys/class/net/eth0/statistics/rx_bytes 2>/dev/null || echo 0)
        eth0_tx=$(cat /sys/class/net/eth0/statistics/tx_bytes 2>/dev/null || echo 0)
        echo "$elapsed,$now,$load1,$mem_available,$cma_free,$rss,$rx_bytes,$tx_bytes,$rx_packets,$tx_packets,$rx_errors,$tx_errors,$rx_dropped,$tx_dropped,$eth0_rx,$eth0_tx,$temp,$jiffies" \
            >>"$OUT/samples.csv"
        sleep 30
    done
) &
SAMPLER=$!

ping -I "$IF" -i 1 -c $((DURATION + 2)) 192.168.5.1 >"$OUT/ping-gateway.log" 2>&1 &
PING_GW=$!
ping -I "$IF" -i 1 -c $((DURATION + 2)) 223.5.5.5 >"$OUT/ping-public.log" 2>&1 &
PING_PUB=$!

DOWNLOADER=
if [ -n "$DOWNLOAD_URL" ]; then
    if [ -n "$DOWNLOAD_IP" ]; then
        ip route replace "$DOWNLOAD_IP/32" via 192.168.5.1 dev "$IF"
        ip route get "$DOWNLOAD_IP" >"$OUT/download-route.txt" 2>&1
    fi
    (
        while :; do
            remaining=$((START + DURATION - $(date +%s)))
            [ "$remaining" -le 0 ] && break
            timeout "$remaining" wget --no-proxy --no-check-certificate \
                --bind-address=192.168.5.16 -T 20 -O /dev/null "$DOWNLOAD_URL" \
                >>"$OUT/download.log" 2>&1 || true
        done
    ) &
    DOWNLOADER=$!
fi

/opt/hisielec/bin/python3.11 /root/hisielec-deploy/board-film-soak.py \
    "$MEDIA" --output "$OUT/playback" --interval 30 >"$OUT/playback.log" 2>&1 &
PLAYER=$!
echo "$PLAYER" >"$OUT/playback.pid"
echo "started $START duration=$DURATION media=$MEDIA download_url=$DOWNLOAD_URL download_ip=$DOWNLOAD_IP" >"$OUT/info.txt"

while [ $(( $(date +%s) - START )) -lt "$DURATION" ]; do
    if ! kill -0 "$PLAYER" 2>/dev/null; then
        echo "player exited early" >>"$OUT/status.txt"
        break
    fi
    sleep 5
done

kill -TERM "$PLAYER" 2>/dev/null || true
wait "$PLAYER" 2>/dev/null
echo "player_exit=$?" >>"$OUT/status.txt"
kill "$SAMPLER" "$PING_GW" "$PING_PUB" 2>/dev/null || true
wait "$SAMPLER" "$PING_GW" "$PING_PUB" 2>/dev/null || true
if [ -n "${DOWNLOADER:-}" ]; then
    kill "$DOWNLOADER" 2>/dev/null || true
    wait "$DOWNLOADER" 2>/dev/null || true
fi
if [ -n "$DOWNLOAD_IP" ]; then
    ip route del "$DOWNLOAD_IP/32" 2>/dev/null || true
fi

END=$(date +%s)
echo "$END" >"$OUT/end.epoch"
dump_net "$OUT/net-end.txt"
dmesg >"$OUT/dmesg-after.log" 2>/dev/null || true
{
    echo "=== gateway ping ==="
    tail -2 "$OUT/ping-gateway.log"
    echo "=== public ping ==="
    tail -2 "$OUT/ping-public.log"
    echo "=== download tail ==="
    tail -3 "$OUT/download.log" 2>/dev/null || echo "no download log"
    echo "=== playback result ==="
    cat "$OUT/playback/result.json" 2>/dev/null || echo "no result"
} >"$OUT/summary.txt"
echo "finished elapsed=$((END - START))s"
