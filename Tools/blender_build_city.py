"""Build a greybox city in Blender from a layout JSON made by osm_to_layout.py.

Run headless:
  blender --background --factory-startup --python blender_build_city.py -- <layout.json> <out.blend> <out.glb> [preview.png]

Creates collections: Ground, Roads, Bridges, Buildings_OSM, Buildings_Filler, Mosques, Parks.
Units are metres, Z up (glTF export converts to Unity's Y up).
"""
import bpy, bmesh, json, math, os, random, re, sys
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
LAYOUT, OUT_BLEND, OUT_GLB = argv[0], argv[1], argv[2]
PREVIEW = argv[3] if len(argv) > 3 else None
random.seed(11)

data = json.load(open(LAYOUT, encoding="utf-8"))

# ---------- clean scene ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene["origin_lat"] = data["origin"]["lat"]
scene["origin_lon"] = data["origin"]["lon"]
scene["attribution"] = data["attribution"]


def coll(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def mat(name, rgb, rough=0.85, emit=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*emit, 1)
        bsdf.inputs["Emission Strength"].default_value = 2.0
    m.diffuse_color = (*rgb, 1)   # used by the Workbench preview
    return m


M = {
    "ground": mat("Ground_Sand", (0.62, 0.55, 0.43)),
    "asphalt": mat("Road_Asphalt", (0.09, 0.09, 0.10), 0.95),
    "lane": mat("Road_Pedestrian", (0.55, 0.50, 0.44)),
    "foot": mat("Road_Footway", (0.70, 0.66, 0.58)),
    "bridge": mat("Bridge_Concrete", (0.45, 0.45, 0.47)),
    "park": mat("Park_Green", (0.20, 0.38, 0.16)),
    "mosque": mat("Mosque_Stone", (0.90, 0.86, 0.76)),
    "dome": mat("Mosque_Dome", (0.35, 0.55, 0.45), 0.4),
    "light": mat("Lantern_Glow", (1.0, 0.75, 0.35), 0.5, emit=(1.0, 0.6, 0.2)),
}
# old-Cairo plaster / stone tones and Downtown cream tones
OLD_TONES = [(0.72, 0.60, 0.45), (0.66, 0.53, 0.40), (0.78, 0.68, 0.52), (0.60, 0.48, 0.36), (0.80, 0.72, 0.58)]
DT_TONES = [(0.84, 0.78, 0.66), (0.76, 0.72, 0.64), (0.88, 0.82, 0.70), (0.70, 0.66, 0.60)]
MODERN_TONES = [(0.35, 0.5, 0.58), (0.92, 0.9, 0.86), (0.78, 0.79, 0.8)]       # glass tower, modern apartments, commercial
TONE_MATS = ([mat(f"Bld_Old_{i}", c) for i, c in enumerate(OLD_TONES)] + [mat(f"Bld_Downtown_{i}", c) for i, c in enumerate(DT_TONES)]
             + [mat(f"Bld_Modern_{i}", c) for i, c in enumerate(MODERN_TONES)])
N_OLD = len(OLD_TONES)
N_DT = len(DT_TONES)
MODERN0 = N_OLD + N_DT


def pick_facade(cx, h):
    """Which facade style a building gets: tall -> mostly modern Cairo; Downtown -> belle-epoque; Islamic Cairo -> old styles."""
    downtown = cx < DOWNTOWN_X
    if h >= 24.0 and random.random() < 0.75:
        return MODERN0 + random.choice([0, 1, 1, 2])                  # apartments most common, then glass/commercial
    if downtown:
        if random.random() < 0.12:
            return MODERN0 + random.choice([1, 2])                    # some newer infill blocks in Downtown
        return N_OLD + random.randrange(0, N_DT)
    # old city: plaster styles + exposed red brick (index 2); the taller newer blocks are mostly brick
    if h >= 18.0 and random.random() < 0.65:
        return 2
    return random.choice([0, 0, 1, 1, 2, 2, 3, 4])

C = {n: coll(n) for n in ("Ground", "Roads", "Bridges", "Buildings_OSM", "Buildings_Filler", "Mosques", "Parks")}


def new_obj(name, bm, collection, materials):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    for m in materials:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    return ob


# ---------- extent / ground ----------
allx = [p[0] for b in data["buildings"] for p in b["pts"]] + [p[0] for r in data["roads"] for p in r["pts"]]
ally = [p[1] for b in data["buildings"] for p in b["pts"]] + [p[1] for r in data["roads"] for p in r["pts"]]
minx, maxx, miny, maxy = min(allx) - 50, max(allx) + 50, min(ally) - 50, max(ally) + 50
bm = bmesh.new()
# a grid of ~50 m tiles (one huge quad upsets Unity's physics: "triangles larger than 500 units")
TILE_G = 50.0
nx, ny = max(1, int((maxx - minx) / TILE_G) + 1), max(1, int((maxy - miny) / TILE_G) + 1)
grid = [[bm.verts.new((minx + (maxx - minx) * i / nx, miny + (maxy - miny) * j / ny, -0.05)) for j in range(ny + 1)] for i in range(nx + 1)]
for i in range(nx):
    for j in range(ny):
        bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
new_obj("Ground", bm, C["Ground"], [M["ground"]])

# ---------- buildings (merged per tile to keep object count low) ----------
TILE = 250.0
DOWNTOWN_X = -230.0   # ~ lon 31.2496 relative to origin: west of this = Downtown tones


def extrude(bm, pts, h, mat_index, base=0.0):
    try:
        bottom = [bm.verts.new((x, y, base)) for x, y in pts]
        f = bm.faces.new(bottom)
    except ValueError:
        return
    f.material_index = mat_index
    f.normal_flip()  # bottom faces down
    res = bmesh.ops.extrude_face_region(bm, geom=[f])
    top_verts = [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=top_verts, vec=(0, 0, h))
    for face in [e for e in res["geom"] if isinstance(e, bmesh.types.BMFace)]:
        face.material_index = mat_index


tiles = {}
# Islamic Cairo monuments that have real 3D models in the project (placed in Unity at these footprints)
MODEL_SITES = set()      # (the available monument scans are partial captures, so the greybox mosques stay)
mosque_bm, dome_bm = bmesh.new(), bmesh.new()
for b in data["buildings"]:
    pts = [tuple(p) for p in b["pts"]]
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    if b["kind"] == "mosque":
        name = b.get("name", "")
        if name in MODEL_SITES:
            # a real 3D model stands here (placed by the Unity builder): leave a paved forecourt, no greybox block
            pave = bmesh.new() if False else None
            try:
                f = mosque_bm.faces.new([mosque_bm.verts.new((x, y, 0.06)) for x, y in pts])
            except ValueError:
                pass
            continue
        area = abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1])) / 2)
        if re.search(r"church|cathedral|synagogue|kanisa|\u0643\u0646\u064a\u0633\u0629", name, re.I):
            # churches and the synagogue: stone buildings, no dome or minaret
            extrude(mosque_bm, pts, max(b["h"], 16.0), 0)
            continue
        h = max(b["h"], 18.0 if area > 2500 else 16.0)
        extrude(mosque_bm, pts, h, 0)
        # dome at the centre and a minaret at the first corner (greybox stand-ins)
        r = max(3.0, min(9.0, math.sqrt(area) * 0.25))
        bmesh.ops.create_uvsphere(dome_bm, u_segments=16, v_segments=8, radius=r,
                                  matrix=Matrix.Translation((cx, cy, h)))
        mx, my = pts[0]
        bmesh.ops.create_cone(mosque_bm, cap_ends=True, segments=8, radius1=1.6, radius2=1.3, depth=h + 24,
                              matrix=Matrix.Translation((mx, my, (h + 24) / 2)))
        continue
    key = (int(math.floor(cx / TILE)), int(math.floor(cy / TILE)), b["osm"])
    if key not in tiles:
        tiles[key] = bmesh.new()
    tone = pick_facade(cx, b["h"])
    extrude(tiles[key], pts, b["h"], tone)

