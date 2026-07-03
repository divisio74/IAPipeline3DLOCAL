"""Exporte un GLB animé (mesh+armature+anims) en FBX Roblox-ready.
Réglages Roblox : Y-up, pas de leaf bones, textures embarquées, 1 racine.
Option DECIMATE_TARGET (env) : décime le mesh à N triangles (limite Roblox).
Si plusieurs actions et SPLIT_CLIPS=1 : un FBX par clip (idle/walk/death), sinon un seul.

Usage : blender -b --python bl_export_fbx.py -- <in.glb> <out.fbx>
"""
import os
import sys

import bpy
import mathutils

argv = sys.argv[sys.argv.index("--") + 1:]
GLB, FBX = os.path.abspath(argv[0]), os.path.abspath(argv[1])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
A = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]

# purge les meshes débris SANS matériau (ex : "Icosphere" 42 verts résiduel
# du rig UniRig) — sinon exportés invisibles dans le modèle Roblox.
for m in list(meshes):
    if not m.material_slots:
        print(f"[fbx] purge mesh sans matériau : {m.name} ({len(m.data.vertices)} verts)", flush=True)
        bpy.data.objects.remove(m, do_unlink=True)
        meshes.remove(m)

# l'embed FBX (path_mode=COPY) échoue SILENCIEUSEMENT si l'image est packée
# sans fichier résolvable sur disque (cas d'une image créée en session puis
# packée dans le GLB) -> écrire chaque texture à côté du FBX et pointer
# filepath dessus AVANT l'export.
for img in bpy.data.images:
    if img.users == 0 or img.size[0] == 0:
        continue
    tex_path = os.path.join(os.path.dirname(FBX),
                            os.path.splitext(os.path.basename(FBX))[0] + f"_{img.name}.png")
    img.filepath_raw = tex_path
    img.file_format = "PNG"
    img.save()
    img.source = "FILE"
    img.filepath = tex_path
    print(f"[fbx] texture écrite pour embed : {tex_path}", flush=True)

# compte les triangles (limite Roblox ~10-21k / mesh)
tris = 0
for m in meshes:
    me = m.data
    tris += sum(max(len(p.vertices) - 2, 0) for p in me.polygons)
print(f"[fbx] mesh tris={tris}  bones={len(A.data.bones)}", flush=True)

# décimation optionnelle vers la limite Roblox (MeshPart : 20 000 tris)
# NB : le mesh source (Hunyuan) est une SOUPE de triangles (0 sommet partagé) ->
# Decimate seul supprime des faces mais laisse ~2M sommets orphelins derrière
# (le modèle apparaît alors en "poussière de points", presque transparent).
# Il faut SOUDER (merge by distance) avant, et PURGER les sommets orphelins après.
# PROTECTION VISAGE : une décimation uniforme rabote la tête (petite surface,
# faible poids dans l'erreur géométrique globale) autant que le corps (gros
# volumes) -> yeux/bouche illisibles. On pondère par groupe de vertices :
# poids 1 = protégé (près de la tête), poids 0 = décimé librement (dégradé
# radial, pas de coupure nette -> pas de couture visible).
target = int(os.environ.get("DECIMATE_TARGET", "0"))
if target and tris > target:
    for m in meshes:
        bpy.context.view_layer.objects.active = m
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.remove_doubles(threshold=0.0001)
        bpy.ops.object.mode_set(mode="OBJECT")
        cur = sum(max(len(p.vertices) - 2, 0) for p in m.data.polygons)
        if cur <= 1:
            continue

        # PROTECTION VISAGE v2 (2026-07-01) : la v1 (rayon géométrique dur
        # centré sur l'os le plus haut) a transformé la tête en CÔNE (île
        # dense entourée d'une zone brutalement rabotée). Fix : réutiliser
        # les POIDS DE SKIN RÉELS de l'os de la tête (déjà calculés par
        # UniRig, dégradé naturel et doux autour du cou -> pas de couture).
        # HEAD_BONE=nom_os (env), FACE_PROTECT=0 pour désactiver.
        mid = cur
        head_bone = os.environ.get("HEAD_BONE", "")
        if os.environ.get("FACE_PROTECT", "1") == "1" and head_bone and head_bone in m.vertex_groups:
            src_vg = m.vertex_groups[head_bone]
            vg = m.vertex_groups.new(name="face_protect")
            for v in m.data.vertices:
                for g in v.groups:
                    if g.group == src_vg.index and g.weight > 0.001:
                        vg.add([v.index], g.weight, "REPLACE")
                        break

            # PASSE 1 (pondérée) : décime vers ~2x la cible finale, la tête
            # résiste au collapse (poids skin) -> elle garde une densité
            # disproportionnée, sans couture (dégradé = dégradé de skinning).
            mod = m.modifiers.new("dec_face", "DECIMATE")
            mod.vertex_group = vg.name
            mod.vertex_group_factor = 1.0
            # convention Blender : poids HAUT = PLUS décimé (effet du modif.
            # appliqué plus fort), donc pour PROTÉGER la tête (poids haut sur
            # bone_5) il faut INVERSER -> poids haut = MOINS décimé.
            mod.invert_vertex_group = True
            mod.ratio = min(1.0, (target * 2) / max(cur, 1))
            bpy.ops.object.modifier_apply(modifier=mod.name)
            mid = sum(max(len(p.vertices) - 2, 0) for p in m.data.polygons)
            print(f"[fbx]   passe1 (tête protégée via skin {head_bone}) -> tris={mid}", flush=True)

        # PASSE 2 (uniforme) : rabote jusqu'à la cible EXACTE. Le visage, plus
        # dense après la passe 1, reste relativement mieux préservé qu'avec
        # une décimation uniforme directe depuis le mesh brut.
        if mid > target:
            mod2 = m.modifiers.new("dec_final", "DECIMATE")
            mod2.ratio = min(1.0, target / max(mid, 1))
            bpy.ops.object.modifier_apply(modifier=mod2.name)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.mesh.select_loose()
        bpy.ops.mesh.delete(type="VERT")
        bpy.ops.object.mode_set(mode="OBJECT")
    tris2 = sum(sum(max(len(p.vertices) - 2, 0) for p in m.data.polygons) for m in meshes)
    verts2 = sum(len(m.data.vertices) for m in meshes)
    print(f"[fbx] décimé (visage protégé) -> tris={tris2} verts={verts2}", flush=True)

# actions présentes (clips)
acts = [a.name for a in bpy.data.actions]
print(f"[fbx] actions: {acts}", flush=True)

bpy.ops.object.select_all(action="DESELECT")
A.select_set(True)
for m in meshes:
    m.select_set(True)
bpy.context.view_layer.objects.active = A


def export(path):
    bpy.ops.export_scene.fbx(
        filepath=path, use_selection=True,
        object_types={"ARMATURE", "MESH"},
        add_leaf_bones=False, use_armature_deform_only=True,
        bake_anim=True, bake_anim_use_all_actions=False,
        bake_anim_use_nla_strips=True, bake_anim_simplify_factor=0.0,
        path_mode="COPY", embed_textures=True,
        mesh_smooth_type="FACE",
        axis_forward="-Z", axis_up="Y",
        primary_bone_axis="Y", secondary_bone_axis="X",
        global_scale=1.0, apply_unit_scale=True, bake_space_transform=True)


export(FBX)
print(f"[fbx] -> {FBX}  ({os.path.getsize(FBX)} octets)", flush=True)
