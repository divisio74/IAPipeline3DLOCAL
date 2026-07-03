# IAPipeline3DLOCAL — Monstres 3D générés par IA pour "Invoquer un Brainrot"

Pipeline 100 % locale (RTX 3080 10 Go) qui génère des **monstres 3D texturés
prêts pour Roblox** en ~12-18 minutes :

```
prompt ──▶ SDXL ──▶ 4 vues (MV-Adapter) ──▶ mesh texturé (Hunyuan3D-2mv)
       ──▶ rig (UniRig) ──▶ FBX 19k tris ──▶ upload Open Cloud ──▶ Studio
```

Deux pipelines validées en jeu :

| | Pipeline A — CLASSIQUE | Pipeline B — HYBRIDE FUSION |
|---|---|---|
| Résultat | monstre original, visage projeté auto sur la tête | corps généré + vraie tête de brainrot de la map, fondus en un seul mesh |
| Style | horreur organique | « le brainrot devient réel » |
| Recette | `final-readme.md` §3 | `final-readme.md` §4 + `bench/fusion_v1_frozen/` |

## Démarrage

1. **Installation** (une fois) : [SETUP.md](SETUP.md)
2. **Lancer les pipelines** (pas-à-pas copiable) : [final-readme.md](final-readme.md)
3. Recette gelée de référence de l'hybride : [bench/fusion_v1_frozen/README_RECETTE.md](bench/fusion_v1_frozen/README_RECETTE.md)

## Ce qui n'est PAS dans le repo (voulu)

- `.roblox_key` (ta clé Open Cloud personnelle — voir SETUP §5)
- `third_party/` (Hunyuan3D-2, MV-Adapter, UniRig — clonés par SETUP §2)
- `models/` et les caches HuggingFace (téléchargés au premier run)
- les venvs `.venv` / `.venv-rig` (créés par SETUP §1 et §3)
- les sorties de génération (`bench/inputs|views|out|rig|current`)

## Règles importantes

- **Ne jamais commit une clé API** (le `.gitignore` protège `.roblox_key`).
- Une seule étape GPU à la fois (10 Go de VRAM, le paint Hunyuan monte à 10.4).
- Les constantes de `project_face.py` sont **globales** : ne pas les retoucher
  pour un monstre particulier, la pipeline doit rester 100 % automatique.
