#!/usr/bin/env python3
"""Delegate packaging to the shared SDK implementation."""
import os
from pathlib import Path
import runpy
project = Path(__file__).resolve().parents[1]
sdk = Path(os.environ.get('HISIELEC_SDK', project.parent / 'HiSTBLinuxV100R005C00SPC060-6.12'))
os.environ.setdefault('HISIELEC_WORK', str(project.parent / 'build/hisielec'))
runpy.run_path(str(sdk / 'scripts/kernel612/build/platform-package.py'), run_name='__main__')