new_obj("Mosques", mosque_bm, C["Mosques"], [M["mosque"]])
new_obj("Mosque_Domes", dome_bm, C["Mosques"], [M["dome"]])
for (tx, ty, osm), tbm in tiles.items():
    name = f"Bld_{'OSM' if osm else 'Fill'}_{tx}_{ty}"
    new_obj(name, tbm, C["Buildings_OSM" if osm else "Buildings_Filler"], TONE_MATS)

# ---------- roads ----------
def ribbon(bm, pts, width, z, mat_index):
    half = width / 2.0
    pts = [Vector((p[0], p[1], 0)) for p in pts]
    left, right = [], []
    for i, p in enumerate(pts):
        a = pts[max(i - 1, 0)]; c = pts[min(i + 1, len(pts) - 1)]
        d = (c - a)
        if d.length < 1e-6:
            continue
        d.normalize()
        n = Vector((-d.y, d.x, 0)) * half
        left.append(bm.verts.new((p.x + n.x, p.y + n.y, z)))
        right.append(bm.verts.new((p.x - n.x, p.y - n.y, z)))
    for i in range(len(left) - 1):
        try:
            f = bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
            f.material_index = mat_index
        except ValueError:
            pass


# ---------- flyovers (Al-Azhar Bridge, 6th of October Bridge...) ----------
# OSM cuts a flyover into many short "bridge" ways. Join them into continuous chains, give each chain one smooth deck
# height, ramp down to the street only at the chain's free ends, and build it like a real concrete highway:
# box deck with an asphalt top and white edge lines, parapet walls, and piers with cap beams every ~24 m.
from collections import defaultdict

