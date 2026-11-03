#!/bin/sh
# Restart only when Kodi explicitly requests an application restart (exit 65).
# Crashes still reach systemd and its normal restart/rate-limit policy.
set -u
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
pid=
stop() {
    trap - HUP INT TERM
    if [ -n "$pid" ]; then
        kill -TERM "$pid" 2>/dev/null || :
        wait "$pid" || :
    fi
    exit "$1"
}
trap 'stop 0' TERM
trap 'stop 129' HUP
trap 'stop 130' INT
while :; do
    "$base/kodi-session.sh" "$@" &
    pid=$!
    wait "$pid"
    status=$?
    pid=
    [ "$status" = 65 ] || exit "$status"
done
