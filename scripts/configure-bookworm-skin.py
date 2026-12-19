#!/usr/bin/env python3
"""Configure Estuary fonts and the LibreELEC-style distribution settings slot."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('application', type=Path)
a = p.parse_args()
font = a.application / 'share/kodi/media/Fonts/hisielec-cjk.ttf'
font.parent.mkdir(parents=True, exist_ok=True)
if font.exists() or font.is_symlink():
    font.unlink()
font.symlink_to('/usr/share/fonts/truetype/wqy/wqy-microhei.ttc')
path = a.application / 'share/kodi/addons/skin.estuary/xml/Font.xml'
tree = ET.parse(path)
for fontset in list(tree.getroot()):
    if fontset.get('id') == 'Noto Compact':
        tree.getroot().remove(fontset)
for filename in tree.getroot().iter('filename'):
    if filename.text in {'NotoSans-Regular.ttf', 'arial.ttf', 'hisielec-noto-cjk.ttf', '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc'}:
        filename.text = 'hisielec-cjk.ttf'
ET.indent(tree, space='  ')
tree.write(path, encoding='utf-8', xml_declaration=True)
# Retain the missing-glyph separator fix, but restore upstream title geometry.
includes = a.application / 'share/kodi/addons/skin.estuary/xml/Includes.xml'
tree = ET.ElementTree(ET.fromstring(includes.read_text().replace('  ∙  ', '  ·  ')))
parents = {child: parent for parent in tree.getroot().iter() for child in parent}
title = next(x for x in tree.getroot().iter('control') if x.findtext('label') == '$INFO[Player.Title]')
title.find('height').text = '35'
group = parents[title]
group.find('height').text = '38'
group.find('top').text = '14'
next(x for x in group.findall('control') if x.get('type') == 'image').find('top').text = '4'
ET.indent(tree, space='  ')
tree.write(includes, encoding='utf-8', xml_declaration=True)

# Match LibreELEC's 1014-estuary-settings-icon.patch: use the top Event log
# slot, retain Event log when the distribution add-on is not installed.
settings = a.application / 'share/kodi/addons/skin.estuary/xml/Settings.xml'
tree = ET.parse(settings)
root = tree.getroot()
actions = {'RunAddon(service.libreelec.settings)', 'RunScript(script.hisielec.settings)'}
for content in root.iter('content'):
    for item in list(content):
        if item.findtext('onclick') in actions:
            content.remove(item)
for content in root.iter('content'):
    for index, item in enumerate(list(content)):
        if item.findtext('onclick') != 'ActivateWindow(eventlog)':
            continue
        entry = ET.Element('item')
        for key, value in {
            'label': '$ADDON[script.hisielec.settings 32000]',
            'onclick': 'RunScript(script.hisielec.settings)',
            'icon': 'icons/settings/libreelec.png',
            'visible': 'System.AddonIsEnabled(script.hisielec.settings)',
        }.items():
            ET.SubElement(entry, key).text = value
        content.insert(index, entry)
        visible = item.find('visible')
        if visible is None:
            visible = ET.SubElement(item, 'visible')
        visible.text = '!System.HasAddon(script.hisielec.settings)'
ET.indent(tree, space='  ')
tree.write(settings, encoding='utf-8', xml_declaration=True)

# Kodi reads system/addon-manifest.xml before loading the skin: any add-on
# listed here is inserted with enabled=1 on the first scan (CAddonMgr::Init calls
# FindAddons, which SyncInstalled() runs before Application loads the skin).
# Without these entries a fresh profile disables the packaged Contuary skin and
# the settings add-on, so the first boot can only render Estuary and the skin
# selector never lists Contuary. Mark both as optional so Kodi enables them
# itself, no database seeding and no RPC dependency.
manifest = a.application / 'share/kodi/system/addon-manifest.xml'
if manifest.is_file():
    tree = ET.parse(manifest)
    manifest_root = tree.getroot()
    for addon_id in ('skin.contuary', 'script.hisielec.settings'):
        if not any(x.text == addon_id for x in manifest_root.iter('addon')):
            entry = ET.SubElement(manifest_root, 'addon', {'optional': 'true'})
            entry.text = addon_id
    ET.indent(tree, space='  ')
    tree.write(manifest, encoding='utf-8', xml_declaration=True)
