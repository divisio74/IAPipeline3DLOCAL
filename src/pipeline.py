"""Orchestrateur : enchaîne les étapes prompt -> créature 3D game-ready."""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .stages import (
    autorig,
    img2mesh,
    postprocess,
    prompt as prompt_stage,
    rembg_stage,
    txt2img,
)


def _slug(text: str, maxlen: int = 40) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return (s[:maxlen] or "creature")


@dataclass
class PipelineResult:
    run_dir: Path
    image: Path
    image_cut: Path
    raw_mesh: Path
    final_asset: Path
    rigged_asset: Path | None = None


class Pipeline:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or Config.load()

    def run(self, user_prompt: str, log=print) -> PipelineResult:
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = self.cfg.output_dir / f"{stamp}_{_slug(user_prompt)}"
        run_dir.mkdir(parents=True, exist_ok=True)
        log(f"[1/6] Dossier de sortie : {run_dir}")

        # 1) Prompt
        positive, negative = prompt_stage.build_prompts(user_prompt, self.cfg)
        (run_dir / "prompt.txt").write_text(
            f"USER:\n{user_prompt}\n\nPOSITIVE:\n{positive}\n\nNEGATIVE:\n{negative}\n",
            encoding="utf-8",
        )
        log(f"[1/6] Prompt construit.")

        # 2) Text -> Image
        log("[2/6] Génération de l'image (SDXL)…")
        image = txt2img.generate_image(
            positive, negative, self.cfg, run_dir / "01_image.png"
        )

        # 3) Détourage
        log("[3/6] Détourage (rembg)…")
        image_cut = rembg_stage.remove_background(
            image, self.cfg, run_dir / "02_image_cut.png"
        )

        # 4) Image -> Mesh
        backend = self.cfg.get("img2mesh.backend", "sf3d").lower()
        # SF3D et Hunyuan3D sortent un .glb texturé ; TripoSR un .obj.
        glb_backends = ("sf3d", "hunyuan3d")
        raw_ext = "glb" if backend in glb_backends else "obj"
        log(f"[4/6] Reconstruction 3D ({backend})…")
        raw_mesh = img2mesh.image_to_mesh(
            image_cut, self.cfg, run_dir / f"03_raw_mesh.{raw_ext}"
        )

        # 5+6) Post-traitement game-ready + export
        fmt = self.cfg.get("export.format", "glb")
        final_path = run_dir / f"04_creature.{fmt}"
        if backend in glb_backends:
            # SF3D / Hunyuan3D sortent un mesh texturé game-ready : on évite la
            # décimation Blender pour préserver la texture UV (juste nettoyage).
            if fmt == "glb":
                if self.cfg.get("postprocess.cleanup_floaters", True):
                    log("[5/6] Nettoyage des fragments flottants…")
                    final_asset = postprocess.clean_floaters(
                        raw_mesh, self.cfg, final_path
                    )
                else:
                    import shutil

                    shutil.copy(raw_mesh, final_path)
                    final_asset = final_path
                log(f"[5/6] {backend} game-ready (texture UV préservée).")
            else:
                log(f"[5/6] Conversion {fmt} via Blender (texture préservée)…")
                final_asset = postprocess.convert_format(raw_mesh, self.cfg, final_path)
        else:
            log(f"[5/6] Post-traitement Blender (game-ready)…")
            final_asset = postprocess.postprocess_and_export(
                raw_mesh, self.cfg, final_path
            )
        log(f"[6/6] Asset final : {final_asset}")

        # 7) Rigging automatique (optionnel — objectif "prêt à l'emploi")
        rigged_asset = None
        if self.cfg.get("rig.enabled", False):
            rig_fmt = self.cfg.get("rig.output_format", "fbx")
            rig_backend = self.cfg.get("rig.backend", "blender")
            log(f"[7/7] Rigging automatique ({rig_backend})…")
            rigged_asset = autorig.rig_mesh(
                final_asset, self.cfg, run_dir / f"05_creature_rigged.{rig_fmt}"
            )
            log(f"[7/7] Asset riggé : {rigged_asset}")

        return PipelineResult(
            run_dir=run_dir,
            image=image,
            image_cut=image_cut,
            raw_mesh=raw_mesh,
            final_asset=final_asset,
            rigged_asset=rigged_asset,
        )
