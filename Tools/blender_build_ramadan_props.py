"""Build low-poly Ramadan street props for Heroes of Egypt (Cairo during Ramadan).

Run headless:
  blender --background --factory-startup --python blender_build_ramadan_props.py -- [project_root]

project_root defaults to G:\\GTA Egypt. Every prop is one object at the origin (Z up, metres) with
named Principled-BSDF materials (base colour / metallic / roughness / emission / alpha only, so it
survives glTF -> Unity). Outputs:
  Blender/RamadanProps.blend
  Blender/preview_ramadan_props.png               (Cycles CPU, all props lined up)
  HeroesOfEgypt/Assets/_Project/Seasons/Ramadan/Decorations/<Sub>/<Prop>.glb
  HeroesOfEgypt/Assets/_Project/Seasons/Ramadan/Food/FulCart.glb

Props / origins:
  Fanous_Small (origin base), Fanous_Medium + Fanous_Giant (origin top of hanging ring)
  StringLights_10m, TriangleBunting_10m, IcicleLightCurtain_10m, FoilFringeGarland_8m_* (origin first anchor, span +X)
  KhayamiyaBanner_3m (origin top centre, hangs down -Z)
  FulCart (origin ground centre, long axis X, front leg at -X, handles at +X)
  CrescentStarLights_3m (origin top centre = hanging point, faces -Y)
  ArchCrescentGlow_1m (origin centre of back face, front faces -Y)
"""
import bpy, bmesh, math, os, sys, json, struct, random
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else r"G:\GTA Egypt"
OUT_BLEND = os.path.join(ROOT, "Blender", "RamadanProps.blend")
PREVIEW = os.path.join(ROOT, "Blender", "preview_ramadan_props.png")
RAMADAN = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Seasons", "Ramadan")
DECO = os.path.join(RAMADAN, "Decorations")
random.seed(1447)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"

TAU = 2 * math.pi

# ------------------------------------------------------------------ materials
MATS = {}


def mat(name, rgb, metal=0.0, rough=0.6, emit=0.0, alpha=1.0, emit_rgb=None, double=False):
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
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit > 0:
        b.inputs["Emission Color"].default_value = (*(emit_rgb or rgb), 1)
        b.inputs["Emission Strength"].default_value = emit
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
    m.metallic = metal
    m.roughness = rough
    MATS[name] = m
    return m


# fanous
M_BRASS = mat("Fanous_Frame_DarkBrass", (0.36, 0.25, 0.11), 1.0, 0.42, double=True)
M_TIN = mat("Fanous_Frame_DarkTin", (0.22, 0.21, 0.20), 1.0, 0.5)
GLASS = [mat("Fanous_Glass_Red", (0.90, 0.06, 0.05), 0.0, 0.08, emit=1.6, alpha=0.55),
         mat("Fanous_Glass_Green", (0.05, 0.62, 0.16), 0.0, 0.08, emit=1.6, alpha=0.55),
         mat("Fanous_Glass_Blue", (0.06, 0.22, 0.90), 0.0, 0.08, emit=1.8, alpha=0.55),
         mat("Fanous_Glass_Amber", (1.00, 0.55, 0.05), 0.0, 0.08, emit=1.6, alpha=0.55)]
M_WAX = mat("Fanous_Candle_Wax", (0.95, 0.90, 0.76), 0.0, 0.5)
M_FLAME = mat("Fanous_Candle_Flame", (1.0, 0.62, 0.18), 0.0, 0.5, emit=15.0)
M_FBULB = mat("Fanous_Bulb_Warm", (1.0, 0.82, 0.55), 0.0, 0.3, emit=12.0)
# lights / ornaments
BULBS = [mat("Bulb_WarmWhite", (1.0, 0.86, 0.62), 0.0, 0.3, emit=6.0),
         mat("Bulb_Amber", (1.0, 0.55, 0.10), 0.0, 0.3, emit=6.0),
         mat("Bulb_Green", (0.20, 0.95, 0.30), 0.0, 0.3, emit=6.0),
         mat("Bulb_Red", (1.0, 0.12, 0.08), 0.0, 0.3, emit=6.0)]
M_CABLE = mat("Cable_Black", (0.02, 0.02, 0.02), 0.0, 0.6)
M_SOCKET = mat("Bulb_Socket_DarkGreen", (0.03, 0.12, 0.06), 0.0, 0.5)
M_GOLD = mat("Ornament_Gold", (1.0, 0.74, 0.28), 1.0, 0.28, emit=0.6, emit_rgb=(1.0, 0.7, 0.3))
M_STEEL = mat("Anchor_Steel", (0.55, 0.56, 0.58), 1.0, 0.4)
# khayamiya cloth
CLOTH = {k: mat("Khayamiya_" + k, rgb, 0.0, 0.85, double=True) for k, rgb in (
    ("Red", (0.78, 0.06, 0.05)), ("Blue", (0.04, 0.17, 0.62)), ("Yellow", (0.98, 0.72, 0.06)),
    ("Green", (0.04, 0.48, 0.18)), ("Cream", (0.92, 0.86, 0.72)), ("Black", (0.04, 0.04, 0.05)))}
M_DOWEL = mat("Wood_Dowel", (0.40, 0.24, 0.11), 0.0, 0.6)
# ful cart
M_WOOD = mat("Cart_Wood_Natural", (0.42, 0.26, 0.12), 0.0, 0.75)
M_TEAL = mat("Cart_Paint_Teal", (0.04, 0.40, 0.42), 0.0, 0.55)
M_YEL = mat("Cart_Paint_Yellow", (0.95, 0.70, 0.08), 0.0, 0.5)
M_RED = mat("Cart_Paint_Red", (0.70, 0.07, 0.05), 0.0, 0.5)
M_GRN = mat("Cart_Paint_Green", (0.05, 0.45, 0.15), 0.0, 0.5)
M_COUNTER = mat("Cart_Steel_Counter", (0.72, 0.73, 0.75), 0.9, 0.32)
M_COPPER = mat("Cart_Qidra_Copper", (0.90, 0.48, 0.28), 1.0, 0.28)
M_CBRASS = mat("Cart_Brass", (0.85, 0.64, 0.30), 1.0, 0.3)
M_RUBBER = mat("Cart_Rubber", (0.03, 0.03, 0.03), 0.0, 0.9)
M_DSTEEL = mat("Cart_Steel_Dark", (0.10, 0.10, 0.11), 0.9, 0.45)
M_OIL = mat("Cart_Frying_Oil", (0.55, 0.33, 0.04), 0.0, 0.08)
M_TAAM = mat("Food_Taameya", (0.26, 0.15, 0.05), 0.0, 0.8)
M_BREAD = mat("Food_Baladi_Bread", (0.78, 0.56, 0.30), 0.0, 0.85)
M_STRAW = mat("Cart_Wicker_Tray", (0.70, 0.55, 0.30), 0.0, 0.9)
M_JAR = mat("Cart_Jar_Glass", (0.82, 0.92, 0.86), 0.0, 0.05, alpha=0.3)
PICKLES = [mat("Food_Pickle_Carrot", (0.95, 0.42, 0.06), 0.0, 0.4),
           mat("Food_Pickle_Turnip", (0.75, 0.15, 0.38), 0.0, 0.4),
           mat("Food_Pickle_Pepper", (0.35, 0.50, 0.10), 0.0, 0.4)]
