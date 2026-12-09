"""Build ROADSIDE KIT 2 for Heroes of Egypt (real Cairo highways + Cairo-Ismailia Desert Road).

Modelled from the user's phone photos in Reference/Roads_IsmailiaRoad:
  highway_barrier_billboards_towers.jpg   tall precast wall blocks, rubble verge, lattice + palm towers, totem, V board
  lattice_and_palm_cell_towers.jpg        guyed lattice mast, palm-trunk monopole, dark smooth "palm" monopole
  office_glass_rooftop_letters_billboard.jpg  V billboard (white box frames) on a mashrabiya-clad column

Run headless (re-runnable, overwrites ONLY its own outputs):
  blender --background --factory-startup --python blender_build_roadside_kit2.py -- [project_root] [--norender]
          [--check=<dir>] [--checkonly=Item1,Item2]

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/Roadside/<Item>.glb          ConcreteBarrier_Tall, LatticeCellTower,
                                                                 Monopole_PalmTower_Dark, Billboard_Mashrabiya,
                                                                 Billboard_Totem, Rubble_Patch
  HeroesOfEgypt/Assets/_Project/Art/Roadside/roadside_kit2.json  sizes + writable panels (same schema as kit 1)
  Blender/preview_roadside_kit2.png                              Cycles CPU preview of every item
  (--check=<dir>: extra per-item inspection renders into <dir>)
Kit 1 (roadside_kit.json, its .glb files, Tools/blender_build_roadside_kit.py) is never read for writing; the script
refuses to run if one of its item names would overwrite a kit-1 file.

Conventions (identical to kit 1, helpers copied from Tools/blender_build_roadside_kit.py):
  The FRONT (the face drivers read) faces Blender -Y (= Unity +Z after glTFast). Origin = base centre on the ground.
  Real metres. Hierarchy in each .glb:  <Item> (empty) -> <Item>_Body (all fixed geometry, several materials)
                                                       -> writable panels as separate objects with UVs 0..1 (AdFront ...)
  Materials: Principled BSDF only (base colour / metallic / roughness / emission / alpha + packed numpy PNG textures,
  the barrier concrete also has a normal map -> tangents exported). Lattice bracing, palm fronds and mashrabiya
  cladding are alpha-MASK cards (double sided). No text and no real logos anywhere in the textures.
"""
import bpy, bmesh, math, os, sys, json, struct, random, time
import numpy as np
from mathutils import Vector, Matrix

T_START = time.time()
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
CHECK = next((a.split("=", 1)[1] for a in argv if a.startswith("--check=")), None)
CHECK_ONLY = next((a.split("=", 1)[1].split(",") for a in argv if a.startswith("--checkonly=")), None)
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Roadside")
OUT_JSON = os.path.join(OUT_DIR, "roadside_kit2.json")
KIT1_JSON = os.path.join(OUT_DIR, "roadside_kit.json")
PREVIEW = os.path.join(ROOT, "Blender", "preview_roadside_kit2.png")
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")
ITEM_NAMES = ["ConcreteBarrier_Tall", "LatticeCellTower", "Monopole_PalmTower_Dark", "Billboard_Mashrabiya",
              "Billboard_Totem", "Rubble_Patch"]
os.makedirs(OUT_DIR, exist_ok=True)

# never overwrite anything that belongs to kit 1
_kit1 = {"roadside_kit.json"}
if os.path.exists(KIT1_JSON):
    with open(KIT1_JSON, encoding="utf-8") as _fh:
        _kit1 |= {e["file"] for e in json.load(_fh).get("items", [])}
for _n in ITEM_NAMES:
    if _n + ".glb" in _kit1:
        raise SystemExit("NAME CLASH WITH KIT 1: " + _n)
if os.path.basename(OUT_JSON) in _kit1:
    raise SystemExit("JSON NAME CLASH WITH KIT 1")

random.seed(2026)
RNG = np.random.default_rng(2026)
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


# ------------------------------------------------------------------ colour helpers (from kit 1)
def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def col(c):
    return hexc(c) if isinstance(c, str) else np.asarray(c, np.float32)


def lin(h):
    c = hexc(h)
    return tuple(float(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c)


def srgb_list(h):
    return [round(float(x), 3) for x in hexc(h)]


# ------------------------------------------------------------------ texture helpers (from kit 1)
def vnoise(H, W, c, rng=RNG):
    """tileable smooth value noise in [0,1], c x c lattice cells"""
    g = rng.random((c, c))
    y = np.arange(H) * c / H
    x = np.arange(W) * c / W
    y0 = np.floor(y).astype(int)
    x0 = np.floor(x).astype(int)
    fy = (y - y0)[:, None]
    fx = (x - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy)
    fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % c
    x1 = (x0 + 1) % c
    a, b = g[y0][:, x0], g[y0][:, x1]
    cc, d = g[y1][:, x0], g[y1][:, x1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + cc * (1 - fx) * fy + d * fx * fy


def fbm(H, W, cs=(4, 8, 16, 32), amps=(0.45, 0.25, 0.18, 0.12), rng=RNG):
    n = sum(a * vnoise(H, W, c, rng) for c, a in zip(cs, amps))
    return n / sum(amps)


def noise1d(n, cells, rng=RNG):
    g = rng.random(cells + 1)
    g[-1] = g[0]
    x = (np.arange(n) + 0.5) / n * cells
    i = np.floor(x).astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    return g[i] * (1 - f) + g[i + 1] * f


def grime(img, amt=0.08, c=8):
    H, W = img.shape[:2]
    n = vnoise(H, W, c) * 0.6 + vnoise(H, W, c * 4) * 0.4
    return img * (1 - amt + amt * 1.4 * n)[..., None]


def height_to_normal(h, k):
    """height field (row 0 = top of image) -> tangent-space normal map (0..1). k = slope scale (1 / pixel size)."""
    dxh = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dyh = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    nx, ny, nz = -dxh * k, dyh * k, np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / ln, ny / ln, nz / ln], -1) * 0.5 + 0.5


def make_image(name, img, alpha=None, noncolor=False):
    """numpy sRGB image (+ optional alpha) -> packed Blender PNG image (embedded into the .glb on export)"""
    H, W = img.shape[:2]
    im = bpy.data.images.new(name, W, H, alpha=alpha is not None, is_data=noncolor)
    if noncolor:   # must be set BEFORE writing pixels (changing it later regenerates a blank buffer)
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


