"""MODE TÊTE-BRAINROT (toggle pipeline) : retire la TÊTE du monstre généré
(faces dont tous les sommets pèsent >0.3 sur l'os tête) pour laisser la place
à une tête de brainrot greffée côté Roblox Studio. Remplace l'étape de
projection de visage quand le mode est actif.

Usage : blender -b --python bl_remove_head.py -- <in.glb> <head_bone> <out.glb> [keep_frac]
keep_frac (défaut 0.35) : fraction basse de la zone tête CONSERVÉE comme
moignon de cou — le trou est ainsi bien plus petit que la tête greffée qui le
recouvre (verdict user 2026-07-02 : trou pleine-tête = trop gros). 0 = ancien
comportement (tout retirer).
Sortie : GLB rigger sans tête + impression de la position du cou (pour la greffe).
"""
import os
import sys

import bpy
import mathutils

argv = sys.argv[sys.argv.index("--") + 1:]
IN, HEAD_BONE, OUT = os.path.abspath(argv[0]), argv[1], os.path.abspath(argv[2])
KEEP_FRAC = float(argv[3]) if len(argv) > 3 else 0.35

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=IN)
A = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
m = max(meshes, key=lambda o: len(o.data.polygons))

vg = m.vertex_groups.get(HEAD_BONE)
assert vg is not None, f"pas de groupe {HEAD_BONE}"
head_verts = set()
for v in m.data.vertices:
    for g in v.groups:
        if g.group == vg.index and g.weight > 0.3:
            head_verts.add(v.index)

head_faces_all = {p.index for p in m.data.polygons
                  if all(vi in head_verts for vi in p.vertices)}
# position du cou (bord bas de la tête) : utile pour placer la greffe
neck_z = min((m.matrix_world @ m.data.vertices[vi].co).z
             for p in m.data.polygons if p.index in head_faces_all for vi in p.vertices)
head_top_z = max((m.matrix_world @ m.data.vertices[vi].co).z
                 for p in m.data.polygons if p.index in head_faces_all for vi in p.vertices)
top_z = max((m.matrix_world @ v.co).z for v in m.data.vertices)
# moignon : on ne supprime que les faces AU-DESSUS du plan de coupe
z_cut = neck_z + KEEP_FRAC * (head_top_z - neck_z)
head_faces = {p.index for p in m.data.polygons if p.index in head_faces_all
              and (m.matrix_world @ p.center).z > z_cut}
print(f"[behead] tête : {len(head_faces_all)} faces, {len(head_faces)} retirées "
      f"(moignon {KEEP_FRAC:.0%}) ; cou z={neck_z:.3f} coupe z={z_cut:.3f} "
      f"haut tête z={head_top_z:.3f} sommet z={top_z:.3f}", flush=True)

bpy.context.view_layer.objects.active = m
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="DESELECT")
bpy.ops.object.mode_set(mode="OBJECT")
for p in m.data.polygons:
    p.select = p.index in head_faces
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.delete(type="FACE")
bpy.ops.mesh.select_all(action="DESELECT")
bpy.ops.mesh.select_loose()
bpy.ops.mesh.delete(type="VERT")
bpy.ops.object.mode_set(mode="OBJECT")
print(f"[behead] tête retirée -> {len(m.data.polygons)} faces restantes", flush=True)

bpy.ops.object.select_all(action="DESELECT")
if A:
    A.select_set(True)
for mm in meshes:
    mm.select_set(True)
bpy.context.view_layer.objects.active = A if A else m
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True)
print(f"[behead] -> {OUT}", flush=True)
