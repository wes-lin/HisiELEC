"""Exercise settings focus and background refresh without changing a system."""
import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / 'addons/script.hisielec.settings'


class Item:
    def __init__(self, label):
        self.label, self.properties = label, {}

    def setProperty(self, key, value):
        self.properties[key] = value

    def getProperty(self, key):
        return self.properties.get(key, '')


class List:
    def __init__(self):
        self.items, self.position, self.resets = [], 0, 0

    def reset(self):
        self.items, self.position = [], 0
        self.resets += 1

    def addItems(self, items):
        self.items.extend(items)

    def getSelectedPosition(self):
        return self.position

    def getSelectedItem(self):
        return self.items[self.position]

    def selectItem(self, position):
        self.position = position

    def setAnimations(self, animations):
        pass


class Window:
    def __init__(self):
        self.controls, self.properties, self.focus = {}, {}, -1

    def getControl(self, control):
        return self.controls.setdefault(control, List())

    def getFocusId(self):
        return self.focus

    def setFocusId(self, control):
        self.focus = control

    def setProperty(self, key, value):
        self.properties[key] = value


class Navigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        addon = SimpleNamespace(getLocalizedString=str,
                                getAddonInfo=lambda name: str(ADDON))
        modules = {'xbmc': SimpleNamespace(),
                   'xbmcaddon': SimpleNamespace(Addon=lambda: addon),
                   'xbmcgui': SimpleNamespace(WindowXMLDialog=Window, ListItem=Item,
                                              Dialog=lambda: None)}
        cls.ns = {}
        source = (ADDON / 'default.py').read_text().split('\nwindow = Settings(')[0]
        with patch.dict(sys.modules, modules):
            exec(compile(source, str(ADDON / 'default.py'), 'exec'), cls.ns)

    def setUp(self):
        self.system = dict(hostname='HisiELEC', timezone='Asia/Shanghai', ntp=True,
                           ntp_servers='', arch='aarch64')
        self.network = dict(ssid='a', saved_ssid='a', state='COMPLETED', addresses=['192.0.2.2'],
                            autoconnect=True, ipv4={'method': 'dhcp'}, wired=[])
        self.networks = [dict(ssid='a', signal=-40, secure=True),
                         dict(ssid='b', signal=-60, secure=True)]
        self.ns['call'] = lambda kind, action, **kwargs: copy.deepcopy(
            self.networks if action == 'scan' else self.system if kind == 'system' else self.network)
        self.ns['CLIENT'] = SimpleNamespace(start=lambda callback: None)
        self.window = self.ns['Settings']()
        self.window.warm_scan = lambda: None
        self.window.onInit()

    def action(self, number):
        self.window.onAction(SimpleNamespace(getId=lambda: number))

    def test_right_enters_first_editable_row_without_select(self):
        self.action(2)
        self.assertEqual(self.window.focus, 1100)
        self.assertEqual(self.window.getControl(1100).position, 1)

    def test_one_down_does_not_skip_an_editable_row(self):
        self.action(2)
        self.window.getControl(1100).selectItem(2)  # Kodi already applied Down
        self.action(4)
        self.assertEqual(self.window.getControl(1100).position, 2)

    def test_network_event_does_not_rebuild_system_page(self):
        rows = self.window.getControl(1100)
        identities, resets = list(rows.items), rows.resets
        self.window.pending_refresh = True
        self.action(2)
        self.assertEqual(rows.resets, resets)
        self.assertEqual(rows.items, identities)

    def test_value_refresh_keeps_cursor_and_item_identity(self):
        self.action(2)
        rows = self.window.getControl(1100)
        rows.selectItem(2)
        identities, resets = list(rows.items), rows.resets
        self.window.sys['hostname'] = 'new-name'
        self.window.refresh(fetch=False)
        self.assertEqual(rows.resets, resets)
        self.assertEqual(rows.items, identities)
        self.assertEqual(rows.position, 2)
        self.assertEqual(rows.items[1].getProperty('value'), 'new-name')

    def test_scan_refresh_keeps_selected_network(self):
        self.window.getControl(1000).selectItem(2)
        self.window.section = 2
        self.window.switch_section()
        self.action(2)
        self.assertEqual(self.window.focus, 1200)
        rows = self.window.getControl(1200)
        rows.selectItem(1)
        identities, resets = list(rows.items), rows.resets
        self.networks[0]['signal'], self.networks[1]['signal'] = -80, -20
        self.window.pending_refresh = True
        self.action(0)
        self.assertEqual(rows.resets, resets)
        self.assertEqual(rows.items, identities)
        self.assertEqual(rows.position, 1)
        self.networks.insert(0, dict(ssid='c', signal=-10, secure=True))
        self.window.pending_refresh = True
        self.action(0)
        self.assertEqual(self.window.connection_ssids[rows.position], 'b')


if __name__ == '__main__':
    unittest.main()
