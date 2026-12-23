"""A wireless scan must wait for BSS entries instead of returning an empty list."""
import importlib.util
from pathlib import Path
import unittest

LIB = Path(__file__).resolve().parents[1] / 'addons/script.hisielec.settings/resources/lib'
spec = importlib.util.spec_from_file_location('network_settings', LIB / 'network-settings.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

SAMPLE = """BSS 00:11:22:33:44:55(on wlan0)
\tfreq: 2412
\tsignal: -42.00 dBm
\tSSID: StrongNet
\tRSN:\t * Version: 1
\t\t * Authentication suites: PSK
\tWPA:\t * Version: 1
BSS 00:11:22:33:44:66(on wlan0)
\tfreq: 2437
\tsignal: -60.00 dBm
\tSSID: StrongNet
\tcapability: ESS Privacy ShortSlotTime (0x0411)
BSS 00:11:22:33:44:77(on wlan0)
\tfreq: 2462
\tsignal: -70.00 dBm
\tSSID: OpenNet
"""


class Scan(unittest.TestCase):
    def test_parse_scan_dedupes_by_ssid_keeping_strongest(self):
        nets = m.parse_scan(SAMPLE)
        self.assertEqual([net['ssid'] for net in nets], ['StrongNet', 'OpenNet'])
        self.assertEqual(nets[0]['signal'], -42.0)
        self.assertTrue(nets[0]['secure'])
        self.assertTrue(nets[0]['supported'])
        self.assertFalse(nets[1]['secure'])

    def test_blocking_scan_result_is_used_without_a_dump(self):
        calls = []

        def fake_run(*args, timeout=12, check=True):
            calls.append(args)
            return SAMPLE if args == ('iw', 'dev', 'wlan0', 'scan') else ''

        old_run = m.run
        m.run = fake_run
        try:
            nets = m.scan('wlan0')
        finally:
            m.run = old_run
        self.assertEqual([net['ssid'] for net in nets], ['StrongNet', 'OpenNet'])
        self.assertEqual(calls, [('ip', 'link', 'set', 'wlan0', 'up'),
                                 ('iw', 'dev', 'wlan0', 'scan')])

    def test_rejected_blocking_scan_polls_dump_until_entries_appear(self):
        calls = []
        dumps = []

        def fake_run(*args, timeout=12, check=True):
            calls.append(args)
            if 'dump' in args:
                dumps.append(args)
                return '' if len(dumps) < 3 else SAMPLE
            return ''

        old_run, old_sleep, old_settle = m.run, m.time.sleep, m.SCAN_SETTLE
        m.run, m.time.sleep, m.SCAN_SETTLE = fake_run, lambda _: None, 10.0
        try:
            nets = m.scan('wlan0')
        finally:
            m.run, m.time.sleep, m.SCAN_SETTLE = old_run, old_sleep, old_settle
        self.assertEqual([net['ssid'] for net in nets], ['StrongNet', 'OpenNet'])
        self.assertEqual(calls[0], ('ip', 'link', 'set', 'wlan0', 'up'))
        self.assertEqual(calls[1], ('iw', 'dev', 'wlan0', 'scan'))
        self.assertEqual(calls[2], ('iw', 'dev', 'wlan0', 'scan', 'trigger'))
        self.assertEqual(len(dumps), 3)


if __name__ == '__main__':
    unittest.main()
