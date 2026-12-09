"""Build a kit of EGYPTIAN ROADSIDE FURNITURE for Heroes of Egypt (real Cairo streets + Cairo-Ismailia Desert Road).

Run headless (re-runnable, overwrites its outputs):
  blender --background --factory-startup --python blender_build_roadside_kit.py -- [project_root] [--norender]
          [--check=<dir>]   (optional extra per-item inspection renders written to <dir>)

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/Roadside/<Item>.glb         one item per file, real metres
  HeroesOfEgypt/Assets/_Project/Art/Roadside/roadside_kit.json  sizes + writable panels (Unity coords)
  Blender/preview_roadside_kit.png, Blender/preview_palm_tower.png   Cycles CPU previews

Orientation / origin (every item):
  The FRONT (the face drivers read) faces Blender -Y (= Unity +Z after glTFast). Origin = base centre on the ground
  (GasStation_Egypt: centre of the forecourt's street edge; the station extends to +Y = Unity -Z).
Hierarchy in each .glb:  <Item> (empty) -> <Item>_Body (all fixed geometry, several materials)
                                        -> writable / swappable panels as separate objects with UVs 0..1
                                           (AdFront, AdBack, SignPanel_0.., PlateFace, Banner_L, CanopySign_Front ...)
Materials: Principled BSDF only (base colour / metallic / roughness / emission / alpha + packed numpy PNG textures,
palm bark also a normal map), one UV set. Palm fronds are alpha-MASK cards (double sided).
No text and no real logos anywhere in the textures.
"""
import bpy, bmesh, math, os, sys, json, struct, random
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
CHECK = next((a.split("=", 1)[1] for a in argv if a.startswith("--check=")), None)
CHECK_ONLY = next((a.split("=", 1)[1].split(",") for a in argv if a.startswith("--checkonly=")), None)
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Roadside")
OUT_JSON = os.path.join(OUT_DIR, "roadside_kit.json")
PREVIEW_KIT = os.path.join(ROOT, "Blender", "preview_roadside_kit.png")
PREVIEW_PALM = os.path.join(ROOT, "Blender", "preview_palm_tower.png")
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")
os.makedirs(OUT_DIR, exist_ok=True)

random.seed(2014)
RNG = np.random.default_rng(2014)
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


# ------------------------------------------------------------------ colour helpers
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


# ------------------------------------------------------------------ textures (numpy, sRGB, row 0 = top of image)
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


def grime(img, amt=0.08, c=8):
    H, W = img.shape[:2]
    n = vnoise(H, W, c) * 0.6 + vnoise(H, W, c * 4) * 0.4
    return img * (1 - amt + amt * 1.4 * n)[..., None]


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

    def ring(self, cx, cy, r0, r1, c):
        w = self.win(cx - r1, cy - r1, cx + r1, cy + r1)
        if w:
            sl, X, Y = w
            d2 = (X - cx) ** 2 + (Y - cy) ** 2
            self.put(sl, (d2 <= r1 * r1) & (d2 >= r0 * r0), c)

    def rrect(self, x0, y0, x1, y1, r, c):
        w = self.win(x0, y0, x1, y1)
        if w:
            sl, X, Y = w
            self.put(sl, _rr_mask(X, Y, x0, y0, x1, y1, r), c)

    def rect(self, x0, y0, x1, y1, c):
        self.rrect(x0, y0, x1, y1, 1e-6, c)

    def rrect_ring(self, x0, y0, x1, y1, r, t, c):
        w = self.win(x0, y0, x1, y1)
        if w:
            sl, X, Y = w
            m = _rr_mask(X, Y, x0, y0, x1, y1, r) & ~_rr_mask(X, Y, x0 + t, y0 + t, x1 - t, y1 - t, max(r - t, 0.002))
            self.put(sl, m, c)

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

    def shade(self, f):
        self.img *= f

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


def ell_pts(cx, cy, rx, ry, n=40):
    return [(cx + rx * math.cos(TAU * k / n), cy + ry * math.sin(TAU * k / n)) for k in range(n)]


# --- generic surfaces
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


def tex_render(base, res=256, seed=14):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= (0.93 + 0.09 * fbm(res, res, (4, 8, 32, 64), (0.3, 0.3, 0.2, 0.2), rng))[..., None]
    st = vnoise(res, res, 5, rng)
    img *= (1 - 0.08 * np.clip((st - 0.55) * 3, 0, 1))[..., None]
    return img


def tex_grating(res=128, tile=0.5):
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32) + 0.5
    X, Y = xx / res * tile, yy / res * tile
    img = np.ones((res, res, 3), np.float32) * hexc("#26282a")
    bars = (X % (tile / 16)) < 0.007
    cross = (Y % (tile / 5)) < 0.008
    img[bars | cross] = hexc("#8c9093")
    return img


