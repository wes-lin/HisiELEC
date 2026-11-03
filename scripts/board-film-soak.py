#!/usr/bin/env python3
"""Observe real-time full-film playback through natural EOF; write durable evidence."""
import argparse
import json
import re
import signal
import subprocess
import time
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('file')
p.add_argument('--output', required=True)
p.add_argument('--interval', type=int, default=30)
a = p.parse_args()
out = Path(a.output)
out.mkdir(parents=True, exist_ok=True)
cancelled = False


def cancel(*_):
    global cancelled
    cancelled = True


signal.signal(signal.SIGTERM, cancel)
signal.signal(signal.SIGINT, cancel)


def rpc(method, params=None):
    reply = json.loads(subprocess.check_output(
        ['/opt/hisielec/kodi-control', method, json.dumps(params or {})],
        text=True, timeout=40))
    if 'error' in reply:
        raise RuntimeError(reply)
    return reply['result']


def seconds(value):
    return sum(value.get(k, 0) * scale for k, scale in
               [('hours', 3600), ('minutes', 60), ('seconds', 1), ('milliseconds', .001)])


def read(path):
    try:
        return Path(path).read_text()
    except OSError:
        return ''


def mode():
    found = re.search(r'Formt/DispMode\s*:\s*([^/\n]+)', read('/proc/msp/disp1'))
    return found[1] if found else 'unknown'


def result(state, **values):
    data = dict(status=state, file=a.file, updated=time.strftime('%Y-%m-%dT%H:%M:%S%z'), **values)
    temp = out / 'result.tmp'
    temp.write_text(json.dumps(data, indent=2) + '\n')
    temp.replace(out / 'result.json')
    print(json.dumps(data), flush=True)


before = subprocess.check_output(['dmesg'], text=True)
(out / 'kernel-before.log').write_text(before)
started = time.monotonic()
total = last_time = 0
last_progress = started
last_queue = None
player_seen = False
failure = None
natural_eof = False
initial_mode = mode()
try:
    if rpc('Player.GetActivePlayers'):
        raise RuntimeError('Refusing to interrupt an existing player')
    rpc('Player.Open', {'item': {'file': a.file}, 'options': {'resume': False}})
    result('running', elapsed=0, duration=0)
    with (out / 'samples.jsonl').open('a', buffering=1) as samples:
        while not cancelled:
            now = time.monotonic()
            elapsed = now - started
            active = rpc('Player.GetActivePlayers')
            if not active:
                if player_seen:
                    natural_eof = True
                    break
                if elapsed > 45:
                    raise RuntimeError('Player never started')
                time.sleep(1)
                continue
            player_seen = True
            props = rpc('Player.GetProperties', {'playerid': 1, 'properties':
                        ['time', 'totaltime', 'speed', 'percentage']})
            current = seconds(props['time'])
            total = seconds(props['totaltime']) or total
            if current > last_time + .1:
                last_progress = now
            if current + 2 < last_time:
                raise RuntimeError(f'Unexpected backwards jump: {last_time} -> {current}')
            last_time = current
            windows = list(Path('/proc/msp').glob('win[0-9]*'))
            q = re.search(r'Queue\(Try/OK\)\s*:\s*\d+/(\d+)', read(windows[0]) if len(windows) == 1 else '')
            queued = int(q[1]) if q else None
            audio = read('/proc/asound/card0/pcm0p/sub0/status')
            pids = subprocess.check_output(['pgrep', '-x', 'kodi-histb'], text=True).split()
            status = read('/proc/' + pids[0] + '/status') if len(pids) == 1 else ''
            mem = read('/proc/meminfo')
            sample = dict(elapsed=round(elapsed, 2), position=current, duration=total,
                          speed=props['speed'], percentage=props['percentage'], queued=queued,
                          hdmi=mode(), audio_running='RUNNING' in audio)
            for key, text in [('VmRSS', status), ('MemAvailable', mem), ('CmaFree', mem)]:
                match = re.search(r'^' + key + r':\s+(\d+)', text, re.M)
                sample[key + '_kB'] = int(match[1]) if match else None
            samples.write(json.dumps(sample) + '\n')
            result('running', **sample)
            if elapsed > 45 and (now - last_progress > 60 or props['speed'] != 1):
                raise RuntimeError('Playback stalled or paused')
            if elapsed > 45 and sample['hdmi'] != '1080p24':
                raise RuntimeError('Main10 playback lost 1080p24 HDMI mode')
            if elapsed > 45 and not sample['audio_running']:
                raise RuntimeError('Audio stream not running')
            if elapsed > 45 and queued is not None and last_queue is not None and queued <= last_queue:
                raise RuntimeError('Native video queue stopped progressing')
            last_queue = queued
            if elapsed > max(total + 180, 300):
                raise RuntimeError('Playback exceeded expected real-time duration')
            for _ in range(a.interval):
                if cancelled:
                    break
                time.sleep(1)
        elapsed = time.monotonic() - started
        if cancelled:
            raise InterruptedError('Cancelled')
        if not natural_eof or total <= 0 or last_time < total - a.interval - 10 or elapsed < total - 10:
            raise RuntimeError(f'Premature stop: wall={elapsed}, last={last_time}, total={total}')
except Exception as exc:
    failure = str(exc)
finally:
    # Stop only the playback owned by this test when it did not naturally end.
    if player_seen and not natural_eof:
        try:
            rpc('Player.Stop', {'playerid': 1})
        except Exception as exc:
            failure = (failure or '') + '; stop failed: ' + str(exc)
    time.sleep(3)
    after = subprocess.check_output(['dmesg'], text=True)
    (out / 'kernel-after.log').write_text(after)
    overlap = 0
    old, new = before.splitlines(), after.splitlines()
    for count in range(min(len(old), len(new)), 0, -1):
        if old[-count:] == new[:count]:
            overlap = count
            break
    delta = new[overlap:]
    (out / 'kernel-new.log').write_text('\n'.join(delta) + '\n')
    errors = [line for line in delta if re.search(
        r'BUG:|Oops:|Call trace:|Out of memory|oom-kill|VDEC_RlsFrm|release.*fail', line, re.I)]
    if not overlap:
        failure = (failure or '') + '; cannot establish kernel log continuity'
    if errors:
        failure = (failure or '') + '; new kernel errors: ' + repr(errors[:8])
    if mode() != initial_mode:
        failure = (failure or '') + '; GUI refresh not restored'
    result('cancelled' if cancelled else ('fail' if failure else 'pass'),
           error=failure, elapsed=round(time.monotonic() - started, 2),
           duration=total, last_position=last_time, natural_eof=natural_eof,
           restored_mode=mode(), kernel_errors=errors)
if failure:
    raise SystemExit(1)
