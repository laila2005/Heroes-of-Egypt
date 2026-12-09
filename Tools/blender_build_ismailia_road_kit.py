"""Build the CAIRO-ISMAILIA DESERT ROAD buildings kit for Heroes of Egypt (gated-compound towers, ficus hedge,
glass office block with a rooftop sign) from the reference photos in Reference/Roads_IsmailiaRoad.

Run headless (re-runnable, overwrites its outputs):
  blender --background --factory-startup --python blender_build_ismailia_road_kit.py -- [project_root] [--norender]
          [--check=<dir>]   (optional extra per-item inspection renders written to <dir>)

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/IsmailiaRoad/<Item>.glb               one item per file, real metres
  HeroesOfEgypt/Assets/_Project/Art/IsmailiaRoad/ismailia_road_kit.json   sizes + writable panels (Unity coords)
  Blender/preview_ismailia_kit.png                                         Cycles CPU preview, all items side by side

Items:
  CompoundTower_A   12-storey compound tower, 4 corner blocks (front pair rises a storey higher) with hip roofs
  CompoundTower_B   10-storey variant: central front tower + projecting end wings + rear tower, lighter tone
  CompoundTower_C   6-storey long block with three 7-storey pavilions, deeper tone
  Hedge_Ficus       10 m clipped ficus hedge wall, tiles end to end along X (periodic lumps + seamless UVs/normals)
  OfficeGlass_Block 9-storey glass office block, curved 3-storey glass podium, steel rooftop frame + RoofSign panel

Orientation / origin (every item):
  The FRONT (the face drivers read) faces Blender -Y (= Unity +Z after glTFast). Origin = base centre on the ground.
Hierarchy in each .glb:  <Item> (empty) -> <Item>_Body (all fixed geometry, several materials)
                                        -> writable panels as separate objects with UVs 0..1 (RoofSign)
Materials: Principled BSDF only (base colour / roughness / metallic + packed numpy PNG textures; the hedge also has a
normal map), one UV set. Facade detail (windows, balconies, railings, arches) lives in tiling per-bay textures;
geometry carries the massing, recessed bays, cornices, slab lips, hip roofs, water tanks and AC units.
No text and no real logos anywhere in the textures.

Helpers (numpy textures, Canvas, mat, MB mesh builder, glb export, manifest) are copied from
blender_build_roadside_kit.py (that script runs its whole build when imported, so it is not imported).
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
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "IsmailiaRoad")
OUT_JSON = os.path.join(OUT_DIR, "ismailia_road_kit.json")
PREVIEW = os.path.join(ROOT, "Blender", "preview_ismailia_kit.png")
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")
os.makedirs(OUT_DIR, exist_ok=True)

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


def shade(c, f):
    return np.clip(col(c) * f, 0, 1)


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


def _shape_mask(X, Y, x0, y0, x1, y1, arch):
    """rectangle, or a round-headed arch (semicircle of radius (x1-x0)/2 on top of a rectangle)"""
    m = (X >= x0) & (X <= x1) & (Y <= y1)
    if arch:
        r = (x1 - x0) / 2
        cx, cy = (x0 + x1) / 2, y0 + r
        return m & ((Y >= cy) | ((X - cx) ** 2 + (Y - cy) ** 2 <= r * r))
    return m & (Y >= y0)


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

    def shape(self, x0, y0, x1, y1, c, arch=False):
        w = self.win(x0, y0, x1, y1)
        if w:
            sl, X, Y = w
            X, Y = np.broadcast_arrays(X, Y)
            self.put(sl, _shape_mask(X, Y, x0, y0, x1, y1, arch), c)

    def gshape(self, x0, y0, x1, y1, c0, c1, arch=False, a=1.0):
        """vertical gradient c0 (top) -> c1 (bottom) inside a rect / arch; a < 1 blends over what is there"""
        w = self.win(x0, y0, x1, y1)
        if not w:
            return
        sl, X, Y = w
        X, Y = np.broadcast_arrays(X, Y)
        m = _shape_mask(X, Y, x0, y0, x1, y1, arch)
        if not m.any():
            return
        t = np.clip((Y - y0) / max(1e-6, y1 - y0), 0, 1)[..., None]
        cimg = col(c0) * (1 - t) + col(c1) * t
        sub = self.img[sl]
        sub[m] = sub[m] * (1 - a) + cimg[m] * a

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


def tex_render(base, res=256, seed=14):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= (0.93 + 0.09 * fbm(res, res, (4, 8, 32, 64), (0.3, 0.3, 0.2, 0.2), rng))[..., None]
    st = vnoise(res, res, 5, rng)
    img *= (1 - 0.08 * np.clip((st - 0.55) * 3, 0, 1))[..., None]
    return img


def finish_wall(img, seed, amt=0.12):
    """tileable low-frequency render mottling over a finished facade module"""
    rng = np.random.default_rng(seed)
    H, W = img.shape[:2]
    n = fbm(H, W, (3, 6, 16, 48), (0.35, 0.3, 0.2, 0.15), rng)
    return np.clip(img * (1 - amt / 2 + amt * n)[..., None], 0, 1)


# ================================================================== compound-tower facade modules
# One texture = one bay x one storey, drawn in metres (bottom edge of the texture = floor level of the storey).
# Walls repeat it an integer number of times across a facade segment and once per storey vertically.
PAL_A = dict(render="#D4A676", bay="#8C5B47", trim="#ECD9B3", base="#B08660", glass="#252d34", glass_hi="#5f7382",
             frame="#ecebe5", rail="#1c1c1c", shadow="#4d372b", shadow_top="#2a1d16", int_frame="#857b70",
             int_glass="#20262b", int_glass_hi="#3d4852")
PAL_B = dict(PAL_A, render="#DDB085", bay="#966150", trim="#F1E1C2", base="#B98F69")
PAL_C = dict(PAL_A, render="#CB9B6A", bay="#82523E", trim="#E6CFA4", base="#A57C57")
BROWN_KINDS = ("winb", "balc", "groundb", "plainb")


def draw_window(cv, cx, yt, yb, w, P, bg, arched=False, juliet=True, s=0.16):
    """cream-surround window: white uPVC frame, dark glass with a sky-reflection gradient, Juliet railing"""
    trim = P["trim"]
    cv.gshape(cx - w / 2 - s + 0.05, yb + s + 0.1, cx + w / 2 + s - 0.05, yb + s + 0.9, shade(bg, 0.86), col(bg), a=0.8)
    cv.shape(cx - w / 2 - s, yt - s, cx + w / 2 + s, yb + s, trim, arched)
    cv.rect(cx - w / 2 - s - 0.07, yb + s - 0.03, cx + w / 2 + s + 0.07, yb + s + 0.09, shade(trim, 1.04))  # sill
    cv.rect(cx - w / 2 - s - 0.07, yb + s + 0.09, cx + w / 2 + s + 0.07, yb + s + 0.13, shade(bg, 0.68))
    if arched:      # keystone
        cv.poly([(cx - 0.10, yt - s - 0.07), (cx + 0.10, yt - s - 0.07), (cx + 0.07, yt + 0.07), (cx - 0.07, yt + 0.07)],
                shade(trim, 0.92))
    cv.shape(cx - w / 2, yt, cx + w / 2, yb, P["frame"], arched)
    f = 0.055
    cv.gshape(cx - w / 2 + f, yt + f, cx + w / 2 - f, yb - f, P["glass_hi"], P["glass"], arched)
    cv.rect(cx - 0.03, yt + (w / 2 if arched else 0.0), cx + 0.03, yb - f, P["frame"])          # mullion
    ty = yt + (w / 2 if arched else 0.42)
    cv.rect(cx - w / 2 + f, ty - 0.025, cx + w / 2 - f, ty + 0.025, P["frame"])                   # transom
    if juliet:
        rail = P["rail"]
        r0 = yb - 0.55
        cv.rect(cx - w / 2 - 0.03, r0, cx + w / 2 + 0.03, r0 + 0.045, rail)
        cv.rect(cx - w / 2 - 0.03, yb - 0.07, cx + w / 2 + 0.03, yb - 0.025, rail)
        x = cx - w / 2 + 0.05
        while x < cx + w / 2 - 0.02:
            cv.rect(x - 0.012, r0, x + 0.012, yb - 0.025, rail)
            x += 0.105


def draw_recess(cv, x0, x1, yt, yb, P, bg, arched=False, door=True, tw=0.12):
    """recessed balcony / loggia opening: trim surround, shadowed interior, door at the back, dark metal railing"""
    cv.shape(x0 - tw, yt - tw, x1 + tw, yb, P["trim"], arched)
    cv.gshape(x0, yt, x1, yb, P["shadow_top"], P["shadow"], arched)
    r = (x1 - x0) / 2 if arched else 0.0
    cv.gshape(x0, yt + r, x0 + 0.2, yb, shade(bg, 0.5), shade(bg, 0.6))                       # lit side jamb
    if door:
        dx = (x0 + x1) / 2 + 0.1
        dw = min(1.5, (x1 - x0) * 0.5)
        top = max(yt + r + 0.15, yb - 2.2)
        cv.rect(dx - dw / 2, top, dx + dw / 2, yb, P["int_frame"])
        cv.gshape(dx - dw / 2 + 0.06, top + 0.06, dx + dw / 2 - 0.06, yb - 0.02, P["int_glass_hi"], P["int_glass"])
        cv.rect(dx - 0.025, top, dx + 0.025, yb, P["int_frame"])
    rail = P["rail"]
    r0 = yb - 1.05
    cv.rect(x0, r0, x1, r0 + 0.055, rail)
    cv.rect(x0, yb - 0.09, x1, yb - 0.035, rail)
    x = x0 + 0.06
    while x < x1 - 0.03:
        cv.rect(x - 0.013, r0, x + 0.013, yb - 0.035, rail)
        x += 0.12


def tex_module(kind, P, bw, fh, seed):
    bg = P["bay"] if kind in BROWN_KINDS else P["render"]
    cv = Canvas(256, 256, bw, fh, bg, ss=2)
    cx = bw / 2
    if kind in ("win", "winb"):
        draw_window(cv, cx, fh - 0.95 - 1.45, fh - 0.95, 1.30, P, bg)
    elif kind == "arch":
        draw_window(cv, cx, fh - 0.95 - 1.65, fh - 0.95, 1.20, P, bg, arched=True)
    elif kind in ("ground", "groundb"):
        base = P["base"]
        cv.rect(0, fh - 0.8, bw, fh, base)
        cv.rect(0, fh - 0.8, bw, fh - 0.74, shade(base, 1.12))
        cv.rect(0, fh - 0.43, bw, fh - 0.41, shade(base, 0.78))
        for xx in (0.0, bw / 2, bw):
            cv.rect(xx - 0.01, fh - 0.74, xx + 0.01, fh - 0.43, shade(base, 0.78))
        draw_window(cv, cx, fh - 1.15 - 1.55, fh - 1.15, 1.30, P, bg, juliet=False)
        x = cx - 0.6
        while x < cx + 0.65:                                                               # security grille
            cv.rect(x - 0.013, fh - 1.15 - 1.5, x + 0.013, fh - 1.2, P["rail"])
            x += 0.15
    elif kind == "balc":
        draw_recess(cv, 0.72, bw - 0.72, 0.62, fh, P, bg)
    elif kind == "loggia":
        draw_recess(cv, 0.45, bw - 0.45, 0.30, fh, P, bg, arched=True)
    elif kind == "belv":
        draw_recess(cv, cx - 0.62, cx + 0.62, 0.32, fh, P, bg, arched=True, door=False)
    img, _ = cv.out()
    return finish_wall(img, seed)


def tex_roof_tiles(res=256, tile=1.5, seed=31):
    """terracotta barrel tiles: courses across v (up the slope), barrels across u (along the eave)"""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32) + 0.5
    X, Y = xx / res * tile, yy / res * tile
    course, pitch = tile / 6, tile / 6
    row = np.floor(Y / course).astype(int)
    off = (row % 2) * pitch / 2
    ci = np.floor((X + off) / pitch).astype(int)
    ph = ((X + off) % pitch) / pitch
    fy = (Y % course) / course
    sh = 0.6 + 0.48 * np.sin(np.pi * ph) ** 0.7
    sh *= 1 - 0.5 * np.clip((0.18 - fy) / 0.18, 0, 1)
    tone = rng.uniform(0.86, 1.12, (64, 64))[row % 64, ci % 64]
    dark = (rng.random((64, 64)) < 0.16)[row % 64, ci % 64]
    base = np.where(dark[..., None], hexc("#94462c"), hexc("#b65c3a")).astype(np.float32)
    img = base * (sh * tone)[..., None]
    return np.clip(grime(img, 0.1, 4), 0, 1)


def tex_ac_front(w=0.82, h=0.55):
    cv = Canvas(128, 96, w, h, "#e3e3de", ss=2)
    cv.rect(0.04, 0.06, 0.24, 0.49, "#d2d2cc")
    cv.disk(0.54, 0.275, 0.205, "#bdbdb7")
    cv.disk(0.54, 0.275, 0.19, "#3a3c3d")
    y = 0.095
    while y < 0.46:
        cv.rect(0.35, y, 0.73, y + 0.008, "#c9c9c3")
        y += 0.03
    cv.disk(0.54, 0.275, 0.035, "#9a9a95")
    img, _ = cv.out()
    return grime(img, 0.06, 4)


# ================================================================== office facade textures
def tex_office_glass(bw=9.0, fh=3.4, sp=0.8, seed=41):
    """one storey of curtain wall: teal-grey panes (random tint / blinds / dark rooms / open vents), grey mullions"""
    rng = random.Random(seed)
    cv = Canvas(512, 256, bw, fh, "#83888d", ss=2)
    gy = fh - sp
    tones = [("#c6d5d6", "#93abaf"), ("#b6c9cb", "#86a0a6"), ("#aac0c3", "#7a959c"), ("#9fb6bb", "#6e8992"),
             ("#cfdcdd", "#a0b5b7")]
    n = max(1, int(round(bw / 1.5)))
    pw = bw / n
    for i in range(n):
        x0, x1 = i * pw, (i + 1) * pw
        hi, lo = tones[rng.randrange(len(tones))]
        cv.gshape(x0, 0, x1, gy, hi, lo)
        r = rng.random()
        if r < 0.22:
            cv.gshape(x0 + 0.05, 0.08, x1 - 0.05, rng.uniform(0.6, gy - 0.3), "#cdd1ca", "#b7beb9", a=0.55)
        elif r < 0.36:
            cv.gshape(x0, 0.0, x1, gy, "#5d727b", "#3d505a", a=0.7)
        if rng.random() < 0.16:
            cv.rect(x0 + 0.12, 0.14, x1 - 0.12, 0.92, "#4a5c66")
        # diagonal sky-reflection sheen
        cv.gshape(x0, 0.0, x1, gy * 0.45, shade(hi, 1.05), shade(hi, 0.98), a=0.35)
    for i in range(n + 1):
        cv.rect(i * pw - 0.04, 0, i * pw + 0.04, gy, "#5f656a")
    cv.rect(0, 0, bw, 0.07, "#5f656a")
    cv.rect(0, 0.97, bw, 1.02, "#686e73")
    cv.rect(0, gy - 0.07, bw, gy, "#5f656a")
    cv.rect(0, gy, bw, fh, "#878c91")
    img, _ = cv.out()
    return grime(img, 0.04, 6)


def tex_office_balcony(bw=4.5, fh=3.4, sp=0.8):
    cv = Canvas(256, 256, bw, fh, "#878c91", ss=2)
    gy = fh - sp
    cv.gshape(0.25, 0, bw - 0.25, gy, "#202629", "#3b4246")
    cv.gshape(0.25, 0.0, 0.5, gy, "#5d6368", "#6c7277")
    cv.rect(0.62, 0.32, bw - 0.62, gy, "#8e9498")
    cv.gshape(0.68, 0.38, bw - 0.68, gy - 0.02, "#5b6f78", "#33424a")
    for x in np.linspace(0.62, bw - 0.62, 4):
        cv.rect(x - 0.03, 0.32, x + 0.03, gy, "#8e9498")
    cv.rect(bw - 1.35, gy - 0.62, bw - 0.45, gy - 0.02, "#dcdcd7")
    cv.disk(bw - 0.78, gy - 0.32, 0.2, "#4a4c4d")
    cv.gshape(0.25, gy - 1.05, bw - 0.25, gy, "#bdd0d2", "#9db5b8", a=0.5)
    cv.rect(0.25, gy - 1.1, bw - 0.25, gy - 1.04, "#c6cacd")
    for x in (0.28, bw / 2, bw - 0.28):
        cv.rect(x - 0.025, gy - 1.05, x + 0.025, gy, "#b5b9bc")
    cv.rect(0, 0, 0.25, gy, "#7e8388")
    cv.rect(bw - 0.25, 0, bw, gy, "#7e8388")
    cv.rect(0, gy, bw, fh, "#878c91")
    img, _ = cv.out()
    return grime(img, 0.05, 4)


def tex_podium_glass(bw=6.0, fh=4.0, seed=45):
    """podium curtain wall: 4 x 3 panes per storey, light grey-teal with scattered dark-blue panes"""
    rng = random.Random(seed)
    cv = Canvas(384, 256, bw, fh, "#575c60", ss=2)
    cols, rows, band = 4, 3, 0.28
    pw, ph = bw / cols, (fh - band) / rows
    for i in range(cols):
        for j in range(rows):
            x0, y0 = i * pw, j * ph
            r = rng.random()
            if r < 0.05:
                hi, lo = "#5d7593", "#3f5675"
            elif r < 0.25:
                hi, lo = "#d3dfe0", "#a9bfc2"
            elif r < 0.37:
                hi, lo = "#9fb3b8", "#78959d"
            else:
                hi, lo = "#c0d2d4", "#97afb3"
            cv.gshape(x0, y0, x0 + pw, y0 + ph, hi, lo)
            if rng.random() < 0.25:
                cv.rect(x0 + 0.1, y0 + ph * 0.55, x0 + pw - 0.1, y0 + ph - 0.05, "#7d8f94")
    for i in range(cols + 1):
        cv.rect(i * pw - 0.045, 0, i * pw + 0.045, fh - band, "#55595d")
    for j in range(rows + 1):
        y = j * ph
        cv.rect(0, y - 0.04, bw, y + 0.04, "#55595d")
    cv.rect(0, fh - band, bw, fh, "#62676b")
    img, _ = cv.out()
    return grime(img, 0.04, 5)


def tex_lobby(bw=6.0, fh=4.2):
    cv = Canvas(256, 256, bw, fh, "#6d7277", ss=2)
    cv.gshape(0, 0.4, bw, fh - 0.3, "#4c636d", "#222e35")
    for x in np.arange(0.0, bw + 0.01, 1.5):
        cv.rect(x - 0.05, 0.4, x + 0.05, fh - 0.3, "#3f4449")
    cv.rect(0, 1.45, bw, 1.52, "#3f4449")
    cv.rect(bw / 2 - 0.9, 1.6, bw / 2 + 0.9, fh - 0.3, "#1a2329")
    cv.rect(bw / 2 - 0.03, 1.6, bw / 2 + 0.03, fh - 0.3, "#8d9398")
    cv.rect(0, fh - 0.3, bw, fh, "#5a5f63")
    cv.rect(0, 0, bw, 0.4, "#7a7f84")
    img, _ = cv.out()
    return grime(img, 0.05, 4)


SIGN_BG = "#2b2f33"
SIGN_FG = "#ece6d6"


def tex_sign_blank(w=16.0, h=3.0):
    cv = Canvas(1024, 192, w, h, SIGN_BG, ss=1)
    cv.rrect_ring(0.04, 0.04, w - 0.04, h - 0.04, 0.05, 0.06, shade(SIGN_BG, 1.35))
    img, _ = cv.out()
    return grime(img, 0.04, 4)


# ================================================================== hedge textures
def tex_leaves(res=512, size=2.5, seed=51):
    """tileable clipped-ficus foliage: three layers of small glossy leaves over dark gaps; returns (colour, normal)"""
    rng = np.random.default_rng(seed)
    cv = Canvas(res, res, size, size, "#142010", ss=2)
    greens = [hexc(c) for c in ("#2b3c21", "#36492a", "#41552e", "#4d6034", "#3a4f2b", "#58693b", "#31442a")]
    for count, b0, b1 in ((1500, 0.5, 0.7), (1400, 0.72, 0.92), (1200, 0.92, 1.15)):
        for _ in range(count):
            x, y = rng.uniform(0, size, 2)
            Lf = rng.uniform(0.055, 0.095)
            Wf = Lf * rng.uniform(0.42, 0.56)
            a = rng.uniform(0, TAU)
            ca, sa = math.cos(a), math.sin(a)
            c = greens[int(rng.integers(len(greens)))] * rng.uniform(b0, b1)
            half = [(-0.5, 0.0), (-0.3, 0.42), (0.0, 0.5), (0.3, 0.4), (0.5, 0.0)]
            full = half + [(0.3, -0.4), (0.0, -0.5), (-0.3, -0.42)]
            P = lambda pts, ox, oy: [(x + ox + ca * u * Lf - sa * v * Wf, y + oy + sa * u * Lf + ca * v * Wf)
                                     for u, v in pts]
            for ox in (-size, 0.0, size):
                if not (-0.06 < x + ox < size + 0.06):
                    continue
                for oy in (-size, 0.0, size):
                    if not (-0.06 < y + oy < size + 0.06):
                        continue
                    cv.poly(P(full, ox, oy), c)
                    cv.poly(P(half, ox, oy), np.clip(c * 1.16, 0, 1))
    img, _ = cv.out()
    H, W = img.shape[:2]
    clump = fbm(H, W, (3, 6, 12), (0.5, 0.3, 0.2), rng)
    img = np.clip(img * (0.78 + 0.42 * clump)[..., None], 0, 1)
    lum = img.mean(axis=2)
    h = lum.copy()
    for _ in range(2):
        h = (h + np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1)) / 5.0
    dxh = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dyh = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    k = 6.0
    nx, ny, nz = -dxh * k, dyh * k, np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nrm = np.stack([nx / ln, ny / ln, nz / ln], -1) * 0.5 + 0.5
    return img, nrm


# ------------------------------------------------------------------ images + materials (Principled BSDF only)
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


def imat(name, img, rough=0.85, tile=1.0, metal=0.0, **kw):
    return mat(name, (1, 1, 1), rough, metal, image=make_image("tx_" + name.lower(), img), tile=tile, **kw)


print("TEXTURES ...")
M_TILES = imat("Roof_Tiles_Terracotta", tex_roof_tiles(), 0.72, tile=1.5)
M_ROOFC = imat("Roof_Concrete", tex_concrete("#bcb19f", seed=12), 0.92, tile=3.0)
M_AC = mat("AC_Unit_White", lin("#e3e3de"), 0.5)
M_AC_FRONT = imat("AC_Unit_Front", tex_ac_front(), 0.5)
M_TANK_W = mat("WaterTank_White", lin("#e9e9e5"), 0.45)
M_TANK_K = mat("WaterTank_Black", lin("#262626"), 0.45)
M_DOOR = mat("Door_Steel_Dark", lin("#3a3633"), 0.55, 0.3)
M_STEEL_DK = mat("Steel_Painted_Dark", lin("#3a3e42"), 0.5, 0.45)
M_STEEL = mat("Steel_Painted_Grey", lin("#6c7175"), 0.5, 0.5)
M_OGLASS = imat("Office_CurtainWall", tex_office_glass(), 0.15)
M_OBALC = imat("Office_Balcony", tex_office_balcony(), 0.45)
M_POD = imat("Office_PodiumGlass", tex_podium_glass(), 0.15)
M_LOBBY = imat("Office_Lobby", tex_lobby(), 0.3)
M_OGREY = imat("Office_Cladding_Grey", tex_render("#8e9297", seed=61), 0.7, tile=3.0)
M_OGREY_DK = imat("Office_Cladding_Dark", tex_render("#56595e", seed=62), 0.7, tile=3.0)
M_OROOF = imat("Office_Roof", tex_concrete("#a9a8a2", seed=63), 0.92, tile=3.0)
M_SIGN_BLANK = imat("RoofSign_Blank", tex_sign_blank(), 0.5)
LEAF_C, LEAF_N = tex_leaves()
M_HEDGE = mat("Hedge_Ficus_Leaves", (1, 1, 1), 0.78, image=make_image("tx_hedge_ficus_leaves", LEAF_C),
              normal=make_image("tx_hedge_ficus_leaves_normal", LEAF_N, noncolor=True), tile=2.5)
print("SHARED_TEXTURES_DONE %.1fs" % (time.time() - T_START))


class Mod:
    """facade module: material + nominal bay width + storey height; plain = fallback for narrow segments;
    lip = add a slab-edge lip at each storey floor; ac = window slots that can carry a split-AC unit"""

    def __init__(self, m, bay, fh, min_w=0.0, plain=None, lip=False, ac=False):
        self.m, self.bay, self.fh, self.min_w, self.plain, self.lip, self.ac = m, bay, fh, min_w, plain, lip, ac


def tower_mods(tag, P, gh, fh, seed):
    def M(kind, bw, h, s):
        return mat("%s_%s" % (tag, kind.capitalize()), (1, 1, 1), 0.86,
                   image=make_image("tx_%s_%s" % (tag.lower(), kind), tex_module(kind, P, bw, h, seed + s)), tile=4.0)
    T = {}
    T["plain"] = Mod(M("plain", 4.0, fh, 1), 4.0, fh)
    T["plainb"] = Mod(M("plainb", 4.0, fh, 2), 4.0, fh)
    T["win"] = Mod(M("win", 2.8, fh, 3), 2.75, fh, min_w=2.2, plain=T["plain"], ac=True)
    T["arch"] = Mod(M("arch", 2.8, fh, 4), 2.75, fh, min_w=2.2, plain=T["plain"])
    T["winb"] = Mod(M("winb", 2.8, fh, 5), 2.6, fh, min_w=2.2, plain=T["plainb"], ac=True)
    T["balc"] = Mod(M("balc", 3.6, fh, 6), 3.6, fh, min_w=2.6, plain=T["plainb"], lip=True)
    T["loggia"] = Mod(M("loggia", 3.6, fh, 7), 3.6, fh, min_w=2.6, plain=T["plain"], lip=True)
    T["belv"] = Mod(M("belv", 2.75, fh, 8), 2.75, fh, min_w=2.0, plain=T["plain"])
    T["ground"] = Mod(M("ground", 2.8, gh, 9), 2.75, gh, min_w=2.2, plain=T["plain"])
    T["groundb"] = Mod(M("groundb", 2.8, gh, 10), 2.75, gh, min_w=2.2, plain=T["plainb"])
    T["trim"] = mat(tag + "_Trim", (1, 1, 1), 0.8, image=make_image("tx_%s_trim" % tag.lower(),
                                                                   tex_render(P["trim"], seed=seed + 20)), tile=2.0)
    return T


GH, FH = 3.2, 2.9          # ground-floor and typical storey heights of the compound towers
MODS = {"A": tower_mods("CTA", PAL_A, GH, FH, 100), "B": tower_mods("CTB", PAL_B, GH, FH, 200),
        "C": tower_mods("CTC", PAL_C, GH, FH, 300)}
print("TOWER_TEXTURES_DONE %.1fs" % (time.time() - T_START))

# ------------------------------------------------------------------ mesh builder
SIDES = {"-z": lambda a, b: [(a[0], a[1], a[2]), (a[0], b[1], a[2]), (b[0], b[1], a[2]), (b[0], a[1], a[2])],
         "+z": lambda a, b: [(a[0], a[1], b[2]), (b[0], a[1], b[2]), (b[0], b[1], b[2]), (a[0], b[1], b[2])],
         "-y": lambda a, b: [(a[0], a[1], a[2]), (b[0], a[1], a[2]), (b[0], a[1], b[2]), (a[0], a[1], b[2])],
         "+y": lambda a, b: [(b[0], b[1], a[2]), (a[0], b[1], a[2]), (a[0], b[1], b[2]), (b[0], b[1], b[2])],
         "-x": lambda a, b: [(a[0], b[1], a[2]), (a[0], a[1], a[2]), (a[0], a[1], b[2]), (a[0], b[1], b[2])],
         "+x": lambda a, b: [(b[0], a[1], a[2]), (b[0], b[1], a[2]), (b[0], b[1], b[2]), (b[0], a[1], b[2])]}

Rz = lambda a: Matrix.Rotation(a, 4, "Z")
Rx = lambda a: Matrix.Rotation(a, 4, "X")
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

    def lathe(self, prof, segs, m, smooth=True, cap0=False, cap1=False, mtx=None, phase=0.0):
        """revolve (r, z) profile about local Z; profile going UP with r > 0 -> outward normals."""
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

    def cyl(self, p0, p1, r, segs, m, caps=True, r1=None, smooth=True, phase=0.0):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.lathe([(r, 0), (r if r1 is None else r1, d.length)], segs, m, smooth, caps, caps,
                   mtx=Matrix.Translation(p0) @ rot, phase=phase)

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

    def finish(self, name, parent=None):
        bm = self.bm
        ngons = [f for f in bm.faces if len(f.verts) > 4]
        if ngons:   # caps / outlines -> triangles (robust concave handling + tangent generation on export)
            bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="EAR_CLIP")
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


# ================================================================== shared building parts
def wall(mb, p0, p1, z0, z1, m, nb, fh, zref):
    """vertical facade quad p0 -> p1 (p0 on the LEFT as seen from outside); u = 0..nb bays, v = storeys from zref"""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    v0, v1 = (z0 - zref) / fh, (z1 - zref) / fh
    mb.face([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], m,
            uv=[(0, v0), (nb, v0), (nb, v1), (0, v1)], out=(dy, -dx, 0))


def wall_m(mb, p0, p1, z0, z1, m, u0, bay, fh, zref):
    """like wall() but u runs continuously in metres (/bay) from u0 (curved / chained walls); returns the end u"""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    v0, v1 = (z0 - zref) / fh, (z1 - zref) / fh
    mb.face([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], m,
            uv=[(u0 / bay, v0), ((u0 + L) / bay, v0), ((u0 + L) / bay, v1), (u0 / bay, v1)], out=(dy, -dx, 0))
    return u0 + L


def hip_roof(mb, x0, x1, y0, y1, z, ov, pitch, m, m_soffit, tile=1.5):
    """hipped (or pyramidal) tile roof over the rectangle, eaves at z with overhang ov; UVs: u along each eave,
    v up the slope (metres / tile). Returns the ridge height."""
    a0, a1, b0, b1 = x0 - ov, x1 + ov, y0 - ov, y1 + ov
    w, d = a1 - a0, b1 - b0
    run = min(w, d) / 2
    h = run * math.tan(math.radians(pitch))
    cs = math.cos(math.radians(pitch))
    cx, cy = (a0 + a1) / 2, (b0 + b1) / 2
    if abs(w - d) < 0.05:
        ridge = [Vector((cx, cy, z + h))]
    elif w > d:
        ridge = [Vector((a0 + run, cy, z + h)), Vector((a1 - run, cy, z + h))]
    else:
        ridge = [Vector((cx, b0 + run, z + h)), Vector((cx, b1 - run, z + h))]
    E = [Vector((a0, b0, z)), Vector((a1, b0, z)), Vector((a1, b1, z)), Vector((a0, b1, z))]
    for i in range(4):
        e0, e1 = E[i], E[(i + 1) % 4]
        t = (e1 - e0).normalized()
        n_out = Vector((t.y, -t.x, 0.0))
        rs = [r for r in ridge if abs(-(r - e0).dot(n_out) - run) < 1e-4]
        rs.sort(key=lambda r: (r - e1).length)
        pts = [e0, e1] + rs
        uv = [((p - e0).dot(t) / tile, (-(p - e0).dot(n_out)) / cs / tile) for p in pts]
        mb.face([tuple(p) for p in pts], m, uv=uv, out=(n_out.x, n_out.y, 1.0))
    mb.face([tuple(p) for p in E], m_soffit, out=(0, 0, -1))
    return z + h


def ac_unit(mb, p, nrm):
    th = math.atan2(nrm[0], -nrm[1])
    mb.box(p, (0.82, 0.30, 0.55), M_AC, rot=Rz(th), fm={"-y": M_AC_FRONT}, uvfit={"-y": (0, 0, 1, 1)})


def water_tank(mb, x, y, z, m, r=0.55, h=1.05):
    mb.box((x, y, z + 0.1), (2 * r + 0.25, 2 * r + 0.25, 0.2), M_ROOFC, skip=("-z",))
    z1 = z + 0.2
    mb.lathe([(r, z1), (r, z1 + h), (r * 0.82, z1 + h + 0.16), (r * 0.35, z1 + h + 0.26), (0.13, z1 + h + 0.28),
              (0.13, z1 + h + 0.37), (0.0, z1 + h + 0.37)], 10, m, smooth=True)


def lip(mb, p0, p1, nrm, zf, m, d=0.24, inset=0.05):
    """balcony slab edge along a facade segment at floor level zf"""
    (ax, ay), (bx, by) = p0, p1
    L = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / L, (by - ay) / L
    ax, ay, bx, by = ax + ux * inset, ay + uy * inset, bx - ux * inset, by - uy * inset
    xs = [ax, bx, ax + nrm[0] * d, bx + nrm[0] * d]
    ys = [ay, by, ay + nrm[1] * d, by + nrm[1] * d]
    back = {(0, -1): "+y", (0, 1): "-y", (-1, 0): "+x", (1, 0): "-x"}[tuple(nrm)]
    mb.bmm((min(xs), min(ys), zf - 0.17), (max(xs), max(ys), zf + 0.05), m, skip=(back,))


# ================================================================== compound towers (block massing system)
SIDES4 = ("-y", "+x", "+y", "-x")
SIDE_N = {"-y": (0, -1), "+y": (0, 1), "-x": (-1, 0), "+x": (1, 0)}
EPS = 0.02
PAR = 1.1                   # roof parapet height on flat-roofed blocks


class Blk:
    """axis-aligned massing block from the ground: n storeys (incl. ground), spec = band list (or side -> band list),
    roof = 'flat' (parapet + coping), 'cap' (cornice cap) or 'hip' (eave cornice + terracotta hip roof)"""

    def __init__(self, x0, x1, y0, y1, n, spec, roof="flat"):
        self.x0, self.x1, self.y0, self.y1, self.n, self.spec, self.roof = x0, x1, y0, y1, n, spec, roof


# band specs, bottom -> top: ("G", module) = ground storey, ("*", module) = all remaining storeys, (k, module) = k storeys
PIER = [("G", "ground"), ("*", "win"), (2, "arch")]
TURRET = [("G", "ground"), ("*", "win"), (2, "arch"), (1, "belv")]
BAYF = [("G", "groundb"), ("*", "balc"), (1, "loggia")]
BAYS = [("G", "groundb"), ("*", "winb"), (1, "loggia")]
CORE = {"-y": BAYF, "+y": BAYF, "-x": BAYS, "+x": BAYS}


def bands_for(spec, n, gh, fh, T):
    has_g = spec[0][0] == "G"
    fixed = sum(c for c, _ in spec if isinstance(c, int))
    rest = n - fixed - (1 if has_g else 0)
    out, z = [], 0.0
    for c, key in spec:
        if c == "G":
            out.append((0.0, gh, T[key]))
            z = gh
            continue
        k = rest if c == "*" else c
        if k <= 0:
            continue
        out.append((z, z + k * fh, T[key]))
        z += k * fh
    return out, z


def visible(b, s, z0, z1, blocks):
    """parts of side s of block b (as (t0, t1) along the side axis) not buried in another block over z0..z1"""
    if s in ("-y", "+y"):
        a0, a1, pr = b.x0, b.x1, (b.y0 - EPS if s == "-y" else b.y1 + EPS)
    else:
        a0, a1, pr = b.y0, b.y1, (b.x0 - EPS if s == "-x" else b.x1 + EPS)
    cov = []
    for o in blocks:
        if o is b or o.zt < z1 - 1e-3:
            continue
        if s in ("-y", "+y"):
            if o.y0 < pr < o.y1:
                cov.append((max(a0, o.x0), min(a1, o.x1)))
        elif o.x0 < pr < o.x1:
            cov.append((max(a0, o.y0), min(a1, o.y1)))
    cov = sorted(c for c in cov if c[1] > c[0])
    out, t = [], a0
    for c0, c1 in cov:
        if c0 > t:
            out.append((t, c0))
        t = max(t, c1)
    if t < a1:
        out.append((t, a1))
    return [(p, q) for p, q in out if q - p > 0.05]


def seg_pts(b, s, t0, t1):
    if s == "-y":
        return (t0, b.y0), (t1, b.y0)
    if s == "+y":
        return (t1, b.y1), (t0, b.y1)
    if s == "-x":
        return (b.x0, t1), (b.x0, t0)
    return (b.x1, t0), (b.x1, t1)


def build_tower(name, T, blocks, cornice_storeys, roofkit, notes, seed, n_ac=10, budget=15000):
    it = Item(name, budget, "building")
    mb = it.body
    gh, fh = GH, FH
    Z = lambda k: 0.0 if k <= 0 else gh + (k - 1) * fh
    for b in blocks:
        b.top = Z(b.n)
        b.zt = b.top + {"flat": PAR + 0.12, "cap": 0.25, "hip": 0.0}[b.roof]
    rng = random.Random(seed)
    slots = []
    for b in blocks:
        for s in SIDES4:
            spec = b.spec[s] if isinstance(b.spec, dict) else b.spec
            bands, ztop = bands_for(spec, b.n, gh, fh, T)
            if b.roof == "flat":
                bands.append((ztop, ztop + PAR, T["plain"]))
            nrm = SIDE_N[s]
            for z0, z1, md in bands:
                for t0, t1 in visible(b, s, z0, z1, blocks):
                    p0, p1 = seg_pts(b, s, t0, t1)
                    L = t1 - t0
                    use = md if L >= md.min_w else (md.plain or md)
                    nb = max(1, int(round(L / use.bay)))
                    wall(mb, p0, p1, z0, z1, use.m, nb, use.fh, z0)
                    nst = max(1, int(round((z1 - z0) / use.fh)))
                    if use.lip:
                        for k in range(nst):
                            zf = z0 + k * use.fh
                            if zf > 1.0:
                                lip(mb, p0, p1, nrm, zf, T["trim"])
                    if use.ac:
                        for k in range(nst):
                            for i in range(nb):
                                f = (i + 0.5) / nb
                                slots.append(((p0[0] + (p1[0] - p0[0]) * f + nrm[0] * 0.17,
                                               p0[1] + (p1[1] - p0[1]) * f + nrm[1] * 0.17, z0 + k * use.fh + 0.4), nrm))
    for p, nrm in rng.sample(slots, min(n_ac, len(slots))):
        ac_unit(mb, p, nrm)
    # cornices, roof-line cornices, parapet copings, eaves + hip roofs
    trim = T["trim"]
    levels = [Z(k) for k in cornice_storeys]
    zmax = 0.0
    for b in blocks:
        for zl in levels:
            if zl < b.top - 0.6:
                mb.bmm((b.x0 - 0.22, b.y0 - 0.22, zl - 0.3), (b.x1 + 0.22, b.y1 + 0.22, zl), trim)
        if b.roof == "flat":
            mb.bmm((b.x0 - 0.38, b.y0 - 0.38, b.top - 0.25), (b.x1 + 0.38, b.y1 + 0.38, b.top + 0.2), trim)
            mb.bmm((b.x0 - 0.1, b.y0 - 0.1, b.top + PAR), (b.x1 + 0.1, b.y1 + 0.1, b.top + PAR + 0.12), trim,
                   fm={"+z": M_ROOFC})
            zmax = max(zmax, b.top + PAR + 0.12)
        elif b.roof == "cap":
            mb.bmm((b.x0 - 0.35, b.y0 - 0.35, b.top - 0.2), (b.x1 + 0.35, b.y1 + 0.35, b.top + 0.25), trim,
                   fm={"+z": M_ROOFC})
        else:
            mb.bmm((b.x0 - 0.28, b.y0 - 0.28, b.top - 0.78), (b.x1 + 0.28, b.y1 + 0.28, b.top - 0.42), trim)
            mb.bmm((b.x0 - 0.55, b.y0 - 0.55, b.top - 0.42), (b.x1 + 0.55, b.y1 + 0.55, b.top), trim, skip=("+z",))
            zmax = max(zmax, hip_roof(mb, b.x0, b.x1, b.y0, b.y1, b.top, 0.85, 32, M_TILES, trim))
    # roof: stair / lift housings + water tanks on the main flat roof
    core = blocks[0]
    zr = core.top + PAR + 0.12
    for (x0, x1, y0, y1, hh) in roofkit.get("housing", []):
        mb.bmm((x0, y0, zr), (x1, y1, zr + hh), T["plain"].m, fm={"+z": M_ROOFC}, skip=("-z",))
        mb.bmm((x0 - 0.15, y0 - 0.15, zr + hh), (x1 + 0.15, y1 + 0.15, zr + hh + 0.18), trim, fm={"+z": M_ROOFC})
        mb.bmm(((x0 + x1) / 2 - 0.45, y0 - 0.04, zr), ((x0 + x1) / 2 + 0.45, y0 + 0.02, zr + 2.1), M_DOOR)
    for (x, y, c) in roofkit.get("tanks", []):
        water_tank(mb, x, y, zr, M_TANK_K if c == "k" else M_TANK_W)
    it.notes = notes
    return it.done()


def build_tower_A():
    blocks = [
        Blk(-9.0, 9.0, -6.5, 6.5, 12, CORE, "flat"),
        Blk(-11.0, -5.5, -8.0, -2.5, 13, TURRET, "hip"),
        Blk(5.5, 11.0, -8.0, -2.5, 13, TURRET, "hip"),
        Blk(-11.0, -5.5, 2.5, 8.0, 13, TURRET, "hip"),
        Blk(5.5, 11.0, 2.5, 8.0, 13, TURRET, "hip"),
        Blk(-1.7, 1.7, -7.3, -6.5, 11, PIER, "cap"),
        Blk(-1.7, 1.7, 6.5, 7.3, 11, PIER, "cap"),
    ]
    kit = {"housing": [(-4.5, -1.0, -1.5, 2.5, 2.8)],
           "tanks": [(1.0, 3.7, "w"), (2.4, 3.7, "w"), (3.8, 3.7, "w"), (1.0, 2.1, "k"), (2.4, 2.1, "w"),
                     (3.8, 2.1, "w")]}
    return build_tower("CompoundTower_A", MODS["A"], blocks, (1, 5, 9), kit,
                       "12-storey gated-compound tower (sand-beige render, chocolate-brown recessed balcony bays, "
                       "cream surrounds, cornice bands). Front corner blocks rise a 13th storey with an open arched "
                       "belvedere under terracotta hip roofs; rear corners have hip roofs at roof level; open arched "
                       "loggia on the top floor of the recessed bays; water tanks + split-AC units.", seed=11)


def build_tower_B():
    blocks = [
        Blk(-9.0, 9.0, -6.0, 6.0, 9, CORE, "flat"),
        Blk(-3.6, 3.6, -7.8, -1.0, 11, TURRET, "hip"),
        Blk(-12.0, -7.5, -7.0, 5.0, 10, PIER, "hip"),
        Blk(7.5, 12.0, -7.0, 5.0, 10, PIER, "hip"),
        Blk(-3.0, 3.0, 4.0, 7.2, 10, PIER, "hip"),
    ]
    kit = {"housing": [(4.0, 7.0, -1.0, 2.5, 2.8)],
           "tanks": [(-6.0, 1.0, "w"), (-4.6, 1.0, "w"), (-6.0, 2.6, "w"), (-4.6, 2.6, "k"), (5.0, 4.0, "w")]}
    return build_tower("CompoundTower_B", MODS["B"], blocks, (1, 4, 7), kit,
                       "9/10-storey compound tower, lighter/pinker render: 9-storey core with recessed brown balcony "
                       "bays, 10-storey projecting end wings and rear tower under hip roofs, and a central front tower "
                       "rising an 11th storey (open belvedere + hip roof).", seed=22)


def build_tower_C():
    blocks = [
        Blk(-15.0, 15.0, -6.0, 6.0, 6, CORE, "flat"),
        Blk(-17.5, -11.5, -7.2, 7.2, 7, TURRET, "hip"),
        Blk(11.5, 17.5, -7.2, 7.2, 7, TURRET, "hip"),
        Blk(-3.6, 3.6, -7.6, -2.0, 7, TURRET, "hip"),
        Blk(-2.6, 2.6, 6.0, 6.9, 6, PIER, "cap"),
    ]
    kit = {"housing": [(-9.0, -5.5, -2.0, 1.5, 2.8), (5.5, 9.0, -2.0, 1.5, 2.8)],
           "tanks": [(-2.0, 2.5, "w"), (-0.6, 2.5, "w"), (0.8, 2.5, "w"), (2.2, 2.5, "k"), (-8.0, 3.5, "w"),
                     (7.5, 3.5, "w")]}
    return build_tower("CompoundTower_C", MODS["C"], blocks, (1, 4), kit,
                       "Low, wide 6-storey compound block (deeper tone) with three 7-storey pavilions (two full-depth "
                       "end pavilions + a central front pavilion) under terracotta hip roofs, long recessed brown "
                       "balcony bays.", seed=33, n_ac=12)


# ================================================================== Hedge_Ficus
class PNoise:
    """smooth value noise on (x, t), periodic in x with period px (seamless end-to-end tiling)"""

    def __init__(self, px, cell, t_len, seed):
        r = np.random.default_rng(seed)
        self.nx = max(1, int(round(px / cell)))
        self.cx = px / self.nx
        self.ct = cell
        self.nt = int(math.ceil(t_len / cell)) + 2
        self.g = r.random((self.nx, self.nt))

    def __call__(self, x, t):
        fx, ft = x / self.cx, t / self.ct
        i0, j0 = math.floor(fx), math.floor(ft)
        sx, st = fx - i0, ft - j0
        sx, st = sx * sx * (3 - 2 * sx), st * st * (3 - 2 * st)
        g = self.g
        i0m, i1m = i0 % self.nx, (i0 + 1) % self.nx
        j0c, j1c = min(max(j0, 0), self.nt - 1), min(max(j0 + 1, 0), self.nt - 1)
        a = g[i0m, j0c] * (1 - sx) + g[i1m, j0c] * sx
        b = g[i0m, j1c] * (1 - sx) + g[i1m, j1c] * sx
        return a * (1 - st) + b * st


def build_hedge():
    it = Item("Hedge_Ficus", 3000, "hedge")
    mb = it.body
    L, NX, NP = 10.0, 64, 20
    ctrl = [(-0.70, 0.0), (-0.75, 0.7), (-0.79, 1.7), (-0.78, 2.7), (-0.72, 3.35), (-0.54, 3.78), (-0.22, 3.98),
            (0.22, 3.98), (0.54, 3.78), (0.72, 3.35), (0.78, 2.7), (0.79, 1.7), (0.75, 0.7), (0.70, 0.0)]
    dense = [Vector((p.x, p.y)) for p in spline(ctrl, 10)]
    cum = [0.0]
    for a, b in zip(dense, dense[1:]):
        cum.append(cum[-1] + (b - a).length)
    tot = cum[-1]
    prof, ts = [], []
    k = 0
    for j in range(NP):
        target = tot * j / (NP - 1)
        while k < len(cum) - 2 and cum[k + 1] < target:
            k += 1
        f = 0.0 if cum[k + 1] == cum[k] else (target - cum[k]) / (cum[k + 1] - cum[k])
        f = min(max(f, 0.0), 1.0)
        prof.append(dense[k].lerp(dense[k + 1], f))
        ts.append(target)
    prof[0], prof[-1] = Vector(ctrl[0]), Vector(ctrl[-1])
    nrm2 = []
    for j in range(NP):
        a, b = prof[max(j - 1, 0)], prof[min(j + 1, NP - 1)]
        tg = (b - a).normalized()
        nrm2.append(Vector((-tg.y, tg.x)))          # rotate CCW: outward for this clockwise (y right, z up) profile
    n1, n2, n3 = PNoise(L, 1.25, tot, 71), PNoise(L, 0.5, tot, 72), PNoise(L, 0.25, tot, 73)

    def hmod(x):
        return 1.0 + 0.05 * math.sin(TAU * x / L + 0.7) + 0.035 * math.sin(TAU * 3 * x / L + 2.1)

    def pos(x, j):
        p = prof[j]
        z = p.y * hmod(x)
        if j in (0, NP - 1):
            z = 0.0
        t = ts[j]
        d = 0.22 * (n1(x, t) - 0.5) + 0.12 * (n2(x, t) - 0.5) + 0.06 * (n3(x, t) - 0.5)
        top = min(max((z - 2.9) / 1.0, 0.0), 1.0)
        base = min(max(z / 0.7, 0.3), 1.0)
        d = (d * (1.0 + 1.3 * top) + 0.02) * base
        nn = nrm2[j]
        return Vector((x, p.x + nn.x * d, max(0.0, z + nn.y * d)))

    xs = [-L / 2 + L * i / NX for i in range(NX + 1)]
    P = [[pos(x, j) for j in range(NP)] for x in xs]
    bm = mb.bm
    V = [[bm.verts.new(P[i][j]) for j in range(NP)] for i in range(NX + 1)]
    idx = mb.mi(M_HEDGE)
    for i in range(NX):
        for j in range(NP - 1):
            f = bm.faces.new((V[i][j], V[i + 1][j], V[i + 1][j + 1], V[i][j + 1]))
            f.material_index = idx
            f.smooth = True
            f.normal_update()
            out = Vector((0.0, nrm2[j].x + nrm2[j + 1].x, nrm2[j].y + nrm2[j + 1].y))
            uvs = [(xs[i] / 2.5, ts[j] / 2.5), (xs[i + 1] / 2.5, ts[j] / 2.5), (xs[i + 1] / 2.5, ts[j + 1] / 2.5),
                   (xs[i] / 2.5, ts[j + 1] / 2.5)]
            if f.normal.dot(out) < 0:
                f.normal_flip()
                uvs = [uvs[0]] + list(reversed(uvs[1:]))
            for l, uv in zip(f.loops, uvs):
                l[mb.uvl].uv = uv
            mb.fixed_uv.add(f)
    for i, sx in ((0, -1.0), (NX, 1.0)):            # end caps (hidden when segments are butted together)
        f = bm.faces.new(V[i])
        f.material_index = idx
        f.normal_update()
        if f.normal.x * sx < 0:
            f.normal_flip()
    # periodic smooth normals so butted segments shade seamlessly (x = -L/2 and +L/2 get identical normals)
    vn = {}
    for i in range(NX + 1):
        im = P[i - 1] if i > 0 else [p - Vector((L, 0, 0)) for p in P[NX - 1]]
        ip = P[i + 1] if i < NX else [p + Vector((L, 0, 0)) for p in P[1]]
        for j in range(NP):
            dX = ip[j] - im[j]
            dT = P[i][min(j + 1, NP - 1)] - P[i][max(j - 1, 0)]
            n = dT.cross(dX).normalized()
            if n.dot(Vector((0.0, nrm2[j].x, nrm2[j].y))) < 0:
                n = -n
            vn[i * NP + j] = n
    it.notes = ("Dense clipped ficus hedge wall, 10 m long (along X) x ~1.8 m deep x ~4 m tall, lumpy silhouette. "
                "Tiles end to end: place copies every 10.0 m along the item's X axis (periodic lumps, seamless UVs "
                "and normals); end caps are only visible on a free end.")
    it.done()
    me = it.body_ob.data
    ln = []
    for poly in me.polygons:
        vids = [me.loops[li].vertex_index for li in poly.loop_indices]
        cap = len({v // NP for v in vids}) == 1 and abs(poly.normal.x) > 0.9
        for v in vids:
            ln.append(tuple(poly.normal) if cap else tuple(vn[v]))
    me.normals_split_custom_set(ln)
    return it


# ================================================================== OfficeGlass_Block
def build_office():
    it = Item("OfficeGlass_Block", 15000, "building")
    mb = it.body
    gh, fh, N = 4.2, 3.4, 9
    Z = lambda k: 0.0 if k <= 0 else gh + (k - 1) * fh
    X0, X1, Y0, Y1 = -27.5, 27.5, -9.0, 9.0
    ZR = Z(N)                      # 31.4 roof slab
    ZT = ZR + 1.2                  # 32.6 roof band top
    PZ, PT = 12.0, 13.2            # podium curtain wall top / parapet top
    XP = -6.0                      # podium east end
    GB, GF = 9.0, 3.4              # curtain-wall module (m), storey
    zr1 = Z(1)

    def upper(p0, p1, z0, kind_from, kb):
        """storeys above the lobby: curtain wall, switching to recessed balconies from storey kb (0 = never)"""
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        zb = Z(kb) if kb else ZR
        if zb > z0 + 0.01:
            wall(mb, p0, p1, z0, zb, M_OGLASS, max(1, int(round(L / GB))), GF, zr1)
        if kb:
            wall(mb, p0, p1, max(z0, zb), ZR, M_OBALC, max(1, int(round(L / 4.5))), GF, zr1)
        wall(mb, p0, p1, ZR, ZT, M_OGREY, max(1, int(round(L / 3.0))), 1.2, ZR)

    def lobby(p0, p1):
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        wall(mb, p0, p1, 0.0, zr1, M_LOBBY, max(1, int(round(L / 6.0))), gh, 0.0)

    # front facade sections between grey piers: (x0, x1, balconies-from-storey)
    piers = [-27.5, -20.0, XP, 4.0, 12.0, 20.0, 27.5]
    front = [(-27.5, -20.0, 4), (-20.0, XP, 0), (XP, 4.0, 0), (4.0, 12.0, 3), (12.0, 20.0, 0), (20.0, 27.5, 2)]
    for xa, xb, kb in front:
        p0, p1 = (xa, Y0), (xb, Y0)
        if xb <= XP + 1e-6:
            upper(p0, p1, PT, "glass", kb)
        else:
            lobby(p0, p1)
            upper(p0, p1, zr1, "glass", kb)
    back = [(27.5, 12.0, 0), (12.0, -6.0, 5), (-6.0, -27.5, 0)]
    for xa, xb, kb in back:
        p0, p1 = (xa, Y1), (xb, Y1)
        lobby(p0, p1)
        upper(p0, p1, zr1, "glass", kb)
    lobby((X1, Y0), (X1, Y1))
    upper((X1, Y0), (X1, Y1), zr1, "glass", 0)
    lobby((X0, Y1), (X0, 3.0))
    wall(mb, (X0, Y1), (X0, 3.0), zr1, PT, M_OGLASS, 1, GF, zr1)
    upper((X0, Y1), (X0, Y0), PT, "glass", 0)
    # slab bands (the grey horizontal frame) + roof band, then the grey piers
    for k in range(1, N):
        mb.bmm((X0 - 0.3, Y0 - 0.3, Z(k) - 0.1), (X1 + 0.3, Y1 + 0.3, Z(k) + 0.7), M_OGREY)
    mb.bmm((X0 - 0.35, Y0 - 0.35, ZR - 0.1), (X1 + 0.35, Y1 + 0.35, ZT), M_OGREY, fm={"+z": M_OROOF})
    for x in piers:
        w = 0.45 if x in (X0, X1) else 0.4
        zs = PT if x < XP - 1e-6 else 0.0
        mb.bmm((x - w, Y0 - 0.5, zs), (x + w, Y0 + 0.2, ZT), M_OGREY, skip=("-z",))
        mb.bmm((x - w, Y1 - 0.2, 0.0), (x + w, Y1 + 0.5, ZT), M_OGREY, skip=("-z",))
    for x, zs in ((X0, PT), (X1, 0.0)):
        s = -1 if x < 0 else 1
        mb.bmm((x - 0.2 * s if s > 0 else x - 0.5, -0.4, zs), (x + 0.5 if s > 0 else x + 0.2, 0.4, ZT), M_OGREY,
               skip=("-z",))
    # curved 3-storey glass podium at the -X end (left as seen from the front)
    cxp, cyp, R, NSEG = X0, -6.0, 9.0, 18
    outline = [(cxp + R * math.cos(math.radians(90 + 180 * i / NSEG)), cyp + R * math.sin(math.radians(90 + 180 * i / NSEG)))
               for i in range(NSEG + 1)] + [(XP, cyp - R), (XP, Y0)]
    u = 0.0
    for p0, p1 in zip(outline, outline[1:]):
        wall_m(mb, p0, p1, PZ, PT, M_OGREY_DK, u, 3.0, 1.2, PZ)
        u = wall_m(mb, p0, p1, 0.0, PZ, M_POD, u, 6.0, 4.0, 0.0)
    roof = outline + [(X0, Y0)]
    mb.face([(x, y, PT) for x, y in roof], M_OROOF, out=(0, 0, 1))
    mb.bmm((X0 - 0.2, Y0 - 6.0 - 0.15, PT), (XP + 0.15, Y0 - 6.0 + 0.15, PT + 0.12), M_OGREY_DK)  # roof upstand
    # rooftop plant rooms
    mb.bmm((6.0, -1.0, ZT), (16.0, 6.0, ZT + 2.8), M_OGREY, fm={"+z": M_OROOF}, skip=("-z",))
    mb.bmm((18.0, 0.5, ZT), (23.0, 5.0, ZT + 2.0), M_OGREY_DK, fm={"+z": M_OROOF}, skip=("-z",))
    for k in range(4):
        mb.cyl((8.0 + k * 2.4, 2.5, ZT + 2.8), (8.0 + k * 2.4, 2.5, ZT + 3.3), 0.7, 12, M_STEEL)   # fan stacks
    # steel rooftop sign frame + writable RoofSign panel (16 x 3 m, faces the front)
    SX, SW, SH = -9.0, 16.0, 3.0
    zb = ZT + 0.7
    yf = -8.0
    xs = [SX - SW / 2 + 0.3 + (SW - 0.6) * k / 8 for k in range(9)]
    for x in xs:
        mb.bmm((x - 0.09, yf + 0.06, ZT), (x + 0.09, yf + 0.24, zb + SH + 0.15), M_STEEL_DK, skip=("-z",))
        mb.bmm((x - 0.2, yf - 0.05, ZT), (x + 0.2, yf + 0.35, ZT + 0.15), M_STEEL_DK, skip=("-z",))
    for x in xs[::2]:
        mb.bar((x, yf + 0.2, zb + SH - 0.3), (x, yf + 2.9, ZT + 0.05), 0.12, 0.12, M_STEEL_DK)
        mb.bmm((x - 0.2, yf + 2.7, ZT), (x + 0.2, yf + 3.1, ZT + 0.15), M_STEEL_DK, skip=("-z",))
    for z in (zb + 0.25, zb + SH / 2, zb + SH - 0.25):
        mb.bmm((SX - SW / 2 + 0.1, yf + 0.24, z - 0.06), (SX + SW / 2 - 0.1, yf + 0.36, z + 0.06), M_STEEL_DK)
    mb.bmm((SX - SW / 2 + 0.1, yf + 2.75, ZT + 0.15), (SX + SW / 2 - 0.1, yf + 2.85, ZT + 0.27), M_STEEL_DK)
    p = MB()
    p.box((SX, yf - 0.03, zb + SH / 2), (SW, 0.12, SH), M_STEEL_DK, fm={"-y": M_SIGN_BLANK}, uvfit={"-y": (0, 0, 1, 1)})
    it.panel_obj("RoofSign", p, (SW, SH), (SX, yf - 0.09, zb + SH / 2), (0, -1, 0), "sign", color=SIGN_BG,
                 text=SIGN_FG, borderInset=0.25, mount="rooftop steel frame, front edge of the main roof")
    it.notes = ("9-storey glass office / mixed-use block 55 x 18 m: grey slab bands + piers (frame grid), teal-grey "
                "curtain wall, recessed balconies with glass balustrades on upper floors, glass lobby. Curved 3-storey "
                "glass podium at the left end as seen from the front (Unity +X); origin = centre of the overall "
                "footprint incl. the podium. Steel rooftop frame carries the writable RoofSign panel (16 x 3 m, "
                "blank, role 'sign').")
    return it.done()


# ================================================================== BUILD
for fn in (build_tower_A, build_tower_B, build_tower_C, build_hedge, build_office):
    it = fn()
    ITEMS.append(it)
    print("BUILT", it.name, "%.1fs" % (time.time() - T_START))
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
                              export_lights=False, export_cameras=False, export_tangents=(it.kind == "hedge"))
    fsync(path)
    for pd in it.panels:
        pd["obj"].name = pd["export"] + "__" + it.name


def recentre(it):
    """shift all meshes so the footprint (x/y bounding box) is centred on the origin (base centre on the ground)"""
    lo, hi = bounds(it)
    off = Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, 0.0))
    if off.length < 1e-4:
        return
    M = Matrix.Translation(off)
    for c in it.root.children_recursive:
        if c.type == "MESH":
            c.data.transform(M)
    for pd in it.panels:
        pd["center"] = tuple(Vector(pd["center"]) + off)
    print("RECENTRED", it.name, [round(v, 3) for v in off])


print("EXPORTING ...")
stats, jitems = {}, []
for it in ITEMS:
    recentre(it)
    path = os.path.join(OUT_DIR, it.name + ".glb")
    export_item(it, path)
    OUTPUTS.append(path)
    tris = tri_count(it)
    lo, hi = bounds(it)
    stats[it.name] = {"tris": tris, "budget": it.budget, "size_xyz": [round(hi[i] - lo[i], 2) for i in range(3)],
                      "mats": len(it.body_ob.data.materials)}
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
    "description": "Heroes of Egypt Cairo-Ismailia Desert Road buildings kit (gated-compound towers, ficus hedge, glass "
                   "office block). One .glb per item, built by Tools/blender_build_ismailia_road_kit.py.",
    "coordinates": "Unity local space of the item root after glTFast import: x = Unity +X (glTFast mirrors Blender X), "
                   "y = up, z = +Z is the FRONT (the side drivers read). Origin = base centre on the ground.",
    "footprint": "[x, z] extent in metres (Unity axes); height in metres.",
    "panels": "Separate child objects (by 'object' name) whose UVs cover 0..1 (u left->right, v bottom->top as seen "
              "from the front). center = centre of the visible face, normal = facing direction, size = [width, height] "
              "in metres. role 'sign' = put text on top (keep it inside borderInset metres from the edge).",
    "colors": "sRGB 0..1",
    "items": jitems,
}
with open(OUT_JSON, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1)
fsync(OUT_JSON)
OUTPUTS.append(OUT_JSON)
print("WROTE_JSON", OUT_JSON, "%.1fs" % (time.time() - T_START))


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
sun.data.energy = 3.6
sun.data.color = (1.0, 0.94, 0.84)
sun.data.angle = math.radians(2)
sun.rotation_euler = (math.radians(52), 0, math.radians(-38))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
cam.data.clip_start = 0.5
cam.data.clip_end = 5000.0
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 4
scene.cycles.transparent_max_bounces = 8
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
try:
    scene.view_settings.look = "Medium Contrast"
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
        print("RENDERED", path, "%.1fs" % (time.time() - T_START))
        return True
    except Exception as e:
        print("RENDER_FAILED", path, e)
        return False


M_SAND = ph_mat("Preview_Sand", "sand_01", 6.0, (0.62, 0.5, 0.36))
M_ASPH = ph_mat("Preview_Asphalt", "asphalt_02", 5.0, (0.08, 0.08, 0.09))
M_LINE = mat("Preview_LaneLine", lin("#e9e6dc"), 0.6)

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
env.face([(-600, -500, -0.004), (600, -500, -0.004), (600, 400, -0.004), (-600, 400, -0.004)], M_SAND, out=(0, 0, 1))
RY0, RY1 = -62.0, -30.0
env.face([(-600, RY0, 0.0), (600, RY0, 0.0), (600, RY1, 0.0), (-600, RY1, 0.0)], M_ASPH, out=(0, 0, 1))
for x in range(-590, 590, 12):
    for yl in (-54.0, -47.5, -38.0):
        env.face([(x, yl - 0.08, 0.004), (x + 5, yl - 0.08, 0.004), (x + 5, yl + 0.08, 0.004), (x, yl + 0.08, 0.004)],
                 M_LINE, out=(0, 0, 1))
env.finish("Preview_Environment")

# ------------------------------------------------------------------ optional per-item check renders
if CHECK and not NORENDER:
    os.makedirs(CHECK, exist_ok=True)
    for it in ITEMS:
        for o in ITEMS:
            hide = o is not it
            o.root.hide_render = hide
            for c in o.root.children_recursive:
                c.hide_render = hide
        lo, hi = bounds(it)
        c = (lo + hi) / 2
        r = max((hi - lo).length / 2, 0.5)
        aim(c + Vector((-0.55, -1.0, 0.18)).normalized() * r * 2.6, c, 35)
        render(os.path.join(CHECK, it.name + ".png"), 1000, 800, 16)
        if it.kind == "building":
            aim(c + Vector((0.9, 0.8, 0.35)).normalized() * r * 2.6, c, 35)
            render(os.path.join(CHECK, it.name + "_back.png"), 900, 700, 12)
    for o in ITEMS:
        o.root.hide_render = False
        for c in o.root.children_recursive:
            c.hide_render = False

# ------------------------------------------------------------------ preview scene: all items side by side
place("CompoundTower_C", (-100.0, 0.0, 0.0))
place("CompoundTower_A", (-62.0, 0.0, 0.0))
place("CompoundTower_B", (-30.0, 0.0, 0.0))
place("OfficeGlass_Block", (40.0, 0.0, 0.0))
for k in range(11):
    place("Hedge_Ficus", (-115.0 + 10.0 * k, -17.0, 0.0), copy=k > 0)

if not NORENDER:
    aim((-28.0, -215.0, 7.0), (-28.0, 0.0, 17.0), 31)
    if render(PREVIEW, 2400, 1000, 32):
        OUTPUTS.append(PREVIEW)
    if CHECK:
        aim((-62.0, -75.0, 2.0), (-55.0, 0.0, 16.0), 24)
        render(os.path.join(CHECK, "road_view_towers.png"), 1400, 1000, 24)
        aim((-75.0, -40.0, 1.6), (-60.0, -17.0, 2.0), 28)
        render(os.path.join(CHECK, "road_view_hedge.png"), 1200, 800, 24)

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
            info["materials"] = len(gj.get("materials", []))
            info["normal_mats"] = sorted(m["name"] for m in gj.get("materials", []) if "normalTexture" in m)
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok, "%.1fs" % (time.time() - T_START))
