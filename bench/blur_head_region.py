"""Lisse la TÊTE d'une image concept détourée (RGBA) : flou gaussien fort sur
la bande haute de la silhouette -> efface les traits (bouche/yeux) tout en
gardant le dégradé d'ombrage de l'œuf. Les vues MV-Adapter suivent la
référence -> le mesh sort avec une tête lisse, le corps garde ses détails.

Usage : python bench/blur_head_region.py <in_cut.png> <out_cut.png> [head_frac=0.20] [sigma=22]
"""
import sys

import numpy as np
from PIL import Image, ImageFilter

IN, OUT = sys.argv[1], sys.argv[2]
FRAC = float(sys.argv[3]) if len(sys.argv) > 3 else 0.20
SIGMA = float(sys.argv[4]) if len(sys.argv) > 4 else 22.0

img = Image.open(IN).convert("RGBA")
arr = np.asarray(img).astype(np.float32)
alpha = arr[..., 3] / 255.0
ys, xs = np.where(alpha > 0.5)
y0, y1 = ys.min(), ys.max()
head_bottom = int(y0 + (y1 - y0) * FRAC)

blurred = np.asarray(img.filter(ImageFilter.GaussianBlur(SIGMA))).astype(np.float32)

# poids de fondu : 1 dans la tête, ->0 sur ~8% de hauteur sous la limite
h_feather = max(int((y1 - y0) * 0.08), 8)
rows = np.arange(arr.shape[0], dtype=np.float32)
w = np.clip((head_bottom + h_feather - rows) / h_feather, 0, 1)[:, None]
w = w * (alpha > 0.1)  # seulement sur la silhouette

arr[..., :3] = blurred[..., :3] * w[..., None] + arr[..., :3] * (1 - w[..., None])
Image.fromarray(arr.astype(np.uint8)).save(OUT)
print(f"[blurhead] tête lissée (y<{head_bottom}, sigma={SIGMA}) -> {OUT}", flush=True)
