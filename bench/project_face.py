"""Colle une image de visage par PROJECTION CAMÉRA sur la tête du mesh (comme
une décalcomanie), cuite dans la texture diffuse EXISTANTE (reste un simple
diffuse -> compatible Roblox, pas de matériau complexe).

v2 (2026-07-02), suite au verdict user sur la v1 :
- L'atlas peint est PLEIN (unwrap auto : aucun coin libre ; le "coin réservé"
  écrasait les UV des jambes -> bouche sur la jambe). FIX : on AGRANDIT la
  toile vers le haut (bande neuve garantie vide), tous les UV existants sont
  remappés (v' = v*H/NEWH), le visage est baké dans la bande neuve.
- Le visage ne couvrait que les faces AVANT -> couture visible à mi-crâne.
  FIX : les faces de tête NON-avant sont repeintes avec la couleur de fond de
  l'image visage (sidecar .fill.txt de prep_face_src.py), en dégradé pondéré
  par le poids de skin -> la transition se fait au COU, plus sur le crâne.
  Couvre aussi la tache sombre au sommet (résidu du peintre multivues).

1) isole les faces de la tête (poids de skin de l'os HEAD_BONE) ;
2) axe "avant" = normale moyenne pondérée des faces de tête (ou env FWD) ;
3) cadre ortho sur les faces AVANT seulement (percentiles robustes) ;
4) bake EMIT sur objets dupliqués ISOLÉS (front: image projetée ; reste tête:
   mix(base, fill) piloté par le poids de skin), fusion numpy dans l'atlas.

Usage : blender -b --python project_face.py -- <in.glb> <head_bone> <face_image.png> <out.glb> [preview.png]
Env : FRONT_THRESH (0.15), FACE_SHRINK (1.0), FACE_V_OFFSET (0), FWD ("x,y"),
      SMOOTH_ITERS (0), FILL_RGB ("r,g,b" 0-255, sinon sidecar/coin image),
      NECK_W0/NECK_W1 (rampe de fondu sur poids skin, défaut 0.35/0.65),
      STRIP_FRAC (hauteur bande visage en fraction de la largeur, défaut 0.30)
"""
import os
import sys

import bpy
import mathutils
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
IN, HEAD_BONE, FACE_IMG, OUT = argv[:4]
IN, FACE_IMG, OUT = map(os.path.abspath, [IN, FACE_IMG, OUT])
PREVIEW = os.path.abspath(argv[4]) if len(argv) > 4 else None

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=IN)
A = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
m = max(meshes, key=lambda o: len(o.data.polygons))
if A:
    bpy.context.view_layer.objects.active = A
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.select_all(action="SELECT")
    bpy.ops.pose.transforms_clear()
    bpy.ops.object.mode_set(mode="OBJECT")

# ---------- 1) faces de la tête (poids de skin) ----------
vg = m.vertex_groups.get(HEAD_BONE)
assert vg is not None, f"pas de groupe {HEAD_BONE}"
head_w = {}
for v in m.data.vertices:
    for g in v.groups:
        if g.group == vg.index:
            head_w[v.index] = g.weight
            break
head_verts = {vi for vi, w in head_w.items() if w > 0.3}
head_faces = [p for p in m.data.polygons if all(vi in head_verts for vi in p.vertices)]
print(f"[proj] tête : {len(head_verts)} verts, {len(head_faces)} faces", flush=True)

# ---------- 2) axe "avant" — calculé AVANT tout lissage (normales fiables) et
# FIGÉ. Forçable via env FWD="x,y". ----------
if os.environ.get("FWD"):
    comps = [float(t) for t in os.environ["FWD"].split(",")]
    fwd = mathutils.Vector((comps[0], comps[1], comps[2] if len(comps) > 2 else 0)).normalized()
