"""
Builds the player hero Nour as a hijabi student, from the Quaternius "Casual" woman (same art style as the rest of the cast).

What changes on the base model:
  * hair removed; a fitted hijab (wraps the head, frames the face, falls over the neck, shoulders and chest), skinned to
    Head / Neck / Chest so it follows the animations; soft folds on the drape
  * long white shirt sleeves (the arms were bare), a houndstooth sweater vest (texture is applied in Unity),
    wide-leg blue jeans down to the shoes, white sneakers
  * the drape below the neck copies the body's skin weights (no arm bones), so nothing pokes through it
  * fair skin, brown eyes, winged eyeliner, a small beauty mark on her right cheek, rosy cheeks
  * only the animations the game uses are kept (idle, walk, run, wave, interact, death, hit, roll)

Material names (Unity's RamadanSceneBuilder maps these): Nour_Skin, Nour_Eyes, Nour_Brows, Nour_Shirt, Nour_Vest,
Nour_Jeans, Nour_Sneakers, Nour_Hijab, Nour_Liner, Nour_Blush, Nour_Lips.

Run:
  blender -b --python Tools/blender_build_nour_hijabi.py -- <Casual.fbx> <out.fbx> <out.blend> [preview_prefix]
"""
import bpy, bmesh, sys, math, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hero_beautify as hb
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT_FBX, OUT_BLEND = argv[0], argv[1], argv[2]
PREVIEW = argv[3] if len(argv) > 3 else None


def srgb(r, g, b):
    def c(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(r), c(g), c(b), 1.0)


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=SRC)
arm = bpy.data.objects['CharacterArmature']
arm.data.pose_position = 'REST'
body = bpy.data.objects['Casual_Body']; head = bpy.data.objects['Casual_Head']
legs = bpy.data.objects['Casual_Legs']; feet = bpy.data.objects['Casual_Feet']

# ---------------------------------------------------------------- animations: keep the ones the game uses
KEEP = {"Idle", "Walk", "Run", "Wave", "Interact", "Death", "HitRecieve", "Roll"}
for a in list(bpy.data.actions):
    short = a.name.split("|")[-1]
    if short in KEEP:
        a.name = short; a.use_fake_user = True
    else:
        bpy.data.actions.remove(a)
if arm.animation_data is None: arm.animation_data_create()
try:
    arm.animation_data.action = bpy.data.actions.get("Idle")
except Exception as ex:
    print("action assign:", ex)

# ---------------------------------------------------------------- materials


def material(name, rgba, rough=0.85, existing=None):
    m = existing or bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.name = name
    try: m.use_nodes = True
    except Exception: pass
    bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        bsdf = m.node_tree.nodes.new('ShaderNodeBsdfPrincipled')
        out = next(n for n in m.node_tree.nodes if n.type == 'OUTPUT_MATERIAL')
        m.node_tree.links.new(bsdf.outputs[0], out.inputs[0])
    for l in list(m.node_tree.links):                     # imported materials may drive colour / alpha from the FBX
        if l.to_node == bsdf and l.to_socket.name in ('Base Color', 'Alpha'): m.node_tree.links.remove(l)
    if 'Alpha' in bsdf.inputs: bsdf.inputs['Alpha'].default_value = 1.0
    try: m.blend_method = 'OPAQUE'
    except Exception: pass
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = 0.0
    m.diffuse_color = rgba
    return m


M = bpy.data.materials
SKIN = material("Nour_Skin", srgb(242, 212, 194), 0.7, M['Skin'])
EYES = material("Nour_Eyes", srgb(248, 246, 242), 0.3, M['Brown'])          # the whites; iris and pupil are drawn on top
IRIS = material("Nour_Iris", srgb(112, 68, 38), 0.25)
PUPIL = material("Nour_Pupil", srgb(26, 16, 10), 0.2)
SHINE = material("Nour_EyeShine", srgb(255, 255, 255), 0.1)
BROWS = material("Nour_Brows", srgb(66, 44, 33), 0.9, M['Hair_Brown'])
VEST = material("Nour_Vest", srgb(150, 118, 92), 0.95, M['White'])
JEANS = material("Nour_Jeans", srgb(98, 130, 176), 0.9, M['Orange'])
SNEAK = material("Nour_Sneakers", srgb(242, 242, 238), 0.6, M['Grey'])
SHIRT = material("Nour_Shirt", srgb(246, 245, 241), 0.85)
HIJAB = material("Nour_Hijab", srgb(240, 238, 234), 0.9)
LINER = material("Nour_Liner", srgb(30, 22, 20), 0.5)
BLUSH = material("Nour_Blush", srgb(238, 150, 150), 0.8)
LIPS = material("Nour_Lips", srgb(176, 88, 90), 0.6)
HAIR = M['Hair_Blond']


