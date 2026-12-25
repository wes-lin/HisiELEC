#!/usr/bin/env python3
"""Check the rootfs-level product defaults that the application package cannot own.

check-product-defaults.py validates the packaged Kodi application; this script
validates the image overlay around it. They are separate because
package-prototype.py produces only the application tree (no /etc), while
assemble-image.sh also owns systemd units, logind and the sleep policy.
"""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('overlay', type=Path, help='prepared image overlay root')
a = p.parse_args()
root = a.overlay

# The bundled remote is a USB 2.4G dongle. Its HID nodes deliver keys, but the
# platform provides no working hardware wakeup path, so a real S3 suspend
# strands the box with no way back except cutting power. Kodi decides whether to
# offer its Suspend entry from logind's CanSuspend, so the policy must stay off.
sleepconf = root / 'etc/systemd/sleep.conf.d/50-hisielec-no-suspend.conf'
assert sleepconf.is_file(), 'suspend must stay disabled for this board'
sleep_text = sleepconf.read_text(encoding='utf-8')
assert 'AllowSuspend=no' in sleep_text, 'AllowSuspend=no is required'
# Match the directive exactly: "no" is a prefix of "nob", so a substring test
# would always trip on the required value itself.
for line in sleep_text.splitlines():
    assert line.strip() != 'AllowSuspend=nob', \
        'AllowSuspend=nob still permits root-level suspend'

# logind must not act on the remote power key itself: hisielec-powerd owns it
# while the display is in standby, and logind would otherwise power the box off.
logind = root / 'etc/systemd/logind.conf.d/50-hisielec-power.conf'
assert logind.is_file(), 'power-key logind override missing'
logind_text = logind.read_text(encoding='utf-8')
for line in ('HandlePowerKey=ignore', 'HandlePowerKeyLongPress=ignore',
             'HandleSuspendKey=ignore', 'HandleSuspendKeyLongPress=ignore'):
    assert line in logind_text, 'logind override lost ' + line

# The units that make display standby reachable at all.
units = root / 'etc/systemd/system'
for name in ('hisielec.service', 'hisielec-display.service',
             'hisielec-power.service', 'hisielec-settings.service'):
    assert (units / name).is_file(), 'missing unit: ' + name
standby = units / 'hisielec.service'
standby_text = standby.read_text(encoding='utf-8')
assert 'ExecStopPost=/opt/hisielec/hisielec-standby.sh' in standby_text, \
    'clean Kodi exit must enter display standby'
assert 'hisielec-hdmi signal on' in standby_text, \
    'wake path must restore TMDS before Kodi starts'
label = root / 'opt/hisielec/system-switch-label.py'
assert label.is_file(), 'system switch label helper missing'
assert 'SystemSwitchTarget' in label.read_text(encoding='utf-8'), \
    'system switch label helper no longer writes the skin switch target'
session = root / 'opt/hisielec/kodi-session.sh'
assert 'system-switch-label.py' in session.read_text(encoding='utf-8'), \
    'kodi-session must refresh the system switch label before Kodi starts'
for shared in ('usr/sbin/histb-system-switch', 'etc/histb-bootargs-auto.bin',
               'etc/histb-bootargs-force-emmc.bin'):
    assert not (root / shared).exists(), \
        'shared system switch input must come from common packaging, not the overlay: ' + shared

print('Image defaults verified: no real suspend, power key owned by hisielec, '
      'display standby wired to clean Kodi exit, system switch label refreshed')
