#!/usr/bin/env python3
"""Check menu resolution changes applied through a Kodi application restart.

Injects Left/Enter into an existing keyboard to accept test confirmations.
This checks libinput integration, not reception from a physical remote.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import codecs
import fcntl
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('keyboard', help='/dev/input/eventN with Left and Enter keys')
a = p.parse_args()


def rpc(method, params=None, timeout=35):
    with socket.create_connection(('127.0.0.1', 9090), timeout=timeout) as connection:
        connection.sendall(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method,
                                      'params': params or {}}).encode())
        decoder = json.JSONDecoder()
        utf8 = codecs.getincrementaldecoder('utf-8')()
        buffer = ''
        while len(buffer) < 4 * 1024 * 1024:
            data = connection.recv(65536)
            if not data:
                raise RuntimeError('RPC connection closed')
            buffer += utf8.decode(data)
            while buffer.strip():
                buffer = buffer.lstrip()
                try:
                    result, end = decoder.raw_decode(buffer)
                except ValueError:
                    break
                buffer = buffer[end:]
                if result.get('id') == 1:
                    assert 'error' not in result, result
                    return result['result']
        raise RuntimeError('RPC response too large')


def size():
    return Path('/sys/class/graphics/fb0/virtual_size').read_text().strip()


def wait_size(expected, seconds=10):
    deadline = time.monotonic() + seconds
    previous = None
    while time.monotonic() < deadline:
        current = size()
        if current != previous:
            print('Framebuffer:', current, 'expected:', expected, flush=True)
            previous = current
        if current == expected:
            return
        time.sleep(0.1)
    raise RuntimeError(f'Expected {expected}, got {size()}')


def press(device, key):
    for value in [1, 0]:
        device.write(struct.pack('@llHHi', 0, 0, 1, key, value))
        device.write(struct.pack('@llHHi', 0, 0, 0, 0, 0))
        time.sleep(0.15)


def kodi_pid():
    latest = max(Path('/var/log/hisielec').glob('trial.*'), key=lambda p: p.stat().st_mtime)
    return (latest / 'kodi.pid').read_text().strip()


def wait_ready():
    for _ in range(45):
        try:
            if rpc('JSONRPC.Ping', timeout=2) == 'pong':
                return
        except (OSError, RuntimeError):
            pass
        time.sleep(1)
    raise RuntimeError('Kodi did not restart')


wait_ready()
assert rpc('Player.GetActivePlayers') == [], 'Run the GUI test before playback'
settings = rpc('Settings.GetSettings', {'level': 'expert', 'filter': {'section': 'system', 'category': 'display'}})
options = next(x for x in settings['settings'] if x['id'] == 'videoscreen.resolution')['options']
modes = {x['label'].split('p')[0]: x['value'] for x in options}
assert '1280x720' in modes and '1920x1080' in modes, options
print('Menu options:', options, flush=True)
service_pid = subprocess.check_output(['systemctl', 'show', 'hisielec', '-p', 'MainPID', '--value'], text=True)

with open(a.keyboard, 'wb', buffering=0) as device, ThreadPoolExecutor(max_workers=1) as pool:
    keys = bytearray(96)
    fcntl.ioctl(device, 0x80000000 | (len(keys) << 16) | (ord('E') << 8) | 0x21, keys)
    assert all(keys[key // 8] & (1 << (key % 8)) for key in [105, 28])

    def change(label):
        return pool.submit(rpc, 'Settings.SetSettingValue',
                           {'setting': 'videoscreen.resolution', 'value': modes[label]})

    def accept(label, expected):
        old_pid = kodi_pid()
        pending = change(label)
        time.sleep(2)
        press(device, 105)  # Default No -> Yes in Estuary.
        press(device, 28)
        try:
            assert pending.result(timeout=35) is True, label
        except RuntimeError as error:
            if str(error) != 'RPC connection closed':
                raise
        # Wait for a new application process before querying its server.
        for _ in range(30):
            try:
                if kodi_pid() != old_pid:
                    break
            except OSError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError('Application PID did not change')
        wait_ready()
        wait_size(expected)
        assert rpc('Settings.GetSettingValue', {'setting': 'videoscreen.resolution'})['value'] == modes[label]
        assert subprocess.check_output(['systemctl', 'show', 'hisielec', '-p', 'MainPID', '--value'], text=True) == service_pid
        print('PASS: accepted', label, 'new Kodi PID', kodi_pid(), 'service PID unchanged', flush=True)

    if size() != '1920,2160':
        accept('1920x1080', '1920,2160')
    old_pid = kodi_pid()
    pending = change('1280x720')
    assert pending.result(timeout=25) is False, 'Unconfirmed change was retained'
    wait_size('1920,2160')
    assert kodi_pid() == old_pid, 'Unconfirmed change restarted Kodi'
    print('PASS: unconfirmed change rejected without restarting Kodi', flush=True)

    for label, expected in [('1280x720', '1280,1440'), ('1920x1080', '1920,2160')] * 2:
        accept(label, expected)
        with open('/tmp/hisielec-gui-' + label + '.ppm', 'wb') as out:
            subprocess.run(['/opt/hisielec/fb-grab'], stdout=out, check=True)
    assert rpc('Settings.SetSettingValue', {'setting': 'videoscreen.resolution', 'value': 999}) is False
    wait_size('1920,2160')
    print('PASS: invalid resolution rejected; four accepted application restarts; Kodi remains running', flush=True)
