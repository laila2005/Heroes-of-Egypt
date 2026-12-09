"""
Hijabi women for the streets and the story, built the same way as Nour v2 (Tools/build_nour_v2.py) from the Quaternius
"Casual" woman:

  abaya : a woman walking in the street - a snug one-piece hijab (plain or floral: Unity colours it per variant) and a
          long, loose abaya that falls from the bust to the ankles, long sleeves, a thin trim at the cuffs and the hem,
          dark flat shoes
  mai   : Dr. Mai Salem, the professor - a dark grey hijab, thin dark glasses, a long teal tunic to below the knee with
          long sleeves, straight dark trousers, grey shoes

Live (watch it being built in Blender, Tools/blender_live.py):
    python Tools/live_send.py -c "OUTFIT='abaya'"
    python Tools/live_send.py Tools/build_hijabi_women.py --steps [--from N --to M]
Headless:
    blender -b --python Tools/build_hijabi_women.py -- abaya|mai

Output: Art/Characters/Woman_Abaya.fbx (materials Abaya_*) or Art/Characters/DrMai_Hijabi.fbx (materials Mai_*).
Unity's WomenLookBuilder gives them their materials (and the street variants their colours).
"""
#%% 0 setup
import bpy, bmesh, sys, math, os, importlib
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

ROOT = r"G:/GTA Egypt"
if ROOT + "/Tools" not in sys.path:
    sys.path.insert(0, ROOT + "/Tools")
import hero_beautify as hb
importlib.reload(hb)

LIVE_MODE = callable(globals().get("status")) and "LIVE" in globals()
if not LIVE_MODE:
    def status(t, s=""): print("[step]", t, s)
    def frame(*a, **k): pass
    def shading(*a, **k): pass
    def orbit(*a, **k): pass
    def redraw(): pass
    def shot(p): pass

if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1:
    OUTFIT = sys.argv[sys.argv.index("--") + 1]
else:
    OUTFIT = globals().get("OUTFIT", "abaya")

CFGS = {
    "abaya": dict(
        pfx="Abaya_", out="Woman_Abaya", title="a woman in a hijab and a long abaya",
        skin=(226, 190, 160), iris=(74, 46, 28), brows=(44, 30, 24),
        top_name="Robe", top=(24, 24, 28), legs_name="Legs", legs=(24, 24, 28), shoes=(34, 30, 30),
        hijab=(236, 226, 214), trim=(150, 96, 104),
        nose=0.40, eyes=(1.16, 1.26), liner=0.55, glasses=False,
        hem_base=1.365,                     # the hijab reaches a little lower than Nour's (1.39)
        sk_top=1.31, sk_hem=0.075, hang_from=1.25, flare=0.10, folds=12, fold_amp=0.010, cuff_trim=True, ease=0.008,
    ),
    "mai": dict(
        pfx="Mai_", out="DrMai_Hijabi", title="Dr. Mai: hijab, glasses, teal tunic",
        skin=(232, 198, 172), iris=(84, 54, 34), brows=(52, 38, 30),
        top_name="Tunic", top=(38, 112, 116), legs_name="Trousers", legs=(44, 46, 52), shoes=(128, 128, 132),
        hijab=(72, 74, 80), trim=None,
        nose=0.35, eyes=(1.12, 1.22), liner=0.0, glasses=True,
        hem_base=1.39,
        sk_top=1.25, sk_hem=0.50, hang_from=1.12, flare=0.07, folds=9, fold_amp=0.006, cuff_trim=False, ease=0.016,
    ),
}
CFG = CFGS[OUTFIT]
PFX = CFG["pfx"]

SRC = ROOT + "/HeroesOfEgypt/Assets/_Project/ThirdParty/Quaternius/UltimateModularWomen/Animated/Casual.fbx"
OUT_FBX = ROOT + f"/HeroesOfEgypt/Assets/_Project/Art/Characters/{CFG['out']}.fbx"
OUT_BLEND = ROOT + f"/Blender/{CFG['out']}.blend"
SHOTS = ROOT + "/Captures/live"
os.makedirs(SHOTS, exist_ok=True)


def srgb(r, g, b):
    def c(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(r), c(g), c(b), 1.0)


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def clear_scene():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.armatures, bpy.data.actions, bpy.data.materials, bpy.data.images,
                 bpy.data.cameras, bpy.data.lights, bpy.data.collections):
        for d in list(coll):
            try: coll.remove(d)
            except Exception: pass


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
    for l in list(m.node_tree.links):
        if l.to_node == bsdf and l.to_socket.name in ('Base Color', 'Alpha'): m.node_tree.links.remove(l)
    if 'Alpha' in bsdf.inputs: bsdf.inputs['Alpha'].default_value = 1.0
    try: m.blend_method = 'OPAQUE'
    except Exception: pass
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = 0.0
    m.diffuse_color = rgba
    return m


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


def drop_unused_slots(obj):
    """Remove material slots no face uses (they would come into Unity as empty sub-meshes)."""
    used = {p.material_index for p in obj.data.polygons}
    for i in reversed(range(len(obj.data.materials))):
        if i not in used:
            for p in obj.data.polygons:
                if p.material_index > i: p.material_index -= 1
            obj.data.materials.pop(index=i)


