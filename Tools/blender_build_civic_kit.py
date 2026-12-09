"""Build a CIVIC KIT (private hospital, language school, hypermarket) for Heroes of Egypt (real Cairo map).

Run headless (re-runnable, overwrites its outputs):
  blender --background --factory-startup --python blender_build_civic_kit.py -- [project_root] [--norender]
          [--check=<dir>]   (optional: also keep every single preview view as its own PNG in <dir>)

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/Civic/<Item>.glb        one item per file, real metres
  HeroesOfEgypt/Assets/_Project/Art/Civic/civic_kit.json    sizes + writable panels + hooks (Unity coords)
  Blender/preview_civic_kit.png                              Cycles CPU preview (grid of views)

Items:
  Hospital_Private   ~7 storeys, cream render, convex curved centre facade with a wavy parapet, two side wings
                     clad in deep-blue reflective glass (stadium / half-round ends), 2-storey curved glass lobby,
                     gold-framed doors, red granite forecourt, black iron railing + stone gate posts, AC units.
  School_Block       70 m 3-storey language-school wing, beige render, window bands, cylindrical stair tower,
                     pedimented entrance porch with steps, steel rooftop sign frame + water tanks.
  School_Grounds     90 x 60 m walled grounds (no buildings): street wall with pillars + green railing, gate,
                     clipped ficus row, courtyard trees (alpha cards), 5-a-side turf pitch, hard court, paving,
                     benches, flag pole. The School_Block slot is written to the JSON ("blockSlot").
  Hypermarket_Mall   60 x 40 m hypermarket: sand-yellow grooved cladding, full-height blue-grey curtain wall,
                     recessed glass entrance with sloped glass canopy, steps + white planters, steel outrigger
                     sign frame on the parapet, video screen panel.

Orientation / origin (every item):
  The FRONT (street side) faces Blender -Y (= Unity +Z after glTFast). Origin = base centre of the street-front
  edge of the item on the ground (front fence line / forecourt edge / street wall / facade line, see notes).
Hierarchy in each .glb:  <Item> (empty) -> <Item>_Body (all fixed geometry, several materials)
                                        -> writable panels as separate objects with UVs 0..1 (role sign / ad)
                                        -> optional named sub-objects (LobbyGlass) and hook empties (Interior_Lobby)
Materials: Principled BSDF only (base colour / metallic / roughness / emission / alpha + packed numpy PNG textures),
one UV set. Tree / railing / fence-mesh cards are alpha-MASK (double sided).
No text, no logos and no real names anywhere in the textures: every sign is a blank writable panel.
"""
import bpy, bmesh, math, os, sys, json, struct, random, tempfile, shutil
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
CHECK = next((a.split("=", 1)[1] for a in argv if a.startswith("--check=")), None)
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Civic")
OUT_JSON = os.path.join(OUT_DIR, "civic_kit.json")
PREVIEW = os.path.join(ROOT, "Blender", "preview_civic_kit.png")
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


def mix(a, b, t):
    return col(a) * (1 - t) + col(b) * t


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

    def vgrad_rect(self, x0, y0, x1, y1, c0, c1):
        w = self.win(x0, y0, x1, y1)
        if not w:
            return
        sl, X, Y = w
        X, Y = np.broadcast_arrays(X, Y)
        m = (X >= x0) & (X <= x1) & (Y >= y0) & (Y <= y1)
        t = np.clip((Y - y0) / max(1e-6, y1 - y0), 0, 1)[..., None]
        cc = col(c0) * (1 - t) + col(c1) * t
        sub = self.img[sl]
        sub[m] = cc[m]
        if self.a is not None:
            sa = self.a[sl]
            sa[m] = 1.0

    def out(self):
        ss = self.ss
        H, W = self.Hp // ss, self.Wp // ss
        img = self.img.reshape(H, ss, W, ss, 3).mean(axis=(1, 3))
        a = None if self.a is None else self.a.reshape(H, ss, W, ss).mean(axis=(1, 3))
        return img, a


def metric_grid(res_x, res_y, w, h):
    """pixel-centre coordinates in metres (X right, Y down)"""
    yy, xx = np.mgrid[0:res_y, 0:res_x].astype(np.float32) + 0.5
    return xx / res_x * w, yy / res_y * h


# --- generic surfaces (copied from the roadside kit)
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


def tex_galv(res=128, seed=13):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc("#a9aeb1")
    img *= (0.92 + 0.13 * fbm(res, res, (4, 8, 32), (0.4, 0.35, 0.25), rng))[..., None]
    sp = vnoise(res, res, 16, rng)
    img *= (1 - 0.07 * np.clip((sp - 0.6) * 3, 0, 1))[..., None]
    return img


def tex_render(base, res=256, seed=14):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= (0.93 + 0.09 * fbm(res, res, (4, 8, 32, 64), (0.3, 0.3, 0.2, 0.2), rng))[..., None]
    st = vnoise(res, res, 5, rng)
    img *= (1 - 0.08 * np.clip((st - 0.55) * 3, 0, 1))[..., None]
    return img


# --- civic textures
def tex_facade_render(base, res=512, seed=101, streak=0.10):
    """painted cement render (4 m tile): soft blotches + faint, sparse vertical dust streaks"""
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= (0.95 + 0.07 * fbm(res, res, (4, 8, 32, 64), (0.3, 0.3, 0.2, 0.2), rng))[..., None]
    st = vnoise(res, res, 5, rng)
    img *= (1 - 0.05 * np.clip((st - 0.55) * 3, 0, 1))[..., None]
    cols = 0.7 * vnoise(1, res, 16, rng)[0] + 0.3 * vnoise(1, res, 40, rng)[0]
    s = np.clip((cols - 0.62) * 3, 0, 1)
    vert = 0.4 + 0.6 * vnoise(res, 1, 3, rng)[:, 0][:, None] * fbm(res, res, (8, 16), (0.6, 0.4), rng)
    img *= (1 - 0.45 * streak * s[None, :] * vert)[..., None]
    return img


def tex_cladding(base="#dcb24f", res=512, tile=2.4, groove=0.6, seed=111):
    """sand-yellow stone/render cladding with horizontal grooves every 'groove' m and faint vertical joints"""
    rng = np.random.default_rng(seed)
    X, Y = metric_grid(res, res, tile, tile)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= (0.94 + 0.08 * fbm(res, res, (4, 16, 64), (0.4, 0.35, 0.25), rng))[..., None]
    row = np.floor(Y / groove).astype(int)
    img *= rng.uniform(0.96, 1.04, 64)[row % 64][..., None]
    gy = Y % groove
    img[gy < 0.022] *= 0.55
    img[(gy >= 0.022) & (gy < 0.04)] *= 1.08          # lit lip under the groove
    img[(X % 1.2) < 0.006] *= 0.85
    return grime(img, 0.06, 6)


def tex_window_atlas():
    """4 punched-window variants side by side (u 0-.25 plain, .25-.5 curtains, .5-.75 blinds, .75-1 iron grille):
    pale aluminium frame, two sliding sashes, dark glass with a soft sky reflection."""
    cv = Canvas(1024, 256, 4.0, 1.0, "#d6d4cc", ss=2)
    for k in range(4):
        x0 = float(k)
        cv.rect(x0 + 0.012, 0.012, x0 + 0.988, 0.988, "#eceae4")
        for sx0, sx1 in ((x0 + 0.075, x0 + 0.49), (x0 + 0.51, x0 + 0.925)):
            cv.rect(sx0 - 0.02, 0.055, sx1 + 0.02, 0.945, "#c8c6be")
            cv.vgrad_rect(sx0, 0.085, sx1, 0.915, "#566b7e", "#121a21")
            cv.poly([(sx0 + 0.18, 0.085), (sx0 + 0.27, 0.085), (sx0 + 0.08, 0.915), (sx0, 0.915), (sx0, 0.6)], "#4f6475")
            if k == 1:
                cv.rect(sx0, 0.085, sx0 + (sx1 - sx0) * 0.38, 0.915, "#c9b48f")
                for j in range(4):
                    xx = sx0 + 0.02 + j * (sx1 - sx0) * 0.09
                    cv.rect(xx, 0.085, xx + 0.012, 0.915, "#a8916b")
            elif k == 2:
                cv.rect(sx0, 0.085, sx1, 0.45, "#aeb4b3")
                for j in range(9):
                    yy = 0.1 + j * 0.04
                    cv.rect(sx0, yy, sx1, yy + 0.008, "#868d8e")
            elif k == 3:
                cv.rect(sx0 + (sx1 - sx0) * 0.6, 0.085, sx1, 0.915, "#c9b48f")
        cv.rect(x0 + 0.0, 0.94, x0 + 1.0, 1.0, "#b8b6ae")
        if k == 3:
            for j in range(9):
                xx = x0 + 0.06 + j * 0.11
                cv.rect(xx, 0.03, xx + 0.016, 0.97, "#262626")
            for yy in (0.33, 0.66):
                cv.rect(x0 + 0.03, yy, x0 + 0.97, yy + 0.018, "#262626")
    img, _ = cv.out()
    return img


def tex_curtain_glass(res=512, tile=4.8, nx=4, ny=4, pal=("#1b3c94", "#21459e", "#173585", "#2a52ad"),
                      mull="#1b1f27", refl="#9fb8e6", seed=41):
    """reflective curtain-wall glass: nx x ny panes per tile, pane tone variation, sky streaks, dark mullions"""
    rng = np.random.default_rng(seed)
    X, Y = metric_grid(res, res, tile, tile)
    cw, ch = tile / nx, tile / ny
    ci = np.floor(X / cw).astype(int) % nx
    cj = np.floor(Y / ch).astype(int) % ny
    fx, fy = (X % cw) / cw, (Y % ch) / ch
    base = np.array([hexc(p) for p in pal])
    pick = rng.integers(0, len(pal), (ny, nx))
    img = base[pick[cj, ci]]
    tone = rng.uniform(0.86, 1.14, (ny, nx))[cj, ci]
    img = img * (tone * (1.16 - 0.32 * fy))[..., None]
    on = rng.random((ny, nx)) < 0.4
    d = fx + 0.6 * fy
    pos_ = rng.uniform(0.3, 1.1, (ny, nx))[cj, ci]
    streak = np.exp(-((d - pos_) / 0.13) ** 2) * on[cj, ci]
    img = img + (hexc(refl) - img) * (0.42 * streak)[..., None]
    m = (np.minimum(X % cw, cw - X % cw) < 0.03) | (np.minimum(Y % ch, ch - Y % ch) < 0.035)
    img[m] = hexc(mull)
    return img


def tex_lobby_pane(res=256):
    """one dark lobby glass pane (UV 0..1 per pane) with its frame"""
    cv = Canvas(res, res, 1.0, 1.0, "#14161a", ss=2)
    cv.vgrad_rect(0.035, 0.035, 0.965, 0.965, "#4a6592", "#0d1526")
    cv.poly([(0.58, 0.035), (0.80, 0.035), (0.36, 0.965), (0.14, 0.965)], "#30466f")
    img, _ = cv.out()
    img = np.clip(img, 0, 1)
    blur = (img + np.roll(img, 3, 1) + np.roll(img, -3, 1) + np.roll(img, 3, 0) + np.roll(img, -3, 0)) / 5
    frame = cv.out()[0].mean(axis=2) < 0.1
    blur[frame] = img[frame]
    return blur


def tex_granite_floor(res=1024, tile=4.8, base="#7d3e2b", pink="#b87a64", inlay="#121212", seed=43):
    """polished granite tiles 60 cm, speckled; black inlay grid + diamond every 'tile' m (tileable)"""
    rng = np.random.default_rng(seed)
    X, Y = metric_grid(res, res, tile, tile)
    ts = 0.6
    ti, tj = np.floor(X / ts).astype(int), np.floor(Y / ts).astype(int)
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img *= rng.uniform(0.9, 1.1, (16, 16))[tj % 16, ti % 16][..., None]
    img *= (0.9 + 0.14 * fbm(res, res, (16, 64, 128), (0.4, 0.3, 0.3), rng))[..., None]
    g = rng.random((res, res))
    img[g > 0.94] *= 0.45
    pm = g < 0.06
    img[pm] = img[pm] * 0.4 + hexc(pink) * 0.6
    gx = np.minimum(X % ts, ts - X % ts) < 0.004
    gy = np.minimum(Y % ts, ts - Y % ts) < 0.004
    img[gx | gy] *= 0.6
    if inlay:
        c = tile / 2
        xm, ym = X % tile, Y % tile
        dia = np.abs(np.abs(xm - c) + np.abs(ym - c) - c) < 0.055
        grid = (np.minimum(xm, tile - xm) < 0.05) | (np.minimum(ym, tile - ym) < 0.05)
        sel = dia | grid
        img[sel] = hexc(inlay) * (0.85 + 0.3 * rng.random((int(sel.sum()), 1)))
    return img


def tex_granite_black(res=256, seed=44):
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc("#17171a")
    img *= (0.9 + 0.2 * fbm(res, res, (8, 32, 64), (0.4, 0.3, 0.3), rng))[..., None]
    g = rng.random((res, res))
    img[g > 0.965] = hexc("#6d6d70")
    img[g > 0.994] = hexc("#c9c9c9")
    return img


def tex_sandstone(res=256, tile=1.2, seed=61):
    rng = np.random.default_rng(seed)
    X, Y = metric_grid(res, res, tile, tile)
    course = 0.3
    row = np.floor(Y / course).astype(int)
    off = (row % 2) * 0.3
    bi = np.floor((X + off) / 0.6).astype(int)
    img = np.ones((res, res, 3), np.float32) * hexc("#c4a473")
    img *= rng.uniform(0.86, 1.1, (8, 8))[row % 8, bi % 8][..., None]
    img *= (0.9 + 0.15 * fbm(res, res, (8, 32, 64), (0.4, 0.3, 0.3), rng))[..., None]
    j = ((Y % course) < 0.012) | (((X + off) % 0.6) < 0.012)
    img[j] *= 0.68
    return img


def tex_wood_slats(w=16.0, h=3.0, W=2048, H=384, seed=47):
    """blank warm wood-slat sign backing: vertical slats with dark gaps, bronze edge strips"""
    rng = np.random.default_rng(seed)
    X, Y = metric_grid(W, H, w, h)
    slat = 0.12
    idx = np.floor(X / slat).astype(int)
    t = rng.random(512)[idx % 512]
    img = (hexc("#a5612a")[None, None, :] * (1 - t[..., None]) + hexc("#d0904a")[None, None, :] * t[..., None])
    grain = 0.7 * vnoise(1, W, 600, rng)[0] + 0.3 * vnoise(1, W, 1400, rng)[0]
    img *= (0.86 + 0.22 * grain)[None, :, None]
    img *= (0.92 + 0.1 * fbm(H, W, (4, 16, 64), (0.4, 0.3, 0.3), rng))[..., None]
    img *= (1.06 - 0.12 * (Y / h))[..., None]
    gap = (X % slat) < 0.022
    img[gap] = hexc("#3a2412")
    edge = (Y < 0.05) | (Y > h - 0.05) | (X < 0.04) | (X > w - 0.04)
    img[edge] = hexc("#5c4127")
    return img


def tex_sign_blank(w, h, bg, edge, bw=0.06, inset=0.05, rad=0.05, W=1024):
    Hh = max(32, int(round(W * h / w)))
    cv = Canvas(W, Hh, w, h, bg, ss=2)
    cv.rrect_ring(inset, inset, w - inset, h - inset, rad, bw, edge)
    img, _ = cv.out()
    return grime(img, 0.04, 4)


def tex_medical(s=1.5):
    """white light-box face with a red crescent (generic medical sign, no text)"""
    cv = Canvas(256, 256, s, s, "#f7f7f4", ss=2)
    cv.rrect_ring(0.05, 0.05, s - 0.05, s - 0.05, 0.08, 0.06, "#c8102e")
    cv.disk(0.75, 0.76, 0.47, "#c8102e")
    cv.disk(0.92, 0.68, 0.40, "#f7f7f4")
    img, _ = cv.out()
    return img


def tex_door_school(w=2.6, h=2.5):
    cv = Canvas(256, 256, w, h, "#2e1d12", ss=2)
    for x0 in (0.1, 1.33):
        x1 = x0 + 1.17
        cv.rect(x0, 0.1, x1, h, "#5a3820")
        cv.rrect(x0 + 0.17, 0.26, x1 - 0.17, 1.56, 0.05, "#2b1a0e")
        cv.rect(x0 + 0.22, 0.62, x1 - 0.22, 1.5, "#e2b46e")
        cv.ellipse((x0 + x1) / 2, 0.62, (x1 - x0) / 2 - 0.22, 0.3, "#e2b46e")
        for j in range(3):
            xx = x0 + 0.22 + (j + 1) * (x1 - x0 - 0.44) / 4
            cv.rect(xx - 0.012, 0.32, xx + 0.012, 1.5, "#2b1a0e")
        cv.rect(x0 + 0.17, 1.72, x1 - 0.17, h - 0.15, "#4a2e19")
        cv.rect(x0 + 0.24, 1.8, x1 - 0.24, h - 0.22, "#563620")
    cv.rect(1.27, 0.1, 1.33, h, "#1e130b")
    img, _ = cv.out()
    return img