def _rr_mask(X, Y, x0, y0, x1, y1, r):
    r = max(1e-6, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    dx = np.maximum(np.maximum(x0 + r - X, X - (x1 - r)), 0)
    dy = np.maximum(np.maximum(y0 + r - Y, Y - (y1 - r)), 0)
    return (dx * dx + dy * dy <= r * r) & (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)


class Canvas:
    """Metric drawing surface: x to the right, y DOWN, in metres from the top-left corner of the texture.
    Non-square pixels are fine (shapes are defined in metres). ss = supersampling factor."""

    def __init__(self, W, H, w_m, h_m, bg="#000000", ss=2, alpha=False):
        self.ss = ss
        self.Wp, self.Hp = W * ss, H * ss
        self.sx, self.sy = self.Wp / w_m, self.Hp / h_m
        self.w, self.h = w_m, h_m
        self.img = np.empty((self.Hp, self.Wp, 3), np.float32)
        self.img[:] = col(bg)
        self.a = np.zeros((self.Hp, self.Wp), np.float32) if alpha else None

    def win(self, x0, y0, x1, y1):
        i0 = max(0, int(math.floor(y0 * self.sy)) - 1)
        i1 = min(self.Hp, int(math.ceil(y1 * self.sy)) + 1)
        j0 = max(0, int(math.floor(x0 * self.sx)) - 1)
        j1 = min(self.Wp, int(math.ceil(x1 * self.sx)) + 1)
        if i1 <= i0 or j1 <= j0:
            return None
        Y = ((np.arange(i0, i1) + 0.5) / self.sy).astype(np.float32)[:, None]
        X = ((np.arange(j0, j1) + 0.5) / self.sx).astype(np.float32)[None, :]
        return (slice(i0, i1), slice(j0, j1)), X, Y

    def put(self, sl, mask, c):
        if mask is None or not mask.any():
            return
        sub = self.img[sl]
        sub[mask] = col(c)
        if self.a is not None:
            sa = self.a[sl]
            sa[mask] = 1.0

    def poly(self, pts, c):
        w = self.win(min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        if not w:
            return
        sl, X, Y = w
        X, Y = np.broadcast_arrays(X, Y)
        ins = np.zeros(X.shape, bool)
        n = len(pts)
        for i in range(n):
            (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
            if abs(y2 - y1) < 1e-12:
                continue
            cond = (y1 > Y) != (y2 > Y)
            xi = x1 + (Y - y1) * (x2 - x1) / (y2 - y1)
            ins ^= cond & (X < xi)
        self.put(sl, ins, c)

    def ellipse(self, cx, cy, rx, ry, c):
        w = self.win(cx - rx, cy - ry, cx + rx, cy + ry)
        if w:
            sl, X, Y = w
            self.put(sl, ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2 <= 1.0, c)

    def disk(self, cx, cy, r, c):
        self.ellipse(cx, cy, r, r, c)

    def rrect(self, x0, y0, x1, y1, r, c):
        w = self.win(x0, y0, x1, y1)
        if w:
            sl, X, Y = w
            self.put(sl, _rr_mask(X, Y, x0, y0, x1, y1, r), c)

    def rect(self, x0, y0, x1, y1, c):
        self.rrect(x0, y0, x1, y1, 1e-6, c)

    def stroke(self, pts, r, c, closed=False):
        P = list(pts) + ([pts[0]] if closed else [])
        w = self.win(min(p[0] for p in P) - r, min(p[1] for p in P) - r, max(p[0] for p in P) + r,
                     max(p[1] for p in P) + r)
        if not w:
            return
        sl, X, Y = w
        X, Y = np.broadcast_arrays(X, Y)
        d2 = np.full(X.shape, 1e9, np.float32)
        for (ax, ay), (bx, by) in zip(P, P[1:]):
            vx, vy = bx - ax, by - ay
            L2 = vx * vx + vy * vy
            if L2 < 1e-12:
                t = np.zeros_like(X)
            else:
                t = np.clip(((X - ax) * vx + (Y - ay) * vy) / L2, 0, 1)
            dx, dy = X - (ax + t * vx), Y - (ay + t * vy)
            d2 = np.minimum(d2, dx * dx + dy * dy)
        self.put(sl, d2 <= r * r, c)

    def vgrad(self, c0, c1, y0=0.0, y1=None):
        y1 = self.h if y1 is None else y1
        Y = (np.arange(self.Hp) + 0.5) / self.sy
        t = np.clip((Y - y0) / max(1e-6, y1 - y0), 0, 1)[:, None, None]
        self.img[:] = col(c0) * (1 - t) + col(c1) * t

    def out(self):
        ss = self.ss
        H, W = self.Hp // ss, self.Wp // ss
        img = self.img.reshape(H, ss, W, ss, 3).mean(axis=(1, 3))
        a = None if self.a is None else self.a.reshape(H, ss, W, ss).mean(axis=(1, 3))
        return img, a


def spline(ctrl, sub):
    """Catmull-Rom through control points, 'sub' samples per span (works for 2D tuples and 3D Vectors)."""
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


# --- generic surfaces (from kit 1)
def tex_concrete(base="#b2aa98", res=256, seed=11):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    n = fbm(res, res, (4, 8, 16, 64), (0.4, 0.3, 0.2, 0.1), rng)
    img *= (0.86 + 0.28 * n)[..., None]
    sp = rng.random((res, res))
    img[sp > 0.985] *= 0.72
    img[sp < 0.012] *= 1.12
    st = vnoise(res, res, 6, rng)
    img *= (1 - 0.14 * np.clip((st - 0.6) * 4, 0, 1))[..., None]
    return img


def tex_paint(base, res=256, chip=0.10, under="#9a9488", seed=12):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= (0.9 + 0.16 * fbm(res, res, (4, 16, 32), (0.5, 0.3, 0.2), rng))[..., None]
    n = fbm(res, res, (8, 32, 64), (0.4, 0.35, 0.25), rng)
    chips = n > np.quantile(n, 1 - chip)
    img[chips] = hexc(under) * (0.85 + 0.2 * rng.random((int(chips.sum()), 1)))
    dirt = vnoise(res, res, 4, rng)
    img *= (1 - 0.18 * np.clip(dirt - 0.45, 0, 1))[..., None]
    return img


def tex_galv(res=128, seed=13):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc("#a9aeb1")
    img *= (0.92 + 0.13 * fbm(res, res, (4, 8, 32), (0.4, 0.35, 0.25), rng))[..., None]
    sp = vnoise(res, res, 16, rng)
    img *= (1 - 0.07 * np.clip((sp - 0.6) * 3, 0, 1))[..., None]
    return img


def tex_sheet_panels(base="#8e9498", res=256, tile=2.0, seam=1.0, seed=17):
    """painted steel cladding (billboard backs): vertical sheet seams every 'seam' m + faint rain streaks"""
    rng = np.random.default_rng(seed)
    xx = (np.arange(res) + 0.5) / res * tile
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= (0.94 + 0.08 * fbm(res, res, (4, 16, 32), (0.5, 0.3, 0.2), rng))[..., None]
    streak = np.repeat(rng.uniform(0.95, 1.04, (1, res // 4)), 4, axis=1)
    img *= streak[..., None]
    seams = (xx % seam) < 0.014
    img[:, seams] *= 0.72
    rib = np.abs(((xx + seam / 2) % seam) - 0.0) < 0.01
    img[:, rib] *= 1.08
    return img


# ================================================================== NEW TEXTURES (kit 2)
# --- tall precast barrier: one 2.5 x 2.5 m texture. v 0..0.62 = cast faces (z -0.05..1.5 m),
#     v 0.64..0.98 = broken / chipped concrete (top + chips), unwrapped by arc length across the top.
BAR_TEX_M = 2.5
BAR_FACE_V = 0.62
BAR_TOP_V0 = 0.645


def _pit(img, hgt, cx, cy, r, depth, dark=0.38):
    H, W = hgt.shape
    i0, i1 = max(0, int(cy - r * 1.5) - 1), min(H, int(cy + r * 1.5) + 2)
    j0, j1 = max(0, int(cx - r * 1.5) - 1), min(W, int(cx + r * 1.5) + 2)
    if i1 <= i0 or j1 <= j0:
        return
    Y = (np.arange(i0, i1) + 0.5)[:, None]
    X = (np.arange(j0, j1) + 0.5)[None, :]
    d = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2) / r
    ins = d < 1.0
    rim = (d >= 1.0) & (d < 1.4)
    sub = img[i0:i1, j0:j1]
    sh = hgt[i0:i1, j0:j1]
    f = dark + (1 - dark) * 0.7 * d ** 2
    sub[ins] *= f[ins][:, None]
    sub[rim] *= 1.05
    sh[ins] -= (depth * (1 - d * d))[ins]


def _blob(img, hgt, cx, cy, rx, ry, c, dh, rng):
    """irregular spall: rough broken concrete (aggregate speckle), slightly recessed, ragged outline"""
    H, W = hgt.shape
    i0, i1 = max(0, int(cy - ry * 1.6)), min(H, int(cy + ry * 1.6) + 1)
    j0, j1 = max(0, int(cx - rx * 1.6)), min(W, int(cx + rx * 1.6) + 1)
    if i1 - i0 < 4 or j1 - j0 < 4:
        return
    Y = (np.arange(i0, i1) + 0.5)[:, None]
    X = (np.arange(j0, j1) + 0.5)[None, :]
    e = ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2
    n = vnoise(i1 - i0, j1 - j0, 6, rng) * 0.9 + vnoise(i1 - i0, j1 - j0, 16, rng) * 0.5
    m = e < 0.2 + n
    k = int(m.sum())
    if not k:
        return
    sub = img[i0:i1, j0:j1]
    sp = rng.random((k, 1))
    cc = np.where(sp < 0.25, hexc("#5f5a52"), np.where(sp > 0.8, hexc("#c4baa6"), hexc(c)))
    sub[m] = sub[m] * 0.3 + cc * 0.7 * (0.85 + 0.3 * rng.random((k, 1)))
    hgt[i0:i1, j0:j1][m] -= dh * (0.6 + 0.8 * rng.random(k))


def tex_barrier(res=1024, seed=31):
    rng = np.random.default_rng(seed)
    H = W = res
    px = BAR_TEX_M / res
    v = (1.0 - (np.arange(H) + 0.5) / H)[:, None] * np.ones((1, W), np.float32)
    z = v * BAR_TEX_M - 0.05
    face = (v < BAR_FACE_V + 0.01).astype(np.float32)
    img = np.ones((H, W, 3), np.float32) * hexc("#9b968b")
    n = fbm(H, W, (3, 6, 12, 32), (0.35, 0.3, 0.2, 0.15), rng)
    img *= (0.84 + 0.3 * n)[..., None]
    mott = fbm(H, W, (16, 48, 96), (0.4, 0.35, 0.25), rng)
    img *= (0.93 + 0.12 * mott)[..., None]
    warm = np.clip((vnoise(H, W, 5, rng) - 0.35) * 1.6, 0, 1)
    img = img * (1 - 0.3 * warm[..., None]) + hexc("#b1a58d") * (0.3 * warm[..., None])
    img *= (0.95 + 0.1 * rng.random((H, W)))[..., None]
    # faint horizontal casting lift line + trowel marks
    img *= (1 - 0.05 * np.exp(-((z - 0.78) / 0.01) ** 2) * face)[..., None]
    hgt = 0.0005 * fbm(H, W, (8, 32, 64), (0.4, 0.35, 0.25), rng)
    # rain streaks running down from the top edge
    s = 0.6 * noise1d(W, 90, rng) + 0.4 * noise1d(W, 23, rng)
    streak = np.clip((s - 0.48) * 3.0, 0, 1)[None, :]
    fall = np.exp(-np.clip(1.5 - z, 0, None) / 0.5) * face
    img *= (1 - 0.24 * streak * fall)[..., None]
    # damp / oil stains, and the dark splash band at the foot
    st = vnoise(H, W, 7, rng)
    img *= (1 - 0.09 * np.clip((st - 0.62) * 4, 0, 1) * face)[..., None]
    dirt = np.clip((0.34 - z) / 0.34, 0, 1) ** 1.4 * (0.55 + 0.45 * vnoise(H, W, 24, rng)) * face
    img = img * (1 - 0.5 * dirt[..., None]) + hexc("#6c5d48") * (0.5 * dirt[..., None])
    # broken top / chip region: lighter, coarse aggregate, dusty
    top = v >= BAR_FACE_V + 0.01
    tn = fbm(H, W, (8, 16, 48, 96), (0.3, 0.3, 0.2, 0.2), rng)
    topc = hexc("#aca28d")[None, None, :] * (0.8 + 0.32 * tn)[..., None]
    img[top] = topc[top]
    hgt[top] += 0.003 * tn[top]
    rows_top = int((1 - BAR_FACE_V - 0.01) * H)
    for _ in range(1400):
        cx, cy = rng.uniform(0, W), rng.uniform(0, rows_top)
        r = rng.uniform(1.2, 4.5)
        cc = hexc(["#8d877c", "#bab09b", "#a39274", "#6f6a62", "#c3b9a5"][int(rng.integers(5))])
        i0, i1 = max(0, int(cy - r) - 1), min(rows_top, int(cy + r) + 2)
        j0, j1 = max(0, int(cx - r) - 1), min(W, int(cx + r) + 2)
        if i1 <= i0 or j1 <= j0:
            continue
        Y = (np.arange(i0, i1) + 0.5)[:, None]
        X = (np.arange(j0, j1) + 0.5)[None, :]
        m = ((X - cx) ** 2 + (Y - cy) ** 2 * 1.4) < r * r
        img[i0:i1, j0:j1][m] = cc * rng.uniform(0.85, 1.1)
        hgt[i0:i1, j0:j1][m] += 0.0015
    # bug holes (pits), denser towards the top of the cast face
    # spalls (rough broken patches) mostly near the foot, a couple higher up
    for zz in (0.05, 0.12, 0.2, 0.08, 0.95, 1.38):
        _blob(img, hgt, rng.uniform(0, W), (1 - (zz + 0.05) / BAR_TEX_M) * H, rng.uniform(0.05, 0.14) / px,
              rng.uniform(0.03, 0.07) / px, "#8f877a", 0.004, rng)
    for k in range(2300):
        big = k >= 2150
        r_m = rng.uniform(0.0035, 0.0085) if big else rng.uniform(0.0013, 0.0035)
        while True:
            zz = rng.uniform(-0.05, 1.5)
            if rng.random() < 0.25 + 0.75 * ((zz + 0.05) / 1.55) ** 1.5:
                break
        cy = (1 - (zz + 0.05) / BAR_TEX_M) * H
        cx = rng.uniform(0, W)
        _pit(img, hgt, cx, cy, max(r_m / px, 0.7), r_m * 0.8, dark=0.42 if big else 0.55)
    # form-tie / lifting holes (two rows, like the photos)
    for xx, zz in ((0.66, 0.46), (1.84, 0.44), (0.62, 1.13), (1.88, 1.15)):
        _pit(img, hgt, xx / px, (1 - (zz + 0.05) / BAR_TEX_M) * H, 0.014 / px, 0.02, dark=0.2)
    nrm = height_to_normal(hgt, 0.55 / px)
    return np.clip(img, 0, 1), nrm


# --- lattice tower bracing card (u across one tower face between the legs, v = one panel/section)
def tex_lattice(seed=41):
    cv = Canvas(256, 512, 1.0, 1.0, "#57534d", ss=2, alpha=True)
    c1, c2 = "#524e49", "#46433e"
    cv.stroke([(0, 0), (1, 1)], 0.024, c1)
    cv.stroke([(1, 0), (0, 1)], 0.024, c2)
    cv.stroke([(0, 0.5), (1, 0.5)], 0.012, c2)
    for y in (0.25, 0.75):
        cv.stroke([(0, y), (0.27, y)], 0.009, c1)
        cv.stroke([(0.73, y), (1, y)], 0.009, c1)
        cv.stroke([(0.25, y), (0.5, 0.5)], 0.007, c2)
        cv.stroke([(0.75, y), (0.5, 0.5)], 0.007, c2)
    cv.disk(0.5, 0.5, 0.04, c2)
    img, a = cv.out()
    img = grime(img, 0.2, 6)
    img[a < 0.5] = img[a > 0.5].mean(axis=0)
    return img, a


# --- stiff artificial palm frond (u along the frond base -> tip, v = rachis (bottom) -> leaflet tips (top))
def tex_frond_art(W=1024, H=128, n=46, seed=9):
    """bold stiff leaflets (moulded plastic/steel palm): fewer, wider, spiky, pointing to the tip"""
    rng = np.random.default_rng(seed)
    cv = Canvas(W, H, 1.0, 1.0, "#30473a", ss=2, alpha=True)
    for i in range(n):
        u0 = (i + rng.uniform(-0.1, 0.1)) / n
        L = rng.uniform(0.9, 1.0) * (0.75 + 0.25 * min(1.0, 2.2 * (1 - u0)))   # shorter towards the tip
        du = 0.085 * L
        t0 = 0.0085
        c = hexc("#22362a") * (1 - rng.random()) + hexc("#4d6652") * rng.random()
        um, vm = u0 + du * 0.45, 1 - L * 0.42
        cv.poly([(u0 - t0, 1.0), (um - t0 * 0.9, vm), (u0 + du, 1 - L), (um + t0 * 0.9, vm), (u0 + t0, 1.0)], c)
        cv.stroke([(u0, 1.0), (u0 + du * 0.95, 1 - L * 0.95)], 0.0016, "#61795f")     # midrib highlight
    cv.rect(0, 0.94, 1.0, 1.0, "#4f5f4a")
    rows = (np.arange(cv.Hp) + 0.5) / cv.Hp
    cv.img *= (0.8 + 0.28 * (1 - rows))[:, None, None]
    img, a = cv.out()
    img[a < 0.5] = img[a > 0.5].mean(axis=0)
    return img, a


# --- laser-cut mashrabiya cladding panel (8-point stars + diamonds), solid border; alpha = metal
MASH_W = 0.9


def tex_mashrabiya(w, h, b=0.045, nx=4, seed=51):
    W, H = 288, int(round(288 * h / w / 8)) * 8
    holes = Canvas(W, H, w, h, "#000000", ss=2, alpha=True)
    tw = (w - 2 * b) / nx
    ny = max(1, int(round((h - 2 * b) / tw)))
    th = (h - 2 * b) / ny
    for i in range(nx):
        for j in range(ny):
            cx, cy = b + (i + 0.5) * tw, b + (j + 0.5) * th
            R = 0.42 * min(tw, th)
            pts = []
            for k in range(16):
                rr = R if k % 2 == 0 else R * 0.7654
                a = k * math.pi / 8
                pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
            holes.poly(pts, "#ffffff")
    dd = 0.16 * tw
    for i in range(nx + 1):
        for j in range(ny + 1):
            cx, cy = b + i * tw, b + j * th
            holes.poly([(cx - dd, cy), (cx, cy - dd), (cx + dd, cy), (cx, cy + dd)], "#ffffff")
    _, ha = holes.out()
    Y = ((np.arange(H) + 0.5) / H * h)[:, None]
    X = ((np.arange(W) + 0.5) / W * w)[None, :]
    border = (X < b) | (X > w - b) | (Y < b) | (Y > h - b)
    alpha = np.where(border, 1.0, 1.0 - ha)
    rng = np.random.default_rng(seed)
    img = np.ones((H, W, 3), np.float32) * hexc("#bdb6a7")
    img *= (0.9 + 0.14 * fbm(H, W, (4, 8, 32), (0.4, 0.35, 0.25), rng))[..., None]
    blur = ha.copy()
    for _ in range(3):
        blur = (blur + np.roll(blur, 1, 0) + np.roll(blur, -1, 0) + np.roll(blur, 1, 1) + np.roll(blur, -1, 1)) / 5
    img *= (1 - 0.35 * blur)[..., None]
    edge = (np.abs(X - b) < 0.006) | (np.abs(X - (w - b)) < 0.006) | (np.abs(Y - b) < 0.006) | \
           (np.abs(Y - (h - b)) < 0.006)
    img[np.broadcast_to(edge, (H, W))] *= 0.75
    img = grime(img, 0.1, 4)
    return img, alpha


# --- dark charcoal monopole steel
def tex_pole_dark(res=256, seed=61):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc("#3e3f41")
    img *= (0.9 + 0.18 * fbm(res, res, (4, 8, 32), (0.4, 0.35, 0.25), rng))[..., None]
    streak = 0.6 * noise1d(res, 48, rng) + 0.4 * noise1d(res, 12, rng)
    img *= (0.93 + 0.12 * streak)[None, :, None]
    sp = rng.random((res, res))
    img[sp > 0.994] = hexc("#5c4636")
    return img


# --- default ads (generic, bold colour blocks, no text, no logos)
def tex_ad_square(kind):
    cv = Canvas(768, 768, 6.0, 6.0, "#ffffff", ss=2)
    R = random.Random(5 if kind == "E" else 6)
    if kind == "E":     # ride-hailing app style (blue sky, lime band, white car, phone with a route)
        cv.vgrad("#1b2766", "#6d8fd6", 0.0, 4.2)
        x = 0.0
        while x < 6.0:
            w = R.uniform(0.3, 0.7)
            cv.rect(x, R.uniform(2.9, 3.7), x + w, 4.4, "#5873b6")
            x += w + 0.06
        cv.poly([(0, 4.35), (6, 3.55), (6, 6), (0, 6)], "#b9d53c")
        cv.poly([(0, 4.35), (6, 3.55), (6, 3.72), (0, 4.52)], "#ffffff")
        for k in range(6):
            x0 = 0.2 + k * 1.0
            cv.poly([(x0, 6.0), (x0 + 0.45, 4.9 + 0.1 * (k % 2)), (x0 + 0.9, 6.0)], "#97b52a")
        car = [(0.35, 5.15), (0.35, 4.55), (0.6, 4.35), (1.2, 4.25), (1.75, 3.7), (2.75, 3.65), (3.2, 4.15),
               (3.5, 4.3), (3.55, 5.15)]
        cv.poly(car, "#f4f5f2")
        cv.poly([(1.35, 4.25), (1.85, 3.82), (2.25, 3.8), (2.25, 4.25)], "#2b3653")
        cv.poly([(2.35, 3.8), (2.7, 3.8), (3.05, 4.2), (2.35, 4.25)], "#2b3653")
        cv.rect(0.35, 4.72, 3.55, 4.78, "#c9cdc6")
        for wx in (1.0, 2.9):
            cv.disk(wx, 5.15, 0.36, "#1a1a1a")
            cv.disk(wx, 5.15, 0.17, "#9ea3a6")
        cv.rrect(3.95, 1.2, 5.55, 5.25, 0.18, "#15181d")
        cv.rrect(4.05, 1.35, 5.45, 5.1, 0.12, "#e9ede7")
        for k in range(6):
            cv.stroke([(4.07, 1.6 + k * 0.6), (5.43, 1.95 + k * 0.52)], 0.025, "#cfd5cc")
        cv.stroke([(4.4, 1.4), (4.65, 5.05)], 0.025, "#cfd5cc")
        cv.stroke([(5.2, 1.4), (4.95, 5.05)], 0.025, "#cfd5cc")
        cv.stroke([(4.35, 4.25), (4.6, 3.6), (5.0, 3.25), (5.1, 2.35)], 0.05, "#86bd23")
        cv.disk(5.1, 2.18, 0.16, "#86bd23")
        cv.disk(5.1, 2.18, 0.07, "#ffffff")
        cv.rrect(4.15, 4.35, 5.35, 4.95, 0.08, "#ffffff")
        cv.rrect(4.25, 4.5, 4.95, 4.62, 0.04, "#86bd23")
        cv.rrect(0.4, 0.45, 3.5, 0.95, 0.08, "#ffffff")
        cv.rrect(0.4, 1.15, 2.8, 1.55, 0.08, "#ffffff")
        cv.rrect(0.4, 1.8, 1.8, 2.05, 0.06, "#b9d53c")
    else:               # "F": breakfast cereal style (warm kitchen, two product boxes, bowl, fruit)
        cv.vgrad("#f7ecdd", "#e6cba6")
        cv.rect(3.6, 0.0, 6.0, 3.0, "#fbf5ec")
        cv.rect(4.75, 0, 4.82, 3.0, "#e9dcc8")
        cv.rect(3.6, 1.45, 6.0, 1.52, "#e9dcc8")
        cv.rect(0, 4.55, 6, 6, "#c58c55")
        cv.rect(0, 4.55, 6, 4.68, "#dcaa73")
        for k in range(7):
            cv.stroke([(0, 4.85 + 0.17 * k), (6, 4.8 + 0.18 * k)], 0.008, "#ad7641")

        def box(x0, y0, x1, y1, front, side, topc):
            cv.poly([(x1, y0), (x1 + 0.35, y0 - 0.2), (x1 + 0.35, y1 - 0.15), (x1, y1)], side)
            cv.poly([(x0, y0), (x0 + 0.35, y0 - 0.2), (x1 + 0.35, y0 - 0.2), (x1, y0)], topc)
            cv.rect(x0, y0, x1, y1, front)
            cv.ellipse((x0 + x1) / 2, y0 + 0.45, 0.45, 0.22, "#25327c")
            cv.rect(x0 + 0.1, y0 + 0.85, x1 - 0.1, y0 + 1.02, "#ffffff")
            cv.ellipse((x0 + x1) / 2, y1 - 0.9, 0.48, 0.32, "#ffffff")
            cv.ellipse((x0 + x1) / 2, y1 - 1.02, 0.4, 0.12, "#f1e2bf")
            cv.disk(x0 + 0.3, y1 - 0.5, 0.12, "#f08a24")
        box(1.3, 1.9, 2.6, 4.75, "#8dc63f", "#6c9c2c", "#b4dc79")
        box(2.75, 1.55, 4.15, 4.75, "#9fd04e", "#78a835", "#c2e48f")
        cv.rrect(4.45, 2.1, 5.8, 3.7, 0.25, "#8dc63f")
        cv.poly([(4.6, 3.55), (4.4, 4.0), (4.95, 3.65)], "#8dc63f")
        for k in range(3):
            cv.rrect(4.65, 2.35 + 0.4 * k, 5.6 - 0.25 * k, 2.52 + 0.4 * k, 0.05, "#ffffff")
        cv.disk(0.7, 4.32, 0.28, "#f08a24")
        cv.disk(0.95, 4.42, 0.2, "#e94f37")
        cv.disk(5.0, 4.38, 0.22, "#ffc93c")
        cv.rrect(0.3, 0.5, 2.6, 0.9, 0.08, "#25327c")
        cv.rrect(0.3, 1.1, 1.9, 1.35, 0.06, "#8dc63f")
    img, _ = cv.out()
    return grime(img, 0.04, 6)


def tex_ad_totem(w, h):
    """portrait real-estate style (dark, lime accent arc, gold tower silhouettes)"""
    cv = Canvas(384, int(384 * h / w / 8) * 8, w, h, "#0e1210", ss=2)
    cv.vgrad("#0b0d0c", "#1c2a22")
    arc = [(w / 2 + 1.5 * math.cos(a), 2.35 + 1.5 * math.sin(a)) for a in np.linspace(math.pi * 1.02, math.pi * 1.98, 40)]
    cv.stroke(arc, 0.03, "#7ccf4a")
    arc2 = [(w / 2 + 1.25 * math.cos(a), 2.4 + 1.25 * math.sin(a)) for a in np.linspace(math.pi * 1.1, math.pi * 1.9, 30)]
    cv.stroke(arc2, 0.015, "#4e8f2e")
    R = random.Random(9)
    towers = [(0.2, 0.8, 2.7), (0.85, 1.45, 2.15), (1.5, 1.95, 3.0), (2.0, 2.45, 2.5)]
    for x0, x1, top in towers:
        cv.rect(x0, top, x1, h - 0.55, "#b89a62")
        cv.rect(x1 - 0.08, top, x1, h - 0.55, "#8d7448")
        y = top + 0.12
        while y < h - 0.7:
            xx = x0 + 0.06
            while xx < x1 - 0.14:
                cv.rect(xx, y, xx + 0.06, y + 0.07, "#f3d9a0" if R.random() < 0.55 else "#6e5a38")
                xx += 0.1
            y += 0.15
    cv.rect(0, h - 0.55, w, h, "#0b0d0c")
    for k in range(5):
        x = 0.25 + k * 0.5
        cv.stroke([(x, h - 0.55), (x, h - 0.9)], 0.02, "#2f5d2b")
        cv.ellipse(x, h - 0.95, 0.14, 0.08, "#3d7a33")
    cv.rrect(0.3, 0.35, w - 0.3, 0.75, 0.06, "#7ccf4a")
    cv.rrect(0.6, 0.95, w - 0.6, 1.12, 0.05, "#e8e8e8")
    cv.rrect(0.3, h - 0.42, 1.6, h - 0.3, 0.04, "#e8e8e8")
    img, _ = cv.out()
    return grime(img, 0.03, 6)


# --- roadside rubble: sand + gravel + broken concrete/tile shards + litter, fading out to plain sand at the edges
RUB_TW, RUB_TH = 7.0, 3.5         # metres covered by the texture (u along X, v along Y)


def tex_rubble(seed=71):
    rng = np.random.default_rng(seed)
    R = random.Random(seed)
    cv = Canvas(1024, 512, RUB_TW, RUB_TH, "#a48c6a", ss=2)
    Hp, Wp = cv.Hp, cv.Wp
    n = fbm(Hp, Wp, (4, 8, 16, 64), (0.35, 0.3, 0.2, 0.15), rng)
    cv.img[:] = hexc("#a48f70") * (0.84 + 0.28 * n)[..., None]
    grit = rng.random((Hp, Wp))
    cv.img[grit > 0.965] *= 0.62                        # fine dark grit
    cv.img[grit < 0.02] = cv.img[grit < 0.02] * 0.5 + hexc("#d6cbb4") * 0.5    # fine light grit
    dust = np.clip((vnoise(Hp, Wp, 6, rng) - 0.55) * 3, 0, 1)
    cv.img[:] = cv.img * (1 - 0.35 * dust[..., None]) + hexc("#9c978d") * (0.35 * dust[..., None])
    damp = np.clip((vnoise(Hp, Wp, 9, rng) - 0.65) * 4, 0, 1)
    cv.img *= (1 - 0.2 * damp)[..., None]
    cv.img *= (0.92 + 0.16 * rng.random((Hp, Wp)))[..., None]

    def dens(x, y):
        e = ((x - RUB_TW / 2) / 3.0) ** 2 + ((y - RUB_TH / 2) / 1.45) ** 2
        return max(0.0, min(1.0, 1.25 - e))

    def jit_poly(cx, cy, s, nv, rot, sq=1.0):
        angs = sorted(R.uniform(0, TAU) for _ in range(nv))
        return [(cx + s * R.uniform(0.6, 1.0) * math.cos(a + rot), cy + s * sq * R.uniform(0.6, 1.0) * math.sin(a + rot))
                for a in angs]

    # gravel
    stones = ["#cfc3a8", "#bfae8c", "#e0d6c2", "#9b9384", "#b59a76", "#8a7c66", "#d9cdb4"]
    for _ in range(4200):
        x, y = R.uniform(0, RUB_TW), R.uniform(0, RUB_TH)
        if R.random() > dens(x, y) * 0.9 + 0.08:
            continue
        r = 0.005 + 0.022 * R.random() ** 2.5
        cv.ellipse(x + 0.3 * r, y + 0.35 * r, r * 1.1, r * 0.8, "#6f5e47")
        c = stones[R.randrange(len(stones))]
        cv.ellipse(x, y, r * R.uniform(0.8, 1.2), r * R.uniform(0.6, 0.9), c)
        if r > 0.012:
            cv.ellipse(x - 0.25 * r, y - 0.25 * r, r * 0.35, r * 0.25, "#e6ddca")
    # broken concrete / tile / slab shards
    shards = ["#a19d94", "#b8b2a6", "#c9b79a", "#8f8a80", "#bdb9b0", "#9e9a90", "#a66a4c"]
    for _ in range(170):
        x, y = R.uniform(0.2, RUB_TW - 0.2), R.uniform(0.15, RUB_TH - 0.15)
        if R.random() > dens(x, y):
            continue
        s = 0.04 + 0.22 * R.random() ** 1.8
        pts = jit_poly(x, y, s, R.randint(4, 6), R.uniform(0, TAU), R.uniform(0.5, 0.9))
        cv.poly([(px + 0.018, py + 0.024) for px, py in pts], "#5b4c39")
        c = shards[R.randrange(len(shards))]
        cv.poly(pts, c)
        cv.stroke(pts[:2], 0.006, "#ece5d6")
    # litter: dark plastic, paper, a clear bottle
    for _ in range(14):
        x, y = R.uniform(0.6, RUB_TW - 0.6), R.uniform(0.4, RUB_TH - 0.4)
        if R.random() > dens(x, y):
            continue
        cv.poly(jit_poly(x, y, R.uniform(0.04, 0.12), 5, R.uniform(0, TAU)),
                ["#1e1e1e", "#2c3b55", "#e8e6df", "#d8d4c8"][R.randrange(4)])
    for _ in range(2):
        x, y, a = R.uniform(2.0, 5.0), R.uniform(1.2, 2.3), R.uniform(0, TAU)
        p0 = (x - 0.12 * math.cos(a), y - 0.12 * math.sin(a))
        p1 = (x + 0.12 * math.cos(a), y + 0.12 * math.sin(a))
        cv.stroke([(p0[0] + 0.02, p0[1] + 0.03), (p1[0] + 0.02, p1[1] + 0.03)], 0.035, "#6a5a44")
        cv.stroke([p0, p1], 0.035, "#c9d3d4")
        cv.stroke([p0, p1], 0.01, "#f4f8f8")
    img, _ = cv.out()
    return grime(img, 0.05, 6)


# ------------------------------------------------------------------ images + materials (Principled BSDF only)
print("TEXTURES ...")
BAR_C, BAR_N = tex_barrier()
LAT_C, LAT_A = tex_lattice()
FR_C, FR_A = tex_frond_art()
MASH_PH = (7.0 - 0.1 - 0.45) / 3          # mashrabiya panel height (3 panels on the 7 m column)
MA_C, MA_A = tex_mashrabiya(MASH_W, MASH_PH)
TOTEM_PW, TOTEM_PH = 2.6, 5.9
IM = {
    "bar": make_image("tx_barrier_precast_concrete", BAR_C),
    "bar_n": make_image("tx_barrier_precast_concrete_normal", BAR_N, noncolor=True),
    "lattice": make_image("tx_lattice_bracing", LAT_C, LAT_A),
    "frond": make_image("tx_palm_frond_artificial", FR_C, FR_A),
    "mash": make_image("tx_mashrabiya_panel", MA_C, MA_A),
    "pole_dk": make_image("tx_steel_pole_charcoal", tex_pole_dark()),
    "concrete_dk": make_image("tx_concrete_footing", tex_concrete("#9d978b", seed=21)),
    "galv": make_image("tx_steel_galvanised", tex_galv()),
    "paint_w": make_image("tx_paint_white_frame", tex_paint("#e9e8e2", chip=0.012, under="#c4c1b9", seed=23)),
    "sheet_blue": make_image("tx_billboard_back_sheet_blue", tex_sheet_panels(base="#3f5373")),
    "stone": make_image("tx_plinth_stone_beige", tex_concrete("#c2b59b", seed=24)),
    "limestone": make_image("tx_limestone_rubble", tex_concrete("#b9a98a", seed=25)),
    "conc_broken": make_image("tx_concrete_broken", tex_concrete("#959084", seed=26)),
    "rubble": make_image("tx_rubble_ground", tex_rubble()),
    "ad_E": make_image("tx_ad_default_E", tex_ad_square("E")),
    "ad_F": make_image("tx_ad_default_F", tex_ad_square("F")),
    "ad_G": make_image("tx_ad_default_G", tex_ad_totem(TOTEM_PW, TOTEM_PH)),
}
print("TEXTURES_DONE %.1fs" % (time.time() - T_START))

MATS, TILE = {}, {}


def mat(name, rgb=(0.8, 0.8, 0.8), rough=0.6, metal=0.0, image=None, tile=1.0, alpha=1.0, emit=None, emit_strength=0.0,
        double=False, normal=None, clip=False):
    """rgb = linear colour. image -> base colour texture (tile = metres per repeat for box-projected UVs).
    normal -> tangent-space normal map image; clip -> image alpha through Math:Round (glTF alphaMode MASK)."""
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
        if clip:
            r = nt.nodes.new("ShaderNodeMath")
            r.operation = "ROUND"
            r.location = (-250, 0)
            nt.links.new(t.outputs["Alpha"], r.inputs[0])
            nt.links.new(r.outputs[0], b.inputs["Alpha"])
            double = True
    if normal is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = normal
        tn.location = (-700, -250)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-350, -250)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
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
    TILE[name] = tile
    return m


def tmat(name, key, rough=0.6, tile=1.0, metal=0.0, **kw):
    return mat(name, (1, 1, 1), rough, metal, image=IM[key], tile=tile, **kw)


M_BAR = mat("Concrete_Barrier_Precast", (1, 1, 1), 0.93, image=IM["bar"], normal=IM["bar_n"], tile=BAR_TEX_M)
M_FOOT = tmat("Concrete_Footing", "concrete_dk", 0.92, tile=1.5)
M_GALV = tmat("Steel_Galvanised", "galv", 0.42, tile=2.0, metal=0.75)
M_LAT = mat("Steel_Lattice_Weathered", lin("#504c47"), 0.62, 0.55)
M_LATCARD = mat("Lattice_Bracing_Card", (1, 1, 1), 0.62, 0.55, image=IM["lattice"], clip=True)
M_ANT = mat("Antenna_Radome_White", lin("#d6d8d3"), 0.45)
M_ANT_GREY = mat("Antenna_Radome_Grey", lin("#aeb1b0"), 0.5)
M_RRU = mat("Antenna_RRU_Grey", lin("#8d9194"), 0.5, 0.4)
M_DISH = mat("Dish_Radome_White", lin("#e6e6e0"), 0.4)
M_DISH_GREY = mat("Dish_Radome_Grey", lin("#82868a"), 0.45, 0.2)
M_DISH_BACK = mat("Dish_Shell_Grey", lin("#a2a6a8"), 0.45, 0.4)
M_CABLE = mat("Cable_Black", lin("#141414"), 0.6)
M_CAB = mat("Cabinet_Beige", lin("#d0cbbd"), 0.55, 0.2)
M_CAB_DK = mat("Cabinet_Louvre_Dark", lin("#4c4f52"), 0.6, 0.3)
M_STEEL = mat("Steel_Painted_Grey", lin("#7b8084"), 0.5, 0.5)
M_STEEL_DK = mat("Steel_Painted_Dark", lin("#3a3e42"), 0.5, 0.45)
M_AVIATION = mat("Aviation_Light_Red", lin("#c81e1e"), 0.3, emit=(1.0, 0.1, 0.05), emit_strength=2.0)
M_POLE_DK = tmat("Steel_Pole_Charcoal", "pole_dk", 0.5, tile=2.0, metal=0.45)
M_FROND_ART = mat("Palm_Frond_Artificial", (1, 1, 1), 0.6, image=IM["frond"], clip=True)
M_RACHIS_ART = mat("Palm_Rachis_Artificial", lin("#40564a"), 0.6, 0.2)
M_CROWN = mat("Palm_Crown_Core_Green", lin("#33473a"), 0.65, 0.2)
M_FRAME_W = tmat("Billboard_Frame_White", "paint_w", 0.5, tile=2.0, metal=0.15)
M_BACKBLUE = tmat("Billboard_Back_Sheet_Blue", "sheet_blue", 0.55, tile=2.0, metal=0.3)
M_MASH = mat("Mashrabiya_Perforated_Metal", (1, 1, 1), 0.55, 0.35, image=IM["mash"], clip=True)
M_MASH_TRIM = mat("Mashrabiya_Trim", lin("#aaa394"), 0.5, 0.35)
M_CORE = mat("Column_Core_Dark", lin("#2f3134"), 0.6, 0.4)
M_TOTEM = mat("Totem_Frame_Charcoal", lin("#2a2c2f"), 0.38, 0.55)
M_TOTEM_EDGE = mat("Totem_Bezel_Grey", lin("#6c7075"), 0.35, 0.6)
M_PLINTH = tmat("Plinth_Stone_Beige", "stone", 0.8, tile=1.2)
M_RUB = mat("Rubble_Ground", (1, 1, 1), 0.95, image=IM["rubble"])
M_STONE = tmat("Stone_Limestone", "limestone", 0.85, tile=0.6)
M_TILE = mat("Ceramic_Tile_Shard", lin("#9a6a52"), 0.6)
M_CONC_BROKEN = tmat("Concrete_Broken_Chunk", "conc_broken", 0.92, tile=0.8)


def ad_mat(key):
    return tmat("Ad_Default_" + key, "ad_" + key, 0.5)


# ------------------------------------------------------------------ mesh builder (from kit 1; ngon UVs kept)
SIDES = {"-z": lambda a, b: [(a[0], a[1], a[2]), (a[0], b[1], a[2]), (b[0], b[1], a[2]), (b[0], a[1], a[2])],
         "+z": lambda a, b: [(a[0], a[1], b[2]), (b[0], a[1], b[2]), (b[0], b[1], b[2]), (a[0], b[1], b[2])],
         "-y": lambda a, b: [(a[0], a[1], a[2]), (b[0], a[1], a[2]), (b[0], a[1], b[2]), (a[0], a[1], b[2])],
         "+y": lambda a, b: [(b[0], b[1], a[2]), (a[0], b[1], a[2]), (a[0], b[1], b[2]), (b[0], b[1], b[2])],
         "-x": lambda a, b: [(a[0], b[1], a[2]), (a[0], a[1], a[2]), (a[0], a[1], b[2]), (a[0], b[1], b[2])],
         "+x": lambda a, b: [(b[0], a[1], a[2]), (b[0], b[1], a[2]), (b[0], b[1], b[2]), (b[0], a[1], b[2])]}

Rz = lambda a: Matrix.Rotation(a, 4, "Z")
Rx = lambda a: Matrix.Rotation(a, 4, "X")
Ry = lambda a: Matrix.Rotation(a, 4, "Y")
TR = lambda *p: Matrix.Translation(Vector(p))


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

    def bmm(self, lo, hi, m, fm=None, skip=(), flip=False, M4=None, uvfit=None):
        a = [min(p, q) for p, q in zip(lo, hi)]
        b = [max(p, q) for p, q in zip(lo, hi)]
        out = []
        for k, fn in SIDES.items():
            if k in skip:
                continue
            pts = fn(a, b)
            uv = None
            if uvfit and k in uvfit:
                u0, v0, u1, v1 = uvfit[k]
                uv = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
            if flip:
                pts = pts[::-1]
                if uv:
                    uv = uv[::-1]
            if M4 is not None:
                pts = [M4 @ Vector(p) for p in pts]
            out.append(self.face(pts, (fm or {}).get(k, m), uv=uv))
        return out

    def box(self, c, s, m, rot=None, fm=None, skip=(), uvfit=None):
        M4 = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4))
        h = [x / 2 for x in s]
        return self.bmm((-h[0], -h[1], -h[2]), h, m, fm, skip, M4=M4, uvfit=uvfit)

    def panel(self, c, w, h, facing, m, uv=(0, 0, 1, 1), M4=None):
        """flat rectangle centred at c, w x h, facing -y +y -x +x +z -z, UVs 0..1 (u along w as seen from the front)"""
        cx, cy, cz = c
        u0, v0, u1, v1 = uv
        if facing == "-y":
            pts = [(cx - w / 2, cy, cz - h / 2), (cx + w / 2, cy, cz - h / 2), (cx + w / 2, cy, cz + h / 2), (cx - w / 2, cy, cz + h / 2)]
        elif facing == "+y":
            pts = [(cx + w / 2, cy, cz - h / 2), (cx - w / 2, cy, cz - h / 2), (cx - w / 2, cy, cz + h / 2), (cx + w / 2, cy, cz + h / 2)]
        elif facing == "+x":
            pts = [(cx, cy - w / 2, cz - h / 2), (cx, cy + w / 2, cz - h / 2), (cx, cy + w / 2, cz + h / 2), (cx, cy - w / 2, cz + h / 2)]
        elif facing == "-x":
            pts = [(cx, cy + w / 2, cz - h / 2), (cx, cy - w / 2, cz - h / 2), (cx, cy - w / 2, cz + h / 2), (cx, cy + w / 2, cz + h / 2)]
        elif facing == "+z":
            pts = [(cx - w / 2, cy - h / 2, cz), (cx + w / 2, cy - h / 2, cz), (cx + w / 2, cy + h / 2, cz), (cx - w / 2, cy + h / 2, cz)]
        else:
            pts = [(cx - w / 2, cy + h / 2, cz), (cx + w / 2, cy + h / 2, cz), (cx + w / 2, cy - h / 2, cz), (cx - w / 2, cy - h / 2, cz)]
        if M4 is not None:
            pts = [M4 @ Vector(p) for p in pts]
        return self.face(pts, m, uv=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

    def lathe(self, prof, segs, m, smooth=True, cap0=False, cap1=False, mtx=None, phase=0.0, uvcyl=None):
        """revolve (r, z) profile about local Z; profile going UP with r > 0 -> outward normals.
        uvcyl = (u_repeats_around, v_metres_per_repeat) -> explicit cylindrical UVs (v from z)."""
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
            za, zb = prof[si][1], prof[si + 1][1]
            for i in range(segs):
                j = (i + 1) % segs
                if len(A) == 1:
                    vs, uvk = (A[0], B[j], B[i]), [(i + 0.5, za), (i + 1, zb), (i, zb)]
                elif len(B) == 1:
                    vs, uvk = (A[i], A[j], B[0]), [(i, za), (i + 1, za), (i + 0.5, zb)]
                else:
                    vs, uvk = (A[i], A[j], B[j], B[i]), [(i, za), (i + 1, za), (i + 1, zb), (i, zb)]
                f = self.bm.faces.new(vs)
                f.material_index = idx
                f.smooth = smooth
                if uvcyl:
                    ur, vt = uvcyl
                    for l, (ii, zz) in zip(f.loops, uvk):
                        l[self.uvl].uv = (ii / segs * ur, zz / vt)
                    self.fixed_uv.add(f)
        if cap0 and len(rings[0]) > 1:
            self.bm.faces.new(list(reversed(rings[0]))).material_index = self.mi(ms[0])
        if cap1 and len(rings[-1]) > 1:
            self.bm.faces.new(rings[-1]).material_index = self.mi(ms[-1])

    def cyl(self, p0, p1, r, segs, m, caps=True, r1=None, smooth=True, phase=0.0):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.lathe([(r, 0), (r if r1 is None else r1, d.length)], segs, m, smooth, caps, caps,
                   mtx=Matrix.Translation(p0) @ rot, phase=phase)

    def sphere(self, c, r, m, u=8, v=5, sz=1.0, smooth=True, mtx=None):
        prof = [(r * math.sin(math.pi * k / v), -r * math.cos(math.pi * k / v) * sz) for k in range(v + 1)]
        self.lathe(prof, u, m, smooth, mtx=Matrix.Translation(Vector(c)) @ (mtx if mtx is not None else Matrix.Identity(4)))

    def sweep(self, pts, radii, sides, m, smooth=True, caps=True):
        """round tube along a 3D polyline (parallel-transported frames); radii = float or per-point list"""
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

    def rbox(self, c, s, bevel, m, segs=2, rot=None):
        """box with rounded (bevelled) edges"""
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

    def mark(self):
        return set(self.bm.verts)

    def transform_since(self, start, M4):
        for v in self.bm.verts:
            if v not in start:
                v.co = M4 @ v.co

    def finish(self, name, parent=None):
        bm = self.bm
        ngons = [f for f in bm.faces if len(f.verts) > 4]
        if ngons:   # caps / profile ends -> triangles; faces with explicit UVs keep them
            res = bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="EAR_CLIP")
            for nf, of in res.get("face_map", {}).items():
                if of in self.fixed_uv:
                    self.fixed_uv.add(nf)
        bm.normal_update()
        for f in bm.faces:
            if f in self.fixed_uv:
                continue
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            t = TILE.get(self.mats[f.material_index].name, 1.0) if f.material_index < len(self.mats) else 1.0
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


class Item:
    """one exported asset: root empty + body + named panel objects (unique Blender names, renamed on export)"""

    def __init__(self, name, budget, kind, tangents=False):
        self.name, self.budget, self.kind, self.tangents = name, budget, kind, tangents
        self.root = empty(name)
        self.body = MB()
        self.panels = []
        self.notes = ""

    def panel_obj(self, export_name, mb, size, center, normal, role, color=None, text=None, **extra):
        ob = mb.finish(export_name + "__" + self.name, self.root)
        self.panels.append(dict(obj=ob, export=export_name, size=size, center=center, normal=normal, role=role,
                                color=color, text=text, extra=extra))
        return ob

    def done(self):
        self.body_ob = self.body.finish(self.name + "_Body", self.root)
        return self


ITEMS = []


# ================================================================== shared parts
def dish(mb, c, d, R, m_face, m_back=None, segs=14):
    """microwave dish: back shell + shroud + radome; faces direction d"""
    rot = Vector(d).normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    M4 = TR(*c) @ rot
    mb.lathe([(0.0, -0.5 * R), (0.35 * R, -0.46 * R), (0.8 * R, -0.24 * R), (R, -0.05 * R), (R, 0.12 * R)], segs,
             m_back or M_DISH_BACK, smooth=True, mtx=M4)
    mb.lathe([(R, 0.12 * R), (0.65 * R, 0.17 * R), (0.0, 0.19 * R)], segs, m_face, smooth=True, mtx=M4)
    return M4


def frond2(mb, az, base, elev, droop, L, wmax, rng, m_rachis, m_card, nseg=8, bare=0.0, rr=0.04, a1=(24, 36), a2=-20.0):
    """stiff frond: rachis tube + two leaflet card strips per side (texture u = base->tip). bare = leafless base fraction"""
    d = Vector((math.cos(az), math.sin(az), 0))
    up = Vector((0, 0, 1))
    lat = Vector((-d.y, d.x, 0))
    sway = rng.uniform(-0.15, 0.15)
    pts = [base.copy()]
    p = base.copy()
    step = L / nseg
    for k in range(1, nseg + 1):
        s = (k - 0.5) / nseg
        th = elev - droop * s ** 1.6
        p = p + step * (math.cos(th) * d + math.sin(th) * up) + lat * (sway * step * s)
        pts.append(p.copy())
    mb.sweep(pts, [rr * (1 - 0.7 * k / nseg) for k in range(nseg + 1)], 4, m_rachis, caps=False)
    A1 = math.radians(rng.uniform(*a1))
    A2 = math.radians(a2)
    rows = []
    for k in range(nseg + 1):
        s = k / nseg
        t = (pts[min(k + 1, nseg)] - pts[max(k - 1, 0)]).normalized()
        l = t.cross(up)
        if l.length < 1e-3:
            l = -lat
        l.normalize()
        u = l.cross(t).normalized()
        if s < bare:
            w = 0.03 * wmax
        else:
            ss = (s - bare) / max(1e-6, 1 - bare)
            w = wmax * max(0.15, math.sin(math.pi * (0.12 + 0.83 * ss))) ** 0.7
        row = []
        for side in (-1, 1):
            d1 = (side * l * math.cos(A1) + u * math.sin(A1)).normalized()
            d2 = (side * l * math.cos(A2) + u * math.sin(A2)).normalized()
            mid = pts[k] + d1 * w * 0.55
            row.append((mid, mid + d2 * w * 0.45))
        rows.append(row)
    for k in range(nseg):
        if (k + 1) / nseg <= bare + 1e-6:
            continue
        s0, s1 = k / nseg, (k + 1) / nseg
        for si in range(2):
            m0, o0 = rows[k][si]
            m1, o1 = rows[k + 1][si]
            mb.face([pts[k], pts[k + 1], m1, m0], m_card, uv=[(s0, 0), (s1, 0), (s1, 0.55), (s0, 0.55)])
            mb.face([m0, m1, o1, o0], m_card, uv=[(s0, 0.55), (s1, 0.55), (s1, 1), (s0, 1)])


def rock(mb, c, s, m, rng, jit=0.3, rz=0.0, tilt=(0.0, 0.0)):
    """irregular chunk: a box with independently jittered corners (flat shaded)"""
    R4 = Rz(rz) @ Rx(tilt[0]) @ Ry(tilt[1])
    hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
    C = {}
    for ix in (-1, 1):
        for iy in (-1, 1):
            for iz in (-1, 1):
                p = Vector((ix * hx * (1 - jit * rng.random()), iy * hy * (1 - jit * rng.random()),
                            iz * hz * (1 - jit * rng.random())))
                C[(ix, iy, iz)] = Vector(c) + (R4 @ p.to_4d()).to_3d()
    cen = Vector(c)
    quads = [[(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1)], [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)],
             [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)], [(-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1)],
             [(-1, -1, -1), (-1, 1, -1), (-1, 1, 1), (-1, -1, 1)], [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]]
    for q in quads:
        pts = [C[k] for k in q]
        mid = sum(pts, Vector()) / 4
        for tri in ((pts[0], pts[1], pts[2]), (pts[0], pts[2], pts[3])):
            mb.face(tri, m, out=mid - cen)


