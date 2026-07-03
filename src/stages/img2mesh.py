"""Étape 4 — Image -> Mesh 3D brut.

Backend pluggable. Par défaut : TripoSR (~6-8 Go VRAM, OK sur RTX 3080 10 Go).
Les backends sf3d / hunyuan3d pourront être branchés ici plus tard.
"""
from __future__ import annotations

import sys
from pathlib import Path

from ..config import Config

ROOT = Path(__file__).resolve().parent.parent.parent
_TRIPOSR_DIR = ROOT / "third_party" / "TripoSR"
_SF3D_DIR = ROOT / "third_party" / "stable-fast-3d"
_HUNYUAN_DIR = ROOT / "third_party" / "Hunyuan3D-2"

_MODEL = None        # cache TripoSR
_SF3D_MODEL = None   # cache SF3D


def _ensure_triposr_on_path() -> None:
    if not _TRIPOSR_DIR.exists():
        raise FileNotFoundError(
            f"TripoSR introuvable dans {_TRIPOSR_DIR}. "
            "Lance setup.ps1 pour le cloner."
        )
    if str(_TRIPOSR_DIR) not in sys.path:
        sys.path.insert(0, str(_TRIPOSR_DIR))


def _run_triposr(image_path: Path, cfg: Config, out_path: Path) -> Path:
    import torch
    from PIL import Image

    _ensure_triposr_on_path()
    from tsr.system import TSR  # type: ignore
    from tsr.utils import resize_foreground  # type: ignore

    global _MODEL
    tcfg = cfg.get("img2mesh.triposr", {})

    if _MODEL is None:
        # NB: TSR.from_pretrained n'accepte pas cache_dir ; les poids vont
        # dans le cache HuggingFace par défaut.
        _MODEL = TSR.from_pretrained(
            tcfg.get("model_id", "stabilityai/TripoSR"),
            config_name="config.yaml",
            weight_name="model.ckpt",
        )
        _MODEL.renderer.set_chunk_size(int(tcfg.get("chunk_size", 8192)))
        _MODEL.to("cuda")

    # Préparation de l'image (détourée en amont) : recadrage sur le sujet.
    image = Image.open(image_path).convert("RGBA")
    ratio = float(tcfg.get("foreground_ratio", 0.85))
    image = resize_foreground(image, ratio)
    # Composite sur gris neutre (TripoSR attend du RGB).
    import numpy as np

    arr = np.array(image).astype(np.float32) / 255.0
    rgb = arr[:, :, :3] * arr[:, :, 3:4] + 0.5 * (1 - arr[:, :, 3:4])
    image = Image.fromarray((rgb * 255).astype("uint8"))

    with torch.no_grad():
        scene_codes = _MODEL([image], device="cuda")
        # has_vertex_color=True : récupère la couleur prédite par TripoSR
        # (couleurs par sommet, conservées à l'export pour le moteur de jeu).
        meshes = _MODEL.extract_mesh(
            scene_codes, True, resolution=int(tcfg.get("mc_resolution", 256))
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    meshes[0].export(str(out_path))
    return out_path


def _ensure_sf3d_on_path() -> None:
    if not _SF3D_DIR.exists():
        raise FileNotFoundError(
            f"SF3D introuvable dans {_SF3D_DIR}. Lance setup.ps1 (ou clone le repo)."
        )
    if str(_SF3D_DIR) not in sys.path:
        sys.path.insert(0, str(_SF3D_DIR))


def _run_sf3d(image_path: Path, cfg: Config, out_path: Path) -> Path:
    """Stable-Fast-3D : reconstruit un mesh quad texturé (UV) game-ready.

    SF3D fait lui-même remesh + atlas de texture + réduction de sommets,
    donc sa sortie .glb est déjà exploitable telle quelle dans un moteur.
    """
    import torch
    from PIL import Image

    _ensure_sf3d_on_path()
    from sf3d.system import SF3D  # type: ignore
    from sf3d.utils import resize_foreground  # type: ignore

    global _SF3D_MODEL
    scfg = cfg.get("img2mesh.sf3d", {})

    if _SF3D_MODEL is None:
        _SF3D_MODEL = SF3D.from_pretrained(
            scfg.get("model_id", "stabilityai/stable-fast-3d"),
            config_name="config.yaml",
            weight_name="model.safetensors",
        )
        _SF3D_MODEL.to("cuda")
        _SF3D_MODEL.eval()

    # L'image est déjà détourée en amont ; on recadre sur le sujet.
    image = Image.open(image_path).convert("RGBA")
    image = resize_foreground(image, float(scfg.get("foreground_ratio", 0.85)))

    with torch.no_grad():
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16):
            mesh, _glob = _SF3D_MODEL.run_image(
                [image],
                bake_resolution=int(scfg.get("bake_resolution", 1024)),
                remesh=scfg.get("remesh", "quad"),
                vertex_count=int(scfg.get("target_vertex_count", 10000)),
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    # run_image avec une seule image renvoie un mesh unique.
    m = mesh[0] if isinstance(mesh, (list, tuple)) else mesh
    m.export(str(out_path), include_normals=True)
    return out_path


def _free_gpu() -> None:
    """Libère SDXL / SF3D / TripoSR de la VRAM avant de charger Hunyuan3D."""
    import gc

    import torch

    from . import txt2img
    global _SF3D_MODEL, _MODEL
    txt2img._PIPE = None
    _SF3D_MODEL = None
    _MODEL = None
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def _clean_spikes(mesh, pointiness: float = 3.0, mad_k: float = 6.0):
    """Supprime les artefacts en pic de Hunyuan (échardes fines).

    Trois passes robustes, AVANT le paint (donc sans toucher aux UV) :
      1) garde la plus grosse composante connexe (slivers détachés) ;
      2) ÉROSION PAR POINTE (courbure) : retire les sommets qui "dépassent"
         anormalement par rapport à leurs voisins (Laplacien >> arête locale),
         de façon itérative. Cible les pics fins SANS toucher aux membres lisses
         (un doigt est lisse -> faible Laplacien ; une écharde est pointue) ;
      3) filet de sécurité : retire les faces extrêmement loin du centre
         (médiane + k·MAD) pour les très longs pics, garde-fou 50 %.
    """
    import numpy as np

    try:
        mesh.merge_vertices()
        comps = mesh.split(only_watertight=False)
        if len(comps) > 1:
            mesh = max(comps, key=lambda c: len(c.faces))
    except Exception as e:  # noqa: BLE001
        print(f"[hunyuan] split composantes ignoré ({e})", flush=True)

    # --- (2) Érosion par pointe / courbure (limb-safe) ---
    try:
        total = 0
        for _ in range(15):
            v = mesh.vertices
            e = mesh.edges_unique
            ns = np.zeros_like(v)
            nc = np.zeros(len(v))
            np.add.at(ns, e[:, 0], v[e[:, 1]])
            np.add.at(nc, e[:, 0], 1)
            np.add.at(ns, e[:, 1], v[e[:, 0]])
            np.add.at(nc, e[:, 1], 1)
            nc = np.maximum(nc, 1)
            lap = np.linalg.norm(v - ns / nc[:, None], axis=1)
            medge = float(np.median(np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)))
            bad = (lap / max(medge, 1e-9)) > pointiness
            if not bool(bad.any()):
                break
            face_mask = ~bad[mesh.faces].any(axis=1)
            if int(face_mask.sum()) < len(mesh.faces) * 0.5:
                break  # garde-fou
            total += int((~face_mask).sum())
            mesh.update_faces(face_mask)
            mesh.remove_unreferenced_vertices()
        if total:
            print(f"[hunyuan] {total} faces de pic (pointe) retirées", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[hunyuan] érosion pointe ignorée ({e})", flush=True)

    # --- (3) Filet de sécurité : très longs pics (distance au centre) ---
    try:
        total2 = 0
        for _ in range(5):
            v = mesh.vertices
            center = np.median(v, axis=0)
            d = np.linalg.norm(v - center, axis=1)
            med = float(np.median(d))
            mad = float(np.median(np.abs(d - med))) + 1e-6
            keep_v = d <= med + mad_k * mad
            if bool(keep_v.all()):
                break
            face_mask = keep_v[mesh.faces].all(axis=1)
            if int(face_mask.sum()) < len(mesh.faces) * 0.5:
                break
            total2 += int((~face_mask).sum())
            mesh.update_faces(face_mask)
            mesh.remove_unreferenced_vertices()
        if total2:
            print(f"[hunyuan] {total2} faces de pic (distance) retirées", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"[hunyuan] trim distance ignoré ({e})", flush=True)

    return mesh


def _run_hunyuan(image_path: Path, cfg: Config, out_path: Path) -> Path:
    """Hunyuan3D-2 : forme propre + texture. Séquentiel pour tenir en 10 Go.

    Étapes : libère la VRAM -> forme (shape) -> nettoyage + réduction de faces
    -> libère -> texture (paint) -> libère -> export GLB texturé.
    """
    import gc

    import torch
    from PIL import Image

    from ..debug_log import log_persist

    hcfg = cfg.get("img2mesh.hunyuan3d", {})
    repo = hcfg.get("model_id", "tencent/Hunyuan3D-2")
    max_faces = int(hcfg.get("max_faces", 16000))
    cpu_offload = bool(hcfg.get("cpu_offload", True))
    octree_resolution = int(hcfg.get("octree_resolution", 256))
    num_steps = int(hcfg.get("num_inference_steps", 30))
    flashvdm = bool(hcfg.get("flashvdm", True))
    spike_pointiness = float(hcfg.get("spike_pointiness", 3.0))
    log_persist(
        f"HUNYUAN start octree={octree_resolution} steps={num_steps} "
        f"flashvdm={flashvdm} cpu_offload={cpu_offload}",
        with_gpu=True,
    )

    if not _HUNYUAN_DIR.exists():
        raise FileNotFoundError(
            f"Hunyuan3D-2 introuvable dans {_HUNYUAN_DIR}. Clone le repo."
        )
    if str(_HUNYUAN_DIR) not in sys.path:
        sys.path.insert(0, str(_HUNYUAN_DIR))

    _free_gpu()  # libère SDXL avant d'attaquer Hunyuan
    image = Image.open(image_path).convert("RGBA")

    # --- Forme ---
    from hy3dgen.shapegen import (
        DegenerateFaceRemover,
        FaceReducer,
        FloaterRemover,
        Hunyuan3DDiTFlowMatchingPipeline,
    )

    log_persist("HUNYUAN shape: chargement du modèle…", with_gpu=True)
    shape = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained(repo)
    if flashvdm:
        # Décodage de volume accéléré (VAE turbo) : gros gain sur l'étape lente.
        try:
            shape.enable_flashvdm()
        except Exception as e:  # noqa: BLE001
            print(f"[hunyuan] flashvdm indispo ({e})", flush=True)
    if cpu_offload:
        # Ne garde qu'un sous-module à la fois sur le GPU (~3-4 Go au lieu de
        # ~6-10). Défensif : sur certaines versions de Hunyuan la méthode shape
        # est cassée -> on retombe sur le GPU complet (qui tient déjà en 10 Go).
        try:
            shape.enable_model_cpu_offload()
        except Exception as e:  # noqa: BLE001
            # ATTENTION : cette méthode déplace le modèle sur CPU AVANT de planter
            # (sur cette version de Hunyuan). On le rapatrie sur GPU, sinon la
            # diffusion tournerait sur CPU = extrêmement lent.
            shape.to("cuda")
            print(f"[hunyuan] cpu_offload shape indispo ({e}) -> GPU complet", flush=True)
    log_persist("HUNYUAN shape: inférence (diffusion + décodage volume)…", with_gpu=True)
    mesh = shape(
        image=image,
        octree_resolution=octree_resolution,
        num_inference_steps=num_steps,
    )[0]
    log_persist(f"HUNYUAN shape: OK ({len(mesh.faces)} faces) -> nettoyage", with_gpu=True)
    mesh = FloaterRemover()(mesh)
    mesh = DegenerateFaceRemover()(mesh)
    mesh = FaceReducer()(mesh, max_facenum=max_faces)  # mesh game-ready
    mesh = _clean_spikes(mesh, pointiness=spike_pointiness)  # érode les pics (courbure)
    try:
        import numpy as np
        _bb = mesh.bounds
        _sz = _bb[1] - _bb[0]
        _nc = len(mesh.split(only_watertight=False))
        log_persist(
            "HUNYUAN mesh final: faces=%d bbox=%.2fx%.2fx%.2f X/Y=%.2f composantes=%d"
            " %s" % (len(mesh.faces), _sz[0], _sz[1], _sz[2],
                     _sz[0] / max(_sz[1], 1e-9), _nc,
                     "<-- SUSPECT (large/multi = double silhouette ?)"
                     if (_sz[0] / max(_sz[1], 1e-9) > 1.1 or _nc > 1) else "OK")
        )
    except Exception as _e:  # noqa: BLE001
        log_persist(f"HUNYUAN mesh stats ignoré ({_e})")
    del shape
    gc.collect()
    torch.cuda.empty_cache()
    log_persist(f"HUNYUAN nettoyage OK ({len(mesh.faces)} faces) -> texture", with_gpu=True)

    # --- Texture ---
    from hy3dgen.texgen import Hunyuan3DPaintPipeline

    log_persist("HUNYUAN paint: chargement du modèle…", with_gpu=True)
    paint = Hunyuan3DPaintPipeline.from_pretrained(repo)
    if cpu_offload:
        try:
            paint.enable_model_cpu_offload()
        except Exception as e:  # noqa: BLE001
            print(f"[hunyuan] cpu_offload paint indispo ({e}) -> GPU complet", flush=True)
    log_persist("HUNYUAN paint: inférence (texture)…", with_gpu=True)
    mesh = paint(mesh, image=image)
    del paint
    gc.collect()
    torch.cuda.empty_cache()
    log_persist("HUNYUAN paint OK -> export GLB", with_gpu=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(out_path))
    log_persist(f"HUNYUAN export OK -> {out_path.name}", with_gpu=True)
    return out_path


def image_to_mesh(image_path: Path, cfg: Config, out_path: Path) -> Path:
    """Génère un mesh à partir de l'image détourée (backend configurable)."""
    backend = cfg.get("img2mesh.backend", "sf3d").lower()
    if backend == "hunyuan3d":
        return _run_hunyuan(image_path, cfg, out_path)
    if backend == "sf3d":
        return _run_sf3d(image_path, cfg, out_path)
    if backend == "triposr":
        return _run_triposr(image_path, cfg, out_path)
    raise NotImplementedError(
        f"Backend img2mesh '{backend}' non implémenté. "
        "Disponibles : 'hunyuan3d', 'sf3d', 'triposr'."
    )