def tex_paving(res=512, tile=4.0, seed=15):
    """forecourt interlock pavers 20 x 10 cm (running bond), dark stripe bands 0.65 m every 2 m (along X)"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32) + 0.5
    X, Y = xx / res * tile, yy / res * tile
    row = np.floor(Y / 0.1).astype(int)
    off = (row % 2) * 0.1
    ci = np.floor((X + off) / 0.2).astype(int)
    jx = ((X + off) % 0.2) < 0.009
    jy = (Y % 0.1) < 0.009
    stripe = (Y % 2.0) >= 1.35
    img = np.where(stripe[..., None], hexc("#85807a"), hexc("#bfbab0")).astype(np.float32)
    rnd = rng.uniform(0.93, 1.07, (64, 64))
    img *= rnd[row % 64, ci % 64][..., None]
    img[jx | jy] *= 0.7
    img = grime(img, 0.14, 8)
    # oil stains
    n = vnoise(res, res, 12, rng)
    img *= (1 - 0.22 * np.clip((n - 0.72) * 5, 0, 1))[..., None]
    return img


def tex_goods(res=256, seed=16):
    """shop shelves full of colourful packets (inside the station shop)"""
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc("#e4e2dc")
    pal = ["#d62828", "#f77f00", "#fcbf49", "#2a9d8f", "#264653", "#e9c46a", "#3a86ff", "#8338ec", "#ffffff",
           "#06d6a0", "#ef476f", "#1d3557"]
    rows = 4
    rh = res // rows
    for r in range(rows):
        y0 = r * rh
        img[y0 + rh - 10:y0 + rh] = hexc("#b9bcbf")
        x = 2
        while x < res - 4:
            w = int(rng.integers(8, 26))
            h = int(rng.integers(int(rh * 0.45), int(rh * 0.85)))
            c = hexc(pal[int(rng.integers(len(pal)))]) * rng.uniform(0.8, 1.05)
            img[y0 + rh - 10 - h:y0 + rh - 10, x:min(res, x + w - 2)] = c
            x += w
    return img


# --- billboard ads (generic, bold colour blocks, no text, no logos) on a 3 x 1 metric canvas
def tex_ad(kind):
    cv = Canvas(1024, 512, 3.0, 1.0, "#ffffff", ss=2)
    if kind == "A":     # orange soft-drink style
        cv.vgrad("#ff6a00", "#ffc928")
        cv.disk(2.3, 0.42, 0.46, "#fff3d1")
        cv.poly([(0, 0.80), (3.0, 0.50), (3.0, 0.64), (0, 0.94)], "#ffffff")
        cv.poly([(0, 0.94), (3.0, 0.64), (3.0, 1.0), (0, 1.0)], "#d7261e")
        cv.poly([(2.17, 0.36), (2.45, 0.36), (2.40, 0.20), (2.22, 0.20)], "#0f3d8c")
        cv.rrect(2.12, 0.33, 2.50, 0.97, 0.08, "#0f3d8c")
        cv.rrect(2.255, 0.07, 2.365, 0.22, 0.015, "#0f3d8c")
        cv.rrect(2.245, 0.035, 2.375, 0.09, 0.012, "#d7261e")
        cv.rect(2.12, 0.55, 2.50, 0.75, "#ffffff")
        cv.disk(2.31, 0.65, 0.075, "#d7261e")
        cv.rrect(2.165, 0.40, 2.205, 0.92, 0.02, "#5b8fe2")
        for x, y, r in [(1.84, 0.30, 0.05), (1.95, 0.17, 0.03), (2.70, 0.24, 0.045), (2.80, 0.41, 0.03),
                        (1.80, 0.56, 0.035), (2.74, 0.76, 0.04), (2.62, 0.12, 0.025)]:
            cv.disk(x, y, r, "#ffffff")
        cv.rrect(0.18, 0.15, 1.58, 0.40, 0.05, "#0f3d8c")
        cv.rrect(0.18, 0.48, 1.18, 0.58, 0.04, "#ffffff")
        cv.rrect(0.18, 0.64, 0.86, 0.72, 0.04, "#0f3d8c")
    elif kind == "B":   # telecom style
        cv.vgrad("#0bb5b0", "#0a3f7f")
        Ys = np.linspace(0, 3.0, 60)
        cv.poly([(x, 0.62 + 0.08 * math.sin(x * 2.4)) for x in Ys] + [(3.0, 1.0), (0, 1.0)], "#ffffff")
        cv.poly([(x, 0.70 + 0.07 * math.sin(x * 2.4 + 0.8)) for x in Ys] + [(3.0, 1.0), (0, 1.0)], "#e6007e")
        cv.disk(0.55, 0.42, 0.36, "#ffd400")
        cv.disk(0.55, 0.42, 0.22, "#e6007e")
        cv.rrect(2.20, 0.10, 2.64, 0.94, 0.06, "#18181c")
        cv.rrect(2.24, 0.17, 2.60, 0.86, 0.03, "#36c3ff")
        cv.rrect(2.27, 0.22, 2.57, 0.36, 0.02, "#ffffff")
        for i in range(3):
            for j in range(3):
                cv.rrect(2.28 + i * 0.1, 0.42 + j * 0.12, 2.35 + i * 0.1, 0.5 + j * 0.12, 0.012,
                         ["#ffd400", "#e6007e", "#ffffff"][(i + j) % 3])
        cv.rrect(1.02, 0.18, 2.02, 0.36, 0.04, "#ffd400")
        cv.rrect(1.02, 0.44, 1.72, 0.52, 0.03, "#ffffff")
        for k in range(7):
            cv.disk(1.1 + k * 0.13, 0.03 + 0.06 * (k % 2) + 0.05, 0.02, "#ffffff")
    elif kind == "C":   # real-estate / compound style
        cv.vgrad("#6fbfee", "#e2f4ff", 0.0, 0.75)
        rng = random.Random(4)
        x = 1.15
        while x < 2.95:
            w = rng.uniform(0.16, 0.30)
            top = rng.uniform(0.12, 0.45)
            c = ["#f2e6cf", "#e2cfa8", "#ffffff", "#d9c19a"][rng.randrange(4)]
            cv.rect(x, top, x + w, 0.80, c)
            yy = top + 0.05
            while yy < 0.74:
                xx = x + 0.03
                while xx < x + w - 0.05:
                    cv.rect(xx, yy, xx + 0.035, yy + 0.04, "#5f87a6")
                    xx += 0.06
                yy += 0.08
            x += w + rng.uniform(0.02, 0.06)
        cv.poly([(0, 0.78), (3.0, 0.76), (3.0, 1.0), (0, 1.0)], "#e3c589")
        for px_, s in ((1.05, 1.0), (2.95, 0.8), (1.9, 0.7)):
            cv.rect(px_ - 0.012 * s, 0.55, px_ + 0.012 * s, 0.82, "#7a5532")
            for k in range(7):
                a = -0.3 + k * 0.6
                cv.ellipse(px_ + 0.11 * s * math.cos(a), 0.53 - 0.05 * s * abs(math.sin(a)), 0.1 * s, 0.035 * s, "#2f7d32")
        cv.rect(0, 0.88, 3.0, 0.95, "#c9a227")
        cv.rrect(0.15, 0.12, 1.0, 0.32, 0.03, "#0d3b66")
        cv.rrect(0.15, 0.40, 0.85, 0.48, 0.03, "#c9a227")
        cv.rrect(0.15, 0.54, 0.65, 0.61, 0.03, "#0d3b66")
    else:               # "D": food style
        cv.vgrad("#e63027", "#a51d17")
        cv.disk(0.95, 0.52, 0.46, "#fcbf49")
        cv.ellipse(0.95, 0.47, 0.34, 0.22, "#e09f3e")
        cv.rect(0.6, 0.47, 1.3, 0.56, "#fcbf49")
        cv.poly([(0.58 + 0.06 * k, 0.56 + (0.03 if k % 2 else 0.0)) for k in range(13)] + [(1.32, 0.62), (0.58, 0.62)],
                "#4caf50")
        cv.rrect(0.6, 0.60, 1.3, 0.70, 0.04, "#5b2a14")
        cv.poly([(0.62, 0.60), (1.28, 0.60), (1.18, 0.66), (0.72, 0.66)], "#ffd23f")
        cv.rrect(0.63, 0.70, 1.27, 0.79, 0.045, "#e09f3e")
        for x, y in [(0.8, 0.36), (0.95, 0.33), (1.1, 0.37), (0.88, 0.41), (1.03, 0.42)]:
            cv.ellipse(x, y, 0.018, 0.01, "#fff4d6")
        cv.rrect(1.75, 0.16, 2.85, 0.40, 0.05, "#ffffff")
        cv.rrect(1.75, 0.48, 2.50, 0.58, 0.04, "#fcbf49")
        cv.disk(2.62, 0.78, 0.15, "#ffffff")
        cv.disk(2.62, 0.78, 0.115, "#fcbf49")
        cv.rect(0, 0.93, 3.0, 1.0, "#fcbf49")
    img, _ = cv.out()
    return grime(img, 0.04, 6)


# --- signs
SIGN_BLUE = "#1554a3"


def tex_sign_panel(w, h, bg=SIGN_BLUE, fg="#ffffff", border=0.06, inset=0.035, rad=0.15):
    """Egyptian guide-sign blank: blue face, white border band with rounded corners (constant width in metres)"""
    W = 512 if w >= h else 256
    H = 512 if h > w else 256
    cv = Canvas(W, H, w, h, bg, ss=2)
    cv.rrect_ring(inset, inset, w - inset, h - inset, rad, border, fg)
    img, _ = cv.out()
    return grime(img, 0.05, 4)


def digit_strokes(d):
    """stroke font in a unit box (x right, y down); returns list of (polyline, closed)"""
    if d == "0":
        return [(ell_pts(0.5, 0.5, 0.36, 0.45, 40), True)]
    if d == "8":
        return [(ell_pts(0.5, 0.265, 0.29, 0.215, 32), True), (ell_pts(0.5, 0.72, 0.35, 0.255, 36), True)]
    if d == "7":
        return [([(0.1, 0.05), (0.9, 0.05), (0.42, 0.96)], False)]
    if d in "69":
        loop = ell_pts(0.5, 0.675, 0.35, 0.29, 36)
        tail = [tuple(p) for p in spline([(0.15, 0.66), (0.17, 0.40), (0.30, 0.15), (0.50, 0.05), (0.68, 0.06),
                                          (0.82, 0.15)], 4)]
        tail = [(p[0], p[1]) for p in tail]
        if d == "9":
            loop = [(1 - x, 1 - y) for x, y in loop]
            tail = [(1 - x, 1 - y) for x, y in tail]
        return [(loop, True), (tail, False)]
    return []


def draw_number(cv, txt, x0, y0, hd, c, stroke=0.075):
    wd = 0.6 * hd
    for i, d in enumerate(txt):
        ox = x0 + i * (wd + 0.16 * hd)
        for pl, closed in digit_strokes(d):
            cv.stroke([(ox + u * wd, y0 + v * hd) for u, v in pl], stroke * hd, c, closed)


def pictogram(cv, kind, x0, y0, w, h, fg, bg):
    """white vehicle silhouettes (side view, facing left) in the box x0..x0+w, y0..y0+h"""
    T = lambda u, v: (x0 + u * w, y0 + v * h)
    P = lambda pts: [T(u, v) for u, v in pts]

    def wheel(u, v, r):
        cv.ellipse(*T(u, v), r * h * 1.25, r * h * 1.25, bg)
        cv.ellipse(*T(u, v), r * h, r * h, fg)
        cv.ellipse(*T(u, v), r * h * 0.35, r * h * 0.35, bg)

    if kind == "car":
        cv.poly(P([(0.02, 0.74), (0.02, 0.56), (0.10, 0.48), (0.28, 0.44), (0.38, 0.22), (0.68, 0.20), (0.80, 0.42),
                   (0.97, 0.47), (0.99, 0.74)]), fg)
        cv.poly(P([(0.41, 0.27), (0.53, 0.26), (0.53, 0.42), (0.33, 0.43)]), bg)
        cv.poly(P([(0.57, 0.26), (0.66, 0.26), (0.75, 0.42), (0.57, 0.42)]), bg)
        wheel(0.24, 0.74, 0.12)
        wheel(0.80, 0.74, 0.12)
    elif kind == "bus":
        cv.rrect(*T(0.02, 0.12), *T(0.98, 0.74), 0.06 * h, fg)
        for k in range(6):
            cv.rect(*T(0.17 + k * 0.135, 0.22), *T(0.27 + k * 0.135, 0.42), bg)
        cv.poly(P([(0.04, 0.22), (0.12, 0.22), (0.12, 0.45), (0.04, 0.45)]), bg)
        wheel(0.22, 0.74, 0.11)
        wheel(0.80, 0.74, 0.11)
    elif kind == "van":
        cv.poly(P([(0.03, 0.74), (0.03, 0.42), (0.16, 0.18), (0.88, 0.16), (0.97, 0.22), (0.98, 0.74)]), fg)
        cv.poly(P([(0.09, 0.42), (0.18, 0.24), (0.30, 0.24), (0.30, 0.42)]), bg)
        cv.rect(*T(0.35, 0.24), *T(0.55, 0.42), bg)
        cv.rect(*T(0.60, 0.24), *T(0.82, 0.42), bg)
        wheel(0.22, 0.74, 0.11)
        wheel(0.80, 0.74, 0.11)
    else:   # truck
        cv.poly(P([(0.02, 0.74), (0.02, 0.44), (0.07, 0.24), (0.27, 0.24), (0.27, 0.74)]), fg)
        cv.poly(P([(0.07, 0.30), (0.22, 0.30), (0.22, 0.45), (0.05, 0.45)]), bg)
        cv.rect(*T(0.30, 0.08), *T(0.99, 0.66), fg)
        cv.rect(*T(0.25, 0.66), *T(0.99, 0.72), fg)
        wheel(0.15, 0.76, 0.10)
        wheel(0.66, 0.76, 0.10)
        wheel(0.86, 0.76, 0.10)


def tex_speed_board(w=1.3, h=2.3):
    cv = Canvas(512, 1024, w, h, SIGN_BLUE, ss=2)
    cv.rrect_ring(0.03, 0.03, w - 0.03, h - 0.03, 0.08, 0.04, "#ffffff")
    rows = [("car", "90"), ("bus", "80"), ("van", "70"), ("truck", "60")]
    top, rh = 0.11, (h - 0.22) / 4
    for r, (veh, num) in enumerate(rows):
        y0 = top + r * rh
        if r > 0:
            cv.rect(0.12, y0 - 0.008, w - 0.12, y0 + 0.008, "#ffffff")
        pictogram(cv, veh, 0.12, y0 + rh * 0.18, 0.60, rh * 0.64, "#ffffff", SIGN_BLUE)
        hd = rh * 0.58
        draw_number(cv, num, 0.79, y0 + (rh - hd) / 2, hd, "#ffffff", 0.085)
    img, _ = cv.out()
    return grime(img, 0.05, 4)


def tex_street_plate(w=0.70, h=0.35):
    cv = Canvas(512, 256, w, h, "#16357d", ss=2)
    cv.vgrad("#1b3d8a", "#132f70")
    cv.rrect_ring(0.018, 0.018, w - 0.018, h - 0.018, 0.04, 0.012, "#f4f4f0")
    img, _ = cv.out()
    return grime(img, 0.06, 4)


def eagle(cv, cx, cy, s, gold="#c09300"):
    """simplified Eagle of Saladin (gold) - local units u right / v up, scaled by s metres"""
    T = lambda u, v: (cx + u * s, cy - v * s)
    P = lambda pts: [T(u, v) for u, v in pts]
    wing = [(-0.26, 0.30), (-0.55, 0.52), (-0.86, 0.80), (-0.98, 0.62), (-0.80, 0.52), (-0.98, 0.40),
            (-0.80, 0.30), (-0.96, 0.14), (-0.74, 0.08), (-0.86, -0.10), (-0.60, -0.10), (-0.58, -0.30),
            (-0.30, -0.22)]
    cv.poly(P(wing), gold)
    cv.poly(P([(-u, v) for u, v in wing]), gold)
    cv.poly(P([(-0.30, 0.36), (0.30, 0.36), (0.30, -0.22), (0.0, -0.56), (-0.30, -0.22)]), gold)
    cv.rect(*T(-0.09, 0.50), *T(0.09, 0.34), gold)
    cv.ellipse(*T(0.0, 0.58), 0.13 * s, 0.12 * s, gold)
    cv.poly(P([(-0.10, 0.62), (-0.30, 0.55), (-0.08, 0.50)]), gold)
    # shield in the flag colours (vertical red / white / black)
    sh = [(-0.20, 0.26), (0.20, 0.26), (0.20, -0.18), (0.0, -0.42), (-0.20, -0.18)]
    cv.poly(P(sh), "#ffffff")
    cv.poly(P([(-0.20, 0.26), (-0.067, 0.26), (-0.067, -0.33), (-0.20, -0.18)]), "#ce1126")
    cv.poly(P([(0.067, 0.26), (0.20, 0.26), (0.20, -0.18), (0.067, -0.33)]), "#1a1a1a")
    # tail + scroll
    cv.poly(P([(-0.16, -0.50), (0.16, -0.50), (0.24, -0.70), (-0.24, -0.70)]), gold)
    cv.rrect(*T(-0.62, -0.70), *T(0.62, -0.86), 0.04 * s, gold)


def tex_banner(w=0.75, h=2.3):
    """'Tahya Misr' style vertical lamp-post banner: Egypt-flag stripes + gold eagle, no text"""
    cv = Canvas(256, 768, w, h, "#ffffff", ss=2)
    third = h / 3
    cv.rect(0, 0, w, third, "#ce1126")
    cv.rect(0, 2 * third, w, h, "#141414")
    cv.rect(0, 0, w, 0.05, "#9e0d1d")
    cv.rect(0, h - 0.05, w, h, "#050505")
    eagle(cv, w / 2, h / 2 + 0.02, 0.30)
    # thin gold edge lines
    cv.rect(0, third - 0.012, w, third, "#c09300")
    cv.rect(0, 2 * third, w, 2 * third + 0.012, "#c09300")
    img, _ = cv.out()
    return grime(img, 0.04, 4)


def tex_price_panel(w=2.2, h=4.4, rows=4):
    cv = Canvas(256, 512, w, h, "#f6f6f3", ss=2)
    for k in range(1, rows):
        y = h * k / rows
        cv.rect(0.1, y - 0.012, w - 0.1, y + 0.012, "#c9c9c4")
    img, _ = cv.out()
    return grime(img, 0.03, 4)


# --- palm cell tower
def tex_bark(res=512, nd=4, dark="#3b2e22", mid="#7a634c", light="#a68d6e", seed=3):
    """criss-cross diamond leaf-base pattern of a (fake) date-palm trunk; returns (colour, normal)"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32) + 0.5
    dw = res / nd
    a = xx / dw + yy / dw
    b = xx / dw - yy / dw
    fa, fb = a - np.floor(a), b - np.floor(b)
    e = np.minimum(np.minimum(fa, 1 - fa), np.minimum(fb, 1 - fb)) * 2.0      # 0 at groove .. 1 at centre
    dy = fa - fb                                                                # -1 top .. +1 bottom of a diamond
    ia, ib = np.floor(a).astype(int) % nd, np.floor(b).astype(int) % nd
    tone = rng.uniform(0.82, 1.16, (nd, nd))[ia, ib]
    plate = np.clip(e / 0.18, 0, 1) ** 0.6
    lip = np.exp(-((dy + 0.62) / 0.16) ** 2) * (e > 0.04)                    # raised upper lip of each scar
    shade = 1.0 - 0.38 * np.clip(dy, 0, 1) ** 1.3 + 0.18 * lip
    fib = vnoise(res, res, 128, rng) * 0.5 + vnoise(res, res, 64, rng) * 0.3 + vnoise(res, res, 16, rng) * 0.2
    img = (hexc(dark) * (1 - plate)[..., None] + (hexc(mid) * tone[..., None]) * plate[..., None])
    img = img * shade[..., None]
    img = img * (1 - 0.5 * lip[..., None]) + hexc(light) * (0.5 * lip[..., None]) * tone[..., None]
    img *= (0.82 + 0.3 * fib)[..., None]
    h = plate * (0.7 + 0.3 * (1 - np.clip(dy, 0, 1))) + 0.3 * lip + 0.12 * (fib - 0.5)
    dxh = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dyh = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    k = 3.0 * res / 512.0 * 4 / nd          # ~15-20 deg max tilt at the grooves
    nx, ny, nz = -dxh * k, dyh * k, np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nrm = np.stack([nx / ln, ny / ln, nz / ln], -1) * 0.5 + 0.5
    print("BARK_NORMAL_MIN_Z", round(float((nz / ln).min()), 3), "MEAN_Z", round(float((nz / ln).mean()), 3))
    return np.clip(img, 0, 1), nrm