PAINT = mat("Road_Paint", (0.92, 0.92, 0.88), 0.6)
FRIEZE = mat("Bridge_Frieze", (0.85, 0.75, 0.6), 0.8)


def make_frieze_png(path):
    """The carved geometric band on modern Egyptian flyover parapets (EDECS-style): beige concrete with a chain of
    X-in-diamond motifs between two rails. 512 x 256 px = 2 m x 1 m (UVs are in metres)."""
    import numpy as np, os
    W, H = 512, 256
    u = np.arange(W)[None, :].repeat(H, 0).astype(float); v = np.arange(H)[:, None].repeat(W, 1).astype(float)
    base = np.array([0.80, 0.70, 0.56]); dark = np.array([0.60, 0.50, 0.38]); light = np.array([0.90, 0.81, 0.67])
    img = np.ones((H, W, 3)) * base
    noise = (np.random.default_rng(7).random((H, W)) - 0.5) * 0.04
    band = (v > 60) & (v < 196)
    x = u % 128 - 64; y = v - 128
    xmotif = band & (np.abs(x) < 52) & ((np.abs(x - y) < 7) | (np.abs(x + y) < 7))
    diamond = band & (np.abs(np.abs(x) + np.abs(y) - 58) < 5)
    rails = (np.abs(v - 60) < 5) | (np.abs(v - 196) < 5) | (np.abs(v - 24) < 3) | (np.abs(v - 232) < 3)
    seps = band & (np.abs(u % 128) < 3)
    img[xmotif | diamond | seps] = dark
    img[rails] = light
    shade = np.clip((np.abs(np.roll(xmotif.astype(float), 2, 0) - xmotif) * 0.08), 0, 1)
    img = np.clip(img + noise[..., None] - shade[..., None], 0, 1)
    rgba = np.concatenate([img, np.ones((H, W, 1))], 2)[::-1].reshape(-1)
    im = bpy.data.images.new("Bridge_Frieze_tex", W, H)
    im.pixels.foreach_set(rgba.astype(np.float32))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.filepath_raw = path; im.file_format = "PNG"; im.save()


make_frieze_png(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "HeroesOfEgypt", "Assets", "_Project", "Art", "Environment", "Facades", "Bridge_Frieze.png"))
DRIVE_BRIDGE = lambda r: r["bridge"] and not r["tunnel"] and r["type"] not in ("footway", "path", "steps", "cycleway", "pedestrian")


