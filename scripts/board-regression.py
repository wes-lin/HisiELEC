#!/usr/bin/env python3
"""On-board Kodi control regression; run while a video is playing."""
import json
import codecs
from pathlib import Path
import re
import socket
import time


def rpc(method, params=None):
    with socket.create_connection(('127.0.0.1', 9090), timeout=10) as connection:
        connection.sendall(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method,
                                       'params': params or {}}).encode())
        buffer = ''
        decoder = json.JSONDecoder()
        utf8 = codecs.getincrementaldecoder('utf-8')()
        while True:
            data = connection.recv(65536)
            if not data:
                raise RuntimeError('JSON-RPC connection closed')
            buffer += utf8.decode(data)
            while buffer.strip():
                buffer = buffer.lstrip()
                try:
                    response, end = decoder.raw_decode(buffer)
                except ValueError:
                    break
                buffer = buffer[end:]
                if response.get('id') == 1:
                    assert 'error' not in response, response
                    return response['result']


def state():
    properties = rpc('Player.GetProperties', {'playerid': 1, 'properties': ['time', 'speed']})
    t = properties['time']
    seconds = t['hours'] * 3600 + t['minutes'] * 60 + t['seconds'] + t['milliseconds'] / 1000
    paths = list(Path('/proc/msp').glob('win[0-9]*'))
    assert len(paths) == 1, paths
    window = paths[0].read_text()
    queue = int(re.search(r'Queue\(Try/OK\)\s*:\s*\d+/(\d+)', window)[1])
    running = bool(re.search(r'State\s*:\s*Run', window))
    return seconds, queue, running


before = state()
time.sleep(5)
after = state()
print('continuous', before, after, flush=True)
assert after[0] > before[0] + 3 and after[1] > before[1] + 80
rpc('Player.PlayPause', {'playerid': 1, 'play': False})
paused = state()
time.sleep(3)
assert abs(state()[0] - paused[0]) < 0.2
rpc('Player.PlayPause', {'playerid': 1, 'play': True})
time.sleep(4)
resumed = state()
print('pause/resume', paused, resumed, flush=True)
assert resumed[0] > paused[0] + 2 and resumed[1] > paused[1] + 40 and resumed[2]
rpc('Player.Seek', {'playerid': 1, 'value': {'time': {'hours': 0, 'minutes': 1, 'seconds': 0, 'milliseconds': 0}}})
time.sleep(3)
seeked = state()
time.sleep(4)
advanced = state()
print('seek', seeked, advanced, flush=True)
assert advanced[0] > seeked[0] + 2 and advanced[1] > seeked[1] + 40 and advanced[2]
rpc('Player.Stop', {'playerid': 1})
time.sleep(2)
assert rpc('Player.GetActivePlayers') == []
print('PASS: playback progress, pause/resume, seek and stop. Inspect kernel logs separately.', flush=True)