else:
    # normale moyenne 3D COMPLÈTE (plus de projection à l'horizontale : une
    # tête PENCHÉE — créature voûtée — a son "avant" incliné vers le sol ;
    # l'axe horizontal forcé projetait le visage sous le menton).
    fwd = mathutils.Vector((0, 0, 0))
    for p in head_faces:
        n = (m.matrix_world.to_3x3() @ p.normal)
        fwd += n * p.area
    fwd = fwd.normalized()
    # garde-fou convention des vues (front = -Y) : jamais vers le dos
    if fwd.y > 0:
        fwd = mathutils.Vector((-fwd.x, -fwd.y, fwd.z)).normalized()
    # plafond d'inclinaison ±35° : sur un dos voûté massif la normale moyenne
    # bascule vers le ciel (stalker : 54° -> visage lisible seulement d'en
    # haut). Une tête reste lisible en jeu sous ~35° (écorché : 32° = parfait).
    import math
    max_tilt = math.radians(float(os.environ.get("MAX_TILT_DEG", "35")))
    elev = math.asin(max(-1.0, min(1.0, fwd.z)))
    if abs(elev) > max_tilt:
        h = mathutils.Vector((fwd.x, fwd.y, 0)).normalized()
        s = math.copysign(1.0, elev)
        fwd = (h * math.cos(max_tilt) + mathutils.Vector((0, 0, s * math.sin(max_tilt)))).normalized()
print(f"[proj] avant (figé) = {tuple(round(c, 3) for c in fwd)}", flush=True)

# ---------- 1b) LISSAGE LAPLACIEN MANUEL optionnel (SMOOTH_ITERS, défaut 0 :
# la tête est désormais lisse dès la génération SDXL). Taubin λ/μ, ne change
# pas la topologie. ----------
smooth_iters = int(os.environ.get("SMOOTH_ITERS", "0"))
if smooth_iters > 0:
    from collections import defaultdict
    nbrs = defaultdict(set)
    for e in m.data.edges:
        a, b = e.vertices
        nbrs[a].add(b); nbrs[b].add(a)
    coords = np.array([list(v.co) for v in m.data.vertices], dtype=np.float64)
    hv = [vi for vi in head_verts if nbrs[vi]]
    nbr_list = {vi: list(nbrs[vi]) for vi in hv}
    lam, mu = 0.33, -0.34
    for it in range(smooth_iters):
        f = lam if it % 2 == 0 else mu
        newc = coords.copy()
        for vi in hv:
            newc[vi] = coords[vi] + f * (coords[nbr_list[vi]].mean(axis=0) - coords[vi])
        coords = newc
    for vi in hv:
        m.data.vertices[vi].co = mathutils.Vector(coords[vi])
    m.data.update()
    print(f"[proj] tête lissée ({smooth_iters} itérations Taubin)", flush=True)

# ---------- 2b) faces AVANT (normale POST-lissage vers `fwd` figé) ----------
front_thresh = float(os.environ.get("FRONT_THRESH", "0.15"))


def face_normal_world(p):
    # calcul MANUEL (le cache p.normal est obsolète après lissage direct des co)
    vs = [m.matrix_world @ m.data.vertices[vi].co for vi in p.vertices[:3]]
    n = (vs[1] - vs[0]).cross(vs[2] - vs[0])
    return n.normalized() if n.length > 1e-9 else mathutils.Vector((0, 0, 0))


front_faces = [p for p in head_faces if face_normal_world(p).dot(fwd) > front_thresh]
front_face_idx = {p.index for p in front_faces}
rest_face_idx = {p.index for p in head_faces} - front_face_idx
print(f"[proj] faces avant (image) : {len(front_faces)} / {len(head_faces)} "
      f"(reste tête = fill : {len(rest_face_idx)})", flush=True)

# (le dégradé péri-visage est construit plus bas, sur la zone PEINTE élargie)

# ---------- 3) cadre de projection sur les FACES AVANT uniquement,
# bornes par PERCENTILES (insensible aux pics) ----------
# repère de projection orthogonal à fwd (fwd peut être incliné : tête penchée)
right = fwd.cross(mathutils.Vector((0, 0, 1))).normalized()
up = right.cross(fwd).normalized()
front_verts = {vi for p in front_faces for vi in p.vertices}
fpos = [m.matrix_world @ m.data.vertices[vi].co for vi in front_verts]
head_center = sum(fpos, mathutils.Vector((0, 0, 0))) / len(fpos)
xs = sorted((p - head_center).dot(right) for p in fpos)
ys = sorted((p - head_center).dot(up) for p in fpos)