def tex_ac_front(w=0.85, h=0.58):
    cv = Canvas(128, 96, w, h, "#e8e7e1", ss=2)
    cv.disk(0.30, 0.29, 0.23, "#45484b")
    for r in (0.21, 0.16, 0.11, 0.06):
        cv.ring(0.30, 0.29, r - 0.008, r, "#8d9194")
    cv.rect(0.293, 0.07, 0.307, 0.51, "#8d9194")
    cv.rect(0.08, 0.283, 0.52, 0.297, "#8d9194")
    for k in range(8):
        y = 0.08 + k * 0.055
        cv.rect(0.6, y, 0.8, y + 0.02, "#b9b9b3")
    img, _ = cv.out()
    return grime(img, 0.12, 3)


def tex_turf(w=42.0, h=22.0, W=1024, seed=71):
    """5-a-side artificial turf: mowing stripes, white lines (pitch 40 x 20 inset 1 m)"""
    rng = np.random.default_rng(seed)
    Hh = int(W * h / w)
    cv = Canvas(W, Hh, w, h, "#3b7a2c", ss=2)
    for k in range(int(w / 3.5) + 1):
        if k % 2:
            cv.rect(k * 3.5, 0, (k + 1) * 3.5, h, "#448a34")
    WH, lw = "#eef0ea", 0.1
    for gx in (1.0, w - 1.0):
        cv.ring(gx, h / 2, 6.0 - lw, 6.0, WH)
    cv.ring(w / 2, h / 2, 3.0 - lw, 3.0, WH)
    cv.disk(w / 2, h / 2, 0.13, WH)
    cv.disk(7.0, h / 2, 0.11, WH)
    cv.disk(w - 7.0, h / 2, 0.11, WH)
    cv.rect(w / 2 - lw / 2, 1.0, w / 2 + lw / 2, h - 1.0, WH)
    Mg = "#37722a"
    cv.rect(0, 0, 1.0, h, Mg)
    cv.rect(w - 1.0, 0, w, h, Mg)
    cv.rect(0, 0, w, 1.0, Mg)
    cv.rect(0, h - 1.0, w, h, Mg)
    cv.rrect_ring(1.0, 1.0, w - 1.0, h - 1.0, 0.001, lw, WH)
    img, _ = cv.out()
    img *= (0.86 + 0.22 * fbm(Hh, W, (8, 32, 128), (0.4, 0.3, 0.3), rng))[..., None]
    return img


def tex_court(w=30.0, h=17.0, W=1024, seed=72):
    """hard court: green surround, blue playing area 28 x 15 with white basketball lines"""
    rng = np.random.default_rng(seed)
    Hh = int(W * h / w)
    G, B, B2, WH, lw = "#2e7c5a", "#3a6dae", "#2f5d98", "#f2f2ee", 0.07
    cv = Canvas(W, Hh, w, h, G, ss=2)
    cv.rect(1.0, 1.0, w - 1.0, h - 1.0, B)
    cy = h / 2
    for s in (0, 1):
        bx = 1.0 if s == 0 else w - 1.0
        d = 1 if s == 0 else -1
        k0, k1 = sorted((bx, bx + d * 5.8))
        cv.rect(k0, cy - 2.45, k1, cy + 2.45, B2)
        cv.rrect_ring(k0, cy - 2.45, k1, cy + 2.45, 0.001, lw, WH)
        cv.ring(bx + d * 5.8, cy, 1.8 - lw, 1.8, WH)
        cv.ring(bx + d * 1.575, cy, 6.75 - lw, 6.75, WH)
    cv.ring(w / 2, cy, 1.8 - lw, 1.8, WH)
    cv.rect(w / 2 - lw / 2, 1.0, w / 2 + lw / 2, h - 1.0, WH)
    cv.rect(0, 0, 1.0, h, G)
    cv.rect(w - 1.0, 0, w, h, G)
    cv.rect(0, 0, w, 1.0, G)
    cv.rect(0, h - 1.0, w, h, G)
    cv.rrect_ring(1.0, 1.0, w - 1.0, h - 1.0, 0.001, lw, WH)
    img, _ = cv.out()
    img *= (0.88 + 0.2 * fbm(Hh, W, (6, 24, 96), (0.4, 0.3, 0.3), rng))[..., None]
    return img


def tex_brick_paving(res=512, tile=2.4, seed=51):
    """terracotta / buff interlock bricks in basket weave (0.2 x 0.1 m), tileable"""
    rng = np.random.default_rng(seed)
    X, Y = metric_grid(res, res, tile, tile)
    cell = 0.2
    ci, cj = np.floor(X / cell).astype(int), np.floor(Y / cell).astype(int)
    horiz = (ci + cj) % 2 == 0
    fx, fy = X % cell, Y % cell
    sub = np.where(horiz, fy >= 0.1, fx >= 0.1).astype(int)
    pal = np.array([hexc(c) for c in ("#c99a7c", "#d6ae8f", "#b98568", "#dfbc9e", "#c69273")])
    n = int(round(tile / cell))
    tbl = rng.integers(0, len(pal), (n, n, 2))
    img = pal[tbl[cj % n, ci % n, sub]]
    img = img * rng.uniform(0.9, 1.08, (n, n, 2))[cj % n, ci % n, sub][..., None]
    j = (fx < 0.008) | (fy < 0.008) | (horiz & (np.abs(fy - 0.1) < 0.004)) | (~horiz & (np.abs(fx - 0.1) < 0.004))
    img[j] *= 0.62
    img = grime(img, 0.12, 6)
    return img


def tex_ficus(res=256, seed=53):
    """clipped ficus foliage (tileable): dense small leaves"""
    rng = np.random.default_rng(seed)
    cv = Canvas(res, res, 1.0, 1.0, "#21401b", ss=1)
    for _ in range(1100):
        x, y = rng.random(2)
        rx, ry = rng.uniform(0.012, 0.026), rng.uniform(0.008, 0.016)
        c = mix("#2a5520", "#6a9a40", rng.random() ** 1.5) * rng.uniform(0.8, 1.08)
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                cv.ellipse(x + ox, y + oy, rx, ry, c)
    img, _ = cv.out()
    img *= (0.72 + 0.38 * fbm(res, res, (4, 8, 16), (0.4, 0.35, 0.25), rng))[..., None]
    return img


def tex_tree_card(res=512, seed=31, c0="#2f5a22", c1="#7fae4c", top=False):
    """RGBA canopy card (feathery courtyard tree): leaf clusters + a few branches, alpha-cut.
    top=True -> round crown seen from above (for the horizontal card)."""
    rng = np.random.default_rng(seed)
    cv = Canvas(res, res, 1.0, 1.0, "#3f6c2c", ss=1, alpha=True)
    if top:
        blobs = [(0.5 + 0.28 * math.cos(a), 0.5 + 0.28 * math.sin(a), rng.uniform(0.13, 0.19))
                 for a in np.linspace(0, TAU, 9)[:-1] + rng.uniform(-0.2, 0.2, 8)] + [(0.5, 0.5, 0.22)]
    else:
        for a in (-0.5, 0.0, 0.45, -0.2, 0.25):
            cv.stroke([(0.5, 1.0), (0.5 + a * 0.3, 0.7), (0.5 + a * 0.75, 0.42)], 0.012, "#5b4632")
        blobs = [(0.5 + rng.uniform(-0.32, 0.32), 0.42 + rng.uniform(-0.24, 0.2), rng.uniform(0.11, 0.19))
                 for _ in range(15)]
    for _ in range(3600 if top else 3200):
        bx, by, br = blobs[int(rng.integers(len(blobs)))]
        ang = rng.uniform(0, TAU)
        r = br * math.sqrt(rng.random())
        x, y = bx + r * math.cos(ang), by + r * math.sin(ang)
        if top:
            shade = np.clip(1.0 - 1.6 * math.hypot(x - 0.42, y - 0.42) + rng.uniform(-0.3, 0.3), 0, 1)
        else:
            shade = np.clip(0.25 + 0.75 * (1 - (y - 0.15) / 0.6) + rng.uniform(-0.3, 0.3), 0, 1)
        c = mix(c0, c1, shade) * rng.uniform(0.85, 1.08)
        cv.ellipse(x, y, rng.uniform(0.007, 0.015), rng.uniform(0.004, 0.009), c)
    img, a = cv.out()
    if (a > 0.5).any():
        img[a < 0.5] = img[a > 0.5].mean(axis=0)
    return img, a


def tex_chainlink(res=256, tile=0.5, pitch=0.0625, wire=0.0035, colr="#2c4d78"):
    """RGBA chain-link diamond mesh, tile x tile metres"""
    X, Y = metric_grid(res, res, tile, tile)
    a = (X + Y) % pitch
    b = (X - Y) % pitch
    wm = (np.minimum(a, pitch - a) < wire) | (np.minimum(b, pitch - b) < wire)
    img = np.ones((res, res, 3), np.float32) * hexc(colr)
    img *= (0.85 + 0.25 * (np.minimum(a, pitch - a) / max(wire, 1e-6)).clip(0, 1))[..., None]
    return img, wm.astype(np.float32)


def tex_railing(colr, w=1.2, h=1.5, bar=0.12, spear=True, rings=False, bw=0.011, wires=0):
    """RGBA iron railing card (tileable horizontally every w metres); wires = extra horizontal bars (mesh look)"""
    cv = Canvas(256, 320, w, h, colr, ss=2, alpha=True)
    cv.rect(0, h - 0.11, w, h - 0.05, colr)
    cv.rect(0, 0.17, w, 0.21, colr)
    if not spear:
        cv.rect(0, 0.02, w, 0.07, colr)
    for k in range(wires):
        y = 0.21 + (h - 0.32) * (k + 1) / (wires + 1)
        cv.rect(0, y - 0.012, w, y + 0.012, colr)
    for k in range(int(round(w / bar))):
        x = (k + 0.5) * bar
        cv.rect(x - bw, 0.06 if spear else 0.02, x + bw, h - 0.05, colr)
        if spear:
            cv.poly([(x - 0.032, 0.085), (x + 0.032, 0.085), (x, 0.0)], colr)
        if rings:
            cv.ring(x + bar / 2, 0.28, 0.025, 0.036, colr)
    if rings:
        cv.rect(0, 0.33, w, 0.35, colr)
    img, a = cv.out()
    return img, a


def tex_flag(w=1.8, h=1.2):
    """Egyptian flag (red / white / black + gold eagle), no text"""
    cv = Canvas(384, 256, w, h, "#ffffff", ss=2)
    cv.rect(0, 0, w, h / 3, "#ce1126")
    cv.rect(0, 2 * h / 3, w, h, "#141414")
    eagle(cv, w / 2, h / 2 + 0.01, 0.16)
    img, _ = cv.out()
    return img


def eagle(cv, cx, cy, s, gold="#c09300"):
    """simplified Eagle of Saladin (gold) - local units u right / v up, scaled by s metres (from the roadside kit)"""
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
    sh = [(-0.20, 0.26), (0.20, 0.26), (0.20, -0.18), (0.0, -0.42), (-0.20, -0.18)]
    cv.poly(P(sh), "#ffffff")
    cv.poly(P([(-0.20, 0.26), (-0.067, 0.26), (-0.067, -0.33), (-0.20, -0.18)]), "#ce1126")
    cv.poly(P([(0.067, 0.26), (0.20, 0.26), (0.20, -0.18), (0.067, -0.33)]), "#1a1a1a")
    cv.poly(P([(-0.16, -0.50), (0.16, -0.50), (0.24, -0.70), (-0.24, -0.70)]), gold)
    cv.rrect(*T(-0.62, -0.70), *T(0.62, -0.86), 0.04 * s, gold)


def tex_stair_opening():
    """dark stair landing seen through a ribbon opening, pale handrail + balusters"""
    cv = Canvas(512, 128, 4.0, 1.0, "#2a2622", ss=2)
    cv.vgrad("#463e36", "#17140f")
    for k in range(40):
        x = (k + 0.5) * 0.1
        cv.rect(x - 0.01, 0.45, x + 0.01, 0.98, "#a9a397")
    cv.rect(0, 0.40, 4.0, 0.47, "#d9d4c8")
    img, _ = cv.out()
    return img


def tex_shutter(res=256, tile=1.0, seed=81):
    """galvanised roller shutter (loading docks)"""
    rng = np.random.default_rng(seed)
    X, Y = metric_grid(res, res, tile, tile)
    img = np.ones((res, res, 3), np.float32) * hexc("#a4a8aa")
    rib = (Y % 0.08) / 0.08
    img *= (0.82 + 0.3 * np.sin(rib * math.pi))[..., None]
    img *= (0.9 + 0.15 * fbm(res, res, (4, 16, 32), (0.4, 0.3, 0.3), rng))[..., None]
    return img


def tex_screen(w=6.0, h=4.0):
    """default video-screen frame: generic bright promo layout, no text"""
    cv = Canvas(768, 512, w, h, "#0b2a6b", ss=2)
    cv.vgrad("#1155c7", "#0a2a66")
    cv.disk(4.4, 1.9, 1.5, "#ffcc33")
    cv.disk(4.4, 1.9, 1.1, "#ff7a1a")
    cv.poly([(0, 3.0), (6.0, 2.3), (6.0, 2.7), (0, 3.4)], "#ffffff")
    cv.poly([(0, 3.4), (6.0, 2.7), (6.0, 4.0), (0, 4.0)], "#e3262d")
    cv.rrect(0.4, 0.5, 2.9, 1.2, 0.1, "#ffffff")
    cv.rrect(0.4, 1.4, 2.2, 1.7, 0.08, "#ffcc33")
    for x, y, r in ((3.2, 0.5, 0.12), (5.6, 0.6, 0.18), (5.7, 3.3, 0.1), (3.0, 2.0, 0.08)):
        cv.disk(x, y, r, "#ffffff")
    img, _ = cv.out()
    return img


# ------------------------------------------------------------------ images + materials (Principled BSDF only)
print("TEXTURES ...")
TREE_C, TREE_A = tex_tree_card()
TREE2_C, TREE2_A = tex_tree_card(seed=37, c0="#26491c", c1="#5e8f3a")
CHAIN_C, CHAIN_A = tex_chainlink()
NET_C, NET_A = tex_chainlink(tile=0.5, pitch=0.1, wire=0.004, colr="#eeeeea")
RAILB_C, RAILB_A = tex_railing("#151515", spear=True, rings=True)
RAILG_C, RAILG_A = tex_railing("#2c6a37", bar=0.1, spear=False, bw=0.017, wires=4)
TREET_C, TREET_A = tex_tree_card(seed=39, top=True)
IM = {
    "cream": make_image("tx_render_cream", tex_facade_render("#efe2c4", seed=101)),
    "cream_lt": make_image("tx_render_ivory", tex_facade_render("#f5ecd6", seed=109, streak=0.05)),
    "beige": make_image("tx_render_beige", tex_facade_render("#d5c4a0", seed=102)),
    "beige_lt": make_image("tx_render_beige_light", tex_facade_render("#e1d3b4", seed=103, streak=0.06)),
    "wallbeige": make_image("tx_render_wall_beige", tex_facade_render("#cdb68c", seed=104, streak=0.15)),
    "plinth": make_image("tx_plinth_stone", tex_concrete("#ae9a78", seed=105)),
    "render_w": make_image("tx_render_white", tex_render("#f1efe8")),
    "roof": make_image("tx_roof_concrete", tex_concrete("#9c978c", seed=106)),
    "conc": make_image("tx_concrete_light", tex_concrete("#bdb6a8", seed=107)),
    "galv": make_image("tx_steel_galvanised", tex_galv()),
    "win": make_image("tx_window_atlas", tex_window_atlas()),
    "curtain": make_image("tx_glass_curtain_blue", tex_curtain_glass()),
    "curtain_mall": make_image("tx_glass_curtain_bluegrey", tex_curtain_glass(
        tile=4.8, nx=3, ny=3, pal=("#3a5878", "#456684", "#31506f", "#56789a"), mull="#2a3138",
        refl="#c9d9e8", seed=42)),
    "lobby": make_image("tx_glass_lobby_pane", tex_lobby_pane()),
    "granite_red": make_image("tx_granite_redbrown", tex_granite_floor()),
    "granite_grey": make_image("tx_granite_grey", tex_granite_floor(512, 4.8, "#a9a59d", "#d8d4cc", None, 45)),
    "granite_blk": make_image("tx_granite_black", tex_granite_black()),
    "sandstone": make_image("tx_sandstone_ashlar", tex_sandstone()),
    "wood_sign": make_image("tx_sign_wood_slats", tex_wood_slats()),
    "sign_navy": make_image("tx_sign_navy_blank", tex_sign_blank(10.0, 2.2, "#14285e", "#3a5fb0")),
    "sign_white": make_image("tx_sign_white_blank", tex_sign_blank(14.0, 3.0, "#f3f3ef", "#1f7a3e", bw=0.08)),
    "sign_green": make_image("tx_sign_green_blank", tex_sign_blank(2.6, 0.42, "#1d4b32", "#c9a74a", 0.025, 0.02, 0.02)),
    "sign_mall": make_image("tx_sign_mall_blank", tex_sign_blank(24.0, 3.5, "#f2efe6", "#1f4fa0", bw=0.1, inset=0.08)),
    "sign_mall_side": make_image("tx_sign_mall_side_blank", tex_sign_blank(12.0, 3.0, "#f2efe6", "#1f4fa0", bw=0.08)),
    "screen": make_image("tx_screen_default", tex_screen()),
    "medical": make_image("tx_sign_medical_crescent", tex_medical()),
    "door_school": make_image("tx_door_school_wood", tex_door_school()),
    "ac": make_image("tx_ac_unit_front", tex_ac_front()),
    "turf": make_image("tx_turf_pitch_5aside", tex_turf()),
    "court": make_image("tx_hard_court", tex_court()),
    "brick": make_image("tx_paving_brick_basketweave", tex_brick_paving()),
    "ficus": make_image("tx_ficus_foliage", tex_ficus()),
    "tree": make_image("tx_tree_card_A", TREE_C, TREE_A),
    "tree2": make_image("tx_tree_card_B", TREE2_C, TREE2_A),
    "tree_top": make_image("tx_tree_card_top", TREET_C, TREET_A),
    "chain": make_image("tx_fence_chainlink_blue", CHAIN_C, CHAIN_A),
    "net": make_image("tx_goal_net", NET_C, NET_A),
    "rail_blk": make_image("tx_railing_black_spear", RAILB_C, RAILB_A),
    "rail_grn": make_image("tx_railing_green", RAILG_C, RAILG_A),
    "flag": make_image("tx_flag_egypt", tex_flag()),
    "stair_open": make_image("tx_stair_opening", tex_stair_opening()),
    "clad": make_image("tx_cladding_yellow_grooved", tex_cladding()),
    "clad_plain": make_image("tx_render_yellow", tex_facade_render("#dcb556", seed=112, streak=0.07)),
    "shutter": make_image("tx_roller_shutter", tex_shutter()),
}

