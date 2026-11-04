#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Enter display standby after Kodi exits cleanly (user chose Exit / Quit).
#
# systemd runs this from ExecStopPost and injects EXIT_CODE/EXIT_STATUS.
# A crash (signal, non-zero status) must keep the picture on so the Restart=
# policy can bring Kodi back and the failure stays visible.
set -u

if [ "${EXIT_CODE:-}" != "exited" ] || [ "${EXIT_STATUS:-}" != "0" ]; then
    echo "hisielec-standby: Kodi ended with ${EXIT_CODE:-?}/${EXIT_STATUS:-?}; keeping display" >&2
    exit 0
fi

# Flag first: a power key arriving while the ioctl runs must still wake us.
: > /run/hisielec-standby
# Order matters: the layer must be parked while the link is still up, because
# the panel freezes on its last scanned frame once TMDS is cut.  screen off also
# stops the fbcon cursor, blanks both pages and then hides the layer.
/opt/hisielec/hisielec-hdmi screen off
# signal off parks the driver's HPD event thread and then powers the TMDS PHY
# down: the TV reports "no signal" instead of holding a black picture, and the
# hotplug pulse that follows cannot restart the output.
/opt/hisielec/hisielec-hdmi signal off
