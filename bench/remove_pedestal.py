"""Retire un socle/pedestal du bas d'une image détourée RGBA : dans la bande
basse de la silhouette, efface l'alpha des pixels SOMBRES (socle gris foncé)
en gardant les pixels pâles (pieds). Usage :
  python bench/remove_pedestal.py <in_cut.png> <out_cut.png> [lum_thresh=0.45] [band=0.15]
"""
import sys

import numpy as np
from PIL import Image

IN, OUT = sys.argv[1], sys.argv[2]
LUM = float(sys.argv[3]) if len(sys.argv) > 3 else 0.45
BAND = float(sys.argv[4]) if len(sys.argv) > 4 else 0.15

img = np.asarray(Image.open(IN).convert("RGBA")).astype(np.float32)
alpha = img[..., 3] / 255.0
ys, xs = np.where(alpha > 0.1)
y0, y1 = ys.min(), ys.max()
band_top = int(y1 - (y1 - y0) * BAND)
lum = (img[..., :3] @ np.array([0.299, 0.587, 0.114])) / 255.0
kill = (alpha > 0.05) & (lum < LUM)
kill[:band_top] = False
img[..., 3][kill] = 0
n = int(kill.sum())

# nettoyage final : ne garder que la PLUS GROSSE composante connexe d'alpha
# franc (le corps) -> élimine les résidus pâles du socle + le voile
# semi-transparent (rembg) qui feraient des fragments au meshing.
from scipy import ndimage
solid = img[..., 3] / 255.0 > 0.55
lab, nlab = ndimage.label(solid)
if nlab > 1:
    sizes = ndimage.sum(solid, lab, range(1, nlab + 1))
    keep = 1 + int(np.argmax(sizes))
    img[..., 3][lab != keep] = 0
    print(f"[pedestal] composantes: {nlab}, gardé la plus grosse ({int(sizes.max())} px)", flush=True)
else:
    img[..., 3][~solid] = 0

# bande basse : alpha FRANC exigé (0.85) -> supprime les mèches floues de
# pieds/socle que rembg laisse (silhouette nette pour le meshing)
soft = (img[..., 3] / 255.0 < 0.85)
soft[:band_top] = False
img[..., 3][soft] = 0

Image.fromarray(img.astype(np.uint8)).save(OUT)
print(f"[pedestal] {n} px de socle effacés (bande y>{band_top}, lum<{LUM}) -> {OUT}", flush=True)
