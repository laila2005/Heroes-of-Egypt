"""Build an AVIATION KIT for Heroes of Egypt (air ambulance, airliner, helipad, control tower, airport terminal).

Run headless (re-runnable, overwrites only its own outputs):
  blender -b --factory-startup --python blender_build_aviation_kit.py -- [project_root] [--norender]
          [--check=<dir>]   (optional: also keep every single preview view as its own PNG in <dir>)

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/Aviation/Helicopter_AirAmbulance.glb   EC135/H145-like twin-skid air ambulance
  HeroesOfEgypt/Assets/_Project/Art/Aviation/Plane_Airliner.glb            generic twin-engine narrow-body airliner
  HeroesOfEgypt/Assets/_Project/Art/Aviation/Helipad.glb                   22 x 22 m pad, H + touchdown circle + lights
  HeroesOfEgypt/Assets/_Project/Art/Aviation/ControlTower.glb              ~46 m airport control tower
  HeroesOfEgypt/Assets/_Project/Art/Aviation/Terminal_Airport.glb          220 x 60 m terminal, wavy roof, jet bridges
  HeroesOfEgypt/Assets/_Project/Art/Aviation/aviation_kit.json             manifest (Unity local coordinates)
  Blender/preview_aviation_kit.png                                         Cycles CPU preview (grid of views)

Orientation / origin (same convention as Tools/blender_build_buses.py):
  FRONT faces Blender -Y (= Unity +Z after glTFast). Left = Blender +X (= Unity -X). Up = Blender +Z (= Unity +Y).
  Unity local position = (-x, z, -y) of the Blender position. Real metres. The JSON is written in Unity coordinates.
  Helicopter : origin on the ground, centred between the skids (rotor mast is right above it).
  Airliner   : origin on the ground under the main gear (between the two main legs), nose towards Unity +Z.
  Helipad    : origin at the centre of the TOP surface (top at y = 0, slab goes down to y = -0.15).
  Tower      : origin at the ground centre of the shaft / podium; entrance door faces Unity +Z.
  Terminal   : origin at the ground centre of the 220 x 60 m glass box; LANDSIDE (entrance, sign) faces Unity +Z,
               AIRSIDE (jet bridges) faces Unity -Z.
Hierarchy in each .glb:  <Model> (empty) -> named mesh objects (see the JSON "objects" list) [+ hook empties]
  The helicopter's MainRotor / TailRotor and the terminal's JetBridge_* objects have their origin at their pivot.
Materials: Principled BSDF plain colours only (base colour / metallic / roughness / emission), glTF friendly.
  Every glass material has "Glass" in its name (Unity makes those transparent); an opaque dark interior surface
  sits behind each glass surface so the models also look right with transparent glass.
Text: "AMBULANCE" (helicopter boom, both sides) and "CAIRO INTERNATIONAL AIRPORT" (terminal sign) are real meshes made
  from a font. No airline names, real logos or brands anywhere.
"""
import bpy, bmesh, math, os, sys, json, struct, tempfile, shutil
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
CHECK = next((a.split("=", 1)[1] for a in argv if a.startswith("--check=")), None)
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Aviation")
OUT_JSON = os.path.join(OUT_DIR, "aviation_kit.json")
PREVIEW = os.path.join(ROOT, "Blender", "preview_aviation_kit.png")
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(os.path.dirname(PREVIEW), exist_ok=True)

TAU = 2 * math.pi
D2R = math.pi / 180.0
SHARP_ANGLE = math.radians(40)
OUTPUTS = []

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"


def fsync(p):
    with open(p, "r+b") as fh:
        fh.flush()
        os.fsync(fh.fileno())


# ------------------------------------------------------------------ colour helpers
def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def lin(h):
    c = hexc(h)
    return tuple(float(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c)


def to_unity(p):
    """Blender (x, y, z) -> Unity local (glTFast mirrors X): (-x, z, -y)"""
    x, y, z = p
    return [round(-x + 0.0, 3), round(z + 0.0, 3), round(-y + 0.0, 3)]


# ------------------------------------------------------------------ materials (Principled BSDF only)
MATS, TILE = {}, {}


def mat(name, rgb=(0.8, 0.8, 0.8), rough=0.6, metal=0.0, emit=None, emit_strength=0.0, double=False):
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
    m.use_backface_culling = not double
    m.diffuse_color = (*rgb, 1)
    m.roughness = rough
    m.metallic = metal
    MATS[name] = m
    TILE[name] = 1.0
    return m


# ------------------------------------------------------------------ mesh builder (MB from the bus / civic kits + extras)
SIDES = {"-z": lambda a, b: [(a[0], a[1], a[2]), (a[0], b[1], a[2]), (b[0], b[1], a[2]), (b[0], a[1], a[2])],
         "+z": lambda a, b: [(a[0], a[1], b[2]), (b[0], a[1], b[2]), (b[0], b[1], b[2]), (a[0], b[1], b[2])],
         "-y": lambda a, b: [(a[0], a[1], a[2]), (b[0], a[1], a[2]), (b[0], a[1], b[2]), (a[0], a[1], b[2])],
         "+y": lambda a, b: [(b[0], b[1], a[2]), (a[0], b[1], a[2]), (a[0], b[1], b[2]), (b[0], b[1], b[2])],
         "-x": lambda a, b: [(a[0], b[1], a[2]), (a[0], a[1], a[2]), (a[0], a[1], b[2]), (a[0], b[1], b[2])],
         "+x": lambda a, b: [(b[0], a[1], a[2]), (b[0], b[1], a[2]), (b[0], b[1], b[2]), (b[0], a[1], b[2])]}
SIDE_N = {"-z": (0, 0, -1), "+z": (0, 0, 1), "-y": (0, -1, 0), "+y": (0, 1, 0), "-x": (-1, 0, 0), "+x": (1, 0, 0)}


class MB:
    def __init__(self):
        self.bm = bmesh.new()
        self.uvl = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []

    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def face(self, pts, m, out=None, smooth=False):
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        return self.fv(vs, m, out, smooth)

    def fv(self, vs, m, out=None, smooth=False):
        f = self.bm.faces.new(vs)
        f.material_index = self.mi(m)
        f.smooth = smooth
        if out is not None:
            f.normal_update()
            if f.normal.dot(Vector(out)) < 0:
                f.normal_flip()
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
                out = M4.to_3x3() @ Vector(SIDE_N[k])
            else:
                out = SIDE_N[k]
            self.face(pts, m, out=out)

    def box(self, c, s, m, rot=None, skip=()):
        M4 = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4))
        h = [x / 2 for x in s]
        self.bmm((-h[0], -h[1], -h[2]), h, m, skip, M4=M4)

    def revolve(self, prof, segs, mats, mtx=None, phase=0.0, smooth=True):
        """revolve an (r, z) profile about local Z. The outside of the surface is on the RIGHT of the travel
        direction in the (r, z) plane: going up at r > 0 faces outward, going outward at constant z faces -z."""
        mtx = mtx if mtx is not None else Matrix.Identity(4)
        rot3 = mtx.to_3x3()
        ms = mats if isinstance(mats, list) else [mats] * (len(prof) - 1)
        rings = []
        for r, z in prof:
            if r < 1e-7:
                rings.append([self.bm.verts.new(mtx @ Vector((0, 0, z)))])
            else:
                rings.append([self.bm.verts.new(mtx @ Vector((r * math.cos(phase + TAU * i / segs),
                                                               r * math.sin(phase + TAU * i / segs), z)))
                              for i in range(segs)])
        for si in range(len(prof) - 1):
            A, B = rings[si], rings[si + 1]
            if len(A) == 1 and len(B) == 1:
                continue
            (r0, z0), (r1, z1) = prof[si], prof[si + 1]
            nr, nz = (z1 - z0), -(r1 - r0)
            idx = self.mi(ms[si])
            for i in range(segs):
                j = (i + 1) % segs
                if len(A) == 1:
                    vs = (A[0], B[i], B[j])
                elif len(B) == 1:
                    vs = (A[i], A[j], B[0])
                else:
                    vs = (A[i], A[j], B[j], B[i])
                f = self.bm.faces.new(vs)
                f.material_index = idx
                f.smooth = smooth
                a = phase + TAU * (i + 0.5) / segs
                exp = rot3 @ Vector((nr * math.cos(a), nr * math.sin(a), nz))
                f.normal_update()
                if f.normal.dot(exp) < 0:
                    f.normal_flip()

    def cyl(self, p0, p1, r, segs, m, caps=True, smooth=True):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        prof = [(r, 0.0), (r, d.length)]
        if caps:
            prof = [(0.0, 0.0)] + prof + [(0.0, d.length)]
        self.revolve(prof, segs, m, Matrix.Translation(p0) @ rot, smooth=smooth)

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
        x.normalize()
        y = z.cross(x)
        rot = Matrix((x, y, z)).transposed().to_4x4()
        self.box((p0 + p1) / 2, (w, t, (p1 - p0).length), m, rot)

    def ring_loft(self, rings, m, cap0=False, cap1=False, smooth=True):
        """loft through rings of equal point count; winding fixed by an area-weighted vote (works for mirrored rings)"""
        R = [[self.bm.verts.new(Vector(p)) for p in ring] for ring in rings]
        C = [sum((Vector(p) for p in ring), Vector()) / len(ring) for ring in rings]
        idx = self.mi(m)
        n = len(R[0])
        made, vote = [], 0.0
        for k in range(len(R) - 1):
            A, B = R[k], R[k + 1]
            ax = (C[k] + C[k + 1]) / 2
            for i in range(n):
                j = (i + 1) % n
                f = self.bm.faces.new((A[i], A[j], B[j], B[i]))
                f.material_index = idx
                f.smooth = smooth
                f.normal_update()
                vote += f.normal.dot(f.calc_center_median() - ax) * f.calc_area()
                made.append(f)
        if vote < 0:
            for f in made:
                f.normal_flip()
        for flag, ring, c, o in ((cap0, R[0], C[0], C[1]), (cap1, R[-1], C[-1], C[-2])):
            if not flag:
                continue
            f = self.bm.faces.new(ring)
            f.material_index = idx
            f.normal_update()
            if f.normal.dot(c - o) < 0:
                f.normal_flip()

    def plate(self, poly, x0, x1, m):
        """prism: polygon in the (y, z) plane (may be concave) extruded from x = x0 to x = x1"""
        n = len(poly)
        area = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n)) / 2
        sg = 1.0 if area > 0 else -1.0
        A = [self.bm.verts.new((x0, y, z)) for y, z in poly]
        B = [self.bm.verts.new((x1, y, z)) for y, z in poly]
        self.fv(B, m, out=(1, 0, 0))
        self.fv(list(reversed(A)), m, out=(-1, 0, 0))
        for i in range(n):
            j = (i + 1) % n
            dy, dz = poly[j][0] - poly[i][0], poly[j][1] - poly[i][1]
            self.fv((A[i], A[j], B[j], B[i]), m, out=(0, sg * dz, -sg * dy))

    def add_mesh(self, verts, tris, m, recalc=False, smooth=False):
        vs = [self.bm.verts.new(Vector(p)) for p in verts]
        idx = self.mi(m)
        made = []
        for t in tris:
            if len(set(t)) < 3:
                continue
            try:
                f = self.bm.faces.new([vs[i] for i in t])
            except ValueError:
                continue
            f.material_index = idx
            f.smooth = smooth
            made.append(f)
        if recalc and made:
            bmesh.ops.recalc_face_normals(self.bm, faces=made)
        return made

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
            mname = self.mats[f.material_index].name if f.material_index < len(self.mats) else ""
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            t = TILE.get(mname, 1.0)
            for l in f.loops:
                c = l.vert.co
                if ax == 2:
                    u, v = c.x, c.y
                elif ax == 0:
                    u, v = (c.y if n.x > 0 else -c.y), c.z
                else:
                    u, v = (-c.x if n.y > 0 else c.x), c.z
                l[self.uvl].uv = (u / t, v / t)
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


