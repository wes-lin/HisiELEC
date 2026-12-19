#!/usr/bin/env python3
"""Check the packaged, board-verified product UI defaults (no device imports)."""
import argparse
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('application', type=Path)
a = p.parse_args()
app = a.application
font = app / 'share/kodi/media/Fonts/hisielec-cjk.ttf'
assert font.is_symlink()
assert str(font.readlink()) == '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc'
fonts = ET.parse(app / 'share/kodi/addons/skin.estuary/xml/Font.xml').getroot()
assert not any(x.get('id') == 'Noto Compact' for x in fonts)
base = next(x for x in fonts if x.get('id') == 'Default')
assert next(x for x in base if x.findtext('name') == 'font27').findtext('size') == '27'
includes = ET.parse(app / 'share/kodi/addons/skin.estuary/xml/Includes.xml').getroot()
parents = {child: parent for parent in includes.iter() for child in parent}
title = next(x for x in includes.iter('control') if x.findtext('label') == '$INFO[Player.Title]')
assert title.findtext('height') == '35'
group = parents[title]
assert group.findtext('height') == '38' and group.findtext('top') == '14'
icon = next(x for x in group.findall('control') if x.get('type') == 'image')
assert icon.findtext('top') == '4'
assert '  ∙  ' not in ET.tostring(includes, encoding='unicode')
defaults = app / 'default-userdata'
settings = ET.parse(defaults / 'guisettings.xml').getroot()
assert next(x for x in settings if x.get('id') == 'lookandfeel.font').text == 'Arial'
# The product ships Contuary as its default skin. Estuary stays installed and
# enabled because Kodi resolves a failed skin load against the built-in default
# skin name in system/settings/settings.xml, which must remain skin.estuary.
skin_setting = next(x for x in settings if x.get('id') == 'lookandfeel.skin')
assert skin_setting.text == 'skin.contuary', skin_setting.text
assert 'default' not in skin_setting.attrib, 'a default="true" skin value is ignored by Kodi'
contuary = app / 'share/kodi/addons/skin.contuary'
assert (contuary / 'addon.xml').is_file(), 'Contuary skin missing from the image'
fallback = app / 'share/kodi/addons/skin.estuary'
assert (fallback / 'addon.xml').is_file(), 'Estuary fallback skin must remain installed'
system_defaults = app / 'share/kodi/system/settings/settings.xml'
system_skin = next(x for x in ET.parse(system_defaults).getroot().iter('setting')
                   if x.get('id') == 'lookandfeel.skin')
assert system_skin.findtext('default') == 'skin.estuary', 'Kodi default skin name must stay skin.estuary'
# The settings add-on carries one layout per supported skin. Kodi resolves an
# add-on window's media against the folder *above* the resolution directory, so
# each layout directory needs its own media tree or every texture turns blank.
addon_skins = app / 'share/kodi/addons/script.hisielec.settings/resources/skins'
default_layout = addon_skins / 'Default' / '1080i' / 'HisiELECSettings.xml'
contuary_layout = addon_skins / 'skin.contuary' / '1080i' / 'HisiELECSettings.xml'
assert default_layout.is_file(), 'settings add-on lost its Default layout'
assert contuary_layout.is_file(), 'settings add-on lost its Contuary layout'
for layout in (default_layout, contuary_layout):
    media = layout.parents[1] / 'media'
    assert media.is_dir() and any(media.iterdir()), 'settings layout missing its media tree: ' + str(layout)
    root = ET.parse(layout).getroot()
    faces = {f.text for f in root.iter('font')}
    # font13_title and font24_title exist in neither bundled skin, so Kodi
    # silently falls back and the label sizes drift.
    assert not faces & {'font13_title', 'font24_title'}, 'layout uses an undefined font: ' + str(layout)
assert 'FF12B2E7' in default_layout.read_text(encoding='utf-8'), 'Estuary layout lost its focus colour'
assert 'FF12B2E7' not in contuary_layout.read_text(encoding='utf-8'), \
    'Contuary layout must use skin colour variables, not the Estuary focus colour'
assert 'button_focus' in contuary_layout.read_text(encoding='utf-8'), \
    'Contuary layout must follow the Contuary focus colour'
# The stock backdrop is a saturated teal wallpaper (mean RGB ~7,61,79) that
# overrides the skin entirely; the Contuary layout ships a neutral one instead.
backdrop = (contuary_layout.parents[1] / 'media' / 'bg.jpg')
assert backdrop.is_file(), 'Contuary settings layout is missing its backdrop'
try:
    from PIL import Image
except ImportError:
    Image = None
if Image is not None:
    with Image.open(backdrop) as art:
        colours = [art.convert('RGB').resize((1, 1)).getpixel((0, 0))][0]
        red, green, blue = colours
        # Neutral means no channel dominates; the teal original had blue ~11x red.
        assert max(red, green, blue) - min(red, green, blue) <= 12, \
            'Contuary backdrop is tinted, not neutral: ' + repr(colours)
assert ET.parse(defaults / 'advancedsettings.xml').getroot().findtext('loglevel') == '0'
assert not (defaults / 'passwords.xml').exists(), 'Personal passwords must never ship'
# A fresh profile has no add-on database, and Kodi needs an enabled skin before
# lookandfeel.skin is honoured. Without these flags the packaged Contuary skin
# stays disabled, the skin selector never lists it, and the distribution settings
# entry that lives in Contuary's panel is unreachable.
# A fresh profile has no add-on database, and Kodi enables an add-on only
# through that database. Kodi loads its manifest before it loads a skin, so
# enabling Contuary there is the only way to make it available without seeding
# the database or depending on the RPC that only exists after startup.
manifest = app / 'share/kodi/system/addon-manifest.xml'
assert manifest.is_file(), 'Kodi add-on manifest missing'
manifest_root = ET.parse(manifest).getroot()
for addon_id in ('skin.contuary', 'script.hisielec.settings'):
    entry = next((x for x in manifest_root.iter('addon') if x.text == addon_id), None)
    assert entry is not None, 'manifest does not enable ' + addon_id
    assert entry.get('optional') == 'true', addon_id + ' must be optional, not a hard system dependency'
sources = ET.parse(defaults / 'sources.xml').getroot()
paths = [x.text for x in sources.iter('path')]
assert paths == ['/mnt/media/'], paths
# Reject personal network sources/credentials in any shipped userdata XML.
for path in defaults.rglob('*.xml'):
    text = path.read_text(encoding='utf-8')
    assert 'dav://' not in text and 'davs://' not in text and '192.168.5.' not in text, path
# Rootfs-level policy (systemd units, logind, sleep) lives in the image overlay
# and is checked separately by check-image-defaults.py, because the packaged
# application tree has no /etc.
print('Product defaults verified: Contuary default skin with Estuary fallback, CJK-capable Arial font, '
      'normal logging, no personal WebDAV config')