def node_key(p):
    return (round(p[0] / 2.0), round(p[1] / 2.0))


def bridge_chains(bridges):
    ends = defaultdict(list)
    for i, r in enumerate(bridges):
        ends[node_key(r["pts"][0])].append(i)
        ends[node_key(r["pts"][-1])].append(i)
    used, chains = set(), []
    for i, r in enumerate(bridges):
        if i in used:
            continue
        used.add(i)
        pts = [tuple(p) for p in r["pts"]]
        layers = [max(1, r["layer"])] * len(pts)
        width = r["w"]
        for direction in (1, 0):                                 # grow at the end, then at the start
            while True:
                k = node_key(pts[-1] if direction else pts[0])
                cand = [j for j in ends[k] if j not in used]
                if len(ends[k]) != 2 or len(cand) != 1:       # free end or a junction of several flyovers: stop
                    break
                j = cand[0]; used.add(j)
                q = [tuple(p) for p in bridges[j]["pts"]]
                if direction:
                    if node_key(q[0]) != k: q.reverse()
                    pts += q[1:]; layers += [max(1, bridges[j]["layer"])] * (len(q) - 1)
                else:
                    if node_key(q[-1]) != k: q.reverse()
                    pts = q[:-1] + pts; layers = [max(1, bridges[j]["layer"])] * (len(q) - 1) + layers
                width = max(width, bridges[j]["w"])
        free_start = len(ends[node_key(pts[0])]) == 1
        free_end = len(ends[node_key(pts[-1])]) == 1
        chains.append((pts, layers, width, free_start, free_end))
    return chains


