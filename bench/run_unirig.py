#!/usr/bin/env python
"""Phase 3 — Orchestrateur UniRig sous Windows (port fidèle des .sh, sans bash).

Enchaîne, dans le venv py3.11 dédié et depuis le dossier UniRig :
  1. extract  (bpy : échantillonne le mesh -> raw_data.npz)
  2. skeleton (run.py : prédit le squelette -> *_skeleton.fbx)
  3. extract  (sur le skeleton.fbx)
  4. skin     (run.py : prédit le skinning -> *_skin.fbx)
  5. merge    (recolle rig + textures du mesh original -> *_rigged.glb)

Usage : python bench/run_unirig.py <mesh_in> <out_dir> <name>
        (exécuté AVEC le python .venv-rig, depuis la racine du projet)
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNIRIG = ROOT / "third_party" / "UniRig"
PY = ROOT / ".venv-rig" / "Scripts" / "python.exe"

DATA_CFG = "configs/data/quick_inference.yaml"
SKEL_TASK = "configs/task/quick_inference_skeleton_articulationxl_ar_256.yaml"
SKIN_TASK = "configs/task/quick_inference_unirig_skin.yaml"
SUFFIX = "obj,fbx,FBX,dae,glb,gltf,vrm"


def _run(args, tag, expect=None):
    """Lance une étape. bpy 4.2 sous Windows segfault au teardown (0xC0000005)
    APRÈS avoir écrit ses sorties -> on valide par l'existence du fichier attendu,
    pas par le code retour (sinon faux échec)."""
    print(f"\n[unirig] >>> {tag}", flush=True)
    print("[unirig] " + " ".join(str(a) for a in args), flush=True)
    p = subprocess.run([str(PY)] + args, cwd=str(UNIRIG))
    if expect is not None:
        found = expect() if callable(expect) else Path(expect).exists()
        if found:
            if p.returncode != 0:
                print(f"[unirig] (code {p.returncode} ignoré : sortie présente — "
                      f"segfault teardown bpy)", flush=True)
            return
        raise SystemExit(f"[unirig] ÉCHEC {tag}: sortie absente (code {p.returncode})")
    if p.returncode != 0:
        raise SystemExit(f"[unirig] ÉCHEC à l'étape: {tag} (code {p.returncode})")


def _npz_exists(npz_dir: str):
    d = UNIRIG / npz_dir
    return d.exists() and any(d.rglob("raw_data.npz"))


def extract(input_mesh: Path, npz_dir: str):
    ts = time.strftime("%Y_%m_%d_%H_%M_%S")
    # purge le npz précédent pour ne pas valider sur un vieux fichier
    import shutil
    if (UNIRIG / npz_dir).exists():
        shutil.rmtree(UNIRIG / npz_dir, ignore_errors=True)
    _run(["-m", "src.data.extract", f"--config={DATA_CFG}",
          f"--require_suffix={SUFFIX}", "--force_override=true", "--num_runs=1",
          "--id=0", f"--time={ts}", "--faces_target_count=50000",
          f"--input={input_mesh}", f"--output_dir={npz_dir}"], "extract",
         expect=lambda: _npz_exists(npz_dir))


def main():
    import shutil

    mesh_in = Path(sys.argv[1]).resolve()
    out_dir = Path(sys.argv[2]).resolve()
    name = sys.argv[3]
    out_dir.mkdir(parents=True, exist_ok=True)

    # IMPORTANT : extract ne respecte output_dir QUE si --input est RELATIF au
    # cwd UniRig (sinon il écrit à côté de la source). On met donc tout dans un
    # staging relatif et propre (sans espaces), puis on recopie le résultat.
    ext = mesh_in.suffix
    work_rel = f"work/{name}"
    work_abs = UNIRIG / "work" / name
    if work_abs.exists():
        shutil.rmtree(work_abs, ignore_errors=True)
    work_abs.mkdir(parents=True, exist_ok=True)
    shutil.copy(mesh_in, work_abs / f"input{ext}")

    inp = f"{work_rel}/input{ext}"
    skel_rel, skin_rel, rig_rel = (f"{work_rel}/skeleton.fbx",
                                   f"{work_rel}/skin.fbx", f"{work_rel}/rigged.glb")
    skel, skin, rigged = (work_abs / "skeleton.fbx", work_abs / "skin.fbx",
                          work_abs / "rigged.glb")
    npz = f"tmp/{name}"

    t0 = time.time()
    # --- squelette ---
    extract(inp, npz)
    _run(["run.py", f"--task={SKEL_TASK}", "--seed=12345",
          f"--input={inp}", f"--output={skel_rel}", f"--npz_dir={npz}"], "skeleton",
         expect=skel)

    # --- skinning (extract sur le skeleton.fbx puis prédiction) ---
    extract(skel_rel, npz)
    _run(["run.py", f"--task={SKIN_TASK}", "--seed=12345",
          f"--input={skel_rel}", f"--output={skin_rel}", f"--npz_dir={npz}",
          "--data_name=raw_data.npz"], "skin", expect=skin)

    # --- merge rig + textures originales ---
    _run(["-m", "src.inference.merge", f"--require_suffix={SUFFIX}",
          "--num_runs=1", "--id=0", f"--source={skin_rel}", f"--target={inp}",
          f"--output={rig_rel}"], "merge", expect=rigged)

    final = out_dir / f"{name}_rigged.glb"
    shutil.copy(rigged, final)
    for src, dst in [(skel, out_dir / f"{name}_skeleton.fbx"),
                     (skin, out_dir / f"{name}_skin.fbx")]:
        if src.exists():
            shutil.copy(src, dst)

    dt = time.time() - t0
    print(f"\n[unirig] OK en {dt:.0f}s -> {final}", flush=True)
    print(f"[unirig] skeleton={skel.exists()} skin={skin.exists()} rigged={rigged.exists()}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
