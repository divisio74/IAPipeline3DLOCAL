"""Vérifie qu'un FBX contient bien mesh+texture+squelette : réimporte et rend en TEXTURE.
Usage : blender -b --python diag_fbx_texture.py -- <in.fbx> <out.png>
"""
import os
import sys

import bpy
import mathutils

argv = sys.argv[sys.argv.index("--") + 1:]
FBX, OUT = os.path.abspath(argv[0]), os.path.abspath(argv[1])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=FBX)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
A = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)

tris = sum(max(len(p.vertices) - 2, 0) for m in meshes for p in m.data.polygons)
verts = sum(len(m.data.vertices) for m in meshes)
mats = set()
imgs = []
for m in meshes:
    for slot in m.material_slots:
        if slot.material:
            mats.add(slot.material.name)
            if slot.material.use_nodes:
                for n in slot.material.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image:
                        imgs.append((n.image.name, n.image.size[:], n.image.filepath))
print(f"[diag] tris={tris} verts={verts} bones={len(A.data.bones) if A else 0} "
      f"materiaux={list(mats)} textures={imgs}", flush=True)

sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.color_type = "TEXTURE"
sc.world = bpy.data.worlds.new("W"); sc.world.color = (0.08, 0.08, 0.1)
sc.render.resolution_x = sc.render.resolution_y = 500
pts = [m.matrix_world @ v.co for m in meshes for v in m.data.vertices]
mn = mathutils.Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = mathutils.Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr = (mn + mx) / 2; Hh = max((mx - mn).length, 1e-3)
cam_d = bpy.data.cameras.new("C"); cam_d.type = "ORTHO"; cam_d.ortho_scale = Hh * 1.3
cam = bpy.data.objects.new("C", cam_d); sc.collection.objects.link(cam); sc.camera = cam
cam.location = ctr + mathutils.Vector((Hh * 1.5, -Hh * 1.5, Hh * 0.8))
cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
lt = bpy.data.lights.new("S", type="SUN"); lt.energy = 3.0
lo = bpy.data.objects.new("S", lt); lo.rotation_euler = (0.9, 0, 0.4)
sc.collection.objects.link(lo)
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print(f"[diag] render -> {OUT}", flush=True)
