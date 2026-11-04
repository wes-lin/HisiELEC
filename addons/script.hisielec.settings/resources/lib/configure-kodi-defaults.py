#!/usr/bin/env python3
"""Ensure required advancedsettings entries without replacing user options."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

path = Path(sys.argv[1])
tree = ET.parse(path) if path.exists() else ET.ElementTree(ET.Element('advancedsettings'))
root = tree.getroot()
changed = False

if root.find('cputempcommand') is None:
    ET.SubElement(root, 'cputempcommand').text = '/opt/hisielec/kodi-temperature'
    changed = True

# Kodi's bundled curl links a build-prefix OpenSSL whose compiled CA path does
# not exist on the board. Point Kodi at the CA bundle shipped in KODI_HOME.
network = root.find('network')
if network is None:
    network = ET.SubElement(root, 'network')
    changed = True
if network.find('catrustfile') is None:
    ET.SubElement(network, 'catrustfile').text = 'special://xbmc/system/certs/cacert.pem'
    changed = True

if changed:
    ET.indent(tree, space='  ')
    temporary = path.with_name(path.name + '.hisielec-new')
    tree.write(temporary, encoding='utf-8', xml_declaration=True)
    temporary.replace(path)
