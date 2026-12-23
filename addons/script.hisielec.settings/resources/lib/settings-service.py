#!/usr/bin/env python3
"""HisiELEC settings backend.

The Kodi settings window used to spawn one interpreter per click, which cost
about a second per round-trip on the board.  This service keeps both settings
adapters loaded, answers over a Unix socket and pushes state changes to any
subscriber, so the window opens with data already in hand.

The adapters stay the single owner of system state: this file only adds the
transport, a short-lived snapshot cache and change notifications.
"""
import importlib.util
import json
import os
from contextlib import contextmanager, nullcontext
from pathlib import Path
import fcntl
import signal
import socketserver
import threading
import time

BASE = Path(__file__).resolve().parent
SOCKET_PATH = Path(os.environ.get('HISI_SETTINGS_SOCKET', '/run/hisielec/settings.sock'))
NETWORK_LOCK = '/run/hisielec-network.lock'
STATUS_TTL = 5.0
SCAN_TTL = 20.0
MONITOR_INTERVAL = 5.0
MAX_REQUEST = 65536
# Actions that mutate state and answer with a fresh snapshot of that adapter.
STATE_ACTIONS = {
    'network': {'connect', 'reconnect', 'disconnect', 'forget',
                'autoconnect', 'configure_ipv4'},
    'system': {'set_hostname', 'set_timezone', 'set_ntp', 'set_ntp_servers',
               'set_ssh', 'set_journal_persistent'},
}


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, BASE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Cache:
    """Timestamped snapshots; entries may be read stale while an edit runs."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items = {}

    def get(self, key, ttl=None):
        with self._lock:
            item = self._items.get(key)
        if item is None:
            return None
        if ttl is not None and time.monotonic() - item[0] > ttl:
            return None
        return item[1]

    def put(self, key, value):
        with self._lock:
            self._items[key] = (time.monotonic(), value)

    def drop(self, *keys):
        with self._lock:
            for key in keys:
                self._items.pop(key, None)


class Backend:
    def __init__(self):
        self.modules = {'network': load('settings_network', 'network-settings.py'),
                        'system': load('settings_system', 'system-settings.py')}
        self.cache = Cache()
        self.status_lock = {kind: threading.Lock() for kind in self.modules}
        self.revalidating = {kind: threading.Lock() for kind in self.modules}
        self.edit_lock = {kind: threading.Lock() for kind in self.modules}
        self.scan_lock = threading.Lock()
        self.subscribers = []
        self.subscriber_lock = threading.Lock()
        self.stop = threading.Event()

    # ---------------------------------------------------------------- reads
    def status(self, kind):
        key = kind + ':status'
        value = self.cache.get(key, STATUS_TTL)
        if value is not None:
            return value
        # A stale snapshot still beats a blank window: answer at once and
        # refresh behind the UI.  Edits drop the entry, so they stay accurate.
        value = self.cache.get(key)
        if value is not None:
            self.revalidate(kind)
            return value
        with self.status_lock[kind]:
            value = self.cache.get(key)
            if value is None:
                value = self.modules[kind].main({'action': 'status'})
                self.cache.put(key, value)
            return value

    def revalidate(self, kind):
        if not self.revalidating[kind].acquire(blocking=False):
            return

        def worker():
            try:
                with self.status_lock[kind]:
                    value = self.modules[kind].main({'action': 'status'})
                    self.cache.put(kind + ':status', value)
            except Exception:
                pass
            finally:
                self.revalidating[kind].release()

        threading.Thread(target=worker, daemon=True).start()

    def scan(self):
        value = self.cache.get('network:scan', SCAN_TTL)
        if value is not None:
            return value
        with self.scan_lock:
            value = self.cache.get('network:scan', SCAN_TTL)
            if value is None:
                value = self.modules['network'].main({'action': 'scan'})
                # An empty list usually means the adapter scanned too early;
                # never pin that result for SCAN_TTL, let the next request try
                # again once the driver has BSS entries.
                if value:
                    self.cache.put('network:scan', value)
            return value

    def scan_trigger(self):
        # The cached list is dropped first so the next request sees the new
        # BSS entries; the kernel scan itself runs out of band.
        self.cache.drop('network:scan')
        threading.Thread(target=self._prefetch_scan, daemon=True).start()
        return True

    def _prefetch_scan(self):
        try:
            self.scan()
        except Exception:
            pass

    # --------------------------------------------------------------- writes
    def invalidate(self, kind):
        self.cache.drop(kind + ':status')
        if kind == 'network':
            self.cache.drop('network:scan')

    @contextmanager
    def network_guard(self):
        # One-shot adapter runs serialise on this file; honour the same lock so
        # an external adapter cannot interleave with the service.
        try:
            handle = open(NETWORK_LOCK, 'w')
        except OSError:
            yield
            return
        try:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError('另一个网络操作正在进行') from None
            yield
        finally:
            handle.close()

    def edit(self, kind, action, params):
        try:
            with self.edit_lock[kind]:
                guard = self.network_guard() if kind == 'network' else nullcontext()
                with guard:
                    value = self.modules[kind].main(dict(action=action, **params))
        except Exception:
            self.invalidate(kind)
            raise
        if action in STATE_ACTIONS[kind]:
            self.cache.put(kind + ':status', value)
        else:
            self.invalidate(kind)
        self.broadcast(kind)
        return value

    def dispatch(self, kind, action, params):
        if action == 'status':
            return self.status(kind)
        if kind == 'network' and action == 'scan':
            return self.scan()
        if kind == 'network' and action == 'scan_trigger':
            return self.scan_trigger()
        return self.edit(kind, action, params)

    # --------------------------------------------------------------- events
    def subscribe(self, sock):
        entry = (sock, threading.Lock())
        with self.subscriber_lock:
            self.subscribers.append(entry)
        return entry

    def unsubscribe(self, entry):
        with self.subscriber_lock:
            if entry in self.subscribers:
                self.subscribers.remove(entry)

    def broadcast(self, event):
        payload = (json.dumps({'event': event}) + '\n').encode()
        with self.subscriber_lock:
            subscribers = list(self.subscribers)
        for entry in subscribers:
            sock, lock = entry
            try:
                with lock:
                    sock.sendall(payload)
            except OSError:
                self.unsubscribe(entry)

    # -------------------------------------------------------------- monitor
    def signature(self):
        network = self.modules['network']
        iface = network.interface()
        state = network.wpa(iface)
        addresses = network.run('ip', '-4', '-brief', 'address', 'show', 'dev',
                                iface, check=False)
        return (state.get('ssid', ''), state.get('wpa_state', ''), addresses)

    def monitor(self):
        # Out-of-band changes (DHCP, watchdog reconnect, link loss) have no
        # Kodi request behind them, so watch the cheap signature and notify.
        previous = None
        while not self.stop.wait(MONITOR_INTERVAL):
            try:
                current = self.signature()
            except Exception:
                continue
            if previous is None:
                previous = current
                continue
            if current == previous:
                continue
            previous = current
            self.cache.drop('network:status')
            self.broadcast('network')

    def warm(self):
        for kind in ('system', 'network'):
            try:
                self.status(kind)
            except Exception:
                pass


class Handler(socketserver.StreamRequestHandler):
    def reply(self, payload):
        try:
            self.wfile.write((json.dumps(payload, ensure_ascii=False) + '\n').encode())
            self.wfile.flush()
        except OSError:
            pass

    def handle(self):
        backend = self.server.backend
        try:
            line = self.rfile.readline(MAX_REQUEST)
        except OSError:
            return
        if not line:
            return
        try:
            request = json.loads(line)
            if not isinstance(request, dict):
                raise ValueError()
        except ValueError:
            self.reply({'ok': False, 'error': 'invalid request'})
            return
        if request.get('op') == 'subscribe':
            self.subscribe(backend)
            return
        kind = request.get('kind')
        action = request.get('action')
        params = request.get('params') or {}
        if kind not in backend.modules or not isinstance(action, str) or not isinstance(params, dict):
            self.reply({'ok': False, 'error': 'invalid request'})
            return
        try:
            result = backend.dispatch(kind, action, params)
        except Exception as error:
            if isinstance(error, (ValueError, RuntimeError)):
                message = str(error)
            else:
                message = kind + '-operation-failed'
            self.reply({'ok': False, 'error': message})
        else:
            self.reply({'ok': True, 'result': result})

    def subscribe(self, backend):
        # The connection stays open; broadcasts are written by other threads,
        # so only read here to notice a closed client.
        entry = backend.subscribe(self.connection)
        self.reply({'ok': True, 'result': True})
        try:
            while self.rfile.readline(MAX_REQUEST):
                pass
        except OSError:
            pass
        finally:
            backend.unsubscribe(entry)


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, path, backend):
        self.backend = backend
        super().__init__(str(path), Handler)


def main():
    if os.geteuid() != 0:
        raise SystemExit('settings service must run as root')
    SOCKET_PATH.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(SOCKET_PATH.parent, 0o750)
    try:
        SOCKET_PATH.unlink()
    except FileNotFoundError:
        pass
    backend = Backend()
    server = Server(SOCKET_PATH, backend)
    os.chmod(SOCKET_PATH, 0o660)

    def stop(*_):
        backend.stop.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    threading.Thread(target=backend.warm, daemon=True).start()
    threading.Thread(target=backend.monitor, daemon=True).start()
    print('settings service listening on ' + str(SOCKET_PATH), flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
        try:
            SOCKET_PATH.unlink()
        except FileNotFoundError:
            pass


if __name__ == '__main__':
    main()