def mat_index(obj, m):
    names = [x.name if x else None for x in obj.data.materials]
    if m.name not in names:
        obj.data.materials.append(m); names.append(m.name)
    return names.index(m.name)


def reassign(obj, src, dst, pred):
    si, di = mat_index(obj, src), mat_index(obj, dst)
    n = 0
    for p in obj.data.polygons:
        if p.material_index == si and pred(p.center):
            p.material_index = di; n += 1
    return n


# ---------------------------------------------------------------- a softer, more expressive stylised look (Tools/hero_beautify.py)
hb.soften_nose(head, SKIN.name, amount=0.45)
hb.enlarge_eyes(head, EYES.name, 1.22, 1.32)
hb.subdivide(head, 1, crease_material_edges=(EYES.name, BROWS.name))
for _o in (body, legs, feet): hb.subdivide(_o, 1)

# ---------------------------------------------------------------- clothes
print("sleeves", reassign(body, SKIN, SHIRT, lambda c: abs(c.x) < 0.572))       # arms up to the wrists, and the neck
print("shirt sleeves", reassign(body, VEST, SHIRT, lambda c: abs(c.x) > 0.127))  # the T-shirt's short sleeves
print("ankles", reassign(feet, SKIN, JEANS, lambda c: True))

# wide-leg jeans: flare below the knee and lengthen the hem over the shoes
for v in legs.data.vertices:
    co = v.co
    if co.z < 0.64:
        side = 1.0 if co.x > 0 else -1.0
        t = max(0.0, min(1.0, (0.557 - co.z) / (0.557 - 0.023)))
        ax = Vector((0.097 * side, -0.087 + 0.025 * t, co.z))
        s = 1.0 + 0.40 * smoothstep(0.64, 0.14, co.z)
        co.x = ax.x + (co.x - ax.x) * s
        co.y = ax.y + (co.y - ax.y) * s
    if co.z < 0.2:
        co.z = 0.2 - (0.2 - co.z) * ((0.2 - 0.05) / (0.2 - 0.146))

# ---------------------------------------------------------------- targets for the hijab
hm = head.data
hmats = [m.name for m in hm.materials]
hv = [head.matrix_world @ v.co for v in hm.vertices]
SKULL = Vector((0.0, -0.055, 1.68))
HAIR_SHRINK = 0.88
hair_vids = set()
skin_polys, hull_head_polys = [], []
for p in hm.polygons:
    name = hmats[p.material_index]
    if name == HAIR.name:
        if p.center.y > -0.10:                          # front bangs left out: the scarf sits on the forehead
            hull_head_polys.append(list(p.vertices)); hair_vids.update(p.vertices)
    else:
        skin_polys.append(list(p.vertices)); hull_head_polys.append(list(p.vertices))
def shrink(v):
    d = v - SKULL
    return SKULL + Vector((d.x * HAIR_SHRINK, d.y * HAIR_SHRINK, d.z * 0.80))
hv_hull = [shrink(v) if i in hair_vids else v for i, v in enumerate(hv)]
bmv = [body.matrix_world @ v.co for v in body.data.vertices]
torso_polys = [list(p.vertices) for p in body.data.polygons if abs(p.center.x) < 0.15]
hull_verts = hv_hull + bmv
hull_polys = hull_head_polys + [[i + len(hv) for i in p] for p in torso_polys]
BVH_HULL = BVHTree.FromPolygons(hull_verts, hull_polys)
BVH_SKIN = BVHTree.FromPolygons(hv, skin_polys)
BVH_TORSO = BVHTree.FromPolygons(bmv, [list(p.vertices) for p in body.data.polygons if abs(p.center.x) < 0.26])

C = Vector((0.0, -0.045, 1.675))
UP = Vector((0, 0, 1))
NT, NA, NS = 64, 46, 140
A_MAX = math.radians(172)
FACE_ZC, FACE_RX, FACE_RZ, FACE_N = 1.656, 0.079, 0.094, 2.4


def hdir(th):
    return Vector((math.sin(th), -math.cos(th), 0.0))


def zbottom(th):        # where the scarf ends: chest at the front, shoulder tops at the sides, upper back behind
    return 1.40 - 0.02 * math.cos(th) - 0.05 * math.cos(2 * th)


