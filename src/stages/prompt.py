"""Étape 1 — Construction du prompt final à partir du prompt utilisateur."""
from __future__ import annotations

from ..config import Config


def build_prompts(user_prompt: str, cfg: Config) -> tuple[str, str]:
    """Retourne (prompt_positif, prompt_negatif) prêts pour SDXL.

    Le template cadre la génération vers une CRÉATURE unique, plein corps,
    sur fond neutre — ce qui maximise la qualité de la reconstruction 3D.
    """
    template = cfg.get("prompt.template", "{subject}")
    negative = cfg.get("prompt.negative", "")
    style = " ".join(cfg.get("prompt.style", "").split())

    subject = user_prompt.strip().rstrip(".")
    positive = template.format(subject=subject, style=style).strip()
    # Normalise les espaces multiples / retours ligne du YAML "folded".
    positive = " ".join(positive.split())
    negative = " ".join(negative.split())
    return positive, negative