def resample_chain(pts, layers, step=4.0):
    out, lay = [Vector((pts[0][0], pts[0][1], 0))], [layers[0]]
    for a, b, la in zip(pts, pts[1:], layers[1:]):
        A, B = Vector((a[0], a[1], 0)), Vector((b[0], b[1], 0))
        L = (B - A).length
        n = max(1, int(L // step))
        for k in range(1, n + 1):
            out.append(A.lerp(B, k / n)); lay.append(la)
    return out, lay


def build_flyover(bm, pts, layers, width, free_start, free_end):
    P, lay = resample_chain(pts, layers)
    if len(P) < 3:
        return
    cum = [0.0]
    for a, b in zip(P, P[1:]):
        cum.append(cum[-1] + (b - a).length)
    total = cum[-1]
    base = [7.5 * l for l in lay]
    # smooth the deck height along the chain (no steps where OSM layers change)
    zs = []
    for i, c in enumerate(cum):
        w = [base[j] for j in range(len(P)) if abs(cum[j] - c) <= 45.0]
        zs.append(sum(w) / len(w))
    ramp = min(90.0, total * 0.4)
    def smooth(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    for i, c in enumerate(cum):
        f = 1.0
        if free_start: f = min(f, smooth(c / ramp))
        if free_end: f = min(f, smooth((total - c) / ramp))
        zs[i] = max(0.12, zs[i] * f)

    half = width / 2.0 + 0.5
    DECK, PAR_H, PAR_W = 1.1, 0.95, 0.3
    L, R, N = [], [], []
    for i, p in enumerate(P):
        a = P[max(i - 1, 0)]; c = P[min(i + 1, len(P) - 1)]
        d = (c - a); d.z = 0
        if d.length < 1e-6:
            d = Vector((1, 0, 0))
        d.normalize()
        n = Vector((-d.y, d.x, 0))
        N.append(n)
        L.append(p + n * half); R.append(p - n * half)

    def v(x, z):
        return bm.verts.new((x.x, x.y, z))

    def face(vs, mi):
        try:
            f = bm.faces.new(vs); f.material_index = mi
        except ValueError:
            pass

    UP, DOWN = Vector((0, 0, 1)), Vector((0, 0, -1))

    # strips of vertices along the chain; want(i) = the direction the faces must look (outside of the solid)
    def strip(left, right, zl, zr, mi, want):
        A = [v(left[i], zl[i]) for i in range(len(P))]
        B = [v(right[i], zr[i]) for i in range(len(P))]
        for i in range(len(P) - 1):
            q = [A[i], B[i], B[i + 1], A[i + 1]]
            nrm = (q[1].co - q[0].co).cross(q[2].co - q[1].co)
            if nrm.length < 1e-9:
                nrm = (q[2].co - q[0].co).cross(q[3].co - q[1].co)
            if nrm.dot(want(i)) < 0:
                q.reverse()
            face(q, mi)

    top = [z for z in zs]
    bot = [max(-0.05, z - DECK) for z in zs]
    strip(L, R, top, top, 1, lambda i: UP)                            # asphalt driving surface
    strip(L, R, bot, bot, 0, lambda i: DOWN)                          # underside
    strip(L, L, top, bot, 0, lambda i: N[i])                          # side faces (box girder), facing out
    strip(R, R, bot, top, 0, lambda i: -N[i])
    # parapet walls on both edges: outer face, inner face (towards the road) and top
    ptop = [z + PAR_H for z in top]
    for E, out in ((L, 1), (R, -1)):
        inner = [E[i] - N[i] * (PAR_W * out) for i in range(len(P))]
        strip(E, E, ptop, top, 3, lambda i, o=out: N[i] * o)                     # carved frieze band, outside
        strip(inner, inner, top, ptop, 0, lambda i, o=out: -N[i] * o)
        strip(E, inner, ptop, ptop, 0, lambda i: UP)
    # white edge lines 0.6 m inside the parapets
    lz = [z + 0.02 for z in top]
    for sgn in (1, -1):
        a = [P[i] + N[i] * sgn * (half - 0.75) for i in range(len(P))]
        b = [P[i] + N[i] * sgn * (half - 0.6) for i in range(len(P))]
        strip(a, b, lz, lz, 2, lambda i: UP)
    # piers with cap beams every ~24 m where the deck is high enough
    nxt = 12.0
    for i, c in enumerate(cum):
        if c < nxt or zs[i] - DECK < 2.0:
            continue
        nxt = c + 24.0
        p, n = P[i], N[i]
        d = Vector((n.y, -n.x, 0))
        zb = zs[i] - DECK
        cap_h = 1.0
        col_top = zb - cap_h - 0.9
        r = min(1.15, max(0.75, width * 0.09))
        # fluted round column (24 ribs) like the papyrus-style piers of the new Egyptian flyovers
        ring = lambda z, rad: [bm.verts.new((p.x + math.cos(k * math.pi / 12) * rad * (1.0 if k % 2 == 0 else 0.9),
                                             p.y + math.sin(k * math.pi / 12) * rad * (1.0 if k % 2 == 0 else 0.9), z)) for k in range(24)]
        lo, hi = ring(0.0, r), ring(col_top, r)
        for k in range(24):
            try:
                bm.faces.new((lo[k], lo[(k + 1) % 24], hi[(k + 1) % 24], hi[k]))
            except ValueError:
                pass
        # flared capital
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r, radius2=r * 1.9, depth=0.9,
                              matrix=Matrix.Translation((p.x, p.y, col_top + 0.45)))
        # cap beam across the deck with a curved (tapered) underside
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((p.x, p.y, zb - cap_h / 2.0)) @ Matrix((
            (n.x * (half * 2 - 0.6), d.x * 1.6, 0, 0), (n.y * (half * 2 - 0.6), d.y * 1.6, 0, 0), (0, 0, cap_h, 0), (0, 0, 0, 1))))
        bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=(half - 0.3) * 0.75, radius2=(half - 0.3) * 1.35, depth=0.6,
                              matrix=Matrix.Translation((p.x, p.y, zb - cap_h - 0.3)) @ Matrix.Rotation(math.atan2(n.y, n.x) + math.pi / 4, 4, "Z") @ Matrix.Scale(1.0, 4))


road_bm, bridge_bm = bmesh.new(), bmesh.new()
ORDER = {"footway": 0.02, "path": 0.02, "steps": 0.02, "pedestrian": 0.03, "service": 0.04, "residential": 0.05,
         "living_street": 0.05, "unclassified": 0.05, "tertiary": 0.06, "tertiary_link": 0.06, "secondary": 0.07,
         "secondary_link": 0.07, "primary": 0.08, "primary_link": 0.08, "trunk": 0.09, "motorway": 0.09}