def pctl(a, q):
    return a[min(len(a) - 1, max(0, int(q * (len(a) - 1))))]


# CENTRAGE GÉOMÉTRIQUE (verdict user : visage légèrement décentré) : le centre
# du cadre = MILIEU des étendues percentiles, pas la moyenne des sommets (elle
# est biaisée du côté le plus dense du maillage -> symétrie cassée).
cx = (pctl(xs, 0.02) + pctl(xs, 0.98)) / 2
cy = (pctl(ys, 0.02) + pctl(ys, 0.98)) / 2
xs = [x - cx for x in xs]
ys = [y - cy for y in ys]
half_w = max(abs(pctl(xs, 0.02)), abs(pctl(xs, 0.98))) * 1.1
half_h = max(abs(pctl(ys, 0.02)), abs(pctl(ys, 0.98))) * 1.1
# CADRAGE AUTO (pipeline 100% automatique) : zoom + décalage vertical déduits
# du sidecar .frame.txt écrit par prep_face_src (mesure du visage dans son
# image). Les env FACE_SHRINK / FACE_V_OFFSET restent des OVERRIDES de debug.
auto_shrink, auto_voff = 1.0, 0.0
if os.path.exists(FACE_IMG + ".frame.txt"):
    with open(FACE_IMG + ".frame.txt") as f:
        auto_shrink, auto_voff = (float(t) for t in f.read().split(","))
    print(f"[proj] cadrage auto (sidecar) : shrink={auto_shrink:.3f} v_offset={auto_voff:+.3f}", flush=True)
face_shrink = float(os.environ["FACE_SHRINK"]) if os.environ.get("FACE_SHRINK") else auto_shrink
half = max(half_w, half_h) / face_shrink
cam_ctr = head_center + right * cx + up * cy
dist = 2.0
print(f"[proj] cadre visage half={half:.4f} centre={tuple(round(c,3) for c in cam_ctr)}", flush=True)

# ---------- 3a-bis) zone PEINTE élargie (verdict user v11 : texture plus
# présente sur les CÔTÉS jusqu'aux oreilles et sur le DESSUS ; le bas ne
# bouge pas). Le CADRE reste calculé sur dot>FRONT_THRESH (les traits ne
# bougent pas) mais on PEINT jusqu'à dot>PAINT_THRESH (défaut 0.10), avec un
# plancher z_bottom = bas de la zone-cadre (séparation basse inchangée).
paint_thresh = float(os.environ.get("PAINT_THRESH", "0.10"))
zs_front = sorted((m.matrix_world @ m.data.vertices[vi].co).z for vi in front_verts)
z_bottom = pctl(zs_front, 0.01)
z_margin = (pctl(zs_front, 0.99) - z_bottom) * 0.08 + 1e-9
paint_faces = []
for p in head_faces:
    if face_normal_world(p).dot(fwd) <= paint_thresh:
        continue
    zc = sum((m.matrix_world @ m.data.vertices[vi].co).z for vi in p.vertices) / len(p.vertices)
    if zc < z_bottom:
        continue
    paint_faces.append(p)
paint_face_idx = {p.index for p in paint_faces}
print(f"[proj] zone peinte élargie : {len(paint_faces)} faces (cadre {len(front_faces)}), "
      f"z_bottom={z_bottom:.3f}", flush=True)

# DÉGRADÉ PÉRI-VISAGE : par sommet de la zone peinte, frontalité moyenne des
# faces peintes adjacentes, rampée PAINT_THRESH -> FACE_FADE_TOP (0.50 : le
# plein régime de l'image dure plus longtemps qu'en v7-v11). En plus, fondu
# vertical près du plancher (pas de ligne dure au bas). Yeux/nez/bouche
# (quasi frontaux) intacts.
fade_top = float(os.environ.get("FACE_FADE_TOP", "0.50"))
vsum = {}
vcnt = {}
for p in paint_faces:
    d = face_normal_world(p).dot(fwd)
    for vi in p.vertices:
        vsum[vi] = vsum.get(vi, 0.0) + d
        vcnt[vi] = vcnt.get(vi, 0) + 1
