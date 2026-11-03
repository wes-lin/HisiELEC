#!/usr/bin/env python3
"""Verify evdev -> libinput -> Kodi using an existing keyboard event node.

This injects down/up keys; it does not verify physical remote reception.
Run on the Kodi home screen after playback tests.
"""
import argparse
import fcntl
import json
import os
import struct
import subprocess
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('device', help='/dev/input/eventN keyboard node')
a = p.parse_args()
assert a.device.startswith('/dev/input/event')


def rpc(method, params):
    return json.loads(subprocess.check_output(['/opt/hisielec/kodi-control', method, json.dumps(params)], text=True))['result']


def control():
    return rpc('GUI.GetProperties', {'properties': ['currentwindow', 'currentcontrol']})


with open(a.device, 'wb', buffering=0) as device:
    keys = bytearray(96)
    fcntl.ioctl(device, 0x80000000 | (len(keys) << 16) | (ord('E') << 8) | 0x21, keys)
    assert all(keys[key // 8] & (1 << (key % 8)) for key in [103, 108]), 'Device lacks arrow keys'
    rpc('GUI.ActivateWindow', {'window': 'home'})
    time.sleep(1)
    before = control()

    def press(key):
        for value in [1, 0]:
            os.write(device.fileno(), struct.pack('@llHHi', 0, 0, 1, key, value))
            os.write(device.fileno(), struct.pack('@llHHi', 0, 0, 0, 0, 0))
            time.sleep(0.15)
        time.sleep(0.5)

    press(108)
    after = control()
    press(103)
    restored = control()
    print(json.dumps({'before': before, 'down': after, 'up': restored}, ensure_ascii=False))
    assert before['currentwindow']['id'] == after['currentwindow']['id'] == 10000
    assert before['currentcontrol'] != after['currentcontrol']
    assert restored['currentcontrol'] == before['currentcontrol']
    print('PASS: evdev/libinput/Kodi navigation; physical remote buttons not tested')
