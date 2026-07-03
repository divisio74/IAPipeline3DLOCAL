#!/usr/bin/env python
"""Télécharge un mesh Roblox (assetdelivery) et le convertit en GLB.
Parse les formats binaires v2/v3/v4 (v4 = meshes skinnés modernes, avec
couleurs par sommet). Sert au MODE TÊTE-BRAINROT : isoler la tête d'un
brainrot pour la greffer sur un corps généré.

Usage : python bench/rbx_mesh_fetch.py <assetId> <out.glb> [--info]
"""
import io
import struct
import sys

import numpy as np
import requests

ASSET_ID = sys.argv[1].replace("rbxassetid://", "")
OUT = sys.argv[2]
INFO = "--info" in sys.argv

# assetdelivery anonyme = 401 depuis 2023 -> passer par l'Asset Delivery API
# Open Cloud avec la clé du projet (env ROBLOX_API_KEY) qui renvoie une URL
# de contenu signée.
import os

key = os.environ.get("ROBLOX_API_KEY", "")
if key:
    meta = requests.get(
        f"https://apis.roblox.com/asset-delivery-api/v1/assetId/{ASSET_ID}",
        headers={"x-api-key": key})
    print(f"[rbxmesh] open cloud delivery: {meta.status_code}", flush=True)
    meta.raise_for_status()
    loc = meta.json().get("location")
    if not loc:
        sys.exit(f"[rbxmesh] pas de location dans la réponse: {meta.text[:300]}")
    r = requests.get(loc)
else:
    r = requests.get(f"https://assetdelivery.roblox.com/v1/asset/?id={ASSET_ID}",
                     headers={"User-Agent": "RobloxStudio/WinInet"})
r.raise_for_status()
data = r.content
print(f"[rbxmesh] {len(data)} octets téléchargés", flush=True)

head = data[:13].decode("ascii", errors="replace")
print(f"[rbxmesh] header: {head!r}", flush=True)


def parse_v2_v3(buf, version):
    f = io.BytesIO(buf)
    if version.startswith("2"):
        hsize, sv, sf = struct.unpack("<HBB", f.read(4))
        nv, nf = struct.unpack("<II", f.read(8))
        nlods = 0
    else:  # v3
        hsize, sv, sf, slod, nlods = struct.unpack("<HBBHH", f.read(8))
        nv, nf = struct.unpack("<II", f.read(8))
    verts = np.frombuffer(f.read(nv * sv), dtype=np.uint8).reshape(nv, sv)
    pos = verts[:, 0:12].copy().view(np.float32).reshape(nv, 3)
    nrm = verts[:, 12:24].copy().view(np.float32).reshape(nv, 3)
    uv = verts[:, 24:32].copy().view(np.float32).reshape(nv, 2)
    col = (verts[:, 32:36].copy() if sv >= 40 else None)
    faces = np.frombuffer(f.read(nf * 12), dtype=np.uint32).reshape(nf, 3)
    if nlods:
        lods = np.frombuffer(f.read(nlods * 4), dtype=np.uint32)
        faces = faces[lods[0]:lods[1]]  # LOD0
    return pos, nrm, uv, col, faces


def parse_v4(buf):
    f = io.BytesIO(buf)
    (hsize, lod_type, nv, nf, nlods, nbones, sz_names, nsubsets,
     nhq, _pad) = struct.unpack("<HHIIHHIHBB", f.read(24))
    print(f"[rbxmesh] v4: verts={nv} faces={nf} lods={nlods} bones={nbones} subsets={nsubsets}", flush=True)
    verts = np.frombuffer(f.read(nv * 40), dtype=np.uint8).reshape(nv, 40)
    pos = verts[:, 0:12].copy().view(np.float32).reshape(nv, 3)
    nrm = verts[:, 12:24].copy().view(np.float32).reshape(nv, 3)
    uv = verts[:, 24:32].copy().view(np.float32).reshape(nv, 2)
    col = verts[:, 36:40].copy()
    if nbones > 0:
        f.read(nv * 8)  # envelopes (indices+poids) — ignorés pour la découpe
    faces = np.frombuffer(f.read(nf * 12), dtype=np.uint32).reshape(nf, 3)
    if nlods:
        lods = np.frombuffer(f.read(nlods * 4), dtype=np.uint32)
        if len(lods) >= 2:
            faces = faces[lods[0]:lods[1]]
    return pos, nrm, uv, col, faces


if head.startswith("version 2"):
    pos, nrm, uv, col, faces = parse_v2_v3(data[13:], "2")
elif head.startswith("version 3"):
    pos, nrm, uv, col, faces = parse_v2_v3(data[13:], "3")
elif head.startswith("version 4") or head.startswith("version 5"):
    pos, nrm, uv, col, faces = parse_v4(data[13:])
else:
    sys.exit(f"[rbxmesh] format non géré: {head!r}")

print(f"[rbxmesh] LOD0: {len(pos)} verts, {len(faces)} faces ; "
      f"bbox={pos.min(axis=0).round(2)} -> {pos.max(axis=0).round(2)}", flush=True)
if col is not None:
    u = np.unique(col.reshape(-1, 4), axis=0)
    print(f"[rbxmesh] couleurs par sommet : {len(u)} uniques (ex: {u[:3].tolist()})", flush=True)
if INFO:
    sys.exit(0)

import trimesh

mesh = trimesh.Trimesh(vertices=pos, faces=faces, process=False)
mesh.visual = trimesh.visual.TextureVisuals(uv=uv)
if col is not None and len(np.unique(col.reshape(-1, 4), axis=0)) > 1:
    mesh.visual = trimesh.visual.ColorVisuals(mesh, vertex_colors=col)
mesh.export(OUT)
print(f"[rbxmesh] -> {OUT}", flush=True)
