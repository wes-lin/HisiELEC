#!/usr/bin/env python3
"""Generate a small, original PGS SUP fixture (Pillow required on the host).

Mux with a test video using ffmpeg -i video.mkv -i fixture.sup -map 0
-map 1:0 -c copy -disposition:s:0 default output.mkv.
"""
import argparse
from itertools import groupby
from pathlib import Path
import struct
from PIL import Image, ImageDraw, ImageFont

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('output', type=Path)
a = p.parse_args()
width, height = 480, 90
bitmap = Image.new('L', (width, height))
small = Image.new('L', (160, 20))
ImageDraw.Draw(small).text((2, 2), 'PGS BITMAP TEST', font=ImageFont.load_default(), fill=1)
bitmap.paste(small.resize((480, 60), resample=0), (0, 15))
ImageDraw.Draw(bitmap).rectangle((0, 0, width-1, height-1), outline=2, width=3)
rle = bytearray()
for y in range(height):
    for color, pixels in groupby(bitmap.crop((0, y, width, y+1)).getdata()):
        count = sum(1 for _ in pixels)
        flags = (0x80 if color else 0) | (0x40 if count > 63 else 0)
        rle.extend((0, flags | (count >> 8 if count > 63 else count)))
        if count > 63:
            rle.append(count & 255)
        if color:
            rle.append(color)
    rle.extend((0, 0))


def segment(kind, data, pts):
    return b'PG' + struct.pack('>IIBH', pts, 0, kind, len(data)) + data


pcs = struct.pack('>HHBHBBBB', 1920, 1080, 0x10, 0, 0x80, 0, 0, 1)
pcs += struct.pack('>HBBHH', 0, 0, 0, 720, 880)
wds = struct.pack('>BBHHHH', 1, 0, 0, 0, 1920, 1080)
palette = bytes([0, 0, 0, 16, 128, 128, 0, 1, 235, 128, 128, 255,
                 2, 210, 146, 16, 255])
obj = struct.pack('>HBB', 0, 0, 0xc0) + (len(rle)+4).to_bytes(3, 'big')
obj += struct.pack('>HH', width, height) + rle
data = b''.join(segment(kind, body, 90000) for kind, body in
                [(0x16, pcs), (0x17, wds), (0x14, palette), (0x15, obj), (0x80, b'')])
clear = struct.pack('>HHBHBBBB', 1920, 1080, 0x10, 1, 0, 0, 0, 0)
data += segment(0x16, clear, 8*90000) + segment(0x80, b'', 8*90000)
a.output.write_bytes(data)
print(a.output, len(data), 'bytes')
