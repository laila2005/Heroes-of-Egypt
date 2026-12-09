"""Build a NILE BOATS KIT for Heroes of Egypt (rental "jet cars", Nile speedboat, felucca, rental pontoon).

Run headless (re-runnable, overwrites only its own outputs):
  blender --background --factory-startup --python blender_build_nile_boats.py -- [project_root] [--norender]
          [--check=<dir>]   (optional: keep every preview view as its own PNG + backface-check renders in <dir>)

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/Boats/JetCar_Yellow|Red|Lime|Blue|Gold.glb   same mesh, 5 body paints
  HeroesOfEgypt/Assets/_Project/Art/Boats/Speedboat_Nile.glb                     7 m class runabout + outboard
  HeroesOfEgypt/Assets/_Project/Art/Boats/Felucca.glb                            10 m wooden hull, lateen rig
  HeroesOfEgypt/Assets/_Project/Art/Boats/NileDock_Rental.glb                    24 x 6 m floating rental pontoon
  HeroesOfEgypt/Assets/_Project/Art/Boats/nile_boats.json                        dimensions, seats, sign, moorings
  Blender/preview_nile_boats.png                                                 Cycles CPU preview over flat water

Orientation / origin (every model):
  BOW / NOSE faces Blender -Y (= Unity +Z after glTFast). Left / port = Blender +X (= Unity -X).
  Origin = ON THE WATERLINE: Blender z = 0 = Unity y = 0 = the water surface, centred on the hull (length + beam).
  Hulls go below z = 0 (draft in the JSON). Real metres.
Hierarchy in each .glb:  <Model> (empty) -> named child objects (see the JSON "objects" list), e.g. for a jet car
  Body, Hull, Wheels, Glass, Seats, Steering (Steering origin = wheel hub, rotate about the axis in the JSON).
Materials: Principled BSDF only (plain colour / metallic / roughness / emission; glass + water alpha BLEND,
  sail double sided). No textures, no text, no logos, no real brand shapes (generic hypercar-roadster body).
"""
import bpy, bmesh, math, os, sys, json, struct, tempfile, shutil
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
CHECK = next((a.split("=", 1)[1] for a in argv if a.startswith("--check=")), None)
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Boats")
OUT_JSON = os.path.join(OUT_DIR, "nile_boats.json")
PREVIEW = os.path.join(ROOT, "Blender", "preview_nile_boats.png")
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(os.path.dirname(PREVIEW), exist_ok=True)

TAU = 2 * math.pi
SHARP_ANGLE = math.radians(40)
OUTPUTS = []

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"


def fsync(p):
    with open(p, "r+b") as fh:
        fh.flush()
        os.fsync(fh.fileno())


