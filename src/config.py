"""Chargement et accès à la configuration (config.yaml)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _deep_get(d: dict, path: str, default: Any = None) -> Any:
    cur: Any = d
    for key in path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return default
        cur = cur[key]
    return cur


@dataclass
class Config:
    """Wrapper léger autour du dict de config, avec accès par chemin pointé."""

    raw: dict = field(default_factory=dict)
    path: Path = ROOT / "config.yaml"

    @classmethod
    def load(cls, path: str | os.PathLike | None = None) -> "Config":
        p = Path(path) if path else (ROOT / "config.yaml")
        with open(p, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return cls(raw=data, path=p)

    def get(self, dotted_path: str, default: Any = None) -> Any:
        return _deep_get(self.raw, dotted_path, default)

    # --- chemins résolus en absolu ---
    @property
    def output_dir(self) -> Path:
        d = ROOT / self.get("project.output_dir", "output")
        d.mkdir(parents=True, exist_ok=True)
        return d

    @property
    def models_dir(self) -> Path:
        d = ROOT / self.get("project.models_dir", "models")
        d.mkdir(parents=True, exist_ok=True)
        return d