def new_object(name, bm, mats):
    old = bpy.data.objects.get(name)                 # re-running a step replaces its piece
    if old:
        me_old = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if me_old and me_old.users == 0: bpy.data.meshes.remove(me_old)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for m in mats: ob.data.materials.append(m)
    for p in ob.data.polygons: p.use_smooth = True
    return ob


def face_out(bm, faces, want):
    bm.normal_update()
    back = [f for f in faces if f.normal.dot(want(f.calc_center_median())) < 0]
    if back: bmesh.ops.reverse_faces(bm, faces=back)


def tube(bm, pts, closed, rad):
    """A thin square-section tube along a polyline (glasses frames)."""
    n = len(pts)
    rings = []
    for i, p in enumerate(pts):
        a = pts[i - 1] if (closed or i > 0) else pts[0]
        b = pts[(i + 1) % n] if (closed or i < n - 1) else pts[-1]
        t = (b - a).normalized()
        up = Vector((0, -1, 0)) if abs(t.y) < 0.8 else Vector((0, 0, 1))
        s1 = t.cross(up).normalized(); s2 = t.cross(s1).normalized()
        rings.append([bm.verts.new(p + (s1 * math.cos(k * math.pi / 2 + math.pi / 4) +
                                        s2 * math.sin(k * math.pi / 2 + math.pi / 4)) * rad) for k in range(4)])
    for i in range(n if closed else n - 1):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for k in range(4):
            bm.faces.new((r0[k], r0[(k + 1) % 4], r1[(k + 1) % 4], r1[k]))
    if not closed:
        bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])


status(f"ready: building {CFG['title']}", f"outfit '{OUTFIT}' -> {CFG['out']}.fbx")
print("setup ok, live =", LIVE_MODE, "outfit =", OUTFIT)

#%% 1 base model
status("Step 1: the base model (Quaternius 'Casual' woman)", "the same body as Nour, a different face and outfit")
clear_scene()
bpy.ops.import_scene.fbx(filepath=SRC)
arm = bpy.data.objects['CharacterArmature']
arm.data.pose_position = 'REST'
arm.data.display_type = 'STICK'
if LIVE_MODE: arm.hide_set(True)
body = bpy.data.objects['Casual_Body']; head = bpy.data.objects['Casual_Head']
legs = bpy.data.objects['Casual_Legs']; feet = bpy.data.objects['Casual_Feet']
print("materials", {o.name: [m.name for m in o.data.materials] for o in (body, head, legs, feet)})

KEEP = {"Idle", "Walk", "Run", "Wave", "Interact", "Death", "HitRecieve", "Roll"}
for a in list(bpy.data.actions):
    short = a.name.split("|")[-1]
    if short in KEEP:
        a.name = short; a.use_fake_user = True
    else:
        bpy.data.actions.remove(a)
if arm.animation_data is None: arm.animation_data_create()
arm.animation_data.action = None

M = bpy.data.materials
SKIN = material(PFX + "Skin", srgb(*CFG["skin"]), 0.7, M['Skin'])
EYES = material(PFX + "Eyes", srgb(248, 246, 242), 0.3, M['Brown'])
IRIS = material(PFX + "Iris", srgb(*CFG["iris"]), 0.25)
PUPIL = material(PFX + "Pupil", srgb(26, 16, 10), 0.2)
SHINE = material(PFX + "EyeShine", srgb(255, 255, 255), 0.1)
BROWS = material(PFX + "Brows", srgb(*CFG["brows"]), 0.9, M['Hair_Brown'])
TOPM = material(PFX + CFG["top_name"], srgb(*CFG["top"]), 0.85, M['White'])      # the T-shirt becomes the robe / tunic
LEGM = material(PFX + CFG["legs_name"], srgb(*CFG["legs"]), 0.8, M['Orange'])    # the trousers
SHOES = material(PFX + "Shoes", srgb(*CFG["shoes"]), 0.6, M['Grey'])
HIJAB = material(PFX + "Hijab", srgb(*CFG["hijab"]), 0.9)
TRIM = material(PFX + "Trim", srgb(*CFG["trim"]), 0.6) if CFG["trim"] else None
GLASSES = material(PFX + "Glasses", srgb(28, 28, 32), 0.3) if CFG["glasses"] else None
LINER = material(PFX + "Liner", srgb(30, 22, 20), 0.5)
BLUSH = material(PFX + "Blush", srgb(238, 150, 150), 0.8)
BLUSH.diffuse_color = srgb(236, 196, 184)
LIPS = material(PFX + "Lips", srgb(168, 92, 90), 0.6)
HAIR = M['Hair_Blond']

status("Step 1: her face", "a softer nose and eyes, a little different from Nour")
hb.soften_nose(head, SKIN.name, amount=CFG["nose"])
hb.enlarge_eyes(head, EYES.name, *CFG["eyes"])
hb.subdivide(head, 1, crease_material_edges=(EYES.name, BROWS.name))
for _o in (body, legs, feet): hb.subdivide(_o, 1)
for _o in (body, head, legs, feet): hb.shade_smooth(_o)

if LIVE_MODE:
    shading('SOLID')
    _sh = view3d()[1].spaces.active.shading
    _sh.light = 'STUDIO'; _sh.color_type = 'MATERIAL'; _sh.show_cavity = True; _sh.cavity_type = 'WORLD'