# ------------------------------------------------------------------ small helpers
def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def lin(h):
    c = hexc(h)
    return tuple(float(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c)


def srgb_list(h):
    return [round(float(x), 3) for x in hexc(h)]


def pl(t, tab):
    """piecewise-linear lookup in a sorted [(t, value), ...] table"""
    if t <= tab[0][0]:
        return tab[0][1]
    for (t0, v0), (t1, v1) in zip(tab, tab[1:]):
        if t <= t1:
            return v0 + (v1 - v0) * ((t - t0) / (t1 - t0) if t1 > t0 else 0.0)
    return tab[-1][1]


def sstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def to_unity(p):
    """Blender (x, y, z) -> Unity local (glTFast mirrors X): (-x, z, -y)"""
    x, y, z = p
    return [round(-x + 0.0, 3), round(z + 0.0, 3), round(-y + 0.0, 3)]


def to_unity_dir(d):
    v = Vector((-d[0], d[2], -d[1])).normalized()
    return [round(c + 0.0, 3) for c in v]


# ------------------------------------------------------------------ materials (Principled BSDF only)
MATS, TILE, UVFN = {}, {}, {}


def mat(name, rgb=(0.8, 0.8, 0.8), rough=0.6, metal=0.0, alpha=1.0, emit=None, emit_strength=0.0, double=False):
    """rgb = linear colour"""
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        b = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            try:
                m.blend_method = "BLEND"
            except Exception:
                pass
        double = True
    m.use_backface_culling = not double
    m.diffuse_color = (*rgb, alpha)
    m.roughness = rough
    m.metallic = metal
    MATS[name] = m
    TILE[name] = 1.0
    return m


# jet car paints (metallic-ish)
PAINT_HEX = {"Yellow": "#f4b400", "Red": "#c8121c", "Lime": "#7fcf1e", "Blue": "#1d58d4", "Gold": "#c9a246"}
PAINTS = {k: mat("Paint_JetCar_" + k, lin(h), 0.24 if k == "Gold" else 0.28, 0.85 if k == "Gold" else 0.55)
          for k, h in PAINT_HEX.items()}
M_TRIM = mat("Trim_Black", lin("#111214"), 0.45)
M_INTERIOR = mat("Interior_Charcoal", lin("#2b2825"), 0.85)
M_INT_DASH = mat("Interior_Dash_Black", lin("#17181a"), 0.55)
M_UNDER = mat("Underbody_Dark", lin("#1b1c1d"), 0.9)
M_WELL = mat("WheelWell_Dark", lin("#121212"), 0.95)
M_GRILLE = mat("Grille_Mesh_Dark", lin("#0c0d0f"), 0.6)
M_HEAD = mat("Lamp_Headlight_LED", lin("#eef3f6"), 0.1, emit=(1.0, 1.0, 1.0), emit_strength=1.2)
M_TAIL = mat("Lamp_Tail_Red", lin("#c0121a"), 0.25, emit=(0.9, 0.05, 0.05), emit_strength=0.8)
M_DECKPAD = mat("Deck_NonSlip_Dark", lin("#25272a"), 0.95)
M_CHROME = mat("Chrome_Trim", lin("#d6d9db"), 0.15, 1.0)
M_MIRROR = mat("Mirror_Glass", lin("#aeb6bb"), 0.06, 1.0)
M_HULL_JC = mat("Hull_Gelcoat_Charcoal", lin("#2b2e31"), 0.4)
M_STEEL_DK = mat("Jet_Nozzle_Steel", lin("#5c6166"), 0.35, 0.8)
M_GLASS_JC = mat("Glass_Windscreen_Clear", lin("#bcd4e0"), 0.04, alpha=0.32)
M_LEATHER = mat("Leather_Cream", lin("#e6d6b0"), 0.6)
M_LEATHER2 = mat("Leather_Tan", lin("#c39a6a"), 0.6)
M_TYRE = mat("Tyre_Rubber", lin("#1a1a1a"), 0.86)
M_RIM = mat("Wheel_Rim_Gunmetal", lin("#2d3034"), 0.32, 0.75)
M_RIM_IN = mat("Wheel_Rim_Inner_Dark", lin("#141516"), 0.6, 0.3)
M_CALIPER = mat("Brake_Caliper_Red", lin("#c4161c"), 0.35)
M_STEER = mat("Steering_Leather_Black", lin("#161616"), 0.55)
M_STEER_HUB = mat("Steering_Hub_Dark", lin("#2a2c2f"), 0.4, 0.4)
M_STEER_SPOKE = mat("Steering_Spoke_Alu", lin("#9aa0a5"), 0.3, 0.9)
# speedboat
M_GEL = mat("Gelcoat_White", lin("#f1f2ee"), 0.3)
M_SB_STRIPE = mat("Hull_Stripe_Blue", lin("#1d4ea6"), 0.3)
M_SB_FLOOR = mat("Deck_NonSlip_Grey", lin("#b8bbbb"), 0.9)
M_RUBRAIL = mat("Rubrail_Grey", lin("#4f5458"), 0.5)
M_SB_DASH = mat("Console_Dash_Black", lin("#1a1b1d"), 0.5)
M_UPH_W = mat("Upholstery_White_Vinyl", lin("#ece8dd"), 0.55)
M_UPH_B = mat("Upholstery_Blue_Vinyl", lin("#2a5bab"), 0.55)
M_GLASS_SB = mat("Glass_Windscreen_Tint", lin("#9db5c3"), 0.04, alpha=0.40)
M_ENG_COWL = mat("Engine_Cowl_Graphite", lin("#2c2f33"), 0.35, 0.2)
M_ENG_LEG = mat("Engine_Leg_Grey", lin("#6b7075"), 0.4, 0.4)
M_PROP = mat("Propeller_Steel", lin("#b8bcc0"), 0.25, 1.0)
M_NAV_R = mat("Lamp_Nav_Red", lin("#d01818"), 0.3, emit=(1, 0.05, 0.05), emit_strength=0.8)
M_NAV_G = mat("Lamp_Nav_Green", lin("#16a83a"), 0.3, emit=(0.05, 1, 0.2), emit_strength=0.8)
# felucca
M_FL_WHITE = mat("Hull_Paint_White", lin("#eeebe2"), 0.55)
M_FL_BLUE = mat("Hull_Paint_Blue", lin("#2a6cb4"), 0.5)
M_FL_RED = mat("Hull_Stripe_Red", lin("#bf3326"), 0.5)
M_FL_YELLOW = mat("Hull_Stripe_Yellow", lin("#eec21b"), 0.5)
M_FL_GUNWALE = mat("Wood_Gunwale_Dark", lin("#6b4424"), 0.7)
M_FL_INT = mat("Wood_Hull_Interior", lin("#8e6036"), 0.8)
M_FL_FLOOR = mat("Wood_Floorboards", lin("#a6743f"), 0.8)
M_CUSH_R = mat("Cushion_Red", lin("#a62430"), 0.85)
M_CUSH_G = mat("Cushion_Green", lin("#2d7b4e"), 0.85)
M_FL_MAST = mat("Wood_Mast", lin("#9b6b3d"), 0.7)
M_FL_SPAR = mat("Wood_Spar", lin("#8a5c33"), 0.7)
M_SAIL = mat("Sail_Canvas_White", lin("#f4f1e6"), 0.8, double=True)
M_ROPE = mat("Rope_Hemp", lin("#cdb78f"), 0.9)
# dock
M_DECK_A = mat("Wood_Deck_A", lin("#a87446"), 0.85)
M_DECK_B = mat("Wood_Deck_B", lin("#9b693e"), 0.85)
M_DECK_C = mat("Wood_Deck_C", lin("#b27e4d"), 0.85)
M_FASCIA = mat("Wood_Fascia_Dark", lin("#6c482a"), 0.8)
M_FLOAT = mat("Float_HDPE_Blue", lin("#23527e"), 0.5)
M_FENDER = mat("Rubber_Fender_Black", lin("#161616"), 0.9)
M_RAIL = mat("Railing_Steel_White", lin("#e8e9e6"), 0.35, 0.3)
M_CLEAT = mat("Cleat_Galvanised", lin("#8c9196"), 0.35, 0.7)
M_KIOSK = mat("Kiosk_Wall_Cream", lin("#eadfc4"), 0.8)
M_KROOF = mat("Kiosk_Roof_White", lin("#f0f0ec"), 0.6)
M_KWIN = mat("Kiosk_Window_Dark", lin("#1d2730"), 0.12, 0.3)
M_KDOOR = mat("Kiosk_Door_Blue", lin("#2f5d8c"), 0.5)
M_WOOD = mat("Wood_Counter", lin("#8a5a32"), 0.65)
M_CAN_R = mat("Canopy_Stripe_Red", lin("#c62828"), 0.8, double=True)
M_CAN_W = mat("Canopy_Stripe_White", lin("#f4f2ec"), 0.8, double=True)
M_SIGN = mat("Sign_Board_Blank", lin("#f2efe6"), 0.6)
M_SIGNFRAME = mat("Sign_Frame_Dark", lin("#2a2c2e"), 0.5, 0.3)
M_ALU = mat("Gangway_Aluminium", lin("#a9adb0"), 0.35, 0.7)
M_PILE = mat("Pile_Steel_Dark", lin("#3a3f44"), 0.5, 0.5)
M_LAMPPOST = mat("Lamp_Post_Black", lin("#18191b"), 0.45, 0.4)
M_GLOBE = mat("Lamp_Globe_Warm", lin("#fff3d6"), 0.2, emit=(1.0, 0.9, 0.7), emit_strength=1.5)
M_LIFERING = mat("LifeRing_Orange", lin("#e8571e"), 0.6)


# ------------------------------------------------------------------ mesh builder (MB from the roadside/bus kits + loft/torus)
SIDES = {"-z": lambda a, b: [(a[0], a[1], a[2]), (a[0], b[1], a[2]), (b[0], b[1], a[2]), (b[0], a[1], a[2])],
         "+z": lambda a, b: [(a[0], a[1], b[2]), (b[0], a[1], b[2]), (b[0], b[1], b[2]), (a[0], b[1], b[2])],
         "-y": lambda a, b: [(a[0], a[1], a[2]), (b[0], a[1], a[2]), (b[0], a[1], b[2]), (a[0], a[1], b[2])],
         "+y": lambda a, b: [(b[0], b[1], a[2]), (a[0], b[1], a[2]), (a[0], b[1], b[2]), (b[0], b[1], b[2])],
         "-x": lambda a, b: [(a[0], b[1], a[2]), (a[0], a[1], a[2]), (a[0], a[1], b[2]), (a[0], b[1], b[2])],
         "+x": lambda a, b: [(b[0], a[1], a[2]), (b[0], b[1], a[2]), (b[0], b[1], b[2]), (b[0], a[1], b[2])]}
Ry = lambda a: Matrix.Rotation(a, 4, "Y")
Rx = lambda a: Matrix.Rotation(a, 4, "X")


def _dedupe(vs):
    out = []
    for v in vs:
        if not out or out[-1] is not v:
            out.append(v)
    while len(out) > 1 and out[0] is out[-1]:
        out.pop()
    return out


class MB:
    def __init__(self):
        self.bm = bmesh.new()
        self.uvl = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []
        self.fixed_uv = set()

    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def face(self, pts, m, uv=None, out=None, smooth=False):
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.mi(m)
        f.smooth = smooth
        if out is not None:
            f.normal_update()
            if f.normal.dot(Vector(out)) < 0:
                f.normal_flip()
                uv = None if uv is None else [uv[0]] + list(reversed(uv[1:]))
        if uv is not None:
            for l, t in zip(f.loops, uv):
                l[self.uvl].uv = t
            self.fixed_uv.add(f)
        return f

    def bmm(self, lo, hi, m, skip=(), M4=None):
        a = [min(p, q) for p, q in zip(lo, hi)]
        b = [max(p, q) for p, q in zip(lo, hi)]
        for k, fn in SIDES.items():
            if k in skip:
                continue
            pts = fn(a, b)
            if M4 is not None:
                pts = [M4 @ Vector(p) for p in pts]
            self.face(pts, m)

    def box(self, c, s, m, rot=None, skip=()):
        M4 = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4))
        h = [x / 2 for x in s]
        self.bmm((-h[0], -h[1], -h[2]), h, m, skip, M4=M4)

    def panel(self, c, w, h, facing, m, uv=(0, 0, 1, 1)):
        """flat quad, UV u left -> right / v bottom -> top as seen by a viewer looking at the face"""
        cx, cy, cz = c
        u0, v0, u1, v1 = uv
        if facing == "-y":
            pts = [(cx - w / 2, cy, cz - h / 2), (cx + w / 2, cy, cz - h / 2), (cx + w / 2, cy, cz + h / 2), (cx - w / 2, cy, cz + h / 2)]
        elif facing == "+y":
            pts = [(cx + w / 2, cy, cz - h / 2), (cx - w / 2, cy, cz - h / 2), (cx - w / 2, cy, cz + h / 2), (cx + w / 2, cy, cz + h / 2)]
        elif facing == "+x":
            pts = [(cx, cy - w / 2, cz - h / 2), (cx, cy + w / 2, cz - h / 2), (cx, cy + w / 2, cz + h / 2), (cx, cy - w / 2, cz + h / 2)]
        else:
            pts = [(cx, cy + w / 2, cz - h / 2), (cx, cy - w / 2, cz - h / 2), (cx, cy - w / 2, cz + h / 2), (cx, cy + w / 2, cz + h / 2)]
        return self.face(pts, m, uv=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

    def lathe(self, prof, segs, m, smooth=True, cap0=False, cap1=False, mtx=None, phase=0.0):
        """revolve (r, z) profile about local Z; profile going UP with r > 0 -> outward normals"""
        mtx = mtx if mtx is not None else Matrix.Identity(4)
        ms = m if isinstance(m, list) else [m] * (len(prof) - 1)
        rings = []
        for r, z in prof:
            if r < 1e-7:
                rings.append([self.bm.verts.new(mtx @ Vector((0, 0, z)))])
            else:
                rings.append([self.bm.verts.new(mtx @ Vector((r * math.cos(phase + TAU * i / segs),
                                                               r * math.sin(phase + TAU * i / segs), z)))
                              for i in range(segs)])
        for si, (A, B) in enumerate(zip(rings, rings[1:])):
            if len(A) == 1 and len(B) == 1:
                continue
            idx = self.mi(ms[si])
            for i in range(segs):
                j = (i + 1) % segs
                if len(A) == 1:
                    vs = (A[0], B[j], B[i])
                elif len(B) == 1:
                    vs = (A[i], A[j], B[0])
                else:
                    vs = (A[i], A[j], B[j], B[i])
                f = self.bm.faces.new(vs)
                f.material_index = idx
                f.smooth = smooth
        if cap0 and len(rings[0]) > 1:
            self.bm.faces.new(list(reversed(rings[0]))).material_index = self.mi(ms[0])
        if cap1 and len(rings[-1]) > 1:
            self.bm.faces.new(rings[-1]).material_index = self.mi(ms[-1])

    def cyl(self, p0, p1, r, segs, m, caps=True, smooth=True, r1=None):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.lathe([(r, 0), (r if r1 is None else r1, d.length)], segs, m, smooth, caps, caps,
                   mtx=Matrix.Translation(p0) @ rot)

    def sweep(self, pts, radius, sides, m, smooth=True, caps=True):
        """round tube along a 3D polyline (parallel-transported frames)"""
        pts = [Vector(p) for p in pts]
        n = len(pts)
        tans = [(pts[min(k + 1, n - 1)] - pts[max(k - 1, 0)]).normalized() for k in range(n)]
        t0 = tans[0]
        a = Vector((1, 0, 0)) if abs(t0.x) < 0.9 else Vector((0, 1, 0))
        nrm = t0.cross(a).normalized()
        rings = []
        for k in range(n):
            t = tans[k]
            nrm = (nrm - nrm.dot(t) * t).normalized()
            bi = t.cross(nrm)
            rings.append([self.bm.verts.new(pts[k] + radius * (math.cos(TAU * i / sides) * nrm +
                                                               math.sin(TAU * i / sides) * bi))
                          for i in range(sides)])
        idx = self.mi(m)
        for k in range(n - 1):
            A, B = rings[k], rings[k + 1]
            axis = (pts[k] + pts[k + 1]) / 2
            for i in range(sides):
                j = (i + 1) % sides
                f = self.bm.faces.new((A[i], A[j], B[j], B[i]))
                f.material_index = idx
                f.smooth = smooth
                f.normal_update()
                if f.normal.dot(f.calc_center_median() - axis) < 0:
                    f.normal_flip()
        if caps:
            for ring, s in ((rings[0], pts[0] - pts[1]), (rings[-1], pts[-1] - pts[-2])):
                f = self.bm.faces.new(ring)
                f.material_index = idx
                f.normal_update()
                if f.normal.dot(s) < 0:
                    f.normal_flip()

    def bar(self, p0, p1, w, t, m, side=(1, 0, 0)):
        """rectangular member between two points; width w along 'side', thickness t"""
        p0, p1 = Vector(p0), Vector(p1)
        z = (p1 - p0).normalized()
        x = Vector(side)
        x = (x - x.dot(z) * z)
        if x.length < 1e-6:
            x = Vector((0, 1, 0)) - Vector((0, 1, 0)).dot(z) * z
            if x.length < 1e-6:
                x = Vector((1, 0, 0)) - Vector((1, 0, 0)).dot(z) * z
        x.normalize()
        y = z.cross(x)
        rot = Matrix((x, y, z)).transposed().to_4x4()
        self.box((p0 + p1) / 2, (w, t, (p1 - p0).length), m, rot)

    def rbox(self, c, s, bevel, m, segs=1, rot=None):
        """box with chamfered edges"""
        M4 = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4)) @ Matrix.Diagonal((*s, 1))
        before = set(self.bm.faces)
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M4)
        verts = r["verts"]
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(self.bm, geom=edges + list(verts), offset=bevel, offset_type="OFFSET", segments=segs,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
        idx = self.mi(m)
        for f in set(self.bm.faces) - before:
            f.material_index = idx
            f.smooth = True

    def torus(self, R, r, segs, sides, m, mtx, smooth=True):
        """ring of radius R (tube r) in the local XZ plane, axis = local Y"""
        rings = []
        for i in range(segs):
            a = TAU * i / segs
            ca, sa = math.cos(a), math.sin(a)
            ring = []
            for k in range(sides):
                b = TAU * k / sides
                rr = R + r * math.cos(b)
                ring.append(self.bm.verts.new(mtx @ Vector((rr * ca, r * math.sin(b), rr * sa))))
            rings.append(ring)
        idx = self.mi(m)
        for i in range(segs):
            A, B = rings[i], rings[(i + 1) % segs]
            a = TAU * (i + 0.5) / segs
            cc = mtx @ Vector((R * math.cos(a), 0, R * math.sin(a)))
            for k in range(sides):
                l = (k + 1) % sides
                f = self.bm.faces.new((A[k], A[l], B[l], B[k]))
                f.material_index = idx
                f.smooth = smooth
                f.normal_update()
                if f.normal.dot(f.calc_center_median() - cc) < 0:
                    f.normal_flip()

    def loft(self, rings, matf, smooth=True, cap0=None, cap1=None):
        """rings: list (stations along +Y) of closed point lists of equal length, each ordered top-centre -> +X
        side -> bottom -> -X side (faces then point outward). Coincident points are welded, collapsed quads drop
        to triangles or vanish. matf(i, j) -> material between ring i..i+1, points j..j+1. cap0 / cap1 =
        material of the first (faces -Y) / last (faces +Y) ring cap, or None."""
        cache = {}

        def V(p):
            k = (round(p[0], 5) + 0.0, round(p[1], 5) + 0.0, round(p[2], 5) + 0.0)
            v = cache.get(k)
            if v is None:
                v = self.bm.verts.new(Vector(p))
                cache[k] = v
            return v

        R = [[V(p) for p in ring] for ring in rings]
        n = len(R[0])
        for i in range(len(R) - 1):
            A, B = R[i], R[i + 1]
            for j in range(n):
                k = (j + 1) % n
                q = _dedupe([A[j], A[k], B[k], B[j]])
                if len(q) < 3 or len(set(q)) != len(q):
                    continue
                if self.bm.faces.get(q) is not None:
                    continue
                try:
                    f = self.bm.faces.new(q)
                except ValueError:
                    continue
                f.material_index = self.mi(matf(i, j))
                f.smooth = smooth
        for ring, m, rev in ((R[0], cap0, True), (R[-1], cap1, False)):
            if m is None:
                continue
            vs = _dedupe(list(reversed(ring)) if rev else list(ring))
            if len(vs) >= 3 and len(set(vs)) == len(vs) and self.bm.faces.get(vs) is None:
                f = self.bm.faces.new(vs)
                f.material_index = self.mi(m)
                f.smooth = False

    def finish(self, name, parent=None):
        bm = self.bm
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context="VERTS")
        ngons = [f for f in bm.faces if len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="EAR_CLIP")
        bm.normal_update()
        for f in bm.faces:
            if f in self.fixed_uv:
                continue
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                c = l.vert.co
                if ax == 2:
                    u, v = c.x, c.y
                elif ax == 0:
                    u, v = (c.y if n.x > 0 else -c.y), c.z
                else:
                    u, v = (-c.x if n.y > 0 else c.x), c.z
                l[self.uvl].uv = (u, v)
        for e in bm.edges:
            if len(e.link_faces) == 2 and all(f.smooth for f in e.link_faces):
                try:
                    if e.calc_face_angle() > SHARP_ANGLE:
                        e.smooth = False
                except ValueError:
                    pass
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        if parent is not None:
            ob.parent = parent
        return ob


