"""Décime un GLB vers un compte de faces cible, via Blender (fiable, validé).
souder (merge by distance) -> Decimate -> purge sommets orphelins -> export.
(La fonction trimesh.simplify_quadric_decimation casse en géométrie dégénérée
 -type boîte- sur les mesh Hunyuan à ratio extrême ; Blender est fiable ici.)

Usage : blender -b --python bl_decimate_glb.py -- <in.glb> <out.glb> <target_tris>
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
IN, OUT, TARGET = os.path.abspath(argv[0]), os.path.abspath(argv[1]), int(argv[2])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=IN)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]

tris = sum(max(len(p.vertices) - 2, 0) for m in meshes for p in m.data.polygons)
print(f"[decimate] avant: tris={tris}", flush=True)

for m in meshes:
    bpy.context.view_layer.objects.active = m
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.0001)
    bpy.ops.object.mode_set(mode="OBJECT")
    cur = sum(max(len(p.vertices) - 2, 0) for p in m.data.polygons)
    if cur <= 1:
        continue
    mod = m.modifiers.new("dec", "DECIMATE")
    mod.ratio = min(1.0, TARGET / max(cur, 1))
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.mesh.select_loose()
    bpy.ops.mesh.delete(type="VERT")
    bpy.ops.object.mode_set(mode="OBJECT")

tris2 = sum(max(len(p.vertices) - 2, 0) for m in meshes for p in m.data.polygons)
verts2 = sum(len(m.data.vertices) for m in meshes)
print(f"[decimate] apres: tris={tris2} verts={verts2}", flush=True)

bpy.ops.object.select_all(action="DESELECT")
for m in meshes:
    m.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True)
print(f"[decimate] -> {OUT}", flush=True)
