#!/usr/bin/env python3
"""Colour statistics of one rectangle of an `xwd -root` dump (EGL-KOPPER-02).
Usage: xwd_window_stats.py <root.xwd> <x> <y> <w> <h> <out.png>
Prints one JSON line: rect (clamped to the root), dominant (share of the most common 0xRRGGBB),
colors (distinct 0xRRGGBB), black (share of 0x000000). Writes a half-size PNG of the rectangle."""
import json, struct, sys
from collections import Counter
from PIL import Image

path, x, y, w, h, png = sys.argv[1], *map(int, sys.argv[2:6]), sys.argv[6]
data = open(path, "rb").read()
hdr = struct.unpack(">25I", data[:100])
(hsize, _ver, fmt, depth, width, height, _xoff, byte_order, _unit, _bord, _pad, bpp, bpl, _vclass,
 rmask, gmask, bmask, _bprgb, _cmapent, ncolors) = hdr[:20]
if fmt != 2 or bpp != 32:
    sys.exit(f"unsupported xwd: format={fmt} bpp={bpp}")
off = hsize + ncolors * 12
order = "<" if byte_order == 0 else ">"
x0, y0 = max(0, x), max(0, y)
x1, y1 = min(width, x + w), min(height, y + h)
if x1 <= x0 or y1 <= y0:
    print(json.dumps({"rect": None, "dominant": None, "colors": None, "black": None}))
    sys.exit(0)

def shift(m):
    return (m & -m).bit_length() - 1

rs, gs, bs = shift(rmask), shift(gmask), shift(bmask)
c = Counter()
img = Image.new("RGB", (x1 - x0, y1 - y0))
px = img.load()
for row in range(y0, y1):
    line = data[off + row * bpl + x0 * 4: off + row * bpl + x1 * 4]
    for i, (v,) in enumerate(struct.iter_unpack(order + "I", line)):
        r, g, b = (v & rmask) >> rs, (v & gmask) >> gs, (v & bmask) >> bs
        c[(r << 16) | (g << 8) | b] += 1
        px[i, row - y0] = (r, g, b)
n = sum(c.values())
img.resize(((x1 - x0) // 2, (y1 - y0) // 2)).save(png)
print(json.dumps({"rect": [x0, y0, x1 - x0, y1 - y0], "dominant": round(c.most_common(1)[0][1] / n, 4),
                  "colors": len(c), "black": round(c.get(0, 0) / n, 4), "depth": depth}))