def tex_frond(W=1024, H=128, n=96, seed=5):
    """one side of a date-palm frond: u = along the frond (base -> tip), v = rachis (bottom) -> leaflet tips (top).
    Leaflets point toward the tip. RGBA, alpha-cut."""
    rng = np.random.default_rng(seed)
    cv = Canvas(W, H, 1.0, 1.0, "#4f6b2c", ss=2, alpha=True)
    for i in range(n):
        u0 = (i + rng.uniform(-0.3, 0.3)) / n
        L = rng.uniform(0.80, 1.0)
        if rng.random() < 0.06:
            L *= rng.uniform(0.45, 0.75)
        du = 0.09 * L
        t0 = rng.uniform(0.0021, 0.0029)
        c = hexc("#3e5c22") * (1 - rng.random()) + hexc("#7b9640") * rng.random()
        c = c * rng.uniform(0.85, 1.1)
        um, vm = u0 + du * 0.45 + 0.003, 1 - L * 0.5
        cv.poly([(u0 - t0, 1.0), (um - t0 * 0.9, vm), (u0 + du, 1 - L), (um + t0 * 0.9, vm), (u0 + t0, 1.0)], c)
    cv.rect(0, 0.955, 1.0, 1.0, "#8a8c4a")
    rows = (np.arange(cv.Hp) + 0.5) / cv.Hp
    cv.img *= (0.78 + 0.3 * (1 - rows))[:, None, None]
    img, a = cv.out()
    mean = img[a > 0.5].mean(axis=0) if (a > 0.5).any() else hexc("#4f6b2c")
    img[a < 0.5] = mean
    return img, a


def tex_dates(res=128, seed=6):
    rng = np.random.default_rng(seed)
    cv = Canvas(res, res, 1.0, 1.0, "#3a1d0b", ss=2)
    for _ in range(70):
        x, y = rng.uniform(0, 1), rng.uniform(0, 1)
        c = ["#c8641e", "#a8401a", "#d9822b", "#b5521c", "#e0a030"][int(rng.integers(5))]
        rx, ry = rng.uniform(0.045, 0.06), rng.uniform(0.07, 0.09)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                cv.ellipse(x + ox, y + oy, rx, ry, c)
                cv.ellipse(x + ox - rx * 0.3, y + oy - ry * 0.35, rx * 0.3, ry * 0.25, "#f0c070")
    img, _ = cv.out()
    return img


# ------------------------------------------------------------------ images + materials (Principled BSDF only)
print("TEXTURES ...")
BARK_C, BARK_N = tex_bark()
BOOT_C, BOOT_N = tex_bark(res=256, nd=3, dark="#35281c", mid="#6f5840", light="#957a5c", seed=8)
print("BARK_MEAN_SRGB", [round(float(v), 3) for v in BARK_C.reshape(-1, 3).mean(0)])
FROND_C, FROND_A = tex_frond()
IM = {
    "concrete": make_image("tx_concrete_sandgrey", tex_concrete("#b5ad9b")),
    "concrete_dk": make_image("tx_concrete_footing", tex_concrete("#9d978b", seed=21)),
    "paint_y": make_image("tx_paint_yellow_worn", tex_paint("#f0b400")),
    "paint_k": make_image("tx_paint_black_worn", tex_paint("#1c1c1c", chip=0.07, seed=22)),
    "galv": make_image("tx_steel_galvanised", tex_galv()),
    "sheet": make_image("tx_billboard_back_sheet", tex_sheet_panels()),
    "grating": make_image("tx_steel_grating", tex_grating()),
    "render_w": make_image("tx_render_white", tex_render("#efeee9")),
    "paving": make_image("tx_forecourt_pavers", tex_paving()),
    "goods": make_image("tx_shop_goods", tex_goods()),
    "ad_A": make_image("tx_ad_default_A", tex_ad("A")),
    "ad_B": make_image("tx_ad_default_B", tex_ad("B")),
    "ad_C": make_image("tx_ad_default_C", tex_ad("C")),
    "ad_D": make_image("tx_ad_default_D", tex_ad("D")),
    "speed": make_image("tx_speed_board_eg", tex_speed_board()),
    "plate": make_image("tx_street_plate_blank", tex_street_plate()),
    "banner": make_image("tx_banner_tahya_misr", tex_banner()),
    "prices": make_image("tx_price_panel_blank", tex_price_panel()),
    "bark": make_image("tx_palm_bark", BARK_C),
    "bark_n": make_image("tx_palm_bark_normal", BARK_N, noncolor=True),
    "boot": make_image("tx_palm_leafbase", BOOT_C),
    "boot_n": make_image("tx_palm_leafbase_normal", BOOT_N, noncolor=True),
    "frond": make_image("tx_palm_frond", FROND_C, FROND_A),
    "dates": make_image("tx_palm_dates", tex_dates()),
}
SIGN_IM = {}


def sign_image(w, h):
    k = (round(w, 2), round(h, 2))
    if k not in SIGN_IM:
        SIGN_IM[k] = make_image("tx_sign_blue_%gx%g" % k, tex_sign_panel(w, h))
    return SIGN_IM[k]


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


M_CONC = tmat("Concrete_SandGrey", "concrete", 0.9, tile=2.0)
M_FOOT = tmat("Concrete_Footing", "concrete_dk", 0.92, tile=1.5)
M_PY = tmat("Paint_Yellow_Worn", "paint_y", 0.75, tile=1.0)
M_PK = tmat("Paint_Black_Worn", "paint_k", 0.7, tile=1.0)
M_GALV = tmat("Steel_Galvanised", "galv", 0.42, tile=2.0, metal=0.75)
M_GRATE = tmat("Steel_Grating", "grating", 0.6, tile=0.5, metal=0.5)
M_BACKSHEET = tmat("Billboard_Back_Sheet", "sheet", 0.55, tile=2.0, metal=0.3)
M_RENDER = tmat("Render_White", "render_w", 0.88, tile=2.0)
M_PAVING = tmat("Forecourt_Pavers", "paving", 0.85, tile=4.0)
M_GOODS = tmat("Shop_Goods", "goods", 0.6, tile=1.2)
M_STEEL = mat("Steel_Painted_Grey", lin("#7b8084"), 0.5, 0.5)
M_STEEL_DK = mat("Steel_Painted_Dark", lin("#3a3e42"), 0.5, 0.45)
M_POLE = mat("Steel_Pole_LightGrey", lin("#a2a7ab"), 0.45, 0.55)
M_FRAME = mat("Billboard_Frame_Grey", lin("#5d6266"), 0.45, 0.5)
M_RAIL = mat("Steel_Rail_Yellow", lin("#d9a520"), 0.55, 0.3)
M_HOUSING = mat("Lamp_Housing_Dark", lin("#2c2f33"), 0.45, 0.6)
M_LENS = mat("Floodlight_Lens", lin("#fff4dc"), 0.2, emit=(1.0, 0.92, 0.76), emit_strength=3.0)
M_LED = mat("Lamp_LED_Panel", lin("#f2f7ff"), 0.2, emit=(0.92, 0.96, 1.0), emit_strength=5.0)
M_BLACK = mat("Paint_Black_Gloss", lin("#141414"), 0.35, 0.3)
M_RUBBER = mat("Rubber_Black", lin("#161616"), 0.85)
M_SIGN_BACK = M_GALV
M_PLATE_BLUE = mat("Enamel_Blue", lin("#16357d"), 0.3)
M_LAMP_POLE = mat("Lamp_Pole_Grey", lin("#8e9396"), 0.4, 0.6)
M_BANNER = tmat("Banner_Fabric_TahyaMisr", "banner", 0.8, double=True)
M_BARK = mat("Palm_Bark", (1, 1, 1), 0.88, image=IM["bark"], normal=IM["bark_n"])
M_BOOT = mat("Palm_LeafBase", (1, 1, 1), 0.9, image=IM["boot"], normal=IM["boot_n"])
M_FROND = mat("Palm_Frond_Card", (1, 1, 1), 0.65, image=IM["frond"], clip=True)
M_RACHIS = mat("Palm_Rachis", lin("#8b8a4e"), 0.7)
M_STUB = mat("Palm_OldFrondBase", lin("#5a4630"), 0.9)
M_DATES = tmat("Palm_Dates", "dates", 0.45)
M_DSTALK = mat("Palm_Date_Stalk", lin("#d39a35"), 0.7)
M_ANT = mat("Antenna_Radome_White", lin("#e4e6e3"), 0.45)
M_RRU = mat("Antenna_RRU_Grey", lin("#8d9194"), 0.5, 0.4)
M_CAB = mat("Cabinet_Beige", lin("#d0cbbd"), 0.55, 0.2)
M_CAB_DK = mat("Cabinet_Louvre_Dark", lin("#4c4f52"), 0.6, 0.3)
M_SAND_RED = mat("Paint_Red", lin("#c8202a"), 0.45)
M_BLUE = mat("Paint_Blue", lin("#1554a3"), 0.4)
M_WHITE = mat("Paint_White", lin("#f1f1ee"), 0.45)
M_SILVER = mat("Steel_Brushed", lin("#c3c6c8"), 0.3, 1.0)
M_GLASS = mat("Glass_Clear", lin("#c9dde2"), 0.05, 0.0, alpha=0.28)
M_SCREEN = mat("Pump_Display_Dark", lin("#10161a"), 0.15, emit=(0.25, 0.55, 0.35), emit_strength=0.6)
M_ORANGE = mat("Plastic_Orange_Cone", lin("#ff5a00"), 0.5)
M_REFLECT = mat("Reflective_White", lin("#f2f2f2"), 0.3)
M_SHOP_FLOOR = mat("Shop_Floor_Tiles", lin("#d6d2c8"), 0.3)
M_CEIL_LIGHT = mat("Light_Ceiling_Panel", lin("#f8fbff"), 0.3, emit=(0.95, 0.97, 1.0), emit_strength=4.0)
M_ROOF = mat("Roof_Grey", lin("#8a8780"), 0.9)
M_SHELTER = mat("Shelter_Frame_Blue", lin("#1f4e79"), 0.45, 0.5)
M_PERF = mat("Shelter_Panel_Blue", lin("#2a5f93"), 0.5, 0.4)
M_TYRE = mat("Tyre_Rubber", lin("#1b1b1b"), 0.8)


def ad_mat(key):
    return tmat("Ad_Default_" + key, "ad_" + key, 0.5)


def sign_mat(w, h):
    nm = "Sign_Blue_%gx%g" % (round(w, 2), round(h, 2))
    return mat(nm, (1, 1, 1), 0.4, image=sign_image(w, h))


# ------------------------------------------------------------------ mesh builder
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
        """axis-aligned box from min/max corners; fm = {'+z': mat}; skip = sides to omit; flip = inward normals;
        M4 = optional matrix applied to the corners; uvfit = {'-y': (u0,v0,u1,v1)} explicit UVs per side"""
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

    def sphere(self, c, r, m, u=8, v=5, sz=1.0, smooth=True):
        prof = [(r * math.sin(math.pi * k / v), -r * math.cos(math.pi * k / v) * sz) for k in range(v + 1)]
        self.lathe(prof, u, m, smooth, mtx=Matrix.Translation(Vector(c)))

    def torus(self, c, R, r, m, segR=16, segr=6, rot=None, smooth=True):
        prof = [(R + r * math.cos(TAU * k / segr - math.pi / 2), r * math.sin(TAU * k / segr - math.pi / 2))
                for k in range(segr + 1)]
        M4 = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4))
        self.lathe(prof, segR, m, smooth, mtx=M4)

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
        if ngons:   # caps / profile ends -> triangles (robust concave handling + tangent generation on export)
            res = bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="EAR_CLIP")
            for f in res["faces"]:
                pass
        bm.normal_update()
        # box-projected UVs (metres / material tile) for every face without explicit UVs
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
        # hard edges where smooth faces meet at a steep angle (exported as split normals)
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

    def __init__(self, name, budget, kind):
        self.name, self.budget, self.kind = name, budget, kind
        self.root = empty(name)
        self.body = MB()
        self.panels = []     # dicts: obj, export, size, center, normal, role, color, textColor, extra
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
def footing(mb, x, y, w, d, h_above, depth=0.1, m=None):
    mb.box((x, y, (h_above - depth) / 2), (w, d, h_above + depth), m or M_FOOT, skip=("-z",))


def banded_post(mb, x, y, z0, z1, r, segs, nb=5, bh=0.3, top_m=None):
    """round steel post with yellow/black hazard bands at the bottom (very common on Egyptian roads)"""
    zs = [z0 + bh * k for k in range(nb + 1)]
    for k in range(nb):
        mb.cyl((x, y, zs[k]), (x, y, zs[k + 1]), r, segs, M_PY if k % 2 == 0 else M_PK, caps=False)
    mb.cyl((x, y, zs[-1]), (x, y, z1), r, segs, top_m or M_GALV, caps=False)
    mb.lathe([(r, z1), (r * 1.08, z1 + 0.02), (r * 0.6, z1 + 0.06), (0.0, z1 + 0.07)], segs, top_m or M_GALV)


def floodlight(mb, p, s, tilt=42):
    """billboard floodlight head; lens faces the panel (towards -s in local Y) and up"""
    R = (Rz(0.0) if s < 0 else Rz(math.pi)) @ Rx(math.radians(tilt))
    mb.box(p, (0.55, 0.2, 0.34), M_HOUSING, rot=R, fm={"+y": M_LENS})
    q = Vector(p) + (R @ Vector((0, -0.16, 0, 0))).to_3d()
    mb.box(q, (0.3, 0.12, 0.18), M_HOUSING, rot=R)


