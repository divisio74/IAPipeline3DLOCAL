"""Étape 2 — Text -> Image avec SDXL (diffusers), optimisé pour 10 Go VRAM."""
from __future__ import annotations

from pathlib import Path

import torch
from diffusers import StableDiffusionXLPipeline

from ..config import Config

_PIPE = None  # cache du pipeline entre appels


def _load_pipeline(cfg: Config) -> StableDiffusionXLPipeline:
    global _PIPE
    if _PIPE is not None:
        return _PIPE

    model_id = cfg.get("txt2img.model_id")
    pipe = StableDiffusionXLPipeline.from_pretrained(
        model_id,
        torch_dtype=torch.float16,
        variant="fp16",
        use_safetensors=True,
        cache_dir=str(cfg.models_dir),
    )

    # --- Optimisations mémoire (RTX 3080 10 Go) ---
    if cfg.get("txt2img.enable_attention_slicing", True):
        pipe.enable_attention_slicing()
    if cfg.get("txt2img.enable_vae_slicing", True):
        pipe.enable_vae_slicing()
    if cfg.get("txt2img.enable_cpu_offload", True):
        # Déporte les sous-modules inactifs en RAM : indispensable < 12 Go
        pipe.enable_model_cpu_offload()
    else:
        pipe = pipe.to("cuda")

    _PIPE = pipe
    return pipe


def generate_image(positive: str, negative: str, cfg: Config, out_path: Path) -> Path:
    """Génère l'image de référence et l'enregistre. Retourne son chemin."""
    pipe = _load_pipeline(cfg)

    seed = cfg.get("project.seed", -1)
    generator = None
    if seed is not None and seed >= 0:
        generator = torch.Generator(device="cpu").manual_seed(int(seed))

    image = pipe(
        prompt=positive,
        negative_prompt=negative,
        width=cfg.get("txt2img.width", 1024),
        height=cfg.get("txt2img.height", 1024),
        num_inference_steps=cfg.get("txt2img.steps", 30),
        guidance_scale=cfg.get("txt2img.guidance_scale", 7.0),
        generator=generator,
    ).images[0]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    return out_path