def lump(mb, c, s, m, rng, rz=0.0, jit=0.28, u=7, v=4):
    """irregular rounded chunk: low-poly ellipsoid with per-vertex radial noise, flat shaded, base slightly sunk"""
    st = mb.mark()
    mb.sphere((0, 0, 0), 1.0, m, u=u, v=v, smooth=False, mtx=Rz(rng.uniform(0, TAU)))
    M4 = TR(*c) @ Rz(rz) @ Matrix.Diagonal((s[0] / 2, s[1] / 2, s[2] / 2, 1.0))
    for vt in mb.bm.verts:
        if vt not in st:
            k = 1.0 + jit * (rng.random() * 2 - 1)
            p = vt.co * k
            if p.z < -0.35:
                p.z = -0.35 - (p.z + 0.35) * 0.3      # flattened underside
            vt.co = M4 @ p


# ================================================================== 1. ConcreteBarrier_Tall
BAR_L, BAR_PITCH, BAR_H, BAR_T0, BAR_T1, BAR_Z0 = 2.47, 2.5, 1.5, 0.45, 0.30, -0.05


def build_barrier():
    it = Item("ConcreteBarrier_Tall", 1200, "barrier", tangents=True)
    mb = it.body
    rng = random.Random(23)
    N = 30
    xs = [-BAR_L / 2 + BAR_L * i / N for i in range(N + 1)]

    def yf(z):     # front face (battered: 0.45 m at the foot -> 0.30 m at the top)
        return -BAR_T0 / 2 + (BAR_T0 - BAR_T1) / 2 * (z / BAR_H)

    def chips():
        c = [rng.uniform(0.006, 0.022) for _ in range(N + 1)]
        for _ in range(rng.randint(2, 4)):
            i0, span, d = rng.randrange(N + 1), rng.randint(1, 4), rng.uniform(0.04, 0.12)
            for k in range(-span, span + 1):
                j = i0 + k
                if 0 <= j <= N:
                    c[j] = max(c[j], d * (1 - abs(k) / (span + 1)) + rng.uniform(0, 0.015))
        c[0] = max(c[0], rng.uniform(0.05, 0.10))
        c[N] = max(c[N], rng.uniform(0.05, 0.10))
        return c

    cf, cb = chips(), chips()
    ph1, ph2 = rng.uniform(0, TAU), rng.uniform(0, TAU)
    stations = []
    for i, x in enumerate(xs):
        t = i / N
        zt = BAR_H - 0.012 + 0.010 * math.sin(TAU * t * 1.3 + ph1) + 0.006 * math.sin(TAU * t * 3.7 + ph2) + \
            rng.uniform(-0.006, 0.006)
        zfr, zbk = zt - cf[i], zt - cb[i]
        prof = [(yf(BAR_Z0), BAR_Z0), (yf(0.75), 0.75), (yf(zfr), zfr),
                (yf(zt) + 0.8 * cf[i] + 0.01, zt - 0.25 * cf[i]),
                (rng.uniform(-0.02, 0.02), zt + rng.uniform(-0.006, 0.006)),
                (-yf(zt) - 0.8 * cb[i] - 0.01, zt - 0.25 * cb[i]),
                (-yf(zbk), zbk), (-yf(0.75), 0.75), (-yf(BAR_Z0), BAR_Z0)]
        pts = []
        for k, (y, z) in enumerate(prof):
            xx = x
            if i in (0, N) and 1 <= k <= 7:          # broken end corners (light chips at the joints)
                amt = rng.uniform(0.01, 0.06) if 2 <= k <= 6 else rng.uniform(0.0, 0.02)
                xx = x - math.copysign(amt, x)
            pts.append((xx, y, z))
        stations.append(pts)

    def arc_uv(st, k):
        """v across the broken top by arc length from the front break (point 2)"""
        s = 0.0
        for j in range(2, k):
            a, b = st[j], st[j + 1]
            s += math.hypot(b[1] - a[1], b[2] - a[2])
        return BAR_TOP_V0 + s / BAR_TEX_M

    for i in range(N):
        A, B = stations[i], stations[i + 1]
        for k in range(8):
            q = [A[k], B[k], B[k + 1], A[k + 1]]
            if k <= 1:
                uv = [((p[0] + BAR_TEX_M / 2) / BAR_TEX_M, (p[2] - BAR_Z0) / BAR_TEX_M) for p in q]
            elif k >= 6:
                uv = [((BAR_TEX_M / 2 - p[0]) / BAR_TEX_M, (p[2] - BAR_Z0) / BAR_TEX_M) for p in q]
            else:
                ua, ub = (A[k][0] + BAR_TEX_M / 2) / BAR_TEX_M, (B[k][0] + BAR_TEX_M / 2) / BAR_TEX_M
                uv = [(ua, arc_uv(A, k)), (ub, arc_uv(B, k)), (ub, arc_uv(B, k + 1)), (ua, arc_uv(A, k + 1))]
            my = (q[0][1] + q[2][1]) / 2
            mz = (q[0][2] + q[2][2]) / 2
            mb.face(q, M_BAR, uv=uv, out=(0, my, mz - 0.7))
    for i, sgn in ((0, -1), (N, 1)):
        pts = stations[i]
        uv = [(0.3 + (p[1] + 0.25) / BAR_TEX_M, (p[2] - BAR_Z0) / BAR_TEX_M) for p in pts]
        mb.face(pts, M_BAR, uv=uv, out=(sgn, 0, 0))
    it.notes = ("Precast highway wall block: %.2f m long (tile end to end at a %.1f m pitch -> 3 cm seam gaps), "
                "1.5 m tall, 0.45 m thick at the foot tapering to 0.30 m, chipped irregular top + broken end corners, "
                "pitted grey-beige concrete with rain streaks and a dirty foot (normal-mapped). Sits 5 cm into the "
                "ground. Front/back are identical." % (BAR_L, BAR_PITCH))
    return it.done()


