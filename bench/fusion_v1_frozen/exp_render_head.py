"""EXPÉRIENCE FUSION (isolée — ne touche pas la pipeline) : rend une tête de
brainrot (GLB à couleurs par sommet) en PNG RGBA pour la composer dans l'image
concept AVANT la génération 3D.

Usage : blender -b --python bench/exp_render_head.py -- <head.glb> <out.png> [yaw_deg] [pitch_deg]
"""
import math
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
IN, OUT = os.path.abspath(argv[0]), os.path.abspath(argv[1])
YAW = math.radians(float(argv[2]) if len(argv) > 2 else 25.0)
PITCH = math.radians(float(argv[3]) if len(argv) > 3 else 12.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=IN)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
m = meshes[0]

# matériau : couleurs par sommet -> Principled ; sinon (mesh texturé UV,
# ex. tête requin Tralalero) on garde le matériau importé du glTF tel quel.
if m.data.color_attributes:
    mat = bpy.data.materials.new("vcol")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    attr = mat.node_tree.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = m.data.color_attributes[0].name
    # les octets bruts Roblox sont du sRGB affichage mais Blender les traite en
    # linéaire -> gamma 2.2 pour retrouver les couleurs réelles au rendu
    gamma = mat.node_tree.nodes.new("ShaderNodeGamma")
    gamma.inputs["Gamma"].default_value = 2.2
    mat.node_tree.links.new(attr.outputs["Color"], gamma.inputs["Color"])
    mat.node_tree.links.new(gamma.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    m.data.materials.clear()
    m.data.materials.append(mat)
else:
    # mesh texturé UV : reconstruire un matériau mat (l'import glTF de trimesh
    # sort parfois un PBR trop spéculaire / mal câblé)
    img = next((i for i in bpy.data.images if i.size[0] > 0), None)
    mat = bpy.data.materials.new("tex")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Metallic"].default_value = 0.0
    if img is not None:
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = img
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        print(f"[render] matériau reconstruit avec texture {img.name} {tuple(img.size)}", flush=True)
    m.data.materials.clear()
    m.data.materials.append(mat)

# cadre : bbox du mesh
import mathutils
bb = [m.matrix_world @ mathutils.Vector(c) for c in m.bound_box]
center = sum(bb, mathutils.Vector()) / 8
radius = max((v - center).length for v in bb)

# caméra en 3/4 avant : le museau est vers -Y monde (glTF -Z -> Blender -Y... vérifié par itération)
dist = radius * 2.6
cam_dir = mathutils.Vector((math.sin(YAW), -math.cos(YAW), math.tan(PITCH))).normalized()
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
cam.location = center + cam_dir * dist
bpy.context.scene.collection.objects.link(cam)
look = (center - cam.location).normalized()
cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
bpy.context.scene.camera = cam

sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 3.0
sun.rotation_euler = (math.radians(50), math.radians(-20), math.radians(30))
bpy.context.scene.collection.objects.link(sun)
world = bpy.data.worlds.new("W")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.8, 0.8, 0.8, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
bpy.context.scene.world = world

sc = bpy.context.scene
try:
    sc.render.engine = "BLENDER_EEVEE_NEXT"
except Exception:
    sc.render.engine = "BLENDER_EEVEE"
sc.render.film_transparent = True
sc.render.resolution_x = 640
sc.render.resolution_y = 640
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print(f"[render] -> {OUT}", flush=True)
