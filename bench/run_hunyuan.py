#!/usr/bin/env python
"""Génère le mesh TEXTURÉ (forme + peinture) pour chaque concept.

Chaîne complète : shape (Hunyuan3DDiTFlowMatchingPipeline, mono ou mv) PUIS
paint (Hunyuan3DPaintPipeline) sur l'image "front". Séquencé en VRAM (shape
chargé/libéré avant paint) pour tenir en 10 Go.
BUG CORRIGÉ (2026-07-01) : ce script n'appelait AVANT que l'étape shape ->
tous les mesh sortaient sans texture, et rien en aval (UniRig/export) ne
pouvait en ajouter une puisque merge.py ne fait que transférer le squelette,
jamais le matériau. Toujours garder shape+paint ensemble ici.

Usage :
    python bench/run_hunyuan.py mono [concept ...]
    python bench/run_hunyuan.py mv   [concept ...]   (vues dans bench/views/<concept>/)
"""
from __future__ import annotations

import gc
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "third_party" / "Hunyuan3D-2"))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

INPUTS = ROOT / "bench" / "inputs"
VIEWS = ROOT / "bench" / "views"
OUT = ROOT / "bench" / "out"

OCTREE = 384
STEPS = 50
SEED = 2024
CONCEPTS = ["biped_golem", "quad_hound", "spider_horror", "serpent_wyrm"]


def main() -> int:
    mode = sys.argv[1]  # mono | mv
    wanted = sys.argv[2:] or CONCEPTS

    import torch
    from PIL import Image

    from hy3dgen.shapegen import (
        DegenerateFaceRemover,
        FloaterRemover,
        Hunyuan3DDiTFlowMatchingPipeline,
    )

    if mode == "mono":
        pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained("tencent/Hunyuan3D-2")
    elif mode == "mv":
        pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(
            "tencent/Hunyuan3D-2mv", subfolder="hunyuan3d-dit-v2-mv", variant="fp16"
        )
    else:
        raise SystemExit(f"mode inconnu : {mode}")

    from hy3dgen.rembg import BackgroundRemover
    rembg = BackgroundRemover()

    def _load_rgba(p):
        # BUG CORRIGÉ (2026-07-01) : .convert("RGBA") seul ne fait que PADDER
        # un alpha=255 opaque sur une image RGB -> le fond plat est interprété
        # comme faisant partie de l'objet par le shape model -> gros artefact
        # "boîte" englobant un golem tout riquiqui. Comme l'exemple officiel
        # Hunyuan (textured_shape_gen_multiview.py) : détourer si pas déjà RGBA.
        img = Image.open(p)
        if img.mode != "RGBA":
            img = rembg(img.convert("RGB"))
        return img

    stats = {}
    front_images = {}
    for name in wanted:
        out_dir = OUT / name
        out_dir.mkdir(parents=True, exist_ok=True)
        out_glb = out_dir / f"{mode}.glb"

        if mode == "mono":
            image = _load_rgba(INPUTS / name / "02_cut.png")
            front_images[name] = image
        else:
            vdir = VIEWS / name
            image = {}
            for v in ("front", "left", "back", "right"):
                p = vdir / f"{v}.png"
                if p.exists():
                    image[v] = _load_rgba(p)
            if "front" not in image:
                raise FileNotFoundError(f"vue 'front' manquante dans {vdir}")
            print(f"[bench] {name}: vues = {sorted(image)}", flush=True)
            front_images[name] = image["front"]

        torch.cuda.reset_peak_memory_stats()
        t0 = time.time()
        mesh = pipe(
            image=image,
            octree_resolution=OCTREE,
            num_inference_steps=STEPS,
            generator=torch.manual_seed(SEED),
            output_type="trimesh",
        )[0]
        dt = time.time() - t0
        peak = torch.cuda.max_memory_allocated() / 1e9

        mesh = FloaterRemover()(mesh)
        mesh = DegenerateFaceRemover()(mesh)
        # décime AVANT peinture : UniRig rééchantillonne de toute façon à
        # faces_target_count=50000 (run_unirig.py extract) -> peindre des
        # millions de faces est du travail perdu, et le fait de rester près
        # de 10 Go VRAM sur le mesh brut fait ramer la peinture par paging
        # (mesuré : mode mv 4,39M faces -> paint bloqué >40 min GPU 14%).
        PAINT_FACE_TARGET = 50000
        if len(mesh.faces) > PAINT_FACE_TARGET:
            nf0 = len(mesh.faces)
            mesh = mesh.simplify_quadric_decimation(face_count=PAINT_FACE_TARGET)
            print(f"[bench] {name}: décimé {nf0} -> {len(mesh.faces)} faces avant peinture",
                  flush=True)
        mesh.export(str(out_dir / f"{mode}_shape.glb"))

        stats[name] = dict(
            faces=int(len(mesh.faces)),
            seconds=round(dt, 1),
            peak_vram_gb=round(peak, 2),
        )
        print(
            f"[bench] {name} {mode}: {len(mesh.faces)} faces, "
            f"{dt:.0f}s, pic VRAM {peak:.1f} Go -> shape OK",
            flush=True,
        )

    del pipe
    gc.collect()
    torch.cuda.empty_cache()
    print("[bench] shape libéré de la VRAM -> chargement peinture", flush=True)

    from hy3dgen.texgen import Hunyuan3DPaintPipeline

    # subfolder='hunyuan3d-paint-v2-0-turbo' (défaut) n'a que .bin (pas de
    # .safetensors) dans le snapshot HF actuel -> échec de chargement VAE.
    # La variante non-turbo a le bon format.
    paint_pipe = Hunyuan3DPaintPipeline.from_pretrained(
        "tencent/Hunyuan3D-2", subfolder="hunyuan3d-paint-v2-0")
    for name in wanted:
        out_dir = OUT / name
        out_glb = out_dir / f"{mode}.glb"
        import trimesh
        mesh = trimesh.load(str(out_dir / f"{mode}_shape.glb"), force="mesh")
        torch.cuda.reset_peak_memory_stats()
        t0 = time.time()
        mesh_tex = paint_pipe(mesh, image=front_images[name])
        dt = time.time() - t0
        peak = torch.cuda.max_memory_allocated() / 1e9
        mesh_tex.export(str(out_glb))
        stats[name]["paint_seconds"] = round(dt, 1)
        stats[name]["paint_peak_vram_gb"] = round(peak, 2)
        print(f"[bench] {name} paint: {dt:.0f}s, pic VRAM {peak:.1f} Go -> {out_glb.name}",
              flush=True)
        gc.collect()
        torch.cuda.empty_cache()

    stats_path = OUT / f"stats_{mode}.json"
    old = json.loads(stats_path.read_text()) if stats_path.exists() else {}
    old.update(stats)
    stats_path.write_text(json.dumps(old, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