frame([body, head, legs, feet], 'FRONT')
status("Step 1 done: the base model", "next: the hijab")

#%% 2 hijab
status("Step 2: the hijab - measuring her head", "a snug, smooth one-piece scarf, a little longer over the chest")
hm = head.data
hmats = [m.name for m in hm.materials]
hv = [head.matrix_world @ v.co for v in hm.vertices]
SKULL = Vector((0.0, -0.055, 1.68))
HAIR_SHRINK = 0.87
hair_vids = set()
skin_polys, hull_head_polys = [], []
for p in hm.polygons:
    name = hmats[p.material_index]
    if name == HAIR.name:
        if p.center.y > -0.10:
            hull_head_polys.append(list(p.vertices)); hair_vids.update(p.vertices)
    else:
        skin_polys.append(list(p.vertices)); hull_head_polys.append(list(p.vertices))


def shrink(v):
    d = v - SKULL
    return SKULL + Vector((d.x * HAIR_SHRINK, d.y * HAIR_SHRINK, d.z * 0.80))


hv_hull = [shrink(v) if i in hair_vids else v for i, v in enumerate(hv)]
bmv = [body.matrix_world @ v.co for v in body.data.vertices]
torso_polys = [list(p.vertices) for p in body.data.polygons if abs(p.center.x) < 0.15]
BVH_HULL = BVHTree.FromPolygons(hv_hull + bmv, hull_head_polys + [[i + len(hv) for i in p] for p in torso_polys])
BVH_SKIN = BVHTree.FromPolygons(hv, skin_polys)
BVH_TORSO = BVHTree.FromPolygons(bmv, [list(p.vertices) for p in body.data.polygons if abs(p.center.x) < 0.26])

C = Vector((0.0, -0.045, 1.675))
UP = Vector((0, 0, 1))
NT, NA, NS = 72, 48, 140
A_MAX = math.radians(172)
FACE_ZC, FACE_RX, FACE_RZ, FACE_N = 1.656, 0.079, 0.094, 2.4
HEM_BASE = CFG["hem_base"]


def hdir(th):
    return Vector((math.sin(th), -math.cos(th), 0.0))


def zbottom(th):        # the hem: lowest on the chest, a little higher at the back, highest over the shoulders
    return HEM_BASE - 0.03 * math.cos(th) - 0.05 * math.cos(2 * th)


def face_shape(z):
    return (FACE_RX, FACE_RZ, FACE_N) if z >= FACE_ZC else (0.074, 0.088, 1.9)


def face_e(p):
    rx, rz, n = face_shape(p.z)
    return (abs(p.x) / rx) ** n + (abs(p.z - FACE_ZC) / rz) ** n


def cast(bvh, d):
    hit = bvh.ray_cast(C + d * 1.2, -d, 1.2)
    return (hit[0] - C).length if hit[0] is not None else None


def convex_chain(pts):
    pts = sorted(set(pts))
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0: lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0: upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def ray_poly(hull, a):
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
        sag = 0.12 + 0.38 * smoothstep(1.67, 1.60, zh) * smoothstep(1.43, 1.51, zh)
        R[t][j] = rh_hull - sag * max(0.0, rh_hull - rr) + 0.009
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


R = smooth_field(R, 5, 4)
for _ in range(2):
    AE = [sum((1, 4, 6, 4, 1)[i] * AE[(t + i - 2) % NT] for i in range(5)) / 16.0 for t in range(NT)]

P = [[None] * NA for _ in range(NT)]
for t in range(NT):
    th = 2 * math.pi * t / NT
    h = hdir(th)
    for j in range(NA):
        a = AE[t] * j / (NA - 1)
        d = h * math.sin(a) + UP * math.cos(a)
        r = R[t][j]
        p = C + d * r
        if p.y < C.y + 0.02 and RS[t][j] is not None:
            w = 1.0 - smoothstep(1.0, 1.8, face_e(p))
            if w > 0: r = r + (RS[t][j] + 0.008 - r) * w
        P[t][j] = C + d * r

_top = sum((P[t][0] for t in range(NT)), Vector()) / NT
for t in range(NT): P[t][0] = _top.copy()
for j in (1, 2, 3):
    _avg_r = sum(((P[t][j] - C).length for t in range(NT))) / NT
    _k = (0.75, 0.5, 0.25)[j - 1]
    for t in range(NT):
        d = (P[t][j] - C); r0 = d.length
        P[t][j] = C + d.normalized() * (r0 + (_avg_r - r0) * _k)

# texture coordinates for a printed (floral) scarf: around = meridian index (8 repeats, no seam), down = distance
# along the cloth from the crown (one repeat per 11 cm), so the print is not stretched over the shoulders
U_REP, V_LEN = 8.0, 0.11
S = [[0.0] * NA for _ in range(NT)]
for t in range(NT):
    for j in range(1, NA):
        S[t][j] = S[t][j - 1] + (P[t][j] - P[t][j - 1]).length

status("Step 2: the hijab - shaping the scarf", "one smooth surface from the crown to the chest")
bm = bmesh.new()
uvl = bm.loops.layers.uv.new("UVMap")
pole = bm.verts.new(P[0][0])
G = [[None] * NA for _ in range(NT)]
for t in range(NT):
    for j in range(1, NA):
        G[t][j] = bm.verts.new(P[t][j])