def empty(name):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 1
    scene.collection.objects.link(e)
    return e


class Model:
    """one exported .glb: root empty + named child objects (unique Blender names, renamed on export)"""

    def __init__(self, name, budget, kind):
        self.name, self.budget, self.kind = name, budget, kind
        self.root = empty(name)
        self.parts = []          # (object, export name)
        self.meta = {}

    def part(self, export, mb, location=None, mesh_name=None):
        """mb is built in this object's local space; location = object origin in the model"""
        ob = mb.finish(export + "__" + self.name, self.root)
        ob.data.name = mesh_name or (self.name + "_" + export)
        if location is not None:
            ob.location = Vector(location)
        self.parts.append((ob, export))
        return ob

    def link(self, export, mesh, location=None):
        ob = bpy.data.objects.new(export + "__" + self.name, mesh)
        scene.collection.objects.link(ob)
        ob.parent = self.root
        if location is not None:
            ob.location = Vector(location)
        self.parts.append((ob, export))
        return ob

    def obj(self, export):
        return next(ob for ob, nm in self.parts if nm == export)


MODELS = []


def side_index(j, n_half):
    """ring segment j -> left-half segment index (P[s] -> P[s+1], last = to the bottom centre)"""
    return j if j < n_half else 2 * n_half - 1 - j


def ring_from_half(P, y, z_bottom):
    """left half P[0..] (P[0] on the centre line, top) -> closed ring: top centre, +X side, bottom centre, -X side"""
    return ([(0.0, y, P[0][1])] + [(x, y, z) for x, z in P[1:]] + [(0.0, y, z_bottom)] +
            [(-x, y, z) for x, z in reversed(P[1:])])


def steering_mesh(R, tilt_deg, col_len):
    """3-spoke steering wheel around the local origin (hub). Axis toward the driver = Rx(tilt) @ +Y"""
    mb = MB()
    M = Rx(math.radians(tilt_deg))
    mb.torus(R, 0.018, 16, 6, M_STEER, M)
    ax = (M @ Vector((0, 1, 0, 0))).to_3d().normalized()
    mb.cyl(M @ Vector((0, -0.025, 0)), M @ Vector((0, 0.03, 0)), 0.045, 10, M_STEER_HUB)
    for a in (0.0, math.pi, 1.5 * math.pi):          # driver's left, right, bottom
        d = Vector((math.cos(a), 0, math.sin(a)))
        p0, p1 = M @ (d * 0.04), M @ (d * (R - 0.008))
        side = ax.cross((p1 - p0).normalized())
        mb.bar(p0, p1, 0.036, 0.014, M_STEER_SPOKE, side=tuple(side))
    mb.cyl(M @ Vector((0, -0.02, 0)), M @ Vector((0, -col_len, 0)), 0.028, 8, M_STEER_HUB)
    return mb, ax


# ================================================================== 1. JET CAR (hypercar-roadster shell on a jet hull)
JC_AF, JC_AR = -1.42, 1.48              # axle stations (decorative wheels)
JC_WR, JC_WW, JC_WZ, JC_WX = 0.37, 0.27, 0.125, 0.835
JC_ARY, JC_ARZ = 0.58, 0.53             # wheel-arch half-length / height above the body bottom
JC_WIN = 0.66                           # body inset half-width inside the arches
JC_CK0, JC_CK1 = -0.50, 0.61            # cockpit opening
JC_CW, JC_FLOOR, JC_SILL = 0.68, 0.20, 0.74
JC_HUB = (0.34, -0.24, 0.72)            # steering hub (driver = LEFT = Blender +X)
JC_TILT = 25.0
JC_SEATS = [("driver", 0.34), ("passenger", -0.34)]
JC_HIP = (0.26, 0.40)                   # hip point y, z

JW = [(-2.30, 0.80), (-2.24, 0.90), (-2.12, 0.95), (-2.00, 0.968), (-1.42, 0.985), (-0.84, 0.97), (-0.40, 0.945),
      (0.10, 0.935), (0.62, 0.95), (0.90, 0.968), (1.48, 0.985), (2.06, 0.968), (2.18, 0.945), (2.30, 0.89)]
JZC = [(-2.30, 0.33), (-2.24, 0.39), (-2.12, 0.44), (-2.00, 0.465), (-1.42, 0.53), (-0.84, 0.60), (-0.70, 0.645),
       (-0.505, 0.70), (0.62, 0.78), (0.90, 0.80), (1.48, 0.78), (2.06, 0.72), (2.18, 0.69), (2.30, 0.64)]
JZF = [(-2.30, 0.33), (-2.24, 0.42), (-2.12, 0.52), (-2.00, 0.60), (-1.42, 0.70), (-0.84, 0.68), (-0.70, 0.71),
       (-0.505, 0.735), (0.62, 0.80), (0.90, 0.85), (1.48, 0.89), (2.06, 0.83), (2.18, 0.76), (2.30, 0.68)]
JZB = [(-2.30, 0.13), (-2.24, 0.08), (-2.12, 0.05), (-2.00, 0.04), (2.18, 0.04), (2.30, 0.07)]
JZBELT = [(-2.30, 0.24), (-2.24, 0.30), (-2.12, 0.36), (-2.00, 0.38), (2.18, 0.39), (2.30, 0.40)]
JHUMP = [(0.62, 0.21), (0.90, 0.17), (1.30, 0.08), (1.70, 0.0)]


def jc_arch_h(y):
    h = 0.0
    for ya in (JC_AF, JC_AR):
        d = abs(y - ya) / JC_ARY
        if d < 1.0 - 1e-7:
            h = max(h, JC_ARZ * math.sqrt(1 - d * d))
    return h


def jc_half(y, cockpit):
    """left half-section P[0..11] as (x, z): 0-4 top / cockpit tub, 5 fender crest, 6 shoulder, 7 belt,
    8-10 lower side (or wheel-arch lip / underside / inset), 11 bottom"""
    W, zc, zf = pl(y, JW), pl(y, JZC), pl(y, JZF)
    zb, zbelt = pl(y, JZB), pl(y, JZBELT)
    hump = pl(y, JHUMP) if y >= 0.62 else 0.0
    if cockpit:
        zs = JC_SILL
        P = [(0.0, JC_FLOOR), (JC_CW - 0.10, JC_FLOOR), (JC_CW - 0.02, JC_FLOOR + 0.07), (JC_CW, zs - 0.035),
             (JC_CW + 0.07, zs), (0.86, zs - 0.012), (W - 0.04, zs - 0.07)]
    else:
        def top(u):
            x = u * W
            return zc + (zf - zc) * sstep(0.12, 0.82, u) + hump * math.exp(-((x - 0.36) / 0.17) ** 2)
        P = [(u * W, top(u)) for u in (0.0, 0.205, 0.41, 0.59, 0.715)] + [(0.837 * W, zf), (W - 0.04, zf - 0.07)]
    h = jc_arch_h(y)
    if h > 0:
        P += [(W, max(zbelt, zb + h + 0.03)), (W - 0.01, zb + h), (JC_WIN, zb + h - 0.004), (JC_WIN, zb)]
    else:
        P += [(W, zbelt), (W - 0.015, zbelt + (zb - zbelt) * 0.45), (W - 0.045, zbelt + (zb - zbelt) * 0.8),
              (W - 0.08, zb)]
    P += [(0.45, zb)]
    return P


def jc_in_cockpit(y):
    return JC_CK0 <= y <= JC_CK1


def jc_top_z(y, x):
    P = jc_half(y, jc_in_cockpit(y))
    for (x0, z0), (x1, z1) in zip(P[0:7], P[1:8]):
        if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
            return z0 + (z1 - z0) * (x - x0) / (x1 - x0)
    return P[6][1]


def jc_side_x(y, z):
    P = jc_half(y, jc_in_cockpit(y))
    for (x0, z0), (x1, z1) in zip(P[5:10], P[6:11]):
        if min(z0, z1) - 1e-9 <= z <= max(z0, z1) + 1e-9 and abs(z1 - z0) > 1e-9:
            return x0 + (x1 - x0) * (z - z0) / (z1 - z0)
    return P[7][0]


def jc_arch_stations(ya):
    R = JC_ARY
    return [ya + R * f for f in (-1.0, -0.995, -0.83, -0.58, -0.3, 0.0, 0.3, 0.58, 0.83, 0.995, 1.0)]


JC_ST = ([(-2.30, False), (-2.24, False), (-2.12, False)] + [(y, False) for y in jc_arch_stations(JC_AF)] +
         [(-0.70, False), (-0.505, False), (-0.50, True), (-0.25, True), (0.0, True), (0.25, True), (0.50, True),
          (0.61, True), (0.62, False), (0.76, False)] +
         [(y, False) for y in jc_arch_stations(JC_AR)] + [(2.18, False), (2.30, False)])


def jc_matf(stations, paint):
    def f(i, j):
        (ya, ca), (yb, cb) = stations[i], stations[i + 1]
        s = side_index(j, 12)
        if s <= 2:
            if ca or cb:
                return M_INT_DASH if (ca != cb and ya < 0) else M_INTERIOR
            return paint
        if s <= 7:
            return paint
        if s <= 9:
            return M_WELL if (jc_arch_h(ya) > 0 or jc_arch_h(yb) > 0) else paint
        return M_UNDER
    return f


def jc_glass_pts():
    base, top = [], []
    for k in range(5):
        f = -1 + 2 * k / 4
        xb, xt = f * 0.80, f * 0.70
        cb = -0.07 * (1 - f * f)
        yb, yt = -0.74 + cb, -0.26 + cb
        base.append(Vector((xb, yb, jc_top_z(yb, abs(xb)) - 0.012)))
        top.append(Vector((xt, yt, 1.20 - 0.03 * f * f)))
    return base, top


def jc_wheel(mb, c, sg):
    """decorative hypercar wheel: low-profile tyre, dark 5x2-spoke rim, red caliper; outer face toward sg*X"""
    r, hw = JC_WR, JC_WW / 2
    rim = 0.71 * r
    prof = [(0.0, -hw + 0.03), (rim, -hw + 0.02), (0.93 * r, -hw), (r, -hw + 0.045), (r, hw - 0.045), (0.93 * r, hw),
            (rim + 0.012, hw - 0.004), (rim - 0.01, hw - 0.04), (0.16 * r, hw - 0.06), (0.0, hw - 0.06)]
    ms = [M_WELL, M_TYRE, M_TYRE, M_TYRE, M_TYRE, M_RIM, M_RIM, M_RIM_IN, M_RIM_IN]
    c = Vector(c)
    mb.lathe(prof, 18, ms, smooth=True, mtx=Matrix.Translation(c) @ Ry(sg * math.pi / 2))
    xs = c.x + sg * (hw - 0.035)
    for k in range(5):
        a0 = TAU * k / 5 + 0.3
        for da in (-0.10, 0.10):
            a = a0 + da
            p0 = Vector((xs, c.y + 0.045 * math.cos(a0), c.z + 0.045 * math.sin(a0)))
            p1 = Vector((xs, c.y + (rim - 0.012) * math.cos(a), c.z + (rim - 0.012) * math.sin(a)))
            mb.bar(p0, p1, 0.028, 0.03, M_RIM, side=(0, -math.sin(a), math.cos(a)))
    mb.cyl((c.x + sg * (hw - 0.065), c.y, c.z), (c.x + sg * (hw - 0.018), c.y, c.z), 0.052, 10, M_RIM)
    ca = math.radians(150)
    mb.box((c.x + sg * (hw - 0.09), c.y + 0.18 * math.cos(ca), c.z + 0.18 * math.sin(ca)), (0.05, 0.12, 0.07),
           M_CALIPER, rot=Rx(ca + math.pi / 2))


