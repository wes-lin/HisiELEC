#!/usr/bin/env python3
"""Upgrade only HisiELEC's owned Wi-Fi unit; retain credentials and enablement."""
import importlib.util
from pathlib import Path
import subprocess
import sys

app = Path(sys.argv[1] if len(sys.argv) > 1 else '/opt/hisielec')
addon_lib = app / 'share/kodi/addons/script.hisielec.settings/resources/lib'
spec = importlib.util.spec_from_file_location('settings', addon_lib / 'network-settings.py')
settings = importlib.util.module_from_spec(spec)
spec.loader.exec_module(settings)
iface = settings.interface()
settings.ensure_service(iface)
conf = settings.config_path()
unit = Path('/etc/systemd/system/hisielec-wifi.service')
old = unit.read_text()
if '/opt/hisielec/network-service' in old:
    print('Service already supports address profiles')
    raise SystemExit(0)
if 'HisiELEC Wi-Fi' not in old or '/usr/sbin/wpa_supplicant' not in old:
    raise SystemExit('Refusing to replace a service not owned by HisiELEC')
backup = unit.with_name('hisielec-wifi.service.before-ipv4')
if not backup.exists():
    backup.write_text(old)
active = settings.run('systemctl', 'is-active', settings.SERVICE, check=False) == 'active'
settings.watchdog('stop')
settings.run('systemctl', 'stop', settings.SERVICE, timeout=30)
try:
    # Remove only this interface's old DHCP state before replacing its runner.
    settings.run('ip', '-4', 'route', 'flush', 'dev', iface)
    settings.run('ip', '-4', 'address', 'flush', 'dev', iface)
    unit.unlink()
    settings.run('systemctl', 'daemon-reload')
    settings.ensure_service(iface)
    text = unit.read_text().replace('/etc/wpa_supplicant/hisielec.conf', str(conf))
    unit.write_text(text)
    settings.run('systemctl', 'daemon-reload')
    if active:
        settings.main(dict(action='reconnect'))
    print('Upgraded owned Wi-Fi unit; original unit backed up; Ethernet unchanged')
except BaseException:
    unit.write_text(old)
    settings.run('systemctl', 'daemon-reload', check=False)
    if active:
        settings.run('systemctl', 'start', '--no-block', settings.SERVICE, check=False)
        settings.watchdog('start')
    raise
