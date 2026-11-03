#!/usr/bin/env python3
"""Check automatic HDMI matching for 24fps Main10 and 25fps H264, plus restore."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--main10', required=True)
p.add_argument('--h264', required=True)
a = p.parse_args()


def rpc(method, params=None):
    result = json.loads(subprocess.check_output(
        ['/opt/hisielec/kodi-control', method, json.dumps(params or {})], text=True))
    assert 'error' not in result, result
    return result['result']


def mode():
    return re.search(r'Formt/DispMode\s*:\s*([^/\n]+)', Path('/proc/msp/disp1').read_text())[1]


def wait_mode(expected):
    for _ in range(60):
        if mode() == expected:
            return
        time.sleep(.25)
    raise RuntimeError(f'Expected {expected}, got {mode()}')


def queue():
    windows = list(Path('/proc/msp').glob('win[0-9]*'))
    assert len(windows) == 1, windows
    return int(re.search(r'Queue\(Try/OK\)\s*:\s*\d+/(\d+)', windows[0].read_text())[1])


for _ in range(30):
    try:
        if rpc('JSONRPC.Ping') == 'pong':
            break
    except (OSError, subprocess.SubprocessError):
        pass
    time.sleep(1)
else:
    raise RuntimeError('Kodi not ready')
assert rpc('Player.GetActivePlayers') == []
assert mode() == '1080p60'
previous = rpc('Settings.GetSettingValue', {'setting': 'videoplayer.adjustrefreshrate'})['value']
print('Previous adjust setting:', previous, flush=True)
assert rpc('Settings.SetSettingValue', {'setting': 'videoplayer.adjustrefreshrate', 'value': 2})

try:
    for file, expected in [(a.main10, '1080p24'), (a.h264, '1080p50')]:
        rpc('Player.Open', {'item': {'file': file}, 'options': {'resume': False}})
        try:
            wait_mode(expected)
            time.sleep(2)
            first = queue()
            time.sleep(2)
            second = queue()
            assert second > first + 30, (first, second)
            assert 'RUNNING' in Path('/proc/asound/card0/pcm0p/sub0/status').read_text()
            print('PASS:', expected, 'native queue', first, '->', second, 'audio RUNNING', flush=True)
            for line in Path('/proc/msp/hdmi0_vo').read_text().splitlines():
                if any(key in line for key in ['VideoTiming', 'DispFmt', 'PixelClk']):
                    print(line, flush=True)
        finally:
            if rpc('Player.GetActivePlayers'):
                rpc('Player.Stop', {'playerid': 1})
            wait_mode('1080p60')
            print('PASS: playback stop restored 1080p60', flush=True)
    print('PASS: automatic matching and return to GUI refresh', flush=True)
finally:
    assert rpc('Settings.SetSettingValue', {'setting': 'videoplayer.adjustrefreshrate', 'value': previous})
    print('Restored previous refresh preference:', previous, flush=True)