def ad_head(mb, M4, faces, W=12.0, Hh=4.0, zb=14.0, gap=0.55, n_lights=4, walk=True):
    """Billboard head in local coords (length along X, two faces at y = -gap / +gap), then transformed by M4.
    faces: sides (-1 = local -Y, +1 = local +Y) that carry an ad (get catwalk + floodlights)."""
    st = mb.mark()
    zt = zb + Hh
    zp0 = zb - 0.7
    xs = [-W / 2 + 0.15, -W / 4, 0.0, W / 4, W / 2 - 0.15]
    for s in (-1, 1):
        mb.box((0, s * (gap - 0.015), zb + Hh / 2), (W, 0.03, Hh), M_BACKSHEET)     # face sheet backing
        fy = s * (gap + 0.06)
        mb.box((0, fy, zt + 0.09), (W + 0.36, 0.12, 0.18), M_FRAME)                   # frame moulding
        mb.box((0, fy, zb - 0.09), (W + 0.36, 0.12, 0.18), M_FRAME)
        for sx in (-1, 1):
            mb.box((sx * (W / 2 + 0.09), fy, zb + Hh / 2), (0.18, 0.12, Hh), M_FRAME)
        py = s * (gap - 0.12)
        for x in xs:
            mb.box((x, py, (zp0 + zt) / 2), (0.14, 0.14, zt - zp0), M_STEEL)         # I-beam posts
        for z in (zb + 0.25, zb + Hh / 2, zt - 0.2):
            mb.box((0, py, z), (W - 0.2, 0.1, 0.12), M_STEEL)                        # stringers
    for x in xs:
        for z in (zp0 + 0.08, zt - 0.08):
            mb.box((x, 0, z), (0.12, 2 * (gap - 0.12) + 0.14, 0.12), M_STEEL)        # cross ties
        mb.bar((x, -(gap - 0.12), zp0 + 0.1), (x, gap - 0.12, zt - 0.1), 0.08, 0.08, M_STEEL)
    mb.box((0, 0, zp0 - 0.25), (W - 2.0, 0.55, 0.5), M_STEEL)                         # bottom main beam
    mb.box((0, 0, zt + 0.19), (W + 0.36, 2 * gap + 0.24, 0.02), M_GALV)              # top flashing
    for s in faces:
        if not walk:
            continue
        zw = zb - 0.45
        y0, y1 = s * (gap + 0.12), s * (gap + 1.0)
        mb.box((0, (y0 + y1) / 2, zw - 0.03), (W + 0.2, abs(y1 - y0), 0.06), M_GRATE)
        mb.box((0, y1 + s * 0.015, zw + 0.06), (W + 0.2, 0.03, 0.15), M_RAIL)         # toe board
        for x in xs:
            mb.box((x, (y0 + y1) / 2, zw - 0.11), (0.08, abs(y1 - y0), 0.1), M_STEEL)
            mb.bar((x, y1 - s * 0.05, zw - 0.12), (x, s * (gap - 0.12), zp0 + 0.12), 0.07, 0.07, M_STEEL)
        n = 9
        for k in range(n):
            x = -W / 2 - 0.05 + (W + 0.1) * k / (n - 1)
            mb.box((x, y1, zw + 0.5), (0.05, 0.05, 1.0), M_RAIL)
        for z in (zw + 1.0, zw + 0.5):
            mb.box((0, y1, z), (W + 0.15, 0.05, 0.05), M_RAIL)
        for k in range(n_lights):
            x = -W / 2 + W * (k + 0.5) / n_lights
            p0 = Vector((x, y1, zw + 1.0))
            p1 = Vector((x, s * (gap + 2.0), zb + 0.3))
            mb.cyl(p0, p1, 0.035, 6, M_STEEL)
            floodlight(mb, p1, s)
    mb.transform_since(st, M4)


def unipole(mb, ztop, r0=0.52, r1=0.42, ladder=True):
    mb.box((0, 0, 0.25), (2.6, 2.6, 0.7), M_FOOT, skip=("-z",))                       # plinth z -0.1..0.6
    mb.box((0, 0, 0.63), (1.5, 1.5, 0.06), M_STEEL_DK)                                  # base plate
    for k in range(8):
        a = k * TAU / 8
        c = Vector((math.cos(a), math.sin(a), 0)) * (r0 + 0.17) + Vector((0, 0, 0.88))
        mb.box(c, (0.34, 0.03, 0.44), M_POLE, rot=Rz(a))                               # gussets
        mb.box(Vector((math.cos(a), math.sin(a), 0)) * 0.66 + Vector((0, 0, 0.7)), (0.07, 0.07, 0.08), M_STEEL_DK)
    zs = 0.66
    mb.lathe([(r0, zs), (r0 - 0.03, ztop * 0.45), (r1, ztop - 0.05), (r1 + 0.06, ztop), (0.0, ztop + 0.02)],
             24, M_POLE, smooth=True)
    zf = ztop * 0.47
    mb.lathe([(r0 + 0.06, zf - 0.06), (r0 + 0.06, zf + 0.06), (r0 - 0.03, zf + 0.07)], 24, M_POLE, smooth=False)
    if ladder:
        y = -(r0 + 0.28)
        z0, z1 = 3.0, ztop + 0.4
        for sx in (-0.2, 0.2):
            mb.box((sx, y, (z0 + z1) / 2), (0.05, 0.05, z1 - z0), M_STEEL)
        n = int((z1 - z0) / 0.35)
        for k in range(n + 1):
            mb.box((0, y, z0 + k * (z1 - z0) / n), (0.4, 0.03, 0.03), M_STEEL)
        for z in (z0 + 0.3, (z0 + z1) / 2, z1 - 0.4):
            r = r0 - (r0 - r1) * z / ztop
            mb.box((0, -(r + 0.28) / 2 - r / 2 + 0.0, z), (0.05, 0.3, 0.05), M_STEEL)


# ================================================================== 1. Billboard_Unipole
def build_billboard_unipole():
    it = Item("Billboard_Unipole", 6000, "billboard")
    mb = it.body
    W, Hh, zb, gap = 12.0, 4.0, 14.0, 0.55
    ztop = zb - 1.2
    unipole(mb, ztop)
    mb.box((0, 0, ztop + 0.05), (1.4, 1.4, 0.1), M_STEEL_DK)                            # saddle plate
    for sx in (-1, 1):                                                                    # knee braces
        mb.bar((sx * 0.35, 0, ztop - 1.6), (sx * 3.2, 0, ztop + 0.02), 0.22, 0.22, M_STEEL, side=(0, 1, 0))
    ad_head(mb, Matrix.Identity(4), (-1, 1), W, Hh, zb, gap)
    zc = zb + Hh / 2
    for s, nm, key in ((-1, "AdFront", "A"), (1, "AdBack", "B")):
        p = MB()
        p.panel((0, s * (gap + 0.004), zc), W, Hh, "-y" if s < 0 else "+y", ad_mat(key))
        it.panel_obj(nm, p, (W, Hh), (0, s * (gap + 0.004), zc), (0, s, 0), "ad")
    it.notes = "Back-to-back 12 x 4 m faces on a ~13 m steel unipole, catwalks + 4 floodlights per face."
    return it.done()


# ================================================================== 2. Billboard_Double (V)
def build_billboard_double():
    it = Item("Billboard_Double", 6000, "billboard")
    mb = it.body
    W, Hh, zb, gap = 12.0, 4.0, 14.0, 0.4
    half = math.radians(30)
    yA = 5.6
    ztop = zb - 1.2
    unipole(mb, ztop)
    mb.box((0, 0, ztop + 0.05), (1.4, 1.4, 0.1), M_STEEL_DK)
    mids = []
    for side, nm, key in ((-1, "AdFront_L", "C"), (1, "AdFront_R", "D")):
        d = Vector((side * math.sin(half), -math.cos(half), 0))
        mid = Vector((0, yA, 0)) + d * (0.45 + W / 2)
        th = -side * (math.pi / 2 - half)
        M4 = TR(mid.x, mid.y, 0) @ Rz(th)
        ad_head(mb, M4, (-1,), W, Hh, zb, gap, n_lights=3)
        zc = zb + Hh / 2
        p = MB()
        p.panel((0, -(gap + 0.004), zc), W, Hh, "-y", ad_mat(key), M4=M4)
        c = M4 @ Vector((0, -(gap + 0.004), zc))
        nrm = (Rz(th) @ Vector((0, -1, 0, 0))).to_3d()
        it.panel_obj(nm, p, (W, Hh), tuple(c), tuple(nrm), "ad")
        mids.append(mid)
        # main beam from the pole saddle to the head's bottom beam
        mb.bar((0, 0, ztop + 0.3), (mid.x, mid.y, ztop + 0.3), 0.5, 0.45, M_STEEL, side=(0, 0, 1))
        mb.bar((side * 0.3, 0, ztop - 1.5), (mid.x * 0.75, mid.y * 0.75, ztop + 0.08), 0.2, 0.2, M_STEEL,
               side=(0, 0, 1))
    # apex post tying the two heads together + front tie under the panels
    mb.box((0, yA - 0.25, zb + Hh / 2 - 0.35), (0.25, 0.25, Hh + 0.7), M_STEEL)
    mb.bar((0, 0, ztop + 0.3), (0, yA - 0.25, ztop + 0.55), 0.3, 0.3, M_STEEL, side=(1, 0, 0))
    it.notes = "Two 12 x 4 m faces in a 60 deg V (open side towards -Y) on one unipole; ads on the inner faces."
    return it.done()


# ================================================================== 3. Sign_Gantry
def build_sign_gantry():
    it = Item("Sign_Gantry", 6000, "sign")
    mb = it.body
    xp, yc, z0, z1 = 7.3, 0.45, 6.6, 7.6
    for s in (-1, 1):
        x = s * xp
        footing(mb, x, 0, 1.3, 1.3, 0.3)
        mb.box((x, 0, 0.32), (0.75, 0.75, 0.04), M_STEEL_DK)
        banded_post(mb, x, 0, 0.34, z1 + 0.3, 0.21, 16)
        for yy in (-yc, yc):
            for zz in (z0, z1):
                mb.box((s * (xp - 0.32), yy, zz), (0.4, 0.17, 0.17), M_GALV)
        mb.box((s * (xp - 0.23), 0, (z0 + z1) / 2), (0.05, 2 * yc + 0.3, z1 - z0 + 0.4), M_GALV)
    xa, xb = -xp + 0.25, xp - 0.25
    for yy in (-yc, yc):
        for zz in (z0, z1):
            mb.cyl((xa, yy, zz), (xb, yy, zz), 0.075, 8, M_GALV)
    nb = 14
    for k in range(nb + 1):
        x = xa + (xb - xa) * k / nb
        for yy in (-yc, yc):
            mb.cyl((x, yy, z0), (x, yy, z1), 0.035, 6, M_GALV, caps=False)
        for zz in (z0, z1):
            mb.cyl((x, -yc, zz), (x, yc, zz), 0.035, 6, M_GALV, caps=False)
        if k < nb:
            x2 = xa + (xb - xa) * (k + 1) / nb
            a, b = (x, x2) if k % 2 == 0 else (x2, x)
            for yy in (-yc, yc):
                mb.cyl((a, yy, z0), (b, yy, z1), 0.03, 6, M_GALV, caps=False)
            for zz in (z0, z1):
                mb.cyl((a, -yc, zz), (b, yc, zz), 0.03, 6, M_GALV, caps=False)
    hp = 2.6
    zc = (z0 + z1) / 2
    for i, (w, cx) in enumerate(((4.2, -4.6), (4.2, 0.0), (4.2, 4.6))):
        for hx in (cx - w / 2 + 0.55, cx + w / 2 - 0.55):
            mb.box((hx, -yc - 0.12, zc), (0.1, 0.08, hp - 0.2), M_GALV)                 # Z-bar hangers
            for zz in (z0, z1):
                mb.box((hx, -yc - 0.05, zz), (0.16, 0.08, 0.2), M_GALV)                 # clamps
        for zz in (zc - hp / 2 + 0.35, zc + hp / 2 - 0.35):
            mb.box((cx, -yc - 0.15, zz), (w - 0.3, 0.03, 0.06), M_GALV)                 # stiffener rails
        p = MB()
        y_c = -yc - 0.165 - 0.015
        p.box((cx, y_c, zc), (w, 0.03, hp), M_SIGN_BACK, fm={"-y": sign_mat(w, hp)}, uvfit={"-y": (0, 0, 1, 1)})
        it.panel_obj("SignPanel_%d" % i, p, (w, hp), (cx, y_c - 0.015, zc), (0, -1, 0), "sign",
                     color=SIGN_BLUE, text="#ffffff", borderInset=0.095)
    it.notes = "Overhead truss gantry, clear span 14 m between the posts, 5.8 m clearance under the panels."
    return it.done()


