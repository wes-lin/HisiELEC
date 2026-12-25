#!/usr/bin/env python3
"""Prepare the HisiELEC layer for Debian's offline rootfs adapter."""
import argparse
import filecmp
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

PROJECT = Path(__file__).resolve().parents[1]
PACKAGES = ['libasound2-data', 'xkb-data', 'libx11-data', 'fonts-dejavu-core',
            'fonts-wqy-microhei', 'systemd-timesyncd', 'libstdc++6', 'libgcc-s1',
            'libatomic1', 'libsmbclient', 'libnfs13']
# Python build tree (Makefile, libpython3.11.a, python.o): needed to compile the
# interpreter, never at runtime.  Dropping it saves ~57 MiB per image.
COMPILE_ONLY = ('lib/python3.11/config-3.11-aarch64-linux-gnu',)
# Development-only corners of the bundled interpreter: pip's bootstrap wheels,
# the IDLE/Tk demos and the 2to3 translator.  Nothing starts them at runtime and
# no Kodi add-on imports them; the Tk bindings have no _tkinter module to load
# anyway, so keeping the directory would only be dead weight.
PYTHON_DEAD_WEIGHT = ('lib/python3.11/ensurepip', 'lib/python3.11/idlelib',
                      'lib/python3.11/turtledemo', 'lib/python3.11/tkinter',
                      'lib/python3.11/lib2to3')
# Eggs tagged for another platform can never be imported on this device, and a
# second egg of an already installed project is a leftover from an older pip
# run.  Both are pure waste in the image.
FOREIGN_PLATFORM = ('-linux-x86_64', '-linux-i686', '-linux-armv7l', '-win32',
                    '-win-amd64', '-macosx')
# Kodi's C API headers and CMake glue only matter to a compiler, and the image
# ships no toolchain: nothing loads them at runtime.
RUNTIME_UNUSED = ('include', 'lib/kodi/cmake', 'share/kodi/cmake')
# The two interpreter names are the same 33 MiB binary.  Debian itself ships
# python3 as a symlink, so the image carries one copy plus a link.
ALIASES = {'bin/python3': 'python3.11'}


def strip_candidates():
    """Cross strip binaries able to rewrite AArch64 ELF files on this host."""
    explicit = os.environ.get('HISIELEC_STRIP')
    if explicit:
        return [explicit]
    return [str(PROJECT.parent / 'HiSTBLinuxV100R005C00SPC060-6.12' / 'tools/linux/toolchains'
                / 'aarch64-histbv100-linux/bin/aarch64-histbv100-linux-strip'),
            'aarch64-linux-gnu-strip', 'aarch64-histbv100-linux-strip']


def resolve_strip():
    for candidate in strip_candidates():
        path = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if path:
            return path
    return None


def is_elf(path):
    if path.is_symlink() or not path.is_file():
        return False
    # Kernel modules stay byte-identical to the common SDK package: the image
    # packager verifies them against it and depmod reads their symbol tables.
    if path.suffix == '.ko' or '.ko.' in path.name:
        return False
    with path.open('rb') as stream:
        return stream.read(4) == b'\x7fELF'


def tree_bytes(directory):
    """Bytes stored in regular files below ``directory`` (symlinks excluded)."""
    return sum(path.stat().st_size for path in directory.rglob('*')
               if path.is_file() and not path.is_symlink())


def referenced_eggs(app):
    """Egg names pinned by ``.pth`` files; those must survive the duplicate purge."""
    names = set()
    for pth in sorted(app.glob('lib/python3.*/site-packages/*.pth')):
        for line in pth.read_text(errors='replace').splitlines():
            entry = line.strip()
            if entry and not entry.startswith(('#', 'import ', 'import\t')):
                names.add(Path(entry).name)
    return names