M_TINROOF = mat("Cart_Tin_Roof", (0.58, 0.60, 0.61), 0.8, 0.45, double=True)
M_CBULB = mat("Cart_Bulb_Warm", (1.0, 0.82, 0.55), 0.0, 0.3, emit=15.0)
# garlands / bunting / light shapes
M_FOIL_GOLD = mat("Foil_Gold", (1.0, 0.78, 0.34), 1.0, 0.18, emit=0.35, emit_rgb=(1.0, 0.72, 0.25), double=True)
M_FOIL_RED = mat("Foil_Red", (0.90, 0.06, 0.05), 1.0, 0.2, emit=0.35, emit_rgb=(0.9, 0.05, 0.03), double=True)
FLAGS = [mat("Bunting_" + k, rgb, 0.0, 0.8, double=True) for k, rgb in (
    ("Red", (0.85, 0.07, 0.06)), ("Yellow", (0.98, 0.78, 0.08)), ("Green", (0.05, 0.55, 0.2)),
    ("White", (0.92, 0.92, 0.88)), ("Blue", (0.05, 0.25, 0.75)))]
M_LED = mat("Bulb_LED_Warm", (1.0, 0.80, 0.45), 0.0, 0.3, emit=8.0)
M_FRAME = mat("LightShape_Frame_Gold", (0.70, 0.52, 0.20), 1.0, 0.4)
M_GLOW = mat("LightShape_Glow_Gold", (1.0, 0.72, 0.22), 0.0, 0.4, emit=2.2, emit_rgb=(1.0, 0.62, 0.12))


# ------------------------------------------------------------------ mesh builder
class MB:
    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []

    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def face(self, pts, m, smooth=False, out=None):
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.mi(m)
        f.smooth = smooth
        if out is not None:
            f.normal_update()
            if f.normal.dot(Vector(out)) < 0:
                f.normal_flip()
        return f

    def lathe(self, prof, segs, m, smooth=False, cap0=False, cap1=False, closed=False,
              mtx=None, phase=0.0, sx=1.0, sy=1.0):
        """Revolve (r, z) profile about local Z. A counter-clockwise profile in (r,z) gives outward normals."""
        mtx = mtx if mtx is not None else Matrix.Identity(4)
        nseg = len(prof) - 1 + (1 if closed else 0)
        ms = m if isinstance(m, list) else [m] * nseg
        rings = []
        for r, z in prof:
            if r < 1e-7:
                rings.append([self.bm.verts.new(mtx @ Vector((0, 0, z)))])
            else:
                rings.append([self.bm.verts.new(mtx @ Vector((r * sx * math.cos(phase + TAU * i / segs),
                                                               r * sy * math.sin(phase + TAU * i / segs), z)))
                              for i in range(segs)])
        n = len(rings)
        pairs = [(k, k + 1) for k in range(n - 1)] + ([(n - 1, 0)] if closed else [])
        for si, (ka, kb) in enumerate(pairs):
            A, B = rings[ka], rings[kb]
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
            f = self.bm.faces.new(list(reversed(rings[0])))
            f.material_index = self.mi(ms[0])
        if cap1 and len(rings[-1]) > 1:
            f = self.bm.faces.new(rings[-1])
            f.material_index = self.mi(ms[-1])

    def box(self, c, s, m, rot=None):
        M = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4)) @ Matrix.Diagonal((*s, 1))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        idx = self.mi(m)
        for f in {f for v in r["verts"] for f in v.link_faces}:
            f.material_index = idx
            f.smooth = False

    def cyl(self, p0, p1, r, segs, m, smooth=True, caps=True, r1=None, phase=0.0):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.lathe([(r, 0), (r if r1 is None else r1, d.length)], segs, m, smooth, caps, caps,
                   mtx=Matrix.Translation(p0) @ rot, phase=phase)

    def sphere(self, c, r, m, u=12, v=8, sz=1.0, smooth=True, mtx=None):
        prof = [(r * math.sin(math.pi * k / v), -r * math.cos(math.pi * k / v) * sz) for k in range(v + 1)]
        M = Matrix.Translation(Vector(c)) @ (mtx if mtx is not None else Matrix.Identity(4))
        self.lathe(prof, u, m, smooth, mtx=M)

    def torus(self, c, R, r, m, segR=16, segr=6, rot=None, smooth=True):
        prof = [(R + r * math.cos(TAU * k / segr), r * math.sin(TAU * k / segr)) for k in range(segr)]
        M = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4))
        self.lathe(prof, segR, m, smooth, closed=True, mtx=M)

    def tube(self, pts, r, sides, m, ref=(0, 1, 0), smooth=True, caps=False):
        """Tube along a polyline. ref = a vector never parallel to the polyline (plane normal)."""
        pts = [Vector(p) for p in pts]
        ref = Vector(ref)
        rings = []
        for k, p in enumerate(pts):
            t = (pts[min(k + 1, len(pts) - 1)] - pts[max(k - 1, 0)]).normalized()
            n1 = t.cross(ref).normalized()
            n2 = t.cross(n1).normalized()
            rings.append([self.bm.verts.new(p + r * (math.cos(TAU * i / sides) * n1 + math.sin(TAU * i / sides) * n2))
                          for i in range(sides)])
        idx = self.mi(m)
        for k in range(len(pts) - 1):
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
            for ring, p, s in ((rings[0], pts[0], pts[0] - pts[1]), (rings[-1], pts[-1], pts[-1] - pts[-2])):
                f = self.bm.faces.new(ring)
                f.material_index = idx
                f.normal_update()
                if f.normal.dot(s) < 0:
                    f.normal_flip()

    def slab2d(self, pts, polys, outline, depth, m_front, place, m_side=None, m_back=None):
        """Extrude a flat 2D shape (pts=[(u,v)], polys=index lists, outline=index loop) along w."""
        F = [self.bm.verts.new(place(u, v, -depth / 2)) for u, v in pts]
        B = [self.bm.verts.new(place(u, v, depth / 2)) for u, v in pts]
        mf, ms, mb_ = self.mi(m_front), self.mi(m_side or m_front), self.mi(m_back or m_side or m_front)
        faces = []
        for poly in polys:
            f = self.bm.faces.new([F[i] for i in poly]); f.material_index = mf; faces.append(f)
            f = self.bm.faces.new([B[i] for i in reversed(poly)]); f.material_index = mb_; faces.append(f)
        n = len(outline)
        for k in range(n):
            i, j = outline[k], outline[(k + 1) % n]
            f = self.bm.faces.new((F[i], F[j], B[j], B[i])); f.material_index = ms; faces.append(f)
        bmesh.ops.recalc_face_normals(self.bm, faces=faces)

    def finish(self, name):
        me = bpy.data.meshes.new(name)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        return ob


