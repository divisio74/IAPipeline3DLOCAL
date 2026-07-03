#!/usr/bin/env python
"""PIPELINE HYBRIDE — étape "tête" : détoure une capture Studio de tête de
brainrot (fond gris de la cabine) par clé chromatique. Plus fiable que rembg
qui mange les faces claires (nez de Patapim).

Usage : python bench/fusion_headcut.py <capture.png> <out.png> [x0 y0 x1 y1]
        (x0 y0 x1 y1 = rectangle de recadrage optionnel autour de la tête)
"""
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

IN, OUT = sys.argv[1], sys.argv[2]
img = Image.open(IN)
if len(sys.argv) >= 7:
    img = img.crop(tuple(int(v) for v in sys.argv[3:7]))

a = np.asarray(img.convert("RGB")).astype(np.int16)
lum = a.mean(axis=2)
sat = a.max(axis=2) - a.min(axis=2)
fg = (sat > 22) | (lum < 90)            # fond = gris clair désaturé
fg = ndimage.binary_opening(fg, iterations=2)
fg = ndimage.binary_fill_holes(fg)
lab, n = ndimage.label(fg)
if n > 1:
    sizes = ndimage.sum(fg, lab, range(1, n + 1))
    fg = lab == (1 + int(np.argmax(sizes)))
out = np.dstack([np.asarray(img.convert("RGB")), (fg * 255).astype(np.uint8)])
Image.fromarray(out).save(OUT)
print(f"[headcut] -> {OUT}")