fade_attr = m.data.color_attributes.new(name="face_fade", type="FLOAT_COLOR", domain="POINT")
for v in m.data.vertices:
    if v.index in vsum:
        d = vsum[v.index] / vcnt[v.index]
        fac = min(1.0, max(0.0, (d - paint_thresh) / max(fade_top - paint_thresh, 1e-6)))
        zv = (m.matrix_world @ v.co).z
        fac = min(fac, min(1.0, max(0.0, (zv - z_bottom) / z_margin)))
    else:
        fac = 0.0
    fade_attr.data[v.index].color = (fac, fac, fac, 1.0)

# UV de projection (repère caméra ortho) sur les faces avant
v_offset = float(os.environ["FACE_V_OFFSET"]) if os.environ.get("FACE_V_OFFSET") else auto_voff
proj_uv = m.data.uv_layers.new(name="proj_uv")
uv_data = proj_uv.data
for p in m.data.polygons:
    if p.index not in paint_face_idx:
        continue
    for li in p.loop_indices:
        vi = m.data.loops[li].vertex_index
        wp = m.matrix_world @ m.data.vertices[vi].co
        rel = wp - cam_ctr
        # les faces latérales (hors cadre) sortent de [0,1] -> l'image est
        # échantillonnée en mode EXTEND (bord répété)
        u = 0.5 + rel.dot(right) / (2 * half)
        v = 0.5 + rel.dot(up) / (2 * half) + v_offset
        uv_data[li].uv = (u, v)

# ---------- 3b) AGRANDISSEMENT DE LA TOILE (v2). L'atlas d'origine est PLEIN
# (l'ancien "coin réservé" écrasait les UV des jambes -> bouche sur la jambe,
# vérifié : 4621 faces corps dans le coin). On crée une toile W x (H+S) :
# contenu d'origine en bas (UV remappés v*H/NEWH), bande NEUVE en haut pour
# le visage -> collision impossible par construction. ----------
main_uv = m.data.uv_layers["UVMap"] if "UVMap" in m.data.uv_layers else m.data.uv_layers[0]
base_mat = m.data.materials[0]
base_nt = base_mat.node_tree
base_img_node = next(n for n in base_nt.nodes if n.type == "TEX_IMAGE")
base_img = base_img_node.image
W, H = base_img.size[:]
S = int(float(os.environ.get("STRIP_FRAC", "0.30")) * W)
NEWH = H + S
print(f"[proj] toile {W}x{H} -> {W}x{NEWH} (bande visage {S}px)", flush=True)

# couleur de fond de l'image visage (sRGB 0-255) : env FILL_RGB > sidecar
# .fill.txt (écrit par prep_face_src.py) > pixel (0,0) de l'image visage.
face_pil_img = bpy.data.images.load(FACE_IMG)
if os.environ.get("FILL_RGB"):
    fill_srgb = np.array([float(c) for c in os.environ["FILL_RGB"].split(",")]) / 255.0
elif os.path.exists(FACE_IMG + ".fill.txt"):
    with open(FACE_IMG + ".fill.txt") as f:
        fill_srgb = np.array([float(c) for c in f.read().split(",")]) / 255.0
else:
    fw, fh = face_pil_img.size[:]
    fill_srgb = np.array(face_pil_img.pixels[0:3])
print(f"[proj] couleur fill (sRGB) = {tuple(round(float(c), 3) for c in fill_srgb)}", flush=True)


def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


fill_lin = srgb_to_linear(fill_srgb)