# ================================================================== 2. LatticeCellTower
def build_lattice_tower():
    it = Item("LatticeCellTower", 10000, "tower")
    mb = it.body
    rng = random.Random(41)
    H, w0, w1, zt = 32.0, 2.2, 0.8, 25.0

    def hw(z):
        return (w0 + (w1 - w0) * min(max(z, 0.0), zt) / zt) / 2

    levels = [0.3 + (zt - 0.3) * k / 12 for k in range(13)] + [zt + (H - zt) * k / 4 for k in range(1, 5)]
    corners = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    sides = [((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))]
    h0 = hw(0.0)
    for sx, sy in corners:
        mb.box((sx * h0, sy * h0, 0.1), (0.75, 0.75, 0.4), M_FOOT, skip=("-z",))
        mb.box((sx * h0, sy * h0, 0.315), (0.42, 0.42, 0.03), M_STEEL_DK)
        mb.bar((sx * h0, sy * h0, 0.33), (sx * hw(0.3), sy * hw(0.3), 0.3 + 0.02), 0.12, 0.12, M_LAT)
    for k in range(len(levels) - 1):
        za, zb = levels[k], levels[k + 1]
        ha, hb = hw(za), hw(zb)
        lw = 0.12 - 0.05 * za / H
        for sx, sy in corners:
            mb.bar((sx * ha, sy * ha, za), (sx * hb, sy * hb, zb), lw, lw, M_LAT, side=(sx, -sy, 0))
        for (ax, ay), (bx, by) in sides:
            q = [(ax * ha, ay * ha, za), (bx * ha, by * ha, za), (bx * hb, by * hb, zb), (ax * hb, ay * hb, zb)]
            mb.face(q, M_LATCARD, uv=[(0, 0), (1, 0), (1, 1), (0, 1)], out=((ax + bx) / 2, (ay + by) / 2, 0))
    for z in levels:
        h = hw(z)
        for (ax, ay), (bx, by) in sides:
            mb.bar((ax * h, ay * h, z), (bx * h, by * h, z), 0.06, 0.06, M_LAT, side=(0, 0, 1))
    # --- head frame at the top: square ring of pipes 0.55 m outside the tower + antenna mast pipes
    hh = hw(H) + 0.55
    for z in (H - 2.3, H - 0.25):
        for (ax, ay), (bx, by) in sides:
            mb.cyl((ax * hh, ay * hh, z), (bx * hh, by * hh, z), 0.04, 6, M_GALV, caps=False)
        for sx, sy in corners:
            mb.cyl((sx * hw(z), sy * hw(z), z), (sx * hh, sy * hh, z), 0.035, 6, M_GALV, caps=False)
    pipe_xy = []
    for (ax, ay), (bx, by) in sides[:3]:          # sectors on the front (-Y), +X and back (+Y) side frames
        for t in (0.25, 0.75):
            pipe_xy.append(((ax + (bx - ax) * t) * hh, (ay + (by - ay) * t) * hh, (ax + bx) / 2, (ay + by) / 2))
    for x, y, nx, ny in pipe_xy:
        mb.cyl((x, y, H - 2.8), (x, y, H + 0.5), 0.04, 6, M_GALV)
        az = math.atan2(ny, nx)
        n = Vector((nx, ny, 0)).normalized()
        c = Vector((x, y, H - 1.0)) + n * 0.12
        mb.box(c, (0.13, 0.32, 2.5), M_ANT, rot=Rz(az))                 # sector panel antenna
        mb.box(c - n * 0.2 + Vector((0, 0, -1.65)), (0.12, 0.26, 0.45), M_RRU, rot=Rz(az))
    for sx, sy in ((1, 1), (-1, 1)):                    # spare RRUs on the back corners
        mb.box((sx * (hh - 0.1), sy * (hh - 0.1), H - 1.6), (0.25, 0.14, 0.45), M_RRU, rot=Rz(math.radians(45 * sx)))
    mb.cyl((0, 0, H), (0, 0, H + 1.6), 0.02, 6, M_GALV)               # lightning rod
    mb.sphere((0, 0, H + 0.45), 0.07, M_AVIATION, u=8, v=4)
    mb.cyl((0, 0, H - 0.05), (0, 0, H + 0.45), 0.05, 6, M_GALV)
    # --- second antenna level (one panel per sector on short side arms)
    zm = 20.0
    for (ax, ay), (bx, by) in sides[:3]:
        n = Vector(((ax + bx) / 2, (ay + by) / 2, 0)).normalized()
        base = n * hw(zm)
        tip = n * (hw(zm) + 0.45)
        for dz in (-0.55, 0.55):
            mb.cyl(base + Vector((0, 0, zm + dz)), tip + Vector((0, 0, zm + dz)), 0.03, 6, M_GALV, caps=False)
        mb.cyl(tip + Vector((0, 0, zm - 1.0)), tip + Vector((0, 0, zm + 1.0)), 0.035, 6, M_GALV)
        mb.box(tip + n * 0.12 + Vector((0, 0, zm)), (0.12, 0.28, 1.6), M_ANT_GREY, rot=Rz(math.atan2(n.y, n.x)))
    # --- two microwave dishes on the +X face
    for zd, R, az, mface in ((16.2, 0.33, -40.0, M_DISH), (14.9, 0.3, -10.0, M_DISH_GREY)):
        p = Vector((hw(zd) + 0.35, -0.3, zd))
        mb.cyl((hw(zd), -0.3, zd), (p.x, p.y, zd), 0.035, 6, M_GALV, caps=False)
        mb.cyl((p.x, p.y, zd - 0.55), (p.x, p.y, zd + 0.55), 0.04, 6, M_GALV)
        d = Vector((math.cos(math.radians(az)), math.sin(math.radians(az)), 0))
        dish(mb, p + d * 0.32, d, R, mface)
    # --- cable bundle hanging down the +X face (sagging between clamps), one long free loop, into the cabinet
    for j in range(6):
        yj = -0.42 + 0.12 * j
        ztop = H - 1.6 - 0.22 * j
        clamp = 2.4 + 0.35 * (j % 3)
        pts = []
        z = ztop
        while z > 0.9:
            ph = (ztop - z) % clamp / clamp
            bulge = (0.06 + 0.035 * j) * math.sin(math.pi * ph) ** 1.5
            pts.append((hw(z) + 0.1 + 0.04 * j + bulge, yj + 0.03 * math.sin(z * 1.3 + j), z))
            z -= 0.4
        x0 = hw(0.9) + 0.1 + 0.04 * j
        pts += [(x0 + 0.1, yj, 0.62), (x0 + 0.45, yj, 0.55), (2.45, yj * 0.5, 0.55)]
        mb.sweep(pts, 0.026 + 0.004 * j, 4, M_CABLE, caps=False)
    for zl0, zl1, out in ((13.5, 8.6, 0.8), (24.0, 21.2, 0.45)):     # free hanging loops
        xl0 = hw(zl0) + 0.15
        loop = spline([(xl0, -0.12, zl0), (xl0 + out * 0.55, -0.18, zl0 - 1.1), (xl0 + out, -0.25, (zl0 + zl1) / 2),
                       (xl0 + out * 0.7, -0.2, zl1 + 0.6), (hw(zl1) + 0.15, -0.12, zl1)], 4)
        mb.sweep(loop, 0.024, 4, M_CABLE, caps=False)
    for x, y, nx, ny in pipe_xy[::2]:                 # jumpers from the top antennas to the bundle
        a = Vector((x, y, H - 2.3))
        b = Vector((hw(H - 4.0) + 0.12, -0.15, H - 4.0))
        mb.sweep(spline([a, (a + b) / 2 + Vector((0, 0, -0.5)), b], 3), 0.015, 4, M_CABLE, caps=False)
    # --- guy lines from mid height to four ground anchors (diagonals)
    zg, Rg = 16.5, 9.0
    for sx, sy in corners:
        p0 = Vector((sx * hw(zg), sy * hw(zg), zg))
        a = Vector((sx * Rg / math.sqrt(2), sy * Rg / math.sqrt(2), 0.35))
        mb.cyl(p0, a, 0.014, 4, M_GALV, caps=False)
        mb.box((a.x, a.y, 0.1), (0.6, 0.6, 0.4), M_FOOT, skip=("-z",))
        mb.cyl(a - (a - p0).normalized() * 0.5, a + Vector((0, 0, -0.04)), 0.03, 6, M_STEEL_DK)
    # --- equipment cabinet on a pad at +X
    mb.box((2.75, 0.0, 0.05), (1.4, 1.1, 0.2), M_FOOT, skip=("-z",))
    mb.box((2.75, 0.0, 0.15 + 0.8), (0.8, 0.7, 1.6), M_CAB)
    mb.box((2.75, 0.0, 1.78), (0.9, 0.8, 0.05), M_CAB)
    mb.panel((2.75, -0.351, 1.2), 0.5, 0.35, "-y", M_CAB_DK)
    it.notes = ("Square guyed lattice telecom mast %.0f m (2.2 m base tapering to 0.8 m at 25 m, straight above), "
                "bracing = alpha-mask cards + real legs/horizontals, 3 sectors of panel antennas at the top head frame "
                "+ 3 at 20 m, 2 microwave dishes on the +X face (~15-16 m), black cable bundle down the +X face into a "
                "cabinet at +X, 4 guy lines from 16.5 m to anchors 9 m out on the diagonals." % H)
    return it.done()


