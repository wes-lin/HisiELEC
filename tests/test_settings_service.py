"""The settings service must cache snapshots and push change events."""
import importlib.util
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / 'addons/script.hisielec.settings/resources/lib'


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, LIB / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


service = load('settings_service', 'settings-service.py')
client_module = load('settings_client', 'settings_client.py')


class FakeModule:
    def __init__(self, status, networks=()):
        self.status = dict(status)
        self.networks = list(networks)
        self.calls = []

    def main(self, request):
        self.calls.append(dict(request))
        action = request['action']
        if action == 'status':
            return dict(self.status)
        if action == 'scan':
            return list(self.networks)
        if action == 'fail':
            raise ValueError('invalid-hostname')
        if action == 'set_hostname':
            self.status = dict(self.status, value='changed')
            return dict(self.status)
        return dict(self.status)


class SettingsService(unittest.TestCase):
    def setUp(self):
        self.network = FakeModule({'ssid': 'a'}, [{'ssid': 'a'}])
        self.system = FakeModule({'hostname': 'hisielec'})
        fakes = {'settings_network': self.network, 'settings_system': self.system}
        self._load = service.load
        service.load = lambda name, filename: fakes[name]
        self.backend = service.Backend()
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / 'settings.sock'
        self.server = service.Server(self.path, self.backend)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.client = client_module.Client(str(self.path))

    def tearDown(self):
        self.client.stop()
        self.server.shutdown()
        self.server.server_close()
        self.folder.cleanup()
        service.load = self._load

    def calls(self, module, action):
        return [call for call in module.calls if call['action'] == action]

    def test_status_is_cached(self):
        self.assertEqual(self.client.call('system', 'status')['hostname'], 'hisielec')
        self.client.call('system', 'status')
        self.assertEqual(len(self.calls(self.system, 'status')), 1)

    def test_edit_refreshes_the_snapshot(self):
        state = self.client.call('system', 'set_hostname')
        self.assertEqual(state['value'], 'changed')
        self.assertEqual(self.client.call('system', 'status')['value'], 'changed')
        self.assertEqual(len(self.calls(self.system, 'status')), 0)

    def test_stale_snapshot_answers_before_refreshing(self):
        self.client.call('system', 'status')
        old = service.STATUS_TTL
        service.STATUS_TTL = 0.0
        try:
            self.assertEqual(self.client.call('system', 'status')['hostname'], 'hisielec')
        finally:
            service.STATUS_TTL = old
        deadline = time.monotonic() + 2
        while len(self.calls(self.system, 'status')) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(self.calls(self.system, 'status')), 2)

    def test_failure_is_returned_verbatim(self):
        with self.assertRaises(RuntimeError) as error:
            self.client.call('system', 'fail')
        self.assertEqual(str(error.exception), 'invalid-hostname')

    def test_scan_trigger_prefetches(self):
        self.assertEqual(self.client.call('network', 'scan_trigger'), True)
        deadline = time.monotonic() + 2
        while not self.calls(self.network, 'scan') and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.client.call('network', 'scan'), [{'ssid': 'a'}])

    def test_empty_scan_is_not_cached(self):
        self.network.networks = []
        self.assertEqual(self.client.call('network', 'scan'), [])
        self.network.networks = [{'ssid': 'a'}]
        self.assertEqual(self.client.call('network', 'scan'), [{'ssid': 'a'}])
        self.assertEqual(len(self.calls(self.network, 'scan')), 2)

    def test_changes_are_pushed_to_subscribers(self):
        events = []
        received = threading.Event()

        def on_event(event):
            events.append(event)
            received.set()

        self.client.start(on_event)
        deadline = time.monotonic() + 2
        while not self.backend.subscribers and time.monotonic() < deadline:
            time.sleep(0.01)
        self.backend.broadcast('network')
        self.assertTrue(received.wait(2))
        self.assertIn('network', events)

    def test_missing_service_is_reported_as_unavailable(self):
        missing = client_module.Client(str(Path(self.folder.name) / 'missing.sock'))
        with self.assertRaises(client_module.Unavailable):
            missing.call('system', 'status')


if __name__ == '__main__':
    unittest.main()
