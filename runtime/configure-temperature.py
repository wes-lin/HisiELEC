#!/usr/bin/env python3
"""Add the board temperature bridge without replacing user advanced settings."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

path = Path(sys.argv[1])
tree = ET.parse(path) if path.exists() else ET.ElementTree(ET.Element('advancedsettings'))
if tree.getroot().find('cputempcommand') is None:
    ET.SubElement(tree.getroot(), 'cputempcommand').text = '/opt/hisielec/kodi-temperature'
    ET.indent(tree, space='  ')
    temporary = path.with_name(path.name + '.hisielec-new')
    tree.write(temporary, encoding='utf-8', xml_declaration=True)
    temporary.replace(path)