MATS, TILE = {}, {}


def mat(name, rgb=(0.8, 0.8, 0.8), rough=0.6, metal=0.0, image=None, tile=1.0, alpha=1.0, emit=None, emit_strength=0.0,
        double=False, normal=None, clip=False, emit_image=False):
    """rgb = linear colour. image -> base colour texture (tile = metres per repeat for box-projected UVs).
    clip -> image alpha through Math:Round (glTF alphaMode MASK). emit_image -> the image also drives emission."""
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
        if emit_image:
            nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = emit_strength or 1.0
        if clip:
            r = nt.nodes.new("ShaderNodeMath")
            r.operation = "ROUND"
            r.location = (-250, 0)
            nt.links.new(t.outputs["Alpha"], r.inputs[0])
            nt.links.new(r.outputs[0], b.inputs["Alpha"])
            double = True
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


# hospital
M_CREAM = tmat("Render_Cream_Hospital", "cream", 0.85, tile=4.0)
M_IVORY = tmat("Render_Ivory_Trim", "cream_lt", 0.8, tile=4.0)
M_HOOD = tmat("Render_White_Sunshade", "render_w", 0.75, tile=2.0)
M_GLASS_BLUE = tmat("Glass_Blue_Reflective", "curtain", 0.06, tile=4.8, metal=0.55)
M_LOBBY = tmat("Glass_Lobby_Dark", "lobby", 0.08, metal=0.45)
M_DOOR_GLASS = mat("Glass_Door_Dark", lin("#18202c"), 0.06, 0.4)
M_GOLD = mat("Metal_Gold_Frame", lin("#caa24c"), 0.28, 1.0)
M_BRONZE = mat("Metal_Bronze_Trim", lin("#8b6a3e"), 0.32, 0.85)
M_GRANITE_RED = tmat("Granite_RedBrown_Polished", "granite_red", 0.14, tile=4.8)
M_GRANITE_BLK = tmat("Granite_Black_Polished", "granite_blk", 0.12, tile=1.2)
M_SANDSTONE = tmat("Sandstone_Ashlar", "sandstone", 0.8, tile=1.2)
M_FRAME_DK = mat("Alu_Frame_DarkGrey", lin("#2b2f36"), 0.35, 0.7)
M_IRON = mat("Iron_Black_Paint", lin("#151515"), 0.45, 0.4)
M_RAIL_BLK = tmat("Railing_Black_Card", "rail_blk", 0.45, metal=0.4, clip=True)
M_LANTERN = mat("Lantern_Glass_Warm", lin("#fff1cc"), 0.2, emit=(1.0, 0.85, 0.6), emit_strength=2.5)
M_LENS = mat("Floodlight_Lens", lin("#fff4dc"), 0.2, emit=(1.0, 0.92, 0.76), emit_strength=3.0)
M_HOUSING = mat("Lamp_Housing_Dark", lin("#2c2f33"), 0.45, 0.6)
M_MARBLE = mat("Marble_Floor_Light", lin("#d9d2c6"), 0.15)
M_CEIL = mat("Ceiling_White", lin("#eeeeea"), 0.8)
M_CEIL_LIGHT = mat("Light_Ceiling_Panel", lin("#f8fbff"), 0.3, emit=(0.95, 0.97, 1.0), emit_strength=4.0)
M_WOOD = tmat("Wood_Panel_Warm", "wood_sign", 0.5, tile=4.0)
M_TANK = mat("Water_Tank_Black_PE", lin("#1f1f21"), 0.55)
M_TANK_W = mat("Water_Tank_White_PE", lin("#e2e2dc"), 0.5)
M_DOOR_METAL = mat("Door_Metal_Grey", lin("#6f7478"), 0.5, 0.5)
M_SIGN_BOX = mat("Sign_Box_Grey", lin("#5c6166"), 0.45, 0.6)
# shared
M_WIN = tmat("Window_Alu_Atlas", "win", 0.3, metal=0.1)
M_ROOF = tmat("Roof_Concrete", "roof", 0.92, tile=3.0)
M_CONC = tmat("Concrete_Light", "conc", 0.9, tile=2.0)
M_GALV = tmat("Steel_Galvanised", "galv", 0.42, tile=2.0, metal=0.75)
M_STEEL = mat("Steel_Painted_Grey", lin("#7b8084"), 0.5, 0.5)
M_STEEL_DK = mat("Steel_Painted_Dark", lin("#3a3e42"), 0.5, 0.45)
M_STEEL_W = mat("Steel_Painted_White", lin("#e6e7e4"), 0.4, 0.4)
M_AC = mat("AC_Unit_Body", lin("#e9e8e2"), 0.5)
M_AC_FRONT = tmat("AC_Unit_Front", "ac", 0.5)
# school
M_BEIGE = tmat("Render_Beige_School", "beige", 0.88, tile=4.0)
M_BEIGE_LT = tmat("Render_Beige_Light", "beige_lt", 0.85, tile=4.0)
M_PLINTH = tmat("Plinth_Stone", "plinth", 0.9, tile=2.0)
M_STEP = tmat("Steps_Granite_Grey", "granite_grey", 0.35, tile=4.8)
M_STAIR_OPEN = tmat("Stair_Opening_Dark", "stair_open", 0.8)
M_DOOR_SCHOOL = tmat("Door_School_Wood", "door_school", 0.55)
M_RAIL_DK = mat("Handrail_Black", lin("#1d1d1d"), 0.4, 0.5)
# grounds
M_WALL = tmat("Render_Wall_Beige", "wallbeige", 0.9, tile=4.0)
M_RAIL_GRN = tmat("Railing_Green_Card", "rail_grn", 0.5, metal=0.3, clip=True)
M_GREEN_STEEL = mat("Steel_Painted_Green", lin("#2f6b3a"), 0.5, 0.3)
M_BRICK = tmat("Paving_Brick_Interlock", "brick", 0.85, tile=2.4)
M_TURF = tmat("Turf_Pitch_5aside", "turf", 0.9)
M_COURT = tmat("Hard_Court_Blue_Green", "court", 0.7)
M_FICUS = tmat("Ficus_Clipped_Foliage", "ficus", 0.75, tile=1.4)
M_BARK = mat("Tree_Bark", lin("#5b4a3a"), 0.9)
M_TREE = tmat("Tree_Canopy_Card_A", "tree", 0.7, clip=True)
M_TREE2 = tmat("Tree_Canopy_Card_B", "tree2", 0.7, clip=True)
M_TREE_TOP = tmat("Tree_Canopy_Card_Top", "tree_top", 0.7, clip=True)
M_CHAIN = tmat("Fence_ChainLink_Blue", "chain", 0.5, metal=0.4, clip=True)
M_NET = tmat("Goal_Net_White", "net", 0.7, clip=True)
M_BLUE_STEEL = mat("Steel_Painted_Blue", lin("#1f4f9e"), 0.45, 0.4)
M_WHITE = mat("Paint_White", lin("#f1f1ee"), 0.45)
M_ORANGE = mat("Rim_Orange", lin("#e0561b"), 0.4, 0.6)
M_FLAG = tmat("Flag_Egypt_Fabric", "flag", 0.8, double=True)
M_SOIL = mat("Soil_Dark", lin("#4a3a2c"), 0.95)
# mall
M_CLAD = tmat("Cladding_Yellow_Grooved", "clad", 0.75, tile=2.4)
M_CLAD_PLAIN = tmat("Render_Yellow_Sand", "clad_plain", 0.8, tile=4.0)
M_GLASS_MALL = tmat("Glass_BlueGrey_Curtain", "curtain_mall", 0.05, tile=4.8, metal=0.6)
M_CANOPY = mat("Glass_Canopy_Tinted", lin("#2c3e4e"), 0.05, 0.3, alpha=0.6)
M_SHUTTER = tmat("Roller_Shutter_Galv", "shutter", 0.5, tile=1.0, metal=0.6)
M_POT = mat("Planter_White_Gloss", lin("#f2f2ef"), 0.25)

PANEL_MATS = {
    "wood": tmat("Sign_Wood_Slats_Blank", "wood_sign", 0.6),
    "navy": tmat("Sign_Navy_Blank", "sign_navy", 0.65),
    "white": tmat("Sign_White_Green_Blank", "sign_white", 0.6),
    "green": tmat("Sign_Green_Gold_Blank", "sign_green", 0.6),
    "medical": tmat("Sign_Medical_Crescent", "medical", 0.5),
    "mall": tmat("Sign_Mall_Blank", "sign_mall", 0.6),
    "mall_side": tmat("Sign_Mall_Side_Blank", "sign_mall_side", 0.6),
    "screen": tmat("Screen_Default_Ad", "screen", 0.25, emit_image=True, emit_strength=1.0),
}


