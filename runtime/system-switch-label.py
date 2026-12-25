#!/usr/bin/env python3
"""Publish the boot-medium switch target into the active Kodi skin settings.

The Kodi power menu is skinned, so the dynamic label cannot read /proc/cmdline
itself.  This tiny pre-launch step stores the target medium ("external" or
"internal") in the active skin's settings.xml; the menu entries use
Skin.String(SystemSwitchTarget,...) to show the matching localized label.
"""
from pathlib import Path
import os
import re
import sys
import xml.etree.ElementTree as ET

SETTING = 'SystemSwitchTarget'


def current_medium():
    path = os.environ.get('HISTB_SWITCH_CMDLINE', '/proc/cmdline')
    try:
        text = Path(path).read_text(errors='replace')
    except OSError:
        return ''
    match = re.search(r'(?:^|\s)root=(\S+)', text)
    root = match.group(1) if match else ''
    if root in ('/dev/mmcblk0p8', '/dev/mmcblk0'):
        return 'internal'
    if root in ('/dev/mmcblk1p2', '/dev/sda2'):
        return 'external'
    return ''


def active_skin(userdata):
    try:
        root = ET.parse(userdata / 'guisettings.xml').getroot()
    except (OSError, ET.ParseError):
        return 'skin.contuary'
    for setting in root:
        if setting.get('id') == 'lookandfeel.skin' and (setting.text or '').strip():
            return setting.text.strip()
    return 'skin.contuary'


def main(userdata):
    target = ''
    helper = os.environ.get('HISTB_SWITCH_HELPER', '/usr/sbin/histb-system-switch')
    if Path(helper).is_file():
        medium = current_medium()
        if medium == 'internal':
            target = 'external'
        elif medium == 'external':
            target = 'internal'
    skin = active_skin(userdata)
    if not re.fullmatch(r'skin\.[A-Za-z0-9_.-]+', skin):
        return 0
    path = userdata / 'addon_data' / skin / 'settings.xml'
    try:
        tree = ET.parse(path)
        root = tree.getroot()
        if root.tag != 'settings':
            raise ValueError
    except (OSError, ET.ParseError, ValueError):
        tree = ET.ElementTree(ET.Element('settings'))
        root = tree.getroot()
    item = next((x for x in root if x.get('id') == SETTING), None)
    if not target:
        if item is None:
            return 0
        root.remove(item)
    else:
        if item is None:
            item = ET.SubElement(root, 'setting', {'id': SETTING, 'type': 'string'})
        item.set('type', 'string')
        item.text = target
    ET.indent(tree, space='    ')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.histb-new')
    tree.write(temporary, encoding='utf-8', xml_declaration=False)
    temporary.replace(path)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(Path(sys.argv[1])))
    except Exception as error:  # never block Kodi startup for a menu label
        print('system-switch-label: ' + str(error), file=sys.stderr)
        sys.exit(0)
