"""Génération des sons du monstre via Stable Audio Open (diffusers).

Produit des effets sonores (cri d'apparition, poursuite en boucle, mort) à
partir de prompts adaptés à la difficulté. Tout en local sur le GPU.
"""
from __future__ import annotations

from pathlib import Path

from ..config import Config

_PIPE = None


def free_vram() -> None:
    """Libère SDXL/SF3D de la VRAM avant de charger le modèle audio (10 Go)."""
    import gc

    import torch

    from . import img2mesh, txt2img

    txt2img._PIPE = None
    img2mesh._SF3D_MODEL = None
    img2mesh._MODEL = None
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def _load_pipeline(cfg: Config):
    global _PIPE
    if _PIPE is not None:
        return _PIPE
    import torch
    from diffusers import StableAudioPipeline

    pipe = StableAudioPipeline.from_pretrained(
        cfg.get("sound.model_id", "stabilityai/stable-audio-open-1.0"),
        torch_dtype=torch.float16,
    )
    pipe = pipe.to("cuda")
    _PIPE = pipe
    return pipe


def generate_sound(style: str, sound_type: str, cfg: Config, out_wav: Path) -> Path:
    """Génère un .wav (16-bit PCM) pour un type de son donné."""
    import soundfile as sf
    import torch

    pipe = _load_pipeline(cfg)
    template = cfg.get(f"sound.templates.{sound_type}", "{style}")
    prompt = template.format(style=style)
    negative = cfg.get("sound.negative", "")
    seconds = float(cfg.get(f"sound.seconds.{sound_type}", 4.0))

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    gen = torch.Generator("cuda").manual_seed(torch.seed() % (2**31))
    with torch.no_grad():
        result = pipe(
            prompt=prompt,
            negative_prompt=negative,
            num_inference_steps=int(cfg.get("sound.steps", 100)),
            audio_end_in_s=seconds,
            num_waveforms_per_prompt=1,
            generator=gen,
        )
    audio = result.audios[0].T.float().cpu().numpy()  # (échantillons, canaux)
    sr = pipe.vae.sampling_rate
    sf.write(str(out_wav), audio, sr, subtype="PCM_16")
    return out_wav


def generate_raw(prompt: str, negative: str, seconds: float, cfg: Config, out_wav: Path) -> Path:
    """Génère un .wav à partir d'un prompt libre (ex: ambiance forêt)."""
    import soundfile as sf
    import torch

    pipe = _load_pipeline(cfg)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    gen = torch.Generator("cuda").manual_seed(torch.seed() % (2**31))
    with torch.no_grad():
        result = pipe(
            prompt=prompt,
            negative_prompt=negative,
            num_inference_steps=int(cfg.get("sound.steps", 100)),
            audio_end_in_s=float(seconds),
            num_waveforms_per_prompt=1,
            generator=gen,
        )
    audio = result.audios[0].T.float().cpu().numpy()
    sf.write(str(out_wav), audio, pipe.vae.sampling_rate, subtype="PCM_16")
    return out_wav


def generate_all(style: str, cfg: Config, base_path: Path) -> dict:
    """Génère les 3 sons (spawn/chase/death) à côté de base_path (sans extension).

    base_path ex: .../m_123  ->  m_123_spawn.wav, m_123_chase.wav, m_123_death.wav
    """
    out = {}
    for t in ("spawn", "chase", "death"):
        wav = base_path.parent / f"{base_path.name}_{t}.wav"
        out[t] = generate_sound(style, t, cfg, wav)
    return out
