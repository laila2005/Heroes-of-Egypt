"""
Nour v2: the player hero as a hijabi student in a modest street outfit, built from the Quaternius "Casual" woman.

  * a smooth, snug one-piece hijab: wraps the head, frames the face, falls over the neck, shoulders and chest
    (no separate hanging end, no layered folds)
  * a long open coat (to mid-calf) with long sleeves, her top showing in front between the lapels
  * a long plisse (pleated) skirt to the ankles, black tights, white sneakers
  * fair skin, brown eyes, winged eyeliner, a beauty mark on her right cheek, rosy cheeks, a small smile

Steps are split at '#%%' lines so the build can be watched live in Blender (Tools/blender_live.py):
    python Tools/live_send.py Tools/build_nour_v2.py --steps [--from N --to M]
or run headless (builds everything and exports):
    blender -b --python Tools/build_nour_v2.py

Material names (Unity's HeroLookBuilder.DressNour maps them): Nour_Skin, Nour_Eyes, Nour_Iris, Nour_Pupil,
Nour_EyeShine, Nour_Brows, Nour_Hijab, Nour_Coat, Nour_Top, Nour_Skirt, Nour_Tights, Nour_Sneakers, Nour_Liner,
Nour_Blush, Nour_Lips.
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

SRC = ROOT + "/HeroesOfEgypt/Assets/_Project/ThirdParty/Quaternius/UltimateModularWomen/Animated/Casual.fbx"
OUT_FBX = ROOT + "/HeroesOfEgypt/Assets/_Project/Art/Characters/Nour_Hijabi.fbx"
OUT_BLEND = ROOT + "/Blender/Nour_Hijabi.blend"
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
    """Flip the faces whose normal points away from `want(face_centre)` (a direction)."""
    bm.normal_update()
    back = [f for f in faces if f.normal.dot(want(f.calc_center_median())) < 0]
    if back: bmesh.ops.reverse_faces(bm, faces=back)


status("ready: building Nour v2", "smooth hijab, long coat, long plisse skirt")
print("setup ok, live =", LIVE_MODE)

#%% 1 base model
status("Step 1: the base model (Quaternius 'Casual' woman)", "keeping only the animations the game uses")
clear_scene()
bpy.ops.import_scene.fbx(filepath=SRC)
arm = bpy.data.objects['CharacterArmature']
arm.data.pose_position = 'REST'
arm.data.display_type = 'STICK'
if LIVE_MODE: arm.hide_set(True)                  # the bones would hide her; they still drive the meshes
body = bpy.data.objects['Casual_Body']; head = bpy.data.objects['Casual_Head']
legs = bpy.data.objects['Casual_Legs']; feet = bpy.data.objects['Casual_Feet']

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
SKIN = material("Nour_Skin", srgb(242, 212, 194), 0.7, M['Skin'])
EYES = material("Nour_Eyes", srgb(248, 246, 242), 0.3, M['Brown'])
IRIS = material("Nour_Iris", srgb(112, 68, 38), 0.25)
PUPIL = material("Nour_Pupil", srgb(26, 16, 10), 0.2)
SHINE = material("Nour_EyeShine", srgb(255, 255, 255), 0.1)
BROWS = material("Nour_Brows", srgb(66, 44, 33), 0.9, M['Hair_Brown'])
COAT = material("Nour_Coat", srgb(58, 56, 62), 0.85, M['White'])          # the T-shirt becomes the coat
TIGHTS = material("Nour_Tights", srgb(30, 30, 34), 0.8, M['Orange'])      # the trousers become black tights
SNEAK = material("Nour_Sneakers", srgb(244, 244, 240), 0.6, M['Grey'])
TOP = material("Nour_Top", srgb(236, 229, 216), 0.9)
SKIRT = material("Nour_Skirt", srgb(26, 26, 30), 0.75)
HIJAB = material("Nour_Hijab", srgb(240, 238, 234), 0.9)
LINER = material("Nour_Liner", srgb(30, 22, 20), 0.5)
BLUSH = material("Nour_Blush", srgb(238, 150, 150), 0.8)
BLUSH.diffuse_color = srgb(240, 182, 170)           # viewport only (Unity fades it with a soft round texture)
LIPS = material("Nour_Lips", srgb(176, 88, 90), 0.6)
HAIR = M['Hair_Blond']

status("Step 1: a softer stylised face", "smaller nose, bigger eyes, smoother surfaces")
hb.soften_nose(head, SKIN.name, amount=0.45)
hb.enlarge_eyes(head, EYES.name, 1.22, 1.32)
hb.subdivide(head, 1, crease_material_edges=(EYES.name, BROWS.name))
for _o in (body, legs, feet): hb.subdivide(_o, 1)
for _o in (body, head, legs, feet): hb.shade_smooth(_o)

if LIVE_MODE:                                     # solid shading with the material colours: instant on this GPU
    shading('SOLID')
    _sh = view3d()[1].spaces.active.shading
    _sh.light = 'STUDIO'; _sh.color_type = 'MATERIAL'; _sh.show_cavity = True; _sh.cavity_type = 'WORLD'
frame([body, head, legs, feet], 'FRONT')
status("Step 1 done: the base model", "next: the hijab")

#%% 2 hijab
status("Step 2: the hijab - measuring her head", "a snug, smooth one-piece scarf")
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


def hdir(th):
    return Vector((math.sin(th), -math.cos(th), 0.0))


def zbottom(th):        # the hem: lowest on the chest, a little higher at the back, highest over the shoulders
    return 1.39 - 0.03 * math.cos(th) - 0.05 * math.cos(2 * th)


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
        sag = 0.12 + 0.38 * smoothstep(1.67, 1.60, zh) * smoothstep(1.43, 1.51, zh)   # dips in under the chin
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
        if p.y < C.y + 0.02 and RS[t][j] is not None:          # hug the face around the opening
            w = 1.0 - smoothstep(1.0, 1.8, face_e(p))
            if w > 0: r = r + (RS[t][j] + 0.008 - r) * w
        P[t][j] = C + d * r

# a round crown: every meridian starts at the same top point, and the first rings are evened out around it
_top = sum((P[t][0] for t in range(NT)), Vector()) / NT
for t in range(NT): P[t][0] = _top.copy()
for j in (1, 2, 3):
    _avg_r = sum(((P[t][j] - C).length for t in range(NT))) / NT
    _k = (0.75, 0.5, 0.25)[j - 1]
    for t in range(NT):
        d = (P[t][j] - C); r0 = d.length
        P[t][j] = C + d.normalized() * (r0 + (_avg_r - r0) * _k)

status("Step 2: the hijab - shaping the scarf", "one smooth surface from the crown to the chest")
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
cut = [f for f in bm.faces if f.calc_center_median().y < C.y and face_e(f.calc_center_median()) < 1.0]
bmesh.ops.delete(bm, geom=cut, context='FACES_ONLY')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
rim = [v for v in bm.verts if v.is_boundary and v.co.z > 1.5]
for v in rim:                                               # the face opening: a clean oval just off the skin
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
push_out(0.018)            # the scarf is 4.5 mm thick (inward): keep air between it and the coat's shoulders
relax(2, 0.3, rimset)
push_out(0.018)
# smooth the hem line itself (boundary below the face) so it reads as one clean curve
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
hijab = new_object("Nour_Hijab", bm, [HIJAB])
hme = hijab.data
uvl = hme.uv_layers.new(name="UVMap")
for poly in hme.polygons:
    for li in poly.loop_indices:
        co = hme.vertices[hme.loops[li].vertex_index].co
        rel = co - C
        uvl.data[li].uv = ((math.atan2(rel.x, -rel.y) / (2 * math.pi) + 0.5) * 6.0, (co.z - 1.3) * 10.0)

frame([hijab, head], 'FRONT', zoom_out=2)
orbit(-35, 8)
status("Step 2 done: the hijab", "the hair still shows through for now - it goes in step 3")

#%% 3 face
status("Step 3: her face - eyeliner, beauty mark, blush, smile", "and the hair under the scarf is removed")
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


for side in (1.0, -1.0):                                    # winged liner on both eyes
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
mx, mz, mr = -0.047, 1.641, 0.0029                          # beauty mark on her right cheek (the model's -x side)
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
for i in range(8):
    fd.faces.new((smile_lo[i], smile_lo[i + 1], smile_hi[i + 1], smile_hi[i])).material_index = 1
faced = new_object("Nour_FaceDetails", fd, [LINER, LIPS])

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
blush = new_object("Nour_Blush", bl, [BLUSH])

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
eyed = hb.eye_details(head, EYES.name, "Nour_EyeDetails", (IRIS, PUPIL, SHINE), arm, iris_r=0.0100, pupil_r=0.0044)

frame([head], 'FRONT', zoom_out=1)
status("Step 3 done: her face", "next: the coat")

#%% 4 coat top
status("Step 4: the coat - long sleeves, and her top showing in front", "coat: dark charcoal   top: cream")
print("sleeves", reassign(body, SKIN, COAT, lambda c: abs(c.x) < 0.572))      # arms to the wrists (and the neck)
legs_w = [legs.matrix_world @ v.co for v in legs.data.vertices]
feet_w = [feet.matrix_world @ v.co for v in feet.data.vertices]
bmv = [body.matrix_world @ v.co for v in body.data.vertices]
_front_v = bmv + legs_w
_front_p = [list(p.vertices) for p in body.data.polygons if abs(p.center.x) < 0.2 and p.center.z < 1.47] + \
           [[i + len(bmv) for i in p.vertices] for p in legs.data.polygons if p.center.z > 1.0]
BVH_FRONT = BVHTree.FromPolygons(_front_v, _front_p)


def front_y(x, z, bvh=None):
    hit = (bvh or BVH_FRONT).ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
    return hit[0].y if hit[0] is not None else None


COAT_TOP, COAT_HEM = 1.28, 0.36


def gap(z):                     # half-width of the coat's open front
    return 0.040 if z >= COAT_TOP else 0.040 + 0.040 * (COAT_TOP - z) / (COAT_TOP - COAT_HEM)


# her top, between the lapels: the torso's own front, cut along two clean vertical lines and recoloured, so it moves
# exactly with her (a separate panel lags behind the torso when she twists)
TOP_W = 0.046
bmb = bmesh.new(); bmb.from_mesh(body.data)
for sx in (TOP_W, -TOP_W):
    bmesh.ops.bisect_plane(bmb, geom=bmb.verts[:] + bmb.edges[:] + bmb.faces[:], plane_co=(sx, 0, 0), plane_no=(1, 0, 0))
bmb.to_mesh(body.data); bmb.free()
print("top", reassign(body, COAT, TOP, lambda c: abs(c.x) < TOP_W and c.y < -0.05 and 1.08 < c.z < 1.46))
body.data.update()

# lapels: two raised bands along the opening, widening toward the chest
lp = bmesh.new()
for side in (1.0, -1.0):
    NL = 10
    inner, outer = [], []
    for j in range(NL):
        z = 1.27 + (1.43 - 1.27) * j / (NL - 1)
        wl = 0.013 + 0.014 * (z - 1.27) / 0.16
        x0 = gap(z) - 0.002; x1 = x0 + wl
        for x, lst in ((x0, inner), (x1, outer)):
            y = front_y(side * x, z)
            lst.append(lp.verts.new((side * x, (y if y is not None else -0.15) - 0.0045, z)))
    for j in range(NL - 1):
        lp.faces.new((inner[j], outer[j], outer[j + 1], inner[j + 1]))
face_out(lp, lp.faces, lambda c: Vector((0, -1, 0)))
lapels = new_object("Nour_Lapels", lp, [COAT])

frame([body, lapels], 'FRONT', zoom_out=1)
status("Step 4 done: coat sleeves, top and lapels", "next: the long plisse skirt")

#%% 5 skirt
status("Step 5: a long plisse skirt, to the ankles", "black, finely pleated, with black tights and white sneakers")
print("ankles", reassign(feet, SKIN, TIGHTS, lambda c: True))
CY = -0.05
ENV_Z0, ENV_DZ, ENV_NZ, ENV_NT = 1.40, 0.02, 66, 180
_pts = [(p.x, p.y, p.z) for p in legs_w + feet_w] + [(p.x, p.y, p.z) for p in bmv if abs(p.x) < 0.2 and p.z < 1.40]
ENV = []
for k in range(ENV_NZ):
    z = ENV_Z0 - ENV_DZ * k
    hw = 0.035 if z < 1.17 else 0.02                    # narrow at the waist: no shelf where the coat starts
    band = [(x, y) for (x, y, zz) in _pts if abs(zz - z) <= hw]
    row = []
    for t in range(ENV_NT):
        th = 2 * math.pi * t / ENV_NT
        s, c = math.sin(th), -math.cos(th)
        row.append(max((x * s + (y - CY) * c) for x, y in band) if band else 0.0)
    ENV.append(row)
for k in range(1, ENV_NZ):                                   # below the hips the cloth hangs: never tucks back in
    if ENV_Z0 - ENV_DZ * k <= 1.0:
        ENV[k] = [max(a, b) for a, b in zip(ENV[k], ENV[k - 1])]
for _ in range(3):
    ENV = [[(row[(t - 1) % ENV_NT] + 2 * row[t] + row[(t + 1) % ENV_NT]) / 4.0 for t in range(ENV_NT)] for row in ENV]
for _ in range(2):                                           # and smooth down the body, never inward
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


SKIRT_TOP, SKIRT_HEM = 1.15, 0.13


def flare(z):
    return 0.0 if z >= 1.0 else 0.12 * ((1.0 - z) / (1.0 - SKIRT_HEM)) ** 1.25


def skirt_base(th, z):
    return env_at(th, z) + (0.006 if z > 1.12 else 0.010) + flare(z)


def pleat_amp(z):
    return 0.002 + 0.0062 * smoothstep(1.12, 0.30, z)


NP = 52                          # pleats around (each pleat: an outer fold and an inner fold)
NU = 2 * NP
NZK = 36
sk = bmesh.new()
ringv = []
for j in range(NZK):
    z = SKIRT_TOP - (SKIRT_TOP - SKIRT_HEM) * j / (NZK - 1)
    if j == NZK - 1:
        pass
    row = []
    for i in range(NU):
        th = 2 * math.pi * i / NU
        r = skirt_base(th, z) + (pleat_amp(z) if i % 2 == 0 else -pleat_amp(z))
        zz = z - (0.006 * math.cos(th * 2) if j == NZK - 1 else 0.0)       # a soft wave along the hem
        h = hdir(th)
        row.append(sk.verts.new((h.x * r, CY + h.y * r, zz)))
    ringv.append(row)
for j in range(NZK - 1):
    for i in range(NU):
        i2 = (i + 1) % NU
        sk.faces.new((ringv[j][i], ringv[j][i2], ringv[j + 1][i2], ringv[j + 1][i]))
face_out(sk, sk.faces, lambda c: Vector((c.x, c.y - CY, 0.0)))
for e in sk.edges:                                           # crisp pleat folds
    a, b = e.verts
    if abs(a.co.z - b.co.z) > 1e-5 and len(e.link_faces) == 2:
        e.smooth = False
skirt = new_object("Nour_Skirt", sk, [SKIRT])

frame([skirt, legs, feet], 'FRONT', zoom_out=1)
status("Step 5 done: the plisse skirt", "next: the coat's long panels")

#%% 6 coat panels
status("Step 6: the coat's long panels, open in front, down to mid-calf", "over the skirt, following its flare")
NZC, NUC = 32, 84
BVH_WAIST = BVHTree.FromPolygons(_front_v, _front_p)


def surface_r(th, z):
    """Distance from the axis to the torso / hips surface in direction th at height z."""
    h = hdir(th)
    o = Vector((h.x * 0.6, CY + h.y * 0.6, z))
    hit = BVH_WAIST.ray_cast(o, Vector((-h.x, -h.y, 0.0)), 0.6)
    if hit[0] is None: return None
    return math.hypot(hit[0].x, hit[0].y - CY)


cp = bmesh.new()
crow = []
for j in range(NZC):
    z = COAT_TOP - (COAT_TOP - COAT_HEM) * j / (NZC - 1)

    def r_coat(th, z=z):
        off = 0.003 + 0.009 * smoothstep(COAT_TOP, 1.10, z)
        r = env_at(th, z) + off
        if z <= SKIRT_TOP:
            r = max(r, skirt_base(th, z) + pleat_amp(z) + 0.016)
        w = smoothstep(COAT_TOP, COAT_TOP - 0.10, z)
        if w < 1.0:
            rs = surface_r(th, z)
            if rs is not None:
                r = (rs + 0.0015) * (1 - w) + max(r, rs + 0.0015) * w
        return r

    th0 = 0.2
    for _ in range(6):                                      # the opening's edge: where x = gap(z)
        th0 = math.asin(min(0.95, gap(z) / max(0.05, r_coat(th0))))
    row = []
    for i in range(NUC + 1):
        th = th0 + (2 * math.pi - 2 * th0) * i / NUC
        r = r_coat(th)
        h = hdir(th)
        zz = z - (0.008 * (1 - math.cos(th)) * 0.5 if j == NZC - 1 else 0.0)  # hem a touch longer at the back
        row.append(cp.verts.new((h.x * r, CY + h.y * r, zz)))
    crow.append(row)
for j in range(NZC - 1):
    for i in range(NUC):
        cp.faces.new((crow[j][i], crow[j][i + 1], crow[j + 1][i + 1], crow[j + 1][i]))
face_out(cp, cp.faces, lambda c: Vector((c.x, c.y - CY, 0.0)))
coat = new_object("Nour_CoatPanels", cp, [COAT])

frame([body, coat, skirt, feet], 'FRONT', zoom_out=1)
orbit(-30, 5)
status("Step 6 done: the coat", "next: skinning everything to her skeleton")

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
            elif mode == "drape":                         # cloth over the shoulders: follows them, not the arm swing
                k = 1.0 if "shoulder" in ln else 0.7 if "upperarm" in ln else 0.0 if any(w in ln for w in _ARM) else 1.0
            else: k = 0.0 if any(w in ln for w in _ARM) else 1.0
            if k <= 0.0: continue
            out[n] = out.get(n, 0.0) + bw * ge.weight * k
    tot = sum(out.values())
    return {k: v / tot for k, v in out.items()} if tot > 1e-6 else {}


def lower_weights(co, idx=-1):
    """Skirt and coat panels: the torso's weights at the waist, then the hips and (more and more toward the hem) the
    thigh on the same side, blended across the front and back so the cloth stretches instead of splitting."""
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


for o, th in ((hijab, 0.0045), (skirt, 0.003), (coat, 0.004), (lapels, 0.002)):
    solidify(o, th)
bind(hijab, hijab_weights)
bind(faced, lambda co, i: {"Head": 1.0})
bind(blush, lambda co, i: {"Head": 1.0})
bind(lapels, lambda co, i: body_weights_at(co, "exact"))
bind(skirt, lower_weights)
bind(coat, lower_weights)

for o in (hijab, faced, blush, lapels, coat):
    for p in o.data.polygons: p.use_smooth = True
for o in (hijab, coat, lapels):
    bmx = bmesh.new(); bmx.from_mesh(o.data)
    for e in bmx.edges:
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(55): e.smooth = False
    bmx.to_mesh(o.data); bmx.free()

body.name = body.data.name = "Nour_Body"; head.name = head.data.name = "Nour_Head"
legs.name = legs.data.name = "Nour_Legs"; feet.name = feet.data.name = "Nour_Feet"
frame([body, head, legs, feet, coat, skirt, hijab], 'FRONT')
status("Step 7 done: everything is attached to the skeleton", "next: a walking test")

#%% 8 walk test
status("Step 8: walking test", "watch the hijab, coat and skirt move with her")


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
status("Saving Nour v2 and exporting her for Unity", OUT_FBX)
try:
    bpy.ops.screen.animation_cancel(restore_frame=False)
except Exception: pass
if arm.animation_data is None: arm.animation_data_create()
_idle = bpy.data.actions.get("Idle")              # the exporter bakes every action, but needs one assigned
arm.animation_data.action = _idle
try:
    if _idle.slots: arm.animation_data.action_slot = _idle.slots[0]
except Exception: pass
bpy.context.scene.frame_set(1)
arm.data.pose_position = 'REST'
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, copy=True)
for o in bpy.data.objects:                          # hidden objects can't be selected (the live view hides the bones)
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
status("Nour v2 saved and exported", "Unity picks her up on the next rebuild")
