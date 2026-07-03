#!/usr/bin/env python
"""Génère une image de VISAGE dédiée (portrait, symétrique, net) pour la
technique de projection caméra sur la tête du golem.

v2 (2026-07-02, verdict user) : la corrélation de couleurs corps/visage doit
se faire À LA GÉNÉRATION, pas en post-traitement (le transfert a posteriori
"blanchit"). --palette-from <glb|png> : extrait la palette dominante de la
texture du corps (k-means) et l'injecte EN MOTS dans le prompt SDXL.

Usage : python bench/gen_face_projection.py <out.png> [seed] [--palette-from mesh.glb]
"""
import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("seed", nargs="?", type=int, default=101)
ap.add_argument("--palette-from", default=None,
                help="GLB (texture embarquée) ou PNG : source de la palette corps")
ap.add_argument("--desc", default="flesh golem",
                help="description courte du monstre pour le prompt visage")
args = ap.parse_args()


def load_texture_rgb(path):
    p = str(path)
    if p.lower().endswith((".png", ".jpg", ".jpeg")):
        from PIL import Image
        return np.asarray(Image.open(p).convert("RGB"))
    import trimesh
    sc = trimesh.load(p)
    geoms = list(sc.geometry.values()) if hasattr(sc, "geometry") else [sc]
    for g in geoms:
        mat = getattr(g.visual, "material", None)
        img = getattr(mat, "baseColorTexture", None)
        if img is not None:
            return np.asarray(img.convert("RGB"))
    raise SystemExit(f"[face] pas de texture dans {p}")


def kmeans_palette(rgb_img, k=5, iters=14):
    px = rgb_img[::4, ::4].reshape(-1, 3).astype(np.float32) / 255.0
    px = px[px.max(axis=1) > 0.10]                      # retire padding noir
    rng = np.random.default_rng(0)
    if len(px) > 60000:
        px = px[rng.choice(len(px), 60000, replace=False)]
    ctr = px[rng.choice(len(px), k, replace=False)]
    for _ in range(iters):
        d = ((px[:, None, :] - ctr[None, :, :]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                ctr[j] = px[m].mean(0)
    w = np.bincount(lab, minlength=k) / len(lab)
    order = np.argsort(-w)
    return ctr[order], w[order]


# vocabulaire chair/horreur : le nom le plus proche (L2) de chaque centre
COLOR_NAMES = [
    # verts maladifs DÉSATURÉS, ancrés sur les clusters k-means RÉELS du
    # bloater (mes 1res ancres vertes trop saturées perdaient contre
    # mauve/sépia : les verts de peau ont G à peine > R)
    # rouges chair/écorché (mêmes leçon que les verts : ancrer sur les
    # clusters réels, sinon les rouges partent en "olive/brun")
    # gris-bleus cendreux (ajout préventif : chaque nouvelle palette de corps
    # doit avoir ses noms, sinon traduction fausse dans le prompt du portrait)
    ((0.72, 0.75, 0.78), "pale ash blue-grey"),
    ((0.52, 0.56, 0.62), "cold slate grey"),
    ((0.35, 0.39, 0.45), "dark slate blue"),
    ((0.19, 0.21, 0.26), "murky blue-black"),
    ((0.78, 0.46, 0.47), "pale flesh pink"),
    ((0.65, 0.32, 0.35), "raw muscle red"),
    ((0.47, 0.18, 0.20), "deep crimson red"),
    ((0.22, 0.09, 0.12), "dark blood red"),
    ((0.68, 0.68, 0.57), "pale sage green"),
    ((0.48, 0.49, 0.39), "sickly olive green"),
    ((0.34, 0.33, 0.21), "dark olive green"),
    ((0.17, 0.16, 0.11), "murky dark olive"),
    ((0.93, 0.91, 0.86), "bone white"),
    ((0.83, 0.78, 0.72), "pale ashen ivory"),
    ((0.72, 0.65, 0.58), "dusty warm grey"),
    ((0.66, 0.57, 0.55), "greyish rose"),
    ((0.75, 0.62, 0.56), "faded flesh pink"),
    ((0.62, 0.54, 0.47), "pale taupe"),
    ((0.52, 0.44, 0.42), "bruised mauve"),
    ((0.52, 0.42, 0.34), "muted umber"),
    ((0.42, 0.33, 0.27), "dark earthy brown"),
    ((0.30, 0.25, 0.22), "deep sepia"),
    ((0.20, 0.18, 0.16), "charcoal"),
]


def nearest_name(c):
    return min(COLOR_NAMES, key=lambda nc: ((np.array(nc[0]) - c) ** 2).sum())[1]


# PROMPT COURT : CLIP tronque à 77 tokens — la v1 de l'injection palette
# passait ENTIÈREMENT à la trappe (warning diffusers). Base ~50 tokens,
# palette ~20 -> ça tient. Ne pas rallonger sans recompter.
PROMPT = (
    f"close-up portrait of a terrifying {args.desc} monster face, rotting "
    "skin, symmetrical, facing forward, deep-set glowing eyes, "
    "gaping mouth with teeth, plain grey background, horror game creature, "
    "detailed skin texture"
)
NEGATIVE = (
    "side view, three-quarter view, tilted, asymmetrical, multiple faces, "
    "body, full body, text, watermark, blurry, dark background, cartoon, "
    "cropped forehead, cropped chin"
)

if args.palette_from:
    tex = load_texture_rgb(args.palette_from)
    ctr, w = kmeans_palette(tex)
    kept = []
    for c, wgt in zip(ctr, w):
        if wgt < 0.06 or len(kept) >= 4:
            continue
        n = nearest_name(c)
        if n not in kept:
            kept.append(n)
        print(f"[face] palette corps : rgb={tuple((c * 255).astype(int))} poids={wgt:.2f} -> '{n}'", flush=True)
    phrase = ", ".join(kept)
    PROMPT += f", muted skin palette of {phrase}, desaturated undead flesh"
    NEGATIVE += ", saturated colors, vivid hues"
    Path(args.out + ".palette.txt").write_text(phrase, encoding="utf-8")
    print(f"[face] phrase palette injectée : {phrase}", flush=True)

import torch  # noqa: E402
from diffusers import StableDiffusionXLPipeline  # noqa: E402
from src.config import Config  # noqa: E402

cfg = Config.load()
pipe = StableDiffusionXLPipeline.from_pretrained(
    cfg.get("txt2img.model_id", "stabilityai/stable-diffusion-xl-base-1.0"),
    torch_dtype=torch.float16, variant="fp16", use_safetensors=True,
    cache_dir=str(cfg.models_dir))
pipe.enable_attention_slicing()
pipe.enable_vae_slicing()
pipe.enable_model_cpu_offload()

gen = torch.Generator(device="cpu").manual_seed(args.seed)
image = pipe(prompt=PROMPT, negative_prompt=NEGATIVE, width=1024, height=1024,
             num_inference_steps=40, guidance_scale=7.0, generator=gen).images[0]
image.save(args.out)
print(f"[face] -> {args.out}", flush=True)