def empty(name, size=1.0):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = size
    scene.collection.objects.link(e)
    return e


def frustum(mb, qa, qb, m):
    """closed convex solid between two quads (same winding)"""
    va = [mb.bm.verts.new(Vector(p)) for p in qa]
    vb = [mb.bm.verts.new(Vector(p)) for p in qb]
    cen = sum((v.co for v in va + vb), Vector()) / 8
    idx = mb.mi(m)
    for vs in [va, vb] + [(va[i], va[(i + 1) % 4], vb[(i + 1) % 4], vb[i]) for i in range(4)]:
        f = mb.bm.faces.new(vs)
        f.material_index = idx
        f.normal_update()
        if f.normal.dot(f.calc_center_median() - cen) < 0:
            f.normal_flip()


def blade(mb, O, R, Cd, Td, r0, r1, c0, c1, t0, t1, m):
    """tapered flat blade from radius r0 to r1 along R (chord along Cd, thickness along Td) around centre O"""
    O, R, Cd, Td = Vector(O), Vector(R), Vector(Cd), Vector(Td)

    def quad(r, c, t):
        P = O + R * r
        return [P - Cd * c / 2 - Td * t / 2, P + Cd * c / 2 - Td * t / 2, P + Cd * c / 2 + Td * t / 2,
                P - Cd * c / 2 + Td * t / 2]

    frustum(mb, quad(r0, c0, t0), quad(r1, c1, t1), m)


def wheel(mb, c, r, w, tyre, hub, segs=12):
    """tyre + hub, axle along X, centred at c"""
    prof = [(0.0, -w / 2 + 0.03), (0.55 * r, -w / 2 + 0.02), (0.82 * r, -w / 2), (r, -0.32 * w), (r, 0.32 * w),
            (0.82 * r, w / 2), (0.55 * r, w / 2 - 0.02), (0.0, w / 2 - 0.03)]
    mb.revolve(prof, segs, [hub, tyre, tyre, tyre, tyre, tyre, hub],
               Matrix.Translation(Vector(c)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))


# ------------------------------------------------------------------ superellipse lofts along Y (fuselages, booms)
class Loft:
    """cross-sections along Y: stations (y, cz, rx, rz_top, rz_bottom, n), linear in between; centreline x = cx.
    theta: 0 = +X (model's LEFT side), 90 deg = top, 180 deg = -X (right side), 270 deg = bottom."""

    def __init__(self, st, cx=0.0):
        self.st = sorted(st, key=lambda s: s[0])
        self.ys = [s[0] for s in self.st]
        self.cx = cx

    def par(self, y):
        st = self.st
        if y <= st[0][0]:
            return st[0][1:]
        if y >= st[-1][0]:
            return st[-1][1:]
        for a, b in zip(st, st[1:]):
            if y <= b[0]:
                t = (y - a[0]) / (b[0] - a[0])
                return tuple(a[k] + (b[k] - a[k]) * t for k in range(1, 6))
        return st[-1][1:]

    def pt(self, y, th, off=0.0):
        cz, rx, rzt, rzb, n = self.par(y)
        c, s = math.cos(th), math.sin(th)
        e = 2.0 / n
        p = Vector((self.cx + rx * math.copysign(abs(c) ** e, c), y,
                    cz + (rzt if s >= 0 else rzb) * math.copysign(abs(s) ** e, s)))
        if off:
            p = p + self.nrm(y, th) * off
        return p

    def nrm(self, y, th):
        d = 1e-3
        a = self.pt(y + d, th) - self.pt(y - d, th)
        b = self.pt(y, th + d) - self.pt(y, th - d)
        n = a.cross(b)
        if n.length < 1e-10:
            p = self.pt(y, th)
            n = Vector((p.x - self.cx, 0, p.z - self.par(y)[0]))
            if n.length < 1e-10:
                n = Vector((0, 1 if y > (self.ys[0] + self.ys[-1]) / 2 else -1, 0))
        return n.normalized()

    def thl(self, y, th):
        """surface length per radian of theta"""
        d = 1e-3
        return (self.pt(y, th + d) - self.pt(y, th - d)).length / (2 * d)


def side_th(phi, side):
    """phi = angle up from the side's mid-line (radians) -> theta; side +1 = left (+X), -1 = right (-X)"""
    return phi if side > 0 else math.pi - phi


def ring_angles(half_deg):
    h = [a * D2R for a in half_deg]
    return h + [math.pi - a for a in reversed(h[1:-1])]


def build_loft(mb, L, ys, half_deg, matf, cap0=None, cap1=None, smooth=True):
    """half_deg runs -90..90 (bottom -> top on the left side) and is mirrored to the right side, so material
    sectors are symmetric. matf(y_centre, phi_deg) -> material (phi measured up from the side mid-line)."""
    ths = ring_angles(half_deg)
    n = len(ths)
    rings = []
    for y in ys:
        cz, rx, rzt, rzb, nn = L.par(y)
        if rx < 1e-5 and rzt < 1e-5:
            rings.append([mb.bm.verts.new(Vector((L.cx, y, cz)))])
        else:
            rings.append([mb.bm.verts.new(L.pt(y, th)) for th in ths])
    for k in range(len(ys) - 1):
        A, B = rings[k], rings[k + 1]
        if len(A) == 1 and len(B) == 1:
            continue
        yc = (ys[k] + ys[k + 1]) / 2
        for i in range(n):
            j = (i + 1) % n
            t0, t1 = ths[i], (ths[j] if j > i else ths[j] + TAU)
            tm = (t0 + t1) / 2
            phi = math.atan2(math.sin(tm), abs(math.cos(tm))) / D2R
            if len(A) == 1:
                vs = (A[0], B[i], B[j])
            elif len(B) == 1:
                vs = (A[i], A[j], B[0])
            else:
                vs = (A[i], A[j], B[j], B[i])
            f = mb.bm.faces.new(vs)
            f.material_index = mb.mi(matf(yc, phi))
            f.smooth = smooth
            f.normal_update()
            if f.normal.dot(L.nrm(yc, tm)) < 0:
                f.normal_flip()
    for ring, m, sgn in ((rings[0], cap0, -1), (rings[-1], cap1, 1)):
        if len(ring) > 1 and m is not None:
            f = mb.bm.faces.new(ring)
            f.material_index = mb.mi(m)
            f.normal_update()
            if f.normal.y * sgn < 0:
                f.normal_flip()


def patch(mb, L, y0, y1, p0, p1, side, nu, nv, m, off, smooth=True):
    """grid patch lying on the loft surface (offset 'off' along the normal); p0..p1 = phi range in degrees.
    Rows always include the loft stations inside the range and columns are <= 6 deg apart, so the patch never
    dips below the loft (whose faces are chords of the same surface)."""
    rows = sorted(set([y0 + (y1 - y0) * a / nu for a in range(nu + 1)] + [s for s in L.ys if y0 + 1e-4 < s < y1 - 1e-4]))
    nv = max(nv, int(math.ceil(abs(p1 - p0) / 6.0)))
    V = []
    for y in rows:
        V.append([mb.bm.verts.new(L.pt(y, side_th((p0 + (p1 - p0) * b / nv) * D2R, side), off))
                  for b in range(nv + 1)])
    idx = mb.mi(m)
    for a in range(len(rows) - 1):
        for b in range(nv):
            f = mb.bm.faces.new((V[a][b], V[a + 1][b], V[a + 1][b + 1], V[a][b + 1]))
            f.material_index = idx
            f.smooth = smooth
            f.normal_update()
            yc = (rows[a] + rows[a + 1]) / 2
            pc = (p0 + (p1 - p0) * (b + 0.5) / nv) * D2R
            if f.normal.dot(L.nrm(yc, side_th(pc, side))) < 0:
                f.normal_flip()


def outline(mb, L, y0, y1, p0, p1, side, w, m, off):
    """thin rectangular frame line on the surface (door outlines)"""
    lt = L.thl((y0 + y1) / 2, side_th((p0 + p1) / 2 * D2R, side))
    wp = w / lt / D2R
    patch(mb, L, y0, y1, p0, p0 + wp, side, 1, 1, m, off, smooth=False)
    patch(mb, L, y0, y1, p1 - wp, p1, side, 1, 1, m, off, smooth=False)
    patch(mb, L, y0, y0 + w, p0 + wp, p1 - wp, side, 1, 2, m, off, smooth=False)
    patch(mb, L, y1 - w, y1, p0 + wp, p1 - wp, side, 1, 2, m, off, smooth=False)


def decal(mb, L, uv, tris, yc, pc_deg, side, m, off):
    """wrap a flat 2D mesh (u right, v up as seen from that side, metres) onto the loft surface so it reads
    left-to-right on both sides: left side u -> +Y, right side u -> -Y"""
    lt = L.thl(yc, side_th(pc_deg * D2R, side))
    P = [L.pt(yc + side * u, side_th(pc_deg * D2R + v / lt, side), off) for (u, v) in uv]
    vs = [mb.bm.verts.new(p) for p in P]
    idx = mb.mi(m)
    for t in tris:
        if len(set(t)) < 3:
            continue
        try:
            f = mb.bm.faces.new([vs[i] for i in t])
        except ValueError:
            continue
        f.material_index = idx
        f.normal_update()
        uc = sum(uv[i][0] for i in t) / 3
        vc = sum(uv[i][1] for i in t) / 3
        if f.normal.dot(L.nrm(yc + side * uc, side_th(pc_deg * D2R + vc / lt, side))) < 0:
            f.normal_flip()


