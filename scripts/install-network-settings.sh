#!/bin/bash
# Install settings and the owned Wi-Fi adapter; Ethernet remains managed by Debian.
set -euo pipefail
project=$(cd -- "$(dirname -- "$0")/.." && pwd)
app=${1:-/opt/hisielec}
[[ $(id -u) = 0 && -x "$app/bin/python3.11" ]] || exit 1
lib="$project/addons/script.hisielec.settings/resources/lib"
install -m755 "$lib/network-service" "$app/network-service"
install -m644 "$lib/network-service.py" "$app/network-service.py"
install -m644 "$lib/network-address.py" "$app/network-address.py"
install -m755 "$lib/network-dhcp-hook" "$app/network-dhcp-hook"
install -m755 "$lib/kodi-temperature" "$app/kodi-temperature"
install -m644 "$lib/configure-kodi-defaults.py" "$app/configure-kodi-defaults.py"
install -m755 "$project/runtime/kodi-session.sh" "$app/kodi-session.sh"
mkdir -p "$app/share/kodi/addons/script.hisielec.settings"
cp -a "$project/addons/script.hisielec.settings/." "$app/share/kodi/addons/script.hisielec.settings/"
LD_LIBRARY_PATH="$app/lib" PYTHONHOME="$app" "$app/bin/python3.11" "$project/scripts/configure-bookworm-skin.py" "$app"
install -m755 "$lib/enable-settings.sh" "$app/enable-settings.sh"
# The settings backends run as a small daemon so the window does not spawn an
# interpreter per click.  Its socket is private to root.
if [[ -d /run/systemd/system ]]; then
    sed "s|@APP@|$app|g" "$project/runtime/hisielec-settings.service" \
        > /etc/systemd/system/hisielec-settings.service
    chmod 644 /etc/systemd/system/hisielec-settings.service
    systemctl daemon-reload
    systemctl enable hisielec-settings.service
    systemctl restart hisielec-settings.service
fi
if systemctl cat hisielec-wifi.service >/dev/null 2>&1; then
    LD_LIBRARY_PATH="$app/lib" PYTHONHOME="$app" "$app/bin/python3.11" "$project/scripts/upgrade-network-service.py" "$app"
fi
echo 'Settings installed; restart Kodi while idle to discover the add-on.'
