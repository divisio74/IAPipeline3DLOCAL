"""Log de debug PERSISTANT, résistant aux crashs (BSOD, coupure, VS Code qui meurt).

Chaque ligne est écrite puis **forcée sur le disque** (flush + os.fsync) AVANT
que le programme continue. Donc même si la machine s'éteint juste après une
étape lourde (ex. chargement Hunyuan), la dernière ligne du fichier nous dit
exactement où on en était.

Fichier : logs/pipeline_debug.log (append, historique conservé entre les runs).
"""
from __future__ import annotations

import datetime
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = ROOT / "logs" / "pipeline_debug.log"


def _gpu_mem() -> str:
    """Mémoire VRAM allouée (rapide, via torch) — utile pour traquer les OOM."""
    try:
        import torch

        if torch.cuda.is_available():
            alloc = torch.cuda.memory_allocated() / 1024 / 1024
            reserved = torch.cuda.memory_reserved() / 1024 / 1024
            return f"vram_alloc={alloc:.0f}MB reserved={reserved:.0f}MB"
    except Exception:
        pass
    return "vram=?"


def log_persist(msg: str, with_gpu: bool = False) -> None:
    """Écrit une ligne horodatée et la FORCE sur le disque (survit à un crash)."""
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now().isoformat(timespec="seconds")
        extra = f" | {_gpu_mem()}" if with_gpu else ""
        line = f"{ts} | {msg}{extra}\n"
        with open(LOG_PATH, "a", encoding="utf-8", errors="replace") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())  # garantit l'écriture physique avant de continuer
    except Exception:
        pass  # le log ne doit JAMAIS faire échouer la génération


def session(tag: str) -> None:
    """Marque le début d'une session (séparateur visible dans le fichier)."""
    log_persist("=" * 60)
    log_persist(f"=== NOUVELLE SESSION : {tag} (pid={os.getpid()}) ===", with_gpu=True)


def make_tee(prefix: str = ""):
    """Renvoie une fonction log() qui imprime À L'ÉCRAN **et** persiste sur disque.
    À passer comme paramètre `log=` à Pipeline.run()."""
    def _tee(msg):
        print(msg, flush=True)
        log_persist(f"{prefix}{msg}", with_gpu=True)
    return _tee
