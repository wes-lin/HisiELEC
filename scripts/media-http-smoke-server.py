#!/usr/bin/env python3
"""Serve one test file read-only, including HTTP byte ranges needed by MKV."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('file', type=Path)
p.add_argument('--bind', default='127.0.0.1')
p.add_argument('--port', type=int, default=18080)
a = p.parse_args()
media = a.file.resolve(strict=True)
assert media.is_file()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def serve(self, body):
        if unquote(urlsplit(self.path).path) != '/' + media.name:
            self.send_error(404)
            return
        size = media.stat().st_size
        start, end = 0, size - 1
        header = self.headers.get('Range')
        if header:
            match = re.fullmatch(r'bytes=(\d*)-(\d*)', header)
            if match and any(match.groups()):
                if match[1]:
                    start = int(match[1])
                    end = min(int(match[2]), size - 1) if match[2] else size - 1
                else:
                    start = max(0, size - int(match[2]))
            else:
                start = size
            if not 0 <= start <= end < size:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
        self.send_response(206 if header else 200)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(end - start + 1))
        if header:
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        self.end_headers()
        if body:
            try:
                with media.open('rb') as source:
                    source.seek(start)
                    remaining = end - start + 1
                    while remaining:
                        data = source.read(min(remaining, 128 * 1024))
                        if not data:
                            break
                        self.wfile.write(data)
                        remaining -= len(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_GET(self):
        self.serve(True)

    def do_HEAD(self):
        self.serve(False)


with ThreadingHTTPServer((a.bind, a.port), Handler) as server:
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