# nouvelle toile : bas = atlas d'origine, bande haute = couleur fill (les
# texels hors îlots restent neutres -> pas de bord noir au mip/downscale)
base_arr = np.empty(W * H * 4, dtype=np.float32)
base_img.pixels.foreach_get(base_arr)
canvas = np.empty((NEWH, W, 4), dtype=np.float32)
canvas[:H] = base_arr.reshape(H, W, 4)      # rangée 0 = bas de l'image (v=0)
canvas[H:] = list(fill_srgb) + [1.0]
expanded = bpy.data.images.new("atlas_expanded", W, NEWH, alpha=True)
expanded.pixels.foreach_set(canvas.reshape(-1))
base_img_node.image = expanded              # le matériau du corps pointe sur la toile agrandie

# remap de TOUS les UV existants vers la partie basse
vscale = H / NEWH
for li in range(len(main_uv.data)):
    u, v = main_uv.data[li].uv
    main_uv.data[li].uv = (u, v * vscale)

# copie des UV d'origine (post-remap) AVANT la réécriture des faces avant :
# le dégradé (verdict user v7 : la texture du CORPS doit remonter, pas une
# couleur plaquée) échantillonne la texture d'origine de la tête via ce calque.
orig_uv = m.data.uv_layers.new(name="orig_uv")
# refs rafraîchies (l'ajout d'un calque peut invalider les pointeurs)
main_uv = m.data.uv_layers["UVMap"] if "UVMap" in m.data.uv_layers else m.data.uv_layers[0]
orig_uv = m.data.uv_layers["orig_uv"]
uv_data = m.data.uv_layers["proj_uv"].data
for li in range(len(main_uv.data)):
    orig_uv.data[li].uv = main_uv.data[li].uv

# faces peintes -> carré visage dans la bande neuve (u: 0..S/W, v: H/NEWH..1).
# UV CLAMPÉS dans le carré : les faces latérales hors cadre s'écraseraient
# sinon hors de la bande (wrap -> texels du corps).
CU, CV, CUS, CVS = 0.0, H / NEWH, S / W, S / NEWH
for p in m.data.polygons:
    if p.index not in paint_face_idx:
        continue
    for li in p.loop_indices:
        u, v = uv_data[li].uv
        u = min(1.0, max(0.0, u))
        v = min(1.0, max(0.0, v))
        main_uv.data[li].uv = (CU + u * CUS, CV + v * CVS)

