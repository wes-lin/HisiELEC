#!/usr/bin/env python3
"""Collect an installed Kodi prototype without copying a replacement libc."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
work = Path(os.environ.get('HISIELEC_WORK', root.parent / 'build/hisielec'))
sdk = Path(os.environ.get('HISIELEC_SDK', root.parent / 'HiSTBLinuxV100R005C00SPC060-6.12'))
installed = work / 'package/root/histb612-audio-test/hisielec-prototype'
base = work / 'bookworm/prototype'
if not (installed / 'lib/kodi/kodi-histb').is_file():
    raise SystemExit('Install Kodi successfully before packaging')
network_deps = work / 'bookworm/network-deps/manifest.json'
if not network_deps.is_file():
    raise SystemExit('Build Kodi with Debian SMB/NFS dependencies before packaging')
network_dynamic = subprocess.check_output(['readelf', '-d', str(installed / 'lib/kodi/kodi-histb')], text=True)
for soname in ['libsmbclient.so.0', 'libnfs.so.13']:
    if '[' + soname + ']' not in network_dynamic:
        raise SystemExit('Kodi was built without required network library: ' + soname)
# Run for normal builds and --reuse-kodi alike: never publish a system without
# the pinned binary IPTV addon. This only consumes build inputs, not device data.
subprocess.run(['bash', str(root / 'scripts/build-iptvsimple.sh')], check=True)
iptv = work / 'iptv-build/addon'
subprocess.run(['python3', str(root / 'scripts/iptv-package.py'), '--check', str(iptv)], check=True)
# Stage the pinned Contuary skin with the distribution patches applied. This
# only consumes build inputs; the image default skin is set from userdata, so
# the upstream checkout never carries device settings.
subprocess.run(['bash', str(root / 'scripts/build-contuary-skin.sh')], check=True)
contuary = work / 'contuary-build/addon'
shutil.copytree(installed, base, dirs_exist_ok=True)
shutil.copytree(iptv, base / 'share/kodi/addons/pvr.iptvsimple', dirs_exist_ok=True)
shutil.copytree(contuary, base / 'share/kodi/addons/skin.contuary', dirs_exist_ok=True)
(base / 'lib/kodi/addons').mkdir(parents=True, exist_ok=True)
shutil.copytree(root / 'addons', base / 'share/kodi/addons', dirs_exist_ok=True)
subprocess.run(['python3', str(root / 'scripts/configure-bookworm-skin.py'), str(base)], check=True)
if not (base / 'lib/kodi/kodi-histb').is_file():
    raise SystemExit('Install Kodi successfully before packaging')
prefix = work / 'depends/aarch64-linux-gnu-release'
(base / 'lib').mkdir(parents=True, exist_ok=True)
for path in (prefix / 'lib').glob('*.so*'):
    destination = base / 'lib' / path.name
    if destination.exists() or destination.is_symlink():
        destination.unlink()
    if path.is_symlink():
        destination.symlink_to(path.resolve().name)
    else:
        shutil.copy2(path, destination)
for name in ['alsa-lib', 'python3.11']:
    path = prefix / 'lib' / name
    if path.exists():
        shutil.copytree(path, base / 'lib' / name, dirs_exist_ok=True)
for name in ['python3.11', 'python3']:
    path = prefix / 'bin' / name
    if path.exists():
        (base / 'bin').mkdir(exist_ok=True)
        shutil.copy2(path.resolve(), base / 'bin' / name)
for path in (sdk / 'out/hi3798mv200/hi3798mv2dmo/lib64/share').glob('*.so*'):
    if path.name.startswith(('libhi_common.so', 'libhi_msp.so', 'libjpeg.so')):
        shutil.copy2(path.resolve(), base / 'lib' / path.name)
# Use Debian's matched C++ runtime for Samba/ICU and Kodi. Old SDK runtime
# copies can shadow the system library and break its versioned dependencies.
for pattern in ['libstdc++.so*', 'libgcc_s.so*', 'libatomic.so*']:
    for path in (base / 'lib').glob(pattern):
        path.unlink()
shutil.copy2(work / 'native-video/libhisielec-video.so', base / 'lib')
shutil.rmtree(base / 'modules', ignore_errors=True)
platform = Path(os.environ.get('HISTB_PLATFORM_WORK', sdk / 'out/hi3798mv200_6.12/platform')) / 'bookworm/kernel-candidate'
subprocess.run(['python3', str(sdk / 'scripts/kernel612/build/common-profile.py'), 'check', '--candidate', str(platform)], check=True)
shutil.copytree(platform / 'gpu', base / 'modules')
for name in ['start-kodi.sh', 'kodi-session.sh', 'gui-mode.py', 'kodi-rpc.py', 'kodi-control', 'prepare-platform.sh', 'check-platform.sh', 'hisielec.service', 'hisielec-settings.service', 'hisielec-display.service', 'hisielec-power.service', 'hisielec-standby.sh', 'logind-power-key.conf', 'prepare-display.sh', 'system-switch-label.py']:
    shutil.copy2(root / 'runtime' / name, base / name)
addon_lib = root / 'addons/script.hisielec.settings/resources/lib'
for name in ['network-service', 'network-service.py', 'network-address.py', 'network-dhcp-hook', 'enable-settings.sh', 'kodi-temperature', 'configure-kodi-defaults.py']:
    shutil.copy2(addon_lib / name, base / name)
shutil.copytree(root / 'runtime/userdata', base / 'default-userdata', dirs_exist_ok=True)
subprocess.run(['python3', str(root / 'scripts/check-product-defaults.py'), str(base)], check=True)
fonts = base / 'etc/fonts'
fonts.mkdir(parents=True, exist_ok=True)
(fonts / 'fonts.conf').write_text('''<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig><dir>/usr/share/fonts</dir><cachedir>/var/cache/hisielec</cachedir></fontconfig>
''')
cc = sdk / 'tools/linux/toolchains/aarch64-histbv100-linux/bin/aarch64-histbv100-linux-gcc'
subprocess.run([str(cc), '-O2', str(root / 'native/fb-mode.c'), '-o', str(base / 'fb-mode')], check=True)
subprocess.run([str(cc), '-O2', str(root / 'native/fb-grab.c'), '-o', str(base / 'fb-grab')], check=True)
subprocess.run(['bash', str(root / 'scripts/build-native-power.sh')], check=True)
for name in ['hisielec-hdmi', 'hisielec-powerd']:
    shutil.copy2(work / 'native-power' / name, base / name)
subprocess.run(['bash', str(root / 'scripts/build-startup.sh')], check=True)
shutil.copy2(work / 'startup/fb-startup', base / 'fb-startup')
shutil.copy2(work / 'startup/splash.ppm', base / 'startup.ppm')
manifest = {'status': 'development-prototype',
            'debian_runtime_packages': ['libstdc++6', 'libgcc-s1', 'libatomic1', 'libsmbclient', 'libnfs13'],
            'network_build_dependencies': json.loads(network_deps.read_text()),
            'source_lock': json.loads((root / 'sources.lock.json').read_text()),
            'project_sources': [], 'files': [], 'links': []}
for source in sorted(root.rglob('*')):
    if not source.is_file() or '.git' in source.parts or '__pycache__' in source.parts:
        continue
    manifest['project_sources'].append({'path': str(source.relative_to(root)),
                                       'sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
reserved = ('libc.so', 'libpthread.so', 'libm.so', 'libdl.so', 'librt.so', 'ld-linux', 'libstdc++.so', 'libgcc_s.so', 'libatomic.so')
for path in sorted(base.rglob('*')):
    if path.is_symlink():
        manifest['links'].append({'path': str(path.relative_to(base)), 'target': os.readlink(path)})
    if not path.is_file() or path.name == 'manifest.json':
        continue
    data = path.read_bytes()
    if path.parent == base / 'lib' and path.name.startswith(reserved):
        raise RuntimeError('Replacement system runtime in package: ' + str(path))
    if data.startswith(b'\x7fELF'):
        header = subprocess.check_output(['readelf', '-h', str(path)], text=True)
        if 'AArch64' not in header:
            raise RuntimeError('Non-AArch64 ELF in target package: ' + str(path))
        dynamic = subprocess.check_output(['readelf', '-d', str(path)], text=True)
        for line in dynamic.splitlines():
            if '(NEEDED)' in line and '/' in line.split('[', 1)[-1]:
                raise RuntimeError('Absolute DT_NEEDED in target package: ' + str(path) + ': ' + line.strip())
    manifest['files'].append({'path': str(path.relative_to(base)), 'size': len(data),
                              'sha256': hashlib.sha256(data).hexdigest()})
(base / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print(base)
print('Files:', len(manifest['files']))
