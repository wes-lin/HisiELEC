#!/usr/bin/env python3
"""Read-only ELF dependency audit. Does not load or execute target objects."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('files', nargs='+', type=Path)
parser.add_argument('--readelf', default='readelf')
args = parser.parse_args()
results = []
for path in args.files:
    resolved = path.resolve(strict=True)
    def read(*flags):
        return subprocess.check_output([args.readelf, *flags, str(resolved)], text=True)
    header, dynamic, versions = read('-h'), read('-d'), read('-V')
    needs = versions.split('Version needs section', 1)[-1] if 'Version needs section' in versions else ''
    required = sorted(set(re.findall(r'Name: ((?:GLIBC|GLIBCXX|CXXABI)_[A-Za-z0-9_.]+)', needs)))
    def field(name):
        match = re.search(r'^\s*' + re.escape(name) + r':\s*(.*)$', header, re.M)
        return match.group(1) if match else None
    results.append(dict(path=str(path), resolved=str(resolved),
        sha256=hashlib.sha256(resolved.read_bytes()).hexdigest(),
        elf_class=field('Class'), machine=field('Machine'),
        needed=re.findall(r'\(NEEDED\).*?\[(.*?)\]', dynamic),
        required_symbol_versions=required))
print(json.dumps(results, indent=2))
