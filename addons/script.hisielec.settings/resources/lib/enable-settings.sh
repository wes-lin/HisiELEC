#!/bin/sh
# Enable only our bundled settings add-on once Kodi's local RPC is ready.
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
test -f "$base/share/kodi/addons/script.hisielec.settings/addon.xml" || exit 0
for attempt in $(seq 1 20); do
    if timeout 2 "$base/kodi-control" Addons.SetAddonEnabled '{"addonid":"script.hisielec.settings","enabled":true}' 2>/dev/null | grep -q '"result": "OK"'; then exit 0; fi
    sleep 1
done
exit 0
