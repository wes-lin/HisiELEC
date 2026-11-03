#!/usr/bin/env python3
"""Send one request to the prototype's loopback JSON-RPC TCP server."""
import argparse
import codecs
import json
import socket
import sys
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('method')
p.add_argument('params', nargs='?', default='{}')
a = p.parse_args()
request = {'jsonrpc': '2.0', 'id': 1, 'method': a.method, 'params': json.loads(a.params)}
decoder = json.JSONDecoder()
buffer = ''
utf8 = codecs.getincrementaldecoder('utf-8')()
with socket.create_connection(('127.0.0.1', 9090), timeout=10) as connection:
    connection.sendall((json.dumps(request) + '\n').encode('utf-8'))
    while len(buffer) < 4 * 1024 * 1024:
        chunk = connection.recv(65536)
        if not chunk:
            raise RuntimeError('JSON-RPC connection closed before response')
        buffer += utf8.decode(chunk)
        while buffer.strip():
            buffer = buffer.lstrip()
            try:
                result, end = decoder.raw_decode(buffer)
            except ValueError:
                break
            buffer = buffer[end:]
            if result.get('id') == 1:
                print(json.dumps(result, ensure_ascii=False))
                sys.exit(1 if 'error' in result else 0)
    raise RuntimeError('JSON-RPC response exceeds limit')
