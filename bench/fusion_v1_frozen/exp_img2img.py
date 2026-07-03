#!/usr/bin/env python
"""EXPÉRIENCE FUSION v2 (isolée) : passe le composite corps+tête-brainrot dans
SDXL img2img pour POUSSER la métamorphose « tête iconique qui devient réelle »
— l'IA fond la tête voxel dans l'image (écailles, vraies dents, œil brillant)
en gardant la silhouette carrée, et unifie l'éclairage avec le corps.

Usage : python bench/exp_img2img.py <in_rgba.png> <out_dir> <prompt...>
        [--strength 0.45] [--seed 7]
Sortie : <out_dir>/01_img2img.png (RGB) et <out_dir>/02_cut.png (détouré rembg).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.config import Config  # noqa: E402

NEGATIVE = (
    "multiple creatures, two heads, duplicate, character sheet, multiple views, "
    "cropped, close-up, out of frame, text, watermark, blurry, dark background, "
    "busy background, flat 2d, cartoon, toy, lego, pedestal, base, stand, platform"
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("infile")
    ap.add_argument("outdir")
    ap.add_argument("prompt")
    ap.add_argument("--strength", type=float, default=0.45)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)

    from PIL import Image
    src = Image.open(a.infile).convert("RGBA")
    bg = Image.new("RGBA", src.size, (128, 128, 128, 255))
    bg.alpha_composite(src)
    rgb = bg.convert("RGB").resize((1024, 1024))

    cfg = Config.load()
    import torch
    from diffusers import StableDiffusionXLImg2ImgPipeline

    pipe = StableDiffusionXLImg2ImgPipeline.from_pretrained(
        cfg.get("txt2img.model_id", "stabilityai/stable-diffusion-xl-base-1.0"),
        torch_dtype=torch.float16, variant="fp16", use_safetensors=True,
        cache_dir=str(cfg.models_dir))
    pipe.enable_attention_slicing()
    pipe.enable_model_cpu_offload()

    gen = torch.Generator(device="cpu").manual_seed(a.seed)
    out = pipe(prompt=a.prompt, negative_prompt=NEGATIVE, image=rgb,
               strength=a.strength, guidance_scale=7.0,
               num_inference_steps=50, generator=gen).images[0]
    p1 = os.path.join(a.outdir, "01_img2img.png")
    out.save(p1)
    print(f"[img2img] strength={a.strength} seed={a.seed} -> {p1}", flush=True)

    del pipe
    import gc
    gc.collect()
    torch.cuda.empty_cache()

    from rembg import remove
    cut = remove(out)
    p2 = os.path.join(a.outdir, "02_cut.png")
    cut.save(p2)
    print(f"[img2img] détourage -> {p2}", flush=True)


if __name__ == "__main__":
    main()
