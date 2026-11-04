#!/usr/bin/env python3
"""Client for the HisiELEC settings service.

The add-on talks to hisielec-settings.service over a Unix socket instead of
starting a fresh interpreter for every click.  When the service is not
installed the caller can fall back to running the adapters directly, so an
older board image keeps working.
"""
import json
import os
import socket
import threading

DEFAULT_SOCKET = '/run/hisielec/settings.sock'
READ_ACTIONS = {'status', 'scan', 'scan_trigger', 'timezones'}
CONNECT_TIMEOUT = 5.0
READ_TIMEOUT = 10.0
LONG_TIMEOUT = 240.0
MAX_REPLY = 65536


class Unavailable(RuntimeError):
    """The service is not listening; the caller may use the old fallback."""


class Client:
    def __init__(self, path=None):
        self.path = path or os.environ.get('HISI_SETTINGS_SOCKET') or DEFAULT_SOCKET
        self._on_event = None
        self._thread = None
        self._stop = threading.Event()
        self._sock = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------- requests
    def _connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(CONNECT_TIMEOUT)
        try:
            sock.connect(self.path)
        except OSError:
            sock.close()
            raise Unavailable('settings service is not running') from None
        return sock

    @staticmethod
    def _reply(sock):
        buffer = b''
        while b'\n' not in buffer:
            chunk = sock.recv(MAX_REPLY)
            if not chunk:
                break
            buffer += chunk
            if len(buffer) > MAX_REPLY:
                break
        if not buffer.strip():
            raise ValueError('empty reply')
        return json.loads(buffer.split(b'\n', 1)[0].decode('utf-8'))

    def call(self, kind, action, **params):
        timeout = READ_TIMEOUT if action in READ_ACTIONS else LONG_TIMEOUT
        sock = self._connect()
        try:
            sock.settimeout(timeout)
            request = dict(op='call', kind=kind, action=action, params=params)
            sock.sendall(json.dumps(request).encode() + b'\n')
            data = self._reply(sock)
        except (OSError, ValueError) as error:
            raise RuntimeError('settings service failed: ' + str(error)) from None
        finally:
            sock.close()
        if not isinstance(data, dict):
            raise RuntimeError('settings service returned an invalid reply')
        if not data.get('ok'):
            raise RuntimeError(str(data.get('error') or 'settings-service-failed'))
        return data.get('result')

    # --------------------------------------------------------------- events
    def start(self, on_event):
        self._on_event = on_event
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        with self._lock:
            sock = self._sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _listen(self):
        connected_before = False
        while not self._stop.is_set():
            try:
                sock = self._connect()
            except Unavailable:
                self._stop.wait(10)
                continue
            with self._lock:
                self._sock = sock
            try:
                sock.settimeout(None)
                sock.sendall(b'{"op":"subscribe"}\n')
                if connected_before and callable(self._on_event):
                    # The service restarted: whatever the window shows may be
                    # from the previous process, so ask for one refresh.
                    self._on_event('reconnect')
                connected_before = True
                while not self._stop.is_set():
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    for line in chunk.splitlines():
                        if not line.strip():
                            continue
                        try:
                            event = json.loads(line.decode('utf-8'))
                        except ValueError:
                            continue
                        # The subscribe acknowledgement has no event field.
                        if not isinstance(event, dict) or 'event' not in event:
                            continue
                        if callable(self._on_event):
                            self._on_event(str(event['event']))
            except OSError:
                pass
            finally:
                with self._lock:
                    self._sock = None
                sock.close()
            self._stop.wait(5)