# ---------- 3c) CORRÉLATION COULEUR visage <-> corps (verdict user v7) : la
# distribution de couleur de l'image visage est recalée sur celle des texels
# RÉELS de la tête (échantillonnés via orig_uv, hors zone image = ceux avec
# lesquels le dégradé se raccorde). Transfert moyenne/écart-type par canal
# (Reinhard simplifié) sur la bande de luminance 5-95 %. FACE_MATCH (env,
# 0..1) dose la force ; 0 = désactivé. ----------
match_strength = float(os.environ.get("FACE_MATCH", "0.85"))
if match_strength > 0:
    lum_w = np.array([0.299, 0.587, 0.114], dtype=np.float32)
    # cible = texels du CORPS (verdict user : le visage doit être contrasté
    # avec les couleurs du corps). L'ancienne cible (reste de la tête) est
    # PÂLE/FLOUE par recette (tête gommée avant les vues) -> délavait le
    # visage. Sous-échantillonné 1 face sur 4.
    samp = []
    head_face_idx_all = {p.index for p in head_faces}
    for i, p in enumerate(m.data.polygons):
        if p.index in paint_face_idx or p.index in head_face_idx_all or i % 4:
            continue
        for li in p.loop_indices:
            u, v = orig_uv.data[li].uv
            samp.append(canvas[min(NEWH - 1, max(0, int(v * NEWH))),
                               min(W - 1, max(0, int(u * W))), :3])
    samp = np.asarray(samp, dtype=np.float32)
    lum_t = samp @ lum_w
    # bande 35-97 : on vise le cluster de peau PÂLE — la queue sombre contient
    # la tache brune du sommet du crâne, qui rendait les bruns "dans la gamme"
    # (v9 : clamp quasi sans effet, verdict user browns toujours là)
    lo_t, hi_t = np.percentile(lum_t, [35, 97])
    tband = samp[(lum_t >= lo_t) & (lum_t <= hi_t)]
    mu_t = tband.mean(axis=0)
    print(f"[proj] cible peau tête : mu={tuple(np.round(mu_t, 3))} ({len(tband)} texels pâles)", flush=True)

    fW, fH = face_pil_img.size[:]
    farr = np.empty(fW * fH * 4, dtype=np.float32)
    face_pil_img.pixels.foreach_get(farr)
    farr = farr.reshape(fH, fW, 4)
    frgb = farr[..., :3].reshape(-1, 3)
    lum_f = frgb @ lum_w
    fmask = (lum_f >= np.percentile(lum_f, 5)) & (lum_f <= np.percentile(lum_f, 95))
    fband = frgb[fmask]
    mu_f = fband.mean(axis=0)

    # 1) transfert Monge-Kantorovich (covariance 3x3 COMPLÈTE — le mean/std
    # par canal laissait passer des teintes hors palette, verdict user v8 :
    # "touches de marron sur le visage absentes du corps")
    def _sqrtm_psd(M):
        w, V = np.linalg.eigh(M)
        return (V * np.sqrt(np.clip(w, 1e-12, None))) @ V.T

    Sf = np.cov(fband.T) + np.eye(3) * 1e-8
    St = np.cov(tband.T) + np.eye(3) * 1e-8
    Sf_h = _sqrtm_psd(Sf)
    Sf_ih = np.linalg.inv(Sf_h)
    A_mkl = Sf_ih @ _sqrtm_psd(Sf_h @ St @ Sf_h) @ Sf_ih
    matched = np.clip((frgb - mu_f) @ A_mkl.T + mu_t, 0, 1)
    out = frgb * (1 - match_strength) + matched * match_strength

    # 2) CLAMP DE CHROMA : force la même GAMME que la peau de la tête — tout
    # pixel dont la chrominance (Cb,Cr) sort du rayon 98e pct de la tête y est
    # ramené. Les zones BRILLANTES (yeux lumineux, dents ; Y>seuil) sont
    # protégées pour ne pas éteindre le regard.
    def _ycc(rgb):
        y = rgb @ lum_w
        cb = (rgb[:, 2] - y) * 0.564
        cr = (rgb[:, 0] - y) * 0.713
        return y, cb, cr

    n_clamped = 0
    glow_y = float(os.environ.get("FACE_GLOW_Y", "0.7"))
    if os.environ.get("FACE_CLAMP", "1") == "1":
        y_t, cb_t, cr_t = _ycc(tband)
        cb0, cr0 = cb_t.mean(), cr_t.mean()
        rmax = np.percentile(np.hypot(cb_t - cb0, cr_t - cr0), 98) + 1e-6
        y_o, cb_o, cr_o = _ycc(out)
        r = np.hypot(cb_o - cb0, cr_o - cr0)
        scale = np.where((r > rmax) & (y_o < glow_y), rmax / np.maximum(r, 1e-6), 1.0)
        cb_c = cb0 + (cb_o - cb0) * scale
        cr_c = cr0 + (cr_o - cr0) * scale
        n_clamped = int(((scale < 1.0)).sum())
        out = np.clip(np.stack([y_o + 1.403 * cr_c,
                                y_o - 0.344 * cb_c - 0.714 * cr_c,
                                y_o + 1.773 * cb_c], axis=1), 0, 1)
    else:
        rmax = 0.0

    farr[..., :3] = out.reshape(fH, fW, 3)
    face_pil_img.pixels.foreach_set(farr.reshape(-1))
    # CRITIQUE : Cycles relit les images source=FILE depuis le DISQUE au bake
    # (le buffer mémoire modifié est ignoré — v8/v9 : match sans AUCUN effet).
    # -> écrire le buffer modifié dans un PNG et recharger l'image dessus.
    match_path = os.path.splitext(OUT)[0] + "_face_matched.png"
    face_pil_img.filepath_raw = match_path
    face_pil_img.file_format = "PNG"
    face_pil_img.save()
    face_pil_img.filepath = match_path
    face_pil_img.source = "FILE"
    face_pil_img.reload()
    print(f"[proj] couleur visage recalée (MKL force {match_strength} + clamp chroma "
          f"rmax={rmax:.3f}, {n_clamped} px hors gamme ramenés, yeux protégés Y>{glow_y}) "
          f"-> {match_path}", flush=True)