def prune_site_packages(app, trimmed):
    """Drop eggs that cannot be imported here and stale copies of one project."""
    site = next(iter(sorted(app.glob('lib/python3.*/site-packages'))), None)
    if site is None:
        return
    pinned = referenced_eggs(app)
    projects = {}
    for entry in sorted(site.iterdir()):
        if not entry.name.endswith('.egg'):
            continue
        if any(token in entry.name for token in FOREIGN_PLATFORM):
            size = tree_bytes(entry) if entry.is_dir() else entry.stat().st_size
            shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
            trimmed['foreign_eggs'].append({'path': str(entry.relative_to(app)),
                                           'reclaimed_bytes': size})
            trimmed['reclaimed_bytes'] += size
            continue
        projects.setdefault(entry.name.split('-')[0], []).append(entry)
    for found in projects.values():
        if len(found) < 2:
            continue
        keep = next((item for item in found if item.name in pinned), None)
        if keep is None:
            keep = max(found, key=lambda item: item.stat().st_mtime)
        for item in found:
            if item is keep:
                continue
            size = tree_bytes(item) if item.is_dir() else item.stat().st_size
            shutil.rmtree(item) if item.is_dir() else item.unlink()
            trimmed['duplicate_eggs'].append({'path': str(item.relative_to(app)),
                                              'kept': str(keep.relative_to(app)),
                                              'reclaimed_bytes': size})
            trimmed['reclaimed_bytes'] += size
    # easy-install.pth lists every egg that was installed; drop the entries that
    # now point nowhere so the image does not advertise missing distributions.
    for pth in sorted(site.glob('*.pth')):
        original = pth.read_text(errors='replace').splitlines()
        kept = [line for line in original
                if not line.strip() or line.strip().startswith(('#', 'import ', 'import\t'))
                or (site / Path(line.strip())).exists()]
        if kept != original:
            pth.write_text('\n'.join(kept) + '\n')


