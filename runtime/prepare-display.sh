#!/bin/sh
# Run after media modules, before Kodi owns fb0. No HDMI timing changes.
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export LD_LIBRARY_PATH="$base/lib" PYTHONHOME="$base"
mode=$("$base/bin/python3.11" "$base/gui-mode.py" /var/lib/hisielec/userdata/guisettings.xml)
exec "$base/fb-startup" mode "$mode"
