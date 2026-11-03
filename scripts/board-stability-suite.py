#!/usr/bin/env python3
"""Queue stability regressions after a successful full-film soak."""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--soak-result', required=True)
p.add_argument('--main10', required=True)
p.add_argument('--h264', required=True)
p.add_argument('--output', required=True)
a = p.parse_args()
out = Path(a.output)
out.mkdir(parents=True, exist_ok=True)
scripts = Path(__file__).resolve().parent
completed = []


def report(status, **extra):
    data = dict(status=status, updated=time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                completed=completed, **extra)
    tmp = out / 'result.tmp'
    tmp.write_text(json.dumps(data, indent=2) + '\n')
    tmp.replace(out / 'result.json')
    print(json.dumps(data), flush=True)


def rpc(method, params=None):
    data = json.loads(subprocess.check_output(
        ['/opt/hisielec/kodi-control', method, json.dumps(params or {})], text=True, timeout=40))
    if 'error' in data:
        raise RuntimeError(data)
    return data['result']


def wait_ready():
    for _ in range(60):
        try:
            if rpc('JSONRPC.Ping') == 'pong':
                return
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError('Kodi did not recover within readiness window')


def run(name, script, args=(), timeout=180):
    report('running', phase=name)
    with (out / (name + '.log')).open('w') as log:
        exe = ['/bin/bash'] if script.endswith('.sh') else [sys.executable]
        subprocess.run(exe + [str(scripts / script)] + list(args), stdout=log,
                       stderr=subprocess.STDOUT, timeout=timeout, check=True)
    completed.append(name)


report('waiting-for-full-film', prerequisite=a.soak_result)
deadline = time.monotonic() + 4 * 3600
while True:
    prerequisite = json.loads(Path(a.soak_result).read_text())
    if prerequisite['status'] == 'pass':
        break
    if prerequisite['status'] != 'running':
        report('blocked', error='Full-film prerequisite did not pass', prerequisite=prerequisite)
        raise SystemExit(1)
    if time.monotonic() > deadline:
        report('blocked', error='Full-film prerequisite timed out')
        raise SystemExit(1)
    time.sleep(30)

before = subprocess.check_output(['dmesg'], text=True)
(out / 'kernel-before.log').write_text(before)
try:
    wait_ready()
    if rpc('Player.GetActivePlayers'):
        raise RuntimeError('Unexpected player after full-film completion')
    for n in range(1, 4):
        run(f'switch-refresh-{n}', 'board-refresh-smoke.py',
            ['--main10', a.main10, '--h264', a.h264])
        run(f'h264-natural-eof-{n}', 'board-eos-smoke.py', [a.h264])
    for n in range(1, 3):
        run(f'main10-seeks-{n}', 'board-seek-stress.py',
            [a.main10, '--kernel-log', str(out / f'main10-seeks-{n}-kernel.log')])
        run(f'h264-seeks-{n}', 'board-seek-stress.py',
            [a.h264, '--targets', '2', '10', '4', '12', '1', '8',
             '--kernel-log', str(out / f'h264-seeks-{n}-kernel.log')])
    rpc('Player.Open', {'item': {'file': a.main10}, 'options': {'resume': False}})
    time.sleep(5)
    run('main10-pause-resume-seek', 'board-regression.py')
    run('service-lifecycle', 'board-service-smoke.sh')
    # Exercise crash recovery while idle; this does not pretend to be a cold boot.
    report('running', phase='idle-crash-recovery')
    if rpc('Player.GetActivePlayers'):
        raise RuntimeError('Refusing to crash Kodi during unexpected playback')
    volume = rpc('Application.GetProperties', {'properties': ['volume']})
    device = rpc('Settings.GetSettingValue', {'setting': 'audiooutput.audiodevice'})
    subprocess.run(['systemctl', 'reset-failed', 'hisielec.service'], check=True)
    old = subprocess.check_output(['pgrep', '-x', 'kodi-histb'], text=True).split()
    if len(old) != 1:
        raise RuntimeError(f'Unexpected Kodi PID list: {old}')
    os.kill(int(old[0]), signal.SIGKILL)
    time.sleep(3)
    wait_ready()
    new = subprocess.check_output(['pgrep', '-x', 'kodi-histb'], text=True).split()
    if len(new) != 1 or new == old:
        raise RuntimeError('Kodi process was not replaced after SIGKILL')
    assert rpc('Application.GetProperties', {'properties': ['volume']}) == volume
    assert rpc('Settings.GetSettingValue', {'setting': 'audiooutput.audiodevice'}) == device
    assert Path('/sys/class/graphics/fb0/virtual_size').read_text().strip() == '1920,2160'
    assert re.search(r'Formt/DispMode\s*:\s*1080p60/', Path('/proc/msp/disp1').read_text())
    completed.append('idle-crash-recovery')
    after = subprocess.check_output(['dmesg'], text=True)
    (out / 'kernel-after.log').write_text(after)
    if not after.startswith(before):
        raise RuntimeError('Kernel log continuity lost; warning audit inconclusive')
    delta = after[len(before):]
    (out / 'kernel-new.log').write_text(delta)
    bad = [s for s in delta.splitlines() if re.search(
        r'BUG:|Oops:|Call trace:|Out of memory|oom-kill|VDEC_RlsFrm|release.*fail', s, re.I)]
    if bad:
        raise RuntimeError(f'New kernel warnings: {bad[:8]}')
    report('pass', limitations=['Physical cold boots and subjective lip-sync still require observation'])
except Exception as exc:
    report('fail', error=str(exc))
    raise