# ------------------------------------------------------------------ 2D shapes + font meshes
def _clip(poly, axis, c, keep_ge):
    """Sutherland-Hodgman clip of a 2D polygon against the half plane p[axis] >= c (or <= c)"""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        pin = (p[axis] >= c) if keep_ge else (p[axis] <= c)
        qin = (q[axis] >= c) if keep_ge else (q[axis] <= c)
        if pin:
            out.append(p)
        if pin != qin:
            t = (c - p[axis]) / (q[axis] - p[axis])
            out.append((p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t))
    return out


def slice2d(uv, tris, step, axis=1):
    """cut 2D triangles into bands step metres tall (along axis) so long triangles hug a curved surface once wrapped"""
    V, T = [], []
    for t in tris:
        P = [tuple(uv[i]) for i in t]
        lo, hi = min(p[axis] for p in P), max(p[axis] for p in P)
        for k in range(int(math.floor(lo / step)), int(math.ceil(hi / step))):
            poly = _clip(_clip(P, axis, k * step, True), axis, (k + 1) * step, False)
            if len(poly) < 3:
                continue
            area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                       for i in range(len(poly))) / 2
            if abs(area) < 1e-9:
                continue
            base = len(V)
            V.extend(poly)
            T.extend((base, base + i, base + i + 1) for i in range(1, len(poly) - 1))
    return V, T


def crescent2d(R=1.0, r=0.84, d=0.42, n=22):
    """crescent = disk(R) minus disk(r) shifted +d (opens to +u, like the civic kit's medical sign); centred bbox"""
    xi = (R * R - r * r + d * d) / (2 * d)
    yi = math.sqrt(max(R * R - xi * xi, 1e-9))
    a0 = math.atan2(yi, xi)
    b0 = math.atan2(yi, xi - d)
    outer = [(R * math.cos(a0 + (TAU - 2 * a0) * k / n), R * math.sin(a0 + (TAU - 2 * a0) * k / n)) for k in range(n + 1)]
    inner = [(d + r * math.cos(b0 + (TAU - 2 * b0) * k / n), r * math.sin(b0 + (TAU - 2 * b0) * k / n))
             for k in range(n + 1)]
    V = outer + inner[1:-1]

    def ii(k):
        return 0 if k == 0 else (n if k == n else n + k)

    T = []
    for k in range(n):
        for t in ((k, k + 1, ii(k + 1)), (k, ii(k + 1), ii(k))):
            if len(set(t)) == 3:
                T.append(t)
    x0, x1 = min(p[0] for p in V), max(p[0] for p in V)
    cx = (x0 + x1) / 2
    return [(p[0] - cx, p[1]) for p in V], T


def disk2d(r, n=28):
    V = [(0.0, 0.0)] + [(r * math.cos(TAU * k / n), r * math.sin(TAU * k / n)) for k in range(n)]
    return V, [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]


def ring2d(r0, r1, n=28):
    V = [(r0 * math.cos(TAU * k / n), r0 * math.sin(TAU * k / n)) for k in range(n)] + \
        [(r1 * math.cos(TAU * k / n), r1 * math.sin(TAU * k / n)) for k in range(n)]
    T = []
    for k in range(n):
        a, b = k, (k + 1) % n
        T += [(a, b, n + b), (a, n + b, n + a)]
    return V, T