def face_shape(z):
    # rounder and wider above (forehead, temples), narrowing to the chin below
    return (FACE_RX, FACE_RZ, FACE_N) if z >= FACE_ZC else (0.074, 0.088, 1.9)


def face_e(p):
    rx, rz, n = face_shape(p.z)
    return (abs(p.x) / rx) ** n + (abs(p.z - FACE_ZC) / rz) ** n


def cast(bvh, d):
    hit = bvh.ray_cast(C + d * 1.2, -d, 1.2)
    return (hit[0] - C).length if hit[0] is not None else None


def convex_chain(pts):
    """Outer convex hull chain (rho >= 0 side) of 2D points (rho, z), from the top axis point down to the bottom one."""
    pts = sorted(set(pts))
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0: lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0: upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]          # counter-clockwise
    return hull


def ray_poly(hull, a):
    """Distance from C along direction angle a (in the meridian plane: rho = sin a, z = cos a) to the hull polygon."""
    dx, dz = math.sin(a), math.cos(a)
    best = None
    n = len(hull)
    for i in range(n):
        (x1, z1), (x2, z2) = hull[i], hull[(i + 1) % n]
        z1 -= C.z; z2 -= C.z
        ex, ez = x2 - x1, z2 - z1
        den = dx * ez - dz * ex
        if abs(den) < 1e-12: continue
        t = (x1 * ez - z1 * ex) / den
        u = (x1 * dz - z1 * dx) / den
        if t > 0 and -1e-9 <= u <= 1 + 1e-9:
            best = t if best is None else max(best, t)
    return best


def interp(samples, a):
    # samples: list of (alpha, r or None) sorted by alpha
    prev = None
    for (sa, sr) in samples:
        if sr is None: continue
        if sa >= a:
            if prev is None: return sr
            pa, pr = prev
            w = (a - pa) / (sa - pa) if sa > pa else 0
            return pr + (sr - pr) * w
        prev = (sa, sr)
    return prev[1] if prev else None


R = [[0.0] * NA for _ in range(NT)]
RS = [[None] * NA for _ in range(NT)]
AE = [0.0] * NT
for t in range(NT):
    th = 2 * math.pi * t / NT
    h = hdir(th)
    raw_hull, raw_skin, pts2 = [], [], []
    for k in range(NS):
        a = A_MAX * k / (NS - 1)
        d = h * math.sin(a) + UP * math.cos(a)
        rh = cast(BVH_HULL, d); rs = cast(BVH_SKIN, d)
        raw_hull.append((a, rh)); raw_skin.append((a, rs))
        if rh is not None:
            p = C + d * rh
            pts2.append(((p - C).dot(h), p.z))
    ztop = max(z for _, z in pts2); zbot = min(z for _, z in pts2)
    pts2 += [(0.0, ztop), (0.0, zbot - 0.05)]
    hull = convex_chain(pts2)
    # end angle: where the profile reaches the scarf's bottom edge
    zb = zbottom(th)
    a_end = A_MAX
    for k in range(1, 400):
        a = A_MAX * k / 399
        r = ray_poly(hull, a)
        if r is not None and C.z + r * math.cos(a) <= zb:
            a_end = a; break
    AE[t] = a_end
    for j in range(NA):
        a = a_end * j / (NA - 1)
        rh_hull = ray_poly(hull, a) or 0.15
        rr = interp(raw_hull, a) or rh_hull
        zh = C.z + rh_hull * math.cos(a)
        sag = 0.12 + 0.50 * smoothstep(1.67, 1.60, zh) * smoothstep(1.43, 1.51, zh)
        R[t][j] = rh_hull - sag * max(0.0, rh_hull - rr) + 0.011
        RS[t][j] = interp(raw_skin, a)

def smooth_field(F, passes_t, passes_a):
    k = (1, 4, 6, 4, 1)
    for _ in range(passes_t):
        F = [[sum(k[i] * F[(t + i - 2) % NT][j] for i in range(5)) / 16.0 for j in range(NA)] for t in range(NT)]
    for _ in range(passes_a):
        G2 = [row[:] for row in F]
        for t in range(NT):
            for j in range(2, NA - 2):
                G2[t][j] = sum(k[i] * F[t][j + i - 2] for i in range(5)) / 16.0
        F = G2
    return F
R = smooth_field(R, 3, 2)
AE = [sum((1, 4, 6, 4, 1)[i] * AE[(t + i - 2) % NT] for i in range(5)) / 16.0 for t in range(NT)]

