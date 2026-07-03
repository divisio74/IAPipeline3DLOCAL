# PIPELINE FUSION v1 — GELÉE (validée par le user 2026-07-03)

⚠️ CE DOSSIER EST UN INSTANTANÉ. Ne pas modifier ces scripts : les futures
expériences travaillent sur les copies de bench/ ou de nouveaux fichiers.
Preuves en jeu : ExpFusionCroc (x=108), ExpFusionShark (x=121),
ExpFusionTung (x=134), ExpFusionPatapim (x=147).

## Recette complète (corps généré + tête brainrot fusionnés SANS couture)

1. **Corps** — `python bench/gen_images.py <concept>` : entrée CONCEPTS avec
   clause tête-œuf + palette assortie à la tête ; **décrire aussi les traits
   iconiques du corps du brainrot (ex. grands pieds nus de Patapim)**.
   Puis `remove_pedestal.py` et `blur_head_region.py` (FRAC selon silhouette).

2. **Tête brainrot** — MÉTHODE GÉNÉRIQUE (indépendante du format de mesh) :
   - cloner le brainrot de la map sur plateau à fond gris (mur Color 170,170,170) ;
     les modèles BrainrotPack.Normal sont stockés COUCHÉS → pitch +90° ;
   - `screen_capture` serré sur la tête ; les captures sont des PNG dans
     `%LOCALAPPDATA%/Roblox/tmp-capture-storage/wob-*` (les copier) ;
   - crop PIL + CHROMA-KEY gris (sat>22 | lum<90, binary_fill_holes, plus
     grosse composante). PAS rembg (mange les faces tan claires : nez Patapim).
   - (alternative mesh v2/v3/v4 : rbx_mesh_fetch.py + cut_brainrot_head.py +
     exp_render_head.py — gamma 2.2 sur couleurs par sommet)

3. **Composite** — PIL alpha_composite de la tête sur la zone tête gommée
   (~30-40 % de la largeur du corps, chevauchement épaules). Cropper la tête
   SERRÉ (sans épaules — leçon Patapim : appendice parasite sinon).

4. **Métamorphose réalisme** — `python bench/exp_img2img.py composite.png
   <dir> "<prompt fusion horreur>" --strength 0.45 --seed 7`.
   strength = curseur : 0.35 fidèle → 0.45 validé → 0.6+ perd la forme carrée.
   Décrire les traits à PRÉSERVER dans le prompt (ex. "big black eyes" sinon
   la peinture Hunyuan les délave).

5. **3D** — entrée PROMPTS (opt_offload) décrivant la tête "blocky/square" ;
   `python bench/opt_offload.py full <concept>` → copier raw_az000/090/180/270
   → front/left/back/right → `python bench/run_hunyuan.py mv <concept>`.

6. **Export/Import** — `bl_decimate_glb.py <mv.glb> <19k.glb> 19000` →
   `bl_glb2fbx.py` (textures écrites sur disque avant embed, colors LINEAR) →
   `roblox_upload.py --type Model --creator user:<TON_ID_ROBLOX>` →
   insert_asset + ScaleTo (hauteur 12) + PivotTo.

Temps mesuré : ~14 min/monstre (3080 10 Go, VRAM max 10.4 Go au paint).

## Variante "tête pixel authentique" (greffe, toujours dispo)
bl_remove_head.py keep_frac=0.35 (moignon) + attach_brainrot_head.lua
(ancrage raycast horizontal, tête = 25 % hauteur corps). Tête 100 % fidèle
mais couture visible et non riggée.