FONT = None
for _fp in (r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\arial.ttf"):
    if os.path.exists(_fp):
        try:
            FONT = bpy.data.fonts.load(_fp, check_existing=True)
            break
        except Exception as _e:
            print("FONT_LOAD_FAILED", _fp, _e)
print("FONT", FONT.name if FONT else "built-in Bfont")


def font_mesh(text, cap_h, depth=0.0, res=3):
    """text -> (verts, tris, (w, h)): centred on its bounding box, cap letters exactly cap_h tall, front face at z = 0,
    extruded back to z = -depth when depth > 0 (closed letters)"""
    cu = bpy.data.curves.new("tmp_text", "FONT")
    cu.body = text
    if FONT is not None:
        cu.font = FONT
    cu.size = 1.0
    cu.resolution_u = res
    cu.align_x = "CENTER"
    ob = bpy.data.objects.new("tmp_text", cu)
    scene.collection.objects.link(ob)

    def grab():
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        bm = bmesh.new()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.verts.index_update()
        V = [v.co.copy() for v in bm.verts]
        T = [tuple(v.index for v in f.verts) for f in bm.faces]
        bm.free()
        return V, T

    V, T = grab()
    h = max(v.y for v in V) - min(v.y for v in V)
    cu.size = cap_h / h
    if depth > 0:
        cu.extrude = depth / 2
    V, T = grab()
    x0, x1 = min(v.x for v in V), max(v.x for v in V)
    y0, y1 = min(v.y for v in V), max(v.y for v in V)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    zo = depth / 2 if depth > 0 else 0.0
    V = [Vector((v.x - cx, v.y - cy, v.z - zo)) for v in V]
    bpy.data.objects.remove(ob)
    bpy.data.curves.remove(cu)
    return V, T, (x1 - x0, y1 - y0)


def naca(f, t):
    """NACA 00xx half thickness as a fraction of chord (closed trailing edge)"""
    f = min(max(f, 0.0), 1.0)
    return 5 * t * (0.2969 * math.sqrt(f) - 0.1260 * f - 0.3516 * f ** 2 + 0.2843 * f ** 3 - 0.1036 * f ** 4)


FOIL_F = [1.0, 0.72, 0.46, 0.26, 0.11, 0.03, 0.0]


def airfoil_ring(le, c, t, cdir, tdir, camber=0.0, lo=1.0):
    """13-point airfoil section: upper surface TE -> LE, then lower surface back to the TE (TE kept 0.6% thick)"""
    le, cdir, tdir = Vector(le), Vector(cdir).normalized(), Vector(tdir).normalized()
    pts = []
    for f in FOIL_F:
        h = max(naca(f, t), 0.003)
        pts.append(le + cdir * (f * c) + tdir * (c * (camber * 4 * f * (1 - f) + h)))
    for f in reversed(FOIL_F[:-1]):
        h = max(naca(f, t), 0.003)
        pts.append(le + cdir * (f * c) + tdir * (c * (camber * 4 * f * (1 - f) - lo * h)))
    return pts


def mirror_x(ring):
    return [Vector((-p.x, p.y, p.z)) for p in ring]


# ------------------------------------------------------------------ model container
class Model:
    """root empty + named parts (unique Blender names, renamed to the export name while exporting)"""

    def __init__(self, name, budget, kind):
        self.name, self.budget, self.kind = name, budget, kind
        self.root = empty(name)
        self.parts = []
        self.info = {}
        self.origin = ""
        self.dims = {}

    def part(self, export, mb, pivot=None):
        ob = mb.finish(export + "__" + self.name, self.root)
        if pivot is not None:
            pv = Vector(pivot)
            ob.data.transform(Matrix.Translation(-pv))
            ob.location = pv
        self.parts.append((ob, export))
        return ob

    def hook(self, export, p):
        e = empty(export + "__" + self.name, 0.5)
        e.parent = self.root
        e.location = p
        self.parts.append((e, export))
        return e

    def ob(self, export):
        return next(o for o, n in self.parts if n == export)


# ================================================================== shared materials
M_TYRE = mat("Tyre_Rubber", lin("#1c1c1c"), 0.86)
M_WHEEL = mat("Wheel_Hub_Grey", lin("#9ea2a6"), 0.4, 0.6)
M_INT = mat("Interior_Dark", lin("#2a2d31"), 0.85)
M_CRIMSON_LIGHT = mat("Beacon_Crimson", lin("#e0202a"), 0.3, emit=lin("#ff2a2a"), emit_strength=5.0)


# ================================================================== 1. AIR AMBULANCE HELICOPTER
HUB_Z = 3.22
TR_HUB = (0.27, 8.05, 2.48)


def build_helicopter():
    M = Model("Helicopter_AirAmbulance", 8000, "vehicle_air")
    W = mat("Paint_White_Heli", lin("#f3f4f1"), 0.32)
    C = mat("Paint_Crimson", lin("#c8102e"), 0.35)
    GL = mat("Glass_Tinted_Dark", lin("#18222b"), 0.05, 0.25)
    IN = mat("Cabin_Interior_Dark", lin("#15171a"), 0.9)
    SK = mat("Metal_Skid_DarkGrey", lin("#3a3d41"), 0.45, 0.5)
    BL = mat("Rotor_Blade_DarkGrey", lin("#2d3034"), 0.5, 0.2)
    TIP = mat("Rotor_Blade_Tip_White", lin("#ecebe6"), 0.45)
    HUB = mat("Rotor_Hub_Metal", lin("#80858a"), 0.35, 0.8)
    GR = mat("Intake_Grille_Dark", lin("#1f2123"), 0.7, 0.3)
    EX = mat("Exhaust_Metal_Dark", lin("#4b4541"), 0.5, 0.7)
    NG = mat("Light_Nav_Green", lin("#22c24e"), 0.3, emit=lin("#22c24e"), emit_strength=3.0)
    NC = mat("Light_Nav_Crimson", lin("#e3222c"), 0.3, emit=lin("#e3222c"), emit_strength=3.0)
    LL = mat("Light_Landing_White", lin("#f5f2e8"), 0.2, emit=lin("#fff6e0"), emit_strength=2.0)

    # ---- pod + tail boom: one superellipse loft, nose at y = -3.95, boom end at y = 8.3
    L = Loft([
        (-3.95, 1.36, 0.0, 0.0, 0.0, 2.0),
        (-3.88, 1.37, 0.26, 0.25, 0.24, 2.0),
        (-3.72, 1.40, 0.47, 0.46, 0.43, 2.2),
        (-3.45, 1.45, 0.64, 0.63, 0.57, 2.4),
        (-3.05, 1.50, 0.75, 0.73, 0.67, 2.6),
        (-2.55, 1.54, 0.81, 0.77, 0.73, 2.8),
        (-1.90, 1.56, 0.83, 0.77, 0.76, 3.0),
        (-0.90, 1.57, 0.83, 0.76, 0.77, 3.0),
        (0.10, 1.58, 0.83, 0.75, 0.77, 3.0),
        (0.80, 1.62, 0.80, 0.71, 0.74, 3.0),
        (1.40, 1.71, 0.70, 0.61, 0.62, 2.8),
        (1.95, 1.84, 0.52, 0.46, 0.44, 2.5),
        (2.40, 1.95, 0.36, 0.34, 0.31, 2.2),
        (2.85, 2.02, 0.28, 0.28, 0.26, 2.0),
        (3.50, 2.05, 0.252, 0.252, 0.252, 2.0),
        (4.40, 2.08, 0.236, 0.236, 0.236, 2.0),
        (5.30, 2.10, 0.220, 0.220, 0.220, 2.0),
        (6.20, 2.12, 0.204, 0.204, 0.204, 2.0),
        (7.10, 2.15, 0.188, 0.188, 0.188, 2.0),
        (7.90, 2.17, 0.172, 0.172, 0.172, 2.0),
        (8.22, 2.18, 0.12, 0.12, 0.12, 2.0),
        (8.30, 2.18, 0.0, 0.0, 0.0, 2.0)])
    body = MB()
    half = [-90, -72, -55, -42, -34, -27, -20, -10, 0, 12, 24, 36, 48, 60, 72, 90]

    def pod_mat(yc, phi):
        return C if (-34 <= phi <= -20 and -3.05 < yc < 2.05) else W      # red lower stripe along the cabin

    build_loft(body, L, L.ys, half, pod_mat)

    # ---- engine cowling ("doghouse") on the cabin roof, mast + collar
    D = Loft([(-0.95, 2.22, 0.0, 0.0, 0.0, 3.0), (-0.85, 2.24, 0.30, 0.18, 0.20, 3.0),
              (-0.55, 2.27, 0.48, 0.38, 0.22, 3.0), (0.40, 2.28, 0.52, 0.42, 0.22, 3.0),
              (1.30, 2.27, 0.50, 0.40, 0.22, 3.0), (1.95, 2.22, 0.38, 0.30, 0.20, 3.0),
              (2.35, 2.18, 0.20, 0.16, 0.14, 3.0), (2.50, 2.17, 0.0, 0.0, 0.0, 3.0)])
    build_loft(body, D, D.ys, [-90, -55, -25, 0, 25, 50, 70, 90], lambda yc, p: W)
    for side in (1, -1):
        patch(body, D, 0.0, 0.8, 5, 35, side, 2, 2, GR, 0.008)              # intake grilles
        body.cyl((side * 0.26, 1.70, 2.46), (side * 0.34, 2.20, 2.58), 0.10, 10, EX)   # exhaust stubs
    body.cyl((0, 0, 2.60), (0, 0, HUB_Z - 0.10), 0.11, 10, HUB)
    body.revolve([(0.34, 2.62), (0.22, 2.78), (0.12, 2.86)], 10, W)
    body.box((0, 1.75, 2.565), (0.10, 0.14, 0.07), NC)                        # anti-collision beacons
    body.box((0, 0.50, 0.83), (0.10, 0.14, 0.06), NC)
    body.box((0, -3.0, 0.835), (0.18, 0.18, 0.04), LL)                        # landing light under the nose

    # ---- tail: fin (white, crimson top), horizontal stabiliser with crimson end plates, nav lights, gearbox
    body.plate([(7.20, 2.12), (7.62, 2.72), (8.52, 2.72), (8.56, 2.28), (8.50, 1.66), (8.22, 1.62), (7.90, 2.05)],
               -0.06, 0.06, W)
    body.plate([(7.62, 2.72), (8.02, 3.16), (8.48, 3.16), (8.52, 2.72)], -0.06, 0.06, C)
    body.box((0, 6.62, 2.14), (2.0, 0.50, 0.07), W)
    for s in (1, -1):
        body.box((s * 1.02, 6.66, 2.18), (0.04, 0.52, 0.44), C)
        body.box((s * 1.05, 6.45, 2.18), (0.02, 0.07, 0.07), NG if s > 0 else NC)
    body.box((0.10, TR_HUB[1], TR_HUB[2]), (0.12, 0.30, 0.26), HUB)

    # ---- windows: tinted glass (Glass object) over an opaque dark interior layer (Body)
    glass = MB()
    WINS = [(-3.80, -2.62, 6, 88, 4, 5),       # windscreen (centre post left at the top)
            (-3.72, -3.02, -42, -6, 3, 3),     # chin windows
            (-2.45, -1.45, -2, 50, 3, 4),      # pilot door
            (-1.20, 0.35, 4, 48, 3, 4)]        # sliding cabin door
    for side in (1, -1):
        for (y0, y1, p0, p1, nu, nv) in WINS:
            patch(body, L, y0, y1, p0, p1, side, nu, nv, IN, 0.008)
            patch(glass, L, y0, y1, p0, p1, side, nu, nv, GL, 0.02)

    # ---- red crescent emblem on each side of the rear cabin, AMBULANCE on both sides of the tail boom
    cv, ct = crescent2d()
    cv, ct = slice2d([(u * 0.30, v * 0.30) for u, v in cv], ct, 0.05)
    tv, tt, tsz = font_mesh("AMBULANCE", 0.24)
    t2, tt = slice2d([(v.x, v.y) for v in tv], tt, 0.035)
    for side in (1, -1):
        decal(body, L, cv, ct, 1.02, 8.0, side, C, 0.012)
        decal(body, L, t2, tt, 4.55, 0.0, side, C, 0.012)

    # ---- skids
    sk = MB()
    for s in (1, -1):
        x = s * 1.08
        sk.sweep([(x, 1.98, 0.16), (x, 1.88, 0.07), (x, 1.70, 0.045), (x, -1.85, 0.045), (x, -2.12, 0.07),
                  (x, -2.32, 0.17), (x, -2.42, 0.34)], 0.045, 8, SK)
    for yc, ztop in ((-1.20, 0.79), (0.85, 0.87)):
        pts = [(1.08, yc, 0.05), (1.06, yc, 0.36), (0.96, yc, 0.62), (0.72, yc, ztop - 0.01), (0.0, yc, ztop)]
        sk.sweep(pts + [(-p[0], p[1], p[2]) for p in reversed(pts[:-1])], 0.05, 8, SK)

    # ---- main rotor (4 blades, 10.2 m), origin = hub
    rot = MB()
    O = Vector((0, 0, HUB_Z))
    rot.revolve([(0.0, -0.13), (0.26, -0.11), (0.33, -0.02), (0.30, 0.07), (0.14, 0.15), (0.0, 0.16)], 12, HUB,
                Matrix.Translation(O))
    for k in range(4):
        a = math.radians(45 + 90 * k)
        R, Cd, Td = (math.cos(a), math.sin(a), 0), (-math.sin(a), math.cos(a), 0), (0, 0, 1)
        blade(rot, O, R, Cd, Td, 0.28, 4.75, 0.33, 0.29, 0.06, 0.04, BL)
        blade(rot, O, R, Cd, Td, 4.75, 5.10, 0.29, 0.25, 0.04, 0.03, TIP)

    # ---- tail rotor (2 blades, 1.7 m) on the LEFT of the fin, origin = hub, spins about X
    tr = MB()
    H = Vector(TR_HUB)
    tr.cyl(H - Vector((0.07, 0, 0)), H + Vector((0.07, 0, 0)), 0.07, 10, HUB)
    for a in (math.radians(20), math.radians(200)):
        R, Cd, Td = (0, math.sin(a), math.cos(a)), (0, math.cos(a), -math.sin(a)), (1, 0, 0)
        blade(tr, H + Vector((0.03, 0, 0)), R, Cd, Td, 0.07, 0.72, 0.17, 0.14, 0.035, 0.03, BL)
        blade(tr, H + Vector((0.03, 0, 0)), R, Cd, Td, 0.72, 0.85, 0.14, 0.12, 0.03, 0.025, TIP)

    M.part("Body", body)
    M.part("Skids", sk)
    M.part("Glass", glass)
    M.part("MainRotor", rot, pivot=O)
    M.part("TailRotor", tr, pivot=H)
    M.origin = ("On the ground (skid bottoms at y = 0), centred between the two skids; the main rotor mast is "
                "straight above it.")
    M.info = {
        "mainRotor": {"object": "MainRotor", "hubPosition": to_unity(O), "spinAxis": [0, 1, 0],
                      "spinAxisLocal": "local +Y (up); object has no rotation, origin exactly at the hub",
                      "diameter": 10.2, "blades": 4, "bladeHeight": round(HUB_Z, 3)},
        "tailRotor": {"object": "TailRotor", "hubPosition": to_unity(H), "spinAxis": [1, 0, 0],
                      "spinAxisLocal": "local X (perpendicular to the boom side); origin exactly at the hub",
                      "diameter": 1.7, "blades": 2, "side": "model's left side of the fin (Unity -X)"},
        "decals": {"crescent": "red crescent on both cabin sides (mesh, part of Body)",
                   "text": "AMBULANCE on both sides of the tail boom (mesh, part of Body), reads left-to-right "
                           "from either side, cap height 0.24 m, %.2f m long" % tsz[0]},
        "skidTrack": 2.16,
    }
    return M


# ================================================================== 2. AIRLINER (generic twin narrow-body)
def build_plane():
    M = Model("Plane_Airliner", 15000, "vehicle_air")
    W = mat("Paint_White_Airliner", lin("#f3f4f2"), 0.3)
    TE = mat("Paint_Teal", lin("#0d7a79"), 0.32)
    GO = mat("Paint_Gold", lin("#caa53c"), 0.3, 0.35)
    WG = mat("Paint_Wing_Grey", lin("#aeb3b8"), 0.4, 0.15)
    BE = mat("Paint_Belly_Grey", lin("#cfd3d7"), 0.38)
    CG = mat("Glass_Cockpit_Dark", lin("#131b23"), 0.05, 0.25)
    CI = mat("Cockpit_Interior_Dark", lin("#121416"), 0.9)
    CW = mat("Window_Cabin_Dark", lin("#1a2129"), 0.15)
    DO = mat("Paint_Door_Outline_Grey", lin("#8f969c"), 0.5)
    LIP = mat("Metal_Intake_Lip", lin("#c4c8cc"), 0.25, 0.9)
    FAN = mat("Engine_Fan_Dark", lin("#1c1e21"), 0.5, 0.6)
    SPN = mat("Engine_Spinner_Dark", lin("#2a2c30"), 0.35, 0.7)
    NOZ = mat("Engine_Nozzle_Dark", lin("#2b2928"), 0.5, 0.6)
    PLG = mat("Engine_Plug_Metal", lin("#8e8882"), 0.4, 0.8)
    GS = mat("Gear_Strut_Grey", lin("#bcbfc2"), 0.35, 0.7)
    SD = mat("Paint_SunDisc_White", lin("#f7f3e6"), 0.3)

    NOSE_Y = -17.70
    # ---- fuselage
    F = Loft([
        (NOSE_Y, 3.40, 0.0, 0.0, 0.0, 2.0),
        (-17.62, 3.41, 0.34, 0.33, 0.30, 2.0),
        (-17.40, 3.45, 0.68, 0.68, 0.60, 2.0),
        (-17.05, 3.52, 1.00, 1.02, 0.90, 2.0),
        (-16.55, 3.62, 1.32, 1.38, 1.20, 2.0),
        (-15.90, 3.73, 1.60, 1.66, 1.48, 2.0),
        (-15.10, 3.83, 1.80, 1.86, 1.72, 2.0),
        (-14.10, 3.91, 1.93, 1.99, 1.92, 2.0),
        (-12.90, 3.95, 1.98, 2.05, 2.03, 2.0),
        (-11.00, 3.95, 1.98, 2.05, 2.05, 2.0),
        (9.00, 3.95, 1.98, 2.05, 2.05, 2.0),
        (10.50, 4.04, 1.94, 1.99, 1.96, 2.0),
        (12.00, 4.18, 1.82, 1.86, 1.76, 2.0),
        (13.50, 4.35, 1.62, 1.62, 1.50, 2.0),
        (15.00, 4.53, 1.36, 1.32, 1.20, 2.0),
        (16.50, 4.70, 1.06, 1.00, 0.90, 2.0),
        (18.00, 4.86, 0.74, 0.66, 0.60, 2.0),
        (19.20, 4.98, 0.44, 0.38, 0.36, 2.0),
        (19.85, 5.04, 0.24, 0.20, 0.20, 2.0)])
    fus = MB()
    half = [-90, -70, -52, -36, -22, -12, -7.5, -5.5, -4, 0.75, 5.5, 6.5, 8.5, 16, 26, 38, 52, 68, 90]
    CL0, CL1 = -15.1, 17.0

    def fmat(yc, p):
        if CL0 < yc < CL1:
            if -7.5 <= p <= -5.5 or 6.5 <= p <= 8.5:
                return GO                                   # gold pinstripes
            if -4 <= p <= 5.5:
                return TE                                   # teal cheatline
        return W

    build_loft(fus, F, sorted(set(F.ys + [CL0, CL1])), half, fmat, cap1=NOZ)   # tail cap = APU exhaust

    # wing-to-body (belly) fairing
    BF = Loft([(-7.4, 2.55, 0.60, 0.50, 0.30, 3.0), (-6.0, 2.50, 1.65, 0.90, 0.62, 3.0),
               (-4.0, 2.45, 2.08, 1.05, 0.85, 3.0), (1.5, 2.45, 2.10, 1.05, 0.85, 3.0),
               (3.5, 2.50, 1.80, 0.95, 0.70, 3.0), (5.2, 2.60, 1.00, 0.70, 0.40, 3.0),
               (6.0, 2.70, 0.30, 0.30, 0.20, 3.0)])
    build_loft(fus, BF, BF.ys, [-90, -65, -40, -15, 10, 40, 90], lambda yc, p: BE, cap0=BE, cap1=BE)

    for side in (1, -1):
        # row of small dark cabin windows (opaque paint, not glass: there is no cabin interior)
        for k in range(40):
            y = -11.6 + k * 0.533
            patch(fus, F, y - 0.13, y + 0.13, 12.4, 23.0, side, 1, 1, CW, 0.012, smooth=False)
        # door outlines: front + rear passenger doors, two over-wing exits
        for (y0, y1, p0, p1) in ((-13.65, -12.85, -17.6, 38.6), (10.25, 11.05, -17.6, 38.6),
                                 (-1.80, -1.25, 2.0, 30.0), (-0.70, -0.15, 2.0, 30.0)):
            outline(fus, F, y0, y1, p0, p1, side, 0.035, DO, 0.009)
        # cockpit windows: dark glass over an opaque dark layer
        for (y0, y1, p0, p1, nu, nv) in ((-16.45, -15.75, 50, 88, 3, 3), (-15.70, -15.05, 34, 66, 2, 3),
                                         (-15.00, -14.45, 30, 56, 2, 3)):
            patch(fus, F, y0, y1, p0, p1, side, nu, nv, CI, 0.008)
            patch(fus, F, y0, y1, p0, p1, side, nu, nv, CG, 0.022)

    # ---- wings (low wing, 25 deg sweep, 5 deg dihedral, blended winglets), span ~36 m
    wing = MB()

    def wz(x):
        return 2.55 + (x - 1.2) * 0.0875

    def wle(x):
        return -4.6 + 0.5095 * (x - 1.2)

    XT = 17.35
    secs = [airfoil_ring((1.2, wle(1.2), wz(1.2)), 6.4, 0.15, (0, 1, 0), (0, 0, 1), 0.015, 0.85),
            airfoil_ring((6.4, wle(6.4), wz(6.4)), 3.75, 0.125, (0, 1, 0), (0, 0, 1), 0.015, 0.85),
            airfoil_ring((XT, wle(XT), wz(XT)), 1.5, 0.10, (0, 1, 0), (0, 0, 1), 0.01, 0.9),
            airfoil_ring((17.78, wle(XT) + 0.42, wz(XT) + 0.36), 1.15, 0.09, (0, 1, 0), (-0.6, 0, 0.8)),
            airfoil_ring((17.96, wle(XT) + 1.12, wz(XT) + 1.55), 0.55, 0.08, (0, 1, 0), (-1, 0, 0.05))]
    wing.ring_loft(secs, WG, cap0=True, cap1=True)
    wing.ring_loft([mirror_x(s) for s in secs], WG, cap0=True, cap1=True)

    def wte(x):
        return 1.8 + (x - 6.4) * (wle(XT) + 1.5 - 1.8) / (XT - 6.4)

    for xf in (8.6, 11.6, 14.4):                                  # flap-track fairings under the trailing edge
        c = wte(xf) - wle(xf)
        zc = wz(xf) - 0.03 * c
        y0, y1 = wle(xf) + 0.55 * c, wte(xf)
        for s in (1, -1):
            cf = Loft([(y0, zc, 0.0, 0.0, 0.0, 2.0), (y0 + 0.4, zc - 0.10, 0.16, 0.10, 0.20, 2.0),
                       (y1 - 0.3, zc - 0.18, 0.18, 0.10, 0.30, 2.0), (y1 + 0.7, zc - 0.10, 0.10, 0.07, 0.14, 2.0),
                       (y1 + 1.1, zc - 0.04, 0.0, 0.0, 0.0, 2.0)], cx=s * xf)
            build_loft(wing, cf, cf.ys, [-90, -45, 0, 45, 90], lambda yc, p: WG)

    # ---- engines: two high-bypass nacelles + pylons under the wings
    eng = MB()
    XE, YL, ZE = 5.75, -6.9, 1.72
    prof = [(0.0, 0.30), (0.30, 0.56), (0.84, 0.56), (0.88, 0.16), (0.97, 0.0), (1.03, 0.07), (1.07, 0.45),
            (1.08, 1.5), (1.01, 2.6), (0.84, 3.5), (0.73, 4.05), (0.45, 4.05), (0.40, 4.40), (0.0, 4.95)]
    pm = [SPN, FAN, FAN, LIP, LIP, W, W, W, W, W, NOZ, PLG, PLG]
    for s in (1, -1):
        eng.revolve(prof, 18, pm, Matrix.Translation((s * XE, YL, ZE)) @ Matrix.Rotation(-math.pi / 2, 4, "X"))
        eng.plate([(-5.8, 2.70), (-5.8, 2.92), (-2.45, 2.95), (0.4, 2.98), (0.4, 2.70), (-1.9, 2.30),
                   (-2.9, 2.36), (-4.0, 2.60)], s * XE - 0.16, s * XE + 0.16, W)

    # ---- tail: gold fin with a sun-disc on both sides, grey horizontal stabilisers
    tail = MB()
    FZ0, FZ1 = 5.0, 12.0

    def fin_le(z):
        return 11.5 + (z - FZ0) / (FZ1 - FZ0) * (16.4 - 11.5)

    def fin_c(z):
        return 7.2 + (z - FZ0) / (FZ1 - FZ0) * (2.4 - 7.2)

    def fin_t(z):
        return 0.11 + (z - FZ0) / (FZ1 - FZ0) * (0.10 - 0.11)

    tail.ring_loft([airfoil_ring((0, fin_le(FZ0), FZ0), fin_c(FZ0), fin_t(FZ0), (0, 1, 0), (1, 0, 0)),
                    airfoil_ring((0, fin_le(FZ1), FZ1), fin_c(FZ1), fin_t(FZ1), (0, 1, 0), (1, 0, 0))],
                   GO, cap0=True, cap1=True)

    def fin_decal(uv, tris, yc, zc, side, m, off):
        P = []
        for (u, v) in uv:
            y, z = yc + side * u, zc + v
            c = fin_c(z)
            P.append(Vector((side * (c * naca((y - fin_le(z)) / c, fin_t(z)) + off), y, z)))
        tail.add_mesh(P, tris, m)

    SZ = 9.0
    SY = fin_le(SZ) + 0.52 * fin_c(SZ)
    dv, dt = disk2d(0.95)
    rv, rt = ring2d(1.06, 1.26)
    for side in (1, -1):
        for uv, tris, m in ((dv, dt, SD), (rv, rt, TE)):
            mb_before = set(tail.bm.faces)
            fin_decal(uv, tris, SY, SZ, side, m, 0.02)
            for f in set(tail.bm.faces) - mb_before:
                f.normal_update()
                if f.normal.x * side < 0:
                    f.normal_flip()
    sroot = airfoil_ring((0.2, 15.6, 4.9), 3.6, 0.10, (0, 1, 0), (0, 0, 1))
    stip = airfoil_ring((6.25, 15.6 + 6.05 * math.tan(31 * D2R), 4.9 + 6.05 * math.tan(6 * D2R)), 1.35, 0.09,
                        (0, 1, 0), (0, 0, 1))
    tail.ring_loft([sroot, stip], WG, cap0=True, cap1=True)
    tail.ring_loft([mirror_x(sroot), mirror_x(stip)], WG, cap0=True, cap1=True)

    # ---- landing gear (own object so it can be hidden in flight)
    gear = MB()
    MG_X, NG_Y = 3.8, -12.6
    for s in (1, -1):
        xg = s * MG_X
        gear.cyl((xg, 0.15, 2.66), (xg, 0.0, 0.62), 0.13, 10, GS)
        gear.cyl((xg - 0.62, 0, 0.58), (xg + 0.62, 0, 0.58), 0.07, 8, GS)
        for dx in (-0.42, 0.42):
            wheel(gear, (xg + dx, 0, 0.58), 0.58, 0.38, M_TYRE, M_WHEEL)
        gear.bar((xg, 0.05, 1.7), (s * 1.9, -0.15, 2.4), 0.10, 0.10, GS)
        gear.box((xg + s * 0.22, 0.10, 1.85), (0.04, 0.9, 1.3), W)                # leg door
    gear.cyl((0, NG_Y + 0.05, 2.10), (0, NG_Y, 0.42), 0.09, 10, GS)
    gear.cyl((-0.42, NG_Y, 0.38), (0.42, NG_Y, 0.38), 0.05, 8, GS)
    for dx in (-0.26, 0.26):
        wheel(gear, (dx, NG_Y, 0.38), 0.38, 0.22, M_TYRE, M_WHEEL)
    gear.bar((0, NG_Y, 1.25), (0, NG_Y + 1.1, 2.0), 0.08, 0.08, GS)
    for s in (1, -1):
        gear.box((s * 0.45, NG_Y + 0.6, 1.75), (0.03, 1.4, 0.55), W)              # nose gear doors

    M.part("Fuselage", fus)
    M.part("Wings", wing)
    M.part("Engines", eng)
    M.part("Tail", tail)
    M.part("Gear", gear)
    M.origin = "On the ground (tyre bottoms at y = 0) directly under the main gear, centred between the two main legs."
    M.info = {
        "gear": {"object": "Gear", "objectPosition": [0.0, 0.0, 0.0],
                 "note": "All landing gear (struts, wheels, gear-leg doors) is the separate object 'Gear' with its origin "
                         "at the model origin; hide/disable it in flight. Tyre contact points below.",
                 "noseGearContact": to_unity((0, NG_Y, 0)),
                 "mainGearLeftContact": to_unity((MG_X, 0, 0)),
                 "mainGearRightContact": to_unity((-MG_X, 0, 0)),
                 "wheelbase": abs(NG_Y), "mainGearTrack": 2 * MG_X},
        "livery": "white fuselage, teal cheatline with gold pinstripes, gold fin with a white sun-disc in a teal ring "
                  "(both sides), grey wings / stabilisers. No airline name or logo.",
        "noseTip": to_unity((0, NOSE_Y, 3.40)),
        "engineIntakes": [to_unity((XE, YL, ZE)), to_unity((-XE, YL, ZE))],
        "frontLeftDoorSill": to_unity((1.98, -13.25, 3.38)),
    }
    return M


# ================================================================== 3. HELIPAD
def build_helipad():
    M = Model("Helipad", 2000, "infrastructure")
    CO = mat("Concrete_Helipad_Grey", lin("#8e8d89"), 0.85)
    YE = mat("Marking_Yellow", lin("#f2c21b"), 0.6)
    WT = mat("Marking_White", lin("#f4f4f0"), 0.6)
    LG = mat("Light_Edge_Green", lin("#2bd35a"), 0.3, emit=lin("#2bd35a"), emit_strength=4.0)
    LB = mat("Light_Base_Grey", lin("#55585c"), 0.5, 0.5)
    S, T, Z = 11.0, 0.15, 0.004
    b = MB()
    b.bmm((-S, -S, -T), (S, S, 0.0), CO)
    up = (0, 0, 1)
    n, r0, r1 = 64, 5.5, 6.4                                        # yellow touchdown / positioning circle
    for k in range(n):
        a0, a1 = TAU * k / n, TAU * (k + 1) / n
        b.face([(r0 * math.cos(a0), r0 * math.sin(a0), Z), (r1 * math.cos(a0), r1 * math.sin(a0), Z),
                (r1 * math.cos(a1), r1 * math.sin(a1), Z), (r0 * math.cos(a1), r0 * math.sin(a1), Z)], YE, out=up)

    def rect(x0, y0, x1, y1, m):
        b.face([(x0, y0, Z), (x1, y0, Z), (x1, y1, Z), (x0, y1, Z)], m, out=up)

    for (x0, y0, x1, y1) in ((-1.4, -2.1, -0.7, 2.1), (0.7, -2.1, 1.4, 2.1), (-0.7, -0.35, 0.7, 0.35)):
        rect(x0, y0, x1, y1, WT)                                    # big white H (uprights along Y)
    a, c = 9.9, 10.3                                                # white perimeter line
    rect(-c, -c, c, -a, WT)
    rect(-c, a, c, c, WT)
    rect(-c, -a, -a, a, WT)
    rect(a, -a, c, a, WT)
    lights = MB()
    LP = 10.7
    spots = sorted({(x, y) for t in (-LP, -LP / 2, 0.0, LP / 2, LP) for (x, y) in ((t, -LP), (t, LP), (-LP, t), (LP, t))})
    for (x, y) in spots:
        lights.revolve([(0.0, 0.0), (0.11, 0.0), (0.11, 0.04), (0.08, 0.05), (0.08, 0.11), (0.0, 0.13)], 6,
                       [LB, LB, LB, LG, LG], Matrix.Translation((x, y, 0.0)))
    M.part("Body", b)
    M.part("EdgeLights", lights)
    M.origin = ("Centre of the TOP surface of the pad: the top (and the touchdown point) is at y = 0, the 0.15 m slab "
                "goes down to y = -0.15. Markings are 4 mm above the top, lights stand 0.13 m tall.")
    M.info = {
        "topSurfaceY": 0.0, "slabBottomY": -T, "padSize": [2 * S, 2 * S], "thickness": T,
        "touchdownPoint": [0.0, 0.0, 0.0],
        "touchdownCircle": {"center": [0.0, 0.0, 0.0], "innerRadius": r0, "outerRadius": r1, "color": "yellow"},
        "hMarking": {"size": [2.8, 4.2], "uprightsAlong": "Unity Z (reads as 'H' when approaching along Z)"},
        "edgeLights": {"object": "EdgeLights", "count": len(spots), "color": "green (emissive)",
                       "positions": [to_unity((x, y, 0.0)) for (x, y) in spots]},
    }
    return M


# ================================================================== 4. CONTROL TOWER
def build_tower():
    M = Model("ControlTower", 6000, "building_landmark")
    CT = mat("Concrete_Tower", lin("#d2cbbb"), 0.8)
    CB = mat("Concrete_Base", lin("#bcb4a3"), 0.85)
    GT = mat("Glass_Tower_Tinted", lin("#23404e"), 0.05, 0.35)
    WR = mat("Window_Ribbon_Dark", lin("#1e252c"), 0.2, 0.3)
    RW = mat("Tower_Roof_White", lin("#eceae4"), 0.5)
    RG = mat("Metal_Railing_Grey", lin("#8c9196"), 0.4, 0.7)
    MM = mat("Mast_Metal", lin("#b2b6ba"), 0.35, 0.8)
    DR = mat("Door_Dark", lin("#23272c"), 0.4, 0.4)
    MU = mat("Mullion_Dark", lin("#33383e"), 0.4, 0.6)
    b, g = MB(), MB()
    # podium with ribbon windows and the entrance on the front (Unity +Z)
    b.bmm((-8, -8, 0), (8, 8, 4.6), CB, skip=("-z",))
    b.bmm((-8.25, -8.25, 4.6), (8.25, 8.25, 5.0), CB, skip=("-z",))
    b.box((0, -8.02, 1.4), (2.4, 0.06, 2.8), DR)
    for x in (-4.9, 4.9):
        b.box((x, -8.02, 2.6), (5.0, 0.06, 1.3), WR)
    for s in (1, -1):
        b.box((s * 8.02, 0, 2.6), (0.06, 12.0, 1.3), WR)
    b.box((0, 8.02, 2.6), (12.0, 0.06, 1.3), WR)
    # shaft, flare, service floor with window ribbon, catwalk
    b.revolve([(3.0, 4.9), (2.65, 33.0), (5.4, 36.0), (5.4, 36.6), (5.4, 37.8), (5.4, 38.2), (6.0, 38.2),
               (6.0, 38.5), (4.9, 38.5)], 16, [CT, CT, CT, WR, CT, CT, CT, CT])
    b.bar((0, -2.99, 6.0), (0, -2.66, 32.0), 0.7, 0.14, WR)                  # stairwell window slot (front)
    b.revolve([(5.98, 38.5), (5.98, 39.5), (5.92, 39.5), (5.92, 38.5)], 16, RG)   # catwalk parapet
    # cab: 12-sided tinted glass, slightly inverted slope (wider at the top)
    CZ0, CZ1, CR0, CR1 = 38.5, 42.3, 5.0, 5.8
    g.revolve([(CR0, CZ0), (CR1, CZ1)], 12, GT, phase=15 * D2R)
    for k in range(12):
        a = (15 + 30 * k) * D2R
        ca, sa = math.cos(a), math.sin(a)
        b.bar((CR0 * 1.008 * ca, CR0 * 1.008 * sa, CZ0), (CR1 * 1.008 * ca, CR1 * 1.008 * sa, CZ1), 0.14, 0.14, MU,
              side=(-sa, ca, 0))
    b.revolve([(5.75, CZ1), (6.3, CZ1), (6.3, 43.1), (5.9, 43.3), (0.0, 43.4)], 12, RW, phase=15 * D2R)
    # cab interior seen through the glass: floor, ceiling, core, console ring
    b.revolve([(4.95, CZ0 + 0.02), (0.0, CZ0 + 0.02)], 12, M_INT, phase=15 * D2R)
    b.revolve([(0.0, CZ1 - 0.05), (5.7, CZ1 - 0.05)], 12, M_INT, phase=15 * D2R)
    b.cyl((0, 0, CZ0), (0, 0, CZ1), 1.6, 12, CT, caps=False)
    for k in range(12):
        a = (30 * k) * D2R
        b.box((4.2 * math.cos(a), 4.2 * math.sin(a), CZ0 + 0.5), (0.7, 1.9, 1.0), M_INT,
              rot=Matrix.Rotation(a, 4, "Z"))
    # roof plant, antenna mast with cross-arm and red beacon
    b.box((1.6, 1.0, 43.75), (1.6, 1.2, 0.8), CT)
    b.cyl((0, 0, 43.4), (0, 0, 46.0), 0.11, 8, MM)
    b.bar((-0.9, 0, 45.2), (0.9, 0, 45.2), 0.06, 0.06, MM)
    b.box((0, 0, 46.06), (0.16, 0.16, 0.12), M_CRIMSON_LIGHT)
    M.part("Body", b)
    M.part("Glass", g)
    M.origin = "Ground centre of the shaft / 16 x 16 m podium; the podium entrance door faces Unity +Z."
    M.info = {
        "cab": {"glassObject": "Glass", "floorY": CZ0, "glassTopY": CZ1, "radiusBottom": CR0, "radiusTop": CR1,
                "sides": 12, "note": "inverted slope (wider at the top); dark floor, ceiling, consoles and core inside"},
        "catwalkY": 38.5, "roofTopY": 43.4,
        "antennaTop": to_unity((0, 0, 46.12)),
        "beacon": to_unity((0, 0, 46.06)),
        "door": {"center": to_unity((0, -8.05, 1.4)), "size": [2.4, 2.8], "normal": [0, 0, 1]},
    }
    return M


# ================================================================== 5. AIRPORT TERMINAL
def build_terminal():
    M = Model("Terminal_Airport", 30000, "building_landmark")
    RW = mat("Roof_White", lin("#f3f3ef"), 0.45)
    RS = mat("Roof_Soffit_LightGrey", lin("#d9d9d3"), 0.6)
    GC = mat("Glass_Curtain_Tinted", lin("#2c4656"), 0.06, 0.35)
    MS = mat("Mullion_Silver", lin("#b6bcc2"), 0.35, 0.6)
    CP = mat("Concrete_Plinth", lin("#b9b4aa"), 0.85)
    CW = mat("Canopy_White", lin("#eeeeea"), 0.45)
    CO = mat("Column_White", lin("#e4e4df"), 0.5)
    GD = mat("Glass_Door_Dark", lin("#19232d"), 0.06, 0.3)
    FD = mat("Frame_Dark", lin("#2b2f36"), 0.35, 0.7)
    SP = mat("Sign_Panel_Navy", lin("#16284a"), 0.4, 0.2)
    SL = mat("Sign_Letters_White", lin("#f7f7f2"), 0.35, emit=lin("#ffffff"), emit_strength=0.6)
    SB = mat("Slab_Light", lin("#d8d6cf"), 0.7)
    JB = mat("JetBridge_Metal", lin("#c6cacd"), 0.4, 0.5)
    GJ = mat("Glass_JetBridge", lin("#2a3b47"), 0.06, 0.3)
    BW = mat("JetBridge_Bellows_Dark", lin("#1f2123"), 0.8)

    X0, X1, Y0, Y1, ZG = -110.0, 110.0, -30.0, 30.0, 0.25          # glass box (landside = -Y = Unity +Z)
    RX0, RX1, RY0, RY1 = -114.0, 114.0, -38.0, 34.0                # roof outline (8 m landside overhang)
    WAVE = 220.0 / 3.0

    def qy(y):
        return (y + 2.0) / 36.0

    def rtop(x, y):
        return 15.6 + 1.4 * math.cos(TAU * x / WAVE) + 1.0 * (1 - qy(y) ** 2)

    def rbot(x, y):
        return rtop(x, y) - (0.5 + 1.1 * (1 - qy(y) ** 2))

    xin = [float(v) for v in np.linspace(X0, X1, 86)]
    xs = [RX0] + xin + [RX1]
    yin = [Y0, -20.0, -10.0, 0.0, 10.0, 20.0, Y1]
    ys = [RY0] + yin + [RY1]

    # ---- wavy white roof (top, soffit, edges)
    roof = MB()
    Tg = [[roof.bm.verts.new((x, y, rtop(x, y))) for y in ys] for x in xs]
    Bg = [[roof.bm.verts.new((x, y, rbot(x, y))) for y in ys] for x in xs]
    nx, ny = len(xs), len(ys)
    for i in range(nx - 1):
        for j in range(ny - 1):
            roof.fv((Tg[i][j], Tg[i + 1][j], Tg[i + 1][j + 1], Tg[i][j + 1]), RW, out=(0, 0, 1), smooth=True)
            roof.fv((Bg[i][j], Bg[i + 1][j], Bg[i + 1][j + 1], Bg[i][j + 1]), RS, out=(0, 0, -1), smooth=True)
    for i in range(nx - 1):
        roof.fv((Tg[i][0], Tg[i + 1][0], Bg[i + 1][0], Bg[i][0]), RW, out=(0, -1, 0), smooth=True)
        roof.fv((Tg[i][-1], Tg[i + 1][-1], Bg[i + 1][-1], Bg[i][-1]), RW, out=(0, 1, 0), smooth=True)
    for j in range(ny - 1):
        roof.fv((Tg[0][j], Tg[0][j + 1], Bg[0][j + 1], Bg[0][j]), RW, out=(-1, 0, 0), smooth=True)
        roof.fv((Tg[-1][j], Tg[-1][j + 1], Bg[-1][j + 1], Bg[-1][j]), RW, out=(1, 0, 0), smooth=True)

    # ---- glass curtain walls (tops follow the roof soffit)
    gl = MB()
    for wy, out in ((Y0, (0, -1, 0)), (Y1, (0, 1, 0))):
        for a, c in zip(xin, xin[1:]):
            gl.face([(a, wy, ZG), (c, wy, ZG), (c, wy, rbot(c, wy)), (a, wy, rbot(a, wy))], GC, out=out)
    for wx, out in ((X0, (-1, 0, 0)), (X1, (1, 0, 0))):
        for a, c in zip(yin, yin[1:]):
            gl.face([(wx, a, ZG), (wx, c, ZG), (wx, c, rbot(wx, c)), (wx, a, rbot(wx, a))], GC, out=out)

    b = MB()
    # mullions + transoms
    for i in range(0, len(xin), 3):
        x = xin[i]
        b.bmm((x - 0.09, Y0 - 0.3, ZG), (x + 0.09, Y0, rbot(x, Y0)), MS, skip=("+y", "-z", "+z"))
        b.bmm((x - 0.09, Y1, ZG), (x + 0.09, Y1 + 0.3, rbot(x, Y1)), MS, skip=("-y", "-z", "+z"))
    for y in yin[1:-1]:
        b.bmm((X0 - 0.3, y - 0.09, ZG), (X0, y + 0.09, rbot(X0, y)), MS, skip=("+x", "-z", "+z"))
        b.bmm((X1, y - 0.09, ZG), (X1 + 0.3, y + 0.09, rbot(X1, y)), MS, skip=("-x", "-z", "+z"))
    for z in (4.65, 9.65):
        b.bmm((X0, Y0 - 0.25, z - 0.08), (X1, Y0, z + 0.08), MS, skip=("+y",))
        b.bmm((X0, Y1, z - 0.08), (X1, Y1 + 0.25, z + 0.08), MS, skip=("-y",))
        b.bmm((X0 - 0.25, Y0, z - 0.08), (X0, Y1, z + 0.08), MS, skip=("+x",))
        b.bmm((X1, Y0, z - 0.08), (X1 + 0.25, Y1, z + 0.08), MS, skip=("-x",))
    # plinth, interior seen through the glass (dark inner walls + mezzanine slab edge)
    b.bmm((X0 - 1.0, Y0 - 1.0, 0.0), (X1 + 1.0, Y1 + 1.0, ZG), CP, skip=("-z",))
    b.bmm((X0 + 1.6, Y0 + 1.6, ZG), (X1 - 1.6, Y1 - 1.6, 14.0), M_INT, skip=("-z", "+z"))
    b.bmm((X0 + 0.3, Y0 + 0.3, 4.4), (X1 - 0.3, Y1 - 0.3, 4.9), SB)
    # landside entrance canopy + columns
    CX, CY0, CZ0, CZ1 = 38.0, -46.0, 7.2, 8.0
    b.bmm((-CX, CY0, CZ0), (CX, Y0, CZ1), CW, skip=("+y",))
    b.bmm((-CX, CY0 - 0.25, 6.9), (CX, CY0, 8.2), CW)
    for x in (-36.0, -24.0, -12.0, 12.0, 24.0, 36.0):
        b.cyl((x, -44.0, 0.0), (x, -44.0, CZ0), 0.42, 10, CO, caps=False)
    for x in (-99.0, -77.0, -55.0, 55.0, 77.0, 99.0):                       # roof columns under the overhang
        b.cyl((x, -35.5, 0.0), (x, -35.5, rbot(x, -35.5) + 0.2), 0.5, 10, CO, caps=False)
    # entrance doors under the canopy (glass doors in dark frames)
    for x in (-15.0, -9.0, -3.0, 3.0, 9.0, 15.0):
        b.face([(x - 1.3, Y0 - 0.06, ZG), (x + 1.3, Y0 - 0.06, ZG), (x + 1.3, Y0 - 0.06, 3.3),
                (x - 1.3, Y0 - 0.06, 3.3)], GD, out=(0, -1, 0))
        b.bmm((x - 1.42, Y0 - 0.16, 3.3), (x + 1.42, Y0, 3.46), FD, skip=("+y",))
        for xa, xb in ((x - 1.42, x - 1.3), (x + 1.3, x + 1.42), (x - 0.03, x + 0.03)):
            b.bmm((xa, Y0 - 0.16, ZG), (xb, Y0, 3.3), FD, skip=("+y", "-z", "+z"))
    # sign panel above the canopy: English letters (mesh) on the lower half, the upper half is left for Arabic
    SGX, SGZ0, SGZ1 = 20.0, 8.4, 13.8
    SGY = Y0 - 0.55                                                # front face of the panel
    b.bmm((-SGX, SGY, SGZ0), (SGX, Y0 - 0.15, SGZ1), SP, skip=("+y",))
    sign = MB()
    EN_Z, EN_CAP, EN_D = 9.55, 1.5, 0.18
    tv, tt, (tw, th) = font_mesh("CAIRO INTERNATIONAL AIRPORT", EN_CAP, depth=EN_D)
    if tw > 2 * SGX - 3.0:
        k = (2 * SGX - 3.0) / tw
        tv = [v * k for v in tv]
        tw, th = tw * k, th * k
    sign.add_mesh([Vector((v.x, SGY - EN_D - v.z, EN_Z + v.y)) for v in tv], tt, SL, recalc=True)
    AR_Z, AR_H, AR_W = 12.15, 2.4, 36.0
    M.hook("SignSlot_AR", (0.0, SGY, AR_Z))

    # ---- three jet-bridge stubs on the airside (origin of each = its aircraft door, floor level)
    doors = []
    FZ = 4.4
    for tag, xc in (("A", -66.0), ("B", 0.0), ("C", 66.0)):
        jb = MB()
        jb.bmm((xc - 1.5, Y1, FZ - 0.4), (xc + 1.5, 40.0, FZ + 2.6), JB, skip=("-y",))
        for s in (1, -1):
            jb.face([(xc + s * 1.52, 30.8, FZ + 0.8), (xc + s * 1.52, 39.4, FZ + 0.8), (xc + s * 1.52, 39.4, FZ + 2.0),
                     (xc + s * 1.52, 30.8, FZ + 2.0)], GJ, out=(s, 0, 0))
        jb.revolve([(0.0, FZ - 0.6), (2.3, FZ - 0.6), (2.3, FZ + 2.9), (0.0, FZ + 2.9)], 12, JB,
                   Matrix.Translation((xc, 42.0, 0.0)))
        jb.cyl((xc, 42.0, 0.0), (xc, 42.0, FZ - 0.6), 0.45, 10, CO, caps=False)
        jb.bmm((xc - 1.7, 44.0, FZ - 0.45), (xc + 1.7, 49.4, FZ + 2.75), JB)
        for s in (1, -1):
            jb.face([(xc + s * 1.72, 44.4, FZ + 0.8), (xc + s * 1.72, 49.0, FZ + 0.8), (xc + s * 1.72, 49.0, FZ + 2.0),
                     (xc + s * 1.72, 44.4, FZ + 2.0)], GJ, out=(s, 0, 0))
        jb.bmm((xc - 1.9, 49.4, FZ - 0.5), (xc + 1.9, 51.0, FZ + 2.85), JB)
        jb.face([(xc - 1.5, 51.02, FZ), (xc + 1.5, 51.02, FZ), (xc + 1.5, 51.02, FZ + 2.3), (xc - 1.5, 51.02, FZ + 2.3)],
                BW, out=(0, 1, 0))
        for s in (1, -1):
            jb.bar((xc + s * 1.2, 47.0, FZ - 0.45), (xc + s * 1.2, 47.0, 0.9), 0.25, 0.25, JB)
            wheel(jb, (xc + s * 1.2, 47.0, 0.45), 0.45, 0.35, M_TYRE, M_WHEEL)
        jb.box((xc, 47.0, 0.8), (2.2, 0.5, 0.35), JB)
        door = (xc, 51.0, FZ)
        M.part("JetBridge_" + tag, jb, pivot=door)
        doors.append({"object": "JetBridge_" + tag, "doorFloorCenter": to_unity(door),
                      "doorCenter": to_unity((xc, 51.0, FZ + 1.15)), "doorSize": [3.0, 2.3], "facing": [0, 0, -1],
                      "floorHeight": FZ, "note": "object origin = this door's floor centre"})

    M.part("Body", b)
    M.part("Roof", roof)
    M.part("Glass", gl)
    M.part("Sign_EN", sign)
    M.origin = ("Ground centre of the 220 x 60 m glass box. Landside (entrance, canopy, sign) faces Unity +Z; "
                "airside (jet bridges) faces Unity -Z.")
    M.info = {
        "building": {"length": X1 - X0, "depth": Y1 - Y0, "roofMaxHeight": 18.0,
                     "roofOverhang": {"landside": Y0 - RY0, "airside": RY1 - Y1, "ends": X0 - RX0}},
        "signs": {
            "english": {"object": "Sign_EN", "text": "CAIRO INTERNATIONAL AIRPORT",
                        "center": to_unity((0.0, SGY - EN_D, EN_Z)), "size": [round(tw, 2), round(th, 2)],
                        "depth": EN_D, "normal": [0, 0, 1]},
            "panel": {"center": to_unity((0.0, SGY, (SGZ0 + SGZ1) / 2)), "size": [2 * SGX, SGZ1 - SGZ0],
                      "normal": [0, 0, 1], "color": "navy"},
            "arabicRect": {"hook": "SignSlot_AR", "center": to_unity((0.0, SGY, AR_Z)), "size": [AR_W, AR_H],
                           "normal": [0, 0, 1],
                           "note": "empty rectangle on the front face of the navy sign panel, above the English line; "
                                   "put the Arabic text here (a hair in front of the panel, facing +Z)"},
        },
        "entrance": {"center": to_unity((0.0, Y0, ZG)), "doors": 6, "canopy": {"width": 2 * CX, "depth": Y0 - CY0,
                                                                               "underside": CZ0}},
        "jetBridgeDoors": doors,
    }
    return M


print("BUILDING ...")
MODELS = [build_helicopter(), build_plane(), build_helipad(), build_tower(), build_terminal()]
bpy.context.view_layer.update()


# ================================================================== EXPORT + JSON
def mesh_objs(M):
    return [o for o, n in M.parts if o.type == "MESH"]


def tri_count(objs):
    n = 0
    for c in objs:
        c.data.calc_loop_triangles()
        n += len(c.data.loop_triangles)
    return n


def bounds(M, objs=None):
    lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    inv = M.root.matrix_world.inverted()
    for c in (objs if objs is not None else mesh_objs(M)):
        mw = inv @ c.matrix_world
        for v in c.data.vertices:
            p = mw @ v.co
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
    return lo, hi


def export_model(M, path):
    for ob, nm in M.parts:
        ob.name = nm
    bpy.ops.object.select_all(action="DESELECT")
    M.root.select_set(True)
    for c in M.root.children_recursive:
        c.select_set(True)
    bpy.context.view_layer.objects.active = M.root
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    fsync(path)
    for ob, nm in M.parts:
        ob.name = nm + "__" + M.name


def r2(v):
    return round(v + 0.0, 2)


print("EXPORTING ...")
stats, items = {}, []
for M in MODELS:
    path = os.path.join(OUT_DIR, M.name + ".glb")
    export_model(M, path)
    OUTPUTS.append(path)
    objs = mesh_objs(M)
    tris = tri_count(objs)
    lo, hi = bounds(M)
    if tris > M.budget:
        print("BUDGET_EXCEEDED", M.name, tris, M.budget)
    ext = [hi[i] - lo[i] for i in range(3)]
    if M.name == "Helicopter_AirAmbulance":
        blo, bhi = bounds(M, [M.ob("Body")])
        slo, shi = bounds(M, [M.ob("Skids")])
        dims = {"lengthInclTail": r2(bhi.y - blo.y), "height": r2(hi.z), "bodyWidth": r2(bhi.x - blo.x),
                "skidWidth": r2(shi.x - slo.x), "mainRotorDiameter": 10.2}
    elif M.name == "Plane_Airliner":
        wlo, whi = bounds(M, [M.ob("Wings")])
        dims = {"length": r2(ext[1]), "wingspan": r2(whi.x - wlo.x), "height": r2(hi.z),
                "fuselageDiameter": 3.96}
    elif M.name == "Helipad":
        dims = {"width": r2(ext[0]), "length": r2(ext[1]), "thickness": 0.15}
    elif M.name == "ControlTower":
        dims = {"height": r2(hi.z), "podiumFootprint": [16.0, 16.0], "cabDiameterTop": 11.6}
    else:
        dims = {"buildingLength": 220.0, "buildingDepth": 60.0, "height": r2(hi.z),
                "overallFootprint": [r2(ext[0]), r2(ext[1])]}
    entry = {
        "name": M.name,
        "file": M.name + ".glb",
        "kind": M.kind,
        "dimensions": dims,
        "forwardAxis": "+Z",
        "modelYaw": 0,
        "forwardNote": "front / nose / landside faces Unity +Z (Blender -Y), like the buses; model's left = Unity -X",
        "origin": M.origin,
        "boundsMin": [r2(-hi.x), r2(lo.z), r2(-hi.y)],
        "boundsMax": [r2(-lo.x), r2(hi.z), r2(-lo.y)],
        "triangles": tris,
        "triangleBudget": M.budget,
        "objects": [{"name": nm, "type": o.type, "position": to_unity(o.location),
                     "triangles": tri_count([o]) if o.type == "MESH" else 0} for o, nm in M.parts],
        "materials": sorted({m.name for o in objs for m in o.data.materials}),
    }
    entry.update(M.info)
    items.append(entry)
    stats[M.name] = {"tris": tris, "budget": M.budget, "size_xyz_blender": [r2(e) for e in ext], "dims": dims}

doc = {
    "description": "Heroes of Egypt aviation kit (air-ambulance helicopter, generic airliner, helipad, control tower, "
                   "airport terminal). One .glb per model, built by Tools/blender_build_aviation_kit.py (Blender, headless).",
    "units": "metres",
    "coordinates": "Unity local space of the model root after glTFast import: x = Unity +X (glTFast mirrors Blender X: "
                   "unity = (-bx, bz, -by)), y = up, z = Unity +Z = the model's FRONT (nose / landside), same "
                   "convention as the buses (Blender -Y forward). modelYaw 0 = front already faces +Z.",
    "materials": "Plain-colour Principled BSDF (glTF PBR) only, no textures. Every material whose name contains "
                 "'Glass' is meant to be made transparent in Unity; an opaque dark interior surface sits behind each one. "
                 "Window_Cabin_Dark / Window_Ribbon_Dark are opaque painted windows on purpose.",
    "items": items,
}
with open(OUT_JSON, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1, ensure_ascii=False)
fsync(OUT_JSON)
OUTPUTS.append(OUT_JSON)
print("WROTE_JSON", OUT_JSON)


# ================================================================== PREVIEW (Cycles CPU, grid of views)
world = bpy.data.worlds.new("CairoSky")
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
ramp.color_ramp.elements[0].color = (0.62, 0.7, 0.8, 1)
ramp.color_ramp.elements[1].position = 0.55
ramp.color_ramp.elements[1].color = (0.2, 0.38, 0.72, 1)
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
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
try:
    scene.view_settings.look = "Medium High Contrast"
except Exception:
    pass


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


BYN = {M.name: M for M in MODELS}
P_PAD = Vector((150.0, -80.0, 0.0))
P_HELI = P_PAD + Vector((5.0, 1.0, 0.0))        # preview only: parked off-centre so the H marking stays visible
P_PLANE = Vector((62.0, 64.2, 0.0))
P_TOWER = Vector((-175.0, 70.0, 0.0))
BYN["Terminal_Airport"].root.location = (0, 0, 0)
BYN["Plane_Airliner"].root.location = P_PLANE
BYN["Helipad"].root.location = P_PAD + Vector((0, 0, 0.15))
BYN["Helicopter_AirAmbulance"].root.location = P_HELI + Vector((0, 0, 0.155))
BYN["ControlTower"].root.location = P_TOWER

gm = mat("Preview_Apron", lin("#77756f"), 0.9)
env = MB()
env.face([(-600, -600, 0.0), (600, -600, 0.0), (600, 600, 0.0), (-600, 600, 0.0)], gm, out=(0, 0, 1))
env.finish("Preview_Ground")
bpy.context.view_layer.update()

H, PL, TW = P_HELI, P_PLANE, P_TOWER
VIEWS = [
    ("heli_front_left", H + Vector((8.5, -11.0, 3.0)), H + Vector((0, 0.6, 1.7)), 35),
    ("heli_right_side", H + Vector((-13.5, 3.5, 2.6)), H + Vector((0, 2.2, 1.9)), 35),
    ("heli_helipad_aerial", P_PAD + Vector((17.0, -19.0, 21.0)), P_PAD + Vector((0, 0, 0.5)), 30),
    ("plane_front_left", PL + Vector((35.0, -10.0, 30.0)), PL + Vector((0, -5.0, 3.0)), 32),
    ("plane_right_side", PL + Vector((-62.0, 4.0, 6.0)), PL + Vector((0, 1.5, 5.0)), 35),
    ("tower", TW + Vector((42.0, -58.0, 14.0)), TW + Vector((0, 0, 24.0)), 30),
    ("terminal_landside", Vector((85.0, -190.0, 30.0)), Vector((0, -15.0, 8.0)), 30),
    ("terminal_sign", Vector((14.0, -78.0, 7.5)), Vector((0, -31.0, 10.8)), 45),
    ("terminal_airside", Vector((-70.0, 160.0, 34.0)), Vector((8.0, 35.0, 6.0)), 30),
]

if not NORENDER:
    tmpd = tempfile.mkdtemp(prefix="aviation_prev_")
    VW, VH = 960, 640
    shots = []
    for name, loc, tgt, lens in VIEWS:
        aim(loc, tgt, lens)
        p = os.path.join(tmpd, name + ".png")
        if render(p, VW, VH, 20):
            shots.append(p)
            if CHECK:
                os.makedirs(CHECK, exist_ok=True)
                shutil.copyfile(p, os.path.join(CHECK, "aviation_" + name + ".png"))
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
            info["nodes"] = {n.get("name"): n.get("translation") for n in gj.get("nodes", [])}
            info["materials"] = len(gj.get("materials", []))
            info["blend_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "BLEND")
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