P = [[None] * NA for _ in range(NT)]
for t in range(NT):
    th = 2 * math.pi * t / NT
    h = hdir(th)
    for j in range(NA):
        a = AE[t] * j / (NA - 1)
        d = h * math.sin(a) + UP * math.cos(a)
        r = R[t][j]
        # hug the face where the scarf frames it (skin only, no hair), blending out over a band around the opening
        p = C + d * r
        if p.y < C.y + 0.02 and RS[t][j] is not None:
            w = 1.0 - smoothstep(1.0, 1.8, face_e(p))
            if w > 0: r = r + (RS[t][j] + 0.009 - r) * w
        P[t][j] = C + d * r

# ---------------------------------------------------------------- hijab mesh
bm = bmesh.new()
pole = bm.verts.new(P[0][0])
G = [[None] * NA for _ in range(NT)]
for t in range(NT):
    for j in range(1, NA):
        G[t][j] = bm.verts.new(P[t][j])
for t in range(NT):
    t2 = (t + 1) % NT
    bm.faces.new((pole, G[t][1], G[t2][1]))
    for j in range(1, NA - 1):
        bm.faces.new((G[t][j], G[t][j + 1], G[t2][j + 1], G[t2][j]))
bm.verts.ensure_lookup_table()
# cut the face opening
cut = [f for f in bm.faces if f.calc_center_median().y < C.y and face_e(f.calc_center_median()) < 1.0]
bmesh.ops.delete(bm, geom=cut, context='FACES_ONLY')
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context='VERTS')
# snap the opening's rim onto the ellipse, sitting just off the skin
rim = [v for v in bm.verts if v.is_boundary and v.co.z > 1.5]
for v in rim:
    e = face_e(v.co)
    s = 1.0 / (max(e, 1e-6) ** (1.0 / face_shape(v.co.z)[2]))
    x, z = v.co.x * s, FACE_ZC + (v.co.z - FACE_ZC) * s
    hit = BVH_SKIN.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
    y = (hit[0].y - 0.007) if hit[0] is not None else v.co.y
    v.co = Vector((x, y, z))
rimset = set(rim)


def relax(iters, lam, keep):
    for _ in range(iters):
        new = {}
        for v in bm.verts:
            if v in keep or v.is_boundary: continue
            nb = [e.other_vert(v).co for e in v.link_edges]
            if not nb: continue
            avg = sum(nb, Vector()) / len(nb)
            new[v] = v.co.lerp(avg, lam)
        for v, co in new.items(): v.co = co


def push_out(min_off):
    for v in bm.verts:
        if v in rimset or v.co.z > 1.56: continue
        loc, nrm, _, _ = BVH_TORSO.find_nearest(v.co)
        if loc is None: continue
        if (v.co - loc).dot(nrm) < min_off:
            v.co = loc + nrm * min_off


relax(2, 0.4, rimset)

# soft folds on the drape (strongest at the hem), and a few under the chin
for v in bm.verts:
    if v in rimset: continue
    rel = v.co - C
    th = math.atan2(rel.x, -rel.y)
    amp = 0.0032 * smoothstep(1.53, 1.40, v.co.z)
    if amp <= 0: continue
    radial = Vector((rel.x, rel.y, 0.0))
    if radial.length < 1e-6: continue
    radial.normalize()
    v.co += radial * amp * math.sin(th * 11.0 + 0.6 * math.sin(th * 3.0))

# the scarf's thickness (solidify, below) grows inward by 4.5 mm: keep ~1.1 cm of air between its inside and the
# vest / shoulders, or their corners poke through at the hem
push_out(0.016)
relax(1, 0.3, rimset)
push_out(0.016)
bm.normal_update()
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
f0 = max(bm.faces, key=lambda f: f.calc_center_median().z)
if f0.normal.z < 0:
    for f in bm.faces: f.normal_flip()

# ---------------------------------------------------------------- the scarf's long end, hanging down the front
# (as in a shawl wrap: the end comes out from under her chin on her right, lies over the drape and falls to the waist in
# soft pleats; its cut top is tucked inside the drape's thickness)
bm.normal_update()
BVH_WRAP = BVHTree.FromBMesh(bm)
BVH_BODY = BVHTree.FromPolygons(bmv, [list(p.vertices) for p in body.data.polygons])


def front_y(x, z):
    """y of the first surface met coming from the front, and whether it is the drape (True) or the body."""
    o, d = Vector((x, -1.0, z)), Vector((0, 1, 0))
    hw = BVH_WRAP.ray_cast(o, d, 2.0); hbd = BVH_BODY.ray_cast(o, d, 2.0)
    yw = hw[0].y if hw[0] is not None else None
    yb = hbd[0].y if hbd[0] is not None else None
    if yw is not None and (yb is None or yw < yb): return yw, True
    return yb, False