def build_jetcar_base():
    paint = PAINTS["Yellow"]
    m = Model("JetCar_Yellow", 6000, "jetcar")
    mb = MB()
    mb.loft([ring_from_half(jc_half(y, c), y, jc_half(y, c)[-1][1]) for y, c in JC_ST], jc_matf(JC_ST, paint),
            cap0=paint, cap1=paint)

    # ---- nose: generic wide low grille, two side intakes, splitter lip (no brand shapes)
    yN = -2.30 - 0.004
    mb.face([(-0.30, yN, 0.150), (0.30, yN, 0.150), (0.36, yN, 0.300), (-0.36, yN, 0.300)], M_GRILLE, out=(0, -1, 0))
    for sg in (1, -1):
        a, b = sorted((sg * 0.42, sg * 0.68))
        mb.face([(a, yN, 0.155), (b, yN, 0.155), (b, yN, 0.235), (a, yN, 0.235)], M_GRILLE, out=(0, -1, 0))
    mb.box((0, -2.235, 0.105), (1.50, 0.13, 0.024), M_TRIM)
    # slim LED headlight strips on the nose corners
    for sg in (1, -1):
        pf, pb = [], []
        for k in range(4):
            u = k / 3
            x = 0.44 + 0.32 * u
            yf, yb = -2.288 + 0.02 * u, -2.205 + 0.045 * u
            pf.append((sg * x, yf, jc_top_z(yf, x) + 0.008))
            pb.append((sg * x, yb, jc_top_z(yb, x) + 0.008))
        for k in range(3):
            mb.face([pf[k], pf[k + 1], pb[k + 1], pb[k]], M_HEAD, out=(0, -0.5, 1))
    # ---- tail: full-width light bar, dark diffuser with fins
    yT = 2.30 + 0.004
    mb.face([(0.80, yT, 0.515), (-0.80, yT, 0.515), (-0.80, yT, 0.565), (0.80, yT, 0.565)], M_TAIL, out=(0, 1, 0))
    mb.face([(0.62, yT, 0.09), (-0.62, yT, 0.09), (-0.62, yT, 0.24), (0.62, yT, 0.24)], M_GRILLE, out=(0, 1, 0))
    for fx in (-0.42, -0.14, 0.14, 0.42):
        mb.box((fx, 2.315, 0.165), (0.025, 0.05, 0.15), M_TRIM)
    # ---- black side skirts between the wheels, side intakes behind the doors
    for sg in (1, -1):
        ys = [-0.84 + 1.74 * k / 6 for k in range(7)]
        lo, hi = [], []
        for y in ys:
            P = jc_half(y, jc_in_cockpit(y))
            lo.append((sg * (P[10][0] + 0.012), y, P[10][1] + 0.008))
            hi.append((sg * (P[9][0] + 0.012), y, P[9][1] + 0.03))
        for k in range(6):
            mb.face([lo[k], lo[k + 1], hi[k + 1], hi[k]], M_TRIM, out=(sg, 0, -0.3))
        q = [(sg * (jc_side_x(y, z) + 0.006), y, z) for y, z in ((0.40, 0.42), (0.82, 0.42), (0.82, 0.62), (0.46, 0.60))]
        mb.face(q, M_GRILLE, out=(sg, 0, 0))
    # ---- windscreen frame (A-pillars + header), mirrors
    gb, gt = jc_glass_pts()
    for k in (0, 4):
        mb.sweep([gb[k] + Vector((0, 0, -0.02)), gt[k]], 0.022, 6, M_TRIM)
    mb.sweep([p + Vector((0, 0.005, 0.012)) for p in gt], 0.022, 6, M_TRIM)
    for sg in (1, -1):
        mb.bar((sg * 0.89, -0.60, 0.63), (sg * 0.935, -0.59, 0.775), 0.05, 0.025, M_TRIM, side=(0, 1, 0))
        mb.rbox((sg * 0.95, -0.585, 0.80), (0.15, 0.075, 0.09), 0.025, paint)
        mb.panel((sg * 0.95, -0.585 + 0.0385, 0.80), 0.10, 0.05, "+y", M_MIRROR)
    # ---- small rear deck (non-slip pad), mooring cleats nose + tail
    xs = [-0.40 + 0.2 * k for k in range(5)]
    grid = [[(x, y, jc_top_z(y, abs(x)) + 0.012) for x in xs] for y in (1.72, 1.92, 2.12)]
    for a in range(2):
        for b in range(4):
            mb.face([grid[a][b], grid[a][b + 1], grid[a + 1][b + 1], grid[a + 1][b]], M_DECKPAD, out=(0, 0, 1))
    z = jc_top_z(2.21, 0.0)                       # stern mooring cleat on the rear deck
    mb.box((0, 2.21, z + 0.015), (0.05, 0.10, 0.04), M_CHROME)
    mb.box((0, 2.21, z + 0.045), (0.04, 0.22, 0.03), M_CHROME)
    # ---- cockpit: instrument binnacle (driver), centre tunnel
    mb.rbox((JC_HUB[0], -0.475, 0.735), (0.38, 0.13, 0.085), 0.03, M_INT_DASH)
    mb.box((0, -0.03, 0.31), (0.14, 0.86, 0.22), M_INTERIOR)
    m.part("Body", mb, mesh_name="JetCar_Body_Yellow")

    # ---- jet-boat hull below (V-bottom, raked bow, jet nozzle)
    JH_W = [(-2.18, 0.0), (-2.05, 0.30), (-1.85, 0.48), (-1.55, 0.58), (-1.15, 0.625), (-0.60, 0.64), (1.60, 0.64),
            (2.16, 0.62)]
    JH_K = [(-2.18, 0.04), (-2.05, -0.13), (-1.85, -0.27), (-1.55, -0.37), (-1.15, -0.43), (-0.60, -0.45),
            (1.60, -0.45), (2.16, -0.43)]
    hull = MB()
    rings = []
    for y in (-2.18, -2.05, -1.85, -1.55, -1.15, -0.60, 0.50, 1.60, 2.16):
        w, zk = pl(y, JH_W), pl(y, JH_K)
        rings.append(ring_from_half([(0.0, 0.06), (w, 0.06), (0.86 * w, zk + 0.45 * (0.06 - zk))], y, zk))
    hull.loft(rings, lambda i, j: M_HULL_JC, cap1=M_HULL_JC)
    hull.cyl((0, 2.12, -0.20), (0, 2.36, -0.20), 0.085, 10, M_STEEL_DK, r1=0.07)
    m.part("Hull", hull, mesh_name="JetCar_Hull")

    wh = MB()
    for ya in (JC_AF, JC_AR):
        for sg in (1, -1):
            jc_wheel(wh, (sg * JC_WX, ya, JC_WZ), sg)
    m.part("Wheels", wh, mesh_name="JetCar_Wheels")

    gl = MB()
    for k in range(4):
        gl.face([gb[k], gb[k + 1], gt[k + 1], gt[k]], M_GLASS_JC, out=(0, -1, 0.8), smooth=True)
    m.part("Glass", gl, mesh_name="JetCar_Glass")

    se = MB()
    lean = Rx(math.radians(-14))
    for _, sx in JC_SEATS:
        se.rbox((sx, 0.14, 0.285), (0.50, 0.50, 0.15), 0.045, M_LEATHER)
        se.rbox((sx, 0.47, 0.64), (0.48, 0.12, 0.62), 0.045, M_LEATHER, rot=lean)
        for bx in (-0.215, 0.215):
            se.rbox((sx + bx, 0.40, 0.60), (0.08, 0.12, 0.46), 0.03, M_LEATHER2, rot=lean)
            se.rbox((sx + bx, 0.06, 0.38), (0.08, 0.40, 0.08), 0.03, M_LEATHER2)
    m.part("Seats", se, mesh_name="JetCar_Seats")

    st, ax = steering_mesh(0.17, JC_TILT, 0.30)
    m.part("Steering", st, location=JC_HUB, mesh_name="JetCar_Steering")
    m.meta["steering_axis"] = ax
    return m


def jet_variant(base, colour):
    m = Model("JetCar_" + colour, 6000, "jetcar")
    src = base.obj("Body").data
    me = src.copy()
    me.name = "JetCar_Body_" + colour
    for i, mm in enumerate(me.materials):
        if mm == PAINTS["Yellow"]:
            me.materials[i] = PAINTS[colour]
    m.link("Body", me)
    for nm in ("Hull", "Wheels", "Glass", "Seats", "Steering"):
        ob = base.obj(nm)
        m.link(nm, ob.data, location=tuple(ob.location))
    m.meta = dict(base.meta)
    return m


def jetcar_meta(m, colour):
    m.meta.update({
        "paintColor": srgb_list(PAINT_HEX[colour]),
        "shellWidth": round(2 * max(v for _, v in JW), 3),
        "notesWidth": "width includes the door mirrors; the body shell itself is 'shellWidth' wide",
        "seats": [{"role": role, "position": to_unity((sx, JC_HIP[0], JC_HIP[1])),
                   "notes": "hip point on the cushion, character faces +Z"} for role, sx in JC_SEATS],
        "steering": {"object": "Steering", "hub": to_unity(JC_HUB), "axis": to_unity_dir(m.meta["steering_axis"]),
                     "notes": "object origin = hub; spin with localRotation = AngleAxis(angle, axis)"},
        "wheels": {"object": "Wheels", "centers": [to_unity((sg * JC_WX, ya, JC_WZ)) for ya in (JC_AF, JC_AR)
                                                    for sg in (1, -1)],
                   "radius": JC_WR, "notes": "decorative, all four in one mesh; waterline at the lower third"},
        "deck": {"rearDeckCenter": to_unity((0, 1.92, jc_top_z(1.92, 0.0))), "size": [0.8, 0.4]},
        "mooringPoints": {"sternCleat": to_unity((0, 2.21, jc_top_z(2.21, 0.0) + 0.05)),
                          "bow": to_unity((0, -2.31, 0.30)),
                          "sideLeft": to_unity((0.98, 0.0, 0.70)), "sideRight": to_unity((-0.98, 0.0, 0.70))},
        "notes": "Generic open two-seat hypercar-roadster fibreglass shell on a jet-boat V hull (the Cairo Nile "
                 "'jet cars'). Driver on the LEFT (Unity -X). Body length 4.6 m; jet nozzle reaches 0.06 m further.",
    })
    m.meta.pop("steering_axis", None)


# ================================================================== 2. SPEEDBOAT (classic Nile runabout + outboard)
SB_W = [(-3.40, 0.0), (-3.30, 0.20), (-3.15, 0.42), (-2.95, 0.64), (-2.70, 0.83), (-2.40, 0.97), (-2.00, 1.06),
        (-1.40, 1.12), (-0.60, 1.15), (1.80, 1.15), (3.40, 1.09)]
SB_ZG = [(-3.40, 1.00), (-3.15, 0.96), (-2.70, 0.90), (-2.00, 0.84), (-1.40, 0.80), (-0.60, 0.77), (1.00, 0.74),
         (3.40, 0.72)]
SB_ZK = [(-3.40, 0.90), (-3.30, 0.62), (-3.15, 0.34), (-2.95, 0.10), (-2.70, -0.10), (-2.40, -0.25), (-2.00, -0.36),
         (-1.40, -0.43), (-0.60, -0.45), (3.40, -0.42)]
SB_ST = [(-3.40, False), (-3.30, False), (-3.15, False), (-2.95, False), (-2.70, False), (-2.40, False),
         (-2.00, False), (-1.65, False), (-1.30, False), (-1.295, True), (-0.90, True), (-0.40, True), (0.30, True),
         (1.00, True), (1.80, True), (2.40, True), (2.795, True), (2.80, False), (3.10, False), (3.40, False)]
SB_FLOOR = 0.22
SB_HUB = (-0.50, -0.86, 0.97)           # helm on the RIGHT (starboard, Blender -X)
SB_TILT = 32.0
SB_SEATS = [("driver", (-0.50, -0.20, 0.66)), ("passenger", (0.50, -0.20, 0.66)),
            ("rear_right", (-0.62, 1.90, 0.64)), ("rear_middle", (0.0, 1.90, 0.64)), ("rear_left", (0.62, 1.90, 0.64))]