# ================================================================== 4. Sign_RoadsidePost
def build_sign_roadside_post():
    it = Item("Sign_RoadsidePost", 3000, "sign")
    mb = it.body
    w, hp, zc = 3.6, 2.4, 4.8
    footing(mb, 0, 0, 1.0, 1.0, 0.25)
    mb.box((0, 0, 0.27), (0.6, 0.6, 0.04), M_STEEL_DK)
    banded_post(mb, 0, 0, 0.29, zc + hp / 2 + 0.1, 0.16, 16, nb=4)
    for zz in (zc - hp / 2 + 0.4, zc + hp / 2 - 0.4):
        mb.box((0, -0.2, zz), (w - 0.25, 0.07, 0.1), M_GALV)
        mb.box((0, -0.17, zz), (0.42, 0.06, 0.16), M_GALV)          # U-bolt clamp block
        mb.box((0, 0.0, zz), (0.4, 0.36, 0.05), M_GALV)
    p = MB()
    y_c = -0.235 - 0.015
    p.box((0, y_c, zc), (w, 0.03, hp), M_SIGN_BACK, fm={"-y": sign_mat(w, hp)}, uvfit={"-y": (0, 0, 1, 1)})
    it.panel_obj("SignPanel_0", p, (w, hp), (0, y_c - 0.015, zc), (0, -1, 0), "sign", color=SIGN_BLUE, text="#ffffff",
                 borderInset=0.095)
    it.notes = "Single 0.32 m post, 3.6 x 2.4 m blue guide panel (bottom edge 3.6 m)."
    return it.done()


# ================================================================== 5. Sign_SpeedLimit
def build_sign_speed_limit():
    it = Item("Sign_SpeedLimit", 2000, "sign")
    mb = it.body
    w, h, zc = 1.3, 2.3, 3.1
    for sx in (-1, 1):
        footing(mb, sx * 0.42, 0, 0.32, 0.32, 0.12)
        mb.cyl((sx * 0.42, 0, 0.12), (sx * 0.42, 0, zc + h / 2 + 0.05), 0.045, 10, M_GALV, caps=False)
        mb.lathe([(0.045, zc + h / 2 + 0.05), (0.05, zc + h / 2 + 0.06), (0.0, zc + h / 2 + 0.08)], 10, M_GALV)
        for zz in (zc - 0.75, zc + 0.75):
            mb.box((sx * 0.42, -0.045, zz), (0.12, 0.05, 0.08), M_GALV)
    for zz in (zc - 0.75, zc + 0.75):
        mb.box((0, -0.075, zz), (w - 0.1, 0.04, 0.06), M_GALV)
    mb.box((0, -0.105, zc), (w, 0.02, h), M_GALV,
           fm={"-y": tmat("Sign_SpeedLimit_Board", "speed", 0.4)}, uvfit={"-y": (0, 0, 1, 1)})
    it.notes = "Blue Egyptian max-speed board 1.3 x 2.3 m: car 90 / bus 80 / microbus 70 / truck 60 (texture)."
    return it.done()


# ================================================================== 6. StreetNamePlate
def build_street_name_plate():
    it = Item("StreetNamePlate", 1500, "sign")
    mb = it.body
    w, h, zc = 0.70, 0.35, 2.42
    mb.lathe([(0.075, 0.0), (0.075, 0.03), (0.05, 0.06), (0.04, 0.09)], 12, M_BLACK, smooth=False)
    mb.cyl((0, 0, 0.09), (0, 0, zc - h / 2 - 0.03), 0.038, 12, M_BLACK, caps=False)
    mb.lathe([(0.038, 1.0), (0.05, 1.02), (0.05, 1.06), (0.038, 1.08)], 12, M_BLACK)
    zb_, zt_ = zc - h / 2 - 0.03, zc + h / 2 + 0.015
    mb.box((0, 0, zb_ + 0.015), (w + 0.06, 0.035, 0.03), M_BLACK)                       # frame
    mb.box((0, 0, zt_), (w + 0.06, 0.035, 0.03), M_BLACK)
    for sx in (-1, 1):
        mb.box((sx * (w / 2 + 0.015), 0, zc), (0.03, 0.035, h + 0.06), M_BLACK)
    mb.box((0, 0, zb_ - 0.02), (0.1, 0.06, 0.05), M_BLACK)
    mb.sphere((0, 0, zt_ + 0.05), 0.035, M_BLACK, 10, 6)
    mb.cyl((0, 0, zt_ + 0.015), (0, 0, zt_ + 0.03), 0.015, 8, M_BLACK)
    mb.rbox((0, 0, zc), (w, 0.016, h), 0.005, M_PLATE_BLUE, segs=1)                      # enamel plate
    pm = tmat("StreetPlate_Enamel_Blank", "plate", 0.25)
    for s, nm in ((-1, "PlateFace"), (1, "PlateFace_Back")):
        p = MB()
        p.panel((0, s * 0.0085, zc), w - 0.01, h - 0.01, "-y" if s < 0 else "+y", pm)
        it.panel_obj(nm, p, (w - 0.01, h - 0.01), (0, s * 0.0085, zc), (0, s, 0), "plate", color="#16357d",
                     text="#f4f4f0", borderInset=0.035)
    it.notes = "Classic Cairo dark-blue enamel street plate 70 x 35 cm in a black frame on a 2.6 m black pole."
    return it.done()


# ================================================================== 7. Lamp_FlagBanner
def build_lamp_flag_banner():
    it = Item("Lamp_FlagBanner", 5000, "lamp")
    mb = it.body
    mb.lathe([(0.36, -0.05), (0.36, 0.12), (0.3, 0.15), (0.0, 0.15)], 16, M_FOOT, smooth=False)
    mb.lathe([(0.2, 0.15), (0.2, 0.55), (0.17, 0.7), (0.135, 0.85), (0.125, 0.88)], 16, M_LAMP_POLE, smooth=True)
    mb.lathe([(0.125, 0.88), (0.075, 9.45), (0.07, 9.5), (0.0, 9.55)], 16, M_LAMP_POLE, smooth=True)
    mb.box((0.0, -0.2, 0.42), (0.16, 0.02, 0.25), M_STEEL_DK)                            # access hatch
    for sx in (-1, 1):
        arm = spline([(0, 0, 9.2), (sx * 0.3, 0, 9.65), (sx * 0.85, 0, 9.92), (sx * 1.75, 0, 10.0)], 4)
        mb.sweep(arm, [0.055 - 0.015 * k / (len(arm) - 1) for k in range(len(arm))], 8, M_LAMP_POLE)
        hc = Vector((sx * 2.05, 0, 9.99))
        R = Ry(-sx * math.radians(4))
        mb.box(hc, (0.8, 0.32, 0.09), M_LAMP_POLE, rot=R, fm={"-z": M_HOUSING})
        mb.box(hc + Vector((0, 0, -0.048)), (0.62, 0.24, 0.01), M_LED, rot=R)
        mb.box(hc + Vector((0, 0, 0.06)), (0.6, 0.22, 0.04), M_LAMP_POLE, rot=R)         # cooling fins block
    # banner brackets (top + bottom) and fabric
    zt, zb = 6.6, 4.1
    for z in (zt, zb):
        rp = 0.125 - 0.05 * z / 9.45
        mb.lathe([(rp + 0.012, z - 0.06), (rp + 0.012, z + 0.06)], 12, M_LAMP_POLE, smooth=True, cap0=True,
                 cap1=True)
        for sx in (-1, 1):
            mb.cyl((sx * rp, 0, z), (sx * 1.02, 0, z), 0.018, 8, M_LAMP_POLE, caps=False)
            mb.sphere((sx * 1.03, 0, z), 0.03, M_LAMP_POLE, 8, 5)
    bw, bh = 0.75, zt - zb - 0.1
    for sx, nm in ((-1, "Banner_L"), (1, "Banner_R")):
        p = MB()
        xl = 0.2 if sx > 0 else -0.95
        nx, nz = 4, 8
        grid = {}
        for i in range(nx + 1):
            for j in range(nz + 1):
                u, v = i / nx, j / nz
                y = 0.035 * math.sin(math.pi * u * 1.5 + v * 2.2 + (0.7 if sx > 0 else 0.0)) * math.sin(math.pi * v)
                grid[i, j] = (xl + u * bw, y, zb + 0.05 + v * bh)
        for i in range(nx):
            for j in range(nz):
                pts = [grid[i, j], grid[i + 1, j], grid[i + 1, j + 1], grid[i, j + 1]]
                p.face(pts, M_BANNER, uv=[(i / nx, j / nz), ((i + 1) / nx, j / nz), ((i + 1) / nx, (j + 1) / nz),
                                          (i / nx, (j + 1) / nz)], out=(0, -1, 0))
        it.panel_obj(nm, p, (bw, bh), (xl + bw / 2, 0, zb + 0.05 + bh / 2), (0, -1, 0), "banner")
    it.notes = "10 m double-arm LED street lamp (arms along +-X over both carriageways), two Egypt-flag banners."
    return it.done()


# ================================================================== 8. PalmCellTower (+ _B)
def frond(mb, az, base, elev, droop, L, wmax, rng, nseg=10):
    d = Vector((math.cos(az), math.sin(az), 0))
    up = Vector((0, 0, 1))
    lat = Vector((-d.y, d.x, 0))
    sway = rng.uniform(-0.25, 0.25)
    pts = [base.copy()]
    p = base.copy()
    step = L / nseg
    for k in range(1, nseg + 1):
        s = (k - 0.5) / nseg
        th = elev - droop * s ** 1.6
        p = p + step * (math.cos(th) * d + math.sin(th) * up) + lat * (sway * step * s)
        pts.append(p.copy())
    mb.sweep(pts, [0.045 * (1 - 0.72 * k / nseg) for k in range(nseg + 1)], 4, M_RACHIS, caps=False)
    a1 = math.radians(rng.uniform(24, 36))
    a2 = math.radians(-20)
    rows = []
    for k in range(nseg + 1):
        s = k / nseg
        t = (pts[min(k + 1, nseg)] - pts[max(k - 1, 0)]).normalized()
        l = t.cross(up)
        if l.length < 1e-3:
            l = -lat
        l.normalize()
        u = l.cross(t).normalized()
        w = wmax * max(0.12, math.sin(math.pi * (0.10 + 0.85 * s))) ** 0.7
        row = []
        for side in (-1, 1):
            d1 = (side * l * math.cos(a1) + u * math.sin(a1)).normalized()
            d2 = (side * l * math.cos(a2) + u * math.sin(a2)).normalized()
            mid = pts[k] + d1 * w * 0.55
            row.append((mid, mid + d2 * w * 0.45))
        rows.append(row)
    for k in range(nseg):
        s0, s1 = k / nseg, (k + 1) / nseg
        for si in range(2):
            m0, o0 = rows[k][si]
            m1, o1 = rows[k + 1][si]
            mb.face([pts[k], pts[k + 1], m1, m0], M_FROND, uv=[(s0, 0), (s1, 0), (s1, 0.55), (s0, 0.55)])
            mb.face([m0, m1, o1, o0], M_FROND, uv=[(s0, 0.55), (s1, 0.55), (s1, 1), (s0, 1)])


