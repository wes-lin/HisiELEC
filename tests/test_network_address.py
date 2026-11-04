"""Address configuration must reject bad values before touching the network."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('address', Path(__file__).resolve().parents[1] / 'addons/script.hisielec.settings/resources/lib/network-address.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Profiles(unittest.TestCase):
    def test_valid_static(self):
        result = m.validate(dict(method='static', address='192.168.5.16', netmask='255.255.255.0', gateway='192.168.5.1', dns=['192.168.5.1']))
        self.assertEqual(result['prefix'], 24)

    def test_reject_invalid_static(self):
        base = dict(method='static', address='192.168.5.16', prefix=24, gateway='192.168.5.1')
        for change in [dict(address='192.168.5.0'), dict(address='192.168.5.255'), dict(address='127.0.0.1'), dict(prefix=0), dict(netmask='255.0.255.0'), dict(gateway='10.0.0.1'), dict(gateway='192.168.5.16'), dict(dns=['example.com']), dict(dns=['0.0.0.0']), dict(dns=['224.0.0.1']), dict(dns=['1.1.1.1'] * 4)]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                m.validate(dict(base, **change))

    def test_dhcp_custom_dns(self):
        self.assertEqual(m.validate(dict(method='dhcp', dns=['1.1.1.1', '1.1.1.1']))['dns'], ['1.1.1.1'])

    def test_profiles_are_per_hotspot(self):
        old = m.CONFIG
        with tempfile.TemporaryDirectory() as folder:
            try:
                m.CONFIG = Path(folder) / 'network.json'
                m.save('wlan0', '网络 A', dict(method='static', address='192.168.5.16', prefix=24))
                self.assertEqual(m.profile('wlan0', '网络 B')['method'], 'dhcp')
                self.assertEqual(m.CONFIG.stat().st_mode & 0o777, 0o600)
                m.remove('wlan0', '网络 A')
                self.assertEqual(m.profile('wlan0', '网络 A')['method'], 'dhcp')
            finally:
                m.CONFIG = old


if __name__ == '__main__':
    unittest.main()