def sb_half(y, open_):
    w, zg, zk = pl(y, SB_W), pl(y, SB_ZG), pl(y, SB_ZK)
    s = min(1.0, w / 0.3)
    wi = max(w - 0.08 * s, 0.0)
    zch, xch = zk + 0.36 * (zg - zk), 0.86 * w
    zs = [zg - 0.035, zg - 0.075, zg - 0.10, zg - 0.22, zg - 0.34, zch, zk]
    for k in range(len(zs) - 2, -1, -1):
        zs[k] = max(zs[k], zs[k + 1] + 0.002 * s)
    zr = zs[2]

    def xs(z):
        t = (zr - z) / max(zr - zch, 1e-6)
        return w + (xch - w) * min(max(t, 0.0), 1.0)
    if open_:
        xw = min(wi, xs(SB_FLOOR + 0.06) - 0.035)        # inner wall foot follows the topside flare
        P = [(0.0, SB_FLOOR), (xw - 0.07, SB_FLOOR), (xw, SB_FLOOR + 0.06), (wi, zg - 0.035), (w - 0.01 * s, zg)]
    else:
        cr = 0.07 * min(1.0, w)
        P = [(f * w, zg + cr * (1 - f * f)) for f in (0.0, 0.35, 0.68, 0.9)] + [(w - 0.01 * s, zg)]
    P += [(w + 0.025 * s, zs[0]), (w + 0.025 * s, zs[1]), (w, zs[2]), (xs(zs[3]), zs[3]), (xs(zs[4]), zs[4]),
          (xch, zs[5])]
    return P, zk


def sb_deck_z(y, x):
    P, _ = sb_half(y, False)
    for (x0, z0), (x1, z1) in zip(P[0:4], P[1:5]):
        if x0 - 1e-9 <= x <= x1 + 1e-9 and x1 > x0:
            return z0 + (z1 - z0) * (x - x0) / (x1 - x0)
    return P[4][1]


def sb_matf(st):
    def f(i, j):
        oa, ob = st[i][1], st[i + 1][1]
        s = side_index(j, 11)
        if s <= 1:
            return M_SB_FLOOR if (oa and ob) else M_GEL
        if s <= 3:
            return M_GEL
        if s <= 6:
            return M_RUBRAIL
        if s == 8:
            return M_SB_STRIPE
        return M_GEL
    return f


def build_speedboat():
    m = Model("Speedboat_Nile", 5000, "speedboat")
    hb = MB()
    rings = []
    for y, o in SB_ST:
        P, zk = sb_half(y, o)
        rings.append(ring_from_half(P, y, zk))
    hb.loft(rings, sb_matf(SB_ST), cap1=M_GEL)
    # full-width dash under the windscreen (slanted top faces the helm)
    x0, x1, y0, y1, zf, zr = -1.0, 1.0, -1.30, -0.95, 0.88, 0.80
    v = [(x0, y0, SB_FLOOR), (x1, y0, SB_FLOOR), (x1, y1, SB_FLOOR), (x0, y1, SB_FLOOR),
         (x0, y0, zf), (x1, y0, zf), (x1, y1, zr), (x0, y1, zr)]
    hb.face([v[4], v[5], v[6], v[7]], M_SB_DASH, out=(0, 0.4, 1))
    hb.face([v[3], v[2], v[6], v[7]], M_GEL, out=(0, 1, 0))
    for a, b in ((0, 3), (1, 2)):
        hb.face([v[a], v[b], v[b + 4], v[a + 4]], M_GEL, out=(1 if a == 1 else -1, 0, 0))
    # throttle lever beside the helm
    hb.box((-0.12, -1.02, 0.86), (0.05, 0.08, 0.06), M_SB_DASH)
    hb.bar((-0.12, -1.02, 0.86), (-0.12, -0.95, 1.02), 0.02, 0.02, M_CHROME)
    # seat pedestals + rear bench base, aft bulkhead
    for _, (sx, sy, sz) in SB_SEATS[:2]:
        hb.bmm((sx - 0.15, -0.45, SB_FLOOR), (sx + 0.15, -0.15, 0.50), M_GEL, skip=("-z", "+z"))
    hb.bmm((-1.03, 1.62, SB_FLOOR), (1.03, 2.28, 0.52), M_GEL, skip=("-z",))
    # windscreen frame (chrome top rail) + glass
    base_xy = [(0.0, -1.38), (0.55, -1.38), (0.96, -1.37), (1.06, -1.27), (1.085, -0.98)]
    lean = [(0.0, 0.20, 0.40), (0.0, 0.20, 0.40), (-0.03, 0.18, 0.40), (-0.06, 0.08, 0.39), (-0.07, 0.0, 0.34)]
    B, T = [], []
    for (x, y), (dx, dy, dz) in zip(base_xy, lean):
        z = sb_deck_z(y, x) if y <= -1.30 else pl(y, SB_ZG)
        B.append(Vector((x, y, z - 0.01)))
        T.append(Vector((x + dx, y + dy, z + dz)))
    Bf = [Vector((-p.x, p.y, p.z)) for p in reversed(B[1:])] + B
    Tf = [Vector((-p.x, p.y, p.z)) for p in reversed(T[1:])] + T
    hb.sweep([p + Vector((0, 0.004, 0.01)) for p in Tf], 0.016, 6, M_CHROME)
    for k in (0, len(Tf) - 1):
        hb.sweep([Bf[k], Tf[k]], 0.016, 6, M_CHROME)
    gl = MB()
    for k in range(len(Bf) - 1):
        gl.face([Bf[k], Bf[k + 1], Tf[k + 1], Tf[k]], M_GLASS_SB, smooth=True)
    # cleats, bow navigation light (port red / starboard green)
    for (x, y) in ((0.0, -2.95), (0.85, 3.15), (-0.85, 3.15)):
        z = sb_deck_z(y, abs(x))
        hb.box((x, y, z + 0.015), (0.05, 0.10, 0.04), M_CHROME)
        hb.box((x, y, z + 0.045), (0.04, 0.24, 0.03), M_CHROME)
    zl = sb_deck_z(-3.18, 0.0)
    hb.box((0.022, -3.18, zl + 0.03), (0.044, 0.08, 0.05), M_NAV_R)
    hb.box((-0.022, -3.18, zl + 0.03), (0.044, 0.08, 0.05), M_NAV_G)
    # outboard mounting bracket on the transom
    hb.box((0, 3.45, 0.60), (0.30, 0.12, 0.22), M_ENG_LEG)
    m.part("Hull", hb)
    m.part("Glass", gl)

    se = MB()
    lean_b = Rx(math.radians(-10))
    for _, (sx, sy, sz) in SB_SEATS[:2]:
        se.rbox((sx, -0.30, 0.565), (0.52, 0.50, 0.12), 0.04, M_UPH_W)
        se.rbox((sx, -0.02, 0.86), (0.52, 0.11, 0.54), 0.04, M_UPH_W, rot=lean_b)
        for bx in (-0.235, 0.235):
            se.rbox((sx + bx, -0.07, 0.84), (0.07, 0.11, 0.42), 0.025, M_UPH_B, rot=lean_b)
    se.rbox((0, 1.95, 0.575), (1.98, 0.62, 0.12), 0.04, M_UPH_W)
    se.rbox((0, 2.33, 0.86), (1.98, 0.12, 0.52), 0.04, M_UPH_B, rot=Rx(math.radians(-12)))
    m.part("Seats", se)

    st, ax = steering_mesh(0.17, SB_TILT, 0.30)
    m.part("Steering", st, location=SB_HUB)

    en = MB()
    en.rbox((0, 3.80, 0.98), (0.46, 0.62, 0.52), 0.09, M_ENG_COWL, segs=2)
    en.box((0, 3.72, 0.64), (0.40, 0.48, 0.20), M_ENG_COWL)
    en.box((0, 3.64, 0.10), (0.13, 0.26, 0.92), M_ENG_LEG)
    en.box((0, 3.68, -0.36), (0.34, 0.44, 0.02), M_ENG_LEG)
    en.cyl((0, 3.47, -0.50), (0, 3.84, -0.50), 0.075, 10, M_ENG_LEG, r1=0.06)
    en.box((0, 3.64, -0.62), (0.03, 0.22, 0.20), M_ENG_LEG)
    en.cyl((0, 3.84, -0.50), (0, 3.92, -0.50), 0.045, 8, M_PROP)
    for k in range(3):
        a = TAU * k / 3 + 0.4
        d = Vector((math.cos(a), 0, math.sin(a)))
        en.bar(Vector((0, 3.88, -0.50)) + d * 0.04, Vector((0, 3.88, -0.50)) + d * 0.17, 0.08, 0.012, M_PROP,
               side=(math.sin(a) * 0.9, 0.4, -math.cos(a) * 0.9))
    m.part("Engine", en)

    m.meta.update({
        "seats": [{"role": role, "position": to_unity(p), "notes": "hip point, character faces +Z"}
                  for role, p in SB_SEATS],
        "steering": {"object": "Steering", "hub": to_unity(SB_HUB), "axis": to_unity_dir(ax),
                     "notes": "object origin = hub; spin with localRotation = AngleAxis(angle, axis)"},
        "engine": {"object": "Engine", "steerPivot": to_unity((0, 3.55, 0.60)), "steerAxis": [0.0, 1.0, 0.0],
                   "propeller": to_unity((0, 3.88, -0.50)), "notes": "outboard on the transom; yaw it about the "
                   "steer pivot to steer, prop wash / spray emitter at 'propeller'"},
        "notes": "Classic 7 m class open runabout: white hull, blue sheer stripe, wrap-round windscreen, helm bucket "
                 "+ passenger bucket, rear bench for three, outboard. HELM ON THE RIGHT (starboard, Unity +X) as on "
                 "real runabouts; the hull is 6.8 m, the outboard adds ~0.5 m behind the transom.",
    })
    return m


# ================================================================== 3. FELUCCA (10 m wooden hull, lateen rig)
FL_W = [(-5.00, 0.0), (-4.90, 0.22), (-4.75, 0.48), (-4.50, 0.76), (-4.20, 0.98), (-3.90, 1.12), (-3.30, 1.27),
        (-2.20, 1.35), (0.00, 1.38), (2.00, 1.34), (3.20, 1.22), (4.00, 1.04), (4.60, 0.82), (5.00, 0.64)]
FL_ZG = [(-5.00, 1.32), (-4.75, 1.18), (-4.50, 1.08), (-4.20, 1.00), (-3.60, 0.90), (-2.20, 0.80), (0.00, 0.75),
         (2.20, 0.77), (3.60, 0.85), (4.40, 0.93), (5.00, 1.02)]
FL_ZK = [(-5.00, 1.20), (-4.90, 0.80), (-4.75, 0.40), (-4.50, 0.05), (-4.20, -0.20), (-3.60, -0.40), (-2.60, -0.50),
         (2.20, -0.50), (3.60, -0.42), (4.40, -0.28), (5.00, -0.12)]
_F, _T = False, True
FL_ST = [(-5.00, _F), (-4.90, _F), (-4.75, _F), (-4.50, _F), (-4.20, _F), (-3.90, _F), (-3.60, _F), (-3.595, _T),
         (-3.00, _T), (-2.20, _T), (-1.20, _T), (0.00, _T), (1.20, _T), (2.40, _T), (3.20, _T), (3.795, _T),
         (3.80, _F), (4.20, _F), (4.60, _F), (5.00, _F)]
FL_FLOOR = 0.06
FL_MAST_FOOT = Vector((0.0, -1.60, FL_FLOOR))
FL_MAST_TOP = Vector((0.0, -1.75, 5.90))
FL_T = Vector((0.10, -4.80, 1.45))      # tack (yard foot, tied down at the stem head)
FL_YX = Vector((0.20, -1.73, 5.60))     # yard passes just under the masthead, leeward (+X) of the mast (~53 deg)
FL_YARD_LEN = 15.0                      # long yard: the peak ends high above the stern (classic Nile silhouette)
FL_C = Vector((0.36, 4.55, 1.55))       # clew (aft end of the boom)
FL_BT = Vector((0.10, -4.55, 1.38))     # boom fore end


