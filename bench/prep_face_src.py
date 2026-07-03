"""Prépare l'image visage pour la projection caméra : le fond (gris studio)
serait baké tel quel autour du visage sur la tête -> on le remplace par la
couleur de PEAU médiane du bord du visage, avec une transition adoucie.
Le rectangle projeté se fond alors dans la tête au lieu de faire une plaque.

Usage : python bench/prep_face_src.py <in.png> <out.png>
"""
import sys

import numpy as np
from PIL import Image, ImageFilter
from rembg import new_session, remove

IN, OUT = sys.argv[1], sys.argv[2]

img = Image.open(IN).convert("RGBA")
cut = remove(img, session=new_session("isnet-general-use"))
arr = np.asarray(cut).astype(np.float32)
rgb, alpha = arr[..., :3], arr[..., 3] / 255.0

# couleur de remplissage = CHAIR CLAIRE du visage (verdict user 2026-07-02 :
# la médiane du bord du masque était trop SOMBRE -> le tour de tête jurait
# avec la peau pâle). On prend la médiane des pixels de peau dans la bande
# claire de luminance (65e-90e percentile du premier plan) : assez haut pour
# éviter ombres/yeux/narines, sous les hautes lumières spéculaires.
a_img = Image.fromarray((alpha * 255).astype(np.uint8))
fg = alpha > 0.9
lum = rgb @ np.array([0.299, 0.587, 0.114])
lo, hi = np.percentile(lum[fg], [80, 95])
pale = fg & (lum >= lo) & (lum <= hi)
if pale.sum() < 500:  # secours : tout le premier plan
    pale = fg
fill = np.median(rgb[pale], axis=0)
print(f"[prep] pixels chair claire: {int(pale.sum())} (lum {lo:.0f}-{hi:.0f})  couleur de fond = {fill.astype(int)}", flush=True)

# alpha adouci pour la composition (transition ~15 px, pas de bord dur)
a_soft = np.asarray(a_img.filter(ImageFilter.GaussianBlur(7))).astype(np.float32) / 255.0
a_soft = np.clip(a_soft, 0, 1)[..., None]
out = rgb * a_soft + fill[None, None, :] * (1 - a_soft)
Image.fromarray(out.astype(np.uint8), "RGB").save(OUT)
# sidecar : la couleur de fond exacte (sRGB 0-255), lue par project_face.py
# pour remplir le reste de la tête avec la MÊME teinte -> couture invisible.
with open(OUT + ".fill.txt", "w") as f:
    f.write(",".join(str(int(c)) for c in fill))

# sidecar de CADRAGE AUTO (pipeline 100% automatique, exigence user) : mesure
# où le visage est réellement DANS son image -> project_face en déduit zoom
# (FACE_SHRINK) et décalage vertical (FACE_V_OFFSET) sans réglage manuel.
ys2, xs2 = np.where(alpha > 0.5)
H2, W2 = alpha.shape
bbox_w_frac = (xs2.max() - xs2.min() + 1) / W2
# centre vertical du visage en coordonnées v (0=bas, 1=haut de l'image)
face_center_v = 1.0 - ((ys2.min() + ys2.max()) / 2) / H2
shrink_auto = float(np.clip(bbox_w_frac / 0.9, 0.6, 1.2))
voff_auto = float(np.clip(face_center_v - 0.5, -0.12, 0.12))
with open(OUT + ".frame.txt", "w") as f:
    f.write(f"{shrink_auto:.4f},{voff_auto:.4f}")
print(f"[prep] cadrage auto : bbox_w={bbox_w_frac:.2f} centre_v={face_center_v:.2f} "
      f"-> shrink={shrink_auto:.3f} v_offset={voff_auto:+.3f}", flush=True)
print(f"[prep] -> {OUT} (+ .fill.txt + .frame.txt)", flush=True)
