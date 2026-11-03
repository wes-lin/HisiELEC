#!/usr/bin/env python3
"""Exercise repeated seeks and check frame progress plus new kernel warnings."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('file')
p.add_argument('--kernel-log', default='/tmp/hisielec-seek-kernel.log')
p.add_argument('--targets', type=int, nargs='+', default=[15, 75, 30, 120, 5, 150])
a = p.parse_args()
if any(target < 0 for target in a.targets):
    p.error('seek targets must be nonnegative')


def rpc(method, params):
    response = json.loads(subprocess.check_output(['/opt/hisielec/kodi-control', method, json.dumps(params)], text=True))
    assert 'error' not in response, response
    return response['result']


def state():
    properties = rpc('Player.GetProperties', {'playerid': 1, 'properties': ['time', 'speed']})
    t = properties['time']
    seconds = t['hours'] * 3600 + t['minutes'] * 60 + t['seconds'] + t['milliseconds'] / 1000
    windows = list(Path('/proc/msp').glob('win[0-9]*'))
    assert len(windows) == 1, windows
    text = windows[0].read_text()
    assert re.search(r'State\s*:\s*Run', text), text
    queue = int(re.search(r'Queue\(Try/OK\)\s*:\s*\d+/(\d+)', text)[1])
    return seconds, queue


for attempt in range(30):
    if subprocess.run(['/opt/hisielec/kodi-control', 'JSONRPC.Ping'], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode == 0:
        break
    time.sleep(1)
else:
    raise RuntimeError('Kodi RPC did not become ready')
before = subprocess.check_output(['dmesg'], text=True).splitlines()
rpc('Player.Open', {'item': {'file': a.file}})
try:
    time.sleep(4)
    for target in a.targets:
        rpc('Player.Seek', {'playerid': 1, 'value': {'time': {'hours': 0, 'minutes': target // 60,
                                                                           'seconds': target % 60, 'milliseconds': 0}}})
        time.sleep(3)
        first = state()
        time.sleep(2)
        second = state()
        print('seek', target, first, second, flush=True)
        assert target - 2 <= first[0] <= target + 10, 'Playback clock did not reach the seek target'
        assert second[0] > first[0] + 1 and second[1] > first[1] + 15
        assert 'RUNNING' in Path('/proc/asound/card0/pcm0p/sub0/status').read_text()
finally:
    failed = sys.exc_info()[0] is not None
    rpc('Player.Stop', {'playerid': 1})
    time.sleep(2)
    after = subprocess.check_output(['dmesg'], text=True).splitlines()
    assert after[:len(before)] == before, 'Kernel ring wrapped; warning audit inconclusive'
    delta = after[len(before):]
    Path(a.kernel_log).write_text('\n'.join(delta) + '\n')
    failures = [line for line in delta if re.search(r'VDEC_RlsFrm err|release.*fail|fail.*release|BUG:|Oops|Call trace', line, re.I)]
    print('New kernel release/crash warnings:', len(failures), flush=True)
    for line in failures:
        print(line, flush=True)
    if not failed:
        assert not failures
print(f'PASS: {len(a.targets)} repeated seeks, native frame progression and ALSA RUNNING; no new kernel release warnings')