# ================================================================== 3. Monopole_PalmTower_Dark
def build_dark_palm():
    it = Item("Monopole_PalmTower_Dark", 9000, "palm")
    mb = it.body
    rng = random.Random(57)
    Hp = 27.2
    joints = [9.4, 18.6]

    def rad(z):
        r = 0.47 - (0.47 - 0.23) * z / Hp
        return r + 0.022 * sum(1 for zj in joints if z >= zj)

    mb.box((0, 0, 0.15), (1.7, 1.7, 0.5), M_FOOT, skip=("-z",))
    mb.lathe([(0.8, 0.4), (0.8, 0.45), (0.0, 0.45)], 8, M_STEEL_DK, smooth=False, phase=TAU / 16)
    for k in range(8):
        a = TAU * k / 8
        p = Vector((0.68 * math.cos(a), 0.68 * math.sin(a), 0))
        mb.cyl(p + Vector((0, 0, 0.45)), p + Vector((0, 0, 0.6)), 0.025, 6, M_STEEL_DK)
        mb.box(p + Vector((0, 0, 0.48)), (0.08, 0.08, 0.05), M_STEEL_DK, rot=Rz(a))
    prof = [(rad(0.45), 0.45)]
    for zj in joints:
        prof += [(rad(zj - 1e-4), zj), (rad(zj), zj + 1e-3)]
    prof += [(rad(Hp), Hp), (0.0, Hp + 0.02)]
    mb.lathe(prof, 20, M_POLE_DK, smooth=True, uvcyl=(2, 2.0))
    for zj in joints:
        r = rad(zj)
        mb.lathe([(r + 0.005, zj - 0.06), (r + 0.025, zj - 0.04), (r + 0.025, zj + 0.04), (r + 0.005, zj + 0.06)], 20,
                 M_STEEL_DK, smooth=False)
    mb.box((0, rad(1.5) - 0.01, 1.5), (0.45, 0.06, 0.9), M_STEEL_DK)          # access hatch at the back
    # step bolts: two staggered columns on the +X side
    z, k = 2.6, 0
    while z < 26.6:
        a = math.radians(14 if k % 2 == 0 else -14)
        d = Vector((math.cos(a), math.sin(a), 0))
        r = rad(z)
        mb.bar(d * (r - 0.01) + Vector((0, 0, z)), d * (r + 0.17) + Vector((0, 0, z)), 0.022, 0.022, M_STEEL_DK,
               side=(0, 0, 1))
        z += 0.2
        k += 1
    # rectangular antenna frame near the top (two rings of pipes, 4 vertical mast pipes)
    hs = 0.95
    zf0, zf1 = 23.6, 26.0
    sq = [(-hs, -hs), (hs, -hs), (hs, hs), (-hs, hs)]
    for zf in (zf0, zf1):
        for i in range(4):
            a, b = sq[i], sq[(i + 1) % 4]
            mb.cyl((a[0], a[1], zf), (b[0], b[1], zf), 0.035, 6, M_STEEL_DK, caps=False)
        r = rad(zf)
        for cx, cy in sq:
            d = Vector((cx, cy, 0)).normalized()
            mb.cyl(d * r + Vector((0, 0, zf)), Vector((cx, cy, zf)), 0.03, 6, M_STEEL_DK, caps=False)
    for cx, cy in sq:
        mb.cyl((cx, cy, 22.5), (cx, cy, 26.9), 0.04, 6, M_STEEL_DK)
    d1 = Vector((math.sin(math.radians(-10)), -math.cos(math.radians(-10)), 0))
    c1 = Vector((-0.35, -hs - 0.05, 24.7))
    dish(mb, c1 + d1 * 0.2, d1, 0.33, M_DISH)
    mb.cyl((-0.35, -hs, 24.7), (-0.35, -rad(24.7), 24.7), 0.03, 6, M_STEEL_DK, caps=False)
    d2 = Vector((0.6, -0.8, 0)).normalized()
    dish(mb, Vector((hs + 0.05, -0.45, 25.75)) + d2 * 0.12, d2, 0.17, M_DISH)
    mb.box((hs, 0.2, 25.2), (0.14, 0.26, 0.42), M_RRU)
    mb.box((-hs, 0.3, 24.3), (0.14, 0.26, 0.42), M_RRU)
    mb.bar((-0.2, -rad(23.2), 23.2), (-0.65, -rad(23.2) - 0.35, 23.0), 0.06, 0.06, M_STEEL_DK)   # L-bracket
    cab = spline([c1 + Vector((0.1, 0.25, -0.25)), c1 + Vector((0.15, 0.2, -0.7)), Vector((-0.1, -rad(23.4), 23.4))], 4)
    mb.sweep(cab, 0.015, 4, M_CABLE, caps=False)
    # crown: green core collar, 3 white panel antennas standing up inside, lightning rod, sparse stiff fronds
    mb.lathe([(rad(Hp) + 0.04, Hp - 0.4), (0.36, Hp + 0.15), (0.34, Hp + 0.8), (0.2, Hp + 1.1), (0.0, Hp + 1.15)],
             12, M_CROWN, smooth=True)
    a0 = rng.uniform(0, TAU)
    for k in range(3):
        a = a0 + k * TAU / 3
        mb.box((0.4 * math.cos(a), 0.4 * math.sin(a), Hp + 0.5 + 1.4), (0.12, 0.3, 2.8), M_ANT, rot=Rz(a))
    mb.cyl((0, 0, Hp + 1.1), (0, 0, Hp + 4.0), 0.015, 6, M_STEEL_DK)
    n_up = 12
    off = rng.uniform(0, TAU)
    for i in range(n_up):
        az = off + i * TAU / n_up + rng.uniform(-0.12, 0.12)
        base = Vector((0.3 * math.cos(az), 0.3 * math.sin(az), Hp + rng.uniform(0.1, 0.5)))
        frond2(mb, az, base, math.radians(rng.uniform(70, 83)), rng.uniform(0.05, 0.14), rng.uniform(2.8, 3.3), 0.46,
               rng, M_RACHIS_ART, M_FROND_ART, nseg=8, bare=0.05, rr=0.035, a1=(30, 40), a2=-6.0)
    n_sp = 6
    off = rng.uniform(0, TAU)
    for i in range(n_sp):
        az = off + i * TAU / n_sp + rng.uniform(-0.25, 0.25)
        base = Vector((0.33 * math.cos(az), 0.33 * math.sin(az), Hp + rng.uniform(-0.15, 0.15)))
        frond2(mb, az, base, math.radians(rng.uniform(6, 44)), rng.uniform(0.08, 0.24), rng.uniform(3.4, 4.2), 0.52,
               rng, M_RACHIS_ART, M_FROND_ART, nseg=8, bare=0.38, rr=0.04, a1=(24, 34), a2=-12.0)
    it.notes = ("Dark charcoal tapered monopole disguised as a palm (%.1f m pole, crown to ~30.5 m): 2 slip joints, "
                "staggered step bolts up the +X side, square antenna frame at 23.6-26 m with a white dish facing the "
                "front + a small dish + RRUs, 3 white panel antennas standing inside a sparse stiff crown "
                "(%d upright + %d spreading alpha-card fronds)." % (Hp, n_up, n_sp))
    return it.done()


