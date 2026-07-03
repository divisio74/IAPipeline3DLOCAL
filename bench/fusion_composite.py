#!/usr/bin/env python
"""PIPELINE HYBRIDE — étape "composite" : colle la tête de brainrot détourée
sur le concept de corps (dont la tête a été gommée par blur_head_region).

Usage : python bench/fusion_composite.py <corps_02_cut.png> <tete.png> <out.png>
        [--width 340] [--cx 470] [--cy 235]
  --width : largeur de la tête collée en pixels (30-40 % du corps)
  --cx/--cy : centre de collage (position du cou/tête gommée sur l'image 1024)
"""
import argparse

import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("body")
ap.add_argument("head")
ap.add_argument("out")
ap.add_argument("--width", type=int, default=340)
ap.add_argument("--cx", type=int, default=470)
ap.add_argument("--cy", type=int, default=235)
a = ap.parse_args()

body = Image.open(a.body).convert("RGBA")
head = Image.open(a.head).convert("RGBA")
alpha = np.asarray(head)[:, :, 3]
ys, xs = np.where(alpha > 10)
head = head.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
h = int(head.height * a.width / head.width)
head = head.resize((a.width, h), Image.LANCZOS)
comp = body.copy()
comp.alpha_composite(head, (a.cx - a.width // 2, a.cy - h // 2))
comp.save(a.out)
print(f"[composite] tete {a.width}x{h} collee en ({a.cx},{a.cy}) -> {a.out}")
