"""Étape 3 — Détourage (fond transparent) avec rembg."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from ..config import Config

_SESSION = None


def remove_background(in_path: Path, cfg: Config, out_path: Path) -> Path:
    """Retire le fond de l'image. Retourne le chemin du PNG RGBA détouré.

    Si rembg est désactivé en config, copie simplement l'image en RGBA.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not cfg.get("rembg.enabled", True):
        Image.open(in_path).convert("RGBA").save(out_path)
        return out_path

    global _SESSION
    from rembg import new_session, remove

    if _SESSION is None:
        _SESSION = new_session(cfg.get("rembg.model", "isnet-general-use"))

    img = Image.open(in_path).convert("RGBA")
    # alpha matting : raffine les bords fins (aiguilles, outils) -> détourage net.
    if cfg.get("rembg.alpha_matting", True):
        cut = remove(
            img, session=_SESSION,
            alpha_matting=True,
            alpha_matting_foreground_threshold=int(cfg.get("rembg.fg_threshold", 240)),
            alpha_matting_background_threshold=int(cfg.get("rembg.bg_threshold", 15)),
            alpha_matting_erode_size=int(cfg.get("rembg.erode_size", 3)),
        )
    else:
        cut = remove(img, session=_SESSION)
    cut.save(out_path)
    return out_path
