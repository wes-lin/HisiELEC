#!/usr/bin/env python3
"""Off-device checks for the HisiELEC dynamic switch menu and skin label."""
from pathlib import Path
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'runtime'
ADDON = ROOT / 'addons/script.hisielec.settings'


def load_label_script():
    spec = importlib.util.spec_from_file_location('system_switch_label', RUNTIME / 'system-switch-label.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LabelScript(unittest.TestCase):
    def test_internal_boot_offers_external_and_external_offers_internal(self):
        module = load_label_script()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            userdata = root / 'userdata'
            userdata.mkdir()
            (userdata / 'guisettings.xml').write_text(
                '<settings><setting id="lookandfeel.skin">skin.contuary</setting></settings>')
            helper = root / 'helper'
            helper.write_text('')
            cmdline = root / 'cmdline'
            env = {'HISTB_SWITCH_CMDLINE': str(cmdline), 'HISTB_SWITCH_HELPER': str(helper)}
            saved = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                settings = userdata / 'addon_data/skin.contuary/settings.xml'
                settings.parent.mkdir(parents=True)
                settings.write_text('<settings>\n    <setting id="osdautoclose" type="bool">false</setting>\n</settings>\n')
                cmdline.write_text('root=/dev/mmcblk0p8 rootfstype=ext4\n')
                module.main(userdata)
                self.assertIn('<setting id="SystemSwitchTarget" type="string">external</setting>',
                              settings.read_text())
                cmdline.write_text('root=/dev/mmcblk1p2 rootfstype=ext4\n')
                module.main(userdata)
                self.assertIn('<setting id="SystemSwitchTarget" type="string">internal</setting>',
                              settings.read_text())
                # Existing skin settings must survive rewriting.
                cmdline.write_text('root=/dev/sda2\n')
                module.main(userdata)
                self.assertIn('<setting id="osdautoclose" type="bool">false</setting>', settings.read_text())
                # A helper-less image removes the stale setting.
                helper.unlink()
                module.main(userdata)
                self.assertNotIn('SystemSwitchTarget', settings.read_text())
            finally:
                for key, value in saved.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value


class MenuAddon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        addon = types.SimpleNamespace(getLocalizedString=lambda number: 'S' + str(number),
                                      getAddonInfo=lambda name: str(ADDON))
        modules = {'xbmc': types.SimpleNamespace(),
                   'xbmcaddon': types.SimpleNamespace(Addon=lambda: addon),
                   'xbmcgui': types.SimpleNamespace(WindowXMLDialog=object, ListItem=object,
                                                    Dialog=lambda: None)}
        source = (ADDON / 'default.py').read_text().split('\nwindow = Settings(')[0]
        cls.ns = {}
        with patch.dict(sys.modules, modules):
            exec(compile(source, str(ADDON / 'default.py'), 'exec'), cls.ns)
        cls.saved = {k: os.environ.get(k) for k in
                     ('HISTB_SWITCH_CMDLINE', 'HISTB_SWITCH_HELPER')}

    @classmethod
    def tearDownClass(cls):
        for key, value in cls.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_medium_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmdline = Path(tmp) / 'cmdline'
            os.environ['HISTB_SWITCH_CMDLINE'] = str(cmdline)
            for value, expected in (('/dev/mmcblk0p8', 'internal'), ('/dev/mmcblk1p2', 'external'),
                                    ('/dev/sda2', 'external'), ('/dev/other', '')):
                cmdline.write_text('console=tty0 root=' + value + ' rootfstype=ext4\n')
                self.assertEqual(self.ns['current_medium'](), expected)

    def test_switch_confirms_and_runs_shared_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmdline = root / 'cmdline'
            helper = root / 'helper'
            helper.write_text('#!/bin/sh\nexit 0\n')
            helper.chmod(0o755)
            cmdline.write_text('root=/dev/mmcblk0p8\n')
            os.environ['HISTB_SWITCH_CMDLINE'] = str(cmdline)
            os.environ['HISTB_SWITCH_HELPER'] = str(helper)
            calls, commands = [], []
            self.ns['DIALOG'] = types.SimpleNamespace(
                yesno=lambda heading, message: calls.append((heading, message)) or True,
                ok=lambda heading, message: calls.append((heading, message)))
            with patch.object(self.ns['subprocess'], 'run',
                              side_effect=lambda args, **kw: commands.append(args) or
                              types.SimpleNamespace(returncode=0)):
                self.assertTrue(self.ns['switch_system']())
            self.assertEqual(commands, [[str(helper), 'switch']])
            # On internal storage the prompt asks about the external system.
            self.assertEqual(calls[0], ('S32184', 'S32185'))
            # Cancelled confirmation must not run the helper.
            self.ns['DIALOG'] = types.SimpleNamespace(yesno=lambda *a: False,
                                                      ok=lambda *a: self.fail('unexpected'))
            self.assertFalse(self.ns['switch_system']())


if __name__ == '__main__':
    unittest.main()
