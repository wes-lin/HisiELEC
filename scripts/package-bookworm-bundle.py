#!/usr/bin/env python3
"""Collect built Kodi/kernel outputs into an atomic, checksummed board bundle."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile

project = Path(__file__).resolve().parents[1]
work = Path(os.environ.get('HISIELEC_WORK', project.parent / 'build/hisielec'))
output = work / 'bookworm'
output.mkdir(parents=True, exist_ok=True)
subprocess.run(['python3', str(project / 'scripts/package-prototype.py')], check=True)
with (work / 'audit/bookworm-package-abi.json').open('w') as report:
    subprocess.run(['python3', str(project / 'scripts/check-runtime-abi.py'), str(output / 'prototype')], stdout=report, check=True)


def archive(name, directory, entries):
    destination = output / name
    temporary = destination.with_suffix(destination.suffix + '.tmp')
    try:
        subprocess.run(['tar', 'czf', str(temporary), '-C', str(directory), *entries], check=True)
        subprocess.run(['tar', 'tzf', str(temporary)], stdout=subprocess.DEVNULL, check=True)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def checksum_tree(directory):
    lines = [hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + str(p.relative_to(directory))
             for p in sorted(directory.rglob('*')) if p.is_file() and p.name != 'SHA256SUMS']
    (directory / 'SHA256SUMS').write_text('\n'.join(lines) + '\n')


app = archive('hisielec-kodi21.3-bookworm.tar.gz', output / 'prototype', ['.'])
sdk = Path(os.environ.get('HISIELEC_SDK', project.parent / 'HiSTBLinuxV100R005C00SPC060-6.12'))
platform = Path(os.environ.get('HISTB_PLATFORM_WORK', sdk / 'out/hi3798mv200_6.12/platform'))
candidate = platform / 'bookworm/kernel-candidate'
subprocess.run(['python3', str(sdk / 'scripts/kernel612/build/common-profile.py'), 'check', '--candidate', str(candidate)], check=True)
# Preserve the package layout expected by the board-side installer.
with tempfile.TemporaryDirectory(prefix='board-support.', dir=output) as temporary:
    support_tree = Path(temporary)
    shutil.copytree(candidate, support_tree / 'kernel-candidate')
    shutil.copytree(candidate / 'gpu', support_tree / 'gpu/modules')
    support = archive('board-support.tar.gz', support_tree, ['kernel-candidate', 'gpu/modules'])
with tempfile.TemporaryDirectory(prefix='bundle.', dir=output) as temporary:
    bundle = Path(temporary)
    shutil.copytree(project, bundle / 'HisiELEC', ignore=shutil.ignore_patterns('__pycache__', '.git'))
    for path in [app, support]:
        os.link(path, bundle / path.name)
    validation = output / 'validation.json'
    if validation.exists():
        shutil.copy2(validation, bundle / validation.name)
    (bundle / 'README.txt').write_text(
        'HisiELEC Debian 12 development bundle\n'
        'Check: bash HisiELEC/scripts/deploy-bookworm.sh --check\n'
        'Install: bash HisiELEC/scripts/deploy-bookworm.sh --install-deps --enable\n'
        'Run on the target board as root. Kernel switching remains manual.\n'
        'Instructions/limitations: HisiELEC/docs/DEBIAN12.md\n')
    checksum_tree(bundle)
    complete = archive('hisielec-debian12-basic.tar.gz', bundle, ['.'])
files = [app, support, complete]
(output / 'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + p.name + '\n' for p in files))
print(complete)