# ---------- 4) matériaux temporaires ----------
# 4a : mix(fill, image(proj_uv)) piloté par face_fade (faces avant) ->
# dégradé péri-visage, bord de zone = fill exact
mat = bpy.data.materials.new("face_proj")
mat.use_nodes = True
nt = mat.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
uv_node = nt.nodes.new("ShaderNodeUVMap")
uv_node.uv_map = "proj_uv"
img_node = nt.nodes.new("ShaderNodeTexImage")
img_node.image = face_pil_img
img_node.extension = "EXTEND"   # bord répété au-delà du cadre (zone élargie)
att1 = nt.nodes.new("ShaderNodeAttribute")
att1.attribute_name = "face_fade"
# A = texture d'ORIGINE du corps/tête via orig_uv (verdict user v7 : c'est la
# texture du corps qui remonte dans le dégradé, pas une couleur plaquée)
uv_a = nt.nodes.new("ShaderNodeUVMap")
uv_a.uv_map = "orig_uv"
tex_a = nt.nodes.new("ShaderNodeTexImage")
tex_a.image = expanded
mix1 = nt.nodes.new("ShaderNodeMix")
mix1.data_type = "RGBA"
emit = nt.nodes.new("ShaderNodeEmission")
out_node = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(uv_node.outputs["UV"], img_node.inputs["Vector"])
nt.links.new(uv_a.outputs["UV"], tex_a.inputs["Vector"])
nt.links.new(att1.outputs["Fac"], mix1.inputs["Factor"])
nt.links.new(tex_a.outputs["Color"], mix1.inputs["A"])
nt.links.new(img_node.outputs["Color"], mix1.inputs["B"])
nt.links.new(mix1.outputs["Result"], emit.inputs["Color"])
nt.links.new(emit.outputs["Emission"], out_node.inputs["Surface"])

# (le remplissage uni du reste de la tête a été SUPPRIMÉ — verdict user v7 :
# le dégradé se fait directement avec la texture d'origine du corps qui
# remonte ; le reste de la tête garde ses texels peints d'origine)

# le bake écrit dans l'espace du calque UV ACTIF -> l'atlas principal
m.data.uv_layers.active = main_uv

bpy.context.scene.render.engine = "CYCLES"
try:
    bpy.context.scene.cycles.device = "GPU"
except Exception:
    pass

# ---------- 5) bake EMIT dans une image NEUVE, sur des OBJETS DUPLIQUÉS
# ISOLÉS (1 matériau chacun -> pas d'effet de bord multi-matériaux qui
# écrirait du noir partout ailleurs). ----------
fresh = bpy.data.images.new("proj_bake_isolated", W, NEWH)


def bake_isolated(face_idx_set, material, use_clear, label):
    """Duplique m, ne garde que face_idx_set, bake EMIT de material dans fresh."""
    node_tree = material.node_tree
    bake_node = node_tree.nodes.new("ShaderNodeTexImage")
    bake_node.image = fresh
    for n in node_tree.nodes:
        n.select = False
    bake_node.select = True
    node_tree.nodes.active = bake_node

    bpy.ops.object.select_all(action="DESELECT")
    m.select_set(True)
    bpy.context.view_layer.objects.active = m
    bpy.ops.object.duplicate()
    iso = bpy.context.view_layer.objects.active
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    for p in iso.data.polygons:
        p.select = p.index not in face_idx_set
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.delete(type="FACE")
    bpy.ops.object.mode_set(mode="OBJECT")
    iso.data.materials.clear()
    iso.data.materials.append(material)
    for p in iso.data.polygons:
        p.material_index = 0
    iso.data.uv_layers.active = iso.data.uv_layers[main_uv.name]

    bpy.ops.object.select_all(action="DESELECT")
    iso.select_set(True)
    bpy.context.view_layer.objects.active = iso
    bpy.context.scene.render.bake.use_selected_to_active = False
    bpy.context.scene.render.bake.margin = 4
    print(f"[proj] bake EMIT ({label})…", flush=True)
    bpy.ops.object.bake(type="EMIT", use_clear=use_clear)
    bpy.data.objects.remove(iso, do_unlink=True)
    node_tree.nodes.remove(bake_node)


