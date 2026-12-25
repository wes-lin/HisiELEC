#!/usr/bin/env python3
"""Stage the pinned Contuary skin with HisiELEC distribution patches applied.

The upstream checkout under $HISIELEC_WORK/sources is never modified; patches
are applied to a private copy so a dirty or substituted source tree is detected
by the same rules used for the Kodi and IPTV sources.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

PROJECT = Path(__file__).resolve().parents[1]
ADDON_ID = 'skin.contuary'
# Faces shipped with CJK coverage in the image; hisielec-cjk.ttf is a symlink
# to WQY MicroHei installed by configure-bookworm-skin.py.
CJK_FALLBACK_FACES = {'arial.ttf', 'hisielec-cjk.ttf', 'NotoMono-Regular.ttf', 'Roboto-Thin.ttf'}


def lock():
    return json.loads((PROJECT / 'sources.lock.json').read_text())['contuary_skin']


def xml_tree(path):
    return ET.parse(path)


def apply_patches(target, patch_dir):
    """Apply each patch with --forward so a re-run never silently double-patches."""
    applied = []
    for patch in sorted(patch_dir.glob('*.patch')):
        subprocess.run(['patch', '--batch', '--forward', '-p1', '-i', str(patch)],
                       cwd=str(target), check=True)
        applied.append(patch.name)
    return applied


def verify(target):
    """Assert the product contract this image depends on after patching."""
    root = ET.parse(target / 'addon.xml').getroot()
    expected = lock()
    if root.get('id') != ADDON_ID:
        raise SystemExit('unexpected skin id: ' + str(root.get('id')))
    if root.get('version') != expected['version']:
        raise SystemExit('unexpected skin version: ' + str(root.get('version')))
    gui = root.find("./requires/import[@addon='xbmc.gui']")
    if gui is None or gui.get('version') != expected['xbmc_gui']:
        raise SystemExit('skin requires an unexpected xbmc.gui version')
    # The skin must not gain a runtime dependency on another skin.
    for path in target.rglob('*.xml'):
        text = path.read_text(encoding='utf-8', errors='replace')
        if 'skin.estuary' in text:
            raise SystemExit('skin must not reference skin.estuary: ' + str(path))
    settings = ET.parse(target / 'xml' / 'Settings.xml').getroot()
    entries = [item for content in settings.iter('content') for item in content]
    ours = [i for i in entries if i.findtext('onclick') == 'RunScript(script.hisielec.settings)']
    if len(ours) != 1:
        raise SystemExit('expected exactly one HisiELEC settings entry, found %d' % len(ours))
    if ours[0].findtext('visible') != 'System.AddonIsEnabled(script.hisielec.settings)':
        raise SystemExit('HisiELEC settings entry must follow the addon enabled state')
    eventlog = [i for i in entries if i.findtext('onclick') == 'ActivateWindow(eventlog)']
    if len(eventlog) != 1 or eventlog[0].findtext('visible') != 'false':
        raise SystemExit('Event log entry must remain present but hidden')
    # The power menu carries the dynamic one-shot system switch: internal boot
    # shows the external label, external boot the internal label.
    button_menu = ET.parse(target / 'xml' / 'DialogButtonMenu.xml').getroot()
    switch_items = []
    for content in button_menu.iter('content'):
        for item in list(content):
            clicks = [click.text for click in item.findall('onclick')]
            if 'RunScript(script.hisielec.settings,switch)' in clicks:
                switch_items.append(item)
    if len(switch_items) != 2:
        raise SystemExit('expected two dynamic system switch entries in the power menu')
    targets = {}
    for item in switch_items:
        visible = item.findtext('visible') or ''
        label = item.findtext('label') or ''
        if not label.startswith('$ADDON[script.hisielec.settings '):
            raise SystemExit('system switch label must use the settings add-on strings')
        if 'Skin.String(SystemSwitchTarget,external)' in visible:
            targets['external'] = label
        elif 'Skin.String(SystemSwitchTarget,internal)' in visible:
            targets['internal'] = label
        else:
            raise SystemExit('system switch entry has an unexpected visibility: ' + visible)
    if set(targets) != {'external', 'internal'} or targets['external'] == targets['internal']:
        raise SystemExit('system switch entries must cover both target media uniquely')
    if 'skin.estuary' in (target / 'xml' / 'DialogButtonMenu.xml').read_text(encoding='utf-8'):
        raise SystemExit('power menu must not reference skin.estuary')
    fonts = ET.parse(target / 'xml' / 'Font.xml').getroot()
    if not any(x.get('id') == 'Arial' for x in fonts):
        raise SystemExit('skin lost its Arial fontset for CJK rendering')
    # The image's own arial.ttf carries CJK glyphs; upstream's bundled
    # NotoSans-Regular.ttf has 3176 glyphs and no Han characters at all, so the
    # default fontset must not fall back to it or Chinese labels render blank.
    default = next(x for x in fonts if x.get('id') == 'Default')
    default_faces = {f.text for f in default.iter('filename')}
    if 'NotoSans-Regular.ttf' in default_faces:
        raise SystemExit('default fontset still references the CJK-less NotoSans face')
    for face in default_faces:
        if face not in CJK_FALLBACK_FACES:
            raise SystemExit('default fontset uses an unverified face: ' + face)
    return {
        'version': root.get('version'),
        'settings_entries': len(entries),
        'fontsets': [x.get('id') for x in fonts],
        'default_faces': sorted(default_faces),
    }


def stage(args):
    spec = lock()
    source = Path(args.source)
    head = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if head != spec['commit']:
        raise SystemExit('Contuary source is at %s, expected %s' % (head, spec['commit']))
    dirty = subprocess.check_output(['git', '-C', str(source), 'status', '--porcelain',
                                     '--untracked-files=no'], text=True)
    if dirty.strip():
        raise SystemExit('Contuary source has local changes; refusing to package')
    destination = Path(args.destination)
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination,
                    ignore=shutil.ignore_patterns('.git', '.github', '.gitignore',
                                                  '.gitattributes', 'tools', 'CLAUDE.md'))
    applied = apply_patches(destination, PROJECT / 'patches' / 'contuary')
    report = verify(destination)
    report['commit'] = head
    report['patches'] = applied
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True)
    p.add_argument('--destination', required=True)
    stage(p.parse_args())