def tail_off(v, on_wrap):
    if on_wrap: return -0.002 + 0.010 * smoothstep(0.0, 0.08, v)       # starts inside the drape's shell, then lies on it
    return 0.018                                                       # below the drape: clear of the vest


TAIL_FIRST = len(bm.verts)                                # vertices from here on are the hanging end
TU, TV = 7, 36
TAIL_TOP, TAIL_LEN = 1.53, 0.43
Y = [[0.0] * TU for _ in range(TV)]
XZ = [[None] * TU for _ in range(TV)]
for j in range(TV):
    v = j / (TV - 1)
    xc = -0.034 - 0.040 * smoothstep(0.0, 0.55, v) + 0.004 * math.sin(v * 3.0)
    w = 0.034 + 0.066 * smoothstep(0.0, 0.7, v)
    for i in range(TU):
        u = -1.0 + 2.0 * i / (TU - 1)
        x = xc + u * w * 0.5
        z = TAIL_TOP - TAIL_LEN * v - 0.018 * u * smoothstep(0.7, 1.0, v)      # the hem is cut on a slant
        y, on_wrap = front_y(x, z)
        Y[j][i] = (y if y is not None else -0.13) - tail_off(v, on_wrap)
        XZ[j][i] = (x, z)
for _ in range(4):                                       # no step where it leaves the drape for the chest
    Y = [[Y[j][i] if j in (0, TV - 1) else (Y[j - 1][i] + 2 * Y[j][i] + Y[j + 1][i]) / 4.0 for i in range(TU)] for j in range(TV)]
tail = [[None] * TU for _ in range(TV)]
for j in range(TV):
    v = j / (TV - 1)
    for i in range(TU):
        u = -1.0 + 2.0 * i / (TU - 1)
        x, z = XZ[j][i]
        y, on_wrap = front_y(x, z)
        yy = Y[j][i]
        if y is not None and v > 0.08: yy = min(yy, y - tail_off(v, on_wrap))   # never into the drape or the vest
        fall = smoothstep(0.1, 1.0, v)
        yy -= 0.0045 * (1.0 - u * u) * fall                                   # fuller in the middle, edges turning in
        yy -= 0.0055 * fall * (0.5 + 0.5 * math.cos(u * math.pi * 2.0 + 0.9 + 1.4 * v))   # two soft pleats
        tail[j][i] = bm.verts.new((x, yy, z))
tail_faces = [bm.faces.new((tail[j][i], tail[j][i + 1], tail[j + 1][i + 1], tail[j + 1][i]))
              for j in range(TV - 1) for i in range(TU - 1)]
bm.normal_update()
_back = [f for f in tail_faces if f.normal.y > 0]
if _back: bmesh.ops.reverse_faces(bm, faces=_back)

hme = bpy.data.meshes.new("Nour_Hijab")
bm.to_mesh(hme); bm.free()
hijab = bpy.data.objects.new("Nour_Hijab", hme)
bpy.context.scene.collection.objects.link(hijab)
hijab.data.materials.append(HIJAB)
# UVs: around the head and down the drape (for printed scarf patterns)
uvl = hme.uv_layers.new(name="UVMap")
for poly in hme.polygons:
    for li in poly.loop_indices:
        co = hme.vertices[hme.loops[li].vertex_index].co
        rel = co - C
        th = math.atan2(rel.x, -rel.y)
        uvl.data[li].uv = ((th / (2 * math.pi) + 0.5) * 6.0, (co.z - 1.3) * 10.0)

# ---------------------------------------------------------------- face details (eyeliner wings, beauty mark, blush, smile)
eye_vs = [hv[i] for p in hm.polygons if hmats[p.material_index] == EYES.name for i in p.vertices]
right_eye = [v for v in eye_vs if v.x > 0]           # (the model's +x is her left; both sides get liner)
xs = sorted(v.x for v in right_eye)
ex0, ex1 = xs[0], xs[-1]
def eye_top(x):
    near = [v for v in right_eye if abs(v.x - x) < 0.006]
    return max(v.z for v in near) if near else None

fd = bmesh.new()
def on_face(x, z, lift=0.0012, bvh=None):
    hit = (bvh or BVH_SKIN).ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
    y = hit[0].y - lift if hit[0] is not None else -0.16
    return fd.verts.new((x, y, z))