bake_isolated(paint_face_idx, mat, True, "zone visage élargie (dégradé vers texture corps)")
iso_path = os.path.splitext(OUT)[0] + "_iso.png"
fresh.filepath_raw = iso_path
fresh.file_format = "PNG"
fresh.save()
print(f"[proj] bake isolé -> {iso_path}", flush=True)

# ---------- fusion numpy : colle les pixels non-noirs du bake (zones tête)
# sur la toile agrandie ----------
iso_flat = np.empty(W * NEWH * 4, dtype=np.float32)
fresh.pixels.foreach_get(iso_flat)
iso_arr = iso_flat.reshape(NEWH, W, 4)
mask = iso_arr[..., :3].max(axis=-1) > (6 / 255)
out_arr = canvas.copy()
out_arr[mask] = iso_arr[mask]
n_px = int(mask.sum())
expanded.pixels.foreach_set(out_arr.reshape(-1))
tex_out = os.path.splitext(OUT)[0] + "_tex.png"
expanded.filepath_raw = tex_out
expanded.file_format = "PNG"
expanded.save()
# l'export glTF peut réutiliser un buffer "packé" -> forcer la relecture
# DEPUIS LE FICHIER écrit pour embarquer la texture fusionnée.
expanded.filepath = tex_out
expanded.source = "FILE"
expanded.reload()
expanded.pack()
print(f"[proj] texture fusionnée ({n_px} px) -> {tex_out}", flush=True)

# ---------- nettoyage : calque de projection + attribut de fondu ----------
# CRITIQUE : l'attribut couleur "head_fill" serait exporté en COLOR_0 par le
# glTF (vertex colors) -> le matériau réimporté devient Mix(tex, vcol) ->
# l'exporteur FBX ne trouve plus la texture (embed silencieusement vide) ET
# le corps serait multiplié par du noir dans Roblox. On le supprime : il ne
# sert QUE pendant le bake.
for lname in ("proj_uv", "orig_uv"):   # refs refetchées (pointeurs instables)
    m.data.uv_layers.remove(m.data.uv_layers[lname])
m.data.color_attributes.remove(m.data.color_attributes["face_fade"])

# ---------- export ----------
bpy.ops.object.select_all(action="DESELECT")
if A:
    A.select_set(True)
for mm in meshes:
    mm.select_set(True)
bpy.context.view_layer.objects.active = A if A else m
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True)
print(f"[proj] -> {OUT}", flush=True)

if PREVIEW:
    sc = bpy.context.scene
    sc.render.resolution_x = sc.render.resolution_y = 700
    sc.world = bpy.data.worlds.new("W"); sc.world.color = (0.1, 0.1, 0.12)
    cam2_d = bpy.data.cameras.new("P"); cam2_d.type = "ORTHO"
    cam2_d.ortho_scale = max(half_w, half_h) * 3.2
    cam2 = bpy.data.objects.new("P", cam2_d); sc.collection.objects.link(cam2)
    lt = bpy.data.lights.new("S", type="SUN"); lt.energy = 3
    lo = bpy.data.objects.new("S", lt); lo.rotation_euler = (0.9, 0, 0.4)
    sc.collection.objects.link(lo)
    sc.camera = cam2
    # face + profil (vérifie la couture au cou) + dos
    views = [("", fwd), ("_side", right), ("_back", -fwd)]
    for suffix, direction in views:
        cam2.location = cam_ctr + direction * dist
        cam2.rotation_euler = (cam_ctr - cam2.location).to_track_quat("-Z", "Z").to_euler()
        base, ext = os.path.splitext(PREVIEW)
        sc.render.filepath = base + suffix + ext
        bpy.ops.render.render(write_still=True)
        print(f"[proj] preview -> {sc.render.filepath}", flush=True)
