#!/usr/bin/env python
"""Phase 2a — Stage multi-vues VRAM-safe : MV-Adapter + offload réparé.

Applique mva_patch (cache de référence offload-safe) puis enable_model_cpu_offload
pour streamer les blocs du UNet -> récupère ~5 Go de poids résidents.

Usage : python bench/opt_offload.py probe         # 4 vues, 6 steps, mesure pic
        python bench/opt_offload.py full [concept] # run complet + sauvegarde
"""
from __future__ import annotations

import importlib.util
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MVA = ROOT / "third_party" / "MV-Adapter"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(MVA))
sys.path.insert(0, str(ROOT / "bench"))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

INPUTS = ROOT / "bench" / "inputs"
VIEWS = ROOT / "bench" / "views"
NV = 4
AZ = [0, 90, 180, 270]   # front, left, back, right (exactement ce qu'on consomme)
RES = 768
PROMPTS = {
    "biped_golem": "massive hulking flesh golem monster, rotting stitched skin, 3d model, high quality",
    "biped_ghoul": "tall gaunt emaciated ghoul monster, elongated limbs, pale sickly skin, 3d model, high quality",
    "biped_bloater": "short obese bloated plague monster, swollen belly, greenish rotting skin with scars, stitches, boils, nipples, 3d model, high quality",
    # NB : TOUJOURS inclure la clause tête-œuf dans les prompts de vues des
    # bipèdes — sinon MV-Adapter réinvente un museau/visage dans les vues de
    # profil même si la référence a la tête gommée (vu sur biped_flayed).
    "biped_flayed": "hunched ape-like flayed monster, long arms, exposed red muscle fibers and sinew, smooth blank featureless egg head, no face, 3d model, high quality",
    "biped_stalker": "tall lanky nightmare stalker monster, long backwards-bent bird legs, pale grey-blue veined skin, smooth blank featureless egg head, no face, 3d model, high quality",
    "biped_saurian": "hulking swamp saurian monster, olive green khaki scaly hide, rough scutes, claws, smooth blank featureless egg head, no face, 3d model, high quality",
    # EXPÉRIENCE FUSION (isolée) : tête brainrot insérée dans l'image AVANT la
    # génération 3D — le prompt doit décrire la tête voxel pour que MV-Adapter
    # la garde cubique dans les vues de profil.
    "exp_fusion_croc": "hulking swamp saurian monster with giant blocky cubic voxel crocodile head, square minecraft-style head with teeth, olive green khaki scaly body, claws, 3d model, high quality",
    "exp_fusion_shark": "massive drowned abyssal brute monster with giant square blocky great white shark head, realistic flesh, rows of razor teeth, glossy eye, pale grey-blue waterlogged body, 3d model, high quality",
    "exp_fusion_tung": "towering twisted root golem monster with giant square blocky wooden log head, carved face, realistic cracked wood, gnarled bark body, moss, 3d model, high quality",
    "exp_fusion_patapim": "tall lanky swamp monster with giant blocky gnome head, huge long nose, big black eyes, green leafy cap, realistic mossy flesh, 3d model, high quality",
    "exp_prompt_patapim": "tall swamp horror monster, giant square wooden gnome head, huge long nose, big black cartoon eyes, green leafy cap, mossy lanky body, giant bare feet, 3d model, high quality",
    "quad_hound": "skinless demonic hound, four-legged beast, exposed muscle, 3d model, high quality",
    "spider_horror": "giant pale flesh spider monster, eight segmented legs, 3d model, high quality",
    "serpent_wyrm": "serpentine wyrm monster, thick snake body coiled upright, gaping maw, 3d model, high quality",
}


