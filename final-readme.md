# FINAL README — Lancer les pipelines de monstres sans l'assistant

Deux pipelines validées produisent un monstre FBX texturé importé dans
"Invoquer un Brainrot" :

- **Pipeline A — CLASSIQUE (non hybride)** : corps généré + tête lisse + visage
  projeté automatiquement.
- **Pipeline B — HYBRIDE FUSION** : corps généré + vraie tête de brainrot de la
  map, fondues en UN SEUL mesh (recette gelée dans `bench/fusion_v1_frozen/`).

Toutes les commandes ci-dessous se lancent en **PowerShell**, depuis la racine
du projet (`pipeline IA`). Remplace `<concept>` par le nom de ton monstre.

---

## 0. Prérequis (une fois)

> **Première installation ?** Suivre d'abord **[SETUP.md](SETUP.md)**
> (venvs, third_party, Blender, clé API). Le tableau ci-dessous résume ce qui
> doit exister ensuite.

| Chose | Où |
|---|---|
| Python pipeline | `.venv\Scripts\python.exe` (SDXL, Hunyuan, rembg, trimesh, peft) |
| Python rig | `.venv-rig\Scripts\python.exe` (UniRig, py3.11) |
| Blender | `C:\Program Files\Blender Foundation\Blender 5.1\blender.exe` |
| Clé Roblox | fichier `.roblox_key` à la racine (ne jamais commit/afficher) |
| GPU | RTX 3080 10 Go — ne rien lancer d'autre sur le GPU pendant |

Pose la clé pour la session PowerShell :

```powershell
$env:ROBLOX_API_KEY = (Get-Content .roblox_key -Raw).Trim()
$blender = "C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
```

---

## 1. Déclarer un nouveau monstre (les 2 pipelines)

Éditer **`bench/gen_images.py`** → dict `CONCEPTS` : copier un bloc `biped_*`
existant, changer le nom, le `seed` et le prompt. Règles du prompt :

- TOUJOURS la clause tête-œuf : `smooth blank featureless egg head, absolutely
  no face, no eyes, no mouth on head` (sinon SDXL met une tête détaillée) ;
- décrire la palette EN MOTS (`olive green khaki`, `pale grey-blue`…) et les
  détails de peau (`scars, stitches, boils`) ;
- ≤ 77 tokens CLIP (au-delà = coupé silencieusement) ;
- garder le bloc `negative` standard (anti-visage + anti-piédestal).

Éditer **`bench/opt_offload.py`** → dict `PROMPTS` : une ligne compacte pour le
même concept, AVEC la clause tête-œuf (sinon MV-Adapter réinvente un museau de
profil).

---

## 2. Tronc commun : générer le corps 3D texturé

```powershell
# 2.1 Concept SDXL + détourage (≈1 min)
python bench/gen_images.py <concept>

# 2.2 Nettoyage socle + gommage de la tête dans l'image
python bench/remove_pedestal.py bench/inputs/<concept>/02_cut.png bench/inputs/<concept>/02_cut.png
python bench/blur_head_region.py bench/inputs/<concept>/02_cut.png bench/inputs/<concept>/02_cut.png 0.25 22
#   0.25 = fraction haute de la silhouette à flouter : 0.20 tête haute,
#   0.45+ si la tête/gueule descend bas (vérifier l'image à l'œil !)

# 2.3 Les 4 vues MV-Adapter (≈1-2 min, 8.5 Go VRAM)
python bench/opt_offload.py full <concept>
Copy-Item bench/views/<concept>_off/raw_az000.png bench/views/<concept>/front.png -Force
Copy-Item bench/views/<concept>_off/raw_az090.png bench/views/<concept>/left.png  -Force
Copy-Item bench/views/<concept>_off/raw_az180.png bench/views/<concept>/back.png  -Force
Copy-Item bench/views/<concept>_off/raw_az270.png bench/views/<concept>/right.png -Force
#   (créer bench/views/<concept>/ au premier passage : New-Item -ItemType Directory)

# 2.4 Forme + peinture Hunyuan3D (≈2 min + 1-2 min, pic 10.4 Go)
python bench/run_hunyuan.py mv <concept>
#   -> bench/out/<concept>/mv.glb  (50 000 faces, texturé)
```

---

## 3. Pipeline A — CLASSIQUE (visage projeté)

```powershell
# 3.1 Rig UniRig (≈2 min, venv dédié)
.venv-rig\Scripts\python.exe bench/run_unirig.py bench/out/<concept>/mv.glb bench/rig <concept>
#   -> bench/rig/<concept>_rigged.glb

# 3.2 Os de la tête (lire la ligne "CHOIX AUTO = bone_N")
& $blender -b --python bench/diag_head_bone.py -- bench/rig/<concept>_rigged.glb

# 3.3 Image de visage (palette corrélée au corps À LA GÉNÉRATION)
python bench/gen_face_projection.py bench/current/<concept>_face_src.png 7 --palette-from bench/out/<concept>/mv.glb
python bench/prep_face_src.py bench/current/<concept>_face_src.png bench/current/<concept>_face_clean.png
#   (écrit aussi les sidecars .fill.txt et .frame.txt = auto-cadrage)

# 3.4 Projection du visage sur la tête (remplacer bone_N)
& $blender -b --python bench/project_face.py -- bench/rig/<concept>_rigged.glb bone_N bench/current/<concept>_face_clean.png bench/current/<concept>_face.glb bench/current/<concept>_prev.png
#   Vérifier <concept>_prev.png : visage centré, dégradé propre.
#   Constantes GLOBALES (ne pas retoucher par modèle !) : FRONT_THRESH=0.28,
#   PAINT_THRESH=0.10, FACE_FADE_TOP=0.50, FACE_MATCH=0.55, MAX_TILT_DEG=35.

# 3.5 Export FBX Roblox (décimation 19k, tête protégée)
$env:DECIMATE_TARGET = "19000"
& $blender -b --python bench/bl_export_fbx.py -- bench/current/<concept>_face.glb bench/current/<concept>_roblox.fbx
```