for r in data["roads"]:
    if r["tunnel"] or r["bridge"]:
        continue                                              # footbridges are left out; flyovers are built below
    mi = 2 if r["type"] in ("footway", "path", "steps") else 1 if r["type"] == "pedestrian" else 0
    ribbon(road_bm, r["pts"], r["w"], ORDER.get(r["type"], 0.05), mi)
chains = bridge_chains([r for r in data["roads"] if DRIVE_BRIDGE(r)])
for ch in chains:
    build_flyover(bridge_bm, *ch)
print("FLYOVERS", len(chains), "chains")
new_obj("Roads", road_bm, C["Roads"], [M["asphalt"], M["lane"], M["foot"]])
new_obj("Bridges_Elevated", bridge_bm, C["Bridges"], [M["bridge"], M["asphalt"], PAINT, FRIEZE])

# ---------- parks ----------
pbm = bmesh.new()
for p in data["parks"]:
    try:
        f = pbm.faces.new([pbm.verts.new((x, y, 0.01)) for x, y in p["pts"]])
        f.material_index = 0
    except ValueError:
        pass
new_obj("Parks", pbm, C["Parks"], [M["park"]])

# ---------- tidy normals, roofs, and UVs in metres ----------
# UVs are world metres: walls -> (distance along the wall, height above ground), flat faces -> (x, y).
# Unity materials then set tiling = 1 / (size of the texture in metres), e.g. facades (1/12, 1/24).
ROOF = mat("Roof_Concrete", (0.55, 0.53, 0.5))
building_colls = {C["Buildings_OSM"], C["Buildings_Filler"]}
for ob in scene.objects:
    if ob.type != "MESH":
        continue
    is_building = any(c in building_colls for c in ob.users_collection)
    roof_index = None
    if is_building:
        ob.data.materials.append(ROOF)
        roof_index = len(ob.data.materials) - 1
    bm = bmesh.new(); bm.from_mesh(ob.data)
    if not ob.name.startswith("Bridges"):          # flyover faces are oriented explicitly when built
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        if abs(n.z) > 0.7:
            if is_building and n.z > 0:
                f.material_index = roof_index
            for loop in f.loops:
                co = loop.vert.co
                loop[uv].uv = (co.x, co.y)
        else:
            t = Vector((-n.y, n.x, 0.0))
            if t.length < 1e-6:
                t = Vector((1.0, 0.0, 0.0))
            t.normalize()
            for loop in f.loops:
                co = loop.vert.co
                loop[uv].uv = (co.x * t.x + co.y * t.y, co.z)
    bm.to_mesh(ob.data); bm.free()

# ---------- camera + sun for previews ----------
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 3.0
sun.rotation_euler = (math.radians(50), 0, math.radians(-60))   # low golden-hour sun from the west
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
scene.collection.objects.link(cam)
cam.location = (650, -1250, 900)
target = Vector((150, 0, 0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 28
cam.data.clip_end = 10000
scene.camera = cam

bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("SAVED_BLEND", OUT_BLEND)

bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB", use_selection=False,
                          export_apply=True, export_lights=False, export_cameras=False)
print("EXPORTED_GLB", OUT_GLB)

if PREVIEW:
    try:
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        sh.light = "STUDIO"; sh.color_type = "MATERIAL"; sh.show_shadows = True; sh.show_cavity = True
        scene.render.resolution_x, scene.render.resolution_y = 1600, 900
        scene.render.filepath = PREVIEW
        bpy.ops.render.render(write_still=True)
        print("PREVIEW", PREVIEW)
    except Exception as e:  # headless GPU problems shouldn't lose the scene
        print("PREVIEW_FAILED", e)

stats = {ob.name: len(ob.data.polygons) for ob in scene.objects if ob.type == "MESH"}
print("OBJECTS", len(stats), "FACES", sum(stats.values()))