# ------------------------------------------------------------------ shared shape helpers
def catenary(L, sag):
    lo, hi = 0.05, 1e5
    for _ in range(200):
        a = (lo + hi) / 2
        if a * (math.cosh(L / 2 / a) - 1) > sag:
            lo = a
        else:
            hi = a
    c = a * math.cosh(L / 2 / a)
    return lambda x: a * math.cosh((x - L / 2) / a) - c


def cable_points(L, zf, n):
    return [Vector((L * k / n, 0, zf(L * k / n))) for k in range(n + 1)]


def crescent2d(R, W, n, tilt_deg, gap_deg=80):
    """Crescent opening to +u: outer arc radius R, max thickness W. Returns (pts, polys, outline, outer_ids, inner_ids)."""
    g = math.radians(gap_deg / 2)
    rot = math.radians(tilt_deg)
    P = lambda r, a: (r * math.cos(a + rot), r * math.sin(a + rot))
    pts, outer, inner = [], [], []
    for i in range(n + 1):
        t = i / n
        a = g + t * (TAU - 2 * g)
        outer.append(len(pts)); pts.append(P(R, a))
    for i in range(1, n):
        t = i / n
        a = g + t * (TAU - 2 * g)
        w = W * math.sin(math.pi * t) ** 0.85
        # inner edge is a shifted arc -> real crescent look
        inner.append(len(pts)); pts.append(P(R - w, a))
    inner_full = [outer[0]] + inner + [outer[-1]]
    polys = []
    for i in range(n):
        a0, a1, b0, b1 = outer[i], outer[i + 1], inner_full[i], inner_full[i + 1]
        if b0 == a0:
            polys.append([a0, a1, b1])
        elif b1 == a1:
            polys.append([a0, a1, b0])
        else:
            polys.append([a0, a1, b1, b0])
    outline = outer + list(reversed(inner))
    return pts, polys, outline, outer, inner_full


def star2d(R, r, cx=0.0, cy=0.0, rot_deg=90):
    pts = [(cx, cy)]
    for i in range(10):
        a = math.radians(rot_deg) + math.pi * i / 5
        rr = R if i % 2 == 0 else r
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    polys = [[0, 1 + i, 1 + (i + 1) % 10] for i in range(10)]
    return pts, polys, list(range(1, 11))


def resample(pts, spacing, closed=False):
    pts = [Vector(p) for p in pts] + ([Vector(pts[0])] if closed else [])
    segs = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum((b - a).length for a, b in segs)
    n = max(1, round(total / spacing))
    step = total / n
    out, acc, si = [], 0.0, 0
    targets = [step * (k + 0.5) for k in range(n)] if closed else [step * k for k in range(n + 1)]
    for tgt in targets:
        while si < len(segs) - 1 and acc + (segs[si][1] - segs[si][0]).length < tgt:
            acc += (segs[si][1] - segs[si][0]).length
            si += 1
        a, b = segs[si]
        L = (b - a).length
        out.append(a.lerp(b, min(1.0, max(0.0, (tgt - acc) / L)) if L > 0 else 0))
    return out


def teardrop_bulb(mb, top, m, length=0.05, rad=0.019, segs=8):
    """Bulb hanging down from point 'top'."""
    zt = top.z
    prof = [(0, zt - length), (rad * 0.6, zt - length * 0.93), (rad * 0.95, zt - length * 0.72),
            (rad, zt - length * 0.45), (rad * 0.75, zt - length * 0.16), (rad * 0.48, zt)]
    mb.lathe(prof, segs, m, True, cap1=True, mtx=Matrix.Translation((top.x, top.y, 0)))


def anchor(mb, p, outward):
    """Eye bolt + small wall plate at a cable end. outward = +-1 along X (towards the wall)."""
    p = Vector(p)
    rot = Matrix.Rotation(math.pi / 2, 4, "X")   # ring in XZ plane
    mb.torus(p + Vector((outward * 0.02, 0, 0)), 0.02, 0.005, M_STEEL, 12, 4, rot)
    mb.cyl(p + Vector((outward * 0.04, 0, 0)), p + Vector((outward * 0.11, 0, 0)), 0.006, 6, M_STEEL)
    mb.box(p + Vector((outward * 0.113, 0, 0)), (0.006, 0.07, 0.07), M_STEEL)