def build_palm_tower(name, Htr, n_fronds, n_dates, seed, budget=12000):
    it = Item(name, budget, "palm")
    mb = it.body
    rng = random.Random(seed)
    mb.lathe([(0.66, -0.05), (0.66, 0.1), (0.58, 0.16), (0.0, 0.16)], 20, M_FOOT, smooth=False)
    prof = [(0.48, 0.15), (0.46, 0.35), (0.42, 0.9), (0.39, 2.0), (0.37, 5.0), (0.35, Htr * 0.55), (0.33, Htr - 1.8)]
    mb.lathe(prof, 16, M_BARK, smooth=True, uvcyl=(2, 0.88))
    prof2 = [(0.33, Htr - 1.8), (0.37, Htr - 1.25), (0.45, Htr - 0.65), (0.47, Htr - 0.15), (0.38, Htr + 0.3),
             (0.2, Htr + 0.58), (0.0, Htr + 0.7)]
    mb.lathe(prof2, 16, M_BOOT, smooth=True, uvcyl=(3, 0.6))
    # access hatch near the base (the trunk is a steel monopole in disguise)
    mb.box((0.425, 0, 1.25), (0.05, 0.42, 0.85), M_CAB_DK)
    # old frond bases ("boots") below the crown
    for ring, zr in enumerate((Htr - 1.45, Htr - 0.95)):
        for k in range(10):
            a = k * TAU / 10 + ring * TAU / 20 + rng.uniform(-0.1, 0.1)
            rr = 0.36 if ring == 0 else 0.42
            p0 = Vector((rr * math.cos(a), rr * math.sin(a), zr))
            dr = Vector((math.cos(a), math.sin(a), 1.1)).normalized()
            mb.bar(p0, p0 + dr * rng.uniform(0.45, 0.65), 0.17, 0.07, M_STUB, side=(-math.sin(a), math.cos(a), 0))
    # antennas: 3 sectors x 2 panels + RRUs, on a triangular mount, partly hidden inside the crown
    za, zb = Htr - 2.15, Htr - 0.15
    a0 = rng.uniform(0, TAU)
    ends = {}
    for k in range(3):
        a = a0 + k * TAU / 3
        rad = Vector((math.cos(a), math.sin(a), 0))
        for z in (za + 0.25, zb - 0.25):
            mb.bar(rad * 0.34 + Vector((0, 0, z)), rad * 0.6 + Vector((0, 0, z)), 0.06, 0.06, M_GALV, side=(0, 0, 1))
            ends.setdefault(z, []).append(rad * 0.6 + Vector((0, 0, z)))
        for off in (-0.34, 0.34):
            aa = a + off
            r2 = Vector((math.cos(aa), math.sin(aa), 0))
            mb.box(r2 * 0.66 + Vector((0, 0, (za + zb) / 2)), (0.13, 0.32, zb - za), M_ANT, rot=Rz(aa))
            mb.box(r2 * 0.52 + Vector((0, 0, za + 0.55)), (0.12, 0.25, 0.42), M_RRU, rot=Rz(aa))
    for z, pts in ends.items():
        for i in range(3):
            mb.cyl(pts[i], pts[(i + 1) % 3], 0.03, 6, M_GALV, caps=False)
    # crown: spear + three tiers of fronds
    nu = round(n_fronds * 0.3)
    nm_ = round(n_fronds * 0.38)
    nl = n_fronds - nu - nm_
    tiers = [(3, 80, 0.20, 2.6, 0.42, Htr + 0.62), (nu, 50, 0.75, 4.3, 0.75, Htr + 0.45),
             (nm_, 20, 1.05, 4.9, 0.85, Htr + 0.2), (nl, -8, 1.25, 4.5, 0.8, Htr - 0.12)]
    for cnt, el, dr, Lf, wm, zf in tiers:
        off = rng.uniform(0, TAU)
        for i in range(cnt):
            az = off + i * TAU / cnt + rng.uniform(-0.2, 0.2)
            rb = 0.12 if el > 70 else 0.3
            base = Vector((rb * math.cos(az), rb * math.sin(az), zf + rng.uniform(-0.08, 0.08)))
            frond(mb, az, base, math.radians(el + rng.uniform(-7, 7)), dr * rng.uniform(0.85, 1.15),
                  Lf * rng.uniform(0.9, 1.08), wm, rng)
    # date clusters
    for i in range(n_dates):
        az = a0 + TAU / 6 + i * TAU / n_dates + rng.uniform(-0.3, 0.3)
        d = Vector((math.cos(az), math.sin(az), 0))
        b0 = d * 0.42 + Vector((0, 0, Htr - 0.3))
        st = spline([b0, b0 + d * 0.35 + Vector((0, 0, 0.02)), b0 + d * 0.62 - Vector((0, 0, 0.3)),
                     b0 + d * 0.7 - Vector((0, 0, 0.62))], 3)
        mb.sweep(st, 0.03, 4, M_DSTALK, caps=False)
        e = st[-1]
        tilt = Matrix.Rotation(math.radians(12), 4, Vector((-d.y, d.x, 0)))
        mb.lathe([(0.0, -0.85), (0.14, -0.74), (0.21, -0.5), (0.2, -0.28), (0.12, -0.08), (0.05, 0.0)], 8,
                 M_DATES, smooth=True, mtx=TR(*e) @ tilt, uvcyl=(1, 0.4))
    # equipment: pad, two cabinets, cable tray to the trunk
    mb.box((2.55, 0, 0.07), (3.0, 2.0, 0.18), M_FOOT, skip=("-z",))
    for cx in (2.05, 3.05):
        mb.box((cx, 0, 0.16 + 0.85), (0.85, 0.72, 1.7), M_CAB)
        mb.box((cx, 0, 1.89), (0.95, 0.82, 0.05), M_CAB)
        mb.panel((cx, -0.361, 1.25), 0.5, 0.35, "-y", M_CAB_DK)
        mb.panel((cx + 0.37, -0.361, 0.95), 0.03, 0.12, "-y", M_STEEL_DK)
    mb.box((1.1, 0, 0.62), (1.35, 0.26, 0.06), M_GALV)
    mb.box((0.55, 0, 0.62), (0.12, 0.3, 0.3), M_GALV)
    mb.cyl((3.45, 0.25, 1.86), (3.45, 0.25, 2.3), 0.02, 6, M_GALV)
    mb.cyl((3.45, 0.25, 2.3), (3.45, 0.25, 2.4), 0.045, 8, M_WHITE)
    it.notes = "Mobile-network mast disguised as a date palm: %g m trunk, %d fronds (alpha cards), %d date bunches, " \
               "3 antenna sectors in the crown, equipment cabinets at +X." % (Htr, n_fronds + 3, n_dates)
    return it.done()


# ================================================================== 9. Jersey barriers
JERSEY_HALF = [(0.305, 0.0), (0.305, 0.075), (0.127, 0.33), (0.083, 0.79), (0.062, 0.81)]


def loft_profile(mb, prof, xs, mats, end_mats, centre_z, skip_bottom=True):
    """extrude a closed (y, z) profile along X through stations xs; mats[k] for the slab between xs[k], xs[k+1]"""
    n = len(prof)
    for k in range(len(xs) - 1):
        for i in range(n):
            p, q = prof[i], prof[(i + 1) % n]
            if skip_bottom and p[1] < 1e-6 and q[1] < 1e-6:
                continue
            pts = [(xs[k], p[0], p[1]), (xs[k + 1], p[0], p[1]), (xs[k + 1], q[0], q[1]), (xs[k], q[0], q[1])]
            my, mz = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            mb.face(pts, mats[k], out=(0, my, mz - centre_z))
    mb.face([(xs[0], y, z) for y, z in prof], end_mats[0], out=(-1, 0, 0))
    mb.face([(xs[-1], y, z) for y, z in prof], end_mats[1], out=(1, 0, 0))


def build_jersey(name, painted):
    it = Item(name, 1000, "barrier")
    prof = [(-y, z) for y, z in reversed(JERSEY_HALF)] + JERSEY_HALF
    xs = [-1.5 + 0.5 * k for k in range(7)]
    if painted:
        mats = [M_PY if k % 2 == 0 else M_PK for k in range(6)]
        ends = (M_PY, M_PK)
    else:
        mats, ends = [M_CONC] * 6, (M_CONC, M_CONC)
    loft_profile(it.body, prof, xs, mats, ends, 0.35)
    it.notes = "New-Jersey median barrier 3.0 m (0.61 m base, 0.81 m high)" + \
               (", painted in 0.5 m yellow/black blocks (starts yellow at -X, ends black at +X)." if painted else ".")
    return it.done()


# ================================================================== 10. Kerbs
KERB_PROF = [(-0.09, 0.0), (0.075, 0.0), (0.075, 0.25), (-0.055, 0.25), (-0.09, 0.2)]


def build_kerb(name, segs):
    it = Item(name, 500, "kerb")
    xs = [segs[0][0]] + [s[1] for s in segs]
    prof = list(reversed(KERB_PROF))
    loft_profile(it.body, prof, xs, [s[2] for s in segs], (segs[0][2], segs[-1][2]), 0.12)
    it.notes = "Roadside kerb, road side (chamfered) at -Y, 0.25 m high, 0.165 m wide."
    return it.done()


# ================================================================== 11. BusShelter_Cairo
def build_bus_shelter():
    it = Item("BusShelter_Cairo", 4000, "shelter")
    mb = it.body
    L = 4.2
    mb.box((0, 0, 0.0), (L + 0.6, 2.1, 0.24), M_CONC, skip=("-z",))                      # platform z -0.12..0.12
    zp = 0.12
    yb = 0.6
    for x in (-2.0, 0.0, 2.0):
        mb.box((x, yb, zp + 1.25), (0.09, 0.09, 2.5), M_SHELTER)
        mb.bar((x, yb, zp + 2.38), (x, -0.85, zp + 2.5), 0.08, 0.1, M_SHELTER)            # roof cantilever
    # curved roof
    ys = [0.78 - 1.75 * k / 8 for k in range(9)]
    zr = [zp + 2.5 + 0.17 * math.sin(math.pi * (k / 8) ** 0.9) for k in range(9)]
    for k in range(8):
        for zz, m, o in ((0.0, M_WHITE, 1), (-0.035, M_ROOF, -1)):
            pts = [(-L / 2 - 0.1, ys[k], zr[k] + zz), (L / 2 + 0.1, ys[k], zr[k] + zz),
                   (L / 2 + 0.1, ys[k + 1], zr[k + 1] + zz), (-L / 2 - 0.1, ys[k + 1], zr[k + 1] + zz)]
            mb.face(pts, m, out=(0, 0, o))
    for sx in (-1, 1):
        pts = [(sx * (L / 2 + 0.1), ys[k], zr[k]) for k in range(9)] + \
              [(sx * (L / 2 + 0.1), ys[k], zr[k] - 0.035) for k in reversed(range(9))]
        mb.face(pts, M_SHELTER, out=(sx, 0, 0))
    for k in (0, 8):
        mb.face([(-L / 2 - 0.1, ys[k], zr[k]), (L / 2 + 0.1, ys[k], zr[k]), (L / 2 + 0.1, ys[k], zr[k] - 0.035),
                 (-L / 2 - 0.1, ys[k], zr[k] - 0.035)], M_SHELTER, out=(0, 1 if k == 0 else -1, 0))
    # back wall: perforated lower panel + glass upper panel, between the posts
    for x0, x1 in ((-2.0, 0.0), (0.0, 2.0)):
        cx, w = (x0 + x1) / 2, x1 - x0 - 0.09
        mb.box((cx, yb, zp + 0.55), (w, 0.03, 0.8), M_PERF)
        mb.box((cx, yb, zp + 1.65), (w, 0.012, 1.3), M_GLASS)
        mb.box((cx, yb, zp + 0.97), (w, 0.05, 0.05), M_SHELTER)
        mb.box((cx, yb, zp + 2.32), (w, 0.05, 0.05), M_SHELTER)
    # bench
    for x in (-1.3, 1.3):
        mb.box((x, 0.35, zp + 0.22), (0.06, 0.4, 0.44), M_SHELTER)
    for k in range(3):
        mb.box((0, 0.2 + k * 0.13, zp + 0.46), (3.2, 0.1, 0.03), M_SILVER)
    for k in range(2):
        mb.box((0, yb - 0.05, zp + 0.62 + k * 0.13), (3.2, 0.03, 0.09), M_SILVER)
    # ad lightbox at the +X end + "bus stop" fascia board at the roof front
    ax, ay, az = L / 2 + 0.15, -0.05, zp + 1.2
    mb.box((ax, ay, az), (0.18, 1.3, 1.95), M_SHELTER)
    mb.box((ax, ay, zp + 0.12), (0.12, 0.3, 0.24), M_SHELTER)
    aw, ah = 1.12, 1.75
    pm = ad_mat("B")
    for s, nm in ((1, "AdPanel"), (-1, "AdPanel_In")):
        p = MB()
        p.panel((ax + s * 0.092, ay, az), aw, ah, "+x" if s > 0 else "-x", pm)
        it.panel_obj(nm, p, (aw, ah), (ax + s * 0.092, ay, az), (s, 0, 0), "ad")
    p = MB()
    fw, fh = L, 0.22
    p.box((0, -0.97, zp + 2.43), (fw, 0.04, fh), M_SHELTER, fm={"-y": M_BLUE}, uvfit={"-y": (0, 0, 1, 1)})
    it.panel_obj("StopSign", p, (fw, fh), (0, -0.99, zp + 2.43), (0, -1, 0), "sign", color="#1554a3", text="#ffffff")
    it.notes = "Cairo bus stop: 4.2 m steel shelter, curved roof, bench, 2-sided ad lightbox at +X, fascia sign."
    return it.done()