# ================================================================== 4. Billboard_Mashrabiya (shallow V on a clad column)
MB_AD, MB_BORDER, MB_DEPTH, MB_ZB, MB_VANG = 6.0, 0.3, 0.6, 7.0, 40.0


def mash_face_local(mb, W, Hh, B, D, zb):
    """one face in local coords: length along X, ad surface plane y = 0 (front = -Y), box frame extends to +Y"""
    Wt = W + 2 * B
    zt = zb + Hh + 2 * B
    mb.box((0, D / 2, zt - B / 2), (Wt, D, B), M_FRAME_W)
    mb.box((0, D / 2, zb + B / 2), (Wt, D, B), M_FRAME_W)
    for sx in (-1, 1):
        mb.box((sx * (Wt / 2 - B / 2), D / 2, zb + B + Hh / 2), (B, D, Hh), M_FRAME_W)
    mb.box((0, 0.075, zb + B + Hh / 2), (W, 0.02, Hh), M_BACKBLUE, fm={"-y": M_STEEL_DK})
    yb = D - 0.12
    xs = [-W / 2 + 0.08, -W / 4, 0.0, W / 4, W / 2 - 0.08]
    z0, z1 = zb + B, zb + B + Hh
    zm = (z0 + z1) / 2
    for x in xs:
        mb.box((x, yb, zm), (0.1, 0.1, Hh), M_STEEL)
    for z in (z0 + 0.1, zm, z1 - 0.1):
        mb.box((0, yb, z), (W, 0.08, 0.1), M_STEEL)
    for i in range(4):
        xa, xb = xs[i], xs[i + 1]
        for za_, zb_ in ((z0 + 0.1, zm), (zm, z1 - 0.1)):
            mb.bar((xa, yb + 0.03, za_), (xb, yb + 0.03, zb_), 0.04, 0.06, M_STEEL, side=(0, 1, 0))
            mb.bar((xb, yb + 0.03, za_), (xa, yb + 0.03, zb_), 0.04, 0.06, M_STEEL, side=(0, 1, 0))
    for x in xs[::2]:
        for z in (z0 + 0.5, z1 - 0.5):
            mb.box((x, (0.085 + yb) / 2, z), (0.06, yb - 0.085, 0.06), M_STEEL)


