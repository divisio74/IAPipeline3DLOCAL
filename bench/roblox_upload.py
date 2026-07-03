#!/usr/bin/env python
"""Upload un asset vers Roblox via l'API Open Cloud (Assets). 100% local côté
génération ; ceci ne fait QUE livrer le fichier chez Roblox (API gratuite, clé
requise). Ne jamais committer la clé.

Types : Model (fbx riggé/animé), Mesh, Decal/Image (png/jpg), Audio (mp3/ogg).

Usage :
  set ROBLOX_API_KEY=xxxx
  python bench/roblox_upload.py --file bench/current/golem_walk_roblox.fbx ^
     --type Model --creator user:123456   (ou group:987654) --name "Golem"

Affiche l'assetId final (utilisable in-game via InsertService:LoadAsset).
"""
import argparse
import json
import os
import sys
import time

import requests

API = "https://apis.roblox.com/assets/v1"
CT = {"Model": "model/fbx", "Mesh": "model/fbx", "Decal": "image/png",
      "Image": "image/png", "Audio": "audio/mpeg", "Animation": "model/fbx"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--type", default="Model", choices=list(CT.keys()))
    ap.add_argument("--creator", required=True, help="user:<id> ou group:<id>")
    ap.add_argument("--name", default="monster")
    ap.add_argument("--desc", default="généré par la pipeline locale")
    ap.add_argument("--key", default=os.environ.get("ROBLOX_API_KEY", ""))
    a = ap.parse_args()
    if not a.key:
        sys.exit("Pas de clé : --key ou ROBLOX_API_KEY")
    kind, cid = a.creator.split(":")
    creator = {"userId": int(cid)} if kind == "user" else {"groupId": int(cid)}

    req = {"assetType": a.type, "displayName": a.name, "description": a.desc,
           "creationContext": {"creator": creator}}
    with open(a.file, "rb") as f:
        data = f.read()
    files = {
        "request": (None, json.dumps(req), "application/json"),
        "fileContent": (os.path.basename(a.file), data, CT[a.type]),
    }
    print(f"[upload] {a.file} ({len(data)/1e6:.1f} Mo) type={a.type} -> Roblox...", flush=True)
    r = requests.post(f"{API}/assets", headers={"x-api-key": a.key}, files=files)
    if r.status_code >= 300:
        sys.exit(f"[upload] ECHEC {r.status_code}: {r.text}")
    op = r.json()
    path = op.get("path") or f"operations/{op.get('operationId', '')}"
    print(f"[upload] opération lancée : {path} — modération/traitement en cours...", flush=True)

    for i in range(60):
        time.sleep(3)
        g = requests.get(f"{API}/{path}", headers={"x-api-key": a.key})
        if g.status_code >= 300:
            print(f"  poll {g.status_code}: {g.text[:200]}"); continue
        j = g.json()
        if j.get("done"):
            resp = j.get("response", {})
            aid = resp.get("assetId") or resp.get("id")
            print(f"\n[upload] OK  assetId = {aid}")
            print(f"  in-game : local m = game:GetService('InsertService'):LoadAsset({aid})")
            return 0
        print(f"  ... en cours ({i*3}s)")
    print("[upload] timeout — vérifie le Creator Dashboard (modération parfois longue).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
