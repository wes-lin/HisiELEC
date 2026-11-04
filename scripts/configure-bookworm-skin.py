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
# Kodi's skin loader accepts .ttf names; FreeType reads the TTC contents.
font.symlink_to('/usr/share/fonts/truetype/wqy/wqy-microhei.ttc')
path = a.application / 'share/kodi/addons/skin.estuary/xml/Font.xml'
tree = ET.parse(path)
changed = 0
for filename in tree.getroot().iter('filename'):
    if filename.text in {'NotoSans-Regular.ttf', 'arial.ttf', '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc'}:
        filename.text = 'hisielec-cjk.ttf'
        changed += 1
if changed:
    ET.indent(tree, space='  ')
    tree.write(path, encoding='utf-8', xml_declaration=True)
print('Estuary CJK font entries updated:', changed)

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
