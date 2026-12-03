#!/usr/bin/env python3
"""Stage and validate the source-free-of-user-settings IPTV system addon."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

PROJECT = Path(__file__).resolve().parents[1]
OPTIONAL = {'inputstream.ffmpegdirect', 'inputstream.adaptive', 'inputstream.rtmp'}


def validate(directory):
    root = ET.parse(directory / 'addon.xml').getroot()
    lock = json.loads((PROJECT / 'sources.lock.json').read_text())['iptv_simple']
    if root.get('id') != 'pvr.iptvsimple' or root.get('version') != lock['version']:
        raise ValueError('unexpected IPTV addon id/version')
    extension = root.find("extension[@point='kodi.pvrclient']")
    binary_name = extension.get('library_linux', '') if extension is not None else ''
    if not binary_name or Path(binary_name).name != binary_name:
        raise ValueError('invalid IPTV library path')
    binary = directory / binary_name
    header = subprocess.check_output(['readelf', '-h', binary], text=True)
    dynamic = subprocess.check_output(['readelf', '-d', binary], text=True)
    if 'AArch64' not in header or '(RPATH)' in dynamic or '(RUNPATH)' in dynamic:
        raise ValueError('IPTV architecture/RPATH mismatch')
    needs = re.findall(r'\(NEEDED\).*\[(.*?)\]', dynamic)
    if not set(needs) <= {'libstdc++.so.6', 'libm.so.6', 'libgcc_s.so.1', 'libc.so.6', 'libpthread.so.0'}:
        raise ValueError('unexpected IPTV dependency: ' + repr(needs))
    imports = {item.get('addon'): item for item in root.findall('./requires/import')}
    if 'kodi.binary.instance.pvr' not in imports:
        raise ValueError('IPTV PVR API requirement missing')
    for name in OPTIONAL:
        if name not in imports or imports[name].get('optional') != 'true':
            raise ValueError('unbundled inputstream must be optional: ' + name)
    platform = root.find("extension[@point='xbmc.addon.metadata']/platform")
    if platform is None or platform.text != 'linux':
        raise ValueError('IPTV platform must be linux')
    # Actual instance settings are user data, never part of the system addon.
    for path in directory.rglob('*'):
        if path.name.startswith('instance-settings-') or path.suffix.lower() in ('.m3u', '.m3u8'):
            raise ValueError('IPTV user playlist/settings found: ' + str(path))
    return {'version': root.get('version'), 'binary': binary_name,
            'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
            'needed': needs, 'source_commit': lock['commit'], 'playlist_configured': False}


def stage(source, build, destination, strip):
    if destination.exists():
        raise ValueError('IPTV stage already exists: ' + str(destination))
    shutil.copytree(source / 'pvr.iptvsimple', destination,
                    ignore=shutil.ignore_patterns('addon.xml.in'))
    tree = ET.parse(build / 'pvr.iptvsimple/addon.xml')
    root = tree.getroot()
    for item in root.findall('./requires/import'):
        if item.get('addon') in OPTIONAL:
            item.set('optional', 'true')
    root.find("extension[@point='xbmc.addon.metadata']/platform").text = 'linux'
    tree.write(destination / 'addon.xml', encoding='utf-8', xml_declaration=True)
    name = root.find("extension[@point='kodi.pvrclient']").get('library_linux')
    if not name or Path(name).name != name:
        raise ValueError('invalid generated IPTV binary name')
    shutil.copy2(build / name, destination / name)
    subprocess.run([strip, '--strip-unneeded', str(destination / name)], check=True)
    shutil.copy2(source / 'LICENSE.md', destination / 'LICENSE.md')
    metadata = validate(destination)
    (destination / 'hisielec-build.json').write_text(json.dumps(metadata, indent=2) + '\n')
    return metadata


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', type=Path)
    p.add_argument('--source', type=Path)
    p.add_argument('--build', type=Path)
    p.add_argument('--destination', type=Path)
    p.add_argument('--strip')
    args = p.parse_args()
    if args.check:
        print(json.dumps(validate(args.check), indent=2))
    elif all((args.source, args.build, args.destination, args.strip)):
        print(json.dumps(stage(args.source, args.build, args.destination, args.strip), indent=2))
    else:
        p.error('use --check or all staging arguments')
