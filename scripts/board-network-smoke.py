#!/usr/bin/env python3
"""Check Kodi SMB/NFS listing, native playback, pause/seek and natural EOF.

Read sources from a private JSON file so credentials never become arguments.
Each source has name, directory, file and optional expected_labels. Reports
contain names and metrics only, never source URLs or authentication material.
"""
import argparse
import codecs
import json
from pathlib import Path
import re
import socket
import stat
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('sources', type=Path)
p.add_argument('--output', type=Path, required=True)
p.add_argument('--timeout', type=float, default=60)
p.add_argument('--no-seek', action='store_true')
a = p.parse_args()
if stat.S_IMODE(a.sources.stat().st_mode) & 0o077:
    p.error('Source configuration must be private (chmod 600)')
sources = json.loads(a.sources.read_text())['sources']


def rpc(method, params=None):
    decoder = json.JSONDecoder()
    utf8 = codecs.getincrementaldecoder('utf-8')()
    buffer = ''
    with socket.create_connection(('127.0.0.1', 9090), timeout=40) as connection:
        connection.sendall(json.dumps(dict(jsonrpc='2.0', id=1, method=method,
                                            params=params or {})).encode() + b'\n')
        while len(buffer) < 4 * 1024 * 1024:
            chunk = connection.recv(65536)
            if not chunk:
                raise RuntimeError('Kodi disconnected during ' + method)
            buffer += utf8.decode(chunk)
            while buffer.strip():
                buffer = buffer.lstrip()
                try:
                    reply, end = decoder.raw_decode(buffer)
                except ValueError:
                    break
                buffer = buffer[end:]
                # Playback notifications can arrive before a request's reply.
                if reply.get('id') != 1:
                    continue
                if 'error' in reply:
                    raise RuntimeError('Kodi rejected ' + method + ': ' + str(reply['error'].get('code')))
                return reply['result']
    raise RuntimeError('Kodi reply exceeds the size limit')


def frames():
    counts = []
    for path in Path('/proc/msp').glob('win[0-9]*'):
        match = re.search(r'Queue\(Try/OK\)\s*:\s*\d+/(\d+)', path.read_text())
        if match:
            counts.append(int(match[1]))
    return max(counts, default=0)


def seconds(value):
    return value['hours'] * 3600 + value['minutes'] * 60 + value['seconds'] + value['milliseconds'] / 1000


assert rpc('Player.GetActivePlayers') == [], 'Kodi must be idle before testing'
reports = []
for source in sources:
    report = dict(name=source['name'], passed=False)
    reports.append(report)
    try:
        items = rpc('Files.GetDirectory', dict(directory=source['directory'], media='files'))['files']
        labels = [item['label'] for item in items]
        assert all(label in labels for label in source.get('expected_labels', [])), 'Missing expected directory entry'
        report['directory_entries'] = len(items)
        rpc('Player.Open', dict(item=dict(file=source['file'])))
        started = False
        audio = False
        max_frames = 0
        seek_at = None
        seek_frames = None
        seek_verified = False
        begin = time.monotonic()
        while time.monotonic() - begin < a.timeout:
            active = rpc('Player.GetActivePlayers')
            if active:
                started = True
                count = frames()
                max_frames = max(max_frames, count)
                pcm = Path('/proc/asound/card0/pcm0p/sub0/status')
                audio |= pcm.exists() and 'RUNNING' in pcm.read_text()
                if not a.no_seek and seek_at is None and count > 45:
                    paused = rpc('Player.PlayPause', dict(playerid=1, play=False))
                    assert paused['speed'] == 0, 'Pause failed'
                    paused_clock = seconds(rpc('Player.GetProperties', dict(playerid=1, properties=['time']))['time'])
                    time.sleep(.4)
                    rpc('Player.PlayPause', dict(playerid=1, play=True))
                    time.sleep(1.5)
                    resumed = rpc('Player.GetProperties', dict(playerid=1, properties=['time', 'speed']))
                    assert resumed['speed'] == 1 and seconds(resumed['time']) > paused_clock + .5, 'Resume did not advance'
                    rpc('Player.Seek', dict(playerid=1, value=dict(time=dict(hours=0, minutes=0, seconds=8, milliseconds=0))))
                    seek_at = time.monotonic()
                elif seek_at and not seek_verified and time.monotonic() - seek_at > 3:
                    clock = seconds(rpc('Player.GetProperties', dict(playerid=1, properties=['time']))['time'])
                    if seek_frames is None:
                        assert 7 <= clock <= 16, 'Seek did not reach its target'
                        seek_frames = count
                        report['seek_clock'] = round(clock, 3)
                    elif time.monotonic() - seek_at > 5:
                        assert clock > report['seek_clock'] + 1, 'Playback clock did not advance after seek'
                        assert count > seek_frames + 15, 'Native frames did not advance after seek'
                        seek_verified = True
            elif not started and time.monotonic() - begin > 12:
                raise RuntimeError('Kodi did not start network playback')
            elif started:
                assert audio and max_frames > 100, 'Native playback/audio did not advance'
                assert a.no_seek or seek_verified, 'Seek verification incomplete'
                report.update(passed=True, native_frames=max_frames, audio_running=audio,
                              seconds=round(time.monotonic() - begin, 2), pause_seek=seek_verified,
                              natural_eof=True)
                break
            time.sleep(.5)
        else:
            raise RuntimeError('Playback did not reach EOF within the test timeout')
    finally:
        if rpc('Player.GetActivePlayers'):
            rpc('Player.Stop', dict(playerid=1))
        a.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = a.output.with_suffix('.tmp')
        temporary.write_text(json.dumps(reports, indent=2) + '\n')
        temporary.replace(a.output)
    print('PASS:', report['name'], 'directory, native video/audio and natural EOF', flush=True)
