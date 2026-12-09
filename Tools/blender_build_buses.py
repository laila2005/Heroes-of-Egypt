"""Build EGYPTIAN BUSES for Heroes of Egypt traffic (and the SUTech university bus).

Run headless (re-runnable, overwrites only its own outputs):
  blender --background --factory-startup --python blender_build_buses.py -- [project_root] [--norender]
          [--check=<dir>]   (optional extra per-bus inspection renders + backface check written to <dir>)

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/Vehicles/Bus_CairoMidibus.glb    blue Cairo/Giza public-transport midibus
  HeroesOfEgypt/Assets/_Project/Art/Vehicles/Bus_Coach33.glb         33-seat tourist coach, royal blue + white
  HeroesOfEgypt/Assets/_Project/Art/Vehicles/Bus_Coach33_White.glb   white + navy coach (SUTech university bus)
  Blender/preview_buses.png                                          Cycles CPU 3/4 front preview of all three

Orientation / origin (every bus):
  FRONT faces Blender -Y (= Unity +Z after glTFast). Left = Blender +X (= Unity -X). Origin = ground centre of the
  body footprint, tyres rest on z = 0. Real metres.
Hierarchy in each .glb:
  <Bus> (empty) -> <Bus>_Body                 everything that does not move (several materials)
                -> Wheel_FL, Wheel_FR, Wheel_RL, Wheel_RR   origin = wheel centre, spin about local X
                -> DestSign (midibus only)    writable destination card just in front of the top of the windscreen,
                                              UVs 0..1 (u left -> right, v bottom -> top as seen from the front)
Materials: Principled BSDF only (colour / metallic / roughness); the coach side liveries and the coach grille mesh
are packed numpy PNGs. No text, no real logos or brand names anywhere.
Lamp material names contain "Headlight" / "Tail" so Tools/blender_vehicle_fronts.py detects the front.
"""
import bpy, bmesh, math, os, sys, json, struct
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
CHECK = next((a.split("=", 1)[1] for a in argv if a.startswith("--check=")), None)
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Vehicles")
PREVIEW = os.path.join(ROOT, "Blender", "preview_buses.png")
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")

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