# ================================================================== 12. GasStation_Egypt
def canopy(mb, x0, x1, y0, y1, zb, zbt, ztt, T=3.2, L=0.9, F=0.55, depth=0.32, fine=0.4):
    """forecourt canopy: deep blue fascia + red top trim with upturned ('pagoda') corners, white soffit"""
    corners = [Vector((x0, y0)), Vector((x1, y0)), Vector((x1, y1)), Vector((x0, y1))]
    diag = [(c - Vector(((x0 + x1) / 2, (y0 + y1) / 2))).normalized() for c in corners]
    samples = []     # (p2d, n_out (normalised), inset vector, perimeter position)
    per = 0.0
    perims = []
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        Lg = (b - a).length
        e = (b - a) / Lg
        n_out = Vector((e.y, -e.x))
        ts = set()
        for k in range(int(T / fine) + 1):
            ts.add(round(k * fine, 4))
            ts.add(round(Lg - k * fine, 4))
        for t in sorted(t for t in ts if 0 <= t < Lg - 1e-6):
            p = a + e * t
            if t < 1e-6:
                ep = (a - corners[i - 1]).normalized()
                np_ = Vector((ep.y, -ep.x))
                nn = (n_out + np_).normalized()
                inset = (n_out + np_) * depth
            else:
                nn, inset = n_out, n_out * depth
            samples.append((p, nn, inset, per + t))
        per += Lg
        perims.append(per)
    total = per

    def corner_w(sp):
        ws = []
        cp = [0.0, perims[0], perims[1], perims[2]]
        for ci, c0 in enumerate(cp):
            d = min(abs(sp - c0), total - abs(sp - c0))
            ws.append((ci, max(0.0, 1 - d / T) ** 2))
        return ws

    rows = []
    for p, nn, inset, sp in samples:
        lift = 0.0
        disp = Vector((0, 0))
        for ci, w in corner_w(sp):
            lift = max(lift, L * w)
            disp += diag[ci] * F * w
        r0 = Vector((p.x + disp.x * 0.5, p.y + disp.y * 0.5, zb + lift * 0.35))
        r1 = Vector((p.x + disp.x, p.y + disp.y, zbt + lift * 0.85))
        r2 = Vector((p.x + disp.x * 1.1 + nn.x * 0.03, p.y + disp.y * 1.1 + nn.y * 0.03, ztt + lift))
        i0 = Vector((p.x - inset.x, p.y - inset.y, zb))
        i2 = Vector((p.x - inset.x, p.y - inset.y, ztt))
        rows.append((r0, r1, r2, i0, i2, nn))
    n = len(rows)
    for k in range(n):
        A, B = rows[k], rows[(k + 1) % n]
        no = (A[5] + B[5]).normalized()
        out = (no.x, no.y, 0)
        mb.face([A[0], B[0], B[1], A[1]], M_BLUE, out=out)
        mb.face([A[1], B[1], B[2], A[2]], M_SAND_RED, out=out)
        mb.face([A[2], B[2], B[4], A[4]], M_SAND_RED, out=(0, 0, 1))
        mb.face([A[4], B[4], B[3], A[3]], M_BLUE, out=(-no.x, -no.y, 0))
        mb.face([A[3], B[3], B[0], A[0]], M_WHITE, out=(0, 0, -1))
    mb.face([(x0 + depth, y0 + depth, zb), (x1 - depth, y0 + depth, zb), (x1 - depth, y1 - depth, zb),
             (x0 + depth, y1 - depth, zb)], M_WHITE, out=(0, 0, -1))
    mb.face([(x0 + depth, y0 + depth, ztt - 0.05), (x1 - depth, y0 + depth, ztt - 0.05),
             (x1 - depth, y1 - depth, ztt - 0.05), (x0 + depth, y1 - depth, ztt - 0.05)], M_ROOF, out=(0, 0, 1))


def pump(mb, x, y, z0=0.2):
    mb.box((x, y, z0 + 0.05), (0.66, 1.2, 0.1), M_STEEL_DK)
    mb.box((x, y, z0 + 0.7), (0.52, 1.05, 1.2), M_WHITE)
    mb.box((x, y, z0 + 1.12), (0.535, 1.065, 0.12), M_BLUE)
    mb.box((x, y, z0 + 1.38), (0.4, 0.9, 0.16), M_WHITE)
    mb.box((x, y, z0 + 1.81), (0.58, 1.12, 0.7), M_BLUE, fm={"+z": M_SAND_RED})
    mb.box((x, y, z0 + 2.2), (0.6, 1.14, 0.08), M_SAND_RED)
    for sx in (-1, 1):
        f = "+x" if sx > 0 else "-x"
        for yy in (-0.26, 0.26):
            mb.panel((x + sx * 0.2905, y + yy, z0 + 1.9), 0.4, 0.28, f, M_SCREEN)
        mb.panel((x + sx * 0.2605, y, z0 + 0.62), 0.7, 0.4, f, M_SILVER)
        for yy in (-0.33, 0.33):
            hx, hz = x + sx * 0.3, z0 + 1.0
            mb.box((hx, y + yy, hz), (0.1, 0.17, 0.26), M_SAND_RED)
            mb.box((hx + sx * 0.06, y + yy, hz + 0.06), (0.06, 0.07, 0.2), M_RUBBER)
            mb.box((hx + sx * 0.05, y + yy, hz - 0.08), (0.03, 0.03, 0.12), M_SILVER)
            pts = spline([(x + sx * 0.24, y + yy * 0.75, z0 + 1.52), (x + sx * 0.46, y + yy * 0.85, z0 + 1.3),
                          (x + sx * 0.5, y + yy, z0 + 0.7), (x + sx * 0.4, y + yy, z0 + 0.55),
                          (hx + sx * 0.06, y + yy, hz - 0.04)], 2)
            mb.sweep(pts, 0.018, 5, M_RUBBER, caps=False)


def cone(mb, x, y):
    mb.box((x, y, 0.015), (0.38, 0.38, 0.03), M_RUBBER, skip=("-z",))
    prof = [(0.15, 0.03), (0.125, 0.18), (0.115, 0.22), (0.085, 0.38), (0.075, 0.42), (0.03, 0.68), (0.0, 0.7)]
    mb.lathe(prof, 12, [M_ORANGE, M_REFLECT, M_ORANGE, M_REFLECT, M_ORANGE, M_ORANGE], smooth=True)


def build_gas_station():
    it = Item("GasStation_Egypt", 25000, "station")
    mb = it.body
    X0, X1, Y1 = -20.0, 20.0, 30.0
    mb.face([(X0, 0, 0.02), (X1, 0, 0.02), (X1, Y1, 0.02), (X0, Y1, 0.02)], M_PAVING, out=(0, 0, 1))
    mb.face([(X0, 0, 0.0), (X1, 0, 0.0), (X1, 0, 0.02), (X0, 0, 0.02)], M_PAVING, out=(0, -1, 0))
    # yellow/black kerbs: street edge (between the two driveways) and both sides
    k = 0
    for xa, xb in ((-20, -14), (-4, 4), (14, 20)):
        x = xa
        while x < xb - 1e-6:
            mb.box((x + 0.5, 0.1, 0.095), (1.0, 0.2, 0.15), M_PY if k % 2 == 0 else M_PK, skip=("-z",))
            x += 1.0
            k += 1
    for sx in (-1, 1):
        for j in range(30):
            mb.box((sx * 19.9, j + 0.5, 0.095), (0.2, 1.0, 0.15), M_PY if j % 2 == 0 else M_PK, skip=("-z",))
    # back boundary wall
    mb.box((0, 29.9, 0.8), (40.0, 0.2, 1.6), M_RENDER, skip=("-z",))
    mb.box((0, 29.9, 1.66), (40.2, 0.3, 0.12), M_SAND_RED)
    # ---- canopy
    zb, zbt, ztt = 6.0, 7.15, 7.45
    canopy(mb, -12, 12, 6, 18, zb, zbt, ztt)
    for x in (-10, -6, -2, 2, 6, 10):
        for y in (8.5, 12.0, 15.5):
            mb.panel((x, y, zb - 0.006), 1.5, 0.6, "-z", M_CEIL_LIGHT)
            mb.panel((x, y, zb - 0.003), 1.65, 0.75, "-z", M_STEEL_DK)
    for sgn, nm, yy in ((-1, "CanopySign_Front", 6.0), (1, "CanopySign_Back", 18.0)):
        p = MB()
        sw, sh = 17.6, zbt - zb - 0.16
        c = (0, yy + sgn * 0.012, (zb + zbt) / 2)
        p.panel(c, sw, sh, "-y" if sgn < 0 else "+y", M_BLUE)
        it.panel_obj(nm, p, (sw, sh), c, (0, sgn, 0), "sign", color="#1554a3", text="#ffffff")
    # ---- pump islands, pillars, pumps, bollards
    for x in (-8.0, 0.0, 8.0):
        ny = 13
        for j in range(ny):
            y = 8.75 + 0.5 * (j + 0.5)
            sk = ["-z"] + (["-y"] if j > 0 else []) + (["+y"] if j < ny - 1 else [])
            mb.box((x, y, 0.11), (1.3, 0.5, 0.18), M_PY if j % 2 == 0 else M_PK, fm={"+z": M_CONC}, skip=sk)
        for y in (9.3, 14.7):
            mb.box((x, y, 0.2 + (zb - 0.2) / 2), (0.55, 0.55, zb - 0.2), M_SAND_RED, skip=("-z",))
            mb.box((x, y, 0.2 + 0.45), (0.62, 0.62, 0.9), M_SILVER, skip=("-z",))
        for y in (11.1, 12.9):
            pump(mb, x, y)
        for y in (8.45, 15.55):
            mb.cyl((x, y, 0.02), (x, y, 0.95), 0.085, 10, M_PY)
            mb.cyl((x, y, 0.5), (x, y, 0.7), 0.087, 10, M_PK, caps=False)
        mb.cyl((x + 0.4, 10.2, 0.2), (x + 0.4, 10.2, 0.75), 0.09, 10, M_SAND_RED)        # extinguisher
        mb.cyl((x + 0.4, 10.2, 0.75), (x + 0.4, 10.2, 0.82), 0.03, 6, M_BLACK)
    # ---- price pylon near the street
    px, py = -16.5, 2.6
    mb.box((px, py, 0.25), (3.2, 1.0, 0.5), M_FOOT, skip=("-z",))
    mb.box((px, py, 0.5 + 5.25), (2.8, 0.45, 10.5), M_SAND_RED, skip=("-z",))
    mb.box((px, py, 11.12), (3.0, 0.6, 0.25), M_SAND_RED)
    mb.box((px, py, 11.26), (3.05, 0.65, 0.04), M_WHITE)
    for s in (-1, 1):
        for zc_, hh in ((9.7, 2.0), (6.2, 4.4)):
            mb.panel((px, py + s * 0.2265, zc_), 2.56, hh + 0.16, "-y" if s < 0 else "+y", M_WHITE)
    pt = mat("PylonPanel_Blue", lin("#1554a3"), 0.35)
    pp = tmat("PylonPanel_PriceRows", "prices", 0.35)
    for s, suf in ((-1, ""), (1, "_Back")):
        for nm, zc_, hh, m, colr, txt in (("PylonPanel_Top", 9.7, 2.0, pt, "#1554a3", "#ffffff"),
                                          ("PylonPanel_Prices", 6.2, 4.4, pp, "#f6f6f3", "#c8202a")):
            p = MB()
            c = (px, py + s * 0.232, zc_)
            p.panel(c, 2.4, hh, "-y" if s < 0 else "+y", m)
            extra = {"rows": 4} if "Prices" in nm else {}
            it.panel_obj(nm + suf, p, (2.4, hh), c, (0, s, 0), "sign", color=colr, text=txt, **extra)
    # ---- convenience shop (14 x 8 m)
    SX0, SX1, SY0, SY1 = 3.0, 17.0, 21.0, 29.0
    mb.box((10, 20.5, 0.075), (15.0, 1.0, 0.15), M_CONC, skip=("-z",))                    # front step / pavement
    mb.bmm((SX0, SY0, 0.0), (SX1, SY1, 4.6), M_RENDER, skip=("-y", "-z"))
    mb.bmm((SX0 + 0.15, SY0 + 0.15, 0.15), (SX1 - 0.15, SY1 - 0.15, 3.3), M_RENDER, flip=True,
           fm={"-z": M_SHOP_FLOOR, "+z": M_WHITE}, skip=("-y",))
    mb.box((SX0 + 0.5, SY0 + 0.075, 2.3), (1.0, 0.15, 4.6), M_RENDER)                    # front piers
    mb.box((SX1 - 0.5, SY0 + 0.075, 2.3), (1.0, 0.15, 4.6), M_RENDER)
    mb.box((10, SY0 + 0.075, 3.95), (12.0, 0.15, 1.3), M_RENDER)                          # wall above the glass
    mb.bmm((SX0 - 0.03, SY0 - 0.03, 3.55), (SX1 + 0.03, SY1 + 0.03, 4.3), M_SAND_RED, skip=("-z", "+z"))  # red band
    mb.bmm((SX0 - 0.05, SY0 - 0.05, 4.6), (SX1 + 0.05, SY1 + 0.05, 4.68), M_STEEL)        # coping
    for k in range(9):
        x = 4.0 + 12.0 * k / 8
        mb.box((x, SY0 + 0.1, 1.75), (0.08, 0.1, 3.2), M_SILVER)                          # mullions
    mb.box((10, SY0 + 0.1, 0.19), (12.0, 0.1, 0.08), M_SILVER)
    mb.box((10, SY0 + 0.1, 3.31), (12.0, 0.1, 0.08), M_SILVER)
    mb.panel((10, SY0 + 0.1, 1.75), 12.0, 3.1, "-y", M_GLASS)
    mb.box((10, SY0 + 0.12, 2.5), (2.0, 0.06, 0.06), M_SILVER)                            # sliding door head
    for x in range(5):                                                                     # shelves inside
        gx = 5.2 + x * 2.4
        mb.box((gx, 25.0, 0.95), (1.6, 0.8, 1.6), M_GOODS, fm={"+z": M_WHITE})
    mb.box((15.0, 22.6, 0.55), (2.4, 0.7, 1.0), M_WHITE, fm={"+z": M_STEEL_DK})          # counter
    mb.panel((10, 28.84, 1.6), 13.0, 1.8, "-y", M_GOODS)
    for x in (6.0, 10.0, 14.0):
        mb.panel((x, 25.0, 3.29), 2.4, 0.3, "-z", M_CEIL_LIGHT)
    p = MB()
    c = (10.0, SY0 - 0.08, 3.92)
    p.box((10.0, SY0 - 0.04, 3.92), (9.0, 0.08, 0.95), M_BLUE, uvfit={"-y": (0, 0, 1, 1)})
    it.panel_obj("ShopSign", p, (9.0, 0.95), c, (0, -1, 0), "sign", color="#1554a3", text="#ffffff")
    # roof clutter: water tank, AC units, satellite dish
    mb.box((6.0, 27.0, 4.9), (1.4, 1.4, 0.1), M_STEEL)
    for sx in (-0.6, 0.6):
        for sy in (-0.6, 0.6):
            mb.box((6.0 + sx, 27.0 + sy, 4.75), (0.06, 0.06, 0.3), M_STEEL)
    mb.cyl((6.0, 27.0, 4.95), (6.0, 27.0, 6.05), 0.6, 16, M_BLACK)
    for x in (11.0, 13.0):
        mb.box((x, 26.5, 5.05), (1.0, 0.75, 0.9), M_WHITE)
        mb.cyl((x, 26.12, 5.05), (x, 26.11, 5.05), 0.3, 12, M_STEEL_DK)
    mb.cyl((15.5, 27.5, 4.6), (15.5, 27.5, 5.4), 0.03, 6, M_STEEL)
    mb.lathe([(0.0, 0.0), (0.3, 0.05), (0.45, 0.13)], 14, M_WHITE, smooth=True, mtx=TR(15.5, 27.4, 5.4) @ Rx(math.radians(-55)))
    # side wall: split AC + door
    for z in (2.6,):
        mb.box((SX1 + 0.16, 24.0, z), (0.3, 0.9, 0.6), M_WHITE)
    mb.box((SX1 + 0.02, 27.0, 1.05), (0.06, 1.0, 2.1), M_STEEL_DK)
    # ---- tyre / air corner (back-left)
    mb.box((-15.0, 25.0, 0.06), (8.0, 8.0, 0.12), M_CONC, skip=("-z",))
    mb.box((-15.0, 28.75, 1.45), (8.0, 0.3, 2.9), M_RENDER, skip=("-z",))
    mb.box((-15.0, 28.58, 2.6), (8.0, 0.04, 0.4), M_SAND_RED)
    for x in (-18.6, -11.4):
        mb.box((x, 22.4, 1.55), (0.2, 0.2, 2.9), M_SAND_RED)
    mb.box((-15.0, 25.7, 3.05), (8.0, 7.0, 0.12), M_BLUE, fm={"-z": M_WHITE})
    tyres = [(-17.6, 27.6, 4), (-16.8, 27.9, 3), (-17.2, 26.8, 2)]
    for x, y, n in tyres:
        for k in range(n):
            mb.torus((x, y, 0.12 + 0.11 + k * 0.22), 0.27, 0.11, M_TYRE, segR=12, segr=5)
    mb.torus((-15.8, 28.45, 0.42), 0.27, 0.11, M_TYRE, segR=12, segr=5, rot=Rx(math.radians(80)))
    mb.box((-12.8, 27.9, 0.12 + 0.55), (0.75, 0.5, 1.1), M_SAND_RED)
    mb.cyl((-12.8, 27.9, 1.2), (-12.8, 27.9, 1.3), 0.06, 8, M_SILVER)
    mb.cyl((-12.8, 27.66, 0.95), (-12.8, 27.63, 0.95), 0.1, 12, M_WHITE)                 # pressure gauge
    mb.lathe([(0.25, 0.0), (0.25, 1.0)], 12, M_SAND_RED, cap0=True, cap1=True,
             mtx=TR(-14.2, 28.2, 0.42) @ Ry(math.pi / 2))
    mb.torus((-12.0, 28.57, 1.5), 0.2, 0.02, M_RUBBER, segR=12, segr=4, rot=Rx(math.pi / 2))
    # ---- cones, bins
    for x, y in ((-6.0, 3.0), (-4.8, 3.2), (5.2, 3.1), (-11.2, 23.0), (-12.0, 22.7), (12.8, 8.6)):
        cone(mb, x, y)
    for x, y in ((-3.8, 12.0), (4.2, 12.0), (2.2, 20.6)):
        mb.lathe([(0.2, 0.02), (0.22, 0.85), (0.23, 0.9), (0.0, 0.92)], 12, M_BLUE, smooth=True, mtx=TR(x, y, 0))
    it.notes = "Small Egyptian fuel station: 24 x 12 m canopy (6 m clear) on 6 red pillars, 3 pump islands " \
               "(6 dispensers), price pylon, 14 x 8 m shop, tyre/air corner. Driveways x -14..-4 (in) and 4..14 (out)."
    return it.done()


