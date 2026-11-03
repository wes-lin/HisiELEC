#!/usr/bin/env python3
"""Reject a target tree that needs a newer glibc than Debian 12."""
import argparse
import json
from pathlib import Path
import re
import subprocess
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('directory',type=Path)
p.add_argument('--max-glibc',default='2.36')
a=p.parse_args(); limit=tuple(map(int,a.max_glibc.split('.')))
report=[];failed=False
for path in sorted(a.directory.rglob('*')):
    if not path.is_file():continue
    with path.open('rb') as source:
        if source.read(4)!=b'\x7fELF':continue
    header=subprocess.check_output(['readelf','-h',str(path)],text=True)
    versions=subprocess.check_output(['readelf','-V',str(path)],text=True)
    needs=versions.split('Version needs section',1)[-1] if 'Version needs section' in versions else ''
    required=sorted(set(re.findall(r'Name: GLIBC_([0-9.]+)',needs)),key=lambda x:tuple(map(int,x.split('.'))))
    valid='AArch64' in header and all(tuple(map(int,v.split('.')))<=limit for v in required)
    report.append({'path':str(path),'required_glibc':required,'valid':valid})
    failed |= not valid
print(json.dumps(report,indent=2))
raise SystemExit(1 if failed else 0)