def uv_of(t, j):
    return (U_REP * t / NT, S[t % NT][j] / V_LEN)


for t in range(NT):
    t2 = (t + 1) % NT
    f = bm.faces.new((pole, G[t][1], G[t2][1]))
    for loop, uv in zip(f.loops, ((U_REP * (t + 0.5) / NT, 0.0), uv_of(t, 1), uv_of(t + 1, 1))):
        loop[uvl].uv = uv
    for j in range(1, NA - 1):
        f = bm.faces.new((G[t][j], G[t][j + 1], G[t2][j + 1], G[t2][j]))
        for loop, uv in zip(f.loops, (uv_of(t, j), uv_of(t, j + 1), uv_of(t + 1, j + 1), uv_of(t + 1, j))):
            loop[uvl].uv = uv
bm.verts.ensure_lookup_table()
cut = [f for f in bm.faces if f.calc_center_median().y < C.y and face_e(f.calc_center_median()) < 1.0]
bmesh.ops.delete(bm, geom=cut, context='FACES_ONLY')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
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


relax(5, 0.4, rimset)
push_out(0.016)
relax(2, 0.3, rimset)
push_out(0.016)
hem = [v for v in bm.verts if v.is_boundary and v not in rimset]
for _ in range(3):
    new = {}
    for v in hem:
        nb = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
        if len(nb) == 2:
            new[v] = v.co.lerp((nb[0].co + nb[1].co) * 0.5, 0.5)
    for v, co in new.items(): v.co = co
bm.normal_update()
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
f0 = max(bm.faces, key=lambda f: f.calc_center_median().z)
if f0.normal.z < 0:
    for f in bm.faces: f.normal_flip()
hijab = new_object(PFX + "Hijab", bm, [HIJAB])

frame([hijab, head], 'FRONT', zoom_out=2)
orbit(-35, 8)
status("Step 2 done: the hijab", "the hair under it goes in step 3")

#%% 3 face
status("Step 3: her face", "eyes, a soft smile, rosy cheeks" + (", her glasses" if CFG["glasses"] else ""))
eye_vs = [hv[i] for p in hm.polygons if hmats[p.material_index] == EYES.name for i in p.vertices]
right_eye = [v for v in eye_vs if v.x > 0]
xs = sorted(v.x for v in right_eye)
ex0, ex1 = xs[0], xs[-1]


def eye_top(x):
    near = [v for v in right_eye if abs(v.x - x) < 0.006]
    return max(v.z for v in near) if near else None


fd = bmesh.new()
BVH_FACE = BVHTree.FromPolygons(hv, [list(p.vertices) for p in hm.polygons if hmats[p.material_index] != HAIR.name])


def on_face(x, z, lift=0.0012, bvh=None):
    hit = (bvh or BVH_SKIN).ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
    y = hit[0].y - lift if hit[0] is not None else -0.16
    return fd.verts.new((x, y, z))


if CFG["liner"] > 0:                                         # a thin liner with a small wing
    k = CFG["liner"]
    for side in (1.0, -1.0):
        N = 7
        lower, upper = [], []
        for i in range(N):
            x = ex0 + (ex1 - ex0) * (0.25 + 0.75 * i / (N - 1))
            zt = eye_top(x) or 1.70
            th = 0.0010 + 0.0024 * k * (i / (N - 1)) ** 1.5
            lower.append(on_face(side * x, zt - 0.0008, 0.0016, BVH_FACE))
            upper.append(on_face(side * x, zt + th, 0.0016, BVH_FACE))
        for i in range(N - 1):
            q = (lower[i], lower[i + 1], upper[i + 1], upper[i])
            fd.faces.new(q if side > 0 else tuple(reversed(q)))
        tip = on_face(side * (ex1 + 0.0085 * k), (eye_top(ex1) or 1.70) + 0.0062 * k, 0.0016, BVH_FACE)
        tri = (lower[-1], tip, upper[-1])
        fd.faces.new(tri if side > 0 else tuple(reversed(tri)))
smile_lo, smile_hi = [], []
for i in range(9):
    u = -1.0 + 2.0 * i / 8
    x = 0.017 * u
    z = 1.6015 + 0.0034 * u * u
    th = 0.0019 * (1.0 - 0.55 * u * u)
    smile_lo.append(on_face(x, z - th * 0.5, 0.0013, BVH_FACE))
    smile_hi.append(on_face(x, z + th * 0.5, 0.0013, BVH_FACE))
for i in range(8):
    fd.faces.new((smile_lo[i], smile_lo[i + 1], smile_hi[i + 1], smile_hi[i])).material_index = 1
faced = new_object(PFX + "FaceDetails", fd, [LINER, LIPS])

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
blush = new_object(PFX + "Blush", bl, [BLUSH])