def build_billboard_mash():
    it = Item("Billboard_Mashrabiya", 7000, "billboard")
    mb = it.body
    half = math.radians(MB_VANG / 2)
    Wt = MB_AD + 2 * MB_BORDER
    Ht = Wt
    ya = -0.45                                   # front corner of the V (apex) on the column's front face
    A = Vector((0, ya, 0))
    zc = MB_ZB + MB_BORDER + MB_AD / 2
    for s, nm, key in ((-1, "AdFront_L", "E"), (1, "AdFront_R", "F")):
        th = -s * half
        d = Vector((math.cos(th), math.sin(th), 0))
        mid = A + s * d * (Wt / 2)
        M4 = TR(mid.x, mid.y, 0) @ Rz(th)
        st = mb.mark()
        mash_face_local(mb, MB_AD, MB_AD, MB_BORDER, MB_DEPTH, MB_ZB)
        # under-frame beam from the column top towards the outer half of the face
        mb.box((s * 0.9, MB_DEPTH / 2, MB_ZB - 0.15), (Wt - 1.6, 0.25, 0.3), M_STEEL)
        mb.transform_since(st, M4)
        p = MB()
        yad = 0.05
        p.panel((0, yad, zc), MB_AD, MB_AD, "-y", ad_mat(key), M4=M4)
        c = M4 @ Vector((0, yad, zc))
        nrm = (Rz(th) @ Vector((0, -1, 0, 0))).to_3d()
        it.panel_obj(nm, p, (MB_AD, MB_AD), tuple(c), tuple(nrm), "ad")
        # knee brace from the column to the beam
        e = M4 @ Vector((s * 1.6, MB_DEPTH / 2, MB_ZB - 0.3))
        mb.bar((s * 0.2, 0.0, 5.6), e, 0.16, 0.16, M_STEEL, side=(0, 0, 1))
    mb.box((0, ya + MB_DEPTH / 2, MB_ZB + Ht / 2), (0.44, MB_DEPTH, Ht), M_FRAME_W)     # apex closure
    # column: plinth, dark steel core, mashrabiya cladding (alpha cards), corner trims, cap
    cw = MASH_W
    z0c, z1c = 0.4, MB_ZB
    mb.box((0, 0, 0.15), (1.5, 1.5, 0.5), M_FOOT, skip=("-z",))
    mb.box((0, 0, (z0c + z1c) / 2), (0.42, 0.42, z1c - z0c), M_CORE)
    zp = z0c + 0.05
    for j in range(3):
        zc_ = zp + MASH_PH * (j + 0.5)
        for facing, c in (("-y", (0, -cw / 2, zc_)), ("+x", (cw / 2, 0, zc_)), ("+y", (0, cw / 2, zc_)),
                          ("-x", (-cw / 2, 0, zc_))):
            mb.panel(c, cw, MASH_PH, facing, M_MASH)
        if j:
            mb.box((0, 0, zp + MASH_PH * j), (cw + 0.03, cw + 0.03, 0.04), M_MASH_TRIM)
    for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        mb.box((sx * cw / 2, sy * cw / 2, (z0c + z1c) / 2), (0.06, 0.06, z1c - z0c), M_MASH_TRIM)
    mb.box((0, 0, z0c + 0.025), (cw + 0.06, cw + 0.06, 0.05), M_MASH_TRIM)
    mb.box((0, 0, z1c - 0.06), (cw + 0.12, cw + 0.12, 0.12), M_MASH_TRIM)
    it.notes = ("Two %g x %g m ad faces (white %.2f m deep box frames, open steel-braced backs) in a shallow V: the face "
                "planes are %g deg apart (each yawed %g deg), open side to the front, on one %.1f m square column clad "
                "in laser-cut mashrabiya panels (alpha mask) over a dark core. Bottom of the faces at %.1f m."
                % (MB_AD, MB_AD, MB_DEPTH, MB_VANG, MB_VANG / 2, MASH_W, MB_ZB))
    return it.done()


# ================================================================== 5. Billboard_Totem
def build_totem():
    it = Item("Billboard_Totem", 2500, "billboard")
    mb = it.body
    W, D, H, zp = 3.0, 0.7, 7.0, 0.45
    mb.box((0, 0, (zp - 0.1) / 2), (2.7, 0.95, zp + 0.1), M_PLINTH, skip=("-z",))
    mb.box((0, 0, zp + 0.02), (2.82, 1.04, 0.04), M_PLINTH)
    zb = zp + 0.04
    mb.rbox((0, 0, zb + (H - zb) / 2), (W, D, H - zb), 0.1, M_TOTEM, segs=3)
    pw, ph = TOTEM_PW, TOTEM_PH
    pz = zb + 0.32 + ph / 2
    t = 0.06
    for s, nm in ((-1, "AdFront"), (1, "AdBack")):
        yfr = s * D / 2
        yl = yfr + s * 0.02
        mb.box((0, yl, pz + ph / 2 + t / 2), (pw + 2 * t, 0.04, t), M_TOTEM_EDGE)
        mb.box((0, yl, pz - ph / 2 - t / 2), (pw + 2 * t, 0.04, t), M_TOTEM_EDGE)
        for sx in (-1, 1):
            mb.box((sx * (pw / 2 + t / 2), yl, pz), (t, 0.04, ph), M_TOTEM_EDGE)
        p = MB()
        yp = yfr + s * 0.006
        p.panel((0, yp, pz), pw, ph, "-y" if s < 0 else "+y", ad_mat("G"))
        it.panel_obj(nm, p, (pw, ph), (0, yp, pz), (0, s, 0), "ad")
    it.notes = ("Portrait LED/backlit totem %.1f m wide x %.1f m tall x %.1f m deep: dark rounded cabinet on a %.2f m "
                "stone plinth, %.1f x %.1f m writable panels front and back inside a grey bezel."
                % (W, H, D, zp, pw, ph))
    return it.done()


# ================================================================== 6. Rubble_Patch
def build_rubble():
    it = Item("Rubble_Patch", 2000, "debris")
    mb = it.body
    rng = random.Random(77)
    na, nr = 36, 6
    ph = [rng.uniform(0, TAU) for _ in range(6)]
    bumps = [(rng.uniform(-2.2, 2.2), rng.uniform(-0.9, 0.9), rng.uniform(0.35, 0.8), rng.uniform(0.03, 0.08))
             for _ in range(7)]

    def edge_r(a):
        return 1.0 + 0.08 * math.sin(3 * a + ph[0]) + 0.05 * math.sin(5 * a + ph[1]) + 0.03 * math.sin(9 * a + ph[2])

    def mound(x, y):
        h = 0.035 + 0.015 * math.sin(1.3 * x + ph[3]) * math.cos(2.1 * y + ph[4]) + 0.01 * math.sin(2.7 * x + 0.7 * y)
        for bx, by, br, bh in bumps:
            h += bh * math.exp(-((x - bx) ** 2 + (y - by) ** 2) / (br * br))
        return h

    RX, RY = 2.75, 1.38
    bm = mb.bm
    mi = mb.mi(M_RUB)
    centre = bm.verts.new((0.0, 0.0, mound(0, 0)))
    rings = []
    for ri in range(1, nr + 1):
        f = ri / nr
        ring = []
        for ai in range(na):
            a = TAU * ai / na
            e = edge_r(a) * (1 + 0.03 * math.sin(7 * a + ri))
            x, y = RX * f * e * math.cos(a), RY * f * e * math.sin(a)
            if ri == nr:
                z = -0.035
            elif ri == nr - 1:
                z = 0.004 + 0.008 * rng.random()
            else:
                z = mound(x, y) * (1 - 0.55 * f ** 3)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    def addf(vs):
        fc = bm.faces.new(vs)
        fc.material_index = mi
        fc.smooth = True
        fc.normal_update()
        if fc.normal.z < 0:
            fc.normal_flip()
        for l in fc.loops:
            l[mb.uvl].uv = ((l.vert.co.x + RUB_TW / 2) / RUB_TW, (l.vert.co.y + RUB_TH / 2) / RUB_TH)
        mb.fixed_uv.add(fc)

    for ai in range(na):
        addf([centre, rings[0][ai], rings[0][(ai + 1) % na]])
    for ri in range(nr - 1):
        A, B = rings[ri], rings[ri + 1]
        for ai in range(na):
            j = (ai + 1) % na
            addf([A[ai], A[j], B[j], B[ai]])

    def spot(fmax=0.72):
        while True:
            a, f = rng.uniform(0, TAU), math.sqrt(rng.random()) * fmax
            x, y = RX * f * math.cos(a), RY * f * math.sin(a)
            return x, y, mound(x, y) * (1 - 0.55 * f ** 3)

    for _ in range(8):          # broken concrete lumps (irregular, part buried)
        x, y, z = spot()
        s = (rng.uniform(0.18, 0.42), rng.uniform(0.14, 0.32), rng.uniform(0.1, 0.2))
        lump(mb, (x, y, z + s[2] * 0.15), s, M_CONC_BROKEN, rng, rng.uniform(0, TAU))
    for k in range(7):          # flat slab / tile shards lying at an angle
        x, y, z = spot()
        s = (rng.uniform(0.22, 0.5), rng.uniform(0.14, 0.32), rng.uniform(0.022, 0.04))
        rock(mb, (x, y, z + 0.01), s, M_TILE if k in (2, 5) else M_CONC_BROKEN, rng, 0.12, rng.uniform(0, TAU),
             (rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18)))
    for _ in range(14):         # stones
        x, y, z = spot(0.8)
        r = rng.uniform(0.04, 0.12)
        mb.sphere((x, y, z + r * 0.2), r, M_STONE, u=6, v=3, sz=rng.uniform(0.45, 0.7), smooth=False,
                  mtx=Rz(rng.uniform(0, TAU)) @ Matrix.Diagonal((1.0, rng.uniform(0.6, 1.0), 1.0, 1.0)))
    it.notes = ("Flat roadside verge patch (~%.1f x %.1f m, irregular outline sunk 3.5 cm into the ground at the edge): "
                "sand + gravel + broken concrete/tile shards + litter texture, gentle mounds up to ~0.1 m and a few "
                "3D concrete lumps, shards and stones (<= ~0.25 m)." % (2 * RX * 1.12, 2 * RY * 1.12))
    return it.done()