def fl_half(y, open_):
    w, zg, zk = pl(y, FL_W), pl(y, FL_ZG), pl(y, FL_ZK)
    s = min(1.0, w / 0.3)
    wi = max(w - 0.07 * s, 0.0)
    zbl = 0.18                                     # white / blue boundary
    zs = [zg - 0.015, zg - 0.075, zg - 0.09, zg - 0.17, zg - 0.25, zbl, zk + 0.45 * (zbl - zk),
          zk + 0.12 * (zbl - zk), zk]
    for k in range(len(zs) - 2, -1, -1):
        zs[k] = max(zs[k], zs[k + 1] + 0.002 * s)
    ztop = zs[2]

    def xs(z):
        t = (z - zbl) / max(ztop - zbl, 1e-6)
        return w * (0.965 + 0.035 * min(max(t, 0.0), 1.0))

    def x_out(z):                                  # outer skin x at height z (below the sheer)
        pts = [(w, zs[2]), (0.965 * w, zs[5]), (0.84 * w, zs[6]), (0.50 * w, zs[7]), (0.0, zk)]
        for (xa, za), (xb, zb_) in zip(pts, pts[1:]):
            if zb_ - 1e-9 <= z <= za + 1e-9 and za > zb_:
                return xa + (xb - xa) * (za - z) / (za - zb_)
        return w
    if open_:
        xw = min(wi, x_out(FL_FLOOR + 0.07) - 0.035)    # inner wall foot follows the bilge
        P = [(0.0, FL_FLOOR), (min(xw - 0.10, x_out(FL_FLOOR) - 0.04), FL_FLOOR), (xw, FL_FLOOR + 0.07),
             (wi, zg - 0.03), (w - 0.01 * s, zg)]
    else:
        cr = 0.06 * min(1.0, w)
        P = [(f * w, zg + cr * (1 - f * f)) for f in (0.0, 0.35, 0.68, 0.9)] + [(w - 0.01 * s, zg)]
    P += [(w + 0.03 * s, zs[0]), (w + 0.03 * s, zs[1]), (w, zs[2]), (xs(zs[3]), zs[3]), (xs(zs[4]), zs[4]),
          (0.965 * w, zs[5]), (0.84 * w, zs[6]), (0.50 * w, zs[7])]
    return P, zk


def fl_matf(st):
    def f(i, j):
        oa, ob = st[i][1], st[i + 1][1]
        s = side_index(j, 13)
        if s <= 1:
            return M_FL_FLOOR if (oa == ob) else M_FL_INT
        if s == 2:
            return M_FL_INT if (oa or ob) else M_FL_FLOOR
        if s <= 6:
            return M_FL_GUNWALE
        return {7: M_FL_RED, 8: M_FL_YELLOW, 9: M_FL_WHITE}.get(s, M_FL_BLUE)
    return f


def build_felucca():
    m = Model("Felucca", 4000, "felucca")
    hb = MB()
    rings = []
    for y, o in FL_ST:
        P, zk = fl_half(y, o)
        rings.append(ring_from_half(P, y, zk))
    hb.loft(rings, fl_matf(FL_ST), cap1=M_FL_WHITE)
    hb.box((0, -0.30, -0.56), (0.12, 5.6, 0.14), M_FL_GUNWALE)                # keel plank
    for (y, z, d) in ((-1.60, 0.62, 0.26), (3.55, 0.56, 0.22)):              # mast thwart, aft thwart
        wi = min(pl(y - d / 2, FL_W), pl(y + d / 2, FL_W)) - 0.08
        hb.box((0, y, z), (2 * wi, d, 0.06), M_FL_GUNWALE)
    for sg in (1, -1):                                                         # side benches + cushions
        for k, (y0, y1) in enumerate(((-1.20, 0.40), (0.40, 2.00), (2.00, 3.40))):
            wi = min(pl(y0, FL_W), pl(y1, FL_W)) - 0.16     # clear of the bilge curve at floor level
            hb.bmm((sg * (wi - 0.42), y0, FL_FLOOR), (sg * wi, y1, 0.40), M_FL_INT, skip=("-z",))
            hb.box((sg * (wi - 0.21), (y0 + y1) / 2, 0.45), (0.40, y1 - y0 - 0.04, 0.10),
                   M_CUSH_R if (k + (sg > 0)) % 2 == 0 else M_CUSH_G)
    # big rudder + tiller
    rud = [(5.00, 1.12), (5.14, 1.12), (5.14, 0.25), (5.62, 0.05), (5.62, -0.58), (5.04, -0.52)]
    hb.face([(0.04, y, z) for y, z in rud], M_FL_GUNWALE, out=(1, 0, 0))
    hb.face([(-0.04, y, z) for y, z in rud], M_FL_GUNWALE, out=(-1, 0, 0))
    ccw = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(rud, rud[1:] + rud[:1])) > 0
    for (ya, za), (yb, zb) in zip(rud, rud[1:] + rud[:1]):
        dy, dz = yb - ya, zb - za
        hb.face([(0.04, ya, za), (0.04, yb, zb), (-0.04, yb, zb), (-0.04, ya, za)], M_FL_GUNWALE,
                out=(0, dz, -dy) if ccw else (0, -dz, dy))
    hb.bar((0, 5.07, 1.08), (0, 3.90, 1.18), 0.06, 0.05, M_FL_GUNWALE, side=(1, 0, 0))
    m.part("Hull", hb)

    mm = MB()
    d = FL_MAST_TOP - FL_MAST_FOOT
    rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    mm.lathe([(0.12, 0.0), (0.105, d.length * 0.5), (0.07, d.length)], 8, M_FL_MAST, cap1=True,
             mtx=Matrix.Translation(FL_MAST_FOOT) @ rot)
    mm.box(FL_MAST_TOP + Vector((0, 0, 0.06)), (0.16, 0.16, 0.18), M_FL_GUNWALE)
    for yy in (-2.9, -0.4):                         # two shrouds on the windward (-X) side; sail hangs to +X
        w = pl(yy, FL_W)
        mm.bar(FL_MAST_TOP + Vector((0, 0, -0.25)), Vector((-(w - 0.03), yy, pl(yy, FL_ZG))), 0.014, 0.014, M_ROPE)
    m.part("Mast", mm)

    # sail group (yard + boom + cloth + lines), origin at the mast foot so Unity can swing it about the mast
    sm = MB()
    u = (FL_YX - FL_T).normalized()
    P = FL_T + u * FL_YARD_LEN
    sm.cyl(FL_T - u * 0.45, P, 0.075, 8, M_FL_SPAR, r1=0.035)
    cdir = (FL_C - FL_BT).normalized()
    sm.cyl(FL_BT, FL_C + cdir * 0.3, 0.06, 8, M_FL_SPAR, r1=0.045)
    n = 10
    N = (P - FL_T).cross(FL_C - FL_T).normalized()
    if N.x < 0:
        N = -N
    vv = {}
    for ai in range(n + 1):
        for bi in range(n + 1 - ai):
            a, b = ai / n, bi / n
            p = FL_T + (P - FL_T) * a + (FL_C - FL_T) * b + N * (0.75 * 27 * a * b * (1 - a - b))
            vv[(ai, bi)] = sm.bm.verts.new(p)
    idx = sm.mi(M_SAIL)
    for ai in range(n):
        for bi in range(n - ai):
            tris = [(vv[(ai, bi)], vv[(ai + 1, bi)], vv[(ai, bi + 1)])]
            if bi + 1 <= n - ai - 1:
                tris.append((vv[(ai + 1, bi)], vv[(ai + 1, bi + 1)], vv[(ai, bi + 1)]))
            for t in tris:
                f = sm.bm.faces.new(t)
                f.material_index = idx
                f.smooth = True
                f.normal_update()
                if f.normal.x < 0:
                    f.normal_flip()
    sm.bar(FL_T, Vector((0, -4.96, 1.30)), 0.02, 0.02, M_ROPE)                 # tack line to the stem head
    sm.bar(FL_YX + Vector((-0.02, 0, 0.0)), FL_MAST_TOP + Vector((0.06, 0, 0.05)), 0.02, 0.02, M_ROPE)  # halyard
    sm.bar(FL_C, Vector((0.62, 4.40, 1.0)), 0.016, 0.016, M_ROPE)               # sheet
    for v in sm.bm.verts:
        v.co -= FL_MAST_FOOT
    m.part("Sail", sm, location=FL_MAST_FOOT)

    m.meta.update({
        "rig": {"mastFoot": to_unity(FL_MAST_FOOT), "mastHead": to_unity(FL_MAST_TOP),
                "sailPivot": to_unity(FL_MAST_FOOT), "tack": to_unity(FL_T), "peak": to_unity(P),
                "clew": to_unity(FL_C), "yardLength": FL_YARD_LEN,
                "notes": "Sail object = yard + boom + cloth (double sided) + lines, origin at the mast foot: rotate it "
                         "about Unity Y to trim the sail. Sail hangs on the Unity -X side of the mast (leeward)."},
        "seats": [{"role": "helmsman", "position": to_unity((0.0, 3.95, 0.62)), "notes": "on the aft thwart at the tiller"},
                  {"role": "passenger", "position": to_unity((-0.95, 0.4, 0.50)), "notes": "side bench cushions, "
                   "y = 0.50; benches run Unity z -3.4..+1.2 on both sides (x = +-0.9)"}],
        "notes": "Traditional Nile felucca: 10 m wooden hull (white topsides, red + yellow sheer stripe, blue below), "
                 "decks fore and aft, cushioned side benches, big rudder + tiller (reaches 0.62 m past the stern), "
                 "one mast with a long lateen yard and boom; sail peak ~%.1f m above the water." % P.z,
    })
    return m


# ================================================================== 4. RENTAL DOCK (floating pontoon)
DK_L, DK_W, DK_Z = 24.0, 6.0, 0.40
DK_SPOTS = [-8.4, -2.8, 2.8, 8.4]                       # mooring spot centres along the river side (Blender x)
DK_MOOR_Y = -(DK_W / 2 + 0.10 + 0.07 + 1.00 + 0.05)     # jet car centre line (fender strip + tyre + half beam + gap)
DK_HINGE = Vector((5.5, 2.85, DK_Z))                    # gangway hinge on the landside edge
DK_GANG_LEN, DK_QUAY_DH, DK_GANG_W = 5.0, 1.2, 1.40
DK_KX0, DK_KY0, DK_KX1, DK_KY1 = -3.5, 0.7, -0.5, 2.7   # kiosk footprint
DK_SIGN_C = Vector(((DK_KX0 + DK_KX1) / 2, (DK_KY0 + DK_KY1) / 2, 3.85))
DK_SIGN_FACE = (3.30, 0.78)


def rail_run(mb, p0, p1, h=1.05, step=2.0, skip_first=False, skip_last=False):
    p0, p1 = Vector(p0), Vector(p1)
    n = max(1, int(math.ceil((p1 - p0).length / step)))
    for k in range(n + 1):
        if (k == 0 and skip_first) or (k == n and skip_last):
            continue
        p = p0 + (p1 - p0) * (k / n)
        mb.bmm((p.x - 0.03, p.y - 0.03, DK_Z), (p.x + 0.03, p.y + 0.03, DK_Z + h), M_RAIL, skip=("-z",))
    for zz in (DK_Z + h - 0.02, DK_Z + 0.55):
        mb.bar(Vector((p0.x, p0.y, zz)), Vector((p1.x, p1.y, zz)), 0.05, 0.05, M_RAIL)


def bench(mb, cx, cy, length):
    """bench on the deck, sitter faces the river (-Y)"""
    mb.box((cx, cy, DK_Z + 0.44), (length, 0.40, 0.05), M_WOOD)
    for dx in (-(length / 2 - 0.15), length / 2 - 0.15):
        mb.bmm((cx + dx - 0.03, cy - 0.17, DK_Z), (cx + dx + 0.03, cy + 0.17, DK_Z + 0.42), M_LAMPPOST, skip=("-z",))
        mb.bar((cx + dx, cy + 0.17, DK_Z + 0.42), (cx + dx, cy + 0.22, DK_Z + 0.88), 0.05, 0.03, M_LAMPPOST)
    mb.box((cx, cy + 0.21, DK_Z + 0.72), (length, 0.04, 0.30), M_WOOD, rot=Rx(math.radians(-8)))


