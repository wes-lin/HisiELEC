#!/usr/bin/env python3
"""Use Debian's CJK font for Estuary text; preserve its clock/monospace fonts."""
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

# Reuse Estuary's existing distribution-settings slot and navigation layout.
settings = a.application / 'share/kodi/addons/skin.estuary/xml/Settings.xml'
tree = ET.parse(settings)
for item in tree.getroot().iter('item'):
    action = item.find('onclick')
    if action is not None and action.text in {'RunAddon(service.libreelec.settings)', 'RunScript(script.hisielec.settings)'}:
        item.find('label').text = '$ADDON[script.hisielec.settings 32000]'
        action.text = 'RunScript(script.hisielec.settings)'
        item.find('icon').text = 'icons/settings/libreelec.png'
        item.find('visible').text = 'System.AddonIsEnabled(script.hisielec.settings)'
ET.indent(tree, space='  ')
tree.write(settings, encoding='utf-8', xml_declaration=True)
