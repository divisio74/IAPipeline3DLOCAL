#!/usr/bin/env python
"""MODE TÊTE-BRAINROT : nettoie un mesh de tête téléchargé (rbx_mesh_fetch.py)
pour en faire NOTRE asset propre :
 - garde une tranche sur l'axe long (--keep-below OU --keep-above) ;
 - option --floor-y : vire ce qui pend sous ce niveau (ex. baskets Tralalero) ;
 - recentre l'origine sur le centre de la bbox restante (=> le rendu MeshPart
   remplira exactement la boîte Size, fini le piège d'origine décentrée) ;
 - garde couleurs par sommet OU UVs (+ --texture pour embarquer l'image).

Exemples :
  croco  : cut_brainrot_head.py in.glb out.glb --keep-below 0
  requin : cut_brainrot_head.py in.glb out.glb --keep-above 1.6 --floor-y -0.6 \
           --texture bench/brainrot_src/tralalero_tex.png
"""
import argparse

import numpy as np
import trimesh

ap = argparse.ArgumentParser()
ap.add_argument("infile")
ap.add_argument("outfile")
ap.add_argument("--axis", type=int, default=2)
ap.add_argument("--keep-below", type=float, default=None)
ap.add_argument("--keep-above", type=float, default=None)
ap.add_argument("--floor-y", type=float, default=None)
ap.add_argument("--texture", default=None)
a = ap.parse_args()
assert (a.keep_below is None) != (a.keep_above is None), "un seul de --keep-below/--keep-above"

m = trimesh.load(a.infile, force="mesh", process=False)
vc = getattr(m.visual, "vertex_colors", None)
uv = getattr(m.visual, "uv", None)
if vc is not None:
    vc = np.asarray(vc)
if uv is not None:
    uv = np.asarray(uv)
v, f = np.asarray(m.vertices), np.asarray(m.faces)
print(f"[cut] entrée : {len(v)} verts, {len(f)} faces, bbox {m.bounds.round(2).tolist()}")

if a.keep_below is not None:
    keep_v = v[:, a.axis] < a.keep_below
else:
    keep_v = v[:, a.axis] > a.keep_above
if a.floor_y is not None:
    keep_v &= v[:, 1] > a.floor_y
keep_f = keep_v[f].all(axis=1)          # face gardée si TOUS ses sommets passent
f2 = f[keep_f]
used = np.unique(f2)
remap = np.full(len(v), -1, dtype=np.int64)
remap[used] = np.arange(len(used))
v2, f2 = v[used], remap[f2]
center = (v2.min(axis=0) + v2.max(axis=0)) / 2
v2 = v2 - center                        # origine = centre bbox
print(f"[cut] gardé : {len(v2)} verts, {len(f2)} faces ; recentré de {center.round(3).tolist()}")
print(f"[cut] bbox finale : {v2.min(axis=0).round(3).tolist()} -> {v2.max(axis=0).round(3).tolist()}")

out = trimesh.Trimesh(vertices=v2, faces=f2, process=False)
if uv is not None:
    material = None
    if a.texture:
        from PIL import Image
        material = trimesh.visual.material.SimpleMaterial(image=Image.open(a.texture))
        print(f"[cut] texture embarquée : {a.texture}")
    out.visual = trimesh.visual.TextureVisuals(uv=uv[used], material=material)
elif vc is not None and len(np.unique(vc[used].reshape(-1, 4), axis=0)) > 1:
    out.visual = trimesh.visual.ColorVisuals(out, vertex_colors=vc[used])
out.export(a.outfile)
print(f"[cut] -> {a.outfile}")
