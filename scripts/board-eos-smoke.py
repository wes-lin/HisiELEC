#!/usr/bin/env python3
"""Verify native playback reaches natural EOF and returns to an idle player."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('file')
p.add_argument('--timeout', type=int, default=45)
a = p.parse_args()


def rpc(method, params=None):
    result = json.loads(subprocess.check_output(
        ['/opt/hisielec/kodi-control', method, json.dumps(params or {})], text=True))
    assert 'error' not in result, result
    return result['result']


started = False
max_frames = 0
audio_running = False
begin = time.monotonic()
rpc('Player.Open', {'item': {'file': a.file}})
try:
    while time.monotonic() - begin < a.timeout:
        active = rpc('Player.GetActivePlayers')
        if active:
            started = True
            for path in Path('/proc/msp').glob('win[0-9]*'):
                match = re.search(r'Queue\(Try/OK\)\s*:\s*\d+/(\d+)', path.read_text())
                if match:
                    max_frames = max(max_frames, int(match[1]))
            status = Path('/proc/asound/card0/pcm0p/sub0/status')
            audio_running |= status.exists() and 'RUNNING' in status.read_text()
        elif started:
            assert max_frames > 100 and audio_running, (max_frames, audio_running)
            print(f'PASS: natural EOF in {time.monotonic()-begin:.1f}s; '
                  f'native frames={max_frames}, audio observed RUNNING', flush=True)
            break
        time.sleep(1)
    else:
        raise RuntimeError('Playback did not reach natural EOF before timeout')
finally:
    if rpc('Player.GetActivePlayers'):
        rpc('Player.Stop', {'playerid': 1})
