#!/usr/bin/env python3
"""Portable Wi-Fi unit for new installs; reuse an existing managed unit if present."""
import argparse
import os
from pathlib import Path
import signal
import subprocess
import time
import importlib.util
spec = importlib.util.spec_from_file_location("network_address", Path(__file__).with_name("network-address.py"))
address = importlib.util.module_from_spec(spec)
spec.loader.exec_module(address)

p = argparse.ArgumentParser()
p.add_argument('-i', required=True)
p.add_argument('-c', required=True)
a = p.parse_args()
if not (Path('/sys/class/net') / a.i / 'wireless').is_dir():
    raise SystemExit('Refusing to manage a non-wireless interface')
env = {k: v for k, v in os.environ.items() if k not in {'LD_LIBRARY_PATH', 'PYTHONHOME'}}
env['IF_METRIC'] = '600'
stopping = False


def stop(*_):
    global stopping
    stopping = True


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
subprocess.run(['ip', 'link', 'set', a.i, 'up'], env=env, check=True)
wpa = subprocess.Popen(['/usr/sbin/wpa_supplicant', '-i', a.i, '-c', a.c], env=env)
dhcp = None
configured = False
try:
    while not stopping:
        if wpa.poll() is not None:
            raise RuntimeError('Wireless authenticator stopped')
        if not configured:
            state = subprocess.run(['wpa_cli', '-i', a.i, 'status'], env=env,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
            if 'wpa_state=COMPLETED' in state.stdout:
                data = address.profile(a.i, address.current_ssid(a.i))
                if data['method'] == 'static':
                    address.static(a.i, data)
                    configured = True
                    continue
                dhcp = subprocess.Popen(['/usr/sbin/dhclient', '-4', '-d',
                    '-sf', '/opt/hisielec/network-dhcp-hook',
                    '-pf', '/run/hisielec-ui-dhclient.pid',
                    '-lf', '/var/lib/dhcp/hisielec-ui.leases', a.i], env=env)
                configured = True
        elif dhcp is not None and dhcp.poll() is not None:
            raise RuntimeError('Wireless address client stopped')
        time.sleep(1)
finally:
    for child in [dhcp, wpa]:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
    try:
        address.dns(a.i, [])
    except (OSError, RuntimeError, subprocess.SubprocessError):
        pass  # A different DNS manager must not prevent interface cleanup.
    subprocess.run(['ip', 'route', 'flush', 'dev', a.i], env=env)
    subprocess.run(['ip', '-4', 'address', 'flush', 'dev', a.i], env=env)
