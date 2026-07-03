"""Diagnostic : identifie l'os "tête" d'un rig UniRig (noms génériques bone_N).
Pour chaque vertex group, centroïde pondéré par les poids de skin -> l'os dont
les sommets influencés sont les plus HAUTS (z monde) et au-dessus des épaules
est la tête. Affiche le top 8 (nom, z moyen, nb verts, étendue).

Usage : blender -b --python diag_head_bone.py -- <in.glb>
"""
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
IN = argv[0]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=IN)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
m = max(meshes, key=lambda o: len(o.data.polygons))

stats = []
for vg in m.vertex_groups:
    wsum = 0.0
    zsum = 0.0
    xsum = 0.0
    n = 0
    zmin, zmax = 1e9, -1e9
    for v in m.data.vertices:
        for g in v.groups:
            if g.group == vg.index and g.weight > 0.3:
                p = m.matrix_world @ v.co
                wsum += g.weight
                zsum += p.z * g.weight
                xsum += p.x * g.weight
                n += 1
                zmin, zmax = min(zmin, p.z), max(zmax, p.z)
                break
    if n > 50:
        stats.append((zsum / wsum, vg.name, n, zmin, zmax, xsum / wsum))

stats.sort(reverse=True)
print("[headbone] top os par hauteur moyenne pondérée :", flush=True)
for zmean, name, n, zmin, zmax, xmean in stats[:8]:
    print(f"[headbone]  {name:10s} zmean={zmean:.3f} verts={n:6d} z=[{zmin:.3f},{zmax:.3f}] x={xmean:+.3f}", flush=True)

# CHOIX AUTO : la tête = os HAUT, VOLUMINEUX (≥2500 verts : les calottes de
# 1300 verts n'ont pas de faces frontales) et CENTRÉ latéralement (les épaules
# d'un voûté sont aussi hautes que la tête mais excentrées -> pénalité 2|x|).
cands = [s for s in stats if s[2] >= 2500] or stats
pick = max(cands, key=lambda s: s[0] - 2.0 * abs(s[5]))
print(f"[headbone] CHOIX AUTO = {pick[1]} (zmean={pick[0]:.3f}, {pick[2]} verts, x={pick[5]:+.3f})", flush=True)
