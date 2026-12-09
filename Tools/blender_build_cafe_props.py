"""Build Egyptian street-cafe ("ahwa") props for Heroes of Egypt.

Run headless:
  blender --background --factory-startup --python blender_build_cafe_props.py -- [project_root]

project_root defaults to G:\\GTA Egypt. Every prop is one object, origin at ground centre (Z up, metres,
real-world size) with named Principled-BSDF materials (base colour / metallic / roughness / emission /
alpha only, so it survives glTF -> Unity). Outputs:
  Blender/CafeProps.blend
  Blender/preview_cafe_props.png                     (Cycles CPU, little cafe corner on a pavement)
  HeroesOfEgypt/Assets/_Project/Art/Props/Cafe/<Prop>.glb

Props / orientation:
  AhwaChair, AhwaChair_Green   bentwood (Thonet-style) chair, seat faces -Y (backrest at +Y), origin = footprint centre
  AhwaTable                    55 cm round marble-top pedestal table, 3-foot cast-iron base
  AhwaTable_Square             60 cm square aluminium table, 4 legs
  Shisha                       origin = centre of the glass vase; hose drapes towards +X/-Y onto the ground
  TeaTray                      30 cm brass tray, 2 tea glasses on saucers, teapot, sugar bowl
  TawlaBoard                   open backgammon board 50 x 40 cm (long axis X), checkers + 2 dice
  CafeChairStack               4 AhwaChairs nested, alternately rotated 180 degrees (closing time)
"""
import bpy, bmesh, math, os, sys, json, struct, random
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else r"G:\GTA Egypt"
OUT_BLEND = os.path.join(ROOT, "Blender", "CafeProps.blend")
PREVIEW = os.path.join(ROOT, "Blender", "preview_cafe_props.png")
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Props", "Cafe")
random.seed(1952)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"

TAU = 2 * math.pi
SHARP_ANGLE = math.radians(42)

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


# chairs (linear colours)
CHAIR_BROWN = {"frame": mat("AhwaChair_Wood_DarkVarnish", (0.085, 0.024, 0.010), 0.0, 0.45),
               "seat": mat("AhwaChair_Wood_SeatWorn", (0.16, 0.058, 0.024), 0.0, 0.5)}
CHAIR_GREEN = {"frame": mat("AhwaChair_Paint_FadedGreen", (0.085, 0.20, 0.115), 0.0, 0.62),
               "seat": mat("AhwaChair_Paint_GreenSeatWorn", (0.16, 0.25, 0.15), 0.0, 0.7)}
