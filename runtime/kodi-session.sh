#!/bin/sh
# Isolated prototype launcher. Does not install a service or change system libs.
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
log_root=${HISIELEC_LOG_ROOT:-$base}
mkdir -p "$log_root"
state=$(mktemp -d "$log_root/trial.XXXXXX")
pid=
kodi_data=${HISIELEC_DATA_ROOT:-$base/profile}
cleanup() {
    status=$?
    trap - EXIT HUP INT TERM
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        kill -TERM "$pid" 2>/dev/null || :
        for attempt in 1 2 3 4 5 6 7 8 9 10; do
            kill -0 "$pid" 2>/dev/null || break
            sleep 1
        done
        if kill -0 "$pid" 2>/dev/null; then
            kill -KILL "$pid" 2>/dev/null || :
            status=1
        fi
        wait "$pid" 2>/dev/null || :
    fi
    "$base/fb-mode" restore "$state/framebuffer" || status=1
    if [ -f "$state/consoles" ]; then
        while IFS= read -r console; do printf '1\n' > "$console/bind" || status=1; done < "$state/consoles"
    fi
    printf '%s\n' "$status" > "$state/exit-status"
    exit "$status"
}
"$base/prepare-platform.sh"
test -c /dev/mali && test -c /dev/fb0
test -x "$base/lib/kodi/kodi-histb"
"$base/fb-mode" save "$state/framebuffer"
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
# A requested service stop is successful if cleanup restores the console.
trap 'exit 0' TERM
for console in /sys/class/vtconsole/vtcon*; do
    case "$(cat "$console/name")" in
        *'frame buffer'*)
            if [ "$(cat "$console/bind")" = 1 ]; then
                printf '%s\n' "$console" >> "$state/consoles"
                printf '0\n' > "$console/bind"
            fi ;;
    esac
done
# Set the GUI canvas before Mali maps fb0; cleanup restores the console mode.
# HIFB restores its defaults on the first open: keep the layer open across tools.
exec 9<>/dev/fb0
gui_mode=$(LD_LIBRARY_PATH="$base/lib" PYTHONHOME="$base" "$base/bin/python3.11" \
    "$base/gui-mode.py" "$kodi_data/userdata/guisettings.xml")
"$base/fb-mode" mode "$gui_mode"
unset LD_PRELOAD QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH QML2_IMPORT_PATH
export LD_LIBRARY_PATH="$base/lib"
export KODI_HOME="$base/share/kodi" KODI_BIN_HOME="$base/lib/kodi"
export KODI_BINADDON_PATH="$base/lib/kodi/addons"
export PYTHONHOME="$base" PYTHONPATH="$base/lib/python3.11"
export FONTCONFIG_FILE="$base/etc/fonts/fonts.conf"
export ALSA_CONFIG_PATH=/usr/share/alsa/alsa.conf ALSA_CONFIG_DIR=/usr/share/alsa
export ALSA_PLUGIN_DIR="$base/lib/alsa-lib"
export LANG=C.UTF-8 LC_ALL=C.UTF-8
export XKB_CONFIG_ROOT=/usr/share/X11/xkb
export XLOCALEDIR=/usr/share/X11/locale
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/var/run/dbus/system_bus_socket
export KODI_DATA="$kodi_data" KODI_TEMP="$state/kodi-temp"
mkdir -p "$kodi_data/userdata"
for defaults in "$base"/default-userdata/*.xml; do
    name=$(basename "$defaults")
    if [ ! -f "$kodi_data/userdata/$name" ]; then
        cp "$defaults" "$kodi_data/userdata/$name"
    fi
done
"$base/bin/python3.11" "$base/configure-temperature.py" "$kodi_data/userdata/advancedsettings.xml"
printf 'HisiELEC trial: %s\n' "$state"
printf '%s\n' "$$" > "$state/launcher.pid"
dmesg > "$state/kernel-before.log"
"$base/lib/kodi/kodi-histb" --standalone --windowing=histb --audio-backend=alsa "$@" \
    > "$state/stdout.log" 2> "$state/stderr.log" &
pid=$!
printf '%s\n' "$pid" > "$state/kodi.pid"
set +e
wait "$pid"
status=$?
set -e
pid=
dmesg > "$state/kernel-after.log"
exit "$status"