BVH_FACE = BVHTree.FromPolygons(hv, [list(p.vertices) for p in hm.polygons if hmats[p.material_index] != HAIR.name])
for side in (1.0, -1.0):
    # lash line along the upper lid, thickening toward the outer corner, then a wing flicking up and out
    N = 7
    lower, upper = [], []
    for i in range(N):
        x = ex0 + (ex1 - ex0) * (0.25 + 0.75 * i / (N - 1))
        zt = eye_top(x) or 1.70
        th = 0.0012 + 0.0026 * (i / (N - 1)) ** 1.5
        lower.append(on_face(side * x, zt - 0.0008, 0.0016, BVH_FACE))
        upper.append(on_face(side * x, zt + th, 0.0016, BVH_FACE))
    for i in range(N - 1):
        q = (lower[i], lower[i + 1], upper[i + 1], upper[i])
        fd.faces.new(q if side > 0 else tuple(reversed(q)))
    tip = on_face(side * (ex1 + 0.0085), (eye_top(ex1) or 1.70) + 0.0062, 0.0016, BVH_FACE)
    tri = (lower[-1], tip, upper[-1])
    fd.faces.new(tri if side > 0 else tuple(reversed(tri)))
# beauty mark on her right cheek (the model's -x side)
mx, mz, mr = -0.047, 1.641, 0.0029
centre = on_face(mx, mz, 0.0014)
ring = [on_face(mx + mr * math.cos(2 * math.pi * k / 10), mz + mr * math.sin(2 * math.pi * k / 10), 0.0014) for k in range(10)]
for k in range(10):
    fd.faces.new((centre, ring[(k + 1) % 10], ring[k]))
smile_lo, smile_hi = [], []
for i in range(9):
    u = -1.0 + 2.0 * i / 8
    x = 0.019 * u
    z = 1.6015 + 0.0042 * u * u
    th = 0.0019 * (1.0 - 0.55 * u * u)
    smile_lo.append(on_face(x, z - th * 0.5, 0.0013, BVH_FACE))
    smile_hi.append(on_face(x, z + th * 0.5, 0.0013, BVH_FACE))
smile_faces = []
for i in range(8):
    smile_faces.append(fd.faces.new((smile_lo[i], smile_lo[i + 1], smile_hi[i + 1], smile_hi[i])))
for f in smile_faces: f.material_index = 1
fme = bpy.data.meshes.new("Nour_FaceDetails")
fd.to_mesh(fme); fd.free()
faced = bpy.data.objects.new("Nour_FaceDetails", fme)
bpy.context.scene.collection.objects.link(faced)
faced.data.materials.append(LINER)
faced.data.materials.append(LIPS)

