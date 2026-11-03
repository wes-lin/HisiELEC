#!/bin/bash
# Install the persistent Wi-Fi stack on the board (systemd + disconnect watchdog).
# Run as root on the board. The WPA configuration is referenced, never copied,
# so the private hotspot credential stays in /etc/wpa_supplicant and is not
# written into this repository.
set -euo pipefail

IFACE=${1:-wlx38839a920642}
CONF=${2:-/etc/wpa_supplicant/hisielec-wifi-test.conf}
DHCP_HOOK=${3:-/root/hisielec-deploy/wifi-dhcp-hook.sh}

[ "$(id -u)" -eq 0 ] || { echo "must run as root" >&2; exit 1; }
[ -f "$CONF" ] || { echo "missing WPA config: $CONF" >&2; exit 1; }
[ -x "$DHCP_HOOK" ] || { echo "missing DHCP hook: $DHCP_HOOK" >&2; exit 1; }
[ -e "/sys/class/net/$IFACE" ] || { echo "missing interface: $IFACE" >&2; exit 1; }

if pgrep -f "wpa_supplicant -B -i $IFACE" >/dev/null 2>&1; then
    echo "manual supplicant is running; stop it before installing the service" >&2
    exit 1
fi

mkdir -p /var/log/hisielec
chmod 600 "$CONF"

cat >/etc/systemd/system/hisielec-wifi.service <<EOF
[Unit]
Description=HisiELEC Wi-Fi (wpa_supplicant + DHCP)
After=systemd-udevd.service
Wants=network-pre.target
Before=network-online.target

[Service]
Type=simple
Environment=IFACE=$IFACE
ExecStartPre=/bin/sh -c 'for i in \$(seq 1 60); do [ -e /sys/class/net/\$IFACE ] && exit 0; sleep 1; done; exit 1'
ExecStartPre=-/bin/sh -c '[ -f /run/hisielec-wifi-dhclient.pid ] && kill \$(cat /run/hisielec-wifi-dhclient.pid) 2>/dev/null; rm -f /run/hisielec-wifi-dhclient.pid; true'
ExecStart=/usr/sbin/wpa_supplicant -i \${IFACE} -c $CONF -f /var/log/hisielec/wifi.log
ExecStartPost=-/bin/sh -c 'for i in \$(seq 1 60); do wpa_cli -i \$IFACE status 2>/dev/null | grep -q wpa_state=COMPLETED && exit 0; sleep 1; done; exit 0'
ExecStartPost=-/usr/sbin/dhclient -4 -1 -sf $DHCP_HOOK -pf /run/hisielec-wifi-dhclient.pid -lf /var/lib/dhcp/hisielec-wifi-test.leases \${IFACE}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

cat >/usr/local/sbin/hisielec-wifi-watchdog.sh <<EOF
#!/bin/sh
IF=$IFACE
STATE=\$(wpa_cli -i "\$IF" status 2>/dev/null | sed -n 's/^wpa_state=//p')
if [ "\$STATE" = "COMPLETED" ]; then
    rm -f /run/hisielec-wifi-watchdog.count
    exit 0
fi
COUNT=\$(cat /run/hisielec-wifi-watchdog.count 2>/dev/null || echo 0)
COUNT=\$((COUNT + 1))
echo "\$COUNT" > /run/hisielec-wifi-watchdog.count
logger -t hisielec-wifi-watchdog "state=\${STATE:-unknown} consecutive=\$COUNT" 2>/dev/null || true
if [ "\$COUNT" -ge 2 ]; then
    rm -f /run/hisielec-wifi-watchdog.count
    wpa_cli -i "\$IF" reconnect >/dev/null 2>&1 || true
    sleep 5
    STATE2=\$(wpa_cli -i "\$IF" status 2>/dev/null | sed -n 's/^wpa_state=//p')
    if [ "\$STATE2" != "COMPLETED" ]; then
        logger -t hisielec-wifi-watchdog "reconnect failed, restarting hisielec-wifi" 2>/dev/null || true
        systemctl restart hisielec-wifi.service
    fi
fi
exit 0
EOF
chmod 755 /usr/local/sbin/hisielec-wifi-watchdog.sh

cat >/etc/systemd/system/hisielec-wifi-watchdog.service <<'EOF'
[Unit]
Description=HisiELEC Wi-Fi disconnect watchdog
After=hisielec-wifi.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/hisielec-wifi-watchdog.sh
EOF

cat >/etc/systemd/system/hisielec-wifi-watchdog.timer <<'EOF'
[Unit]
Description=Run HisiELEC Wi-Fi watchdog every 15s

[Timer]
OnBootSec=45s
OnUnitActiveSec=15s
AccuracySec=1s

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable hisielec-wifi.service hisielec-wifi-watchdog.timer
if systemctl is-active --quiet hisielec-wifi.service; then
    echo "hisielec-wifi.service already active; watchdog timer (re)started"
else
    systemctl start hisielec-wifi.service
fi
systemctl restart hisielec-wifi-watchdog.timer
systemctl --no-pager --no-legend is-enabled hisielec-wifi.service hisielec-wifi-watchdog.timer