glasses = None
if CFG["glasses"]:                                           # thin dark frames: two rounded lenses, a bridge, temples
    ez = [v.z for v in right_eye]
    ecx, ecz = (ex0 + ex1) / 2, (min(ez) + max(ez)) / 2
    ghw = (ex1 - ex0) / 2 + 0.0085
    ghh = (max(ez) - min(ez)) / 2 + 0.0085
    ghw = min(ghw, ecx - 0.0085)                             # the lenses never meet over the nose

    def face_y(x, z):
        hit = BVH_FACE.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
        return hit[0].y if hit[0] is not None else None

    ring2d = []
    for k in range(32):
        a = 2 * math.pi * k / 32
        c, s = math.cos(a), math.sin(a)
        ring2d.append((ecx + ghw * math.copysign(abs(c) ** 0.6, c), ecz + ghh * math.copysign(abs(s) ** 0.6, s)))
    ys = [face_y(x, z) for x, z in ring2d] + [face_y(0.0, ecz + ghh * 0.5)]
    plane_y = min(y for y in ys if y is not None) - 0.0045
    gb = bmesh.new()
    rad = 0.0011
    for side in (1.0, -1.0):
        tube(gb, [Vector((side * x, plane_y, z)) for x, z in ring2d], True, rad)
        xo = ecx + ghw
        ys_side = face_y(0.073, ecz + ghh * 0.3)
        y_end = (ys_side if ys_side is not None else -0.08) + 0.014
        tube(gb, [Vector((side * xo, plane_y, ecz + ghh * 0.35)),
                  Vector((side * (xo + 0.010), plane_y + 0.006, ecz + ghh * 0.38)),
                  Vector((side * 0.080, y_end - 0.010, ecz + ghh * 0.42)),
                  Vector((side * 0.083, y_end, ecz + ghh * 0.45))], False, rad * 0.9)
    xin = ecx - ghw
    tube(gb, [Vector((xin, plane_y, ecz + ghh * 0.30)), Vector((xin * 0.45, plane_y - 0.0012, ecz + ghh * 0.48)),
              Vector((0.0, plane_y - 0.0016, ecz + ghh * 0.52)), Vector((-xin * 0.45, plane_y - 0.0012, ecz + ghh * 0.48)),
              Vector((-xin, plane_y, ecz + ghh * 0.30))], False, rad)
    bmesh.ops.recalc_face_normals(gb, faces=gb.faces)
    glasses = new_object(PFX + "Glasses", gb, [GLASSES])

bmh = bmesh.new(); bmh.from_mesh(hm)
hi = hmats.index(HAIR.name)
si_ = hmats.index(SKIN.name)


def hidden(f):
    c = f.calc_center_median()
    return face_e(c) > 1.35 or c.y > -0.04


gone = [f for f in bmh.faces if f.material_index == hi or (f.material_index == si_ and hidden(f))]
bmesh.ops.delete(bmh, geom=gone, context='FACES')
bmh.to_mesh(hm); bmh.free()
for i, m in enumerate(hm.materials):
    if m and m.name == HAIR.name:
        hm.materials.pop(index=i); break
eyed = hb.eye_details(head, EYES.name, PFX + "EyeDetails", (IRIS, PUPIL, SHINE), arm, iris_r=0.0098, pupil_r=0.0043)

frame([head], 'FRONT', zoom_out=1)
status("Step 3 done: her face", "next: the " + CFG["top_name"].lower())

#%% 4 outfit top
status(f"Step 4: the {CFG['top_name'].lower()} - long sleeves to the wrists", "and what she wears on her legs and feet")
bmb = bmesh.new(); bmb.from_mesh(body.data)                  # clean straight lines at the cuffs
for sx in (0.572, -0.572, 0.546, -0.546):
    bmesh.ops.bisect_plane(bmb, geom=bmb.verts[:] + bmb.edges[:] + bmb.faces[:], plane_co=(sx, 0, 0), plane_no=(1, 0, 0))
bmb.to_mesh(body.data); bmb.free()
print("sleeves", reassign(body, SKIN, TOPM, lambda c: abs(c.x) < 0.572))
if CFG["cuff_trim"]:
    print("cuffs", reassign(body, TOPM, TRIM, lambda c: 0.546 < abs(c.x) < 0.572))
print("ankles", reassign(feet, SKIN, LEGM, lambda c: True))
for _o in (body, legs, feet): drop_unused_slots(_o)
body.data.update()

