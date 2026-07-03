"""Étape 5+6 — Post-traitement game-ready via Blender headless, puis export.

Blender est piloté en ligne de commande (--background --python) avec le
script blender/postprocess_blender.py. On lui passe les paramètres par
variables d'environnement (simple et robuste cross-version).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from ..config import Config

ROOT = Path(__file__).resolve().parent.parent.parent
_BLENDER_SCRIPT = ROOT / "blender" / "postprocess_blender.py"
_CLEANUP_SCRIPT = ROOT / "blender" / "cleanup_mesh.py"


def clean_floaters(in_mesh: Path, cfg: Config, out_path: Path) -> Path:
    """Supprime les fragments flottants d'un mesh (préserve la texture)."""
    blender = _find_blender(cfg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    thresh = str(cfg.get("postprocess.floater_threshold", 0.08))
    cmd = [
        blender, "--background", "--python", str(_CLEANUP_SCRIPT),
        "--", str(in_mesh), str(out_path), thresh,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError(
            "Échec du nettoyage des fragments.\n"
            f"--- STDOUT ---\n{proc.stdout}\n--- STDERR ---\n{proc.stderr}"
        )
    return out_path


def _find_blender(cfg: Config) -> str:
    """Localise blender.exe : config -> PATH -> emplacements standards Windows."""
    configured = cfg.get("postprocess.blender_path", "") or ""
    if configured and Path(configured).exists():
        return configured

    found = shutil.which("blender")
    if found:
        return found

    # Emplacements d'installation typiques sous Windows.
    candidates = []
    for base in (
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
    ):
        bf = Path(base) / "Blender Foundation"
        if bf.exists():
            candidates += sorted(bf.glob("Blender */blender.exe"), reverse=True)
    for c in candidates:
        if c.exists():
            return str(c)

    raise FileNotFoundError(
        "blender.exe introuvable. Installe Blender (>=3.6) ou renseigne "
        "postprocess.blender_path dans config.yaml."
    )


def postprocess_and_export(raw_mesh: Path, cfg: Config, out_path: Path) -> Path:
    """Nettoie/décime/UV/normales le mesh brut puis l'exporte au format voulu.

    Retourne le chemin du fichier final exporté.
    """
    if not cfg.get("postprocess.enabled", True):
        # Pas de post-traitement : on copie tel quel (utile pour debug).
        shutil.copy(raw_mesh, out_path)
        return out_path

    blender = _find_blender(cfg)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env.update(
        {
            "PIPE_INPUT": str(raw_mesh),
            "PIPE_OUTPUT": str(out_path),
            "PIPE_FORMAT": str(cfg.get("export.format", "glb")),
            "PIPE_TARGET_TRIS": str(cfg.get("postprocess.target_tris", 15000)),
            "PIPE_SMOOTH": "1" if cfg.get("postprocess.smooth_shading", True) else "0",
            "PIPE_RECALC_NORMALS": "1" if cfg.get("postprocess.recalc_normals", True) else "0",
            "PIPE_UNWRAP_UV": "1" if cfg.get("postprocess.unwrap_uv", True) else "0",
            "PIPE_APPLY_TRANSFORM": "1" if cfg.get("export.apply_transform", True) else "0",
        }
    )

    _run_blender(blender, env, out_path)
    return out_path


def convert_format(in_mesh: Path, cfg: Config, out_path: Path) -> Path:
    """Convertit un mesh vers le format d'export SANS décimer ni re-UV.

    Utilisé pour les sorties SF3D (déjà game-ready) quand on veut un autre
    format que glb tout en préservant la texture/UV.
    """
    blender = _find_blender(cfg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(
        {
            "PIPE_INPUT": str(in_mesh),
            "PIPE_OUTPUT": str(out_path),
            "PIPE_FORMAT": str(cfg.get("export.format", "glb")),
            "PIPE_CONVERT_ONLY": "1",  # import + export, rien d'autre
            "PIPE_APPLY_TRANSFORM": "1" if cfg.get("export.apply_transform", True) else "0",
        }
    )
    _run_blender(blender, env, out_path)
    return out_path


def _run_blender(blender: str, env: dict, out_path: Path) -> None:
    cmd = [blender, "--background", "--python", str(_BLENDER_SCRIPT)]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError(
            "Échec Blender.\n"
            f"--- STDOUT ---\n{proc.stdout}\n--- STDERR ---\n{proc.stderr}"
        )
