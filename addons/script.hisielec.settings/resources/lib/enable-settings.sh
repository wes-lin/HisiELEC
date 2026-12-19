#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Enable the bundled settings add-on once Kodi's RPC is up.
#
# Kodi only enables an add-on through its own database, and a fresh profile
# starts with nothing enabled. The product skin is enabled at the manifest level
# (configure-bookworm-skin.py adds skin.contuary and this add-on to
# system/addon-manifest.xml), so it is enabled before the first skin load. This
# hook is just the runtime backstop for a settings add-on disabled later by the
# user or by an older image.
#
# Estuary stays enabled because Kodi resolves a failed skin load against the
# built-in default skin name.
#
# Seeding the database ahead of time would hard-code Kodi's table definitions,
# which drift between releases; this only flips flags through the same JSON-RPC
# call the GUI makes.
set -u
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
control="$base/kodi-control"
settings=script.hisielec.settings

# Kodi needs a moment after start to create its database and open the RPC port.
attempt=1
while [ "$attempt" -le 40 ]; do
    "$control" JSONRPC.Ping '{}' >/dev/null 2>&1 && break
    [ "$attempt" = 40 ] && exit 0
    attempt=$((attempt + 1))
    sleep 1
done

if "$control" Addons.GetAddonDetails \
    "{\"addonid\":\"$settings\",\"properties\":[\"enabled\"]}" 2>/dev/null \
    | grep -q '"enabled": true'; then
    exit 0
fi
"$control" Addons.SetAddonEnabled "{\"addonid\":\"$settings\",\"enabled\":true}" \
    >/dev/null 2>&1 || true
exit 0