legs_w = [legs.matrix_world @ v.co for v in legs.data.vertices]
if OUTFIT == "mai":                                          # straight trousers: the lower legs widened into tubes
    status("Step 4: straight trousers", "the lower legs widen into straight tubes below the knee")
    ZS = [0.005 * k for k in range(0, 221)]
    axis = {}
    for side in (1, -1):
        for z in ZS:
            sel = [p for p in legs_w if (p.x > 0) == (side > 0) and abs(p.z - z) < 0.012]
            if len(sel) < 4: continue
            cx = sum(p.x for p in sel) / len(sel); cy = sum(p.y for p in sel) / len(sel)
            axis[(side, z)] = (cx, cy, max(math.hypot(p.x - cx, p.y - cy) for p in sel))

    def ax_at(side, z):
        zk = min(ZS, key=lambda q: abs(q - z) if (side, q) in axis else 9)
        return axis[(side, zk)]

    _calf = sorted(axis[k][2] for k in axis if 0.25 <= k[1] <= 0.45)
    R_STRAIGHT = _calf[len(_calf) // 2] + 0.010                # the calf, plus room: a straight, not a wide, leg

    def straighten(obj, ramp):
        for v in obj.data.vertices:
            co = obj.matrix_world @ v.co
            b = ramp(co.z)
            if b <= 0: continue
            side = 1 if co.x > 0 else -1
            cx, cy, _ = ax_at(side, max(co.z, 0.16))
            d = Vector((co.x - cx, co.y - cy, 0.0)); r = d.length
            if r < 1e-5: continue
            r2 = r + (max(r, R_STRAIGHT) - r) * b
            v.co = obj.matrix_world.inverted() @ (Vector((cx, cy, co.z)) + d.normalized() * r2)
        obj.data.update()

    for v in legs.data.vertices:                             # the thighs under the tunic, a little slimmer (hidden)
        co = legs.matrix_world @ v.co
        k = 0.10 * smoothstep(0.50, 0.60, co.z) * smoothstep(1.04, 0.92, co.z)
        if k <= 0: continue
        cx, cy, _ = ax_at(1 if co.x > 0 else -1, co.z)
        v.co = legs.matrix_world.inverted() @ Vector((cx + (co.x - cx) * (1 - k), cy + (co.y - cy) * (1 - k), co.z))
    straighten(legs, lambda z: smoothstep(0.62, 0.48, z))
    # the high-top shoes: their upper part becomes the trouser hem, so she wears low grey shoes under straight trousers
    print("trouser hems", reassign(feet, SHOES, LEGM, lambda c: c.z > 0.105))
    straighten(feet, lambda z: smoothstep(0.095, 0.12, z))
    print("straight trousers radius", round(R_STRAIGHT, 4))

frame([body, legs, feet], 'FRONT', zoom_out=1)
status(f"Step 4 done: sleeves" + (", cuffs" if CFG["cuff_trim"] else "") + (", trousers" if OUTFIT == "mai" else ""),
       f"next: the long {CFG['top_name'].lower()}")

#%% 5 robe
status(f"Step 5: the long {CFG['top_name'].lower()}", "loose from the bust down, soft folds, " +
       ("to the ankles" if OUTFIT == "abaya" else "to below the knee"))
feet_w = [feet.matrix_world @ v.co for v in feet.data.vertices]
bmv = [body.matrix_world @ v.co for v in body.data.vertices]
legs_w = [legs.matrix_world @ v.co for v in legs.data.vertices]
CY = -0.05
ENV_Z0, ENV_DZ, ENV_NZ, ENV_NT = 1.40, 0.02, 70, 180
_pts = [(p.x, p.y, p.z) for p in legs_w + feet_w] + [(p.x, p.y, p.z) for p in bmv if abs(p.x) < 0.2 and p.z < 1.40]
ENV = []
for k in range(ENV_NZ):
    z = ENV_Z0 - ENV_DZ * k
    hw = 0.035 if z < 1.17 else 0.02
    band = [(x, y) for (x, y, zz) in _pts if abs(zz - z) <= hw]
    row = []
    for t in range(ENV_NT):
        th = 2 * math.pi * t / ENV_NT
        s, c = math.sin(th), -math.cos(th)
        row.append(max((x * s + (y - CY) * c) for x, y in band) if band else 0.0)
    ENV.append(row)
HANG = CFG["hang_from"]
for k in range(1, ENV_NZ):                                   # below the bust the cloth hangs: it never tucks back in
    if ENV_Z0 - ENV_DZ * k <= HANG:
        ENV[k] = [max(a, b) for a, b in zip(ENV[k], ENV[k - 1])]
for _ in range(3):
    ENV = [[(row[(t - 1) % ENV_NT] + 2 * row[t] + row[(t + 1) % ENV_NT]) / 4.0 for t in range(ENV_NT)] for row in ENV]
for _ in range(2):
    ENV = [ENV[0]] + [[max(ENV[k][t], (ENV[k - 1][t] + 2 * ENV[k][t] + ENV[k + 1][t]) / 4.0) for t in range(ENV_NT)]
                      for k in range(1, ENV_NZ - 1)] + [ENV[-1]]


def env_at(th, z):
    fk = (ENV_Z0 - z) / ENV_DZ
    k0 = max(0, min(ENV_NZ - 2, int(math.floor(fk)))); wk = max(0.0, min(1.0, fk - k0))
    ft = (th % (2 * math.pi)) / (2 * math.pi) * ENV_NT
    t0 = int(math.floor(ft)) % ENV_NT; wt = ft - math.floor(ft); t1 = (t0 + 1) % ENV_NT
    a = ENV[k0][t0] * (1 - wt) + ENV[k0][t1] * wt
    b = ENV[k0 + 1][t0] * (1 - wt) + ENV[k0 + 1][t1] * wt
    return a * (1 - wk) + b * wk


_front_v = bmv + legs_w
_front_p = [list(p.vertices) for p in body.data.polygons if abs(p.center.x) < 0.2 and p.center.z < 1.47] + \
           [[i + len(bmv) for i in p.vertices] for p in legs.data.polygons if p.center.z > 1.0]
BVH_WAIST = BVHTree.FromPolygons(_front_v, _front_p)


def surface_r(th, z):
    h = hdir(th)
    o = Vector((h.x * 0.6, CY + h.y * 0.6, z))
    hit = BVH_WAIST.ray_cast(o, Vector((-h.x, -h.y, 0.0)), 0.6)
    if hit[0] is None: return None
    return math.hypot(hit[0].x, hit[0].y - CY)


SK_TOP, SK_HEM = CFG["sk_top"], CFG["sk_hem"]
FLARE, NF, FAMP = CFG["flare"], CFG["folds"], CFG["fold_amp"]


def flare(z):
    t = max(0.0, (HANG - z) / (HANG - SK_HEM))
    return FLARE * t ** 1.3


def fold_amp(z):
    return FAMP * smoothstep(SK_TOP - 0.08, SK_HEM + 0.15, z) ** 1.2


def robe_r(th, z):
    r = env_at(th, z) + CFG["ease"] * smoothstep(SK_TOP - 0.05, 1.0, z) + 0.004 * (1 - smoothstep(SK_TOP - 0.05, 1.0, z)) + flare(z)
    w = smoothstep(SK_TOP, SK_TOP - 0.12, z)                  # the top rings lie on her body (no shelf)
    rs = surface_r(th, z)
    if rs is not None and w < 1.0:
        r = (rs + 0.0015) * (1 - w) + max(r, rs + 0.0015) * w
    return r + fold_amp(z) * (0.5 + 0.5 * math.cos(NF * th))


NU = 120
NZK = max(16, int(round((SK_TOP - SK_HEM) / 0.028)))
sk = bmesh.new()
suv = sk.loops.layers.uv.new("UVMap")
ringv = []
for j in range(NZK):
    z = SK_TOP - (SK_TOP - SK_HEM) * j / (NZK - 1)
    row = []
    for i in range(NU):
        th = 2 * math.pi * i / NU
        r = robe_r(th, z)
        zz = z - (0.006 * (1 - math.cos(th)) * 0.5 if j == NZK - 1 else 0.0)     # the hem a touch longer at the back
        h = hdir(th)
        row.append(sk.verts.new((h.x * r, CY + h.y * r, zz)))
    ringv.append(row)
mats_robe = [TOPM] + ([TRIM] if TRIM else [])
for j in range(NZK - 1):
    for i in range(NU):
        i2 = (i + 1) % NU
        f = sk.faces.new((ringv[j][i], ringv[j][i2], ringv[j + 1][i2], ringv[j + 1][i]))
        if TRIM and j == NZK - 2: f.material_index = 1           # a band of trim along the hem
        for loop, (u, v) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
            loop[suv].uv = (u / NU * 12.0, -v * 0.3)
face_out(sk, sk.faces, lambda c: Vector((c.x, c.y - CY, 0.0)))
robe = new_object(PFX + CFG["top_name"] + "Skirt", sk, mats_robe)

frame([body, robe, legs, feet], 'FRONT', zoom_out=1)
orbit(-30, 5)
status(f"Step 5 done: the {CFG['top_name'].lower()}", "next: skinning everything to her skeleton")

#%% 7 skinning
status("Step 7: attaching the new clothes to her skeleton", "so they move with every animation")
_bverts = [v.co.copy() for v in body.data.vertices]
_bpolys = [list(p.vertices) for p in body.data.polygons]
_bbvh = BVHTree.FromPolygons(_bverts, _bpolys)
_gname = {g.index: g.name for g in body.vertex_groups}
_ARM = ("arm", "hand", "fist", "wrist", "elbow", "palm", "finger", "thumb", "index", "middle", "ring", "pinky", "shoulder")


def body_weights_at(co, mode="exact"):
    loc, nrm, fi, dist = _bbvh.find_nearest(co)
    if loc is None: return {}
    vids = _bpolys[fi]
    bary = poly_3d_calc([_bverts[i] for i in vids], loc)
    out = {}
    for vi, bw in zip(vids, bary):
        for ge in body.data.vertices[vi].groups:
            n = _gname.get(ge.group)
            if not n: continue
            ln = n.lower()
            if mode == "exact": k = 1.0
            elif mode == "drape":
                k = 1.0 if "shoulder" in ln else 0.7 if "upperarm" in ln else 0.0 if any(w in ln for w in _ARM) else 1.0
            else: k = 0.0 if any(w in ln for w in _ARM) else 1.0
            if k <= 0.0: continue
            out[n] = out.get(n, 0.0) + bw * ge.weight * k
    tot = sum(out.values())
    return {k: v / tot for k, v in out.items()} if tot > 1e-6 else {}


def lower_weights(co, idx=-1):
    """The robe / tunic: the torso's own weights at the top, then the hips and (more and more toward the hem) the
    thigh and shin on the same side, blended across the front and back so the cloth stretches instead of splitting."""
    z = co.z
    t = smoothstep(1.13, 0.99, z)
    out = {}
    if t < 1.0:
        for k, v in body_weights_at(co, "exact").items(): out[k] = out.get(k, 0.0) + v * (1 - t)
    if t > 0.0:
        L = 0.90 * smoothstep(1.05, 0.78, z)
        sL = smoothstep(-0.08, 0.08, co.x)
        lw = 0.50 * smoothstep(0.62, 0.22, z)
        rule = {"Hips": 1.0 - L,
                "UpperLeg.L": L * sL * (1 - lw), "LowerLeg.L": L * sL * lw,
                "UpperLeg.R": L * (1 - sL) * (1 - lw), "LowerLeg.R": L * (1 - sL) * lw}
        for k, v in rule.items(): out[k] = out.get(k, 0.0) + v * t
    tot = sum(out.values())
    return {k: v / tot for k, v in out.items() if v > 1e-4}


def hijab_weights(co, idx=-1):
    t = max(0.0, min(1.0, (co.z - 1.47) / (1.62 - 1.47)))
    hd = smoothstep(0.45, 1.0, t); ch = 1.0 - smoothstep(0.0, 0.55, t)
    nk = max(0.0, 1.0 - hd - ch)
    rule = {"Head": hd, "Neck": nk, "Chest": ch}
    s = smoothstep(0.35, 0.8, t)
    if s >= 0.999: return rule
    bw = body_weights_at(co, "drape")
    if not bw: return rule
    out = {k: v * s for k, v in rule.items()}
    for k, v in bw.items(): out[k] = out.get(k, 0.0) + v * (1.0 - s)
    return out


def bind(obj, weight_fn):
    for md in list(obj.modifiers):
        if md.type == 'ARMATURE': obj.modifiers.remove(md)
    obj.vertex_groups.clear()
    obj.parent = arm
    mod = obj.modifiers.new("Armature", 'ARMATURE'); mod.object = arm
    groups = {}
    for v in obj.data.vertices:
        for bone, w in weight_fn(v.co, v.index).items():
            if w <= 1e-4: continue
            g = groups.get(bone) or obj.vertex_groups.new(name=bone)
            groups[bone] = g
            g.add([v.index], w, 'REPLACE')


def solidify(obj, thickness):
    sol = obj.modifiers.new("Solidify", 'SOLIDIFY')
    sol.thickness = thickness; sol.offset = -1.0; sol.use_rim = True; sol.use_even_offset = False
    sol.use_quality_normals = True
    with bpy.context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.modifier_move_to_index(modifier="Solidify", index=0)
        bpy.ops.object.modifier_apply(modifier="Solidify")


for o, th in ((hijab, 0.0045), (robe, 0.004)):
    solidify(o, th)
bind(hijab, hijab_weights)
bind(faced, lambda co, i: {"Head": 1.0})
bind(blush, lambda co, i: {"Head": 1.0})
if glasses: bind(glasses, lambda co, i: {"Head": 1.0})
bind(robe, lower_weights)

for o in (hijab, faced, blush, robe):
    for p in o.data.polygons: p.use_smooth = True
for o in (hijab, robe):
    bmx = bmesh.new(); bmx.from_mesh(o.data)
    for e in bmx.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(55): e.smooth = False
    bmx.to_mesh(o.data); bmx.free()

body.name = body.data.name = PFX + "Body"; head.name = head.data.name = PFX + "Head"
legs.name = legs.data.name = PFX + "Legs"; feet.name = feet.data.name = PFX + "Feet"
frame([body, head, legs, feet, robe, hijab], 'FRONT')
status("Step 7 done: everything is attached to the skeleton", "next: a walking test")

#%% 8 walk test
status("Step 8: walking test", "watch the hijab and the long " + CFG["top_name"].lower() + " move with her")


def play(action_name, frame_no=None):
    arm.data.pose_position = 'POSE'
    a_ = bpy.data.actions.get(action_name)
    if arm.animation_data is None: arm.animation_data_create()
    arm.animation_data.action = a_
    try:
        if a_.slots: arm.animation_data.action_slot = a_.slots[0]
    except Exception: pass
    scn = bpy.context.scene
    fr = a_.frame_range
    scn.frame_start, scn.frame_end = int(fr[0]), int(fr[1])
    if frame_no is not None: scn.frame_set(frame_no)
    return scn


scn = play("Walk", 6)
redraw()
print("walk frames", scn.frame_start, scn.frame_end)

#%% 9 export
status(f"Saving and exporting {CFG['out']} for Unity", OUT_FBX)
try:
    bpy.ops.screen.animation_cancel(restore_frame=False)
except Exception: pass
if arm.animation_data is None: arm.animation_data_create()
_idle = bpy.data.actions.get("Idle")
arm.animation_data.action = _idle
try:
    if _idle.slots: arm.animation_data.action_slot = _idle.slots[0]
except Exception: pass
bpy.context.scene.frame_set(1)
arm.data.pose_position = 'REST'
os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, copy=True)
for o in bpy.data.objects:
    o.hide_set(False)
bpy.ops.object.select_all(action='DESELECT')
for o in bpy.data.objects:
    if o.type in ('MESH', 'ARMATURE') and o.name != 'LiveCam': o.select_set(True)
print("exporting", sorted(o.name for o in bpy.context.selected_objects))
arm.data.pose_position = 'POSE'
bpy.ops.export_scene.fbx(filepath=OUT_FBX, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=True,
                         bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                         mesh_smooth_type='FACE', axis_forward='-Z', axis_up='Y',
                         primary_bone_axis='Y', secondary_bone_axis='X', use_armature_deform_only=False,
                         path_mode='AUTO')
arm.data.pose_position = 'REST'
if LIVE_MODE: arm.hide_set(True)
print("EXPORTED", OUT_FBX)
status(f"{CFG['out']} saved and exported", "Unity picks her up on the next rebuild")