# ================================================================== BUILD ALL
print("BUILDING ...")
for fn in (build_barrier, build_lattice_tower, build_dark_palm, build_billboard_mash, build_totem, build_rubble):
    ITEMS.append(fn())
BY_NAME = {it.name: it for it in ITEMS}
assert [it.name for it in ITEMS] == ITEM_NAMES
print("BUILD_DONE %.1fs" % (time.time() - T_START))


# ================================================================== EXPORT (.glb per item) + JSON
def to_unity(p):
    """Blender (x, y, z) -> Unity local (glTFast mirrors X): (-x, z, -y)"""
    x, y, z = p
    return [round(-x + 0.0, 3), round(z + 0.0, 3), round(-y + 0.0, 3)]


def tri_count(it):
    n = 0
    for c in it.root.children_recursive:
        if c.type == "MESH":
            c.data.calc_loop_triangles()
            n += len(c.data.loop_triangles)
    return n


def bounds(it):
    lo, hi = Vector((1e9, 1e9, 1e9)), Vector((-1e9, -1e9, -1e9))
    for c in it.root.children_recursive:
        if c.type == "MESH":
            for v in c.data.vertices:
                for i in range(3):
                    lo[i] = min(lo[i], v.co[i])
                    hi[i] = max(hi[i], v.co[i])
    return lo, hi


def export_item(it, path):
    for pd in it.panels:
        pd["obj"].name = pd["export"]
    bpy.ops.object.select_all(action="DESELECT")
    it.root.select_set(True)
    for c in it.root.children_recursive:
        c.select_set(True)
    bpy.context.view_layer.objects.active = it.root
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_lights=False, export_cameras=False, export_tangents=it.tangents)
    fsync(path)
    for pd in it.panels:
        pd["obj"].name = pd["export"] + "__" + it.name


print("EXPORTING ...")
stats, jitems = {}, []
for it in ITEMS:
    path = os.path.join(OUT_DIR, it.name + ".glb")
    export_item(it, path)
    OUTPUTS.append(path)
    tris = tri_count(it)
    lo, hi = bounds(it)
    stats[it.name] = {"tris": tris, "budget": it.budget, "size_xyz": [round(hi[i] - lo[i], 2) for i in range(3)]}
    if tris > it.budget:
        print("BUDGET_EXCEEDED", it.name, tris, it.budget)
    ul, uh = to_unity(lo), to_unity(hi)
    entry = {
        "name": it.name,
        "file": it.name + ".glb",
        "kind": it.kind,
        "footprint": [round(hi.x - lo.x, 2), round(hi.y - lo.y, 2)],
        "height": round(hi.z, 2),
        "boundsMin": [min(ul[0], uh[0]), round(lo.z, 3), min(ul[2], uh[2])],
        "boundsMax": [max(ul[0], uh[0]), round(hi.z, 3), max(ul[2], uh[2])],
        "triangles": tris,
        "notes": it.notes,
        "panels": [],
    }
    for pd in it.panels:
        e = {"object": pd["export"], "role": pd["role"], "size": [round(pd["size"][0], 3), round(pd["size"][1], 3)],
             "center": to_unity(pd["center"]), "normal": [round(v, 3) + 0.0 for v in to_unity(pd["normal"])]}
        if pd["color"]:
            e["panelColor"] = srgb_list(pd["color"])
        if pd["text"]:
            e["textColor"] = srgb_list(pd["text"])
        e.update(pd["extra"])
        entry["panels"].append(e)
    jitems.append(entry)

doc = {
    "description": "Heroes of Egypt roadside kit 2 (Cairo highways + Cairo-Ismailia Desert Road, from the user's photos "
                   "in Reference/Roads_IsmailiaRoad). One .glb per item, built by Tools/blender_build_roadside_kit2.py. "
                   "Same schema as roadside_kit.json.",
    "coordinates": "Unity local space of the item root after glTFast import: x = Unity +X (glTFast mirrors Blender X), "
                   "y = up, z = +Z is the FRONT (the side drivers read). Origin = base centre on the ground.",
    "footprint": "[x, z] extent in metres (Unity axes); height in metres.",
    "panels": "Separate child objects (by 'object' name) whose UVs cover 0..1 (u left->right, v bottom->top as seen "
              "from the front of that panel). center = centre of the visible face, normal = facing direction, size = "
              "[width, height] in metres. role 'ad' = swap the base-colour texture.",
    "colors": "sRGB 0..1",
    "items": jitems,
}
with open(OUT_JSON, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1)
fsync(OUT_JSON)
OUTPUTS.append(OUT_JSON)
print("WROTE_JSON", OUT_JSON)
print("EXPORT_DONE %.1fs" % (time.time() - T_START))


# ================================================================== RENDER SETUP
def ph_mat(name, tid, tile, rgb=(0.5, 0.5, 0.5), rough=0.85):
    p = os.path.join(PH, tid, tid + "_diff_2k.jpg")
    img = bpy.data.images.load(p, check_existing=True) if os.path.exists(p) else None
    return mat(name, rgb if img is None else (1, 1, 1), rough, image=img, tile=tile)


world = bpy.data.worlds.new("DesertAfternoon")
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
sun.data.color = (1.0, 0.9, 0.76)
sun.data.angle = math.radians(2)
sun.rotation_euler = (math.radians(52), 0, math.radians(-38))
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
scene.cycles.transparent_max_bounces = 32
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
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        fsync(path)
        print("RENDERED", path, "%.1fs" % (time.time() - t0))
        return True
    except Exception as e:
        print("RENDER_FAILED", path, e)
        return False


M_SAND = ph_mat("Preview_Sand", "sand_01", 6.0, (0.62, 0.5, 0.36))
M_ASPH = ph_mat("Preview_Asphalt", "asphalt_02", 5.0, (0.08, 0.08, 0.09))
M_LINE = mat("Preview_LaneLine", lin("#e9e6dc"), 0.6)
M_LINE_Y = mat("Preview_EdgeLine_Yellow", lin("#e8b520"), 0.6)

INST = [0]


def place(name, loc, rz=0.0, copy=False):
    it = BY_NAME[name]
    if not copy:
        it.root.location = loc
        it.root.rotation_euler = (0, 0, rz)
        return it.root
    INST[0] += 1
    e = bpy.data.objects.new("%s_pv%d" % (name, INST[0]), None)
    scene.collection.objects.link(e)
    for c in it.root.children:
        o = bpy.data.objects.new(c.name + "_pv%d" % INST[0], c.data)
        scene.collection.objects.link(o)
        o.parent = e
    e.location = loc
    e.rotation_euler = (0, 0, rz)
    return e


# ------------------------------------------------------------------ optional per-item check renders
if CHECK and not NORENDER:
    os.makedirs(CHECK, exist_ok=True)
    gnd = MB()
    gnd.face([(-200, -200, -0.003), (200, -200, -0.003), (200, 200, -0.003), (-200, 200, -0.003)], M_SAND, out=(0, 0, 1))
    gob = gnd.finish("Check_Ground")
    extra = []
    for it in ITEMS:
        if CHECK_ONLY and it.name not in CHECK_ONLY:
            continue
        for o in ITEMS:
            hide = o is not it
            o.root.hide_render = hide
            for c in o.root.children_recursive:
                c.hide_render = hide
        for e in extra:
            e.hide_render = True
            for c in e.children:
                c.hide_render = True
        lo, hi = bounds(it)
        c = (lo + hi) / 2
        r = max((hi - lo).length / 2, 0.5)
        if it.name == "ConcreteBarrier_Tall":      # a short run of three to show the seams
            for k in (-1, 1):
                ee = place(it.name, (k * BAR_PITCH, 0, 0), copy=True)
                extra.append(ee)
            aim((-2.2, -4.8, 1.9), (0.3, 0, 0.8), 30)
            render(os.path.join(CHECK, it.name + ".png"), 1000, 700, 16)
            aim((1.9, -1.6, 1.75), (1.25, 0, 1.25), 30)
            render(os.path.join(CHECK, it.name + "_seam.png"), 900, 700, 16)
            for ee in extra:
                ee.hide_render = True
                for ch in ee.children:
                    ch.hide_render = True
            continue
        d = Vector((-0.5, -1.0, 0.32)).normalized()
        aim(c + d * r * 2.6, c, 35)
        render(os.path.join(CHECK, it.name + ".png"), 900, 900, 16)
        if it.kind in ("billboard", "palm", "tower"):
            d2 = Vector((0.75, 0.9, 0.4)).normalized()
            aim(c + d2 * r * 2.6, c, 35)
            render(os.path.join(CHECK, it.name + "_back.png"), 900, 900, 16)
        if it.name == "Rubble_Patch":              # driver's-eye close-up
            aim((0.8, -5.2, 1.5), (0.2, 0.0, 0.0), 30)
            render(os.path.join(CHECK, it.name + "_close.png"), 1000, 700, 16)
        if it.name == "Billboard_Mashrabiya":      # close-up of the clad column
            aim((-1.6, -4.2, 2.2), (0, 0, 3.4), 35)
            render(os.path.join(CHECK, it.name + "_column.png"), 700, 900, 16)
        if it.kind in ("palm", "tower"):           # close-up of the top
            tgt = Vector((0, 0, hi.z - 4.0))
            aim(tgt + Vector((-5.0, -9.0, -1.5)), tgt, 35)
            render(os.path.join(CHECK, it.name + "_top.png"), 900, 900, 16)
    for o in ITEMS:
        o.root.hide_render = False
        for c in o.root.children_recursive:
            c.hide_render = False
    for e in extra:
        for ch in list(e.children):
            bpy.data.objects.remove(ch, do_unlink=True)
        bpy.data.objects.remove(e, do_unlink=True)
    bpy.data.objects.remove(gob)

# ------------------------------------------------------------------ preview scene: everything beside a highway
env = MB()
env.face([(-300, -200, -0.004), (300, -200, -0.004), (300, 300, -0.004), (-300, 300, -0.004)], M_SAND, out=(0, 0, 1))
RY0, RY1 = -18.0, -6.4
env.face([(-300, RY0, 0.0), (300, RY0, 0.0), (300, RY1, 0.0), (-300, RY1, 0.0)], M_ASPH, out=(0, 0, 1))
for x in range(-290, 290, 9):
    for yl in (-14.3, -10.3):
        env.face([(x, yl - 0.07, 0.004), (x + 4.5, yl - 0.07, 0.004), (x + 4.5, yl + 0.07, 0.004),
                  (x, yl + 0.07, 0.004)], M_LINE, out=(0, 0, 1))
env.face([(-300, RY1 - 0.43, 0.004), (300, RY1 - 0.43, 0.004), (300, RY1 - 0.27, 0.004), (-300, RY1 - 0.27, 0.004)],
         M_LINE_Y, out=(0, 0, 1))
env.finish("Preview_Environment")

BAR_Y = -3.2
k = 0
for i in range(-9, 10):
    place("ConcreteBarrier_Tall", (i * BAR_PITCH, BAR_Y, 0.0), copy=k > 0)
    k += 1
place("Rubble_Patch", (-3.0, -4.9, 0.0), math.radians(4))
place("Rubble_Patch", (7.0, -4.95, 0.0), math.radians(181), copy=True)
place("Billboard_Totem", (-4.0, 4.5, 0.0))
place("LatticeCellTower", (-14.0, 22.0, 0.0), math.radians(12))
place("Monopole_PalmTower_Dark", (3.5, 25.0, 0.0), math.radians(-10))
place("Billboard_Mashrabiya", (15.5, 10.0, 0.0), math.radians(8))

if not NORENDER:
    aim((1.0, -33.0, 3.6), (1.0, 12.0, 10.5), 24)
    if render(PREVIEW, 2400, 1350, 32):
        OUTPUTS.append(PREVIEW)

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
            info["images"] = len(gj.get("images", []))
            info["mask_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "MASK")
            info["blend_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "BLEND")
            info["normal_mats"] = sorted(m["name"] for m in gj.get("materials", []) if "normalTexture" in m)
            info["tangents"] = any("TANGENT" in pr.get("attributes", {}) for me in gj.get("meshes", [])
                                   for pr in me.get("primitives", []))
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok, "%.1fs" % (time.time() - T_START))
