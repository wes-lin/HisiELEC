"""Check image-addon compatibility and rejection of user playlist artifacts."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('iptv', ROOT / 'scripts/iptv-package.py')
iptv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(iptv)


class IPTVPackage(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.xml = '''<addon id="pvr.iptvsimple" version="21.11.0"><requires>
<import addon="kodi.binary.instance.pvr" version="8.3.0"/>
<import addon="inputstream.adaptive" optional="true"/>
<import addon="inputstream.ffmpegdirect" optional="true"/>
<import addon="inputstream.rtmp" optional="true"/>
</requires><extension point="kodi.pvrclient" library_linux="pvr.iptvsimple.so"/>
<extension point="xbmc.addon.metadata"><platform>linux</platform></extension></addon>'''
        (self.root / 'addon.xml').write_text(self.xml)
        (self.root / 'pvr.iptvsimple.so').write_bytes(b'fake ELF for mocked readelf')
        self.mock = patch.object(iptv.subprocess, 'check_output', side_effect=self.readelf)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.dynamic = '(NEEDED) Shared library: [libc.so.6]'

    def readelf(self, args, **kwargs):
        return 'Machine: AArch64' if '-h' in args else self.dynamic

    def test_clean_addon_has_no_source(self):
        result = iptv.validate(self.root)
        self.assertFalse(result['playlist_configured'])
        self.assertEqual(result['version'], '21.11.0')

    def test_playlist_and_instance_settings_rejected(self):
        for name in ['channels.m3u', 'channels.m3u8', 'instance-settings-1.xml']:
            with self.subTest(name=name):
                path = self.root / name
                path.write_text('user data')
                with self.assertRaises(ValueError):
                    iptv.validate(self.root)
                path.unlink()

    def test_inputstreams_cannot_be_required(self):
        (self.root / 'addon.xml').write_text(self.xml.replace('optional="true"', 'optional="false"'))
        with self.assertRaises(ValueError):
            iptv.validate(self.root)

    def test_unexpected_libraries_and_rpath_rejected(self):
        for dynamic in ['(NEEDED) Shared library: [libpugixml.so]', '(RPATH) [/home/build]']:
            self.dynamic = dynamic
            with self.assertRaises(ValueError):
                iptv.validate(self.root)

    def test_build_and_image_gates_wired(self):
        packaging = (ROOT / 'scripts/package-prototype.py').read_text()
        image = (ROOT / 'scripts/prepare-image-overlay.py').read_text()
        self.assertIn('scripts/build-iptvsimple.sh', packaging)
        self.assertIn('share/kodi/addons/pvr.iptvsimple', packaging)
        self.assertIn('scripts/iptv-package.py', image)


if __name__ == '__main__':
    unittest.main()
