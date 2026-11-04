#!/usr/bin/env python3
"""Capture startup graphics with HWC scanout and the temporary G1 cover.

Use --restart only while Kodi is idle. For a Type=notify boot audit, use
--notify without --restart and order the audit before hisielec.service.
Capturing does add CPU load and does not measure the HDMI receiver.
"""
import argparse
import io
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time
from PIL import Image, ImageStat

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('output', type=Path)
parser.add_argument('--restart', action='store_true')
parser.add_argument('--notify', action='store_true')
parser.add_argument('--frames', type=int, default=40)
a = parser.parse_args()
if a.frames < 2 or (a.restart and a.notify):
    parser.error('Use at least two frames and select at most one startup mode')
if a.notify and 'NOTIFY_SOCKET' not in os.environ:
    parser.error('--notify requires a systemd notification socket')
if a.restart:
    reply = json.loads(subprocess.check_output(
        ['/opt/hisielec/kodi-control', 'Player.GetActivePlayers'], text=True))
    if reply.get('result') != []:
        raise SystemExit('Kodi must be idle before a startup restart test')

a.output.mkdir(parents=True, exist_ok=True)
(a.output / 'boot-id').write_text(Path('/proc/sys/kernel/random/boot_id').read_text())
start = time.monotonic()
frames = []
restart = None
for index in range(a.frames):
    if index == 1 and a.restart:
        restart = subprocess.Popen(['systemctl', 'restart', 'hisielec.service'])
    before = time.monotonic() - start
    args = ['/opt/hisielec/fb-grab', '--metadata']
    try:
        if re.search(r'ShowState\s*:\s*ON', Path('/proc/msp/hifb1').read_text()):
            args.append('--fb1')
    except FileNotFoundError:
        pass
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    retry = None
    if result.returncode and '--fb1' in args:
        retry = dict(device='fb1', returncode=result.returncode)
        result = subprocess.run(['/opt/hisielec/fb-grab', '--metadata'],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    record = dict(index=index, time=round(before, 4), returncode=result.returncode,
                  metadata=result.stderr.decode().strip())
    if retry:
        record['layer_retry'] = retry
    if result.returncode == 0:
        picture = Image.open(io.BytesIO(result.stdout)).convert('RGB')
        record['black'] = all(high <= 1 for low, high in picture.getextrema())
        picture.thumbnail((640, 360))
        record['mean_rgb'] = round(sum(ImageStat.Stat(picture).mean) / 3, 4)
        picture.save(a.output / ('{:02}.png'.format(index)))
    frames.append(record)
    (a.output / 'frames.json').write_text(json.dumps(frames, indent=2))
    if index == 0 and a.notify:
        address = os.environ['NOTIFY_SOCKET']
        if address.startswith('@'):
            address = '\0' + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notification:
            notification.connect(address)
            notification.sendall(b'READY=1')
    time.sleep(.03)
if restart:
    restart.wait(timeout=40)
summary = dict(frames=len(frames), valid=sum(f['returncode'] == 0 for f in frames),
               black=[f['index'] for f in frames if f.get('black')],
               failed=[f['index'] for f in frames if f['returncode']],
               layer_retries=[f['index'] for f in frames if f.get('layer_retry')])
(a.output / 'summary.json').write_text(json.dumps(summary, indent=2))
print(json.dumps(summary), flush=True)