def build_dock():
    m = Model("NileDock_Rental", 6000, "dock")
    pb = MB()
    hl, hw = DK_L / 2, DK_W / 2
    pb.bmm((-hl, -hw, 0.25), (hl, hw, DK_Z), M_FASCIA, skip=("+z",))
    nb = 80
    for k in range(nb):
        x0 = -hl + k * DK_L / nb
        pb.face([(x0, -hw, DK_Z), (x0 + DK_L / nb, -hw, DK_Z), (x0 + DK_L / nb, hw, DK_Z), (x0, hw, DK_Z)],
                (M_DECK_A, M_DECK_B, M_DECK_C)[(k * 7) % 3], out=(0, 0, 1))
    for y in (-2.2, 0.0, 2.2):                                               # HDPE floats, half submerged
        pb.cyl((-hl + 0.3, y, -0.05), (hl - 0.3, y, -0.05), 0.30, 12, M_FLOAT)
    pb.bmm((-hl - 0.10, -hw - 0.10, 0.16), (hl + 0.10, -hw, 0.38), M_FENDER)  # rubber fender, river side
    for sg in (1, -1):
        pb.bmm((sg * hl, -hw, 0.16), (sg * (hl + 0.10), hw, 0.38), M_FENDER)  # and the two short ends
    yr = -hw + 0.12
    gaps = [(xs - 1.0, xs + 1.0) for xs in DK_SPOTS]
    xs_ = [-hl + 0.12] + [v for g in gaps for v in g] + [hl - 0.12]
    for a, b in zip(xs_[0::2], xs_[1::2]):
        rail_run(pb, (a, yr, 0), (b, yr, 0))
    for sg in (1, -1):
        rail_run(pb, (sg * (hl - 0.12), yr, 0), (sg * (hl - 0.12), hw - 0.4, 0), skip_first=True)
    for xs in DK_SPOTS:
        for dx in (-1.7, 1.7):                                               # mooring cleats
            pb.box((xs + dx, -hw + 0.20, DK_Z + 0.025), (0.12, 0.08, 0.05), M_CLEAT)
            pb.box((xs + dx, -hw + 0.20, DK_Z + 0.065), (0.32, 0.06, 0.035), M_CLEAT)
        for dx in (-1.0, 1.0):                                               # hanging tyre fenders
            pb.torus(0.20, 0.07, 8, 4, M_FENDER, Matrix.Translation((xs + dx, -hw - 0.17, 0.20)))
    bench(pb, 1.7, 1.9, 1.8)
    bench(pb, -8.7, 1.9, 1.8)
    for x in (-hl + 0.6, hl - 0.6):                                          # lamp posts
        pb.cyl((x, -hw + 0.6, DK_Z), (x, -hw + 0.6, 3.2), 0.05, 8, M_LAMPPOST)
        pb.lathe([(0.0, -0.15), (0.11, -0.10), (0.15, 0.0), (0.11, 0.10), (0.0, 0.15)], 8, M_GLOBE,
                 mtx=Matrix.Translation((x, -hw + 0.6, 3.36)))
    pb.bmm((4.0 - 0.04, 2.70 - 0.04, DK_Z), (4.0 + 0.04, 2.70 + 0.04, 1.62), M_RAIL, skip=("-z",))  # life ring stand
    pb.torus(0.30, 0.05, 12, 4, M_LIFERING, Matrix.Translation((4.0, 2.62, 1.25)))
    for x in (-10.5, 10.5):                                                  # guide piles on the landside
        pb.cyl((x, hw + 0.30, -1.0), (x, hw + 0.30, 2.6), 0.20, 10, M_PILE)
        pb.bmm((x - 0.15, hw - 0.05, 0.25), (x + 0.15, hw + 0.12, DK_Z), M_PILE)
    m.part("Pontoon", pb)

    km = MB()
    x0, y0, x1, y1 = DK_KX0, DK_KY0, DK_KX1, DK_KY1
    cx = (x0 + x1) / 2
    km.bmm((x0, y0, DK_Z), (x1, y1, 2.90), M_KIOSK, skip=("-z", "+z"))
    km.bmm((x0 - 0.15, y0 - 0.15, 2.90), (x1 + 0.15, y1 + 0.15, 3.02), M_KROOF)
    km.panel((cx, y0 - 0.004, 1.875), 2.2, 0.95, "-y", M_KWIN)
    km.box((cx, y0 - 0.15, 1.37), (2.4, 0.30, 0.05), M_WOOD)
    km.panel((x1 + 0.004, 1.9, DK_Z + 1.0), 0.9, 2.0, "+x", M_KDOOR)
    nS = 8
    c0, c1 = x0 - 0.10, x1 + 0.10
    yw, zw, yf, zf = y0, 2.78, y0 - 1.25, 2.42
    for k in range(nS):
        a, b = c0 + (c1 - c0) * k / nS, c0 + (c1 - c0) * (k + 1) / nS
        mm_ = M_CAN_R if k % 2 == 0 else M_CAN_W
        km.face([(a, yw, zw), (b, yw, zw), (b, yf, zf), (a, yf, zf)], mm_, out=(0, -0.3, 1))
        km.face([(a, yf, zf), (b, yf, zf), (b, yf, zf - 0.24), (a, yf, zf - 0.24)], mm_, out=(0, -1, 0))
    for x in (x0 + 0.15, x1 - 0.15):
        km.bar((x, y0, 2.10), (x, yf + 0.05, zf - 0.03), 0.03, 0.03, M_RAIL)
    sc = DK_SIGN_C
    for px in (sc.x - 1.4, sc.x + 1.4):
        km.bmm((px - 0.05, sc.y - 0.04, 3.02), (px + 0.05, sc.y + 0.04, sc.z - 0.42), M_SIGNFRAME, skip=("-z",))
    km.box(tuple(sc), (3.5, 0.10, 0.95), M_SIGNFRAME)
    m.part("Kiosk", km)
    fw, fh = DK_SIGN_FACE
    land = MB()
    land.panel((sc.x, sc.y + 0.054, sc.z), fw, fh, "+y", M_SIGN)
    m.part("SignFace_Land", land)
    river = MB()
    river.panel((sc.x, sc.y - 0.054, sc.z), fw, fh, "-y", M_SIGN)
    m.part("SignFace_River", river)

    # gangway: built in hinge-local space, origin at the hinge; slope = asin(1.2 / 5.0)
    gm = MB()
    gw, L = DK_GANG_W, DK_GANG_LEN
    th = math.asin(DK_QUAY_DH / L)
    gm.bmm((-gw / 2, 0, 0.0), (gw / 2, L, 0.06), M_DECK_B)
    for sg in (1, -1):
        gm.bmm((sg * gw / 2, 0, -0.12), (sg * (gw / 2 + 0.08), L, 0.14), M_ALU)
    for k in range(12):
        y = 0.25 + k * (L - 0.5) / 11
        gm.bmm((-gw / 2, y - 0.02, 0.06), (gw / 2, y + 0.02, 0.085), M_ALU, skip=("-z",))
    hx = gw / 2 + 0.04
    posts = [0.10, 1.70, 3.30, L - 0.10]
    for sg in (1, -1):
        for py in posts:
            gm.bmm((sg * hx - 0.025, py - 0.025, 0.14), (sg * hx + 0.025, py + 0.025, 1.05), M_ALU, skip=("-z",))
        for zz in (1.03, 0.60):
            gm.bar(Vector((sg * hx, posts[0], zz)), Vector((sg * hx, posts[-1], zz)), 0.045, 0.045, M_ALU)
    R = Rx(th)
    for v in gm.bm.verts:
        v.co = R @ v.co
    top = R @ Vector((0, L, 0.0))
    gm.bmm((-gw / 2, top.y - 0.02, top.z), (gw / 2, top.y + 0.45, top.z + 0.015), M_ALU)   # landing plate on the quay
    gm.bmm((-gw / 2 - 0.05, -0.30, 0.0), (gw / 2 + 0.05, 0.02, 0.02), M_ALU)                # hinge plate on the deck
    m.part("Gangway", gm, location=DK_HINGE)
    gtop = DK_HINGE + top

    m.meta.update({
        "landside": {"direction": [0.0, 0.0, -1.0], "blender": "+Y",
                     "notes": "Unity -Z is the LANDSIDE (quay / Corniche): the gangway runs that way. Unity +Z is the "
                              "RIVER side with the railing, boarding gaps and moorings."},
        "riverside": {"direction": [0.0, 0.0, 1.0]},
        "deckHeight": DK_Z,
        "pontoonSize": [DK_L, DK_W],
        "floatDraft": 0.35,
        "notesDraft": "'draft' counts the two landside guide piles (to y = -1.0); the floats only reach y = -0.35",
        "quayHeight": round(DK_Z + DK_QUAY_DH, 3),
        "gangway": {"object": "Gangway", "hinge": to_unity(DK_HINGE), "top": to_unity(gtop), "width": DK_GANG_W,
                    "length": DK_GANG_LEN, "slopeDeg": round(math.degrees(th), 2),
                    "notes": "Put the quay edge (top face at y = quayHeight) at the gangway 'top' z. Object origin = "
                             "hinge; for another quay height add pitch about local X: asin(dh / 5.0) - slopeDeg "
                             "(positive raises the far end)."},
        "sign": {"primary": "SignFace_Land",
                 "faces": [{"object": "SignFace_Land", "center": to_unity(DK_SIGN_C + Vector((0, 0.054, 0))),
                            "size": [fw, fh], "normal": to_unity_dir((0, 1, 0)), "faces": "landside"},
                           {"object": "SignFace_River", "center": to_unity(DK_SIGN_C - Vector((0, 0.054, 0))),
                            "size": [fw, fh], "normal": to_unity_dir((0, -1, 0)), "faces": "river"}],
                 "panelColor": srgb_list("#f2efe6"), "textColor": srgb_list("#1d3f7a"),
                 "notes": "Blank light board above the kiosk, both sides. UVs 0..1 per face (u left->right, "
                          "v bottom->top as seen by the viewer). Put Arabic + English text on top."},
        "mooringSpots": [{"index": k, "boat": "JetCar", "position": to_unity((xs, DK_MOOR_Y, 0.0)),
                          "yawDeg": -90.0, "faces": "Unity -X (driver side toward the dock)",
                          "cleats": [to_unity((xs + dx, -DK_W / 2 + 0.20, DK_Z + 0.08)) for dx in (-1.7, 1.7)],
                          "boardingPoint": to_unity((xs, -DK_W / 2 + 0.35, DK_Z)),
                          "notes": "railing gap 2.0 m wide centred on the spot"}
                         for k, xs in enumerate(DK_SPOTS)],
        "kiosk": {"object": "Kiosk", "serviceWindow": to_unity((DK_KX0 / 2 + DK_KX1 / 2, DK_KY0 - 0.30, DK_Z)),
                  "footprintMin": [-DK_KX1, -DK_KY1], "footprintMax": [-DK_KX0, -DK_KY0],
                  "notes": "attendant stands inside; customers queue at 'serviceWindow' (faces the river side)"},
        "notes": "24 x 6 m floating rental pontoon: plank deck 0.4 m above the water on three HDPE floats, rubber "
                 "fenders, river-side railing with four 2 m boarding gaps + cleats + tyre fenders, kiosk with a red/"
                 "white striped canopy and blank sign board, benches, lamps, life ring, two landside guide piles, "
                 "5 m gangway up 1.2 m to the quay.",
    })
    return m


# ================================================================== BUILD
print("BUILDING ...")
JC_BASE = build_jetcar_base()
JETCARS = [JC_BASE] + [jet_variant(JC_BASE, c) for c in ("Red", "Lime", "Blue", "Gold")]
for jm, colour in zip(JETCARS, ("Yellow", "Red", "Lime", "Blue", "Gold")):
    jetcar_meta(jm, colour)
SPEEDBOAT = build_speedboat()
FELUCCA = build_felucca()
DOCK = build_dock()
MODELS = JETCARS + [SPEEDBOAT, FELUCCA, DOCK]
bpy.context.view_layer.update()


# ================================================================== EXPORT + JSON
def tri_count(md):
    n = 0
    for ob, _ in md.parts:
        ob.data.calc_loop_triangles()
        n += len(ob.data.loop_triangles)
    return n


def bounds(md, only=None):
    lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    inv = md.root.matrix_world.inverted()
    for ob, nm in md.parts:
        if only and nm not in only:
            continue
        mw = inv @ ob.matrix_world
        for v in ob.data.vertices:
            p = mw @ v.co
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
    return lo, hi


def export_model(md, path):
    for ob, nm in md.parts:
        ob.name = nm
    bpy.ops.object.select_all(action="DESELECT")
    md.root.select_set(True)
    for ob, _ in md.parts:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = md.root
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    fsync(path)
    for ob, nm in md.parts:
        ob.name = nm + "__" + md.name


