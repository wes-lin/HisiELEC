#!/usr/bin/env python3
"""Read Kodi's saved GUI size before initializing vendor EGL."""
import re
import sys
import xml.etree.ElementTree as ET

mode = '1080p'
try:
    root = ET.parse(sys.argv[1]).getroot()
    value = root.find("./setting[@id='videoscreen.screenmode']")
    text = value.text if value is not None else ''
    # Kodi serializes five-digit width + five-digit height + refresh/mode.
    if re.fullmatch(r'0128000720\d{3}\.\d{5}pstd', text or ''):
        mode = '720p'
except (OSError, ET.ParseError):
    pass
print(mode)