# ------------------------------------------------------------------ 1. fanous
def fanous(name, H, n, tiers, light, ring_R, ring_r, origin_top):
    mb = MB()
    ph = math.pi / n - math.pi / 2   # a flat panel faces -Y

    def corner(k, r, z):
        a = ph + TAU * k / n
        return Vector((r * math.cos(a), r * math.sin(a), z))

    def face_out(k):
        a = ph + TAU * (k + 0.5) / n
        return Vector((math.cos(a), math.sin(a), 0))

    # foot + flared skirt (glass trapezoids with slanted brass ribs)
    mb.lathe([(0.13, 0.0), (0.13, 0.025)], n, M_TIN, cap0=True, cap1=True, phase=ph)
    for k in range(n):
        g = GLASS[(k + 1) % 4]
        a0, a1 = corner(k, 0.116, 0.025), corner(k + 1, 0.116, 0.025)
        b0, b1 = corner(k, 0.236, 0.16), corner(k + 1, 0.236, 0.16)
        mb.face((a0, a1, b1, b0), g, out=face_out(k) - Vector((0, 0, 0.5)))
        mb.cyl(corner(k, 0.126, 0.025), corner(k, 0.252, 0.16), 0.008, 4, M_BRASS, smooth=False)
    # lower cornice / floor
    mb.lathe([(0.27, 0.16), (0.27, 0.19)], n, M_TIN, cap0=True, cap1=True, phase=ph)
    mb.lathe([(0.255, 0.15), (0.27, 0.16)], n, M_BRASS, phase=ph)

    # body: glass tiers with pointed-arch spandrels
    zb0, zb1 = 0.19, 0.55
    band = 0.012
    edges = [zb0 + (zb1 - zb0) * t / tiers for t in range(tiers + 1)]
    for t in range(tiers):
        z0 = edges[t] + (band if t > 0 else 0)
        z1 = edges[t + 1] - (band if t < tiers - 1 else 0)
        for k in range(n):
            g = GLASS[(k + t * 2) % 4]
            mb.face((corner(k, 0.232, z0), corner(k + 1, 0.232, z0), corner(k + 1, 0.232, z1), corner(k, 0.232, z1)),
                    g, out=face_out(k))
            # arch spandrels in brass, slightly in front of the glass
            r_o = 0.240
            A, Bc = corner(k, r_o, 0), corner(k + 1, r_o, 0)
            w = (Bc - A).length
            h = z1 - z0
            d = max(0.38 * h, 0.62 * w)
            va = z1 - 0.06 * h
            vs = va - d
            c = (w * w / 4 + d * d) / w
            phia = math.atan2(va - vs, w / 2 - c)
            arc = [(c + c * math.cos(math.pi + (phia - math.pi) * i / 6), vs + c * math.sin(math.pi + (phia - math.pi) * i / 6))
                   for i in range(7)]
            left = arc + [(w / 2, z1), (0, z1)]
            right = [(w - u, v) for u, v in left]
            for poly in (left, right):
                pts3 = []
                for u, v in poly:
                    p = A.lerp(Bc, u / w)
                    pts3.append((p.x, p.y, v))
                mb.face(pts3, M_BRASS, out=face_out(k))
        if t > 0:   # hollow middle band
            zm = edges[t]
            mb.lathe([(0.226, zm - band), (0.252, zm - band), (0.252, zm + band), (0.226, zm + band)], n, M_TIN,
                     closed=True, phase=ph)
    for k in range(n):
        mb.cyl(corner(k, 0.243, zb0), corner(k, 0.243, zb1), 0.011, 4, M_BRASS, smooth=False, phase=math.pi / 4)

    # upper cornice + crenellation teeth
    mb.lathe([(0.29, 0.55), (0.29, 0.585)], n, M_TIN, cap0=True, cap1=True, phase=ph)
    mb.lathe([(0.24, 0.535), (0.29, 0.55)], n, M_BRASS, phase=ph)
    for k in range(n):
        for j in range(3):
            p = corner(k, 0.28, 0.585).lerp(corner(k + 1, 0.28, 0.585), j / 3)
            mb.cyl(p, p + Vector((0, 0, 0.045)), 0.016, 4, M_BRASS, smooth=False, r1=0.0)
    # roof pyramid with coloured glass triangles
    rr0, rz0, rr1, rz1 = 0.275, 0.585, 0.06, 0.80
    mb.lathe([(rr0, rz0), (rr1, rz1)], n, M_BRASS, cap1=True, phase=ph)
    for k in range(n):
        a0, a1 = corner(k, rr0, rz0), corner(k + 1, rr0, rz0)
        b0, b1 = corner(k, rr1, rz1), corner(k + 1, rr1, rz1)
        nrm = (a1 - a0).cross(b0 - a0).normalized()
        if nrm.dot(face_out(k)) < 0:
            nrm = -nrm
        P = lambda u, t: a0.lerp(a1, u).lerp(b0.lerp(b1, u), t) + nrm * 0.006
        mb.face((P(0.22, 0.1), P(0.78, 0.1), P(0.5, 0.72)), GLASS[(k + 3) % 4], out=nrm)
    # finial + hanging ring
    mb.cyl((0, 0, 0.80), (0, 0, 0.84), 0.035, n, M_TIN, smooth=False)
    mb.sphere((0, 0, 0.865), 0.036, M_BRASS, 12, 8)
    mb.cyl((0, 0, 0.89), (0, 0, 0.95), 0.013, 8, M_BRASS, r1=0.0)
    cz = 0.945 + ring_R
    mb.torus((0, 0, cz), ring_R, ring_r, M_BRASS, 16, 6, Matrix.Rotation(math.pi / 2, 4, "X"))
    top = cz + ring_R + ring_r

    # light inside
    if light == "candle":
        mb.lathe([(0.03, 0.19), (0.03, 0.30)], 10, M_WAX, True, cap1=True)
        mb.lathe([(0, 0.302), (0.016, 0.315), (0.019, 0.33), (0.011, 0.35), (0, 0.375)], 8, M_FLAME, True)
    else:
        mb.cyl((0, 0, 0.55), (0, 0, 0.47), 0.026, 10, M_TIN)
        mb.lathe([(0, 0.355), (0.03, 0.36), (0.052, 0.38), (0.058, 0.405), (0.052, 0.43), (0.034, 0.452), (0.024, 0.47)],
                 12, M_FBULB, True, cap1=True)

    s = H / top
    for v in mb.bm.verts:
        v.co *= s
        if origin_top:
            v.co.z -= H
    return mb.finish(name)


# ------------------------------------------------------------------ 2. string lights
def string_lights():
    mb = MB()
    L, zf = 10.0, catenary(10.0, 0.6)
    mb.tube(cable_points(L, zf, 40), 0.004, 6, M_CABLE)
    anchor(mb, (0, 0, 0), -1)
    anchor(mb, (L, 0, 0), +1)
    for i in range(30):
        x = (i + 0.5) * L / 30
        c = Vector((x, 0, zf(x)))
        mb.cyl(c, c - Vector((0, 0, 0.03)), 0.0025, 4, M_CABLE, smooth=False)
        mb.cyl(c - Vector((0, 0, 0.03)), c - Vector((0, 0, 0.055)), 0.009, 8, M_SOCKET)
        teardrop_bulb(mb, c - Vector((0, 0, 0.055)), BULBS[i % 4])
    for j, x in enumerate((1.0, 3.0, 5.0, 7.0, 9.0)):
        c = Vector((x, 0, zf(x)))
        hook_end = c - Vector((0, 0, 0.12))
        mb.cyl(c, hook_end, 0.002, 4, M_STEEL, smooth=False)
        if j % 2 == 0:
            pts, polys, outline, _, _ = crescent2d(0.14, 0.065, 18, 25)
        else:
            pts, polys, outline = star2d(0.12, 0.05)
        vmax = max(v for u, v in pts)
        place = lambda u, v, w, c=c, vmax=vmax: Vector((c.x + u, w, hook_end.z - (vmax - v) + 0.005))
        mb.slab2d(pts, polys, outline, 0.015, M_GOLD, place)
    return mb.finish("StringLights_10m")