# tables
M_MARBLE = mat("AhwaTable_Marble_White", (0.78, 0.77, 0.74), 0.0, 0.22)
M_ALU = mat("AhwaTable_Aluminium", (0.72, 0.73, 0.75), 0.9, 0.35)
M_ALU_TOP = mat("AhwaTable_Aluminium_TopSheet", (0.80, 0.81, 0.82), 0.85, 0.28)
M_IRON = mat("AhwaTable_CastIron_PaintedBlack", (0.025, 0.025, 0.027), 0.35, 0.5)
M_RUBBER = mat("AhwaTable_Rubber_Foot", (0.02, 0.02, 0.02), 0.0, 0.9)
# shisha
M_VASE = mat("Shisha_Glass_Green", (0.04, 0.42, 0.20), 0.0, 0.06, alpha=0.45)
M_WATER = mat("Shisha_Water", (0.55, 0.80, 0.72), 0.0, 0.04, alpha=0.30)
M_BRASS = mat("Shisha_Brass", (0.80, 0.55, 0.22), 1.0, 0.3)
M_STEEL = mat("Shisha_Steel", (0.62, 0.63, 0.65), 1.0, 0.3)
M_CLAY = mat("Shisha_Clay_Terracotta", (0.45, 0.13, 0.05), 0.0, 0.8)
M_FOIL = mat("Shisha_Foil", (0.82, 0.82, 0.84), 1.0, 0.3)
M_COAL = mat("Shisha_Charcoal_Glow", (0.9, 0.22, 0.03), 0.0, 0.6, emit=6.0, emit_rgb=(1.0, 0.30, 0.04))
M_ASH = mat("Shisha_Charcoal_Ash", (0.18, 0.17, 0.16), 0.0, 0.95)
M_HOSE = mat("Shisha_Hose_Burgundy", (0.16, 0.02, 0.03), 0.0, 0.55)
M_MOUTH = mat("Shisha_Mouthpiece_Wood", (0.30, 0.13, 0.05), 0.0, 0.4)
# tea tray
M_TBRASS = mat("TeaTray_Brass", (0.78, 0.56, 0.24), 1.0, 0.28)
M_TGLASS = mat("TeaTray_Glass_Clear", (0.86, 0.93, 0.95), 0.0, 0.04, alpha=0.30)
M_TEA = mat("TeaTray_Tea_DarkAmber", (0.16, 0.028, 0.003), 0.0, 0.05, alpha=0.92)
M_PORC = mat("TeaTray_Saucer_Porcelain", (0.85, 0.84, 0.80), 0.0, 0.25)
M_POT = mat("TeaTray_Teapot_Aluminium", (0.70, 0.71, 0.72), 1.0, 0.32)
M_POT_KNOB = mat("TeaTray_Teapot_Bakelite", (0.03, 0.03, 0.03), 0.0, 0.4)
M_SUGAR = mat("TeaTray_Sugar", (0.90, 0.89, 0.86), 0.0, 0.85)
M_SPOON = mat("TeaTray_Spoon_Steel", (0.62, 0.63, 0.65), 1.0, 0.3)
# tawla
M_TFRAME = mat("Tawla_Wood_Frame", (0.14, 0.045, 0.018), 0.0, 0.45)
M_TFIELD = mat("Tawla_Wood_Field", (0.50, 0.30, 0.13), 0.0, 0.55)
M_TDARK = mat("Tawla_Inlay_Ebony", (0.035, 0.018, 0.012), 0.0, 0.35)
M_TPEARL = mat("Tawla_Inlay_Pearl", (0.80, 0.78, 0.70), 0.1, 0.25)
M_CHK_W = mat("Tawla_Checker_Ivory", (0.80, 0.74, 0.60), 0.0, 0.35)
M_CHK_B = mat("Tawla_Checker_Black", (0.03, 0.025, 0.022), 0.0, 0.35)
M_DIE = mat("Tawla_Die_White", (0.88, 0.88, 0.86), 0.0, 0.3)
M_PIP = mat("Tawla_Die_Pip", (0.02, 0.02, 0.02), 0.0, 0.5)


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

    def box(self, c, s, m, rot=None, smooth=False):
        M = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4)) @ Matrix.Diagonal((*s, 1))
        r = bmesh.ops.create_cube(self.bm, size=1.0, matrix=M)
        idx = self.mi(m)
        for f in {f for v in r["verts"] for f in v.link_faces}:
            f.material_index = idx
            f.smooth = smooth
        return r

    def rbox(self, c, s, bevel, m, segs=2, rot=None):
        """Box with rounded (bevelled) edges."""
        r = self.box(c, s, m, rot)
        verts = r["verts"]
        edges = list({e for v in verts for e in v.link_edges})
        others = set(self.bm.faces) - {f for v in verts for f in v.link_faces}
        bmesh.ops.bevel(self.bm, geom=edges + list(verts), offset=bevel, offset_type="OFFSET", segments=segs,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
        idx = self.mi(m)
        for f in set(self.bm.faces) - others:
            f.material_index = idx
            f.smooth = True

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

    def sweep(self, pts, radii, sides, m, smooth=True, caps=True):
        """Round tube along a 3D polyline with parallel-transported frames; radii = float or per-point list."""
        pts = [Vector(p) for p in pts]
        if not isinstance(radii, (list, tuple)):
            radii = [radii] * len(pts)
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
            rings.append([self.bm.verts.new(pts[k] + radii[k] * (math.cos(TAU * i / sides) * nrm +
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
        """Flat rectangular slat between two points; width w along 'side', thickness t."""
        p0, p1 = Vector(p0), Vector(p1)
        z = (p1 - p0).normalized()
        x = Vector(side)
        x = (x - x.dot(z) * z).normalized()
        y = z.cross(x)
        rot = Matrix((x, y, z)).transposed().to_4x4()
        self.box((p0 + p1) / 2, (w, t, (p1 - p0).length), m, rot)

    def mark(self):
        return set(self.bm.verts)   # (bmesh reuses freed slots, so track by identity, not index)

    def since(self, start):
        return [v for v in self.bm.verts if v not in start]

    def transform_since(self, start, M):
        for v in self.since(start):
            v.co = M @ v.co

    def finish(self, name):
        me = bpy.data.meshes.new(name)
        self.bm.normal_update()
        # auto-smooth: hard edges where smooth faces meet at a steep angle (exported as split normals)
        for e in self.bm.edges:
            if len(e.link_faces) == 2 and all(f.smooth for f in e.link_faces):
                try:
                    if e.calc_face_angle() > SHARP_ANGLE:
                        e.smooth = False
                except ValueError:
                    pass
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        return ob


def spline(ctrl, sub):
    """Catmull-Rom through control points, 'sub' samples per span."""
    P = [Vector(c) for c in ctrl]
    out = []
    for i in range(len(P) - 1):
        p0 = P[i - 1] if i > 0 else 2 * P[0] - P[1]
        p3 = P[i + 2] if i + 2 < len(P) else 2 * P[-1] - P[-2]
        p1, p2 = P[i], P[i + 1]
        for s in range(sub):
            t = s / sub
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t +
                              (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-1])
    return out


def Rz(a):
    return Matrix.Rotation(a, 4, "Z")


# ------------------------------------------------------------------ 1. ahwa chair (bentwood)
LEG_R = 0.0125


def chair_geom(mb, M, mats):
    """Thonet-style bentwood cafe chair. Seat faces -Y, backrest at +Y. Origin = footprint centre on the ground."""
    start = mb.mark()
    MF, MS = mats["frame"], mats["seat"]
    # --- seat: round board with rounded edge (lighter, worn top) + bent-wood seat ring under it
    mb.lathe([(0, 0.437), (0.196, 0.437), (0.206, 0.441), (0.210, 0.449), (0.209, 0.458), (0.202, 0.464),
              (0.18, 0.466), (0, 0.467)], 48, [MF] * 5 + [MS] * 2, True)
    mb.lathe([(0.188, 0.410), (0.203, 0.410), (0.204, 0.437), (0.188, 0.437)], 48, MF, True, closed=True)
    # --- front legs: round, slightly tapered, splayed outward
    front = []
    for sx in (-1, 1):
        top, foot = Vector((sx * 0.1223, -0.1223, 0.44)), Vector((sx * 0.160, -0.172, 0.0))
        mb.cyl(foot, top, 0.0110, 10, MF, r1=0.0135)
        front.append((foot, top))
    # --- back: one continuous bent piece = back leg -> upright -> arched top rail -> upright -> back leg
    left = [(-0.176, 0.278, 0.0), (-0.163, 0.245, 0.14), (-0.147, 0.205, 0.30), (-0.131, 0.172, 0.42),
            (-0.133, 0.178, 0.52), (-0.139, 0.200, 0.63), (-0.146, 0.226, 0.735), (-0.138, 0.246, 0.800),
            (-0.104, 0.266, 0.836), (-0.052, 0.277, 0.851), (0.0, 0.280, 0.854)]
    ctrl = left + [(-x, y, z) for x, y, z in reversed(left[:-1])]
    path = spline(ctrl, 3)
    mb.sweep(path, LEG_R, 8, MF)
    # --- lower back rail (curved, follows the seat circle) at z 0.56
    Rr, cy_r = 0.236, 0.0
    th_max = math.asin(0.141 / Rr)
    rail = [Vector((Rr * math.sin(th), cy_r + Rr * math.cos(th) - 0.036, 0.565))
            for th in [(-th_max + 2 * th_max * k / 8) for k in range(9)]]
    mb.sweep(rail, 0.0085, 8, MF)
    # --- 4 vertical back slats from the lower rail up into the arched top rail
    arch = [p for p in path if p.z > 0.79]
    for xs in (-0.084, -0.028, 0.028, 0.084):
        th = math.asin(xs / Rr)
        lo = Vector((xs, Rr * math.cos(th) - 0.036, 0.565))
        hi = min(arch, key=lambda p: abs(p.x - xs))
        hi = Vector((xs, hi.y, hi.z - 0.004))
        mb.bar(lo, hi, 0.030, 0.009, MF, side=(math.cos(th), -math.sin(th), 0))
    # --- stretcher ring (round bent-wood ring joining the four legs at z 0.20)
    zr = 0.20
    fx = front[1][0].lerp(front[1][1], zr / 0.44)
    lower = [p for p in path[:len(path) // 2] if p.z < 0.43]
    bk = None
    for a, b in zip(lower, lower[1:]):
        if (a.z - zr) * (b.z - zr) <= 0:
            bk = a.lerp(b, (zr - a.z) / (b.z - a.z))
            break
    # ellipse through the four legs (legs at ~45 deg in normalised coords, like a real Thonet ring), set
    # slightly inside the leg centres so the ring touches the legs from the inside
    x1, y1, x2, y2 = abs(fx.x), fx.y, abs(bk.x), bk.y
    a = (x1 + x2) / 2 / math.sqrt(0.5) - 0.017
    b = (y2 - y1) / 2 / math.sqrt(0.5) - 0.017
    yc = (y1 + y2) / 2
    ring = [Vector((a * math.sin(TAU * k / 36), yc + b * math.cos(TAU * k / 36), zr)) for k in range(37)]
    mb.sweep(ring, 0.0085, 6, MF, caps=False)
    # --- recentre on footprint, flatten feet onto the ground, then place
    vs = mb.since(start)
    for v in vs:
        if v.co.z < 0:
            v.co.z = 0.0
    xs_ = [v.co.x for v in vs]
    ys_ = [v.co.y for v in vs]
    off = Vector(((min(xs_) + max(xs_)) / 2, (min(ys_) + max(ys_)) / 2, 0))
    for v in vs:
        v.co -= off
    mb.transform_since(start, M)


def ahwa_chair(name, mats):
    mb = MB()
    chair_geom(mb, Matrix.Identity(4), mats)
    return mb.finish(name)


def chair_stack():
    mb = MB()
    h = 0.17
    for k in range(4):
        chair_geom(mb, Matrix.Translation((0, 0, k * h)) @ Rz(math.pi * (k % 2)), CHAIR_BROWN)
    return mb.finish("CafeChairStack")


# ------------------------------------------------------------------ 2. tables
def ahwa_table():
    mb = MB()
    # marble top with rounded edge + thin aluminium rim band
    mb.lathe([(0, 0.680), (0.262, 0.680), (0.268, 0.683), (0.270, 0.690), (0.268, 0.697), (0.262, 0.700), (0, 0.700)],
             48, M_MARBLE, True)
    mb.lathe([(0.270, 0.676), (0.276, 0.676), (0.277, 0.703), (0.270, 0.703)], 48, M_ALU, True, closed=True)
    # spider plate + pedestal column (cast iron)
    mb.lathe([(0, 0.665), (0.075, 0.665), (0.08, 0.672), (0.08, 0.680), (0, 0.680)], 16, M_IRON, True)
    mb.lathe([(0.030, 0.090), (0.046, 0.100), (0.042, 0.125), (0.030, 0.150), (0.024, 0.20), (0.021, 0.30),
              (0.020, 0.42), (0.027, 0.440), (0.030, 0.455), (0.027, 0.470), (0.020, 0.485), (0.020, 0.60),
              (0.026, 0.640), (0.034, 0.665)], 16, M_IRON, True)
    mb.lathe([(0, 0.075), (0.050, 0.075), (0.056, 0.085), (0.050, 0.100), (0, 0.105)], 16, M_IRON, True)
    # three curved cast feet
    for k in range(3):
        a = TAU * k / 3 - math.pi / 2
        d = Vector((math.cos(a), math.sin(a), 0))
        ctrl = [(0.03, 0.095), (0.09, 0.090), (0.16, 0.062), (0.215, 0.030), (0.245, 0.018)]
        pts = [d * r + Vector((0, 0, z)) for r, z in ctrl]
        path = spline(pts, 3)
        rad = [0.021 - 0.009 * i / (len(path) - 1) for i in range(len(path))]
        mb.sweep(path, rad, 8, M_IRON)
        pad = d * 0.247
        mb.lathe([(0, 0.0), (0.022, 0.0), (0.024, 0.006), (0.018, 0.014), (0, 0.016)], 10, M_IRON, True,
                 mtx=Matrix.Translation((pad.x, pad.y, 0)))
    return mb.finish("AhwaTable")


def ahwa_table_square():
    mb = MB()
    mb.rbox((0, 0, 0.6875), (0.60, 0.60, 0.025), 0.006, M_ALU_TOP, segs=2)
    # apron frame under the top
    for s in (-1, 1):
        mb.box((0, s * 0.262, 0.655), (0.50, 0.012, 0.04), M_ALU)
        mb.box((s * 0.262, 0, 0.655), (0.012, 0.50, 0.04), M_ALU)
    # four thin square aluminium legs + rubber feet
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.rbox((sx * 0.262, sy * 0.262, 0.3475), (0.026, 0.026, 0.635), 0.003, M_ALU, segs=1)
            mb.box((sx * 0.262, sy * 0.262, 0.015), (0.029, 0.029, 0.03), M_RUBBER)
    # low cross stretchers
    for s in (-1, 1):
        mb.box((s * 0.262, 0, 0.13), (0.014, 0.50, 0.02), M_ALU)
    return mb.finish("AhwaTable_Square")


# ------------------------------------------------------------------ 3. shisha
def shisha():
    mb = MB()
    # glass vase (open shell, double sided) + water inside
    mb.lathe([(0, 0.0), (0.072, 0.0), (0.084, 0.008), (0.103, 0.045), (0.112, 0.090), (0.107, 0.135),
              (0.088, 0.180), (0.058, 0.222), (0.040, 0.252), (0.034, 0.275), (0.036, 0.290)], 32, M_VASE, True)
    mb.lathe([(0, 0.006), (0.072, 0.006), (0.082, 0.013), (0.099, 0.048), (0.106, 0.090), (0.105, 0.11), (0, 0.11)],
             32, M_WATER, True)
    # downstem into the water
    mb.cyl((0, 0, 0.29), (0, 0, 0.05), 0.0075, 8, M_STEEL)
    # grommet collar + decorated brass stem (bulges), tray, upper stem
    mb.lathe([(0.030, 0.270), (0.045, 0.276), (0.047, 0.300), (0.030, 0.305)], 24, M_BRASS, True)
    mb.lathe([(0.044, 0.300), (0.030, 0.312), (0.016, 0.322), (0.015, 0.355), (0.028, 0.370), (0.035, 0.390),
              (0.028, 0.410), (0.015, 0.425), (0.014, 0.460), (0.023, 0.468), (0.025, 0.478), (0.016, 0.488),
              (0.013, 0.545), (0.013, 0.565), (0.022, 0.578), (0.029, 0.592), (0.022, 0.606), (0.012, 0.620),
              (0.012, 0.650), (0.020, 0.658), (0.020, 0.664), (0.012, 0.670)], 16, M_BRASS, True)
    mb.lathe([(0, 0.548), (0.050, 0.548), (0.104, 0.560), (0.118, 0.574), (0.113, 0.576), (0.100, 0.566),
              (0.050, 0.556), (0, 0.556)], 32, M_BRASS, True)
    # hose port
    mb.cyl((0.02, 0, 0.392), (0.072, 0, 0.398), 0.0075, 8, M_BRASS)
    mb.cyl((0.064, 0, 0.397), (0.080, 0, 0.399), 0.0115, 10, M_BRASS)
    # clay head, foil, glowing charcoal
    mb.lathe([(0, 0.666), (0.016, 0.666), (0.024, 0.680), (0.036, 0.696), (0.046, 0.712), (0.051, 0.728),
              (0.052, 0.735), (0.046, 0.736), (0, 0.736)], 20, M_CLAY, True)
    mb.lathe([(0.0535, 0.732), (0.050, 0.738), (0.030, 0.7415), (0, 0.7425)], 20, M_FOIL, True)
    for i, (r, a) in enumerate(((0.024, 0.3), (0.024, 2.4), (0.022, 4.4), (0.0, 0.0))):
        if i == 3:
            continue
        c = Vector((r * math.cos(a), r * math.sin(a), 0.7415 + 0.010))
        rot = Matrix.Rotation(random.uniform(0, TAU), 4, "Z") @ Matrix.Rotation(random.uniform(-0.15, 0.15), 4, "X")
        mb.rbox(c, (0.024, 0.024, 0.020), 0.003, M_COAL if i != 1 else M_COAL, segs=1, rot=rot)
    mb.rbox((0.0, 0.0, 0.7415 + 0.009), (0.022, 0.022, 0.018), 0.003, M_ASH, segs=1, rot=Rz(0.7))
    # hose: hangs from the port in a loose curve down onto the ground, wooden mouthpiece at the end
    ctrl = [(0.080, 0, 0.399), (0.115, -0.006, 0.385), (0.170, -0.022, 0.31), (0.225, -0.045, 0.19),
            (0.268, -0.075, 0.08), (0.300, -0.115, 0.024), (0.335, -0.175, 0.012), (0.36, -0.245, 0.012)]
    path = spline(ctrl, 4)
    mb.sweep(path, 0.011, 8, M_HOSE)
    mb.cyl((0.080, 0, 0.399), (0.098, -0.002, 0.397), 0.0135, 10, M_BRASS)
    end = path[-1]
    d = (path[-1] - path[-2]).normalized()
    d = Vector((d.x, d.y, 0.0)).normalized()
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    T = Matrix.Translation(end - d * 0.01 + Vector((0, 0, 0.004))) @ rot
    mb.lathe([(0, 0), (0.012, 0.0), (0.0145, 0.02), (0.016, 0.05), (0.013, 0.085), (0.009, 0.115), (0.0065, 0.135),
              (0.007, 0.142), (0, 0.145)], 10, M_MOUTH, True, mtx=T)
    return mb.finish("Shisha")


# ------------------------------------------------------------------ 4. tea tray
def tea_glass(mb, x, y, z0):
    T = Matrix.Translation((x, y, 0))
    # small porcelain saucer
    mb.lathe([(0, z0), (0.026, z0), (0.030, z0 + 0.003), (0.044, z0 + 0.010), (0.046, z0 + 0.013), (0.043, z0 + 0.013),
              (0.028, z0 + 0.0065), (0, z0 + 0.0065)], 20, M_PORC, True, mtx=T)
    g0 = z0 + 0.0065
    # clear tea glass (slightly flared "estikana") + dark amber tea
    mb.lathe([(0, g0), (0.019, g0), (0.0205, g0 + 0.004), (0.0215, g0 + 0.030), (0.0205, g0 + 0.050),
              (0.0225, g0 + 0.070), (0.0255, g0 + 0.084)], 16, M_TGLASS, True, mtx=T)
    mb.lathe([(0, g0 + 0.006), (0.0185, g0 + 0.006), (0.0200, g0 + 0.030), (0.0190, g0 + 0.050), (0.0205, g0 + 0.066),
              (0, g0 + 0.066)], 16, M_TEA, True, mtx=T)


def tea_tray():
    mb = MB()
    mb.lathe([(0, 0.0), (0.138, 0.0), (0.146, 0.006), (0.152, 0.020), (0.155, 0.024), (0.151, 0.025), (0.146, 0.020),
              (0.138, 0.007), (0, 0.007)], 48, M_TBRASS, True)
    tea_glass(mb, 0.075, 0.035, 0.007)
    tea_glass(mb, 0.045, -0.072, 0.007)
    # small aluminium teapot (spout towards -X/-Y, handle towards +X/+Y)
    px, py = -0.045, 0.045
    T = Matrix.Translation((px, py, 0))
    mb.lathe([(0, 0.007), (0.038, 0.007), (0.046, 0.016), (0.052, 0.040), (0.050, 0.065), (0.040, 0.088),
              (0.030, 0.098), (0.029, 0.106), (0.031, 0.108)], 20, M_POT, True, mtx=T)
    mb.lathe([(0.032, 0.106), (0.030, 0.112), (0.018, 0.122), (0.006, 0.126), (0.006, 0.130)], 20, M_POT, True, mtx=T)
    mb.sphere((px, py, 0.134), 0.008, M_POT_KNOB, 10, 6)
    a = math.radians(225)
    d = Vector((math.cos(a), math.sin(a), 0))
    base = Vector((px, py, 0)) + d * 0.040
    spout = [base + Vector((0, 0, 0.035)), base + d * 0.022 + Vector((0, 0, 0.058)),
             base + d * 0.040 + Vector((0, 0, 0.090)), base + d * 0.052 + Vector((0, 0, 0.108))]
    sp = spline(spout, 3)
    mb.sweep(sp, [0.0095 - 0.0045 * i / (len(sp) - 1) for i in range(len(sp))], 8, M_POT)
    hd = -d
    hb = Vector((px, py, 0))
    handle = [hb + hd * 0.036 + Vector((0, 0, 0.092)), hb + hd * 0.068 + Vector((0, 0, 0.098)),
              hb + hd * 0.080 + Vector((0, 0, 0.065)), hb + hd * 0.068 + Vector((0, 0, 0.030)),
              hb + hd * 0.046 + Vector((0, 0, 0.025))]
    mb.sweep(spline(handle, 3), 0.0055, 6, M_POT_KNOB)
    # brass sugar bowl with sugar
    T = Matrix.Translation((-0.065, -0.075, 0))
    mb.lathe([(0, 0.007), (0.020, 0.007), (0.024, 0.014), (0.032, 0.030), (0.036, 0.048), (0.038, 0.052),
              (0.035, 0.052), (0.030, 0.034), (0.020, 0.016), (0, 0.016)], 20, M_TBRASS, True, mtx=T)
    mb.lathe([(0.033, 0.044), (0.025, 0.048), (0.012, 0.051), (0, 0.052)], 20, M_SUGAR, True, mtx=T)
    # tea spoon resting in the sugar
    mb.cyl((-0.065, -0.075, 0.048), (-0.030, -0.060, 0.075), 0.0018, 4, M_SPOON)
    return mb.finish("TeaTray")


# ------------------------------------------------------------------ 5. tawla (backgammon) board
PIPS = {1: [(0, 0)], 2: [(-1, -1), (1, 1)], 3: [(-1, -1), (0, 0), (1, 1)], 4: [(-1, -1), (1, -1), (-1, 1), (1, 1)],
        5: [(-1, -1), (1, -1), (-1, 1), (1, 1), (0, 0)], 6: [(-1, -1), (1, -1), (-1, 1), (1, 1), (-1, 0), (1, 0)]}


def die(mb, c, rz, faces):
    s = 0.015
    M = Matrix.Translation(Vector(c)) @ Rz(rz)
    mb.rbox(c, (s, s, s), 0.0022, M_DIE, segs=1, rot=Rz(rz))
    # pips on top (+Z), front (-Y) and right (+X) faces
    for n, (nrm, u, v) in zip(faces, (((0, 0, 1), (1, 0, 0), (0, 1, 0)),
                                      ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
                                      ((1, 0, 0), (0, 1, 0), (0, 0, 1)))):
        nrm, u, v = Vector(nrm), Vector(u), Vector(v)
        for a, b in PIPS[n]:
            p = nrm * (s / 2 + 0.0002) + u * a * 0.0040 + v * b * 0.0040
            q = 0.0012
            pts = [M @ (p + u * du * q + v * dv * q) for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            mb.face(pts, M_PIP, out=(M.to_3x3() @ nrm))


def checker(mb, x, y, z, m):
    mb.lathe([(0, z), (0.0128, z), (0.0145, z + 0.0016), (0.0145, z + 0.0064), (0.0128, z + 0.008), (0, z + 0.008)],
             12, m, True)


def tawla_board():
    mb = MB()
    W, D, T, H, R = 0.50, 0.40, 0.012, 0.034, 0.018
    for side in (-1, 1):
        cx = side * W / 4
        mb.box((cx, 0, T / 2), (W / 2, D, T), M_TFRAME)
        mb.face(((cx - W / 4 + R, -D / 2 + R, T + 0.0003), (cx + W / 4 - R, -D / 2 + R, T + 0.0003),
                 (cx + W / 4 - R, D / 2 - R, T + 0.0003), (cx - W / 4 + R, D / 2 - R, T + 0.0003)), M_TFIELD, out=(0, 0, 1))
        for sy in (-1, 1):
            mb.rbox((cx, sy * (D / 2 - R / 2), H / 2), (W / 2, R, H), 0.003, M_TFRAME, segs=1)
            # pearl inlay line on the rail top
            mb.face(((cx - W / 4 + 0.012, sy * (D / 2 - R / 2) - 0.002, H + 0.0002),
                     (cx + W / 4 - 0.012, sy * (D / 2 - R / 2) - 0.002, H + 0.0002),
                     (cx + W / 4 - 0.012, sy * (D / 2 - R / 2) + 0.002, H + 0.0002),
                     (cx - W / 4 + 0.012, sy * (D / 2 - R / 2) + 0.002, H + 0.0002)), M_TPEARL, out=(0, 0, 1))
        for ex in (cx - W / 4 + R / 2, cx + W / 4 - R / 2):
            mb.rbox((ex, 0, H / 2), (R, D - 2 * R + 0.002, H), 0.003, M_TFRAME, segs=1)
    # 24 inlaid points (6 per quadrant), alternating ebony / mother-of-pearl
    fw = W / 2 - 2 * R
    pw = fw / 6
    plen = 0.15
    centres = {}
    for side in (-1, 1):
        x0 = side * W / 4 - fw / 2
        for sy in (-1, 1):
            yb = sy * (D / 2 - R)
            for i in range(6):
                xa, xb = x0 + i * pw, x0 + (i + 1) * pw
                m = M_TDARK if (i + (sy > 0)) % 2 == 0 else M_TPEARL
                mb.face(((xa + 0.001, yb, T + 0.0006), (xb - 0.001, yb, T + 0.0006),
                         ((xa + xb) / 2, yb - sy * plen, T + 0.0006)), m, out=(0, 0, 1))
                centres[(side, sy, i)] = ((xa + xb) / 2, yb)
    # checkers on a few points (stacked along the point from the edge)
    layout = [((-1, 1, 0), M_CHK_W, 3), ((-1, -1, 4), M_CHK_B, 3), ((1, -1, 5), M_CHK_W, 2), ((1, 1, 1), M_CHK_B, 2),
              ((-1, 1, 3), M_CHK_B, 1), ((1, -1, 2), M_CHK_W, 1)]
    for key, m, n in layout:
        x, yb = centres[key]
        sy = key[1]
        for k in range(n):
            s0 = mb.mark()
            checker(mb, 0, 0, 0, m)
            mb.transform_since(s0, Matrix.Translation((x, yb - sy * (0.0145 + 0.001 + k * 0.0295), T + 0.0006)))
    # two checkers waiting on the bar (stacked)
    for k, m in enumerate((M_CHK_W, M_CHK_B)):
        s0 = mb.mark()
        checker(mb, 0, 0, 0, m)
        mb.transform_since(s0, Matrix.Translation((0.0, 0.06, H + k * 0.008)))
    die(mb, (0.08, 0.012, T + 0.0075), 0.35, (5, 2, 3))
    die(mb, (0.115, -0.022, T + 0.0075), -0.5, (3, 1, 2))
    return mb.finish("TawlaBoard")


# ------------------------------------------------------------------ build all
PROPS = [
    (ahwa_chair("AhwaChair", CHAIR_BROWN), 4000),
    (ahwa_chair("AhwaChair_Green", CHAIR_GREEN), 4000),
    (ahwa_table(), 3000),
    (ahwa_table_square(), 3000),
    (shisha(), 5000),
    (tea_tray(), 3000),
    (tawla_board(), 2000),
    (chair_stack(), 6000),
]

stats = {}
for ob, budget in PROPS:
    me = ob.data
    me.calc_loop_triangles()
    z = [v.co.z for v in me.vertices]; x = [v.co.x for v in me.vertices]; y = [v.co.y for v in me.vertices]
    stats[ob.name] = {"faces": len(me.polygons), "tris": len(me.loop_triangles), "budget": budget,
                      "size_xyz": [round(max(x) - min(x), 3), round(max(y) - min(y), 3), round(max(z) - min(z), 3)],
                      "centre_xy": [round((max(x) + min(x)) / 2, 3), round((max(y) + min(y)) / 2, 3)],
                      "zmin": round(min(z), 4), "zmax": round(max(z), 3),
                      "materials": [m.name for m in me.materials]}
    if len(me.polygons) >= budget:
        print("BUDGET_EXCEEDED", ob.name, len(me.polygons), budget)

os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("SAVED_BLEND", OUT_BLEND)


def fsync(p):
    with open(p, "r+b") as fh:
        fh.flush()
        os.fsync(fh.fileno())


fsync(OUT_BLEND)
outputs = [OUT_BLEND]
os.makedirs(OUT_DIR, exist_ok=True)
for ob, budget in PROPS:
    path = os.path.join(OUT_DIR, ob.name + ".glb")
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    fsync(path)
    outputs.append(path)
    print("EXPORTED_GLB", path)

# ------------------------------------------------------------------ preview: a little cafe corner (render only)
OB = {ob.name: ob for ob, _ in PROPS}


def place(name, loc, rz=0.0, copy=False):
    ob = OB[name]
    if copy:
        ob = bpy.data.objects.new(name + "_pv", ob.data)
        scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (0, 0, rz)
    return ob


def face_to(pos, target):
    """rotation so the chair front (-Y) points from pos to target"""
    return math.atan2(target[0] - pos[0], -(target[1] - pos[1]))


T1 = (0.0, 0.0)
place("AhwaTable", (*T1, 0))
place("TeaTray", (T1[0] - 0.03, T1[1] - 0.02, 0.700), 0.4)
c1 = (-0.58, -0.12); place("AhwaChair", (*c1, 0), face_to(c1, T1))
c2 = (0.38, 0.52); place("AhwaChair", (*c2, 0), face_to(c2, T1) + 0.25, copy=True)
place("Shisha", (-0.62, -0.72, 0), -0.5)
T2 = (1.75, 0.35)
place("AhwaTable_Square", (*T2, 0), 0.08)
place("TawlaBoard", (T2[0], T2[1], 0.700), 0.08)
g1 = (T2[0] - 0.56, T2[1] - 0.05); place("AhwaChair_Green", (*g1, 0), face_to(g1, T2) - 0.15)
g2 = (T2[0] + 0.58, T2[1] + 0.04); place("AhwaChair_Green", (*g2, 0), face_to(g2, T2) + 0.1, copy=True)
place("CafeChairStack", (-1.65, 1.05, 0), 0.3)

pv = MB()
M_PAVE = mat("Preview_Pavement", (0.33, 0.29, 0.24), 0, 0.85)
M_PAVE2 = mat("Preview_Pavement_Joint", (0.22, 0.19, 0.16), 0, 0.9)
pv.face(((-40, -40, -0.13), (40, -40, -0.13), (40, 40, -0.13), (-40, 40, -0.13)),
        mat("Preview_Asphalt", (0.06, 0.06, 0.065), 0, 0.9), out=(0, 0, 1))
pv.box((0.5, 0, -0.0655), (9.0, 4.8, 0.129), M_PAVE2)
for i in range(-10, 12):
    for j in range(-6, 5):
        x0, y0 = i * 0.40, j * 0.40
        pv.face(((x0 + 0.006, y0 + 0.006, 0), (x0 + 0.394, y0 + 0.006, 0), (x0 + 0.394, y0 + 0.394, 0),
                 (x0 + 0.006, y0 + 0.394, 0)), M_PAVE, out=(0, 0, 1))
pv.box((0.5, 1.75, 1.6), (9.0, 0.3, 3.2), mat("Preview_Wall_Ochre", (0.55, 0.36, 0.16), 0, 0.9))
pv.box((0.9, 1.59, 1.15), (1.3, 0.04, 2.3), mat("Preview_ShopDoor_Dark", (0.05, 0.04, 0.035), 0, 0.6))
pv.box((0.5, 1.58, 2.55), (9.0, 0.06, 0.1), mat("Preview_Wall_Trim", (0.10, 0.22, 0.18), 0, 0.7))
pv.box((0.5, -2.46, -0.06), (9.0, 0.16, 0.14), mat("Preview_Kerb", (0.5, 0.5, 0.48), 0, 0.8))
pv.finish("Preview_Set")

world = bpy.data.worlds.new("Afternoon")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
bg.inputs["Color"].default_value = (0.55, 0.62, 0.75, 1)
bg.inputs["Strength"].default_value = 0.8
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 3.2
sun.data.color = (1.0, 0.88, 0.72)
sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
scene.collection.objects.link(cam)
cam.location = (0.25, -4.1, 1.75)
target = Vector((0.15, 0.25, 0.48))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 30
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.cycles.transparent_max_bounces = 16
scene.render.resolution_x, scene.render.resolution_y = 1200, 700
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
scene.render.filepath = PREVIEW
try:
    bpy.ops.render.render(write_still=True)
    fsync(PREVIEW)
    print("PREVIEW", PREVIEW)
    outputs.append(PREVIEW)
except Exception as e:
    print("PREVIEW_FAILED", e)

# ------------------------------------------------------------------ verify outputs
MAGIC = {".glb": [b"glTF"], ".png": [b"\x89PNG"], ".blend": [b"BLENDER", b"\x28\xb5\x2f\xfd"]}
ok = True
report = {}
for p in outputs:
    try:
        fsync(p)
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
