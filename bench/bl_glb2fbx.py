"""Convertit un GLB (avec couleurs par sommet) en FBX pour upload Roblox.
Aucune retouche géométrique — juste le format.

Usage : blender -b --python bench/bl_glb2fbx.py -- <in.glb> <out.fbx>
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
IN, OUT = os.path.abspath(argv[0]), os.path.abspath(argv[1])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=IN)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
assert meshes, "aucun mesh importé"
for m in meshes:
    print(f"[glb2fbx] {m.name}: {len(m.data.polygons)} faces, "
          f"couleurs={[a.name for a in m.data.color_attributes]}", flush=True)

bpy.ops.object.select_all(action="SELECT")
# l'embed FBX échoue SILENCIEUSEMENT sur les images packées sans fichier
# résolvable sur disque (leçon bl_export_fbx) -> écrire chaque texture à côté
# du FBX et pointer filepath dessus AVANT l'export.
for img in bpy.data.images:
    if img.users == 0 or img.size[0] == 0:
        continue
    tex_path = os.path.join(os.path.dirname(OUT),
                            os.path.splitext(os.path.basename(OUT))[0] + f"_{img.name}.png")
    img.filepath_raw = tex_path
    img.file_format = "PNG"
    img.save()
    print(f"[glb2fbx] texture écrite pour embed : {tex_path}", flush=True)

# LINEAR : les octets bruts Roblox arrivent du glTF interprétés comme
# linéaires ; SRGB les reconvertirait (double conversion = couleurs délavées
# au réimport Roblox, vérifié 2026-07-02).
bpy.ops.export_scene.fbx(filepath=OUT, use_selection=True,
                         colors_type="LINEAR", path_mode="COPY", embed_textures=True)
print(f"[glb2fbx] -> {OUT}", flush=True)
