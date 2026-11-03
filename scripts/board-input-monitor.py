#!/usr/bin/env python3
"""Observe remote key events without grabbing devices away from Kodi."""
import argparse
import os
from pathlib import Path
import selectors
import struct
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--seconds', type=int, default=60)
a = p.parse_args()
assert 1 <= a.seconds <= 300
event = struct.Struct('@llHHi')
selector = selectors.DefaultSelector()
buffers = {}
try:
    for path in sorted(Path('/dev/input').glob('event*')):
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        name = (Path('/sys/class/input') / path.name / 'device/name').read_text().strip()
        selector.register(fd, selectors.EVENT_READ, (str(path), name))
        buffers[fd] = b''
        print('Listening:', path, name, flush=True)
    assert selector.get_map(), 'No input event nodes'
    deadline = time.monotonic() + a.seconds
    count = 0
    while time.monotonic() < deadline:
        for key, _ in selector.select(timeout=min(1, max(0, deadline - time.monotonic()))):
            try:
                chunk = os.read(key.fd, event.size * 64)
            except BlockingIOError:
                continue
            except OSError:
                selector.unregister(key.fd)
                os.close(key.fd)
                continue
            if not chunk:
                selector.unregister(key.fd)
                os.close(key.fd)
                continue
            buffers[key.fd] += chunk
            while len(buffers[key.fd]) >= event.size:
                _, _, kind, code, value = event.unpack(buffers[key.fd][:event.size])
                buffers[key.fd] = buffers[key.fd][event.size:]
                if kind == 1:
                    count += 1
                    print(key.data[0], key.data[1], 'key=', code, 'value=', value, flush=True)
    print('Recorded key events:', count, flush=True)
finally:
    for key in list(selector.get_map().values()):
        os.close(key.fd)
    selector.close()