# ------------------------------------------------------------------ colour / texture helpers (from the roadside kit)
def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def lin(h):
    c = hexc(h)
    return tuple(float(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c)


def sstep(e0, e1, x):
    t = np.clip((np.asarray(x, np.float64) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def make_image(name, img, alpha=None, noncolor=False):
    """numpy sRGB image (row 0 = top) -> packed Blender PNG image (embedded into the .glb on export)"""
    H, W = img.shape[:2]
    im = bpy.data.images.new(name, W, H, alpha=alpha is not None, is_data=noncolor)
    if noncolor:
        im.colorspace_settings.name = "Non-Color"
    rgba = np.ones((H, W, 4), np.float32)
    rgba[:, :, :3] = np.clip(np.flipud(img), 0, 1)
    if alpha is not None:
        rgba[:, :, 3] = np.clip(np.flipud(alpha), 0, 1)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "PNG"
    try:
        im.pack()
    except Exception as e:
        print("PACK_FAILED", name, e)
    return im


# ------------------------------------------------------------------ colours
SKY = "#4a83b5"          # Cairo/Giza public-transport light blue
NAVY_MID = "#1f3c88"     # midibus lower skirt / bumper
ROYAL = "#2a58a0"        # coach royal blue
NAVY = "#1b2f66"         # white coach accents
WHITE = "#f1f2ef"

LIVERY_H = 1.60          # coach livery texture covers z = 0 .. 1.60 m of the body sides


def tex_livery(kind, L, W=2048, H=352):
    """side livery for the coach, u = (y + L/2) / L (front at u = 0 on BOTH sides), v = z / LIVERY_H"""
    HT = LIVERY_H
    y = (np.arange(W) + 0.5) / W * L - L / 2
    z = HT - (np.arange(H) + 0.5) / H * HT
    Z = z[:, None]
    px = HT / H

    def above(edge):                       # anti-aliased  Z >= edge   (edge: per-column array)
        return np.clip((Z - np.asarray(edge)[None, :]) / px + 0.5, 0, 1)

    def band(lo, hi):
        return above(lo) * (1 - above(hi))

    img = np.empty((H, W, 3), np.float32)
    img[:] = hexc(WHITE)

    def paint(mask, c):
        img[:] = img * (1 - mask[..., None]) + hexc(c)[None, None, :] * mask[..., None]

    full = np.full(W, 9.0)
    if kind == "blue":
        # royal blue wraps round the front corner, then a broad swoosh whose lower edge sweeps up from the front
        # skirt to a band under the windows; two thin pinstripes follow it below
        t = np.clip((y + 4.35) / 4.9, 0, 1)
        zb = 1.30 * (1 - (1 - t) ** 2.2) + 0.08 * np.clip((y - 0.55) / (L / 2 - 0.55), 0, 1)
        paint(band(zb, full), ROYAL)
        for off, wd in ((0.13, 0.05), (0.23, 0.028)):
            c = zb - off
            paint(band(c - wd / 2, c + wd / 2), ROYAL)
        # rear skirt wraps up to the bumper line so the blue rear bumper meets blue on the side
        paint(band(np.full(W, -1.0), 0.74 * sstep(4.75 - 1.05, 4.75 - 0.6, y)), ROYAL)
    else:
        # white body, navy skirt + navy swoosh rising from the front skirt to a band under the windows
        skirt = 0.50 + 0.24 * (1 - sstep(-4.25, -3.55, y)) + 0.24 * sstep(3.70, 4.30, y)
        paint(band(np.full(W, -1.0), skirt), NAVY)
        c = 0.47 + 0.98 * sstep(-4.5, 0.9, y)
        paint(band(c - 0.07, c + 0.07), NAVY)
        for off, wd in ((0.17, 0.036), (0.26, 0.018)):
            cc = c - off
            paint(band(cc - wd / 2, cc + wd / 2), NAVY)
    # very light road dust towards the bottom
    dust = np.clip((0.55 - Z) / 0.55, 0, 1) * 0.06
    img *= (1 - dust)[..., None]
    return img


def tex_grille(res=64):
    """black diamond mesh (one tile = 0.08 m)"""
    yy, xx = np.mgrid[0:res, 0:res] / res
    lines = []
    for f in (((xx + yy) * 2) % 1, ((xx - yy) * 2) % 1):
        d = np.minimum(f, 1 - f)
        lines.append(np.clip((0.09 - d) * res / 2 + 0.5, 0, 1))
    m = np.maximum(*lines)
    return hexc("#060607") * (1 - m[..., None]) + hexc("#4b5055") * m[..., None]


# ------------------------------------------------------------------ materials
MATS, TILE, UVFN = {}, {}, {}


def mat(name, rgb=(0.8, 0.8, 0.8), rough=0.6, metal=0.0, image=None, tile=1.0, emit=None, emit_strength=0.0):
    """Principled BSDF only. rgb = linear colour; image -> base colour texture"""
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
    if image is not None:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image
        t.location = (-500, 250)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    m.use_backface_culling = True
    m.diffuse_color = (*rgb, 1)
    m.roughness = rough
    m.metallic = metal
    MATS[name] = m
    TILE[name] = tile
    return m


M_SKY = mat("Paint_SkyBlue", lin(SKY), 0.35)
M_NAVY_MID = mat("Paint_NavyBlue", lin(NAVY_MID), 0.38)
M_WHITE = mat("Paint_White", lin(WHITE), 0.33)
M_ROYAL = mat("Paint_RoyalBlue", lin(ROYAL), 0.32)
M_NAVY = mat("Paint_Navy", lin(NAVY), 0.35)
M_BLACK = mat("Trim_Black", lin("#121314"), 0.5)
M_GLASS = mat("Glass_Tinted", lin("#1d2932"), 0.05)
M_WELL = mat("WheelWell_Dark", lin("#141414"), 0.95)
M_UNDER = mat("Underbody_Dark", lin("#1c1c1c"), 0.95)
M_TYRE = mat("Tyre_Rubber", lin("#1c1c1c"), 0.86)
M_RIM_BLUE = mat("Steel_Wheel_Blue", lin("#2a62bf"), 0.4, 0.3)
M_RIM_SILVER = mat("Steel_Wheel_Silver", lin("#c6cacd"), 0.3, 0.8)
M_HUB = mat("Wheel_Hub_Dark", lin("#3a3d40"), 0.5, 0.5)
M_HUB_CHROME = mat("Wheel_Hub_Chrome", lin("#d9dcde"), 0.18, 1.0)
M_CHROME = mat("Chrome_Trim", lin("#d6d9db"), 0.15, 1.0)
M_BEZEL = mat("Lamp_Bezel_Chrome", lin("#b9bec2"), 0.2, 0.9)
M_HEAD = mat("Lamp_Headlight_Lens", lin("#eef2f4"), 0.08)
M_AMBER = mat("Lamp_Indicator_Amber", lin("#f29a1d"), 0.25)
M_TAIL = mat("Lamp_Tail_Red", lin("#b3141c"), 0.25)
M_PLATE = mat("Plate_Blank", lin("#e6e9ec"), 0.5)
M_GRILLE = mat("Grille_Black", lin("#0c0c0d"), 0.6)
M_SLAT = mat("Grille_Slat_Grey", lin("#5c6166"), 0.35, 0.6)
M_MESH = mat("Grille_Mesh", (1, 1, 1), 0.55, image=make_image("Tex_Grille_Mesh", tex_grille()))
M_MIRROR = mat("Mirror_Glass", lin("#aeb6bb"), 0.08, 1.0)
M_SIGN = mat("DestSign_Card", lin("#f3f1ea"), 0.65)
M_HATCH = mat("Roof_Hatch_Grey", lin("#c8cbcd"), 0.5)
M_ACPOD = mat("Roof_AC_Unit", lin("#dfe2e2"), 0.45)


# ------------------------------------------------------------------ mesh builder (MB from the roadside kit + extras)
SIDES = {"-z": lambda a, b: [(a[0], a[1], a[2]), (a[0], b[1], a[2]), (b[0], b[1], a[2]), (b[0], a[1], a[2])],
         "+z": lambda a, b: [(a[0], a[1], b[2]), (b[0], a[1], b[2]), (b[0], b[1], b[2]), (a[0], b[1], b[2])],
         "-y": lambda a, b: [(a[0], a[1], a[2]), (b[0], a[1], a[2]), (b[0], a[1], b[2]), (a[0], a[1], b[2])],
         "+y": lambda a, b: [(b[0], b[1], a[2]), (a[0], b[1], a[2]), (a[0], b[1], b[2]), (b[0], b[1], b[2])],
         "-x": lambda a, b: [(a[0], b[1], a[2]), (a[0], a[1], a[2]), (a[0], a[1], b[2]), (a[0], b[1], b[2])],
         "+x": lambda a, b: [(b[0], a[1], a[2]), (b[0], b[1], a[2]), (b[0], b[1], b[2]), (b[0], a[1], b[2])]}
Ry = lambda a: Matrix.Rotation(a, 4, "Y")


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

    def cyl(self, p0, p1, r, segs, m, caps=True, smooth=True):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.lathe([(r, 0), (r, d.length)], segs, m, smooth, caps, caps, mtx=Matrix.Translation(p0) @ rot)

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

    def rbox(self, c, s, bevel, m, segs=1, rot=None):
        """box with chamfered / rounded edges"""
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
            mname = self.mats[f.material_index].name if f.material_index < len(self.mats) else ""
            fn = UVFN.get(mname)
            if fn is not None:
                for l in f.loops:
                    l[self.uvl].uv = fn(l.vert.co)
                continue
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


def empty(name):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 1
    scene.collection.objects.link(e)
    return e


# ================================================================== bus shell: plan rings stacked in height
# A ring = rounded rectangle in plan at height z: half-width w, front set-back sf (from -L/2), rear set-back sr
# (from +L/2), front / rear corner radii rf / rr, front bulge bf (the front face bows forward by bf at the centre).
# Points run counter-clockwise seen from above, starting at the front-right end of the front straight.
GRP = {"F": "front", "FCL": "fcorner", "FCR": "fcorner", "SL": "side", "SR": "side",
       "RCL": "rcorner", "RCR": "rcorner", "R": "rear"}


def RG(z, w, sf, sr, rf, rr, bf=0.0):
    return dict(z=z, w=w, sf=sf, sr=sr, rf=rf, rr=rr, bf=bf)


class Shape:
    def __init__(self, L, rings, z_low, arches, nf=4, nr=3, fx=(-1, -0.5, 0, 0.5, 1), rx=(1, 0.5, 0, -0.5, -1)):
        """arches: (axle y, wheel radius = arch centre height, arch radius, wheel-house depth)"""
        self.L, self.rings, self.z_low, self.arches = L, rings, z_low, arches
        self.nf, self.nr, self.fx, self.rx = nf, nr, fx, rx
        self.zb, self.ztop = rings[0]["z"], rings[-1]["z"]

    def at(self, z):
        rs = self.rings
        if z <= rs[0]["z"]:
            return dict(rs[0])
        for a, b in zip(rs, rs[1:]):
            if z <= b["z"]:
                t = (z - a["z"]) / (b["z"] - a["z"])
                return {k: a[k] + (b[k] - a[k]) * t for k in a}
        return dict(rs[-1])

    def w(self, z):
        return self.at(z)["w"]

    def yf(self, z, x=0.0):
        r = self.at(z)
        a = r["w"] - r["rf"]
        f = min(abs(x) / a, 1.0)
        return -self.L / 2 + r["sf"] - r["bf"] * (1 - f * f)

    def yr(self, z):
        return self.L / 2 - self.at(z)["sr"]

    def ce(self, z):            # where the flat side starts (behind the front corner)
        r = self.at(z)
        return -self.L / 2 + r["sf"] + r["rf"]

    def re(self, z):            # where the flat side ends (before the rear corner)
        r = self.at(z)
        return self.L / 2 - r["sr"] - r["rr"]

    def pt(self, z, s, off=0.0):
        """point + outward normal on the shell at height z; s = signed arc length from the front centre
        (s > 0 towards +X = left, s < 0 towards -X = right), continuing round the front corner onto the side"""
        sg = 1.0 if s >= 0 else -1.0
        s = abs(s)
        r = self.at(z)
        w, rf, bf = r["w"], r["rf"], r["bf"]
        yf = -self.L / 2 + r["sf"]
        a = w - rf
        q = rf * math.pi / 2
        if s <= a:
            f = s / a
            x, y = s, yf - bf * (1 - f * f)
            n = Vector((2 * bf * s / (a * a), -1.0, 0.0)).normalized()
        elif s <= a + q:
            ang = -math.pi / 2 + (s - a) / rf
            x, y = a + rf * math.cos(ang), yf + rf + rf * math.sin(ang)
            n = Vector((math.cos(ang), math.sin(ang), 0.0))
        else:
            x, y = w, yf + rf + (s - a - q)
            n = Vector((1.0, 0.0, 0.0))
        nn = Vector((sg * n.x, n.y, 0.0))
        return Vector((sg * x, y, z)) + nn * off, nn

    def ring_pts(self, r, splits):
        L, nf, nr = self.L, self.nf, self.nr
        w, rf, rr, bf = r["w"], r["rf"], r["rr"], r["bf"]
        yf, yr = -L / 2 + r["sf"], L / 2 - r["sr"]
        a, b = w - rf, w - rr
        s0, s1 = yf + rf, yr - rr
        P = []
        for f in self.fx[:-1]:
            P.append((f * a, yf - bf * (1 - f * f), "F"))
        for k in range(nf):
            t = -math.pi / 2 + math.pi / 2 * k / nf
            P.append((a + rf * math.cos(t), s0 + rf * math.sin(t), "FCL"))
        P.append((w, s0, "SL"))
        for y in sorted(splits):
            if s0 + 0.02 < y < s1 - 0.02:
                P.append((w, y, "SL"))
        for k in range(nr):
            t = math.pi / 2 * k / nr
            P.append((b + rr * math.cos(t), s1 + rr * math.sin(t), "RCL"))
        for f in self.rx[:-1]:
            P.append((f * b, yr, "R"))
        for k in range(nr):
            t = math.pi / 2 + math.pi / 2 * k / nr
            P.append((-b + rr * math.cos(t), s1 + rr * math.sin(t), "RCR"))
        P.append((-w, s1, "SR"))
        for y in sorted(splits, reverse=True):
            if s0 + 0.02 < y < s1 - 0.02:
                P.append((-w, y, "SR"))
        for k in range(nf):
            t = math.pi + math.pi / 2 * k / nf
            P.append((-a + rf * math.cos(t), s0 + rf * math.sin(t), "FCR"))
        return P


def build_shell(mb, S, matf):
    """closed body shell: lofted plan rings + wheel-arch cut-outs (side fill + wheel houses) + floor"""
    zl = S.z_low
    lower = [r for r in S.rings if r["z"] <= zl + 1e-6]
    upper = [r for r in S.rings if r["z"] >= zl - 1e-6]
    splits = sorted(y for (yA, rad, Ra, d) in S.arches for y in (yA - Ra, yA + Ra))
    made = []

    def loft(rings, spl, skip_arches):
        R = [S.ring_pts(r, spl) for r in rings]
        n = len(R[0])
        assert all(len(p) == n for p in R), [len(p) for p in R]
        V = []
        for r, pts in zip(rings, R):
            row = [mb.bm.verts.new((x, y, r["z"])) for x, y, t in pts]
            made.extend(row)
            V.append(row)
        for bi in range(len(rings) - 1):
            z0, z1 = rings[bi]["z"], rings[bi + 1]["z"]
            for i in range(n):
                j = (i + 1) % n
                tag = R[bi][i][2]
                q = (V[bi][i], V[bi][j], V[bi + 1][j], V[bi + 1][i])
                c = (q[0].co + q[1].co + q[2].co + q[3].co) / 4
                if skip_arches and tag in ("SL", "SR") and any(abs(c.y - a[0]) < a[2] - 1e-4 for a in S.arches):
                    continue
                f = mb.bm.faces.new(q)
                f.material_index = mb.mi(matf(z0, z1, GRP[tag], c))
                f.smooth = True
        return V, R

    VL, RL = loft(lower, splits, True)
    VU, RU = loft(upper, [], False)
    f = mb.bm.faces.new(VU[-1])                     # roof cap (CCW from above -> faces up)
    f.material_index = mb.mi(matf(S.ztop, S.ztop, "cap", None))
    f.smooth = True
    # floor with notches for the wheel houses (faces down)
    bot = []
    for (x, y, t) in RL[0]:
        bot.append((x, y))
        for (yA, rad, Ra, d) in S.arches:
            if t == "SL" and abs(y - (yA - Ra)) < 1e-6:
                bot += [(x - d, yA - Ra), (x - d, yA + Ra)]
            if t == "SR" and abs(y - (yA + Ra)) < 1e-6:
                bot += [(x + d, yA + Ra), (x + d, yA - Ra)]
    vs = [mb.bm.verts.new((x, y, S.zb)) for x, y in reversed(bot)]
    f = mb.bm.faces.new(vs)
    f.material_index = mb.mi(M_UNDER)
    # wheel arches: flat side fill above each arch (fan to the two top corners, no T-junctions) + wheel house
    N = 10
    for (yA, zc, Ra, d) in S.arches:
        arc = [(yA + Ra * math.cos(math.pi - math.pi * k / N), zc + Ra * math.sin(math.pi - math.pi * k / N))
               for k in range(N + 1)]
        for sg in (1, -1):
            w = S.w(zc)
            X, Xi = sg * w, sg * (w - d)
            TL, TR = (yA - Ra, zl), (yA + Ra, zl)
            mid = N // 2
            sm = matf(zc, zl, "side", Vector((X, yA, (zc + zl) / 2)))
            for k in range(N):
                tg = TL if k < mid else TR
                p, q = arc[k], arc[k + 1]
                ff = mb.face([(X, p[0], p[1]), (X, q[0], q[1]), (X, tg[0], tg[1])], sm, out=(sg, 0, 0), smooth=True)
                made.extend(ff.verts)
            ff = mb.face([(X, arc[mid][0], arc[mid][1]), (X, TR[0], TR[1]), (X, TL[0], TL[1])], sm, out=(sg, 0, 0),
                         smooth=True)
            made.extend(ff.verts)
            poly = [(yA - Ra, S.zb)] + arc + [(yA + Ra, S.zb)]
            for p, q in zip(poly, poly[1:]):
                cy, cz = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                mb.face([(X, p[0], p[1]), (X, q[0], q[1]), (Xi, q[0], q[1]), (Xi, p[0], p[1])], M_WELL,
                        out=(0, yA - cy, zc - cz))
            mb.face([(Xi, y, z) for y, z in poly], M_WELL, out=(sg, 0, 0))
    bmesh.ops.remove_doubles(mb.bm, verts=list({v for v in made if v.is_valid}), dist=1e-5)


# ------------------------------------------------------------------ detail helpers
def pane(mb, X, sg, poly, m):
    """flat polygon on a side plane x = X, poly = [(y, z), ...]"""
    return mb.face([(X, y, z) for y, z in poly], m, out=(sg, 0, 0))


def slab(mb, sg, W, t, poly, m):
    """door leaf etc.: polygon standing proud of the side x = sg*W by t, with its edges closed"""
    Xo, Xi = sg * (W + t), sg * W
    mb.face([(Xo, y, z) for y, z in poly], m, out=(sg, 0, 0))
    cy = sum(p[0] for p in poly) / len(poly)
    cz = sum(p[1] for p in poly) / len(poly)
    for p, q in zip(poly, poly[1:] + poly[:1]):
        my, mz = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        mb.face([(Xi, p[0], p[1]), (Xi, q[0], q[1]), (Xo, q[0], q[1]), (Xo, p[0], p[1])], m, out=(0, my - cy, mz - cz))


def spans(y0, y1, n, gap):
    w = (y1 - y0 - gap * (n - 1)) / n
    return [(y0 + k * (w + gap), y0 + k * (w + gap), y0 + k * (w + gap) + w) for k in range(n)]


def side_windows(mb, S, sg, wins, z0, z1, off=0.006, slide=None):
    """wins: (front edge y at z0, front edge y at z1, rear edge y). slide = z of the sliding-window split"""
    X = sg * (S.w((z0 + z1) / 2) + off)
    for (yb, yt, y1) in wins:
        fe = lambda z: yb + (yt - yb) * (z - z0) / (z1 - z0)
        if slide is None:
            pane(mb, X, sg, [(fe(z0), z0), (y1, z0), (y1, z1), (fe(z1), z1)], M_GLASS)
            continue
        za, zb_ = slide - 0.018, slide + 0.018
        pane(mb, X, sg, [(fe(z0), z0), (y1, z0), (y1, za), (fe(za), za)], M_GLASS)
        ym = (fe(zb_) + y1) / 2
        pane(mb, X, sg, [(fe(zb_), zb_), (ym - 0.016, zb_), (ym - 0.016, z1), (fe(z1), z1)], M_GLASS)
        pane(mb, X, sg, [(ym + 0.016, zb_), (y1, zb_), (y1, z1), (ym + 0.016, z1)], M_GLASS)


def front_patch(mb, S, s0, s1, z0, z1, m, off=0.012, ns=4, uvs=(1.0, 1.0)):
    """curved panel following the front face / corners between arc lengths s0..s1 and heights z0..z1.
    uvs = (u repeats, v repeats); u runs left -> right as seen from the front"""
    rows = []
    for k, z in enumerate((z0, z1)):
        rows.append([S.pt(z, s0 + (s1 - s0) * i / ns, off) for i in range(ns + 1)])
    for i in range(ns):
        p = [rows[0][i][0], rows[0][i + 1][0], rows[1][i + 1][0], rows[1][i][0]]
        nrm = rows[0][i][1] + rows[0][i + 1][1]
        u0, u1 = uvs[0] * i / ns, uvs[0] * (i + 1) / ns
        mb.face(p, m, uv=[(u0, 0), (u1, 0), (u1, uvs[1]), (u0, uvs[1])], out=nrm)


def wheel_mesh(r, wd, sg, dual, rim_m, hub_m, segs=16):
    """tyre + steel wheel lathed about local X; outer face towards sg*X; origin = wheel centre"""
    mb = MB()
    hw = wd / 2
    rr = r * 0.52
    dish = 0.09 if dual else 0.07
    prof = [(0.0, -hw + 0.04), (rr, -hw + 0.03), (r * 0.86, -hw), (r, -hw + 0.05)]
    ms = [M_WELL, M_TYRE, M_TYRE]
    if dual:   # twin tyres: groove between the two
        prof += [(r, -0.03), (r * 0.9, -0.012), (r * 0.9, 0.012), (r, 0.03)]
        ms += [M_TYRE] * 4
    prof += [(r, hw - 0.05), (r * 0.86, hw), (rr, hw - 0.02), (rr * 0.82, hw - dish), (rr * 0.42, hw - dish - 0.005),
             (rr * 0.36, hw - 0.035), (0.0, hw - 0.03)]
    ms += [M_TYRE, M_TYRE, M_TYRE, rim_m, rim_m, hub_m, hub_m]
    mb.lathe(prof, segs, ms, smooth=True, mtx=Ry(sg * math.pi / 2))
    # wheel nuts ring (six small studs) - reads as a steel wheel hub
    for k in range(6):
        a = TAU * k / 6
        c = Vector((sg * (hw - 0.03), rr * 0.27 * math.cos(a), rr * 0.27 * math.sin(a)))
        mb.box(c, (0.03, 0.022, 0.022), hub_m)
    return mb


class Bus:
    def __init__(self, name, L, W, H):
        self.name, self.L, self.W, self.H = name, L, W, H
        self.root = empty(name)
        self.body = MB()
        self.parts = []          # (object, export name)
        self.wheels = {}

    def part(self, export, mb):
        ob = mb.finish(export + "__" + self.name, self.root)
        self.parts.append((ob, export))
        return ob

    def wheel(self, export, loc, r, wd, sg, dual, rim_m, hub_m):
        ob = self.part(export, wheel_mesh(r, wd, sg, dual, rim_m, hub_m))
        ob.location = loc
        self.wheels[export] = [round(v, 3) for v in loc]
        return ob

    def done(self):
        self.body_ob = self.body.finish(self.name + "_Body", self.root)
        return self


def add_wheels(b, S, front, rear, rim_m, hub_m, inset=0.03):
    """front / rear = (width, dual)"""
    for (yA, rad, Ra, d), tag, (wd, dual) in zip(S.arches, ("F", "R"), (front, rear)):
        for sg, side in ((1, "L"), (-1, "R")):
            xc = sg * (S.w(rad) - inset - wd / 2)
            b.wheel("Wheel_%s%s" % (tag, side), (xc, yA, rad), rad, wd, sg, dual, rim_m, hub_m)


def bug_mirror(mb, S, sg, z_att, z_head, reach, m_arm, m_head, head=(0.16, 0.08, 0.30), out=0.19, arm_r=0.02):
    """'bug-eye' mirror: stalk from the side behind the front corner, curving forward and down in front of the
    windscreen corner, mirror head hanging at z_head; mirror glass faces the driver (+Y)"""
    W = S.w(z_att)
    y0 = S.ce(z_att)
    yh = S.yf(z_head) - reach
    pts = [(sg * (W - 0.02), y0 + 0.12, z_att),
           (sg * (W + 0.10), y0 + 0.02, z_att + 0.06),
           (sg * (W + out), S.yf(z_att) - reach * 0.35, z_att + 0.05),
           (sg * (W + out), yh - 0.02, z_att - 0.08),
           (sg * (W + out - 0.01), yh, z_head + head[2] / 2 + 0.04)]
    mb.sweep(pts, arm_r, 6, m_arm)
    hc = (sg * (W + out - 0.01), yh, z_head)
    bev = 0.03
    mb.rbox(hc, head, bev, m_head, segs=1)
    # mirror glass sits on the flat part of the head's back face (inside the chamfer, so its back never shows)
    mb.panel((hc[0], hc[1] + head[1] / 2 + 0.002, hc[2]), head[0] - 2 * bev - 0.012, head[2] - 2 * bev - 0.012,
             "+y", M_MIRROR)


# ================================================================== 1. Cairo / Giza public-transport midibus
def build_midibus():
    L, W, H = 8.5, 1.15, 3.0
    yF1 = -L / 2 + 1.40                 # front axle
    yR1 = yF1 + 4.55                    # rear axle (wheelbase 4.55, rear overhang 2.55)
    arches = [(yF1, 0.42, 0.54, 0.36), (yR1, 0.42, 0.54, 0.52)]
    rings = [
        RG(0.33, W, 0.015, 0.012, 0.17, 0.12),
        RG(0.42, W, 0.000, 0.000, 0.17, 0.12),
        RG(0.68, W, 0.000, 0.000, 0.17, 0.12),     # bumper top
        RG(0.70, W, 0.040, 0.030, 0.19, 0.14),
        RG(1.00, W, 0.040, 0.030, 0.19, 0.14),     # z_low: white stripe bottom
        RG(1.12, W, 0.045, 0.030, 0.19, 0.14),     # white stripe top
        RG(1.30, W, 0.050, 0.030, 0.20, 0.14),     # windscreen surround
        RG(1.38, W, 0.055, 0.030, 0.20, 0.14),     # windscreen bottom
        RG(1.55, W, 0.083, 0.030, 0.21, 0.14),     # side window band bottom
        RG(2.55, W, 0.255, 0.030, 0.22, 0.14),     # windscreen / window band top
        RG(2.62, W, 0.272, 0.030, 0.23, 0.14),
        RG(2.80, W, 0.315, 0.035, 0.24, 0.15),     # roof edge
        RG(2.92, W - 0.03, 0.370, 0.060, 0.25, 0.17),
        RG(2.98, W - 0.08, 0.430, 0.100, 0.26, 0.19),
        RG(3.00, W - 0.16, 0.490, 0.160, 0.26, 0.19),
    ]
    S = Shape(L, rings, 1.00, arches)

    def matf(z0, z1, g, c):
        zm = (z0 + z1) / 2
        if g == "cap":
            return M_SKY
        if g == "front":
            for top, m in ((0.70, M_NAVY_MID), (1.30, M_SKY), (1.38, M_BLACK), (2.55, M_GLASS), (2.62, M_BLACK)):
                if zm < top:
                    return m
            return M_SKY
        if g == "fcorner":
            for top, m in ((0.70, M_NAVY_MID), (1.00, M_SKY), (1.12, M_WHITE), (1.30, M_SKY), (2.62, M_BLACK)):
                if zm < top:
                    return m
            return M_SKY
        # side, rear corners, rear: navy skirt, white stripe, light blue, black window band, light blue
        for top, m in ((1.00, M_NAVY_MID), (1.12, M_WHITE), (1.55, M_SKY), (2.55, M_BLACK)):
            if zm < top:
                return m
        return M_SKY

    b = Bus("Bus_CairoMidibus", L, W, H)
    mb = b.body
    build_shell(mb, S, matf)

    # ---- front: dark grille with slats, round-ish headlights in chrome housings, plain chrome badge, plate
    yg = S.yf(0.90)
    mb.box((0, yg - 0.012, 0.90), (1.22, 0.03, 0.22), M_GRILLE)
    for zz in (0.855, 0.945):
        mb.box((0, yg - 0.029, zz), (1.16, 0.01, 0.026), M_SLAT)
    for sg in (1, -1):
        mb.box((sg * 0.80, yg - 0.010, 0.90), (0.28, 0.026, 0.22), M_BEZEL)
        mb.cyl((sg * 0.75, yg - 0.022, 0.905), (sg * 0.75, yg - 0.032, 0.905), 0.078, 14, M_HEAD)
        mb.box((sg * 0.895, yg - 0.026, 0.905), (0.065, 0.012, 0.15), M_AMBER)
        mb.cyl((sg * 0.70, S.yf(0.52) - 0.0, 0.52), (sg * 0.70, S.yf(0.52) - 0.010, 0.52), 0.04, 10, M_HEAD)
    mb.rbox((0, S.yf(1.20) - 0.008, 1.20), (0.26, 0.02, 0.055), 0.008, M_CHROME)
    mb.box((0, -L / 2 - 0.004, 0.50), (0.36, 0.01, 0.12), M_PLATE)
    for x0, x1 in ((-0.88, -0.12), (0.08, 0.84)):
        z0, z1 = 1.43, 1.56
        mb.bar((x0, S.yf(z0) - 0.016, z0), (x1, S.yf(z1) - 0.016, z1), 0.02, 0.012, M_BLACK, side=(0, 0, 1))
    # ---- mirrors (black arms, hanging heads ahead of the windscreen corners)
    for sg in (1, -1):
        bug_mirror(mb, S, sg, 2.30, 1.92, 0.16, M_BLACK, M_BLACK, head=(0.15, 0.07, 0.30), out=0.17, arm_r=0.018)

    # ---- side windows (black band 1.55-2.55, sliding upper halves) and doors on the right (kerb) side
    z0, z1 = 1.60, 2.50
    fb, ft = S.ce(z0) + 0.07, S.ce(z1) + 0.07
    rear_end = S.re(2.0) - 0.06
    dF = (yF1 + 0.60, yF1 + 1.50)                 # front door, just behind the front wheel
    dM = (yR1 - 1.55, yR1 - 0.65)                 # middle door, ahead of the rear wheel
    right = [(fb, ft, -3.05), (-2.97, -2.97, dF[0] - 0.08), (dF[1] + 0.08, dF[1] + 0.08, dM[0] - 0.08)]
    right += spans(dM[1] + 0.08, rear_end, 3, 0.08)
    left = [(fb, ft, -3.05)] + spans(-2.97, rear_end, 7, 0.08)
    side_windows(mb, S, -1, right, z0, z1, slide=2.06)
    side_windows(mb, S, 1, left, z0, z1, slide=2.06)
    for (ya, yb) in (dF, dM):                      # two-leaf glazed doors
        slab(mb, -1, W, 0.014, [(ya, 0.36), (yb, 0.36), (yb, 2.58), (ya, 2.58)], M_BLACK)
        Xg = -(W + 0.014 + 0.004)
        lw = (yb - ya) / 2
        for k in range(2):
            a, c = ya + k * lw + 0.045, ya + (k + 1) * lw - 0.045
            pane(mb, Xg, -1, [(a, 1.12), (c, 1.12), (c, 2.50), (a, 2.50)], M_GLASS)
            pane(mb, Xg, -1, [(a, 0.46), (c, 0.46), (c, 1.04), (a, 1.04)], M_GLASS)
    # small amber side markers on the skirt
    for sg, ys in ((1, (-1.2, 0.5, 3.2)), (-1, ((dF[1] + dM[0]) / 2, 3.2))):
        for y in ys:
            mb.box((sg * (W + 0.006), y, 0.62), (0.014, 0.08, 0.035), M_AMBER)

    # ---- rear: window, tail lamps, plate; roof hatches
    yr = S.yr(2.0)
    mb.panel((0, yr + 0.006, 2.05), 1.72, 0.86, "+y", M_GLASS)
    for sg in (1, -1):
        mb.box((sg * 0.90, S.yr(0.85) + 0.012, 0.88), (0.16, 0.025, 0.24), M_TAIL)
        mb.box((sg * 0.90, S.yr(0.85) + 0.012, 0.69), (0.16, 0.025, 0.11), M_AMBER)
    mb.box((0, L / 2 + 0.004, 0.50), (0.36, 0.01, 0.12), M_PLATE)
    for yy in (-1.7, 1.7):
        mb.box((0, yy, 3.0 + 0.018), (0.72, 0.72, 0.05), M_HATCH)

    # ---- writable destination card behind the top of the windscreen (sits 6 mm proud of the opaque glass)
    zb_, zt_ = 2.27, 2.49
    yb_, yt_ = S.yf(zb_) - 0.006, S.yf(zt_) - 0.006
    ds = MB()
    ds.face([(-0.65, yb_, zb_), (0.65, yb_, zb_), (0.65, yt_, zt_), (-0.65, yt_, zt_)], M_SIGN,
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    b.part("DestSign", ds)
    b.destsign = dict(size=[1.30, 0.22], center=[0.0, round((yb_ + yt_) / 2, 3), round((zb_ + zt_) / 2, 3)])

    add_wheels(b, S, (0.24, False), (0.46, True), M_RIM_BLUE, M_HUB)
    b.shape = S
    return b.done()


# ================================================================== 2/3. 33-seat coach (blue/white and white/navy)
def build_coach(name, P):
    L, W, H = 9.5, 1.2, 3.3
    yF1 = -L / 2 + 2.25                 # long front overhang: entrance door ahead of the front wheel
    yR1 = yF1 + 4.40
    arches = [(yF1, 0.44, 0.58, 0.38), (yR1, 0.44, 0.58, 0.56)]
    rings = [
        RG(0.36, W, 0.040, 0.020, 0.38, 0.16, 0.030),
        RG(0.44, W, 0.000, 0.000, 0.36, 0.15, 0.040),
        RG(0.70, W, 0.000, 0.000, 0.36, 0.15, 0.040),   # bumper top
        RG(0.74, W, 0.050, 0.030, 0.39, 0.17, 0.045),
        RG(1.06, W, 0.075, 0.030, 0.42, 0.17, 0.055),   # z_low
        RG(1.28, W, 0.095, 0.030, 0.44, 0.17, 0.060),
        RG(1.34, W, 0.105, 0.030, 0.45, 0.17, 0.062),   # windscreen surround
        RG(1.40, W, 0.115, 0.030, 0.46, 0.17, 0.065),   # windscreen bottom
        RG(1.52, W, 0.135, 0.030, 0.47, 0.17, 0.070),   # side window band bottom
        RG(2.20, W, 0.250, 0.030, 0.50, 0.17, 0.075),
        RG(2.76, W, 0.360, 0.030, 0.52, 0.17, 0.072),   # side window band top
        RG(2.84, W, 0.385, 0.030, 0.53, 0.17, 0.068),   # windscreen top
        RG(3.04, W, 0.480, 0.035, 0.56, 0.18, 0.050),   # black band over the windscreen
        RG(3.12, W - 0.02, 0.570, 0.050, 0.58, 0.20, 0.035),
        RG(3.17, W - 0.07, 0.670, 0.090, 0.58, 0.22, 0.020),
        RG(3.20, W - 0.16, 0.780, 0.150, 0.56, 0.22, 0.000),
    ]
    S = Shape(L, rings, 1.06, arches, nf=6, nr=3, fx=(-1, -2 / 3, -1 / 3, 0, 1 / 3, 2 / 3, 1))
    LIV = P["livery"]
    UVFN[LIV.name] = lambda co: ((co.y + L / 2) / L, co.z / LIVERY_H)

    def matf(z0, z1, g, c):
        zm = (z0 + z1) / 2
        if g == "cap":
            return P["roof"]
        if g in ("front", "fcorner"):
            for top, m in ((0.74, P["bumper"]), (1.34, P["front"] if g == "front" else LIV), (1.40, M_BLACK),
                           (2.84, M_GLASS), (3.04, M_BLACK)):
                if zm < top:
                    return m
            return P["roof"]
        if g == "side":
            return LIV if zm < 1.52 else (M_BLACK if zm < 2.76 else P["roof"])
        if g == "rcorner":
            for top, m in ((0.74, P["bumper"]), (1.52, LIV), (2.76, M_BLACK)):
                if zm < top:
                    return m
            return P["roof"]
        for top, m in ((0.74, P["bumper"]), (1.52, M_WHITE), (2.76, M_BLACK)):   # rear
            if zm < top:
                return m
        return P["roof"]

    b = Bus(name, L, W, H)
    mb = b.body
    build_shell(mb, S, matf)

    # ---- front: two black mesh grille bands, plain chrome badge between them, wrap-round headlamps, fog lamps
    mb_uv = lambda w, h: (w / 0.08, h / 0.08)
    front_patch(mb, S, -0.66, 0.66, 1.04, 1.20, M_MESH, ns=6, uvs=mb_uv(1.32, 0.16))
    front_patch(mb, S, -0.60, 0.60, 0.83, 0.98, M_MESH, ns=6, uvs=mb_uv(1.20, 0.15))
    zb_ = 1.01
    mb.rbox((0, S.yf(zb_) - 0.016, zb_), (0.24, 0.03, 0.05), 0.01, M_CHROME)
    for sg in (1, -1):
        s0, s1 = sorted((sg * 0.70, sg * 1.07))
        front_patch(mb, S, s0, s1, 0.84, 1.20, M_BEZEL, off=0.010, ns=5)
        p, n = S.pt(1.10, sg * 0.80, 0.012)
        mb.cyl(p, p + n * 0.012, 0.08, 14, M_HEAD)
        p, n = S.pt(0.95, sg * 0.80, 0.012)
        mb.cyl(p, p + n * 0.010, 0.06, 12, M_HEAD)
        s0, s1 = sorted((sg * 0.95, sg * 1.05))
        front_patch(mb, S, s0, s1, 0.88, 1.16, M_AMBER, off=0.016, ns=2)
        p, n = S.pt(0.52, sg * 0.76, 0.0)
        mb.cyl(p, p + n * 0.012, 0.048, 12, M_HEAD)
        p, n = S.pt(2.95, sg * 0.45, 0.004)                 # clearance lamps on the black band
        mb.box(p, (0.10, 0.02, 0.035), M_AMBER)
    mb.box((0, S.yf(0.55) - 0.006, 0.55), (0.36, 0.012, 0.12), M_PLATE)
    for x0, x1 in ((-0.80, -0.06), (0.10, 0.84)):
        z0, z1 = 1.45, 1.58
        mb.bar((x0, S.yf(z0, x0) - 0.018, z0), (x1, S.yf(z1, x1) - 0.018, z1), 0.02, 0.012, M_BLACK,
               side=(0, 0, 1))
    # ---- bug-eye mirrors on long stalks curving forward
    for sg in (1, -1):
        bug_mirror(mb, S, sg, 2.88, 2.14, 0.52, P["mirror"], P["mirror"], head=(0.23, 0.10, 0.44), out=0.24,
                   arm_r=0.03)

    # ---- tall tinted side windows; entrance door at the front right (ahead of the front wheel)
    z0, z1 = 1.55, 2.73
    rear_end = S.re(2.0) - 0.06
    door_rear = yF1 - 0.58 - 0.05
    left = [(S.ce(z0) + 0.05, S.ce(z1) + 0.05, door_rear)] + spans(door_rear + 0.08, rear_end, 7, 0.07)
    right = spans(door_rear + 0.08, rear_end, 7, 0.07)
    side_windows(mb, S, 1, left, z0, z1)
    side_windows(mb, S, -1, right, z0, z1)
    dz0, dz1 = 0.40, 2.74
    yb0, yt0 = S.ce(dz0) + 0.04, S.ce(dz1) + 0.04
    slab(mb, -1, W, 0.014, [(yb0, dz0), (door_rear, dz0), (door_rear, dz1), (yt0, dz1)], M_BLACK)
    fe = lambda z: yb0 + (yt0 - yb0) * (z - dz0) / (dz1 - dz0)
    Xg = -(W + 0.014 + 0.004)
    pane(mb, Xg, -1, [(fe(1.02) + 0.05, 1.02), (door_rear - 0.05, 1.02), (door_rear - 0.05, 2.66),
                      (fe(2.66) + 0.05, 2.66)], M_GLASS)
    pane(mb, Xg, -1, [(fe(0.48) + 0.05, 0.48), (door_rear - 0.05, 0.48), (door_rear - 0.05, 0.95),
                      (fe(0.95) + 0.05, 0.95)], P["door"])
    for sg in (1, -1):
        for y in (-1.0, 0.3, 3.1):
            mb.box((sg * (W + 0.006), y, 0.58), (0.014, 0.08, 0.035), M_AMBER)

    # ---- rear: window, tall lamp clusters, plate; roof air-conditioning pod
    yr = S.yr(2.0)
    mb.panel((0, yr + 0.006, 2.16), 1.84, 1.08, "+y", M_GLASS)
    for sg in (1, -1):
        yl = S.yr(1.0) + 0.012
        mb.box((sg * 0.92, yl, 1.14), (0.17, 0.025, 0.30), M_TAIL)
        mb.box((sg * 0.92, yl, 0.90), (0.17, 0.025, 0.14), M_AMBER)
        mb.box((sg * 0.92, yl, 0.75), (0.17, 0.025, 0.12), M_TAIL)
    mb.box((0, L / 2 + 0.004, 0.52), (0.36, 0.01, 0.12), M_PLATE)
    mb.rbox((0, 0.4, 3.22), (1.46, 2.60, 0.15), 0.05, M_ACPOD, segs=1)

    add_wheels(b, S, (0.26, False), (0.50, True), M_RIM_SILVER, M_HUB_CHROME)
    b.shape = S
    return b.done()


IM_BLUE = make_image("Tex_Coach_Livery_Blue", tex_livery("blue", 9.5))
IM_WHITE = make_image("Tex_Coach_Livery_White", tex_livery("white", 9.5))
P_BLUE = dict(livery=mat("Coach_Livery_Blue", (1, 1, 1), 0.32, image=IM_BLUE), front=M_ROYAL, roof=M_ROYAL,
              bumper=M_ROYAL, mirror=M_ROYAL, door=M_ROYAL)
P_WHITE = dict(livery=mat("Coach_Livery_White", (1, 1, 1), 0.32, image=IM_WHITE), front=M_WHITE, roof=M_WHITE,
               bumper=M_NAVY, mirror=M_NAVY, door=M_NAVY)

BUSES = [build_midibus(), build_coach("Bus_Coach33", P_BLUE), build_coach("Bus_Coach33_White", P_WHITE)]
bpy.context.view_layer.update()


# ================================================================== EXPORT
def tri_count(b):
    n = 0
    for c in b.root.children_recursive:
        if c.type == "MESH":
            c.data.calc_loop_triangles()
            n += len(c.data.loop_triangles)
    return n


def bounds(b, body_only=False):
    lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    for c in b.root.children_recursive:
        if c.type != "MESH":
            continue
        mw = b.root.matrix_world.inverted() @ c.matrix_world
        for v in c.data.vertices:
            p = mw @ v.co
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
    return lo, hi


def export_bus(b, path):
    for ob, nm in b.parts:
        ob.name = nm
    bpy.ops.object.select_all(action="DESELECT")
    b.root.select_set(True)
    for c in b.root.children_recursive:
        c.select_set(True)
    bpy.context.view_layer.objects.active = b.root
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    fsync(path)
    for ob, nm in b.parts:
        ob.name = nm + "__" + b.name


print("EXPORTING ...")
stats = {}
for b in BUSES:
    path = os.path.join(OUT_DIR, b.name + ".glb")
    export_bus(b, path)
    OUTPUTS.append(path)
    lo, hi = bounds(b)
    S = b.shape
    body_len = S.L
    st = {"triangles": tri_count(b),
          "body_length_width_height": [round(S.L, 2), round(2 * S.w(1.5), 2), round(hi.z, 2)],
          "overall_bounds_xyz": [round(hi[i] - lo[i], 2) for i in range(3)],
          "bounds_min": [round(v, 3) for v in lo], "bounds_max": [round(v, 3) for v in hi],
          "objects": [b.body_ob.name] + [nm for ob, nm in b.parts],
          "wheels_blender": b.wheels,
          "materials": sorted({m.name for c in b.root.children_recursive if c.type == "MESH" for m in c.data.materials})}
    if hasattr(b, "destsign"):
        st["destsign_blender"] = b.destsign
    stats[b.name] = st
    if st["triangles"] > 6000:
        print("BUDGET_EXCEEDED", b.name, st["triangles"])


# ================================================================== RENDER SETUP
def ph_mat(name, tid, tile, rgb=(0.5, 0.5, 0.5), rough=0.85):
    p = os.path.join(PH, tid, tid + "_diff_2k.jpg")
    img = bpy.data.images.load(p, check_existing=True) if os.path.exists(p) else None
    return mat(name, rgb if img is None else (1, 1, 1), rough, image=img, tile=tile)


world = bpy.data.worlds.new("CairoAfternoon")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
bg.inputs["Color"].default_value = (0.50, 0.66, 0.88, 1)
bg.inputs["Strength"].default_value = 0.9
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 4.2
sun.data.color = (1.0, 0.92, 0.80)
sun.data.angle = math.radians(2)
sun.rotation_euler = (math.radians(50), 0, math.radians(-32))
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
    scene.cycles.samples = samples
    scene.render.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
        fsync(path)
        print("RENDERED", path)
        return True
    except Exception as e:
        print("RENDER_FAILED", path, e)
        return False


M_ASPH = ph_mat("Preview_Asphalt", "asphalt_02", 5.0, (0.08, 0.08, 0.09))
M_LINE = mat("Preview_LaneLine", lin("#e9e6dc"), 0.6)
env = MB()
env.face([(-300, -300, 0.0), (300, -300, 0.0), (300, 300, 0.0), (-300, 300, 0.0)], M_ASPH, out=(0, 0, 1))
for x in (-10.6, -2.1, 6.4):
    for y in range(-60, 60, 9):
        env.face([(x - 0.07, y, 0.003), (x + 0.07, y, 0.003), (x + 0.07, y + 4.5, 0.003), (x - 0.07, y + 4.5, 0.003)],
                 M_LINE, out=(0, 0, 1))
env_ob = env.finish("Preview_Ground")

# echelon so nothing overlaps in the 3/4 front view (camera looks along +X+Y, buses face -Y)
SPOTS = {"Bus_CairoMidibus": (-6.8, 5.1), "Bus_Coach33": (0.0, 0.0), "Bus_Coach33_White": (6.8, -5.1)}
for b in BUSES:
    b.root.location = (*SPOTS[b.name], 0.0)
bpy.context.view_layer.update()

if not NORENDER:
    aim((-17.0, -22.0, 5.0), (0.6, 0.4, 1.45), 35)
    if render(PREVIEW, 2400, 1000, 32):
        OUTPUTS.append(PREVIEW)

# ------------------------------------------------------------------ optional per-bus inspection renders
if CHECK and not NORENDER:
    os.makedirs(CHECK, exist_ok=True)

    def solo(b):
        for o in BUSES:
            hide = o is not b
            o.root.hide_render = hide
            for c in o.root.children_recursive:
                c.hide_render = hide

    VIEWS = {"front34": ((-0.55, -1.0, 0.30), 4.0, 35), "side": ((-1.0, 0.0, 0.08), 4.6, 35),
             "rear34": ((0.75, 1.0, 0.35), 4.0, 35), "front": ((0.0, -1.0, 0.12), 3.6, 35),
             "left34": ((0.85, -0.9, 0.30), 4.0, 35)}

    def check_views(suffix, views):
        for b in BUSES:
            solo(b)
            lo, hi = bounds(b)
            c = b.root.location + (lo + hi) / 2
            r = (hi - lo).length / 2
            for k in views:
                d, dist, lens = VIEWS[k]
                d = Vector(d).normalized()
                aim(c + d * r * dist * 35 / lens * 0.62, c, lens)
                render(os.path.join(CHECK, "%s_%s%s.png" % (b.name, k, suffix)), 1000, 620, 16)
        for o in BUSES:
            o.root.hide_render = False
            for c in o.root.children_recursive:
                c.hide_render = False

    check_views("", ("front34", "side", "rear34", "front", "left34"))
    # backface check: single-sided faces seen from behind glow red
    for m in list(bpy.data.materials):
        nt = m.node_tree
        if nt is None:
            continue
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out is None or not out.inputs["Surface"].links:
            continue
        src = out.inputs["Surface"].links[0].from_socket
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        lp = nt.nodes.new("ShaderNodeLightPath")
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(geo.outputs["Backfacing"], mul.inputs[0])
        nt.links.new(lp.outputs["Is Camera Ray"], mul.inputs[1])
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (1, 0, 0, 1)
        em.inputs["Strength"].default_value = 2.0
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(mul.outputs[0], mix.inputs[0])
        nt.links.new(src, mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    check_views("_bf", ("front34", "rear34"))

# ------------------------------------------------------------------ verify outputs
MAGIC = {".glb": [b"glTF"], ".png": [b"\x89PNG"]}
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
            info["images"] = len(gj.get("images", []))
            info["materials"] = len(gj.get("materials", []))
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