# ------------------------------------------------------------------ 3. khayamiya banner
def khayamiya_banner():
    mb = MB()
    W, cell = 3.0, 0.25
    x0 = -W / 2
    C = CLOTH
    q = lambda pts, m: mb.face([(x, 0, z) for x, z in pts], m, smooth=True)
    # top hem + bottom hem
    for zz0, zz1, m in ((-0.05, 0.0, C["Blue"]), (-0.80, -0.75, C["Blue"])):
        for i in range(24):
            xa, xb = x0 + i * 0.125, x0 + (i + 1) * 0.125
            q([(xa, zz0), (xb, zz0), (xb, zz1), (xa, zz1)], m)
    # sawtooth borders (teeth pointing into the field)
    for zb, zt, up in ((-0.15, -0.05, False), (-0.75, -0.65, True)):
        for i in range(24):
            xa, xb, xm = x0 + i * 0.125, x0 + (i + 1) * 0.125, x0 + (i + 0.5) * 0.125
            tooth, bg = (C["Red"], C["Yellow"]) if i % 2 == 0 else (C["Green"], C["Yellow"])
            if up:   # base at bottom, apex up
                q([(xa, zb), (xb, zb), (xm, zt)], tooth)
                q([(xa, zb), (xm, zt), (xa, zt)], bg)
                q([(xb, zb), (xb, zt), (xm, zt)], bg)
            else:    # base at top, apex down
                q([(xa, zt), (xm, zb), (xb, zt)], tooth)
                q([(xa, zt), (xa, zb), (xm, zb)], bg)
                q([(xb, zt), (xm, zb), (xb, zb)], bg)
    # field: 12 x 2 cells, each = 4 corner triangles + diamond ring + inner diamond
    for row in range(2):
        for col in range(12):
            xa = x0 + col * cell
            za = -0.65 + row * cell
            xb, zb = xa + cell, za + cell
            xm, zm = xa + cell / 2, za + cell / 2
            alt = (row + col) % 2
            bg = C["Red"] if alt else C["Blue"]
            ring = C["Yellow"] if alt else C["Green"]
            core = C["Blue"] if alt else C["Red"]
            T, B_, Lf, Rt = (xm, zb), (xm, za), (xa, zm), (xb, zm)
            q([(xa, za), (xm, za), (xa, zm)], bg)
            q([(xm, za), (xb, za), (xb, zm)], bg)
            q([(xb, zm), (xb, zb), (xm, zb)], bg)
            q([(xa, zm), (xm, zb), (xa, zb)], bg)
            k = 0.45
            iT, iB, iL, iR = (xm, zm + cell / 2 * k), (xm, zm - cell / 2 * k), (xm - cell / 2 * k, zm), (xm + cell / 2 * k, zm)
            q([B_, Rt, iR, iB], ring)
            q([Rt, T, iT, iR], ring)
            q([T, Lf, iL, iT], ring)
            q([Lf, B_, iB, iL], ring)
            cT, cB, cL, cR = (xm, zm + 0.025), (xm, zm - 0.025), (xm - 0.025, zm), (xm + 0.025, zm)
            q([iB, iR, cR, cB], core)
            q([iR, iT, cT, cR], core)
            q([iT, iL, cL, cT], core)
            q([iL, iB, cB, cL], core)
            q([cB, cR, cT, cL], C["Cream"])
    # bottom pennants
    cols = [C["Red"], C["Yellow"], C["Green"], C["Blue"]]
    for i in range(12):
        xa, xb, xm = x0 + i * cell, x0 + (i + 1) * cell, x0 + (i + 0.5) * cell
        q([(xa, -0.80), (xm, -1.0), (xb, -0.80)], cols[i % 4])
    bmesh.ops.remove_doubles(mb.bm, verts=mb.bm.verts[:], dist=1e-5)
    # wave (none at the top edge, growing towards the bottom)
    for v in mb.bm.verts:
        x, z = v.co.x, v.co.z
        v.co.y += (0.05 * math.sin(TAU * x / 1.0 + 0.4) + 0.015 * math.sin(TAU * x / 0.37)) * min(1.0, -z / 0.8) ** 1.2
    for f in mb.bm.faces:
        f.normal_update()
        if f.normal.y > 0:
            f.normal_flip()
    # hanging dowel with knobs
    mb.cyl((-1.56, 0, 0.012), (1.56, 0, 0.012), 0.014, 8, M_DOWEL)
    mb.sphere((-1.58, 0, 0.012), 0.025, M_DOWEL, 8, 6)
    mb.sphere((1.58, 0, 0.012), 0.025, M_DOWEL, 8, 6)
    return mb.finish("KhayamiyaBanner_3m")


