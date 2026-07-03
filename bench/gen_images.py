#!/usr/bin/env python
"""Benchmark P1 — Étape 1 : génère les 4 images de test (une par archétype).

Images de référence FIXES (seed par concept) utilisées par les 3 candidats
mesh (Hunyuan3D-2mv, Hunyuan3D-2 mono, TRELLIS) pour une comparaison équitable.

Sorties : bench/inputs/<concept>/01_image.png + 02_cut.png (détouré RGBA).

Usage : python bench/gen_images.py [concept ...]   (défaut : les 4)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from src.config import Config  # noqa: E402

OUT = ROOT / "bench" / "inputs"

# Négatif court et sain : on ne corrige plus la reconstruction par le prompt,
# on écarte juste les défauts d'image évidents.
NEGATIVE = (
    "multiple creatures, two heads, duplicate, character sheet, multiple views, "
    "cropped, close-up, out of frame, text, watermark, blurry, "
    "dark background, busy background, cluttered background, flat 2d, cartoon"
)

# 4 archétypes = 4 morphologies qui stressent différemment la reconstruction.
# Vue de FACE pour les silhouettes verticales, de PROFIL pour les corps longs
# (un profil porte beaucoup plus d'information de forme pour quadrupède/serpent).
CONCEPTS = {
    "biped_golem": dict(
        seed=101,
        prompt=(
            "massive hulking flesh golem monster, rotting stitched skin, creepy "
            "horror game enemy, single creature, full body, standing upright, "
            "A-pose with arms slightly away from body, legs apart, front view, "
            "smooth blank featureless egg-shaped head, completely smooth bald "
            "head like a smooth mannequin blank, absolutely no face, "
            "plain light grey background, even studio lighting, highly detailed"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression"
        ),
    ),
    # 2e bipède (test A-Z du 2026-07-02) : silhouette OPPOSÉE au golem massif.
    # PROMPT ≤77 tokens : la v. longue tronquait "absolutely no face" + fond
    # (seed 555 = planche 3 créatures avec crânes).
    "biped_ghoul": dict(
        seed=555,
        prompt=(
            "tall gaunt emaciated ghoul monster, elongated limbs, pale sickly "
            "skin over ribs, horror game enemy, single creature, full body, "
            "standing, A-pose, legs apart, front view, smooth blank "
            "featureless egg head, bald mannequin blank, absolutely no face, "
            "plain light grey background, studio lighting"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # 3e bipède (test diversité 2026-07-02) : court/obèse, peau verdâtre —
    # silhouette + palette opposées au golem massif ET à la goule squelettique
    "biped_bloater": dict(
        seed=321,
        # v3 : détails de peau (verdict user "corps trop lisse") MAIS la clause
        # tête-lisse doit venir EN PREMIER + renforts "no eyes no mouth",
        # sinon les mots de détail la submergent (v2 : têtes de grenouille).
        prompt=(
            "short obese bloated plague monster with smooth blank featureless "
            "egg head, absolutely no face, no eyes, no mouth on head, huge "
            "swollen belly, greenish rotting skin with scars, stitches, boils, "
            "veins, nipples, single creature, full body, standing, front view, "
            "plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # 4e bipède (test reproduction 2026-07-02) : voûté simiesque, écorché
    # rouge — silhouette + palette inédites vs golem/goule/bloater
    "biped_flayed": dict(
        seed=42,
        prompt=(
            "hunched ape-like flayed monster with smooth blank featureless "
            "egg head, absolutely no face, no eyes, no mouth on head, long "
            "muscular arms, exposed red muscle fibers, sinew and scars, "
            "horror game enemy, single creature, full body, standing, "
            "front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # 5e bipède (2026-07-02) : longiligne digitigrade gris-bleu — proportions
    # (jambes d'oiseau inversées) + palette froides inédites
    "biped_stalker": dict(
        seed=77,
        prompt=(
            "tall nightmare stalker monster with smooth blank featureless egg "
            "head, absolutely no face, no eyes, no mouth on head, lanky body, "
            "long backwards-bent bird legs, pale ashen grey-blue veined skin, "
            "scars, horror game enemy, single creature, full body, standing, "
            "front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # EXPÉRIENCE PROMPT PUR (2026-07-03) : AUCUN modèle de la map — la tête
    # ET le corps du brainrot sont décrits par le savoir du LLM (Patapim :
    # tête carrée bois, long nez, yeux noirs, casquette feuilles, GRANDS pieds)
    "exp_prompt_patapim": dict(
        seed=99,
        prompt=(
            "tall swamp horror monster, giant square wooden gnome head with "
            "huge long pointed nose, big round black cartoon eyes, green "
            "leafy cap, mossy green lanky body, hanging vines, giant bare "
            "feet, horror game enemy, single creature, full body, standing, "
            "front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # v2 : vocabulaire cubique appuyé (v1 = les priors organiques de SDXL ont
    # effacé la tête carrée et le nez démesuré)
    "exp_prompt_patapim2": dict(
        seed=99,
        prompt=(
            "swamp horror monster with giant minecraft-style cubic voxel "
            "head, flat square wooden face, comically long straight plank "
            "nose, huge square black eyes, green leaf cap, realistic mossy "
            "lanky body, giant bare feet, horror game enemy, single "
            "creature, full body, front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, round head, organic face, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # v3 : juste milieu — "boxy carved wooden" sans le mot minecraft (v2 =
    # aspiré par le prior Creeper)
    "exp_prompt_patapim3": dict(
        seed=99,
        prompt=(
            "swamp horror monster with oversized boxy carved wooden head, "
            "flat rectangular plank face, absurdly long straight rectangular "
            "wooden nose, huge black square eyes, green leaf cap, realistic "
            "mossy rotting lanky body, hanging vines, giant bare feet, "
            "horror game enemy, single creature, full body, front view, "
            "plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, round head, round nose, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # EXPÉRIENCES FUSION FINALES (2026-07-03) : corps pour têtes Tung Sahur
    # (bûche) et Brr Brr Patapim (gnome au long nez, feuillage)
    "exp_bark_golem": dict(
        seed=33,
        prompt=(
            "towering twisted root golem monster with smooth blank featureless "
            "egg head, absolutely no face, no eyes, no mouth on head, gnarled "
            "dark bark skin, cracked wood, moss patches, long branch arms, "
            "horror game enemy, single creature, full body, standing, "
            "front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    "exp_moss_lanky": dict(
        seed=55,
        prompt=(
            "tall lanky swamp witch monster with smooth blank featureless egg "
            "head, absolutely no face, no eyes, no mouth on head, moss covered "
            "skin, hanging vines, deep green rotting flesh, long thin arms, "
            "horror game enemy, single creature, full body, standing, "
            "front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # EXPÉRIENCE FUSION v2 (isolée, 2026-07-03) : brute noyée gris-bleu,
    # palette assortie à la tête requin Tralalero — corps destiné au composite
    # tête + img2img "réalisme"
    "exp_drowned_brute": dict(
        seed=21,
        prompt=(
            "massive drowned abyssal brute monster with smooth blank "
            "featureless egg head, absolutely no face, no eyes, no mouth on "
            "head, pale grey-blue waterlogged bloated flesh, barnacles, "
            "webbed claws, horror game enemy, single creature, full body, "
            "standing, front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    # 6e bipède (2e test HYBRIDE 2026-07-02) : saurien des marais olive-kaki —
    # palette assortie à la tête croco greffée (mode BRAINROT_HEAD)
    "biped_saurian": dict(
        seed=13,
        prompt=(
            "hulking swamp saurian monster with smooth blank featureless egg "
            "head, absolutely no face, no eyes, no mouth on head, olive green "
            "khaki scaly hide, rough scutes, claws, mud stains, "
            "horror game enemy, single creature, full body, standing, "
            "front view, plain grey background"
        ),
        negative=(
            "multiple creatures, two heads, duplicate, character sheet, multiple "
            "views, cropped, close-up, out of frame, text, watermark, blurry, "
            "dark background, busy background, flat 2d, cartoon, "
            "face, eyes, eye sockets, mouth, teeth, jaw, nose, nostrils, ears, "
            "facial features, humanoid face, skull details, brow, expression, "
            "pedestal, base, stand, platform, statue, sculpture display"
        ),
    ),
    "quad_hound": dict(
        seed=202,
        prompt=(
            "skinless demonic hound, four-legged hellish beast, exposed muscle "
            "and bone, creepy horror game enemy, single creature, full body, "
            "standing on all four legs, side view, all legs visible, "
            "plain light grey background, even studio lighting, highly detailed"
        ),
    ),
    "spider_horror": dict(
        seed=303,
        prompt=(
            "giant pale flesh spider monster, eight long segmented legs, bloated "
            "body, creepy horror game enemy, single creature, full body, "
            "standing, slightly elevated three-quarter view, "
            "plain light grey background, even studio lighting, highly detailed"
        ),
    ),
    "serpent_wyrm": dict(
        seed=404,
        prompt=(
            "legless serpentine wyrm monster, thick muscular snake body raised "
            "upright like a cobra, rotting scales, gaping maw, creepy horror "
            "game enemy, single creature, full body including tail, side view, "
            "plain light grey background, even studio lighting, highly detailed"
        ),
    ),
}


def main() -> int:
    wanted = sys.argv[1:] or list(CONCEPTS)
    cfg = Config.load()

    import torch
    from diffusers import StableDiffusionXLPipeline

    pipe = StableDiffusionXLPipeline.from_pretrained(
        cfg.get("txt2img.model_id", "stabilityai/stable-diffusion-xl-base-1.0"),
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
        cache_dir=str(cfg.models_dir),
    )
    pipe.enable_attention_slicing()
    pipe.enable_vae_slicing()
    pipe.enable_model_cpu_offload()

    for name in wanted:
        c = CONCEPTS[name]
        out_dir = OUT / name
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"[bench] {name} (seed={c['seed']})", flush=True)
        gen = torch.Generator(device="cpu").manual_seed(int(c["seed"]))
        image = pipe(
            prompt=c["prompt"],
            negative_prompt=c.get("negative", NEGATIVE),
            width=1024,
            height=1024,
            num_inference_steps=40,
            guidance_scale=7.0,
            generator=gen,
        ).images[0]
        img_path = out_dir / "01_image.png"
        image.save(img_path)
        peak = torch.cuda.max_memory_allocated() / 1e9
        print(f"[bench] {name} image OK (pic VRAM {peak:.1f} Go)", flush=True)
        (out_dir / "prompt.txt").write_text(
            f"SEED: {c['seed']}\nPROMPT:\n{c['prompt']}\n\nNEGATIVE:\n{NEGATIVE}\n",
            encoding="utf-8",
        )

    # Détourage après libération de SDXL (rembg = CPU/onnx, léger).
    del pipe
    import gc

    gc.collect()
    import torch as _t

    _t.cuda.empty_cache()

    from src.stages import rembg_stage

    for name in wanted:
        out_dir = OUT / name
        rembg_stage.remove_background(
            out_dir / "01_image.png", cfg, out_dir / "02_cut.png"
        )
        print(f"[bench] {name} détourage OK", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
