"""Étape 7 — Rigging automatique (objectif : asset prêt à l'emploi).

But : transformer le mesh statique (creature.glb) en personnage RIGGÉ
(squelette + skinning weights) directement animable dans un moteur de jeu.

Backend cible : UniRig (VAST AI, 2025) — état de l'art pour le rig auto de
personnages/créatures variés. Alternatives prévues : RigNet, Rigify (semi-auto).

STATUT : scaffold. L'intégration UniRig se fera en ÉTAPE B, une fois la base
prompt -> mesh validée. Tant que rig.enabled = false, cette étape est sautée.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from ..config import Config
from .postprocess import _find_blender

ROOT = Path(__file__).resolve().parent.parent.parent
_AUTORIG_SCRIPT = ROOT / "blender" / "autorig_blender.py"


def rig_mesh(mesh_path: Path, cfg: Config, out_path: Path) -> Path:
    """Rigge le mesh. Retourne le chemin du fichier riggé (FBX par défaut)."""
    backend = cfg.get("rig.backend", "blender").lower()

    if backend in ("blender", "rigify", "humanoid"):
        return _run_blender_rig(mesh_path, cfg, out_path)
    if backend == "unirig":
        return _run_unirig(mesh_path, cfg, out_path)
    if backend == "rignet":
        raise NotImplementedError("Backend RigNet prévu comme alternative (à venir).")
    raise ValueError(f"Backend de rig inconnu : {backend}")


def _run_blender_rig(mesh_path: Path, cfg: Config, out_path: Path) -> Path:
    """Auto-rig humanoïde via Blender (squelette de déformation + skinning auto)."""
    blender = _find_blender(cfg)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PIPE_RIG_FORMAT"] = str(cfg.get("rig.output_format", "fbx"))

    cmd = [
        blender, "--background", "--python", str(_AUTORIG_SCRIPT),
        "--", str(mesh_path), str(out_path),
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError(
            "Échec de l'auto-rig Blender.\n"
            f"--- STDOUT ---\n{proc.stdout}\n--- STDERR ---\n{proc.stderr}"
        )
    return out_path


def _run_unirig(mesh_path: Path, cfg: Config, out_path: Path) -> Path:
    """Intègre UniRig (sera complété en ÉTAPE B).

    Plan d'intégration :
      1. Cloner UniRig dans third_party/UniRig (script setup dédié).
      2. Charger le modèle pré-entraîné (squelette autoregressif + skinning).
      3. Inférence sur le mesh -> squelette + poids de skinning.
      4. Export FBX riggé via leur exporter (ou Blender) -> out_path.
    """
    repo = ROOT / cfg.get("rig.unirig.repo_dir", "third_party/UniRig")
    if not repo.exists():
        raise FileNotFoundError(
            "UniRig n'est pas encore installé.\n"
            "C'est l'ÉTAPE B du projet (rigging automatique).\n"
            f"Attendu dans : {repo}\n"
            "On l'intègre une fois la base prompt -> mesh validée."
        )
    # --- À COMPLÉTER en ÉTAPE B ---
    raise NotImplementedError(
        "Intégration UniRig à finaliser (ÉTAPE B). Voir le plan dans ce module."
    )