## 4. Pipeline B — HYBRIDE FUSION (tête de brainrot)

Recette complète gelée : **`bench/fusion_v1_frozen/README_RECETTE.md`**.
Résumé exécutable :

```powershell
# 4.1 Capturer la tête du brainrot dans Studio :
#     - cloner le brainrot (BrainrotPack.Normal) loin de la map, debout
#       (les modèles du pack sont stockés couchés : rotation +90° en X),
#       devant un mur gris uni (Part Neon, Color 150,150,150) ;
#     - screenshot serré sur la tête (les captures Studio sont des PNG dans
#       $env:LOCALAPPDATA\Roblox\tmp-capture-storage\) ;
# 4.2 Détourer la tête (clé chromatique, PAS rembg) :
python bench/fusion_headcut.py <capture.png> bench/brainrot_src/<tete>.png 220 20 870 720
#   (les 4 nombres = rectangle de recadrage, à ajuster à l'œil)

# 4.3 Coller la tête sur le corps gommé (étapes 2.1-2.2 faites)
python bench/fusion_composite.py bench/inputs/<concept>/02_cut.png bench/brainrot_src/<tete>.png bench/inputs/<concept>/composite.png --width 340 --cx 470 --cy 235
#   --width ≈ 30-40 % de la largeur du corps ; cx/cy = position du cou.
#   CADRER LA TÊTE SERRÉ (sans épaules) sinon appendices parasites en 3D.

# 4.4 Métamorphose "l'icône devient réelle" (img2img, curseur = --strength)
python bench/exp_img2img.py bench/inputs/<concept>/composite.png bench/inputs/<concept> "<description du monstre avec 'giant blocky square ... head turning into real flesh', traits iconiques du corps, horror game enemy, full body, front view, plain grey background>" --strength 0.45 --seed 7
#   0.35 = très fidèle au voxel ; 0.45 = validé ; 0.6+ = perd la forme carrée.
#   Écrit bench/inputs/<concept>/02_cut.png (prêt pour l'étape vues).

# 4.5 Enchaîner les étapes 2.3 et 2.4 (vues + Hunyuan) puis :
& $blender -b --python bench/bl_decimate_glb.py -- bench/out/<concept>/mv.glb bench/out/<concept>/mv_19k.glb 19000
& $blender -b --python bench/bl_glb2fbx.py -- bench/out/<concept>/mv_19k.glb bench/current/<concept>_roblox.fbx
#   Le prompt de vues (opt_offload) doit décrire "giant square blocky ... head".
```

Variante « tête pixel authentique » (greffe, couture visible mais tête 100 %
fidèle) : décapiter avec `bl_remove_head.py <rigged.glb> bone_N <out.glb> 0.35`
(moignon 35 %), exporter, puis greffer dans Studio avec
`bench/attach_brainrot_head.lua` (ancrage par raycast, tout est commenté).

---

## 5. Upload + import dans Roblox

```powershell
python bench/roblox_upload.py --file bench/current/<concept>_roblox.fbx --type Model --creator user:<TON_ID_ROBLOX> --name "<NomDuMonstre>"
#   -> affiche "assetId = XXXXXXXX" (modération ~30-60 s)
```

Dans Studio (sans l'assistant/MCP) : Boîte à outils → **Inventaire → Mes
modèles** → insérer le modèle uploadé, puis dans la barre de commandes :

```lua
local m = workspace["<NomDuMonstre>"]
local _, size = m:GetBoundingBox()
m:ScaleTo((m:GetScale() or 1) * 12 / size.Y)   -- ~12 studs de haut
m:PivotTo(CFrame.new(X, 6.2, Z))               -- position voulue
for _, d in ipairs(m:GetDescendants()) do
  if d:IsA("BasePart") then d.Anchored = true end
end
```

---

## 6. Pièges connus (si ça rate, regarder ici d'abord)

| Symptôme | Cause / remède |
|---|---|
| Visage/museau sur le concept malgré la clause tête-œuf | flou plus profond (`blur_head_region` FRAC 0.4-0.58) |
| Museau réinventé dans les vues de profil | clause tête-œuf absente du prompt `opt_offload.py` |
| Prompt tronqué (warning "77 tokens") | raccourcir : la fin du prompt est coupée en silence |
| FBX importé sans texture | réimporter et vérifier ; textures écrites sur disque avant export (déjà géré par les scripts `bl_*`) |
| Couleurs délavées après aller-retour GLB→FBX | export couleurs `LINEAR`, jamais `SRGB` (géré dans `bl_glb2fbx.py`) |
| Upload 403 / téléchargement de mesh refusé | scope `legacy-asset:manage` requis sur la clé API |
| Mesh > 21k triangles refusé à l'import | toujours passer par la décimation 19000 |
| LoRA brainrot (expérience en cours) | voir `bench/lora_out_v2/RESUME.md` |

**Temps total mesuré : ~12-18 min par monstre** (3080, 10 Go). Ne pas lancer
deux étapes GPU en parallèle.