# blush: a small conforming patch on each cheek, UV 0..1 (Unity gives it a soft round fade)
bl = bmesh.new()
buv = bl.loops.layers.uv.new("UVMap")
for side in (1.0, -1.0):
    cx, cz, w, hgt, n = 0.052 * side, 1.638, 0.040, 0.030, 8
    grid = [[None] * (n + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(n + 1):
            x = cx + (i / n - 0.5) * w; z = cz + (j / n - 0.5) * hgt
            hit = BVH_SKIN.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
            y = hit[0].y - 0.0009 if hit[0] is not None else -0.15
            grid[i][j] = (bl.verts.new((x, y, z)), (i / n, j / n))
    for i in range(n):
        for j in range(n):
            q = [grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]]
            if side < 0: q = list(reversed(q))
            f = bl.faces.new([g[0] for g in q])
            for loop, g in zip(f.loops, q):
                loop[buv].uv = g[1]
bme = bpy.data.meshes.new("Nour_Blush")
bl.to_mesh(bme); bl.free()
blush = bpy.data.objects.new("Nour_Blush", bme)
bpy.context.scene.collection.objects.link(blush)
blush.data.materials.append(BLUSH)

# remove the hair (it is under the scarf), and skin the scarf hides (ears, temples, back of the head, neck)
bmh = bmesh.new(); bmh.from_mesh(hm)
hi = hmats.index(HAIR.name)
si_ = hmats.index(SKIN.name)
def hidden(f):
    c = f.calc_center_median()
    return face_e(c) > 1.10 or c.y > -0.06
gone = [f for f in bmh.faces if f.material_index == hi or (f.material_index == si_ and hidden(f))]
print("head faces removed", len(gone))
bmesh.ops.delete(bmh, geom=gone, context='FACES')
bmh.to_mesh(hm); bmh.free()
for i, m in enumerate(hm.materials):
    if m and m.name == HAIR.name:
        hm.materials.pop(index=i); break

eyed = hb.eye_details(head, EYES.name, "Nour_EyeDetails", (IRIS, PUPIL, SHINE), arm, iris_r=0.0100, pupil_r=0.0044)

# ---------------------------------------------------------------- skin the new pieces to the skeleton
def bind(obj, weight_fn):
    obj.parent = arm
    mod = obj.modifiers.new("Armature", 'ARMATURE'); mod.object = arm
    groups = {}
    for v in obj.data.vertices:
        for bone, w in weight_fn(v.co, v.index).items():
            if w <= 1e-4: continue
            g = groups.get(bone) or obj.vertex_groups.new(name=bone)
            groups[bone] = g
            g.add([v.index], w, 'REPLACE')

# Below the neck the drape lies on the body: it takes the weights of the body surface right under it (so the vest and
# shoulders never poke through when the chest and shoulders move), leaving out the arm bones (an arm swing must not drag
# the scarf). Around the head and neck it follows a simple Head / Neck / Chest rule.
from mathutils.interpolate import poly_3d_calc
_bverts = [v.co.copy() for v in body.data.vertices]
_bpolys = [list(p.vertices) for p in body.data.polygons]
_bbvh = BVHTree.FromPolygons(_bverts, _bpolys)
_gname = {g.index: g.name for g in body.vertex_groups}
_ARM = ("arm", "hand", "fist", "wrist", "elbow", "palm", "finger", "thumb", "index", "middle", "ring", "pinky")

def body_weights_at(co, arms=True):
    loc, nrm, fi, dist = _bbvh.find_nearest(co)
    if loc is None: return {}
    vids = _bpolys[fi]
    bary = poly_3d_calc([_bverts[i] for i in vids], loc)
    out = {}
    for vi, bw in zip(vids, bary):
        for ge in body.data.vertices[vi].groups:
            n = _gname.get(ge.group)
            if not n: continue
            k = (0.6 if arms else 0.0) if "upperarm" in n.lower() else 0.0 if any(w in n.lower() for w in _ARM) else 1.0   # the shoulder edge half-follows the arm
            if k <= 0.0: continue
            out[n] = out.get(n, 0.0) + bw * ge.weight * k
    tot = sum(out.values())
    return {k: v / tot for k, v in out.items()} if tot > 1e-6 else {}

def hijab_weights(co, idx=-1):
    t = max(0.0, min(1.0, (co.z - 1.47) / (1.62 - 1.47)))
    hd = smoothstep(0.45, 1.0, t); ch = 1.0 - smoothstep(0.0, 0.55, t)
    nk = max(0.0, 1.0 - hd - ch)
    rule = {"Head": hd, "Neck": nk, "Chest": ch}
    s = smoothstep(0.35, 0.8, t)
    if s >= 0.999: return rule
    bw = body_weights_at(co, arms=idx < TAIL_FIRST)          # the hanging end follows the torso only
    if not bw: return rule
    out = {k: v * s for k, v in rule.items()}
    for k, v in bw.items(): out[k] = out.get(k, 0.0) + v * (1.0 - s)
    return out

bind(hijab, hijab_weights)
bind(faced, lambda co, i: {"Head": 1.0})
bind(blush, lambda co, i: {"Head": 1.0})

# thickness for the scarf (closed edges, no see-through)
bpy.context.view_layer.objects.active = hijab
sol = hijab.modifiers.new("Solidify", 'SOLIDIFY')
sol.thickness = 0.0045; sol.offset = -1.0; sol.use_rim = True; sol.use_even_offset = False   # 'even' blows up at a sharp fold
sol.use_quality_normals = True
with bpy.context.temp_override(object=hijab, active_object=hijab):
    bpy.ops.object.modifier_move_to_index(modifier="Solidify", index=0)
    bpy.ops.object.modifier_apply(modifier="Solidify")
# smooth shading with crisp rims
for o in (hijab, faced, blush):
    for p in o.data.polygons: p.use_smooth = True
bmx = bmesh.new(); bmx.from_mesh(hijab.data)
for e in bmx.edges:
    if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(55): e.smooth = False
bmx.to_mesh(hijab.data); bmx.free()

# vest UVs: wrapped around the torso so the houndstooth (one texture repeat = 5 cm) tiles evenly; the seam is at the back
vi = mat_index(body, VEST)
uvd = body.data.uv_layers[0].data
for p in body.data.polygons:
    if p.material_index != vi: continue
    angs = []
    for li in p.loop_indices:
        co = body.data.vertices[body.data.loops[li].vertex_index].co
        angs.append((li, math.atan2(co.x, -(co.y + 0.06)), co.z))
    if max(a_ for _, a_, _ in angs) - min(a_ for _, a_, _ in angs) > math.pi:
        angs = [(li, a_ + 2 * math.pi if a_ < 0 else a_, z) for li, a_, z in angs]
    for li, a_, z in angs:
        uvd[li].uv = (a_ * 0.13 / 0.05, z / 0.05)

for _o in (body, head, legs, feet): hb.shade_smooth(_o)

# tidy names
body.name = body.data.name = "Nour_Body"; head.name = head.data.name = "Nour_Head"
legs.name = legs.data.name = "Nour_Legs"; feet.name = feet.data.name = "Nour_Feet"

# ---------------------------------------------------------------- save, export
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
bpy.ops.object.select_all(action='DESELECT')
for o in bpy.data.objects:
    if o.type in ('MESH', 'ARMATURE'): o.select_set(True)
arm.data.pose_position = 'POSE'
bpy.ops.export_scene.fbx(filepath=OUT_FBX, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=True,
                         bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                         mesh_smooth_type='FACE', axis_forward='-Z', axis_up='Y',
                         primary_bone_axis='Y', secondary_bone_axis='X', use_armature_deform_only=False,
                         path_mode='AUTO')
arm.data.pose_position = 'REST'
print("EXPORTED", OUT_FBX)

# ---------------------------------------------------------------- previews (Cycles; Workbench draws nothing headless here)
if PREVIEW:
    scn = bpy.context.scene
    if arm.animation_data: arm.animation_data.action = None
    scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = 24
    try: scn.cycles.use_denoising = True
    except Exception: pass
    world = bpy.data.worlds.new('w'); scn.world = world
    try:
        world.use_nodes = True
        world.node_tree.nodes['Background'].inputs[0].default_value = (0.55, 0.58, 0.62, 1)
        world.node_tree.nodes['Background'].inputs[1].default_value = 0.9
    except Exception: pass
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); scn.collection.objects.link(sun)
    sun.data.energy = 3.0; sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    cd = bpy.data.cameras.new("cam"); cd.type = 'ORTHO'; cd.clip_start = 0.01; cd.clip_end = 50
    cam = bpy.data.objects.new("cam", cd); scn.collection.objects.link(cam); scn.camera = cam
    shots = [("front", (0, -4, 1.0), (90, 0, 0), 2.1, 520, 520),
             ("side", (-4, -0.05, 1.0), (90, 0, -90), 2.1, 520, 520),
             ("back", (0, 4, 1.0), (90, 0, 180), 2.1, 520, 520),
             ("face", (0, -4, 1.62), (90, 0, 0), 0.42, 600, 600),
             ("face34", (-2.6, -3.0, 1.63), (90, 0, -41), 0.46, 600, 600),
             ("headside", (-4, -0.05, 1.6), (90, 0, -90), 0.6, 600, 600)]
    for tag, loc, rot, scale, w, hgt in shots:
        cam.location = loc; cam.rotation_euler = tuple(math.radians(r) for r in rot); cd.ortho_scale = scale
        scn.render.resolution_x = w; scn.render.resolution_y = hgt
        scn.render.filepath = PREVIEW + "_" + tag + ".png"
        bpy.ops.render.render(write_still=True)
    # posed checks: nothing may poke through the hijab while she breathes (idle) or walks
    arm.data.pose_position = 'POSE'
    if not arm.animation_data: arm.animation_data_create()
    for act, frame, tag, loc, rot, scale in [("Idle", 12, "idle_face34", (-2.6, -3.0, 1.55), (90, 0, -41), 0.7),
                                             ("Idle", 12, "idle_front", (0, -4, 1.0), (90, 0, 0), 2.1),
                                             ("Walk", 6, "walk_front", (0, -4, 1.0), (90, 0, 0), 2.1),
                                             ("Walk", 6, "walk_side", (-4, -0.05, 1.3), (90, 0, -90), 1.0)]:
        a_ = bpy.data.actions.get(act)
        if not a_: continue
        arm.animation_data.action = a_
        try:
            if a_.slots: arm.animation_data.action_slot = a_.slots[0]
        except Exception: pass
        scn.frame_set(frame)
        cam.location = loc; cam.rotation_euler = tuple(math.radians(r) for r in rot); cd.ortho_scale = scale
        scn.render.resolution_x = 600; scn.render.resolution_y = 600
        scn.render.filepath = PREVIEW + "_" + tag + ".png"
        bpy.ops.render.render(write_still=True)