# ================================================================== BUILD ALL
print("BUILDING ...")
BUILDERS = [
    build_billboard_unipole,
    build_billboard_double,
    build_sign_gantry,
    build_sign_roadside_post,
    build_sign_speed_limit,
    build_street_name_plate,
    build_lamp_flag_banner,
    lambda: build_palm_tower("PalmCellTower", 24.0, 30, 4, 7),
    lambda: build_palm_tower("PalmCellTower_B", 16.5, 24, 3, 19),
    lambda: build_jersey("JerseyBarrier_Segment", False),
    lambda: build_jersey("JerseyBarrier_Painted", True),
    lambda: build_kerb("Kerb_YellowBlack_Segment", [(-1.0, 0.0, M_PY), (0.0, 1.0, M_PK)]),
    lambda: build_kerb("Kerb_Yellow_1m", [(-0.5, 0.5, M_PY)]),
    lambda: build_kerb("Kerb_Black_1m", [(-0.5, 0.5, M_PK)]),
    build_bus_shelter,
    build_gas_station,
]
for fn in BUILDERS:
    ITEMS.append(fn())
BY_NAME = {it.name: it for it in ITEMS}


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
                              export_lights=False, export_cameras=False, export_tangents=(it.kind == "palm"))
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
    "description": "Heroes of Egypt roadside furniture kit (Cairo streets + Cairo-Ismailia Desert Road). One .glb per item, "
                   "built by Tools/blender_build_roadside_kit.py.",
    "coordinates": "Unity local space of the item root after glTFast import: x = Unity +X (glTFast mirrors Blender X), "
                   "y = up, z = +Z is the FRONT (the side drivers read). Origin = base centre on the ground "
                   "(GasStation_Egypt: centre of the forecourt's street edge, the station extends towards -Z).",
    "footprint": "[x, z] extent in metres (Unity axes); height in metres.",
    "panels": "Separate child objects (by 'object' name) whose UVs cover 0..1 (u left->right, v bottom->top as seen "
              "from the front). center = centre of the visible face, normal = facing direction, size = [width, height] "
              "in metres. role 'ad' = swap the base-colour texture; role 'sign'/'plate' = put text on top (keep it "
              "inside borderInset metres from the edge where given); role 'banner' = swappable fabric texture.",
    "colors": "sRGB 0..1",
    "items": jitems,
}
with open(OUT_JSON, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1)
fsync(OUT_JSON)
OUTPUTS.append(OUT_JSON)
print("WROTE_JSON", OUT_JSON)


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


M_SAND = ph_mat("Preview_Sand", "sand_01", 6.0, (0.62, 0.5, 0.36))
M_ASPH = ph_mat("Preview_Asphalt", "asphalt_02", 5.0, (0.08, 0.08, 0.09))
M_LINE = mat("Preview_LaneLine", lin("#e9e6dc"), 0.6)
M_LINE_Y = mat("Preview_EdgeLine_Yellow", lin("#e8b520"), 0.6)

# ------------------------------------------------------------------ optional per-item check renders
if CHECK and not NORENDER:
    os.makedirs(CHECK, exist_ok=True)
    gnd = MB()
    gnd.face([(-200, -200, -0.003), (200, -200, -0.003), (200, 200, -0.003), (-200, 200, -0.003)], M_SAND, out=(0, 0, 1))
    gob = gnd.finish("Check_Ground")
    for it in ITEMS:
        if CHECK_ONLY and it.name not in CHECK_ONLY:
            continue
        for o in ITEMS:
            hide = o is not it
            o.root.hide_render = hide
            for c in o.root.children_recursive:
                c.hide_render = hide
        lo, hi = bounds(it)
        c = (lo + hi) / 2
        r = max((hi - lo).length / 2, 0.5)
        d = Vector((-0.5, -1.0, 0.32)).normalized()
        aim(c + d * r * 3.0, c, 35)
        render(os.path.join(CHECK, it.name + ".png"), 900, 700, 12)
        if it.kind in ("billboard", "palm", "sign", "station"):
            d2 = Vector((0.75, 0.9, 0.4)).normalized()
            aim(c + d2 * r * 3.0, c, 35)
            render(os.path.join(CHECK, it.name + "_back.png"), 900, 700, 12)
    for o in ITEMS:
        o.root.hide_render = False
        for c in o.root.children_recursive:
            c.hide_render = False
    bpy.data.objects.remove(gob)

# ------------------------------------------------------------------ preview scene: everything along a short road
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


env = MB()
env.face([(-260, -200, -0.004), (260, -200, -0.004), (260, 300, -0.004), (-260, 300, -0.004)], M_SAND, out=(0, 0, 1))
# main road along X (two carriageways + median), side road along +Y at x 22..36 with a median at x 29
RY0, RY1 = -16.0, -2.0
env.face([(-260, RY0, 0.0), (260, RY0, 0.0), (260, RY1, 0.0), (-260, RY1, 0.0)], M_ASPH, out=(0, 0, 1))
SRX = 31.0                                        # side-road centre line (x)
env.face([(SRX - 7, RY1, 0.0), (SRX + 7, RY1, 0.0), (SRX + 7, 300, 0.0), (SRX - 7, 300, 0.0)], M_ASPH, out=(0, 0, 1))
for x in range(-250, 250, 9):
    for yl in (-12.5, -5.5):
        env.face([(x, yl - 0.07, 0.004), (x + 4.5, yl - 0.07, 0.004), (x + 4.5, yl + 0.07, 0.004),
                  (x, yl + 0.07, 0.004)], M_LINE, out=(0, 0, 1))
for yl in (RY0 + 0.35, RY1 - 0.35):
    env.face([(-260, yl - 0.08, 0.004), (260, yl - 0.08, 0.004), (260, yl + 0.08, 0.004), (-260, yl + 0.08, 0.004)],
             M_LINE_Y, out=(0, 0, 1))
for y in range(4, 300, 9):
    for xl in (SRX - 3.5, SRX + 3.5):
        env.face([(xl - 0.07, y, 0.004), (xl + 0.07, y, 0.004), (xl + 0.07, y + 4.5, 0.004), (xl - 0.07, y + 4.5, 0.004)],
                 M_LINE, out=(0, 0, 1))
env.finish("Preview_Environment")

PALM_A = (-1.0, 6.0)
place("GasStation_Egypt", (-36.0, 0.0, 0.0))
place("Billboard_Unipole", (-10.0, 15.0, 0.0))
place("PalmCellTower", (*PALM_A, 0.0), math.radians(20))
place("PalmCellTower_B", (5.0, 19.0, 0.0), math.radians(-40))
place("Billboard_Double", (15.0, 21.0, 0.0))
place("Sign_Gantry", (SRX, 16.0, 0.0))
place("Lamp_FlagBanner", (SRX, 34.0, 0.0))
place("Lamp_FlagBanner", (SRX, 62.0, 0.0), copy=True)
place("Sign_RoadsidePost", (21.0, 2.6, 0.0))
place("BusShelter_Cairo", (-8.0, 2.4, 0.0))
place("Sign_SpeedLimit", (8.0, 1.4, 0.0))
place("StreetNamePlate", (-12.6, 0.9, 0.0))
x = -16.0
k = 0
while x < 23.0:                                   # far-side kerb line (road side faces -Y)
    place("Kerb_YellowBlack_Segment", (x + 1.0, RY1 + 0.08, 0.0), copy=k > 0)
    x += 2.0
    k += 1
for j in range(6):                                # side-road kerb, alternating single-colour 1 m blocks
    place("Kerb_Yellow_1m" if j % 2 == 0 else "Kerb_Black_1m", (SRX - 7.08, -1.5 + j, 0.0), math.radians(90),
          copy=j > 1)
x = -120.0
k = 0
while x < 120.0:                                  # median: plain + painted New-Jersey barriers
    nm = "JerseyBarrier_Painted" if (k // 4) % 2 == 0 else "JerseyBarrier_Segment"
    first = (nm == "JerseyBarrier_Painted" and k == 0) or (nm == "JerseyBarrier_Segment" and k == 4)
    place(nm, (x + 1.5, -9.0, 0.0), copy=not first)
    x += 3.02
    k += 1
y = 6.0
while y < 140.0:                                  # side-road median barriers (gaps at the lamps)
    if not any(abs(y + 1.5 - ly) < 2.2 for ly in (34.0, 62.0)):
        place("JerseyBarrier_Segment", (SRX, y + 1.5, 0.0), math.radians(90), copy=True)
    y += 3.02

if not NORENDER:
    aim((-6.0, -42.0, 15.0), (-6.0, 12.0, 7.5), 20)
    if render(PREVIEW_KIT, 2400, 1200, 24):
        OUTPUTS.append(PREVIEW_KIT)
    pa = Vector((*PALM_A, 0.0))
    aim(pa + Vector((-12.0, -16.0, 16.0)), pa + Vector((0.0, 0.0, 20.5)), 28)
    if render(PREVIEW_PALM, 1080, 1440, 32):
        OUTPUTS.append(PREVIEW_PALM)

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
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