# ------------------------------------------------------------------ mesh builder (from the roadside kit, + shared-vertex quads)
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

    def quadv(self, vs, m, out=None, uv=None, smooth=False):
        """face from existing BMVerts (shared -> smooth shading across faces); uv = per-vertex list (order of vs)"""
        f = self.bm.faces.new(vs)
        f.material_index = self.mi(m)
        f.smooth = smooth
        if out is not None:
            f.normal_update()
            if f.normal.dot(Vector(out)) < 0:
                f.normal_flip()
        if uv is not None:
            mp = {v: t for v, t in zip(vs, uv)}
            for l in f.loops:
                l[self.uvl].uv = mp[l.vert]
            self.fixed_uv.add(f)
        return f

    def face(self, pts, m, uv=None, out=None, smooth=False):
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        return self.quadv(vs, m, out=out, uv=uv, smooth=smooth)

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

    def mark(self):
        return set(self.bm.verts)

    def finish(self, name, parent=None):
        bm = self.bm
        ngons = [f for f in bm.faces if len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(bm, faces=ngons, quad_method="BEAUTY", ngon_method="EAR_CLIP")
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

    def __init__(self, name, budget, kind):
        self.name, self.budget, self.kind = name, budget, kind
        self.root = empty(name)
        self.body = MB()
        self.panels = []
        self.subs = []
        self.hooks = []
        self.extra = {}
        self.notes = ""

    def panel_obj(self, export_name, mb, size, center, normal, role, color=None, text=None, **extra):
        ob = mb.finish(export_name + "__" + self.name, self.root)
        self.panels.append(dict(obj=ob, export=export_name, size=size, center=center, normal=normal, role=role,
                                color=color, text=text, extra=extra))
        return ob

    def sub_obj(self, name, mb, role, notes=""):
        ob = mb.finish(name, self.root)
        self.subs.append(dict(object=name, role=role, notes=notes))
        return ob

    def hook(self, name, p, notes=""):
        e = empty(name)
        e.parent = self.root
        e.location = p
        self.hooks.append(dict(name=name, p=p, notes=notes))
        return e

    def done(self):
        self.body_ob = self.body.finish(self.name + "_Body", self.root)
        return self


ITEMS = []


# ================================================================== geometry helpers (walls, arcs, cornices)
def dedupe(vals, eps=1e-4):
    out = []
    for v in sorted(vals):
        if not out or v - out[-1] > eps:
            out.append(v)
    return out


def subdivide(us, maxgap, keep_out=()):
    """insert breaks so no gap exceeds maxgap (gaps fully inside a keep_out interval are left alone)"""
    us = dedupe(us)
    out = [us[0]]
    for a, b in zip(us, us[1:]):
        inside = any(lo - 1e-6 <= a and b <= hi + 1e-6 for lo, hi in keep_out)
        if not inside and b - a > maxgap:
            n = int(math.ceil((b - a) / maxgap))
            out += [a + (b - a) * k / n for k in range(1, n)]
        out.append(b)
    return out


def line_path(a, b):
    """straight wall a -> b (2D). Walk it left -> right as seen from OUTSIDE; outward normal = (dy, -dx)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    t = (dx / L, dy / L)
    n = (t[1], -t[0])
    return (lambda u: ((a[0] + t[0] * u, a[1] + t[1] * u), n)), L


def arc_path(c, R, th_a, th_b):
    """convex arc wall from angle th_a to th_b (CCW, th_b > th_a = left -> right from outside); u = arc length"""
    L = (th_b - th_a) * R

    def f(u):
        th = th_a + u / R
        return (c[0] + R * math.cos(th), c[1] + R * math.sin(th)), (math.cos(th), math.sin(th))
    return f, L


def find(ws, um, zm):
    for w in ws:
        if w["u0"] < um < w["u1"] and w["z0"] < zm < w["z1"]:
            return w
    return None


def facade(mb, path, us, zs, cell=None, wall=None, ztop=None, smooth=False):
    """Wall surface along 'path' on a (us x zs) grid with punched recesses (real reveals).
    cell(umid, zmid) -> None (plain wall) | {'kind': 'flat', 'm': mat} |
       {'kind': 'recess', u0, u1, z0, z1 (extent of the opening), depth, m, uv=(a0, a1) atlas u-range | tile=(tu, tv),
        rm = reveal material, mb = MB for the back face (e.g. a separate glass object)}
    Openings may span several grid cells (UVs span the opening). Reveals step between different recess depths.
    Returns the list of distinct recess specs placed."""
    bm = mb.bm
    us, zs = dedupe(us), dedupe(zs)
    PN = [path(u) for u in us]
    nu, nz = len(us), len(zs)

    def zat(i, j):
        return ztop(us[i]) if (ztop is not None and j == nz - 1) else zs[j]
    V = [[bm.verts.new((PN[i][0][0], PN[i][0][1], zat(i, j))) for j in range(nz)] for i in range(nu)]
    spec = {}
    for i in range(nu - 1):
        for j in range(nz - 1):
            spec[(i, j)] = cell((us[i] + us[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2) if cell else None

    def depth(i, j):
        s = spec.get((i, j))
        return s["depth"] if (s and s.get("kind") == "recess") else 0.0

    def vat(b_, i, j, d):
        (p, n) = PN[i]
        return b_.verts.new((p[0] - n[0] * d, p[1] - n[1] * d, zat(i, j)))

    placed = {}
    for (i, j), s in spec.items():
        (p0, n0), (p1, n1) = PN[i], PN[i + 1]
        nrm = ((n0[0] + n1[0]) / 2, (n0[1] + n1[1]) / 2, 0.0)
        if not s or s.get("kind") == "flat":
            mb.quadv((V[i][j], V[i + 1][j], V[i + 1][j + 1], V[i][j + 1]), wall if not s else s["m"], out=nrm,
                     smooth=smooth)
            continue
        dep = s["depth"]
        tgt = s.get("mb", mb)
        if "tile" in s:
            tu_, tv_ = s["tile"]
            tu = lambda u: (u - s["u0"]) / tu_
            tv = lambda z: (z - s["z0"]) / tv_
        else:
            a0, a1 = s.get("uv", (0.0, 1.0))
            tu = lambda u: a0 + (a1 - a0) * (u - s["u0"]) / (s["u1"] - s["u0"])
            tv = lambda z: (z - s["z0"]) / (s["z1"] - s["z0"])
        bv = [vat(tgt.bm, i, j, dep), vat(tgt.bm, i + 1, j, dep), vat(tgt.bm, i + 1, j + 1, dep), vat(tgt.bm, i, j + 1, dep)]
        uvs = [(tu(us[i]), tv(zs[j])), (tu(us[i + 1]), tv(zs[j])), (tu(us[i + 1]), tv(zs[j + 1])), (tu(us[i]), tv(zs[j + 1]))]
        tgt.quadv(bv, s["m"], out=nrm, uv=uvs, smooth=smooth)
        placed[id(s)] = s
        rm = s.get("rm", wall)
        T = Vector((p1[0] - p0[0], p1[1] - p0[1], 0.0)).normalized()
        # reveals: (neighbour cell, my corner index pair (grid), facing)
        for (ni, nj), (ca, cb), out in (((i, j - 1), ((i, j), (i + 1, j)), (0, 0, 1)),
                                         ((i, j + 1), ((i, j + 1), (i + 1, j + 1)), (0, 0, -1)),
                                         ((i - 1, j), ((i, j), (i, j + 1)), tuple(T)),
                                         ((i + 1, j), ((i + 1, j), (i + 1, j + 1)), tuple(-T))):
            dn = depth(ni, nj) if (0 <= ni < nu - 1 and 0 <= nj < nz - 1) else 0.0
            if dn >= dep - 1e-6:
                continue
            if dn < 1e-6:
                oa, ob = V[ca[0]][ca[1]], V[cb[0]][cb[1]]
            else:
                oa, ob = vat(bm, ca[0], ca[1], dn), vat(bm, cb[0], cb[1], dn)
            ia, ib = vat(bm, ca[0], ca[1], dep), vat(bm, cb[0], cb[1], dep)
            mb.quadv((oa, ob, ib, ia), rm, out=out)
    return list(placed.values())


def arc_pts(c, R, th_a, th_b, n):
    """n+1 points (point, outward normal) on an arc"""
    out = []
    for k in range(n + 1):
        th = th_a + (th_b - th_a) * k / n
        out.append(((c[0] + R * math.cos(th), c[1] + R * math.sin(th)), (math.cos(th), math.sin(th))))
    return out


def ribbon(mb, P2, z0, z1, m, outs, uv=False, smooth=True):
    """vertical strip through 2D points (shared verts); z0/z1 scalars or per-point lists; outs = 2D normals"""
    bm = mb.bm
    n = len(P2) - 1
    Z0 = z0 if isinstance(z0, (list, tuple)) else [z0] * (n + 1)
    Z1 = z1 if isinstance(z1, (list, tuple)) else [z1] * (n + 1)
    lo = [bm.verts.new((p[0], p[1], Z0[k])) for k, p in enumerate(P2)]
    hi = [bm.verts.new((p[0], p[1], Z1[k])) for k, p in enumerate(P2)]
    for k in range(n):
        o = ((outs[k][0] + outs[k + 1][0]) / 2, (outs[k][1] + outs[k + 1][1]) / 2, 0.0)
        uvs = [(k / n, 0.0), ((k + 1) / n, 0.0), ((k + 1) / n, 1.0), (k / n, 1.0)] if uv else None
        mb.quadv((lo[k], lo[k + 1], hi[k + 1], hi[k]), m, out=o, uv=uvs, smooth=smooth)


def hstrip(mb, A, B, za, zb, m, up=True):
    """horizontal-ish strip between polylines A and B (2D, same count); za / zb scalars or lists"""
    n = len(A)
    ZA = za if isinstance(za, (list, tuple)) else [za] * n
    ZB = zb if isinstance(zb, (list, tuple)) else [zb] * n
    for k in range(n - 1):
        mb.face([(A[k][0], A[k][1], ZA[k]), (A[k + 1][0], A[k + 1][1], ZA[k + 1]),
                 (B[k + 1][0], B[k + 1][1], ZB[k + 1]), (B[k][0], B[k][1], ZB[k])], m, out=(0, 0, 1 if up else -1))


def seg_normals(P, closed):
    n = len(P)
    out = []
    for k in range(n if closed else n - 1):
        a, b = P[k], P[(k + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        out.append((dy / L, -dx / L))
    return out


def offset_poly(P, d, closed=True):
    """offset a 2D polyline (left->right seen from outside, i.e. CCW from above) by d outward, mitred joints"""
    SN = seg_normals(P, closed)
    n = len(P)
    out = []
    for k in range(n):
        if closed:
            n1, n2 = SN[k - 1], SN[k % len(SN)]
        else:
            n1, n2 = SN[max(k - 1, 0)], SN[min(k, len(SN) - 1)]
        mx, my = n1[0] + n2[0], n1[1] + n2[1]
        dot = n1[0] * n2[0] + n1[1] * n2[1]
        s = d / (1 + dot) if 1 + dot > 1e-3 else d
        out.append((P[k][0] + mx * s, P[k][1] + my * s))
    return out


def cornice(mb, P, Z, proj, h, th, zroof, m, m_in=None, closed=True):
    """parapet coping along a wall-line loop P (heights Z per point): front band, soffit, cap, inner parapet face"""
    O = offset_poly(P, proj, closed)
    I = offset_poly(P, -th, closed)
    SN = seg_normals(P, closed)
    bm = mb.bm
    n = len(P)
    ot = [bm.verts.new((O[k][0], O[k][1], Z[k])) for k in range(n)]
    ob = [bm.verts.new((O[k][0], O[k][1], Z[k] - h)) for k in range(n)]
    wb = [bm.verts.new((P[k][0], P[k][1], Z[k] - h)) for k in range(n)]
    it_ = [bm.verts.new((I[k][0], I[k][1], Z[k])) for k in range(n)]
    ib = [bm.verts.new((I[k][0], I[k][1], zroof)) for k in range(n)]
    for k in range(len(SN)):
        k2 = (k + 1) % n
        sn = SN[k]
        mb.quadv((ob[k], ob[k2], ot[k2], ot[k]), m, out=(sn[0], sn[1], 0), smooth=True)
        mb.quadv((wb[k], wb[k2], ob[k2], ob[k]), m, out=(0, 0, -1))
        mb.quadv((it_[k], it_[k2], ot[k2], ot[k]), m, out=(0, 0, 1))
        mb.quadv((ib[k], ib[k2], it_[k2], it_[k]), m_in or m, out=(-sn[0], -sn[1], 0), smooth=True)
    return I


def hexa(mb, bot, top, m):
    """convex 8-corner block: bot / top = 4 corners each, same order"""
    cx = sum(p[0] for p in bot + top) / 8
    cy = sum(p[1] for p in bot + top) / 8
    cz = sum(p[2] for p in bot + top) / 8
    mb.face(bot, m, out=(0, 0, -1))
    mb.face(top, m, out=(0, 0, 1))
    for i in range(4):
        j = (i + 1) % 4
        pts = [bot[i], bot[j], top[j], top[i]]
        mx = sum(p[0] for p in pts) / 4 - cx
        my = sum(p[1] for p in pts) / 4 - cy
        mz = sum(p[2] for p in pts) / 4 - cz
        mb.face(pts, m, out=(mx, my, mz))


def yaw_to(n2):
    """Rz angle that turns local -Y onto the 2D direction n2"""
    return math.atan2(n2[0], -n2[1])


def stadium(mb, cx, y, z0, z1, w, depth, m_front, m_edge, n_arc=10):
    """glass panel with half-round top and bottom ends on a wall at plane y (facing -Y), proud by depth"""
    r = w / 2
    pts = []
    for k in range(n_arc + 1):
        a = math.pi + math.pi * k / n_arc
        pts.append((cx + r * math.cos(a), z0 + r + r * math.sin(a)))
    for k in range(n_arc + 1):
        a = math.pi * k / n_arc
        pts.append((cx + r * math.cos(a), z1 - r + r * math.sin(a)))
    mb.face([(x, y - depth, z) for x, z in pts], m_front, out=(0, -1, 0))
    zc = (z0 + z1) / 2
    n = len(pts)
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        mx, mz = (a[0] + b[0]) / 2 - cx, (a[1] + b[1]) / 2 - zc
        mb.face([(a[0], y - depth, a[1]), (b[0], y - depth, b[1]), (b[0], y, b[1]), (a[0], y, a[1])], m_edge,
                out=(mx, 0, mz))


def hood(mb, path, w, extra=0.3, depth=0.5, tilt=16):
    """small white concrete sunshade over a window"""
    (p, n) = path((w["u0"] + w["u1"]) / 2)
    rot = Rz(yaw_to(n)) @ Rx(math.radians(tilt))
    c = (p[0] + n[0] * (depth / 2 - 0.02), p[1] + n[1] * (depth / 2 - 0.02), w["z1"] + 0.16)
    mb.box(c, ((w["u1"] - w["u0"]) + extra, depth, 0.09), M_HOOD, rot=rot)


def ac_unit(mb, p, n2):
    """split-AC outdoor unit hung on a wall (p = wall point incl. height, n2 = outward 2D normal)"""
    R = Rz(yaw_to(n2))
    c = (p[0] + n2[0] * 0.2, p[1] + n2[1] * 0.2, p[2])
    mb.box(c, (0.85, 0.3, 0.58), M_AC, rot=R, fm={"-y": M_AC_FRONT}, uvfit={"-y": (0, 0, 1, 1)})
    mb.box((p[0] + n2[0] * 0.2, p[1] + n2[1] * 0.2, p[2] - 0.31), (0.75, 0.36, 0.04), M_STEEL_DK, rot=R)


def floodlight(mb, p, dir2, tilt, size=(0.45, 0.18, 0.32)):
    """flood head at p; lens faces dir2 (2D) tilted down by 'tilt' degrees"""
    R = Rz(yaw_to(dir2)) @ Rx(math.radians(tilt))
    mb.box(p, size, M_HOUSING, rot=R, fm={"-y": M_LENS})


def water_tank(mb, x, y, z0, r=0.6, h=1.35, m=None):
    mb.lathe([(r, z0), (r, z0 + h), (r * 0.82, z0 + h + 0.12), (r * 0.3, z0 + h + 0.17), (0.0, z0 + h + 0.18)], 12,
             m or M_TANK, smooth=True, mtx=TR(x, y, 0))
    mb.cyl((x, y, z0 + h + 0.17), (x, y, z0 + h + 0.27), r * 0.25, 8, m or M_TANK)


def sign_box(mb, cx, cy, cz, w, h, depth, back_m, frame_m, fw=0.06):
    """light-box body behind a -Y facing panel at y=cy (front face left open for the panel object) + bezel"""
    mb.bmm((cx - w / 2, cy, cz - h / 2), (cx + w / 2, cy + depth, cz + h / 2), back_m, skip=("-y",))
    fy0, fy1 = cy - 0.03, cy + depth * 0.5
    mb.bmm((cx - w / 2 - fw, fy0, cz + h / 2), (cx + w / 2 + fw, fy1, cz + h / 2 + fw), frame_m)
    mb.bmm((cx - w / 2 - fw, fy0, cz - h / 2 - fw), (cx + w / 2 + fw, fy1, cz - h / 2), frame_m)
    mb.bmm((cx - w / 2 - fw, fy0, cz - h / 2), (cx - w / 2, fy1, cz + h / 2), frame_m)
    mb.bmm((cx + w / 2, fy0, cz - h / 2), (cx + w / 2 + fw, fy1, cz + h / 2), frame_m)


def card(mb, p0, p1, z0, z1, m, tile_w=1.2, tile_h=None):
    """vertical alpha card between 2D points p0 -> p1 (u repeats every tile_w m; v 0..1 or z / tile_h)"""
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    v1 = 1.0 if tile_h is None else (z1 - z0) / tile_h
    mb.face([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], m,
            uv=[(0, 0), (L / tile_w, 0), (L / tile_w, v1), (0, v1)])


# ================================================================== 1. Hospital_Private
def build_hospital():
    it = Item("Hospital_Private", 15000, "building")
    mb = it.body
    glass = MB()
    rng = random.Random(77)
    XO, XW, YF, YB, YA = 13.0, 7.5, 5.6, 23.6, 4.0      # half width, wing inner x, wing front, back, bow apex
    ZG, FH, ZR, ZP, HUMP = 0.35, 3.5, 24.6, 25.3, 1.5
    FL = [ZG + FH * k for k in range(7)]                 # 7 storeys
    R = (XW ** 2 + (YF - YA) ** 2) / (2 * (YF - YA))
    C = (0.0, YA + R)
    TH0 = math.asin(XW / R)
    bow, LB = arc_path(C, R, -math.pi / 2 - TH0, -math.pi / 2 + TH0)
    LC = LB / 2
    bow_top = lambda u: ZP + HUMP * math.sin(math.pi * min(max(u / LB, 0.0), 1.0)) ** 2
    wrow = lambda f: (f + 0.9, f + 2.5)
    plinth_blk = dict(kind="flat", m=M_GRANITE_BLK)
    plinth_st = dict(kind="flat", m=M_SANDSTONE)

    def win(u0, u1, z0, z1, var=None, hood_=True):
        v = rng.choice((0, 0, 1, 1, 2)) if var is None else var
        return dict(kind="recess", u0=u0, u1=u1, z0=z0, z1=z1, depth=0.22, m=M_WIN, uv=(v * 0.25, v * 0.25 + 0.25),
                    win=True, hood=hood_)

    # ---- curved (convex) centre facade: lobby, door, windows, wavy parapet
    door = dict(kind="recess", u0=LC - 1.3, u1=LC + 1.3, z0=ZG, z1=3.6, depth=0.35, m=M_DOOR_GLASS, uv=(0, 1), mb=glass)
    PC = [LC - 6.7, LC - 4.9, LC - 3.1, LC - 1.3, LC + 1.3, LC + 3.1, LC + 4.9, LC + 6.7]
    PR = [1.35, 2.8, 4.25, 5.7, 7.2]
    panes = []
    for a, b in zip(PC, PC[1:]):
        if abs((a + b) / 2 - LC) < 0.1:
            panes.append(dict(kind="recess", u0=a, u1=b, z0=3.6, z1=7.2, depth=0.14, m=M_LOBBY, uv=(0, 1), mb=glass))
        else:
            for z0, z1 in zip(PR, PR[1:]):
                panes.append(dict(kind="recess", u0=a, u1=b, z0=z0, z1=z1, depth=0.14, m=M_LOBBY, uv=(0, 1), mb=glass))
    bow_w = []
    for f in FL[3:]:
        for uc, w in ((LC - 6.0, 1.1), (LC - 2.3, 2.6), (LC + 2.3, 2.6), (LC + 6.0, 1.1)):
            bow_w.append(win(uc - w / 2, uc + w / 2, *wrow(f)))

    def bow_cell(um, zm):
        if zm < ZG:
            return plinth_blk
        if PC[0] < um < PC[-1] and zm < 7.2:
            if abs(um - LC) < 1.3 and zm < 3.6:
                return door
            if zm < 1.35:
                return plinth_blk
            return find(panes, um, zm)
        return find(bow_w, um, zm)

    us_b = [0.0, LB] + PC + [x for w in bow_w for x in (w["u0"], w["u1"])]
    us_b = subdivide(us_b, 0.8, keep_out=[(door["u0"], door["u1"])] + [(w["u0"], w["u1"]) for w in bow_w])
    zs_b = [0.0, ZG, 1.35, 2.8, 3.6, 4.25, 5.7, 7.2, 7.6, 10.6] + [z for f in FL[3:] for z in wrow(f)] + [ZP]
    for w in facade(mb, bow, us_b, zs_b, bow_cell, M_CREAM, ztop=bow_top, smooth=True):
        if w.get("hood"):
            hood(mb, bow, w)

    # ---- wing fronts (blue glass stadium panels) + wing ground floors
    for sx in (-1, 1):
        a, b = ((-XO, YF), (-XW, YF)) if sx < 0 else ((XW, YF), (XO, YF))
        path, L = line_path(a, b)
        ws = [win(1.75, 3.75, *wrow(FL[0]))]
        if sx > 0:
            ws.append(win(1.75, 3.75, *wrow(FL[1])))
        zs = [0.0, ZG] + [z for f in FL[:2] for z in wrow(f)] + [ZP]
        for w in facade(mb, path, [0.0, L, 1.75, 3.75], zs,
                        lambda um, zm, ws=ws: plinth_blk if zm < ZG else find(ws, um, zm), M_CREAM):
            hood(mb, path, w)
        stadium(mb, sx * (XW + XO) / 2, YF, 7.7, 24.3, 4.6, 0.14, M_GLASS_BLUE, M_FRAME_DK, n_arc=12)

    # ---- sides (+ AC units) and back
    for sx in (-1, 1):
        a, b = ((-XO, YB), (-XO, YF)) if sx < 0 else ((XO, YF), (XO, YB))
        path, L = line_path(a, b)
        ws = []
        for f in FL:
            for k in range(4):
                uc = L * (k + 0.5) / 4
                ws.append(win(uc - 0.9, uc + 0.9, *wrow(f)))
        us = [0.0, L] + [x for w in ws for x in (w["u0"], w["u1"])]
        zs = [0.0, ZG] + [z for f in FL for z in wrow(f)] + [ZP]
        for w in facade(mb, path, us, zs, lambda um, zm, ws=ws: plinth_st if zm < ZG else find(ws, um, zm), M_CREAM):
            hood(mb, path, w)
            if w["z0"] > 3.0 and rng.random() < 0.4:
                (p, n) = path((w["u0"] + w["u1"]) / 2 + rng.choice((-0.35, 0.35)))
                ac_unit(mb, (p[0], p[1], w["z0"] - 0.55), n)
    path, L = line_path((XO, YB), (-XO, YB))
    ws = []
    for f in FL:
        for k in range(6):
            uc = L * (k + 0.5) / 6
            if f == FL[0] and k in (2, 3):
                continue
            ws.append(win(uc - 0.8, uc + 0.8, *wrow(f)))
    sdoor = dict(kind="recess", u0=L / 2 - 1.4, u1=L / 2 + 1.4, z0=ZG, z1=3.0, depth=0.25, m=M_SHUTTER, tile=(1.0, 1.0))
    us = [0.0, L, sdoor["u0"], sdoor["u1"]] + [x for w in ws for x in (w["u0"], w["u1"])]
    zs = [0.0, ZG, 3.0] + [z for f in FL for z in wrow(f)] + [ZP]
    for w in facade(mb, path, us, zs,
                    lambda um, zm: plinth_st if zm < ZG else (sdoor if find([sdoor], um, zm) else find(ws, um, zm)),
                    M_CREAM):
        if w.get("win") and w["z0"] > 3.0 and rng.random() < 0.35:
            (p, n) = path((w["u0"] + w["u1"]) / 2)
            ac_unit(mb, (p[0], p[1], w["z0"] - 0.55), n)

    # ---- parapet coping (continuous loop; wavy over the bow) + roof
    loop = [(-XO, YF)] + [bow(u)[0] for u in us_b] + [(XO, YF), (XO, YB), (-XO, YB)]
    Z = [ZP] + [bow_top(u) for u in us_b] + [ZP] * 3
    inner = cornice(mb, loop, Z, 0.28, 0.55, 0.3, ZR, M_IVORY, M_CREAM)
    mb.face([(x, y, ZR) for x, y in inner], M_ROOF, out=(0, 0, 1))
    # a second slim moulding under the wavy crown, following the bow
    Pm = [bow(u) for u in us_b]
    ribbon(mb, [offset for offset in [(p[0] + n[0] * 0.12, p[1] + n[1] * 0.12) for p, n in Pm]],
           [bow_top(u) - 1.15 for u in us_b], [bow_top(u) - 0.95 for u in us_b], M_IVORY, [n for p, n in Pm])
    hstrip(mb, [p for p, n in Pm], [(p[0] + n[0] * 0.12, p[1] + n[1] * 0.12) for p, n in Pm],
           [bow_top(u) - 0.95 for u in us_b], [bow_top(u) - 0.95 for u in us_b], M_IVORY, up=True)
    hstrip(mb, [p for p, n in Pm], [(p[0] + n[0] * 0.12, p[1] + n[1] * 0.12) for p, n in Pm],
           [bow_top(u) - 1.15 for u in us_b], [bow_top(u) - 1.15 for u in us_b], M_IVORY, up=False)

    # ---- curved sign band over the lobby (HospitalSign) on a bronze frame
    RS = R + 0.35
    THS = 8.0 / RS
    ta, tb = -math.pi / 2 - THS, -math.pi / 2 + THS
    N = 28
    Ps = arc_pts(C, RS, ta, tb, N)
    Pf = arc_pts(C, RS + 0.05, ta, tb, N)
    Pi = arc_pts(C, R - 0.3, ta, tb, N)
    outs = [n for p, n in Ps]
    sp = MB()
    ribbon(sp, [p for p, n in Ps], 7.6, 10.6, PANEL_MATS["wood"], outs, uv=True)
    sag = RS * (1 - math.cos(THS))
    it.panel_obj("HospitalSign", sp, (16.0, 3.0), (0.0, YA - 0.35, 9.1), (0, -1, 0), "sign", color="#b8742e",
                 text="#fff4dc", curved={"radius": round(RS, 3), "sagitta": round(sag, 3), "convex": True,
                                         "note": "panel bends around a vertical axis; u follows the arc"})
    pf, pi_, ps = [p for p, n in Pf], [p for p, n in Pi], [p for p, n in Ps]
    ribbon(mb, pf, 10.6, 10.8, M_BRONZE, outs)
    ribbon(mb, pf, 7.4, 7.6, M_BRONZE, outs)
    hstrip(mb, pi_, pf, 10.8, 10.8, M_BRONZE, up=True)
    hstrip(mb, pi_, pf, 7.4, 7.4, M_BRONZE, up=False)
    hstrip(mb, ps, pf, 10.6, 10.6, M_BRONZE, up=False)
    hstrip(mb, ps, pf, 7.6, 7.6, M_BRONZE, up=True)
    for k, sgn in ((0, -1), (N, 1)):
        (p0, n0), (p1, n1) = Pi[k], Pf[k]
        tang = (-n0[1] * sgn, n0[0] * sgn, 0)
        mb.face([(p0[0], p0[1], 7.4), (p1[0], p1[1], 7.4), (p1[0], p1[1], 10.8), (p0[0], p0[1], 10.8)], M_BRONZE,
                out=tang)
    # wall floodlights above the sign
    for x in (-5.0, 0.0, 5.0):
        th = -math.pi / 2 + math.asin(x / R)
        p = (C[0] + R * math.cos(th), C[1] + R * math.sin(th))
        n = (math.cos(th), math.sin(th))
        q = (p[0] + n[0] * 0.95, p[1] + n[1] * 0.95)
        mb.cyl((p[0], p[1], 11.35), (q[0], q[1], 11.35), 0.035, 6, M_STEEL_DK)
        floodlight(mb, (q[0], q[1], 11.25), (-n[0], -n[1]), 60, (0.4, 0.16, 0.26))

    # ---- parapet floodlights on poles
    for t in (0.1, 0.36, 0.64, 0.9):
        u = LB * t
        (p, n) = bow(u)
        z = bow_top(u)
        mb.cyl((p[0], p[1], z), (p[0], p[1], z + 1.3), 0.04, 6, M_STEEL_DK)
        floodlight(mb, (p[0] + n[0] * 0.15, p[1] + n[1] * 0.15, z + 1.35), n, 32)

    # ---- red-crescent medical light box on the left wing (MedicalCross)
    mx_, mz_ = -(XW + XO) / 2, 5.5
    sign_box(mb, mx_, YF - 0.16, mz_, 1.5, 1.5, 0.16, M_AC, M_SIGN_BOX, 0.05)
    p = MB()
    p.panel((mx_, YF - 0.16, mz_), 1.5, 1.5, "-y", PANEL_MATS["medical"])
    it.panel_obj("MedicalCross", p, (1.5, 1.5), (mx_, YF - 0.16, mz_), (0, -1, 0), "sign", color="#f7f7f4",
                 text="#c8102e")

    # ---- rooftop sign on a steel frame (HospitalSign_Top), stair room, tanks, AC
    tz0, tz1, ty, tw = 28.0, 30.2, 6.2, 10.0
    sign_box(mb, 0.0, ty, (tz0 + tz1) / 2, tw, tz1 - tz0, 0.12, M_SIGN_BOX, M_SIGN_BOX, 0.06)
    for x in (-4.6, -1.55, 1.55, 4.6):
        mb.box((x, ty + 0.25, (ZR + tz1) / 2), (0.14, 0.14, tz1 - ZR), M_STEEL)
        mb.bar((x, ty + 0.25, tz0 - 0.4), (x, ty + 2.9, ZR + 0.05), 0.1, 0.1, M_STEEL)
        mb.box((x, ty + 0.25, ZR + 0.03), (0.4, 0.4, 0.06), M_STEEL_DK)
    for z in (tz0 + 0.25, tz1 - 0.25, tz0 - 1.4):
        mb.box((0.0, ty + 0.17 + (0.08 if z < tz0 else 0.0), z), (tw - 0.2, 0.08, 0.1), M_STEEL)
    p = MB()
    p.panel((0.0, ty, (tz0 + tz1) / 2), tw, tz1 - tz0, "-y", PANEL_MATS["navy"])
    it.panel_obj("HospitalSign_Top", p, (tw, tz1 - tz0), (0.0, ty, (tz0 + tz1) / 2), (0, -1, 0), "sign",
                 color="#14285e", text="#ffffff")
    mb.bmm((-3.0, 15.0, ZR), (3.0, 19.5, ZR + 3.2), M_CREAM, skip=("-z",))
    mb.bmm((-3.15, 14.85, ZR + 3.2), (3.15, 19.65, ZR + 3.35), M_IVORY, skip=())
    mb.panel((1.6, 14.99, ZR + 1.1), 1.0, 2.2, "-y", M_DOOR_METAL)
    mb.bmm((6.0, 18.0, ZR), (12.2, 21.6, ZR + 0.5), M_STEEL_DK, skip=("-z",))
    for k in range(4):
        water_tank(mb, 6.8 + k * 1.5, 19.8, ZR + 0.5, 0.62, 1.4, M_TANK if k % 3 else M_TANK_W)
    for k in range(3):
        x = -10.5 + k * 2.2
        mb.box((x, 21.0, ZR + 0.55), (1.6, 0.9, 1.1), M_AC, fm={"-y": M_AC_FRONT}, uvfit={"-y": (0, 0, 1, 1)})

    # ---- gold-framed double door (in the door recess)
    yd = C[1] - (R - 0.35) * math.cos(1.3 / R) - 0.05
    for x0, x1, z0, z1 in ((-1.3, -1.18, ZG, 3.6), (1.18, 1.3, ZG, 3.6), (-1.3, 1.3, 3.48, 3.6),
                           (-0.07, 0.07, ZG, 3.48), (-1.18, 1.18, 3.0, 3.08), (-1.18, 1.18, 0.95, 1.05),
                           (-1.18, 1.18, ZG, 0.43)):
        mb.bmm((x0, yd - 0.04, z0), (x1, yd + 0.04, z1), M_GOLD)
    for x in (-0.16, 0.16):
        mb.bmm((x - 0.025, yd - 0.12, 1.1), (x + 0.025, yd - 0.04, 2.1), M_GOLD)

    # ---- lobby interior shell (hidden behind the glass; ready for an interior later)
    lob = arc_pts(C, R - 0.5, -math.pi / 2 - (LC - PC[0]) / R, -math.pi / 2 + (LC - PC[0]) / R, 12)
    fl = [p for p, n in lob] + [(6.9, 11.0), (-6.9, 11.0)]
    mb.face([(x, y, ZG + 0.001) for x, y in fl], M_MARBLE, out=(0, 0, 1))
    mb.face([(x, y, 7.15) for x, y in fl], M_CEIL, out=(0, 0, -1))
    mb.face([(-6.9, 11.0, ZG), (6.9, 11.0, ZG), (6.9, 11.0, 7.15), (-6.9, 11.0, 7.15)], M_WOOD, out=(0, -1, 0))
    for sx in (-1, 1):
        y0 = lob[0 if sx < 0 else -1][0][1]
        mb.face([(sx * 6.9, y0, ZG), (sx * 6.9, 11.0, ZG), (sx * 6.9, 11.0, 7.15), (sx * 6.9, y0, 7.15)], M_CREAM,
                out=(-sx, 0, 0))
    mb.bmm((-2.0, 9.4, ZG), (2.0, 10.2, ZG + 1.1), M_WOOD, skip=("-z",))
    for x in (-3.5, 0.0, 3.5):
        mb.panel((x, 7.8, 7.14), 1.2, 1.2, "-z", M_CEIL_LIGHT)
    it.hook("Interior_Lobby", (0.0, 7.5, ZG), "lobby floor centre (double-height lobby z 0.35..7.15, back wall at "
                                              "Unity z -11)")

    # ---- forecourt: red granite, entrance steps, black iron railing, stone gate posts with lanterns
    mb.bmm((-XO, 0.0, -0.05), (XO, YF + 0.3, 0.06), M_GRANITE_RED, skip=("-z", "+y"))
    mb.bmm((-2.4, YA - 1.0, 0.0), (2.4, YA + 0.2, 0.35), M_GRANITE_RED, skip=("-z",))
    mb.bmm((-2.4, YA - 1.45, 0.0), (2.4, YA - 1.0, 0.2), M_GRANITE_RED, skip=("-z",))
    FY = 0.5

    def rail_run(p0, p1):
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ax = abs(p1[0] - p0[0]) > abs(p1[1] - p0[1])
        lo = (min(p0[0], p1[0]) - (0 if ax else 0.15), min(p0[1], p1[1]) - (0.15 if ax else 0), 0.0)
        hi = (max(p0[0], p1[0]) + (0 if ax else 0.15), max(p0[1], p1[1]) + (0.15 if ax else 0), 0.6)
        mb.bmm(lo, hi, M_GRANITE_BLK, skip=("-z",))
        mb.bmm((lo[0] - 0.03, lo[1] - 0.03, 0.6), (hi[0] + 0.03, hi[1] + 0.03, 0.66), M_SANDSTONE, skip=("-z",))
        card(mb, p0, p1, 0.66, 2.45, M_RAIL_BLK, 1.2)
        n = max(1, int(round(L / 2.4)))
        for k in range(1, n):
            t = k / n
            x, y = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
            mb.box((x, y, 1.6), (0.08, 0.08, 1.9), M_IRON)
            mb.sphere((x, y, 2.6), 0.06, M_GOLD, 6, 4)

    rail_run((-XO + 0.4, FY), (-4.2, FY))
    rail_run((4.2, FY), (XO - 0.4, FY))
    for sx in (-1, 1):
        rail_run((sx * (XO - 0.15), FY + 0.4), (sx * (XO - 0.15), YF - 0.1))
    for sx in (-1, 1):
        x = sx * 3.8
        mb.bmm((x - 0.4, FY - 0.4, 0.0), (x + 0.4, FY + 0.4, 3.0), M_SANDSTONE, skip=("-z",))
        mb.bmm((x - 0.5, FY - 0.5, 0.0), (x + 0.5, FY + 0.5, 0.45), M_SANDSTONE, skip=("-z",))
        mb.bmm((x - 0.5, FY - 0.5, 3.0), (x + 0.5, FY + 0.5, 3.2), M_SANDSTONE)
        mb.box((x, FY, 3.25), (0.36, 0.36, 0.1), M_IRON)
        mb.box((x, FY, 3.55), (0.3, 0.3, 0.5), M_LANTERN)
        mb.box((x, FY, 3.85), (0.42, 0.42, 0.1), M_IRON)
        mb.sphere((x, FY, 3.95), 0.06, M_IRON, 6, 4)
        x = sx * (XO - 0.15)
        mb.bmm((x - 0.3, FY - 0.3, 0.0), (x + 0.3, FY + 0.3, 2.7), M_SANDSTONE, skip=("-z",))
        mb.bmm((x - 0.38, FY - 0.38, 2.7), (x + 0.38, FY + 0.38, 2.85), M_SANDSTONE)
        mb.sphere((x, FY, 3.05), 0.2, M_LANTERN, 8, 5)
    for sx in (-1, 1):                                   # gate leaves, open inwards
        h0 = (sx * 3.4, FY)
        a = math.radians(78)
        d = (-sx * math.cos(a), math.sin(a))
        h1 = (h0[0] + d[0] * 3.3, h0[1] + d[1] * 3.3)
        card(mb, h0, h1, 0.12, 2.5, M_RAIL_BLK, 1.2)
        for z in (0.12, 2.38):
            mb.bar((h0[0], h0[1], z), (h1[0], h1[1], z), 0.05, 0.06, M_IRON, side=(0, 0, 1))
        mb.box((h1[0], h1[1], 1.31), (0.06, 0.06, 2.38), M_IRON)
    it.sub_obj("LobbyGlass", glass, "glass", "curved lobby curtain wall + door glazing (opaque dark glass); swap its "
                                             "material to a transparent one to show the lobby interior")
    it.notes = ("Private hospital, 26 x 18 m, 7 storeys (25.3 m parapet, wavy crown to 26.8 m, rooftop sign to 30.2 m). "
                "Origin = centre of the front railing line; the forecourt runs to the building front at Unity "
                "z -5.6 (bow apex z -4.0). Curved convex centre facade (as in the reference photos), deep-blue "
                "glass wings, 2-storey lobby, black railing + gate (leaves open).")
    return it.done()


# ================================================================== 2. School_Block
def build_school_block():
    it = Item("School_Block", 12000, "building")
    mb = it.body
    rng = random.Random(91)
    X0, X1, D = -35.0, 35.0, 14.0
    ZG, FH, ZR, ZP = 0.9, 3.5, 11.4, 12.2
    FL = [ZG, ZG + FH, ZG + 2 * FH]
    NB = 17
    BW = (X1 - X0) / NB
    wrow = lambda f: (f + 1.0, f + 2.6)
    plinth = dict(kind="flat", m=M_PLINTH)

    def wspec(u0, u1, z0, z1, var):
        return dict(kind="recess", u0=u0, u1=u1, z0=z0, z1=z1, depth=0.2, m=M_WIN, uv=(var * 0.25, var * 0.25 + 0.25),
                    win=True)

    for front in (True, False):
        a, b = ((X0, 0.0), (X1, 0.0)) if front else ((X1, D), (X0, D))
        path, L = line_path(a, b)
        ws = []
        for fi, f in enumerate(FL):
            for k in range(NB):
                if fi == 0 and k == NB // 2:
                    continue
                uc = BW * (k + 0.5)
                var = 3 if fi == 0 else rng.choice((0, 0, 1, 2))
                ws.append(wspec(uc - 1.3, uc + 1.3, *wrow(f), var))
        us = [0.0, L] + [x for w in ws for x in (w["u0"], w["u1"])]
        zs = [0.0, ZG] + [z for f in FL for z in wrow(f)] + [ZP]
        facade(mb, path, us, zs, lambda um, zm, ws=ws: plinth if zm < ZG else find(ws, um, zm), M_BEIGE)
        y, s = (0.0, -1) if front else (D, 1)
        sk = ("+y",) if front else ("-y",)
        for k in range(NB + 1):
            x = X0 + BW * k
            mb.bmm((x - 0.24, y + s * 0.14, ZG), (x + 0.24, y, ZP - 0.45), M_BEIGE_LT, skip=sk)
        for z in (FL[1], FL[2]):
            mb.bmm((X0 - 0.24, y + s * 0.2, z - 0.32), (X1 + 0.24, y, z), M_BEIGE_LT, skip=sk)
        mb.bmm((X0 - 0.24, y + s * 0.2, ZG - 0.12), (X1 + 0.24, y, ZG), M_BEIGE_LT, skip=sk)
    # end walls
    path, L = line_path((X0, D), (X0, 0.0))
    facade(mb, path, [0.0, L], [0.0, ZG, ZP], lambda um, zm: plinth if zm < ZG else None, M_BEIGE)
    path, L = line_path((X1, 0.0), (X1, D))
    ws = [wspec(uc - 1.0, uc + 1.0, *wrow(f), rng.choice((0, 1, 2)) if fi else 3)
          for fi, f in enumerate(FL) for uc in (3.6, D - 3.6)]
    facade(mb, path, [0.0, L] + [x for w in ws for x in (w["u0"], w["u1"])],
           [0.0, ZG] + [z for f in FL for z in wrow(f)] + [ZP],
           lambda um, zm: plinth if zm < ZG else find(ws, um, zm), M_BEIGE)
    for sx, x in ((-1, X0), (1, X1)):
        for z in (FL[1], FL[2]):
            if sx > 0:
                mb.bmm((x, -0.24, z - 0.32), (x + 0.2, D + 0.24, z), M_BEIGE_LT, skip=("-x",))
            else:
                for y0, y1 in ((-0.24, D / 2 - 3.0), (D / 2 + 3.0, D + 0.24)):
                    mb.bmm((x - 0.2, y0, z - 0.32), (x, y1, z), M_BEIGE_LT, skip=("+x",))
    # coping + roof
    loop = [(X0, 0.0), (X1, 0.0), (X1, D), (X0, D)]
    inner = cornice(mb, loop, [ZP] * 4, 0.22, 0.45, 0.25, ZR, M_BEIGE_LT, M_BEIGE)
    mb.face([(x, y, ZR) for x, y in inner], M_ROOF, out=(0, 0, 1))

    # ---- cylindrical stair tower at the -X end with curved ribbon openings
    TC, TRr, ZT = (X0, D / 2), 3.3, 13.8
    tpath, TL = arc_path(TC, TRr, math.pi / 2, 3 * math.pi / 2)
    ua, ub = TRr * math.radians(30), TRr * math.radians(150)
    uc0, uc1 = TRr * math.radians(52), TRr * math.radians(128)
    opens = [dict(kind="recess", u0=ua, u1=ub, z0=z0, z1=z1, depth=0.45, m=M_STAIR_OPEN, uv=(0, 1))
             for z0, z1 in ((2.6, 3.7), (6.1, 7.2), (9.6, 10.7))]
    opens.append(dict(kind="recess", u0=uc0, u1=uc1, z0=12.5, z1=13.1, depth=0.3, m=M_STAIR_OPEN, uv=(0, 1)))
    us = subdivide([0.0, TL, ua, ub, uc0, uc1], TRr * math.radians(14))
    zs = [0.0, ZG, 2.6, 3.7, 6.1, 7.2, 9.6, 10.7, 12.5, 13.1, ZT - 0.3]
    facade(mb, tpath, us, zs, lambda um, zm: plinth if zm < ZG else find(opens, um, zm), M_BEIGE, smooth=True)
    rim = arc_pts(TC, TRr + 0.3, math.pi / 2, 3 * math.pi / 2, 16)
    rp = [p for p, n in rim]
    ribbon(mb, rp, ZT - 0.3, ZT, M_BEIGE_LT, [n for p, n in rim])
    mb.face([(x, y, ZT) for x, y in rp], M_BEIGE_LT, out=(0, 0, 1))
    ring_in = [p for p, n in arc_pts(TC, TRr, math.pi / 2, 3 * math.pi / 2, 16)]
    hstrip(mb, ring_in, rp, ZT - 0.3, ZT - 0.3, M_BEIGE_LT, up=False)
    mb.face([(X0, D / 2 - TRr - 0.3, ZT - 0.3), (X0, D / 2 + TRr + 0.3, ZT - 0.3), (X0, D / 2 + TRr + 0.3, ZT),
             (X0, D / 2 - TRr - 0.3, ZT)], M_BEIGE_LT, out=(1, 0, 0))
    mb.face([(X0, D / 2 - TRr, ZP), (X0, D / 2 + TRr, ZP), (X0, D / 2 + TRr, ZT - 0.3), (X0, D / 2 - TRr, ZT - 0.3)],
            M_BEIGE, out=(1, 0, 0))

    # ---- pedimented entrance porch with steps (centre bay)
    mb.bmm((-3.3, -3.3, 0.0), (3.3, 0.0, ZG), M_STEP, skip=("-z", "+y"))
    for s in (-1, 1):
        bot = [(s * 1.5, -3.2, ZG), (s * 3.2, -3.2, ZG), (s * 3.2, 0.0, ZG), (s * 1.5, 0.0, ZG)]
        top = [(s * 1.5, -3.2, 4.0), (s * 2.8, -3.2, 4.0), (s * 2.8, 0.0, 4.0), (s * 1.5, 0.0, 4.0)]
        hexa(mb, bot, top, M_BEIGE_LT)
    mb.bmm((-1.5, -3.2, 3.4), (1.5, 0.0, 4.0), M_BEIGE_LT, skip=("+y",))
    mb.bmm((-3.05, -3.5, 4.0), (3.05, 0.0, 4.4), M_BEIGE_LT, skip=("+y",))
    pf = [(-3.05, -3.5, 4.4), (3.05, -3.5, 4.4), (0.0, -3.5, 5.15)]
    pb = [(-3.05, -2.8, 4.4), (3.05, -2.8, 4.4), (0.0, -2.8, 5.15)]
    mb.face(pf, M_BEIGE_LT, out=(0, -1, 0))
    mb.face(pb, M_BEIGE_LT, out=(0, 1, 0))
    mb.face([pf[0], pf[2], pb[2], pb[0]], M_BEIGE_LT, out=(-1, 0, 2))
    mb.face([pf[1], pb[1], pb[2], pf[2]], M_BEIGE_LT, out=(1, 0, 2))
    mb.bmm((-3.2, -3.62, 4.33), (3.2, -3.5, 4.45), M_WHITE)
    mb.panel((0.0, -0.03, (ZG + 3.4) / 2), 2.6, 3.4 - ZG, "-y", M_DOOR_SCHOOL)
    sign_box(mb, 0.0, -3.28, 3.7, 2.6, 0.42, 0.08, M_SIGN_BOX, M_BRONZE, 0.03)
    p = MB()
    p.panel((0.0, -3.28, 3.7), 2.6, 0.42, "-y", PANEL_MATS["green"])
    it.panel_obj("SchoolSign_Entrance", p, (2.6, 0.42), (0.0, -3.28, 3.7), (0, -1, 0), "sign", color="#1d4b32",
                 text="#e9d9a6")
    yb = -3.3
    for k in range(4):
        top = 0.72 - 0.18 * k
        y0 = -3.3 - 0.34 * (k + 1)
        mb.bmm((-1.9, y0, 0.0), (1.9, yb, top), M_STEP, skip=("-z", "+y"))
        yb = y0
    for sx in (-1, 1):
        x = sx * 1.8
        mb.cyl((x, -4.62, 0.0), (x, -4.62, 0.95), 0.03, 6, M_RAIL_DK)
        mb.cyl((x, -3.35, 0.9), (x, -3.35, 1.85), 0.03, 6, M_RAIL_DK)
        mb.cyl((x, -4.7, 0.95), (x, -3.3, 1.85), 0.035, 6, M_RAIL_DK)
        mb.bmm((sx * 3.3 - 0.6, -3.9, 0.0), (sx * 3.3 + 0.6, -3.3, 0.45), M_PLINTH, skip=("-z",))
        mb.sphere((sx * 3.3, -3.6, 0.75), 0.45, M_FICUS, 8, 5, sz=0.7)
    # back door + canopy
    mb.panel((0.0, D + 0.03, (ZG + 3.4) / 2), 2.6, 3.4 - ZG, "+y", M_DOOR_SCHOOL)
    mb.bmm((-2.2, D, 3.6), (2.2, D + 1.4, 3.8), M_BEIGE_LT)
    mb.bmm((-1.8, D, 0.0), (1.8, D + 1.6, ZG), M_STEP, skip=("-z", "-y"))

    # ---- steel rooftop sign frame (SchoolSign) + floodlights, water tanks
    sz0, sz1, sy, sw = 13.1, 16.1, 1.0, 14.0
    sign_box(mb, 0.0, sy, (sz0 + sz1) / 2, sw, sz1 - sz0, 0.1, M_GALV, M_STEEL, 0.08)
    p = MB()
    p.panel((0.0, sy, (sz0 + sz1) / 2), sw, sz1 - sz0, "-y", PANEL_MATS["white"])
    it.panel_obj("SchoolSign", p, (sw, sz1 - sz0), (0.0, sy, (sz0 + sz1) / 2), (0, -1, 0), "sign", color="#f3f3ef",
                 text="#1f7a3e")
    for x in (-6.8, -3.4, 0.0, 3.4, 6.8):
        mb.box((x, sy + 0.26, (ZR + sz1) / 2), (0.16, 0.16, sz1 - ZR), M_STEEL)
        mb.bar((x, sy + 0.26, sz0 + 0.2), (x, sy + 3.3, ZR + 0.05), 0.12, 0.12, M_STEEL)
        mb.box((x, sy + 0.26, ZR + 0.03), (0.4, 0.4, 0.06), M_STEEL_DK)
    for z in (sz0 + 0.3, sz1 - 0.3, ZR + 0.9):
        mb.box((0.0, sy + 0.18 + (0.08 if z < sz0 else 0.0), z), (sw, 0.08, 0.1), M_STEEL)
    mb.bar((-6.8, sy + 0.26, ZR + 0.9), (6.8, sy + 0.26, sz0 + 0.2), 0.08, 0.08, M_STEEL, side=(0, 1, 0))
    for x in (-4.5, 0.0, 4.5):
        mb.cyl((x, sy + 0.06, sz1 + 0.08), (x, sy - 0.9, sz1 + 0.45), 0.035, 6, M_STEEL_DK)
        floodlight(mb, (x, sy - 0.95, sz1 + 0.42), (0, 1), 55, (0.4, 0.16, 0.26))
    mb.bmm((19.0, 9.0, ZR), (29.0, 11.4, ZR + 0.6), M_STEEL_DK, skip=("-z",))
    for k, x in enumerate((20.2, 22.6, 25.0, 27.4)):
        water_tank(mb, x, 10.2, ZR + 0.6, 0.75, 1.6, M_TANK_W if k % 2 == 0 else M_TANK)
    mb.bmm((-30.0, 8.0, ZR), (-27.5, 10.5, ZR + 2.4), M_BEIGE, skip=("-z",))
    for k in range(3):
        mb.box((12.0 + k * 1.4, 12.6, ZR + 0.5), (1.0, 0.8, 1.0), M_AC, fm={"+y": M_AC_FRONT},
               uvfit={"+y": (0, 0, 1, 1)})
    it.notes = ("Language-school wing 70 x 14 m, 3 storeys (raised ground floor 0.9 m, parapet 12.2 m, rooftop sign "
                "to 16.1 m). Origin = centre of the front facade line at ground; the porch + steps project to Unity "
                "z +4.7 and the stair tower to Unity x +38.3. Place it in School_Grounds' blockSlot.")
    return it.done()


# ================================================================== 3. School_Grounds
def ficus(mb, x, y, rng, zc=3.2, rx=1.45, rz=1.15):
    mb.cyl((x, y, 0.0), (x, y, zc - 0.6), 0.1, 6, M_BARK, r1=0.07)
    st = mb.mark()
    mb.sphere((0, 0, 0), 1.0, M_FICUS, 10, 6)
    ph = rng.uniform(0, TAU)
    for v in mb.bm.verts:
        if v not in st:
            d = v.co.copy()
            ang = math.atan2(d.y, d.x)
            k = 1.0 + 0.07 * math.sin(3 * ang + ph) * (1 - abs(d.z)) + rng.uniform(-0.04, 0.04)
            v.co = Vector((x + d.x * rx * k, y + d.y * rx * k, zc + d.z * rz * k))


def card_tree(mb, x, y, rng, m, h=8.5, w=6.5):
    zt = h * 0.42
    mb.cyl((x, y, 0.0), (x, y, zt), 0.2, 6, M_BARK, r1=0.12, caps=False)
    for a in (rng.uniform(0, TAU), rng.uniform(0, TAU)):
        mb.cyl((x, y, zt - 0.4), (x + 1.2 * math.cos(a), y + 1.2 * math.sin(a), zt + 1.4), 0.09, 5, M_BARK, r1=0.05)
    ph = rng.uniform(0, math.pi)
    for k in range(4):
        a = ph + k * math.pi / 4
        dx, dy = math.cos(a) * w / 2, math.sin(a) * w / 2
        s = rng.uniform(0.9, 1.05)
        card(mb, (x - dx * s, y - dy * s), (x + dx * s, y + dy * s), zt - 0.9, h * s, m, tile_w=w * s)
    zc = zt + (h - zt) * 0.62
    r = w * 0.48
    ca, sa = math.cos(ph), math.sin(ph)
    corners = [(-r, -r), (r, -r), (r, r), (-r, r)]
    mb.face([(x + u * ca - v * sa, y + u * sa + v * ca, zc + 0.25 * (u / r)) for u, v in corners], M_TREE_TOP,
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)])


def bench(mb, x, y, a):
    R = Rz(a)
    for s in (-0.7, 0.7):
        o = R @ Vector((s, 0, 0, 0))
        mb.box((x + o.x, y + o.y, 0.22), (0.14, 0.42, 0.44), M_CONC, rot=R)
    mb.box((x, y, 0.48), (1.9, 0.46, 0.08), M_CONC, rot=R)


def build_school_grounds():
    it = Item("School_Grounds", 15000, "grounds")
    mb = it.body
    rng = random.Random(55)
    GX, GY, WT, WH = 45.0, 60.0, 0.3, 2.2
    GATE = 3.5
    mb.face([(-GX, 0.0, 0.02), (GX, 0.0, 0.02), (GX, GY, 0.02), (-GX, GY, 0.02)], M_BRICK, out=(0, 0, 1))

    # ---- boundary wall: pillars, coping, green railing on top, gate
    def wall_run(p0, p1, first=True, last=True):
        """axis-aligned wall run along its centre line p0 -> p1 (first / last = build the end pillars)"""
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ax = abs(p1[0] - p0[0]) > abs(p1[1] - p0[1])
        h = WT / 2
        lo = (min(p0[0], p1[0]) - (0 if ax else h), min(p0[1], p1[1]) - (h if ax else 0), 0.0)
        hi = (max(p0[0], p1[0]) + (0 if ax else h), max(p0[1], p1[1]) + (h if ax else 0), WH)
        mb.bmm(lo, hi, M_WALL, skip=("-z",))
        mb.bmm((lo[0] - 0.05, lo[1] - 0.05, WH), (hi[0] + 0.05, hi[1] + 0.05, WH + 0.08), M_BEIGE_LT, skip=("-z",))
        card(mb, p0, p1, WH + 0.08, WH + 1.45, M_RAIL_GRN, 1.2)
        n = max(1, int(round(L / 3.6)))
        for k in range(n + 1):
            if (k == 0 and not first) or (k == n and not last):
                continue
            t = k / n
            x, y = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
            mb.bmm((x - 0.25, y - 0.25, 0.0), (x + 0.25, y + 0.25, WH + 0.4), M_WALL, skip=("-z",))
            mb.bmm((x - 0.31, y - 0.31, WH + 0.4), (x + 0.31, y + 0.31, WH + 0.5), M_BEIGE_LT)
            mb.box((x, y, WH + 1.0), (0.08, 0.08, 1.0), M_GREEN_STEEL)
        for z, hh in ((WH + 1.46, 0.08), (WH + 0.15, 0.06)):
            mb.box(((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2, z),
                   (abs(p1[0] - p0[0]) + 0.08 if ax else 0.07, 0.07 if ax else abs(p1[1] - p0[1]) + 0.08, hh),
                   M_GREEN_STEEL)

    c = WT / 2
    wall_run((-GX + c, c), (-GATE - 0.45, c))
    wall_run((GATE + 0.45, c), (GX - c, c))
    wall_run((GX - c, c), (GX - c, GY - c), first=False)
    wall_run((GX - c, GY - c), (-GX + c, GY - c), first=False)
    wall_run((-GX + c, GY - c), (-GX + c, c), first=False, last=False)
    for sx in (-1, 1):
        x = sx * (GATE + 0.45)
        mb.bmm((x - 0.45, c - 0.45, 0.0), (x + 0.45, c + 0.45, 3.4), M_BEIGE_LT, skip=("-z",))
        mb.bmm((x - 0.55, c - 0.55, 3.4), (x + 0.55, c + 0.55, 3.55), M_WALL)
        mb.sphere((x, c, 3.85), 0.26, M_LANTERN, 8, 5)
        mb.cyl((x, c, 3.55), (x, c, 3.62), 0.12, 8, M_STEEL_DK)
        h0 = (sx * GATE, c)
        a = math.radians(80)
        d = (-sx * math.cos(a), math.sin(a))
        h1 = (h0[0] + d[0] * (GATE - 0.1), h0[1] + d[1] * (GATE - 0.1))
        card(mb, h0, h1, 0.1, 2.6, M_RAIL_GRN, 1.2)
        for z in (0.1, 2.55, 1.3):
            mb.bar((h0[0], h0[1], z), (h1[0], h1[1], z), 0.06, 0.06, M_GREEN_STEEL, side=(0, 0, 1))
        mb.box((h1[0], h1[1], 1.33), (0.07, 0.07, 2.5), M_GREEN_STEEL)
        mb.box((h0[0], h0[1], 1.33), (0.08, 0.08, 2.6), M_GREEN_STEEL)

    # ---- clipped ficus row inside the street wall (+ part of the side walls)
    x = -GX + 2.2
    while x < GX - 1.5:
        if abs(x) > GATE + 2.4:
            ficus(mb, x, 1.95, rng, zc=rng.uniform(3.05, 3.4), rx=rng.uniform(1.35, 1.5))
        x += 3.05
    for sx in (-1, 1):
        y = 4.8
        while y < 25.0:
            ficus(mb, sx * (GX - 1.55), y, rng, zc=rng.uniform(3.0, 3.3))
            y += 3.2

    # ---- block slot (School_Block goes here; nothing built)
    BLOCK_ORIGIN = (0.0, 11.0)
    # ---- 5-a-side pitch: turf, kerb, blue steel fence with chain-link, goals
    PX0, PX1, PY0, PY1 = 0.0, 42.0, 31.0, 53.0
    mb.face([(PX0, PY0, 0.06), (PX1, PY0, 0.06), (PX1, PY1, 0.06), (PX0, PY1, 0.06)], M_TURF, out=(0, 0, 1),
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    for lo, hi in (((PX0 - 0.2, PY0 - 0.2), (PX1 + 0.2, PY0)), ((PX0 - 0.2, PY1), (PX1 + 0.2, PY1 + 0.2)),
                   ((PX0 - 0.2, PY0), (PX0, PY1)), ((PX1, PY0), (PX1 + 0.2, PY1))):
        mb.bmm((lo[0], lo[1], 0.0), (hi[0], hi[1], 0.3), M_CONC, skip=("-z",))
    FZ = 4.0
    fpath = [(PX0 - 0.1, PY0 - 0.1), (PX1 + 0.1, PY0 - 0.1), (PX1 + 0.1, PY1 + 0.1), (PX0 - 0.1, PY1 + 0.1)]
    gap = (19.6, 21.2)
    for k in range(4):
        p0, p1 = fpath[k], fpath[(k + 1) % 4]
        segs = [(p0, p1)]
        if k == 0:
            segs = [(p0, (PX0 - 0.1 + gap[0], p0[1])), ((PX0 - 0.1 + gap[1], p0[1]), p1)]
        for a, b in segs:
            card(mb, a, b, 0.3, FZ, M_CHAIN, 0.5, 0.5)
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            n = max(1, int(round(L / 3.0)))
            for j in range(n + 1):
                t = j / n
                x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                mb.cyl((x, y, 0.3), (x, y, FZ + 0.05), 0.05, 6, M_BLUE_STEEL, caps=False)
            for z in (FZ, 1.4):
                mb.bar((a[0], a[1], z), (b[0], b[1], z), 0.05, 0.05, M_BLUE_STEEL, side=(0, 0, 1))
    for gx, d in ((PX0 + 1.0, -1), (PX1 - 1.0, 1)):
        yc = (PY0 + PY1) / 2
        for y in (yc - 1.5, yc + 1.5):
            mb.cyl((gx, y, 0.06), (gx, y, 2.06), 0.05, 6, M_WHITE)
            mb.cyl((gx + d * 0.9, y, 0.06), (gx + d * 0.9, y, 1.2), 0.025, 5, M_WHITE)
        mb.cyl((gx, yc - 1.55, 2.06), (gx, yc + 1.55, 2.06), 0.05, 6, M_WHITE)
        bx = gx + d * 0.9
        mb.face([(bx, yc - 1.5, 0.06), (bx, yc + 1.5, 0.06), (gx, yc + 1.5, 2.06), (gx, yc - 1.5, 2.06)], M_NET,
                uv=[(0, 0), (6, 0), (6, 4.5), (0, 4.5)])
        for y in (yc - 1.5, yc + 1.5):
            mb.face([(gx, y, 0.06), (bx, y, 0.06), (gx, y, 2.06)], M_NET, uv=[(0, 0), (1.8, 0), (0, 4)])

    # ---- hard court (blue / green) with two basketball hoops
    CX0, CX1, CY0, CY1 = -41.0, -11.0, 34.0, 51.0
    mb.face([(CX0, CY0, 0.06), (CX1, CY0, 0.06), (CX1, CY1, 0.06), (CX0, CY1, 0.06)], M_COURT, out=(0, 0, 1),
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    yc = (CY0 + CY1) / 2
    for bx, d in ((CX0 + 1.0, 1), (CX1 - 1.0, -1)):
        px, board = bx - d * 0.55, bx + d * 1.2
        mb.cyl((px, yc, 0.0), (px, yc, 3.45), 0.09, 8, M_BLUE_STEEL)
        mb.bar((px, yc, 3.35), (board - d * 0.05, yc, 3.35), 0.12, 0.1, M_BLUE_STEEL, side=(0, 1, 0))
        mb.bar((px, yc, 2.6), (board - d * 0.05, yc, 3.3), 0.08, 0.08, M_BLUE_STEEL, side=(0, 1, 0))
        mb.box((board, yc, 3.42), (0.05, 1.8, 1.05), M_WHITE)
        mb.box((board + d * 0.03, yc, 3.27), (0.02, 0.6, 0.45), M_ORANGE)
        mb.box((board + d * 0.035, yc, 3.27), (0.02, 0.5, 0.35), M_WHITE)
        rc = (board + d * 0.38, yc, 3.05)
        mb.torus(rc, 0.23, 0.012, M_ORANGE, 12, 4)
        mb.lathe([(0.15, 2.62), (0.23, 3.05)], 12, M_NET, smooth=False, mtx=TR(rc[0], rc[1], 0))
        mb.bar((board, yc, 3.05), (rc[0] - d * 0.23, yc, 3.05), 0.06, 0.03, M_ORANGE, side=(0, 1, 0))

    # ---- courtyard trees (alpha cards), benches, flag pole
    for x, y, m in ((-5.5, 33.0, M_TREE), (-5.0, 44.0, M_TREE2), (-5.5, 55.0, M_TREE), (-42.0, 56.5, M_TREE2),
                    (41.5, 56.0, M_TREE), (-26.0, 30.5, M_TREE2), (26.0, 30.5, M_TREE), (-42.0, 30.0, M_TREE)):
        card_tree(mb, x, y, rng, m, h=rng.uniform(8.5, 10.5), w=rng.uniform(6.5, 8.0))
        mb.bmm((x - 0.6, y - 0.6, 0.0), (x + 0.6, y + 0.6, 0.15), M_CONC, skip=("-z",))
        mb.face([(x - 0.5, y - 0.5, 0.151), (x + 0.5, y - 0.5, 0.151), (x + 0.5, y + 0.5, 0.151),
                 (x - 0.5, y + 0.5, 0.151)], M_SOIL, out=(0, 0, 1))
    for x, y, a in ((-7.6, 33.0, math.pi / 2), (-7.2, 44.0, math.pi / 2), (-23.5, 30.5, 0.0), (23.5, 30.5, 0.0),
                    (-42.6, 33.0, math.pi / 2)):
        bench(mb, x, y, a)
    fx_, fy_ = 0.0, 29.2
    mb.bmm((fx_ - 1.0, fy_ - 1.0, 0.0), (fx_ + 1.0, fy_ + 1.0, 0.18), M_STEP, skip=("-z",))
    mb.bmm((fx_ - 0.6, fy_ - 0.6, 0.18), (fx_ + 0.6, fy_ + 0.6, 0.45), M_STEP, skip=("-z",))
    mb.cyl((fx_, fy_, 0.45), (fx_, fy_, 9.5), 0.07, 8, M_STEEL_W, r1=0.045)
    mb.sphere((fx_, fy_, 9.58), 0.1, M_GOLD, 8, 5)
    mb.face([(fx_ + 0.05, fy_, 8.1), (fx_ + 1.85, fy_, 8.1), (fx_ + 1.85, fy_, 9.3), (fx_ + 0.05, fy_, 9.3)], M_FLAG,
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)])

    it.block_origin = BLOCK_ORIGIN
    it.notes = ("Walled school grounds 90 x 60 m, no buildings. Origin = centre of the street wall's outer face; "
                "grounds extend to Unity z -60. Gate (7 m, leaves open) at x 0; ficus row inside the street wall; "
                "5-a-side pitch (40 x 20 lines) at Unity x -42..0, z -53..-31; hard court at x 11..41, z -51..-34.")
    return it.done()


# ================================================================== 4. Hypermarket_Mall
def build_mall():
    it = Item("Hypermarket_Mall", 12000, "building")
    mb = it.body
    rng = random.Random(33)
    X0, X1, YF, YB = -30.0, 30.0, 5.0, 45.0
    ZG, ZR, ZP = 0.6, 21.2, 22.0
    GX0, GX1, GZ1 = -21.0, 5.0, 17.6                 # curtain wall extents
    EX0, EX1, EZ1 = -14.0, -2.0, 5.2                 # recessed entrance
    SX0, SX1, SZ1 = 8.5, 29.0, 6.8                   # right shopfront glazing
    path, L = line_path((X0, YF), (X1, YF))
    ux = lambda x: x - X0
    curtain = dict(kind="recess", u0=ux(GX0), u1=ux(GX1), z0=ZG, z1=GZ1, depth=0.9, m=M_GLASS_MALL, tile=(4.8, 4.8))
    entr = dict(kind="recess", u0=ux(EX0), u1=ux(EX1), z0=ZG, z1=EZ1, depth=3.2, m=M_LOBBY, tile=(2.0, 4.6),
                rm=M_STEP)
    shop = dict(kind="recess", u0=ux(SX0), u1=ux(SX1), z0=ZG, z1=SZ1, depth=0.45, m=M_LOBBY, tile=(2.5, 3.1))

    def cell(um, zm):
        if zm < ZG:
            return dict(kind="flat", m=M_GRANITE_BLK)
        for s in (entr, curtain, shop):
            if s["u0"] < um < s["u1"] and s["z0"] < zm < s["z1"]:
                return s
        return None

    us = [0.0, L] + [s[k] for s in (curtain, entr, shop) for k in ("u0", "u1")]
    zs = [0.0, ZG, EZ1, SZ1, GZ1, ZP]
    facade(mb, path, us, zs, cell, M_CLAD)
    # sides + back
    for a, b in (((X1, YF), (X1, YB)), ((X0, YB), (X0, YF))):
        p_, Ls = line_path(a, b)
        doors = [dict(kind="recess", u0=u - 0.9, u1=u + 0.9, z0=ZG, z1=ZG + 2.4, depth=0.2, m=M_DOOR_METAL,
                      uv=(0, 1)) for u in (12.0, 30.0)]
        facade(mb, p_, [0.0, Ls] + [d[k] for d in doors for k in ("u0", "u1")], [0.0, ZG, ZG + 2.4, ZP],
               lambda um, zm, doors=doors: dict(kind="flat", m=M_GRANITE_BLK) if zm < ZG else find(doors, um, zm),
               M_CLAD)
    p_, Ls = line_path((X1, YB), (X0, YB))
    docks = [dict(kind="recess", u0=u - 1.75, u1=u + 1.75, z0=0.0, z1=4.2, depth=0.3, m=M_SHUTTER, tile=(1.0, 1.0))
             for u in (14.0, 22.0, 30.0, 38.0)]
    facade(mb, p_, [0.0, Ls] + [d[k] for d in docks for k in ("u0", "u1")], [0.0, ZG, 4.2, ZP],
           lambda um, zm: find(docks, um, zm) or (dict(kind="flat", m=M_GRANITE_BLK) if zm < ZG else None), M_CLAD)
    for u in (14.0, 22.0, 30.0, 38.0):
        x = X1 - u
        mb.bmm((x - 2.2, YB, 4.5), (x + 2.2, YB + 1.6, 4.7), M_STEEL_DK)
        mb.bmm((x - 2.0, YB, 0.0), (x + 2.0, YB + 2.2, 1.2), M_CONC, skip=("-z", "-y"))
    # coping + roof
    loop = [(X0, YF), (X1, YF), (X1, YB), (X0, YB)]
    inner = cornice(mb, loop, [ZP] * 4, 0.3, 0.6, 0.3, ZR, M_CLAD_PLAIN, M_CLAD)
    mb.face([(x, y, ZR) for x, y in inner], M_ROOF, out=(0, 0, 1))
    # deep yellow frame around the curtain wall (projecting jambs + head) and a slab over the glass
    for x0, x1 in ((GX0 - 1.2, GX0), (GX1, GX1 + 1.2)):
        mb.bmm((x0, YF - 0.6, ZG), (x1, YF, GZ1 + 0.6), M_CLAD_PLAIN, skip=("+y", "-z"))
    mb.bmm((GX0 - 1.2, YF - 0.9, GZ1), (GX1 + 1.2, YF, GZ1 + 0.6), M_CLAD_PLAIN, skip=("+y",))
    mb.bmm((GX1 + 1.2, YF - 0.25, SZ1 + 0.4), (X1 + 0.25, YF, SZ1 + 0.9), M_CLAD_PLAIN, skip=("+y",))
    # vertical mullion fins on the curtain wall (real depth every 2.4 m)
    for k in range(1, int((GX1 - GX0) / 2.4) + 1):
        x = GX0 + k * 2.4
        if x >= GX1 - 0.2:
            break
        z0 = EZ1 if EX0 < x < EX1 else ZG
        mb.bmm((x - 0.04, YF + 0.9 - 0.3, z0), (x + 0.04, YF + 0.9, GZ1), M_FRAME_DK, skip=("+y",))
    # sloped glass canopy over the entrance
    cy0, cy1, cz0, cz1 = YF + 0.9, YF - 3.0, 5.9, 4.9
    mb.face([(EX0 - 1.0, cy1, cz1), (EX1 + 1.0, cy1, cz1), (EX1 + 1.0, cy0, cz0), (EX0 - 1.0, cy0, cz0)], M_CANOPY,
            uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
    n = 7
    for k in range(n + 1):
        x = EX0 - 1.0 + (EX1 - EX0 + 2.0) * k / n
        mb.bar((x, cy0, cz0 - 0.06), (x, cy1, cz1 - 0.06), 0.08, 0.12, M_STEEL_W)
    mb.bar((EX0 - 1.0, cy1, cz1 - 0.1), (EX1 + 1.0, cy1, cz1 - 0.1), 0.14, 0.2, M_STEEL_W, side=(0, 1, 0))
    for x in (EX0 - 0.6, EX1 + 0.6):
        mb.cyl((x, cy1 + 0.2, ZG), (x, cy1 + 0.2, cz1 - 0.2), 0.09, 8, M_STEEL_W)
        mb.bar((x, cy1 + 0.2, cz1 - 1.2), (x, cy0, cz0 - 0.4), 0.06, 0.06, M_STEEL_W)
    # entrance doors (inside the deep recess)
    for x in (-11.0, -8.0, -5.0):
        mb.bmm((x - 1.0, YF + 3.15, ZG), (x + 1.0, YF + 3.18, ZG + 2.6), M_STEEL_W)
        mb.panel((x, YF + 3.145, ZG + 1.3), 1.8, 2.45, "-y", M_DOOR_GLASS)
    # podium, steps, planters
    mb.bmm((X0, 2.2, 0.0), (X1, YF, ZG), M_STEP, skip=("-z", "+y"))
    mb.bmm((X0, 0.0, -0.05), (X1, 2.2, 0.03), M_STEP, skip=("-z",))
    yb = 2.2
    for k in range(4):
        y0 = yb - 0.4
        mb.bmm((-18.0, y0, 0.0), (2.0, yb, 0.12 * (4 - k)), M_STEP, skip=("-z", "+y"))
        yb = y0
    for x in (-20.0, -19.0, -16.5, -15.5, -1.0, 0.0, 3.0, 4.0, 10.0, 14.0, 18.0, 22.0, 26.0):
        y = 3.4
        mb.lathe([(0.3, ZG), (0.36, ZG + 0.9), (0.4, ZG + 1.0), (0.37, ZG + 1.02)], 10, M_POT, mtx=TR(x, y, 0))
        mb.face([(x + 0.37 * math.cos(TAU * k / 10), y + 0.37 * math.sin(TAU * k / 10), ZG + 0.97) for k in range(10)],
                M_SOIL, out=(0, 0, 1))
        st = mb.mark()
        mb.sphere((0, 0, 0), 1.0, M_FICUS, 8, 5)
        for v in mb.bm.verts:
            if v not in st:
                d = v.co.copy()
                v.co = Vector((x + d.x * 0.42, y + d.y * 0.42, ZG + 1.35 + d.z * 0.5 * (1.3 if d.z > 0 else 0.6)))
    for x in (-27.0, -24.0, 7.0):
        mb.bmm((x - 0.9, 0.6, 0.0), (x + 0.9, 1.8, 0.45), M_CONC, skip=("-z",))
        mb.sphere((x, 1.2, 0.85), 0.6, M_FICUS, 8, 5, sz=0.75)

    # steel outrigger sign frame on the parapet: raked rafters (P(t) from the parapet to the tip), struts, rails
    FX0, FX1 = -25.0, 9.0
    nb = 15
    raf = lambda x, t: (x, YF + 0.15 - 2.15 * t, ZP - 0.6 + 2.9 * t)
    for k in range(nb + 1):
        x = FX0 + (FX1 - FX0) * k / nb
        mb.bar(raf(x, 0.0), raf(x, 1.0), 0.1, 0.1, M_STEEL_W)
        mb.bar((x, YF + 1.8, ZR + 0.05), raf(x, 0.55), 0.08, 0.08, M_STEEL_W)
        mb.box((x, YF + 1.8, ZR + 0.03), (0.3, 0.3, 0.06), M_STEEL_DK)
    for off, r in ((0.0, 0.09), (0.45, 0.06)):
        a = (FX0, YF - 2.0 + off * 0.75, ZP + 2.3 - off)
        b = (FX1, YF - 2.0 + off * 0.75, ZP + 2.3 - off)
        mb.cyl(a, b, r, 8, M_STEEL_W)
    mb.bar((FX0, YF + 0.15, ZP - 0.6), (FX1, YF + 0.15, ZP - 0.6), 0.1, 0.1, M_STEEL_W, side=(0, 0, 1))
    for k in range(nb):
        x0 = FX0 + (FX1 - FX0) * k / nb
        x1 = FX0 + (FX1 - FX0) * (k + 1) / nb
        a, b = (raf(x0, 0.45), raf(x1, 0.8)) if k % 2 == 0 else (raf(x0, 0.8), raf(x1, 0.45))
        mb.bar(a, b, 0.05, 0.05, M_STEEL_W)

    # signs: MallSign on the yellow band above the glass, MallSign_Side, ScreenPanel (ad)
    mcx, mcz, mw, mh = (GX0 + GX1) / 2, GZ1 + 0.6 + 1.9, 24.0, 3.5
    mcz = min(mcz, ZP - 0.65 - mh / 2)
    sign_box(mb, mcx, YF - 0.95, mcz, mw, mh, 0.08, M_SIGN_BOX, M_STEEL_W, 0.06)
    mb.bmm((GX0 - 1.2, YF - 0.9, GZ1 + 0.6), (GX1 + 1.2, YF, ZP - 0.6), M_CLAD, skip=("+y", "-z"))
    p = MB()
    p.panel((mcx, YF - 0.95, mcz), mw, mh, "-y", PANEL_MATS["mall"])
    it.panel_obj("MallSign", p, (mw, mh), (mcx, YF - 0.95, mcz), (0, -1, 0), "sign", color="#f2efe6", text="#1f4fa0")
    sy_, sz_, sw_, sh_ = 16.0, 18.4, 12.0, 3.0
    mb.bmm((X0 - 0.2, sy_ - sw_ / 2, sz_ - sh_ / 2), (X0, sy_ + sw_ / 2, sz_ + sh_ / 2), M_SIGN_BOX, skip=("-x",))
    for (y0, y1, z0, z1) in ((sy_ - sw_ / 2 - 0.06, sy_ + sw_ / 2 + 0.06, sz_ + sh_ / 2, sz_ + sh_ / 2 + 0.06),
                             (sy_ - sw_ / 2 - 0.06, sy_ + sw_ / 2 + 0.06, sz_ - sh_ / 2 - 0.06, sz_ - sh_ / 2),
                             (sy_ - sw_ / 2 - 0.06, sy_ - sw_ / 2, sz_ - sh_ / 2, sz_ + sh_ / 2),
                             (sy_ + sw_ / 2, sy_ + sw_ / 2 + 0.06, sz_ - sh_ / 2, sz_ + sh_ / 2)):
        mb.bmm((X0 - 0.23, y0, z0), (X0, y1, z1), M_STEEL_W)
    p = MB()
    p.panel((X0 - 0.2, sy_, sz_), sw_, sh_, "-x", PANEL_MATS["mall_side"])
    it.panel_obj("MallSign_Side", p, (sw_, sh_), (X0 - 0.2, sy_, sz_), (-1, 0, 0), "sign", color="#f2efe6",
                 text="#1f4fa0")
    scx, scz, sw2, sh2 = 25.0, 12.3, 6.0, 4.0
    sign_box(mb, scx, YF - 0.35, scz, sw2, sh2, 0.35, M_IRON, M_IRON, 0.12)
    p = MB()
    p.panel((scx, YF - 0.35, scz), sw2, sh2, "-y", PANEL_MATS["screen"])
    it.panel_obj("ScreenPanel", p, (sw2, sh2), (scx, YF - 0.35, scz), (0, -1, 0), "ad", emissive=True)
    # rooftop plant
    for k in range(4):
        x = -18.0 + k * 7.0
        mb.box((x, 32.0, ZR + 1.0), (4.0, 2.2, 2.0), M_GALV)
        for j in (-1, 1):
            mb.cyl((x + j * 1.0, 32.0, ZR + 2.0), (x + j * 1.0, 32.0, ZR + 2.25), 0.7, 10, M_STEEL_DK)
    mb.bmm((12.0, 30.0, ZR), (18.0, 36.0, ZR + 3.0), M_CLAD, skip=("-z",))
    it.notes = ("Hypermarket 60 x 40 m, 4 storeys high (parapet 22 m, outrigger frame to 24.3 m). Origin = centre of "
                "the forecourt's street edge; podium + steps from Unity z 0 to -5, facade at z -5. Blank panels: the "
                "game writes the brand text.")
    return it.done()


# ================================================================== BUILD ALL
print("BUILDING ...")
for fn in (build_hospital, build_school_block, build_school_grounds, build_mall):
    ITEMS.append(fn())
BY_NAME = {it.name: it for it in ITEMS}


def _block_slot():
    gr, blk = BY_NAME["School_Grounds"], BY_NAME["School_Block"]
    bo = gr.block_origin
    lo = Vector((1e9, 1e9, 1e9))
    hi = -lo
    for c in blk.root.children_recursive:
        if c.type == "MESH":
            for v in c.data.vertices:
                for i in range(3):
                    lo[i] = min(lo[i], v.co[i])
                    hi[i] = max(hi[i], v.co[i])
    bx0, bx1, by0, by1 = bo[0] + lo.x, bo[0] + hi.x, bo[1] + lo.y, bo[1] + hi.y
    gr.extra["blockSlot"] = {
        "item": "School_Block",
        "origin": [round(-bo[0] + 0.0, 3), 0.0, round(-bo[1] + 0.0, 3)],
        "rotationY": 0.0,
        "rectMin": [round(-bx1, 2), round(-by1, 2)],
        "rectMax": [round(-bx0, 2), round(-by0, 2)],
        "note": "Unity local coords of School_Grounds: put School_Block's root at 'origin' (same rotation as the "
                "grounds); rectMin / rectMax = [x, z] of the whole block incl. porch steps, back steps and the stair "
                "tower. Nothing else is built inside that rectangle.",
    }


_block_slot()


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
                              export_lights=False, export_cameras=False)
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
    if it.hooks:
        entry["hooks"] = [{"name": h["name"], "position": to_unity(h["p"]), "notes": h["notes"]} for h in it.hooks]
    if it.subs:
        entry["subObjects"] = it.subs
    entry.update(it.extra)
    jitems.append(entry)

doc = {
    "description": "Heroes of Egypt civic kit (private hospital, language school block + grounds, hypermarket). One .glb "
                   "per item, built by Tools/blender_build_civic_kit.py.",
    "coordinates": "Unity local space of the item root after glTFast import: x = Unity +X (glTFast mirrors Blender X), "
                   "y = up, z = +Z is the FRONT (street side). Origin = base centre of the street-front edge on the "
                   "ground (see each item's notes); the items extend towards -Z.",
    "footprint": "[x, z] extent in metres (Unity axes); height in metres.",
    "panels": "Separate child objects (by 'object' name) whose UVs cover 0..1 (u left->right, v bottom->top as seen "
              "from the front). center = centre of the visible face, normal = facing direction, size = [width, height] "
              "in metres. role 'sign' = blank backing, put text on top (no text is baked in); role 'ad' = swap the "
              "base-colour (+ emission) texture. 'curved' panels bend around a vertical axis (radius / sagitta given).",
    "colors": "sRGB 0..1",
    "items": jitems,
}
with open(OUT_JSON, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1, ensure_ascii=False)
fsync(OUT_JSON)
OUTPUTS.append(OUT_JSON)
print("WROTE_JSON", OUT_JSON)


# ================================================================== PREVIEW (Cycles CPU)
def ph_mat(name, tid, tile, rgb=(0.5, 0.5, 0.5), rough=0.85):
    p = os.path.join(PH, tid, tid + "_diff_2k.jpg")
    img = bpy.data.images.load(p, check_existing=True) if os.path.exists(p) else None
    return mat(name, rgb if img is None else (1, 1, 1), rough, image=img, tile=tile)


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
sun.data.color = (1.0, 0.92, 0.8)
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


M_SAND = ph_mat("Preview_Sand", "sand_01", 6.0, (0.62, 0.5, 0.36))
M_ASPH = ph_mat("Preview_Asphalt", "asphalt_02", 5.0, (0.08, 0.08, 0.09))
M_WALK = ph_mat("Preview_Sidewalk", "patterned_concrete_pavers", 3.0, (0.55, 0.53, 0.5))
M_LINE = mat("Preview_LaneLine", lin("#e9e6dc"), 0.6)
M_KERB_Y = mat("Preview_Kerb_Yellow", lin("#e0b020"), 0.7)
M_KERB_K = mat("Preview_Kerb_Black", lin("#1c1c1c"), 0.7)

HOSP_X, GR_X, MALL_X = -78.0, 0.0, 86.0
BY_NAME["Hospital_Private"].root.location = (HOSP_X, 0.0, 0.0)
BY_NAME["School_Grounds"].root.location = (GR_X, 0.0, 0.0)
BY_NAME["School_Block"].root.location = (GR_X, 11.0, 0.0)
BY_NAME["Hypermarket_Mall"].root.location = (MALL_X, 0.0, 0.0)

env = MB()
env.face([(-400, -300, -0.02), (400, -300, -0.02), (400, 400, -0.02), (-400, 400, -0.02)], M_SAND, out=(0, 0, 1))
RY0, RY1 = -17.0, -3.2
env.face([(-400, RY0, 0.0), (400, RY0, 0.0), (400, RY1, 0.0), (-400, RY1, 0.0)], M_ASPH, out=(0, 0, 1))
env.bmm((-400, RY1, 0.0), (400, 0.0, 0.15), M_WALK, skip=("-z",))
x = -400.0
k = 0
while x < 400.0:
    env.bmm((x, RY1 - 0.18, 0.0), (x + 1.0, RY1, 0.25), M_KERB_Y if k % 2 == 0 else M_KERB_K, skip=("-z",))
    x += 1.0
    k += 1
for x in range(-400, 400, 9):
    env.face([(x, -10.1 - 0.07, 0.004), (x + 4.5, -10.1 - 0.07, 0.004), (x + 4.5, -10.1 + 0.07, 0.004),
              (x, -10.1 + 0.07, 0.004)], M_LINE, out=(0, 0, 1))
env.finish("Preview_Environment")
for it in ITEMS:   # lift items onto the sidewalk level
    it.root.location.z = 0.15 if it.name != "School_Block" else 0.17

VIEWS = [
    ("hospital", (HOSP_X + 13.0, -30.0, 1.7), (HOSP_X - 1.0, 8.0, 13.5), 22),
    ("school_street", (GR_X + 14.0, -36.0, 1.7), (GR_X + 2.0, 14.0, 5.0), 20),
    ("mall", (MALL_X - 22.0, -40.0, 1.7), (MALL_X - 4.0, 10.0, 11.0), 20),
    ("grounds_aerial", (GR_X - 38.0, -40.0, 62.0), (GR_X + 4.0, 30.0, 0.0), 24),
    ("street_overview", (-10.0, -150.0, 36.0), (-4.0, 18.0, 6.0), 26),
    ("hospital_wide", (HOSP_X - 30.0, -48.0, 9.0), (HOSP_X + 2.0, 10.0, 12.0), 30),
    ("school_courtyard", (GR_X - 30.0, 56.0, 7.0), (GR_X - 8.0, 22.0, 5.0), 22),
    ("school_porch", (GR_X + 9.0, 3.0, 1.7), (GR_X - 1.0, 9.0, 4.5), 24),
    ("mall_entrance", (MALL_X + 2.0, -12.0, 1.7), (MALL_X - 8.0, 5.0, 6.0), 20),
]

if not NORENDER:
    tmpd = tempfile.mkdtemp(prefix="civic_prev_")
    VW, VH = 960, 640
    shots = []
    for name, loc, tgt, lens in VIEWS:
        aim(loc, tgt, lens)
        p = os.path.join(tmpd, name + ".png")
        if render(p, VW, VH, 28):
            shots.append(p)
            if CHECK:
                os.makedirs(CHECK, exist_ok=True)
                shutil.copyfile(p, os.path.join(CHECK, "civic_" + name + ".png"))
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
            scene.view_settings.look = "None"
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
            info["nodes"] = [n.get("name") for n in gj.get("nodes", [])]
            info["images"] = len(gj.get("images", []))
            info["mask_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "MASK")
            info["blend_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "BLEND")
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
