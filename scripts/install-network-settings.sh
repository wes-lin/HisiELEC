#!/bin/bash
# Install settings and the owned Wi-Fi adapter; Ethernet remains managed by Debian.
set -euo pipefail
project=$(cd -- "$(dirname -- "$0")/.." && pwd)
app=${1:-/opt/hisielec}
[[ $(id -u) = 0 && -x "$app/bin/python3.11" ]] || exit 1
install -m755 "$project/runtime/network-settings" "$app/network-settings"
install -m644 "$project/runtime/network-settings.py" "$app/network-settings.py"
install -m755 "$project/runtime/network-service" "$app/network-service"
install -m644 "$project/runtime/network-service.py" "$app/network-service.py"
install -m644 "$project/runtime/network-address.py" "$app/network-address.py"
install -m755 "$project/runtime/network-dhcp-hook" "$app/network-dhcp-hook"
install -m755 "$project/runtime/kodi-temperature" "$app/kodi-temperature"
install -m644 "$project/runtime/configure-temperature.py" "$app/configure-temperature.py"
install -m755 "$project/runtime/kodi-session.sh" "$app/kodi-session.sh"
mkdir -p "$app/share/kodi/addons/script.hisielec.settings"
cp -a "$project/addons/script.hisielec.settings/." "$app/share/kodi/addons/script.hisielec.settings/"
LD_LIBRARY_PATH="$app/lib" PYTHONHOME="$app" "$app/bin/python3.11" "$project/scripts/configure-bookworm-skin.py" "$app"
install -m755 "$project/runtime/enable-settings.sh" "$app/enable-settings.sh"
if systemctl cat hisielec-wifi.service >/dev/null 2>&1; then
    LD_LIBRARY_PATH="$app/lib" PYTHONHOME="$app" "$app/bin/python3.11" "$project/scripts/upgrade-network-service.py" "$app"
fi
echo 'Settings installed; restart Kodi while idle to discover the add-on.'