def load_geometry():
    p = MVA / "mvadapter" / "utils" / "geometry.py"
    spec = importlib.util.spec_from_file_location("mva_geometry", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def get_c2w(elev, dist, az, device=None):
    import torch
    import torch.nn.functional as F

    azt = torch.tensor(az, dtype=torch.float32, device=device) * math.pi / 180
    elt = torch.tensor(elev, dtype=torch.float32, device=device) * math.pi / 180
    d = torch.tensor(dist, dtype=torch.float32, device=device)
    nv = len(az)
    cam = torch.stack([d * torch.cos(elt) * torch.cos(azt),
                       d * torch.cos(elt) * torch.sin(azt),
                       d * torch.sin(elt)], dim=-1)
    up = torch.tensor([0, 0, 1.], device=device)[None].repeat(nv, 1)
    la = F.normalize(-cam, dim=-1)
    ri = F.normalize(torch.cross(la, up, dim=-1), dim=-1)
    up = F.normalize(torch.cross(ri, la, dim=-1), dim=-1)
    c3 = torch.cat([torch.stack([ri, up, -la], dim=-1), cam[:, :, None]], dim=-1)
    c2w = torch.cat([c3, torch.zeros_like(c3[:, :1])], dim=1)
    c2w[:, 3, 3] = 1.0
    return c2w


def preprocess_image(image, h, w):
    from PIL import Image

    a = np.array(image)
    m = a[..., 3] > 0
    y, x = np.where(m)
    y0, y1 = max(y.min() - 1, 0), min(y.max() + 1, m.shape[0])
    x0, x1 = max(x.min() - 1, 0), min(x.max() + 1, m.shape[1])
    ic = a[y0:y1, x0:x1]
    H, W, _ = ic.shape
    if H > W:
        W = int(W * (h * 0.9) / H); H = int(h * 0.9)
    else:
        H = int(H * (w * 0.9) / W); W = int(w * 0.9)
    ic = np.array(Image.fromarray(ic).resize((W, H)))
    sh, sw = (h - H) // 2, (w - W) // 2
    o = np.zeros((h, w, 4), np.uint8)
    o[sh:sh + H, sw:sw + W] = ic
    o = o.astype(np.float32) / 255.0
    o = o[:, :, :3] * o[:, :, 3:4] + (1 - o[:, :, 3:4]) * 0.5
    return Image.fromarray((o * 255).clip(0, 255).astype(np.uint8))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "probe"
    concepts = sys.argv[2:] if mode == "full" and len(sys.argv) > 2 else ["biped_golem"]
    steps = 40 if mode == "full" else 6

    import torch
    from diffusers import AutoencoderKL
    from PIL import Image

    import mva_patch
    from mvadapter.pipelines.pipeline_mvadapter_i2mv_sdxl import MVAdapterI2MVSDXLPipeline
    from mvadapter.schedulers.scheduling_shift_snr import ShiftSNRScheduler

    mva_patch.apply()
    geometry = load_geometry()
    dtype = torch.float16

    vae = AutoencoderKL.from_pretrained("madebyollin/sdxl-vae-fp16-fix", torch_dtype=dtype)
    pipe = MVAdapterI2MVSDXLPipeline.from_pretrained(
        "stabilityai/stable-diffusion-xl-base-1.0",
        vae=vae, torch_dtype=dtype, variant="fp16", use_safetensors=True)
    pipe.scheduler = ShiftSNRScheduler.from_scheduler(
        pipe.scheduler, shift_mode="interpolated", shift_scale=8.0)
    pipe.init_custom_adapter(num_views=NV)
    pipe.load_custom_adapter("huanngzh/mv-adapter", weight_name="mvadapter_i2mv_sdxl.safetensors")
    # Le custom adapter (to_q_mv, cond_encoder…) se charge en fp32 -> on convertit
    # TOUT en fp16 SANS changer de device (sinon conflit avec l'offload).
    pipe.to(dtype=dtype)
    pipe.vae.enable_slicing()
    pipe.vae.enable_tiling()
    pipe.enable_model_cpu_offload()          # <- réparé par mva_patch
    pipe.cond_encoder.to("cuda", dtype=dtype)  # petit, on le garde résident

    c2w = get_c2w([0] * NV, [1.8] * NV, [a - 90 for a in AZ], device="cuda")
    plucker = geometry.get_plucker_embeds_from_cameras_ortho(c2w, [1.1] * NV, RES)
    ctrl = ((plucker + 1.0) / 2.0).clamp(0, 1).to("cuda", dtype)

    for name in concepts:
        mva_patch.clear()
        ref = preprocess_image(Image.open(INPUTS / name / "02_cut.png"), RES, RES)
        torch.cuda.reset_peak_memory_stats()
        t0 = time.time()
        images = pipe(prompt=PROMPTS[name], height=RES, width=RES,
                      num_inference_steps=steps, guidance_scale=3.0,
                      num_images_per_prompt=NV, control_image=ctrl,
                      control_conditioning_scale=1.0, reference_image=ref,
                      reference_conditioning_scale=1.0,
                      negative_prompt="watermark, ugly, deformed, noisy, blurry, low contrast",
                      generator=torch.Generator(device="cuda").manual_seed(7777)).images
        dt = time.time() - t0
        peak = torch.cuda.max_memory_allocated() / 1e9
        print(f"[opt] {name} nv={NV} res={RES} steps={steps}: pic alloc={peak:.2f} Go, "
              f"{dt:.0f}s ({'FIT' if peak < 9.7 else 'PAGE'})", flush=True)
        if mode == "full":
            out = VIEWS / f"{name}_off"
            out.mkdir(parents=True, exist_ok=True)
            for img, a in zip(images, AZ):
                img.save(out / f"raw_az{a:03d}.png")
            grid = Image.new("RGB", (RES * NV, RES))
            for i, img in enumerate(images):
                grid.paste(img, (i * RES, 0))
            grid.save(out / "grid.png")
            print(f"[opt] vues -> {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