def dims(lo, hi):
    return {"length": round(hi.y - lo.y, 3), "width": round(hi.x - lo.x, 3),
            "heightAboveWater": round(hi.z, 3), "draft": round(-lo.z, 3)}


print("EXPORTING ...")
stats, jitems = {}, []
MAIN_PART = {"jetcar": ("Body",), "speedboat": ("Hull",), "felucca": ("Hull",), "dock": ("Pontoon",)}
for md in MODELS:
    path = os.path.join(OUT_DIR, md.name + ".glb")
    export_model(md, path)
    OUTPUTS.append(path)
    tris = tri_count(md)
    lo, hi = bounds(md)
    mlo, mhi = bounds(md, MAIN_PART[md.kind])
    ul, uh = to_unity(lo), to_unity(hi)
    stats[md.name] = {"tris": tris, "budget": md.budget, "size_xyz": [round(hi[i] - lo[i], 2) for i in range(3)],
                      "z": [round(lo.z, 3), round(hi.z, 3)]}
    if tris > md.budget:
        print("BUDGET_EXCEEDED", md.name, tris, md.budget)
    entry = {
        "name": md.name,
        "file": md.name + ".glb",
        "kind": md.kind,
        "triangles": tris,
        "budget": md.budget,
        "dimensions": dims(lo, hi),
        ("bodyDimensions" if md.kind == "jetcar" else "hullDimensions" if md.kind != "dock" else "pontoonDimensions"):
            dims(mlo, mhi),
        "boundsMin": [min(ul[0], uh[0]), round(lo.z, 3), min(ul[2], uh[2])],
        "boundsMax": [max(ul[0], uh[0]), round(hi.z, 3), max(ul[2], uh[2])],
        "objects": [nm for _, nm in md.parts],
        "materials": sorted({mm.name for ob, _ in md.parts for mm in ob.data.materials}),
    }
    entry.update(md.meta)
    jitems.append(entry)

doc = {
    "description": "Heroes of Egypt Nile boats kit: rental jet cars (5 paints, same mesh), Nile speedboat, felucca, "
                   "floating rental pontoon. One .glb per model, built by Tools/blender_build_nile_boats.py.",
    "coordinates": "Unity local space of the model root after glTFast import (glTFast mirrors Blender X): x = Unity "
                   "+X, y = up, z = Unity +Z. Metres.",
    "forwardAxis": "+Z (Unity) = bow / nose (Blender -Y). Left / port = Unity -X, right / starboard = Unity +X.",
    "origin": "On the WATERLINE: y = 0 is the water surface; centred on the hull length and beam (the dock: centred "
              "on the pontoon). Place the root at the water height; hulls extend below y = 0 by 'draft'.",
    "dimensions": "length = z extent, width = x extent, heightAboveWater = max y, draft = -min y (overall, incl. "
                  "wheels / engine / rudder / gangway); body/hull/pontoonDimensions = the main object only.",
    "seats": "positions = hip points in model space, driver first; characters face +Z.",
    "colors": "sRGB 0..1",
    "models": jitems,
}
with open(OUT_JSON, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1, ensure_ascii=False)
fsync(OUT_JSON)
OUTPUTS.append(OUT_JSON)
print("WROTE_JSON", OUT_JSON)


# ================================================================== PREVIEW (Cycles CPU, flat blue water)
world = bpy.data.worlds.new("NileSky")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
wnt = world.node_tree
bg = next((n for n in wnt.nodes if n.type == "BACKGROUND"), None)
tc = wnt.nodes.new("ShaderNodeTexCoord")
sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
ramp = wnt.nodes.new("ShaderNodeValToRGB")
wnt.links.new(tc.outputs["Generated"], sep.inputs[0])
wnt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
ramp.color_ramp.elements[0].position = 0.0
ramp.color_ramp.elements[0].color = (0.70, 0.74, 0.80, 1)
ramp.color_ramp.elements[1].position = 0.55
ramp.color_ramp.elements[1].color = (0.24, 0.42, 0.74, 1)
wnt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.0
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 4.0
sun.data.color = (1.0, 0.93, 0.82)
sun.data.angle = math.radians(2)
sun.rotation_euler = (math.radians(48), 0, math.radians(-35))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
cam.data.clip_start = 0.1
cam.data.clip_end = 5000.0
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.transparent_max_bounces = 24
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
try:
    scene.view_settings.look = "Medium High Contrast"
except Exception:
    pass

M_WATER = mat("Preview_Water", lin("#2e6286"), 0.07, alpha=0.85)
WATER_BSDF = next(n for n in M_WATER.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
M_BED = mat("Preview_Riverbed", lin("#a8976c"), 0.95)
env = MB()
env.face([(-400, -400, 0.0), (400, -400, 0.0), (400, 400, 0.0), (-400, 400, 0.0)], M_WATER, out=(0, 0, 1))
env.face([(-400, -400, -2.5), (400, -400, -2.5), (400, 400, -2.5), (-400, 400, -2.5)], M_BED, out=(0, 0, 1))
env.finish("Preview_Water")

# layout: dock behind with three jet cars moored at its spots; two jet cars, speedboat and felucca on the water
DOCK_POS = Vector((0.0, 10.0, 0.0))
DOCK.root.location = DOCK_POS
for md, k in zip(JETCARS[1:4], (0, 1, 2)):
    md.root.location = DOCK_POS + Vector((DK_SPOTS[k], DK_MOOR_Y, 0.0))
    md.root.rotation_euler = (0, 0, math.radians(90))     # faces Blender +X = Unity -X (yaw -90 in the JSON)
JETCARS[0].root.location = (-6.5, -3.0, 0.0)
JETCARS[0].root.rotation_euler = (0, 0, math.radians(-12))
JETCARS[4].root.location = (-1.5, -7.0, 0.0)
SPEEDBOAT.root.location = (6.5, -3.5, 0.0)
SPEEDBOAT.root.rotation_euler = (0, 0, math.radians(18))
FELUCCA.root.location = (19.0, 4.0, 0.0)
FELUCCA.root.rotation_euler = (0, 0, math.radians(-22))
bpy.context.view_layer.update()


def aim(loc, target, lens):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens


def render(path, w, h, samples):
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.cycles.samples = samples
    scene.render.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
        print("RENDERED", path)
        return True
    except Exception as e:
        print("RENDER_FAILED", path, e)
        return False


Y0 = JETCARS[0].root.location
G0 = JETCARS[4].root.location
S0 = SPEEDBOAT.root.location
F0 = FELUCCA.root.location
VIEWS = [  # name, cam, target, lens, water alpha
    ("overview", (-24.0, -33.0, 11.0), (4.0, 3.0, 3.0), 24, 0.88),
    ("jetcar_front34", (Y0.x - 4.2, Y0.y - 5.6, 2.1), (Y0.x + 0.2, Y0.y, 0.45), 35, 0.88),
    ("jetcar_side_xray", (G0.x - 10.0, G0.y - 0.6, 2.0), (G0.x, G0.y, 0.0), 45, 0.22),
    ("speedboat_34", (S0.x - 6.0, S0.y - 8.5, 3.2), (S0.x, S0.y, 0.55), 35, 0.45),
    ("felucca_side", (F0.x - 26.0, F0.y - 12.0, 4.5), (F0.x, F0.y, 5.6), 30, 0.45),
    ("dock_landside", (14.0, 25.0, 5.0), (0.0, 9.0, 1.6), 28, 0.88),
]

if not NORENDER:
    tmpd = tempfile.mkdtemp(prefix="nile_prev_")
    VW, VH = 960, 640
    shots = []
    for name, loc, tgt, lens, alpha in VIEWS:
        WATER_BSDF.inputs["Alpha"].default_value = alpha
        aim(loc, tgt, lens)
        p = os.path.join(tmpd, name + ".png")
        if render(p, VW, VH, 24):
            shots.append(p)
            if CHECK:
                os.makedirs(CHECK, exist_ok=True)
                shutil.copyfile(p, os.path.join(CHECK, "nile_" + name + ".png"))
    if shots:
        cols = 3
        rows = (len(shots) + cols - 1) // cols
        big = np.ones((rows * VH, cols * VW, 4), np.float32)
        for k, p in enumerate(shots):
            im = bpy.data.images.load(p)
            a = np.empty(VW * VH * 4, np.float32)
            im.pixels.foreach_get(a)
            r, c = divmod(k, cols)
            y0 = (rows - 1 - r) * VH
            big[y0:y0 + VH, c * VW:(c + 1) * VW] = a.reshape(VH, VW, 4)
            bpy.data.images.remove(im)
        for c in range(1, cols):
            big[:, c * VW - 1:c * VW + 1, :3] = 1.0
        for r in range(1, rows):
            big[r * VH - 1:r * VH + 1, :, :3] = 1.0
        out = bpy.data.images.new("PreviewComposite", cols * VW, rows * VH, alpha=False)
        out.pixels.foreach_set(big.ravel())
        out.filepath_raw = PREVIEW
        out.file_format = "PNG"
        try:
            out.save()
        except Exception as e:
            print("SAVE_FALLBACK", e)
            out.save_render(PREVIEW)
        fsync(PREVIEW)
        OUTPUTS.append(PREVIEW)
        print("RENDERED", PREVIEW)
    shutil.rmtree(tmpd, ignore_errors=True)

    if CHECK:   # backface check: single-sided faces seen from behind glow red
        for mm in list(bpy.data.materials):
            nt = mm.node_tree
            if nt is None or not mm.use_backface_culling:
                continue
            outn = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
            if outn is None or not outn.inputs["Surface"].links:
                continue
            src = outn.inputs["Surface"].links[0].from_socket
            geo = nt.nodes.new("ShaderNodeNewGeometry")
            lp = nt.nodes.new("ShaderNodeLightPath")
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            nt.links.new(geo.outputs["Backfacing"], mul.inputs[0])
            nt.links.new(lp.outputs["Is Camera Ray"], mul.inputs[1])
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = (1, 0, 0, 1)
            em.inputs["Strength"].default_value = 2.0
            mx = nt.nodes.new("ShaderNodeMixShader")
            nt.links.new(mul.outputs[0], mx.inputs[0])
            nt.links.new(src, mx.inputs[1])
            nt.links.new(em.outputs[0], mx.inputs[2])
            nt.links.new(mx.outputs[0], outn.inputs["Surface"])
        WATER_BSDF.inputs["Alpha"].default_value = 0.0
        for name, loc, tgt, lens in (
                ("bf_jetcar_rear34", (Y0.x + 4.5, Y0.y + 5.5, 2.6), (Y0.x, Y0.y, 0.4), 35),
                ("bf_jetcar_cockpit", (Y0.x + 1.6, Y0.y + 2.4, 2.9), (Y0.x, Y0.y - 0.1, 0.5), 30),
                ("bf_jetcar_under", (Y0.x - 3.5, Y0.y - 4.5, -1.6), (Y0.x, Y0.y, 0.0), 35),
                ("bf_speedboat_top", (S0.x - 3.0, S0.y + 6.0, 5.5), (S0.x, S0.y, 0.4), 30),
                ("bf_felucca_top", (F0.x - 8.0, F0.y + 9.0, 9.0), (F0.x, F0.y, 0.8), 30),
                ("bf_dock", (-14.0, -6.0, 6.0), (0.0, 10.0, 1.0), 28)):
            aim(loc, tgt, lens)
            render(os.path.join(CHECK, name + ".png"), 960, 640, 12)

# ------------------------------------------------------------------ verify outputs
MAGIC = {".glb": [b"glTF"], ".png": [b"\x89PNG"], ".json": [b"{"]}
ok = True
report = {}
for p in OUTPUTS:
    try:
        with open(p, "rb") as fh:
            head = fh.read(8)
        size = os.path.getsize(p)
        good = size > 0 and any(head.startswith(mg) for mg in MAGIC[os.path.splitext(p)[1]])
        info = {"bytes": size, "header_ok": good}
        if p.endswith(".glb") and good:
            with open(p, "rb") as fh:
                data = fh.read()
            jlen = struct.unpack_from("<I", data, 12)[0]
            gj = json.loads(data[20:20 + jlen])
            info["nodes"] = [n.get("name") for n in gj.get("nodes", [])]
            info["blend_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "BLEND")
            info["double_sided"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("doubleSided"))
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