# ------------------------------------------------------------------ 4. ful cart
def ful_cart():
    mb = MB()
    Rx = lambda a: Matrix.Rotation(a, 4, "X")
    Ry = lambda a: Matrix.Rotation(a, 4, "Y")
    # chassis beams (front ends + rear handles)
    for y in (-0.3, 0.3):
        mb.box((0.15, y, 0.49), (2.0, 0.06, 0.06), M_WOOD)
        mb.cyl((1.0, y, 0.49), (1.18, y, 0.49), 0.03, 8, M_RUBBER)
        mb.box((0.2, y, 0.44), (0.07, 0.07, 0.08), M_WOOD)      # axle bracket
    # body
    mb.box((0, 0, 0.73), (1.6, 0.8, 0.42), M_TEAL)
    for sy in (-1, 1):
        for z in (0.56, 0.90):
            mb.box((0, sy * 0.405, z), (1.6, 0.012, 0.04), M_YEL)
        for x in (-0.55, -0.18, 0.18, 0.55):
            mb.box((x, sy * 0.408, 0.73), (0.15, 0.01, 0.15), M_RED, Ry(math.pi / 4))
            mb.box((x, sy * 0.414, 0.73), (0.07, 0.01, 0.07), M_YEL, Ry(math.pi / 4))
    for sx in (-1, 1):
        for z in (0.56, 0.90):
            mb.box((sx * 0.805, 0, z), (0.012, 0.8, 0.04), M_YEL)
        mb.box((sx * 0.81, 0, 0.73), (0.01, 0.15, 0.15), M_RED, Rx(math.pi / 4))
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.box((sx * 0.8, sy * 0.4, 0.735), (0.05, 0.05, 0.45), M_WOOD)
    mb.box((0, 0, 0.965), (1.72, 0.9, 0.03), M_COUNTER)
    # axle + wheels
    mb.cyl((0.2, -0.6, 0.42), (0.2, 0.6, 0.42), 0.025, 8, M_DSTEEL)
    wrot = Rx(-math.pi / 2)
    for sy in (-1, 1):
        wc = Vector((0.2, sy * 0.53, 0.42))
        mb.torus(wc, 0.375, 0.045, M_RUBBER, 24, 8, wrot)
        mb.lathe([(0.30, -0.022), (0.335, -0.022), (0.335, 0.022), (0.30, 0.022)], 24, M_RED, closed=True,
                 mtx=Matrix.Translation(wc) @ wrot)
        mb.cyl(wc - Vector((0, 0.06, 0)), wc + Vector((0, 0.06, 0)), 0.06, 10, M_DSTEEL, smooth=False)
        for s in range(8):
            a = TAU * s / 8
            d = Vector((math.cos(a), 0, math.sin(a)))
            mb.box(wc + d * 0.19, (0.25, 0.025, 0.025), M_RED, Ry(-a))
    # front leg
    mb.box((-0.72, 0, 0.26), (0.06, 0.06, 0.48), M_WOOD)
    mb.box((-0.72, 0, 0.49), (0.06, 0.66, 0.05), M_WOOD)
    mb.box((-0.72, 0, 0.01), (0.12, 0.12, 0.02), M_DSTEEL)
    # qidra (copper ful pot) sunk into the counter
    qx = Matrix.Translation((-0.45, 0, 0))
    mb.lathe([(0, 0.62), (0.12, 0.63), (0.20, 0.67), (0.25, 0.74), (0.275, 0.83), (0.28, 0.93), (0.265, 1.03),
              (0.22, 1.12), (0.16, 1.19), (0.11, 1.24), (0.095, 1.30), (0.10, 1.34), (0.125, 1.36)],
             24, M_COPPER, True, cap1=True, mtx=qx)
    mb.lathe([(0.135, 1.36), (0.135, 1.372), (0.115, 1.40), (0.075, 1.425), (0.035, 1.435), (0.022, 1.44),
              (0.022, 1.46), (0.04, 1.47), (0.03, 1.49), (0, 1.495)], 24, M_CBRASS, True, cap0=True, mtx=qx)
    mb.torus((-0.45, 0, 0.985), 0.29, 0.02, M_CBRASS, 24, 6)
    # ta'ameya frying station
    mb.cyl((0.42, 0, 0.98), (0.42, 0, 1.075), 0.14, 12, M_DSTEEL, smooth=False)
    mb.lathe([(0, 1.075), (0.10, 1.075), (0.16, 1.095), (0.20, 1.13), (0.215, 1.155), (0.20, 1.155), (0.19, 1.13), (0, 1.13)],
             20, [M_DSTEEL] * 6 + [M_OIL], True, mtx=Matrix.Translation((0.42, 0, 0)))
    for sy in (-1, 1):
        mb.box((0.42, sy * 0.24, 1.15), (0.05, 0.05, 0.012), M_DSTEEL)
    for i in range(7):
        a, r = TAU * i / 7 + 0.3, 0.06 + 0.07 * (i % 2)
        mb.sphere((0.42 + r * math.cos(a), r * math.sin(a), 1.135), 0.022, M_TAAM, 8, 5, sz=0.7)
    mb.box((0.75, 0.25, 0.99), (0.18, 0.3, 0.02), M_COUNTER)
    for i in range(6):
        mb.sphere((0.71 + 0.08 * (i % 2), 0.15 + 0.1 * (i // 2), 1.015), 0.022, M_TAAM, 8, 5, sz=0.7)
    # baladi bread stack on a wicker tray
    mb.lathe([(0, 0.98), (0.15, 0.98), (0.16, 1.0), (0.155, 1.002), (0, 1.002)], 16, M_STRAW, True)
    for k in range(10):
        z = 1.002 + 0.019 * k
        ox, oy = random.uniform(-0.012, 0.012), random.uniform(-0.012, 0.012)
        rb = random.uniform(0.105, 0.118)
        mb.lathe([(0, z), (rb * 0.7, z + 0.002), (rb, z + 0.009), (rb * 0.7, z + 0.018), (0, z + 0.021)], 12, M_BREAD, True,
                 mtx=Matrix.Translation((0.02 + ox, 0.24 + oy, 0)), phase=random.random())
    # pickle jars
    for i, x in enumerate((-0.1, 0.04, 0.18)):
        T = Matrix.Translation((x, -0.27, 0))
        mb.lathe([(0.046, 0.985), (0.049, 1.0), (0.049, 1.11)], 12, PICKLES[i], True, cap0=True, cap1=True, mtx=T)
        mb.lathe([(0.05, 0.98), (0.055, 0.995), (0.055, 1.12), (0.045, 1.14), (0.045, 1.15)], 12, M_JAR, True,
                 cap0=True, cap1=True, mtx=T)
        mb.lathe([(0.049, 1.148), (0.049, 1.172)], 12, [M_RED, M_YEL, M_GRN][i], False, cap1=True, mtx=T)
    # roof: 4 poles, rails, corrugated tin sheet, sign boards
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.cyl((sx * 0.83, sy * 0.42, 0.98), (sx * 0.83, sy * 0.42, 2.0), 0.016, 6, M_COUNTER)
    for sy in (-1, 1):
        mb.box((0, sy * 0.42, 1.99), (1.72, 0.03, 0.03), M_COUNTER)
    for sx in (-1, 1):
        mb.box((sx * 0.83, 0, 1.99), (0.03, 0.87, 0.03), M_COUNTER)
    N = 36
    for i in range(N):
        xa, xb = -0.98 + 1.96 * i / N, -0.98 + 1.96 * (i + 1) / N
        za, zb = 2.02 + 0.012 * math.sin(i * math.pi / 2), 2.02 + 0.012 * math.sin((i + 1) * math.pi / 2)
        mb.face(((xa, -0.62, za), (xb, -0.62, zb), (xb, 0.62, zb), (xa, 0.62, za)), M_TINROOF, out=(0, 0, 1))

    def sign(center, along, normal, length):
        c, a, nrm = Vector(center), Vector(along), Vector(normal)
        rot = Matrix((a, nrm, a.cross(nrm))).transposed().to_4x4()   # local X=along, Y=normal, Z=up
        mb.box(c, (length, 0.02, 0.16), M_YEL, rot)
        for dz in (-0.068, 0.068):
            mb.box(c + nrm * 0.012 + Vector((0, 0, dz)), (length, 0.006, 0.02), M_RED, rot)
        nd = int(length / 0.2)
        for k in range(nd):
            p = c + nrm * 0.012 + a * (-length / 2 + (k + 0.5) * length / nd)
            mb.box(p, (0.07, 0.006, 0.07), M_GRN, rot @ Matrix.Rotation(math.pi / 4, 4, "Y"))
    sign((0, -0.44, 1.89), (1, 0, 0), (0, -1, 0), 1.7)
    sign((0, 0.44, 1.89), (-1, 0, 0), (0, 1, 0), 1.7)
    sign((-0.85, 0, 1.89), (0, 1, 0), (-1, 0, 0), 0.86)
    # hanging bulb
    mb.cyl((0, 0, 2.0), (0, 0, 1.74), 0.003, 4, M_CABLE, smooth=False)
    mb.cyl((0, 0, 1.74), (0, 0, 1.70), 0.016, 8, M_CABLE)
    teardrop_bulb(mb, Vector((0, 0, 1.70)), M_CBULB, length=0.085, rad=0.032, segs=12)
    return mb.finish("FulCart")


# ------------------------------------------------------------------ 5. foil fringe garland
def foil_garland(name, mats, group=4):
    mb = MB()
    L, zf = 8.0, catenary(8.0, 0.5)
    mb.tube(cable_points(L, zf, 32), 0.004, 6, M_CABLE)
    anchor(mb, (0, 0, 0), -1)
    anchor(mb, (L, 0, 0), +1)
    n = int(L / 0.022)
    segs, wid = 6, 0.024
    for i in range(n):
        x = 0.03 + (L - 0.06) * i / (n - 1)
        m = mats[(i // group) % len(mats)]
        length = random.uniform(0.28, 0.46)
        seg = length / segs
        a = random.uniform(0, math.pi)
        sway = Vector((random.uniform(-0.03, 0.03), random.uniform(-0.03, 0.03), 0))
        top = Vector((x, random.uniform(-0.01, 0.01), zf(x) - 0.004))
        rows = []
        for j in range(segs + 1):
            c = top + sway * (j / segs) ** 1.5 + Vector((0, 0, -seg * j))
            ang = a + (1 if j % 2 else -1) * random.uniform(0.6, 1.1) + j * 0.5   # crinkled, twisting foil
            d = Vector((math.cos(ang), math.sin(ang), 0)) * (wid / 2 * (0.6 if j == segs else 1.0))
            rows.append((c - d, c + d))
        for j in range(segs):
            mb.face((rows[j][0], rows[j][1], rows[j + 1][1], rows[j + 1][0]), m)
    return mb.finish(name)


# ------------------------------------------------------------------ 6. triangle bunting
def bunting():
    mb = MB()
    L, zf = 10.0, catenary(10.0, 0.5)
    mb.tube(cable_points(L, zf, 40), 0.004, 6, M_CABLE)
    anchor(mb, (0, 0, 0), -1)
    anchor(mb, (L, 0, 0), +1)
    pitch, w, h = 0.4, 0.29, 0.36
    for i in range(25):
        x0 = 0.055 + i * pitch
        xa, xb, xm = x0, x0 + w, x0 + w / 2
        A = Vector((xa, 0, zf(xa) - 0.004))
        B = Vector((xb, 0, zf(xb) - 0.004))
        M = Vector((xm, -0.012, zf(xm) - 0.004))
        tip = Vector((xm + random.uniform(-0.02, 0.02), random.uniform(0.01, 0.04), zf(xm) - h))
        m = FLAGS[i % len(FLAGS)]
        mb.face((A, M, tip), m, smooth=True)
        mb.face((M, B, tip), m, smooth=True)
        if i < 24:   # warm bulb between flags
            bx = x0 + w + (pitch - w) / 2
            c = Vector((bx, 0, zf(bx)))
            mb.cyl(c, c - Vector((0, 0, 0.025)), 0.008, 6, M_SOCKET, smooth=False)
            mb.sphere(c - Vector((0, 0, 0.048)), 0.024, M_LED, 8, 5)
    return mb.finish("TriangleBunting_10m")


# ------------------------------------------------------------------ 7. icicle light curtain
def icicle_curtain():
    mb = MB()
    L, zf = 10.0, catenary(10.0, 0.15)
    mb.tube(cable_points(L, zf, 40), 0.005, 6, M_CABLE)
    anchor(mb, (0, 0, 0), -1)
    anchor(mb, (L, 0, 0), +1)
    pattern = [0.55, 0.9, 1.3, 1.5, 1.1, 0.75, 0.6, 1.0, 1.4, 0.85]
    for i in range(50):
        x = 0.1 + i * 0.2
        length = pattern[i % len(pattern)] + random.uniform(-0.05, 0.05)
        c = Vector((x, 0, zf(x)))
        mb.tube([c, c - Vector((0, 0, length))], 0.0018, 3, M_CABLE, ref=(1, 0, 0), smooth=False)
        nb = int((length - 0.04) / 0.14) + 1
        for k in range(nb):
            p = c - Vector((0, 0, 0.06 + k * (length - 0.06) / max(1, nb - 1)))
            mb.lathe([(0, p.z - 0.024), (0.016, p.z), (0, p.z + 0.024)], 4, M_LED, False,
                     mtx=Matrix.Translation((p.x, p.y, 0)), phase=math.pi / 4)
    return mb.finish("IcicleLightCurtain_10m")


# ------------------------------------------------------------------ 8. crescent + star bulb frame
def crescent_star_lights():
    mb = MB()
    R = 1.3
    pts, _, _, outer, inner = crescent2d(R, 0.55, 28, 30, gap_deg=95)
    spts, _, sout = star2d(0.48, 0.2, cx=0.6, cy=0.33, rot_deg=90 + 12)
    to3 = lambda u, v, w=0.0: Vector((u, w, v))
    O = [to3(*pts[i]) for i in outer]
    I = [to3(*pts[i]) for i in inner]
    S = [to3(*spts[i]) for i in sout]
    mb.tube(O, 0.012, 4, M_FRAME)
    mb.tube(I, 0.012, 4, M_FRAME)
    mb.tube(S + [S[0]], 0.01, 4, M_FRAME)
    for i in range(3, len(O) - 3, 4):       # ribs between outer and inner arcs
        mb.cyl(O[i], I[i], 0.008, 4, M_FRAME, smooth=False)
    # star cross-bracing (the star hangs on its own wire, like the street pieces)
    for k in (1, 5):
        mb.cyl(S[k - 1], S[k + 3], 0.006, 4, M_FRAME, smooth=False)
    bulbs = resample(O, 0.12) + resample(I, 0.12)[1:-1] + resample(S, 0.1, closed=True)
    for p in bulbs:
        mb.sphere(p + Vector((0, -0.018, 0)), 0.022, M_LED, 6, 3)
    # hanging wires from the two highest frame points up to z = top + 0.3
    zmax = max(p.z for p in O + S)
    hang = [max(O, key=lambda p: p.z - abs(p.x + 0.5)), max(S, key=lambda p: p.z)]
    for p in hang:
        mb.cyl(p, Vector((p.x, 0, zmax + 0.3)), 0.003, 4, M_CABLE, smooth=False)
        mb.torus(Vector((p.x, 0, zmax + 0.32)), 0.02, 0.004, M_STEEL, 8, 4, Matrix.Rotation(math.pi / 2, 4, "X"))
    top = zmax + 0.345
    cx = 0.5 * (min(p.x for p in O + S) + max(p.x for p in O + S))
    for v in mb.bm.verts:
        v.co.x -= cx
        v.co.z -= top
    return mb.finish("CrescentStarLights_3m")


# ------------------------------------------------------------------ 9. arch crescent glow
def arch_crescent():
    mb = MB()
    pts, polys, outline, _, _ = crescent2d(0.5, 0.24, 32, 30, gap_deg=90)
    depth = 0.06
    place = lambda u, v, w: Vector((u, w - depth / 2 - 0.0, v))   # back face at y=0, front at y=-0.06
    mb.slab2d(pts, polys, outline, depth, M_GLOW, place, m_side=M_FRAME, m_back=M_FRAME)
    spts, spolys, sout = star2d(0.12, 0.05, cx=0.24, cy=0.16, rot_deg=90 + 20)
    mb.slab2d(spts, spolys, sout, 0.04, M_GLOW, lambda u, v, w: Vector((u, w - 0.02, v)), m_side=M_FRAME, m_back=M_FRAME)
    xs = [p.co.x for p in mb.bm.verts]; zs = [p.co.z for p in mb.bm.verts]
    cx, cz = (min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2
    for v in mb.bm.verts:
        v.co.x -= cx
        v.co.z -= cz
    return mb.finish("ArchCrescentGlow_1m")


# ------------------------------------------------------------------ build all
PROPS = [
    (fanous("Fanous_Small", 0.35, 6, 1, "candle", 0.085, 0.012, False), os.path.join(DECO, "Lanterns"), 3000),
    (fanous("Fanous_Medium", 0.80, 6, 1, "bulb", 0.035, 0.009, True), os.path.join(DECO, "Lanterns"), 3000),
    (fanous("Fanous_Giant", 3.00, 8, 2, "bulb", 0.035, 0.008, True), os.path.join(DECO, "Lanterns"), 3000),
    (string_lights(), os.path.join(DECO, "StringLights"), 5000),
    (khayamiya_banner(), os.path.join(DECO, "Khayamiya"), 2000),
    (ful_cart(), os.path.join(RAMADAN, "Food"), 15000),
    (foil_garland("FoilFringeGarland_8m_Gold", [M_FOIL_GOLD]), os.path.join(DECO, "Garlands"), 4000),
    (foil_garland("FoilFringeGarland_8m_GoldRed", [M_FOIL_GOLD, M_FOIL_RED]), os.path.join(DECO, "Garlands"), 4000),
    (bunting(), os.path.join(DECO, "Bunting"), 4000),
    (icicle_curtain(), os.path.join(DECO, "StringLights"), 4000),
    (crescent_star_lights(), os.path.join(DECO, "LightShapes"), 4000),
    (arch_crescent(), os.path.join(DECO, "LightShapes"), 4000),
]

stats = {}
for ob, folder, budget in PROPS:
    me = ob.data
    me.calc_loop_triangles()
    z = [v.co.z for v in me.vertices]; x = [v.co.x for v in me.vertices]; y = [v.co.y for v in me.vertices]
    stats[ob.name] = {"faces": len(me.polygons), "tris": len(me.loop_triangles), "budget": budget,
                      "size_xyz": [round(max(x) - min(x), 3), round(max(y) - min(y), 3), round(max(z) - min(z), 3)],
                      "zmin": round(min(z), 3), "zmax": round(max(z), 3)}
    if len(me.polygons) >= budget:
        print("BUDGET_EXCEEDED", ob.name, len(me.polygons), budget)

os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("SAVED_BLEND", OUT_BLEND)

outputs = [OUT_BLEND]
for ob, folder, budget in PROPS:
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, ob.name + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    outputs.append(path)
    print("EXPORTED_GLB", path)

# ------------------------------------------------------------------ preview (props moved only for the render)
LAYOUT = {
    "Fanous_Giant": (-4.3, 0.6, 3.0),
    "FulCart": (-1.7, 0.0, 0.0),
    "Fanous_Small": (0.1, -1.2, 0.0),
    "Fanous_Medium": (0.8, -0.6, 2.0),
    "KhayamiyaBanner_3m": (3.0, 0.4, 2.7),
    "ArchCrescentGlow_1m": (5.4, 0.4, 1.5),
    "StringLights_10m": (-5.0, 1.0, 4.5),
    "TriangleBunting_10m": (-5.0, 2.5, 5.2),
    "FoilFringeGarland_8m_Gold": (-4.5, 4.0, 5.8),
    "FoilFringeGarland_8m_GoldRed": (-3.5, 5.5, 6.3),
    "IcicleLightCurtain_10m": (-5.0, 7.0, 7.5),
    "CrescentStarLights_3m": (3.6, 8.0, 8.4),
}
for name, loc in LAYOUT.items():
    bpy.data.objects[name].location = loc
pv = MB()
pv.face(((-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)), mat("Preview_Ground", (0.30, 0.26, 0.22), 0, 0.9), out=(0, 0, 1))
pv.box((5.4, 0.55, 1.6), (1.6, 0.2, 3.2), mat("Preview_Wall", (0.55, 0.45, 0.35), 0, 0.9))
pv.finish("Preview_Set")
world = bpy.data.worlds.new("Dusk")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
bg.inputs["Color"].default_value = (0.10, 0.13, 0.26, 1)
bg.inputs["Strength"].default_value = 0.9
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 1.6
sun.data.color = (1.0, 0.85, 0.7)
sun.rotation_euler = (math.radians(55), 0, math.radians(-35))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
scene.collection.objects.link(cam)
cam.location = (0.4, -11.5, 2.2)
target = Vector((0.4, 0, 3.6))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 28
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.cycles.transparent_max_bounces = 16
scene.render.resolution_x, scene.render.resolution_y = 1200, 700
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"   # closer to Unity colours, keeps emissive gold saturated
scene.render.filepath = PREVIEW
try:
    bpy.ops.render.render(write_still=True)
    print("PREVIEW", PREVIEW)
    outputs.append(PREVIEW)
except Exception as e:
    print("PREVIEW_FAILED", e)

# ------------------------------------------------------------------ flush + verify outputs
MAGIC = {".glb": [b"glTF"], ".png": [b"\x89PNG"], ".blend": [b"BLENDER", b"\x28\xb5\x2f\xfd"]}
ok = True
report = {}
for p in outputs:
    try:
        with open(p, "rb+") as fh:
            fh.flush()
            os.fsync(fh.fileno())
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
            info["meshes"] = len(gj.get("meshes", []))
            info["nodes"] = [n.get("name") for n in gj.get("nodes", [])]
            info["blend_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "BLEND")
            info["emissive_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("emissiveFactor"))
        report[p] = info
        ok &= good
    except Exception as e:
        report[p] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