def release_application(app, strip):
    """Remove build-only and duplicated payload from the image copy of the app.

    Only the overlay copy is touched: the packaged application keeps its debug
    information so a crash report can still be symbolized from the build tree.
    """
    trimmed = {'compile_only_removed': [], 'dead_weight_removed': [],
               'foreign_eggs': [], 'duplicate_eggs': [], 'aliases': [],
               'stripped': [], 'reclaimed_bytes': 0}

    for relative in COMPILE_ONLY + PYTHON_DEAD_WEIGHT + RUNTIME_UNUSED:
        path = app / relative
        if path.is_symlink() or not path.exists():
            continue
        freed = tree_bytes(path) if path.is_dir() else path.stat().st_size
        shutil.rmtree(path) if path.is_dir() else path.unlink()
        key = 'compile_only_removed' if relative in COMPILE_ONLY else 'dead_weight_removed'
        trimmed[key].append(relative)
        trimmed['reclaimed_bytes'] += freed

    prune_site_packages(app, trimmed)

    for alias, target in ALIASES.items():
        source = app / alias
        destination = source.parent / target
        if not (source.is_file() and destination.is_file()):
            continue
        if source.is_symlink() or destination.is_symlink():
            continue
        if not filecmp.cmp(source, destination, shallow=False):
            print('Keeping %s: it differs from %s' % (alias, target))
            continue
        freed = source.stat().st_size
        source.unlink()
        source.symlink_to(target)
        trimmed['aliases'].append({'path': alias, 'target': target})
        trimmed['reclaimed_bytes'] += freed

    if strip is None:
        print('No AArch64 strip found; debug sections stay in the image')
        return trimmed
    for path in sorted(app.rglob('*')):
        if not is_elf(path):
            continue
        before = path.stat().st_size
        result = subprocess.run([strip, '--strip-unneeded', str(path)],
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise SystemExit('strip failed for %s: %s' % (path, result.stderr.strip()))
        after = path.stat().st_size
        if after < before:
            trimmed['stripped'].append({'path': str(path.relative_to(app)),
                                        'saved_bytes': before - after})
            trimmed['reclaimed_bytes'] += before - after
    return trimmed


def refresh_manifest(app, trimmed):
    """Keep the packaged manifest honest after the image-side trim."""
    manifest_path = app / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    gone = tuple(item.rstrip('/') + '/'
                 for item in trimmed['compile_only_removed'] + trimmed['dead_weight_removed'])
    aliased = {item['path'] for item in trimmed['aliases']}
    dropped = {item['path'] for item in trimmed['foreign_eggs'] + trimmed['duplicate_eggs']}
    files = []
    for entry in manifest['files']:
        if entry['path'] in aliased or entry['path'] in dropped:
            continue
        if entry['path'].startswith(gone):
            continue
        path = app / entry['path']
        if not path.is_file() or path.is_symlink():
            continue
        data = path.read_bytes()
        files.append({'path': entry['path'], 'size': len(data),
                      'sha256': hashlib.sha256(data).hexdigest()})
    links = [item for item in manifest.get('links', []) if item['path'] not in aliased]
    links.extend({'path': item['path'], 'target': item['target']} for item in trimmed['aliases'])
    manifest['files'] = files
    manifest['links'] = links
    manifest['image_trim'] = trimmed
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n')


def prepare(args):
    status = subprocess.check_output(['debugfs', '-R', 'cat /var/lib/dpkg/status', str(args.base)],
                                     text=True, stderr=subprocess.DEVNULL)
    installed = set()
    for paragraph in status.split('\n\n'):
        fields = dict(line.split(': ', 1) for line in paragraph.splitlines() if ': ' in line and not line.startswith(' '))
        if fields.get('Status') == 'install ok installed':
            installed.add(fields.get('Package'))
    missing = sorted(set(PACKAGES) - installed)
    if missing:
        raise SystemExit('HisiELEC base lacks packages: ' + ', '.join(missing)
                         + '\nCreate the base with bash ../HiSTBLinuxV100R005C00SPC060-6.12/build.sh hisielec-base; no incomplete image was published.')
    if not (args.application / 'manifest.json').is_file() or not (args.application / 'lib/kodi/kodi-histb').is_file():
        raise SystemExit('Build/package the HisiELEC application first (scripts/package-prototype.py)')
    if args.output.exists():
        raise SystemExit('overlay destination already exists: ' + str(args.output))
    subprocess.run(['python3', str(PROJECT / 'scripts/iptv-package.py'), '--check',
                    str(args.application / 'share/kodi/addons/pvr.iptvsimple')], check=True)
    app = args.output / 'opt/hisielec'
    shutil.copytree(args.application, app, symlinks=True)
    shutil.rmtree(app / 'modules', ignore_errors=True)
    shutil.copytree(args.platform / 'gpu', app / 'modules')
    for name in ['start-kodi.sh', 'kodi-session.sh', 'prepare-platform.sh', 'check-platform.sh',
                 'kodi-control', 'kodi-rpc.py', 'hisielec-standby.sh', 'prepare-display.sh', 'gui-mode.py',
                 'system-switch-label.py']:
        shutil.copy2(PROJECT / 'runtime' / name, app / name)
    subprocess.run(['python3', str(PROJECT / 'scripts/configure-bookworm-skin.py'), str(app)], check=True)
    fonts = app / 'etc/fonts'
    fonts.mkdir(parents=True, exist_ok=True)
    (fonts / 'fonts.conf').write_text('<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "fonts.dtd">\n'
                                    '<fontconfig><dir>/usr/share/fonts</dir><cachedir>/var/cache/hisielec</cachedir></fontconfig>\n')
    userdata = app / 'default-userdata'
    userdata.mkdir(exist_ok=True)
    (userdata / 'sources.xml').write_text('<sources><video><default pathversion="1"/>'
        '<source><name>TF / USB media</name><path pathversion="1">/mnt/media/</path>'
        '<allowsharing>false</allowsharing></source></video></sources>\n')
    units = args.output / 'etc/systemd/system'
    units.mkdir(parents=True)
    for name in ['hisielec.service', 'hisielec-display.service', 'hisielec-power.service', 'hisielec-settings.service']:
        (units / name).write_text((PROJECT / 'runtime' / name).read_text().replace('@APP@', '/opt/hisielec'))
    wants = units / 'multi-user.target.wants'
    wants.mkdir()
    for name in ['hisielec.service', 'hisielec-power.service', 'hisielec-settings.service']:
        (wants / name).symlink_to('../' + name)
    logind = args.output / 'etc/systemd/logind.conf.d'
    logind.mkdir(parents=True)
    shutil.copy2(PROJECT / 'runtime/logind-power-key.conf', logind / '50-hisielec-power.conf')
    # The remote is a USB dongle with no working hardware wakeup, so a real S3
    # suspend can never be woken. Keep only the designed display standby.
    sleepconf = args.output / 'etc/systemd/sleep.conf.d'
    sleepconf.mkdir(parents=True)
    shutil.copy2(PROJECT / 'runtime/sleep-no-suspend.conf',
                 sleepconf / '50-hisielec-no-suspend.conf')
    (args.output / 'etc/hostname').write_text('HisiELEC\n')
    hosts = subprocess.check_output(['debugfs', '-R', 'cat /etc/hosts', str(args.base)], text=True,
                                    stderr=subprocess.DEVNULL).splitlines()
    hosts = [line for line in hosts if not line.split()[:1] == ['127.0.1.1']]
    (args.output / 'etc/hosts').write_text('\n'.join(hosts) + '\n127.0.1.1 HisiELEC\n')
    trimmed = release_application(app, resolve_strip())
    refresh_manifest(app, trimmed)
    print('Trimmed image copy: recovered %.1f MiB' % (trimmed['reclaimed_bytes'] / (1024 * 1024)))
    print(args.output)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--application', type=Path, required=True)
    p.add_argument('--platform', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    prepare(p.parse_args())
