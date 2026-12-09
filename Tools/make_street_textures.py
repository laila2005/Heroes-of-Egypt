"""Procedural Cairo street ground textures for Heroes of Egypt (numpy only - no photos, no downloads).

Makes seamless 2048 px albedo (sRGB, alpha = smoothness) + normal (OpenGL, +Y up) sets:
  Sidewalk_Interlock      grey I-shape / dog-bone concrete pavers, red + yellow rows, sand joints, wear
  Sidewalk_CementTiles    Downtown 40x40 cm pressed cement tiles (3x3 grooves / studded diamond), cracked + replaced
  Asphalt_Cairo           aged asphalt with aggregate, polished wheel tracks, cracks, repair patches, oil, dust
  Asphalt_Cairo_Dusty     lighter, sandier variant for the desert road and outskirts
  Kerb_Painted_BW / _YB   chipped painted kerb (face + arris + top in one strip), 1 m stripes along U
plus a 4x4 decal atlas (Street_Decals.png + Street_Decals_Normal.png) and street_textures.json.

Run (system Python with numpy + Pillow - fastest, parallel):
    python Tools/make_street_textures.py "G:\\GTA Egypt"
  then it calls Blender itself for the Cycles preview.
Or run everything inside Blender (saves PNGs through bpy):
    blender --background --factory-startup --python Tools/make_street_textures.py -- "G:\\GTA Egypt"
Options: --size N (default 2048) --only name1,name2 --no-preview --preview-only --no-checks --jobs N
"""
import os
import sys
import json
import math
import time

try:
    import bpy  # noqa: F401
    IN_BLENDER = True
except ImportError:
    bpy = None
    IN_BLENDER = False

import numpy as np

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None

F32 = np.float32
BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"


# ============================================================== small helpers
def C(*v):
    return np.array(v, F32)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mixc(a, b, t):
    """Blend colours a -> b by weight t (t has no channel axis)."""
    t = np.asarray(t, F32)
    return a + (b - a) * t[..., None]


def band(x, centre, half, soft=0.35):
    """1 inside |x-centre| < half, soft edge."""
    return smoothstep(half, half * (1 - soft), np.abs(x - centre))


class Grid:
    """A w x h pixel canvas covering size_x by size_y metres. Row 0 is the TOP of the image (v = 1)."""

    def __init__(self, w, h, size_x, size_y):
        self.w, self.h = int(w), int(h)
        self.sx, self.sy = float(size_x), float(size_y)
        self.px, self.py = self.sx / self.w, self.sy / self.h
        self.x = ((np.arange(self.w, dtype=F32) + 0.5) * self.px)[None, :]
        self.y = ((np.arange(self.h, dtype=F32) + 0.5) * self.py)[:, None]
        self._fq = None

    def X(self):
        return np.repeat(self.x, self.h, 0)

    def Y(self):
        return np.repeat(self.y, self.w, 1)

    def _freqs(self):
        if self._fq is None:
            fy = (np.fft.fftfreq(self.h) / self.py).astype(F32)[:, None]
            fx = (np.fft.rfftfreq(self.w) / self.px).astype(F32)[None, :]
            self._fq = (fx, fy)
        return self._fq

    def noise(self, lo, hi, seed, beta=2.0, stretch=(1.0, 1.0)):
        """Periodic band-limited fractal noise (zero mean, unit std). lo/hi = smallest/largest wavelength in metres.
        stretch=(sx, sy) makes features sx times longer along x and sy times longer along y."""
        fx, fy = self._freqs()
        f = np.sqrt((fx * stretch[0]) ** 2 + (fy * stretch[1]) ** 2)
        f[0, 0] = 1.0
        amp = f ** (-beta / 2.0)
        flo, fhi = 1.0 / hi, 1.0 / lo
        amp = amp / (1.0 + (flo / f) ** 6) * np.exp(-(f / fhi) ** 2)
        amp[0, 0] = 0.0
        wn = np.random.default_rng(seed).standard_normal((self.h, self.w), dtype=F32)
        o = np.fft.irfft2(np.fft.rfft2(wn) * amp.astype(F32), s=(self.h, self.w)).astype(F32)
        o -= o.mean()
        o /= (o.std() + 1e-8)
        return o

    def blur(self, img, sigma):
        """Periodic gaussian blur, sigma in metres."""
        fx, fy = self._freqs()
        g = np.exp(-2.0 * math.pi ** 2 * sigma ** 2 * (fx * fx + fy * fy)).astype(F32)
        if img.ndim == 3:
            g = g[..., None]
        return np.fft.irfft2(np.fft.rfft2(img, axes=(0, 1)) * g, s=(self.h, self.w), axes=(0, 1)).astype(F32)

    def worley(self, cell, seed, warp=None, jitter=1.0):
        """Periodic cellular noise with ~cell metres between feature points.
        Returns F1, F2 (in cell units), nearest cell id, number of cells."""
        nx = max(2, int(round(self.sx / cell)))
        ny = max(2, int(round(self.sy / cell)))
        X = self.X() * (nx / self.sx)
        Y = self.Y() * (ny / self.sy)
        if warp is not None:
            X += warp[0] * (nx / self.sx)
            Y += warp[1] * (ny / self.sy)
        cx = np.floor(X).astype(np.int32)
        cy = np.floor(Y).astype(np.int32)
        fx = X - cx
        fy = Y - cy
        r = np.random.default_rng(seed)
        jx = (0.5 + (r.random((ny, nx), dtype=F32) - 0.5) * jitter).astype(F32)
        jy = (0.5 + (r.random((ny, nx), dtype=F32) - 0.5) * jitter).astype(F32)
        F1 = np.full(X.shape, 9.0, F32)
        F2 = np.full(X.shape, 9.0, F32)
        ID = np.zeros(X.shape, np.int32)
        for oy in (-1, 0, 1):
            iy = np.mod(cy + oy, ny)
            for ox in (-1, 0, 1):
                ix = np.mod(cx + ox, nx)
                dx = ox + jx[iy, ix] - fx
                dy = oy + jy[iy, ix] - fy
                d = dx * dx + dy * dy
                c = d < F1
                F2 = np.where(c, F1, np.minimum(F2, d))
                ID = np.where(c, iy * nx + ix, ID)
                F1 = np.where(c, d, F1)
        return np.sqrt(F1), np.sqrt(F2), ID, nx * ny

    def window(self, cx, cy, rad):
        """Index arrays + local metre coordinates for a small (wrapping) window around (cx, cy)."""
        x0 = int(math.floor((cx - rad) / self.px)) - 1
        x1 = int(math.ceil((cx + rad) / self.px)) + 2
        y0 = int(math.floor((cy - rad) / self.py)) - 1
        y1 = int(math.ceil((cy + rad) / self.py)) + 2
        xs = np.arange(x0, x1)
        ys = np.arange(y0, y1)
        lx = ((xs + 0.5) * self.px - cx).astype(F32)[None, :]
        ly = ((ys + 0.5) * self.py - cy).astype(F32)[:, None]
        return np.ix_(np.mod(ys, self.h), np.mod(xs, self.w)), lx, ly


def to_normal(g, h, strength=1.0):
    """Height (metres) -> OpenGL tangent-space normal map (rgb 0..1). Periodic differences."""
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2.0 * g.px)
    dr = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2.0 * g.py)   # d/d(row), rows go DOWN the image
    nx = -dx * strength
    ny = dr * strength                                          # +Y = up in the image (OpenGL)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + 1.0)
    return np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, inv * 0.5 + 0.5], -1).astype(F32)


def cavity(g, h, sigma, depth):
    """0..1, how far a pixel sits below its surroundings (for dust in joints + baked AO)."""
    return np.clip((g.blur(h, sigma) - h) / depth, 0.0, 1.0)


def seg_dist(X, Y, pts):
    d = np.full(X.shape, 1e9, F32)
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy + 1e-12
        t = np.clip(((X - x0) * dx + (Y - y0) * dy) / L2, 0.0, 1.0)
        d = np.minimum(d, np.hypot(X - x0 - t * dx, Y - y0 - t * dy))
    return d


def walk(r, x, y, ang, n, step, wig):
    pts = [(x, y)]
    for _ in range(n):
        ang += r.normal(0, wig)
        x += math.cos(ang) * step
        y += math.sin(ang) * step
        pts.append((x, y))
    return pts


# ============================================================== I/O
def save_png(path, arr):
    """arr: float (h, w, 3|4) in 0..1, row 0 = top."""
    arr = np.clip(arr, 0.0, 1.0)
    a8 = (arr * 255.0 + 0.5).astype(np.uint8)
    if PILImage is not None:
        PILImage.fromarray(a8, "RGBA" if a8.shape[2] == 4 else "RGB").save(path, compress_level=6)
    else:
        h, w, c = a8.shape
        rgba = np.ones((h, w, 4), F32)
        rgba[..., :c] = a8.astype(F32) / 255.0
        name = "tmp_" + os.path.basename(path)
        img = bpy.data.images.new(name, w, h, alpha=(c == 4))
        img.alpha_mode = "CHANNEL_PACKED"
        img.pixels.foreach_set(rgba[::-1].ravel())
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)
    print("  wrote", path)


def finish(g, col, sm, h, name, out_dir, normal_strength=1.0, hblur=0.6):
    """Write <name>_Albedo.png (rgb + smoothness alpha) and <name>_Normal.png, return stats."""
    alb = np.concatenate([np.clip(col, 0, 1), np.clip(sm, 0.0, 1.0)[..., None]], -1)
    hh = g.blur(h, hblur * g.px) if hblur else h
    nrm = to_normal(g, hh, normal_strength)
    pa = os.path.join(out_dir, name + "_Albedo.png")
    pn = os.path.join(out_dir, name + "_Normal.png")
    save_png(pa, alb)
    save_png(pn, nrm)
    return {
        "albedo": os.path.basename(pa), "normal": os.path.basename(pn),
        "size_px": [g.w, g.h],
        "mean_albedo_srgb": [round(float(v), 3) for v in col.reshape(-1, 3).mean(0)],
        "smoothness_mean": round(float(np.clip(sm, 0, 1).mean()), 3),
        "_alb": alb, "_nrm": nrm,
    }


# ============================================================== shared wear
def gum_and_stains(g, col, h, sm, seed, gum_per_m2=7.0, stain=1.0):
    r = np.random.default_rng(seed)
    # broad dark stains (spilt tea / water / grime) and smaller oily blotches
    s1 = smoothstep(1.8, 2.8, g.noise(0.03, 0.7, seed + 1, beta=2.6)) * stain
    s2 = smoothstep(2.2, 3.0, g.noise(0.008, 0.25, seed + 2, beta=2.2)) * stain
    col = col * (1.0 - 0.22 * s1)[..., None]
    col = mixc(col, col * C(1.0, 0.9, 0.78), s1)
    col = mixc(col, C(0.16, 0.145, 0.13), 0.55 * s2)
    sm = sm + 0.10 * s1 + 0.22 * s2
    # chewing gum: flat grey-black discs
    n = int(gum_per_m2 * g.sx * g.sy)
    for _ in range(n):
        cx, cy = r.random() * g.sx, r.random() * g.sy
        rad = r.uniform(0.004, 0.011)
        idx, lx, ly = g.window(cx, cy, rad * 1.3)
        th = np.arctan2(ly, lx)
        rr = np.hypot(lx, ly) / (rad * (1 + 0.05 * np.sin(2 * th + r.random() * 6) + 0.04 * np.sin(3 * th + r.random() * 6)))
        a = smoothstep(1.0, 0.8, rr)
        tone = r.uniform(0.18, 0.30) if r.random() < 0.6 else r.uniform(0.38, 0.5)
        gc = C(tone, tone * 0.98, tone * 0.95) * (1 + 0.15 * smoothstep(0.9, 0.3, rr))[..., None]
        col[idx] = mixc(col[idx], gc, a * r.uniform(0.6, 0.9))
        h[idx] = h[idx] + 0.0005 * a
        sm[idx] = sm[idx] + 0.18 * a
    return col, h, sm


def dust_layer(g, col, h, sm, seed, base=0.30, amount_macro=0.07, cav_gain=0.5, dust_col=(0.74, 0.67, 0.56),
               cav_sigma=0.004, cav_depth=0.003, ao=0.35):
    macro = g.noise(0.2, 1.1, seed + 1, beta=2.5)
    mid = g.noise(0.02, 0.35, seed + 2, beta=2.0)
    cav = cavity(g, h, cav_sigma, cav_depth)
    cav2 = cavity(g, h, cav_sigma * 2.5, cav_depth * 2)
    dust = np.clip(base + amount_macro * macro + 0.08 * mid + cav_gain * cav, 0.0, 0.95)
    grain = g.noise(1.2 * g.px, 4 * g.px, seed + 3, beta=0.5)
    dc = C(*dust_col) * (1 + 0.05 * grain)[..., None]
    col = col * (1.0 - ao * cav2)[..., None]
    col = mixc(col, dc, dust)
    sm = sm - 0.08 * dust
    return col, sm, dust


# ============================================================== 1. SIDEWALK INTERLOCK
def tex_interlock(N, out_dir, seed=1100):
    T = 3.2
    g = Grid(N, N, T, T)
    X, Y = g.X(), g.Y()
    L, NR, NC = 0.2, 24, 16
    H = T / NR
    d = 0.017
    a0, a1 = 0.16, 0.30

    def wave(t):
        a = np.abs(np.mod(t + 0.5, 1.0) - 0.5)
        w = np.clip(1.0 - 2.0 * (a - a0) / (a1 - a0), -1.0, 1.0)
        s = np.where((a > a0) & (a < a1), 2.0 / (a1 - a0), 0.0).astype(F32)
        return w, s

    def bound(k):
        w, s = wave((X - k * (L / 2)) / L)
        return k * H - d * w, d * s / L

    k0 = np.floor(Y / H).astype(np.int32)
    yb0, _ = bound(k0)
    yb1, _ = bound(k0 + 1)
    k = np.where(Y < yb0, k0 - 1, np.where(Y >= yb1, k0 + 1, k0))
    yb, sb = bound(k)
    yt, st = bound(k + 1)
    t = (X - k * (L / 2)) / L
    j = np.floor(t).astype(np.int32)
    u = t - j
    pid = np.mod(k, NR) * NC + np.mod(j, NC)
    de = np.minimum(np.minimum(u, 1 - u) * L,
                    np.minimum((Y - yb) / np.sqrt(1 + sb * sb), (yt - Y) / np.sqrt(1 + st * st)))
    lu = (u - 0.5) * L
    lv = Y - (k + 0.5) * H

    r = np.random.default_rng(seed)
    P = NR * NC
    rows = np.repeat(np.arange(NR), NC)
    cls = np.zeros(P, np.int32)
    cls[(rows == 6) | (rows == 7)] = 1            # faded terracotta band (two rows)
    cls[(rows == 17) & (r.random(P) < 0.8)] = 2   # a yellow row (a few grey replacements in it)
    rr = r.random(P)
    cls[(cls == 0) & (rr < 0.012)] = 1
    cls[(cls == 0) & (rr > 0.99)] = 2
    rr = r.random(P)
    cls[rr < 0.045] = 3                           # darker replacement pavers
    cls[(rr >= 0.045) & (rr < 0.075)] = 4         # newer, lighter pavers
    pal = np.array([[0.565, 0.55, 0.52], [0.55, 0.345, 0.27], [0.70, 0.59, 0.38],
                    [0.48, 0.47, 0.455], [0.63, 0.62, 0.59]], F32)
    pcol = pal[cls] * (1 + r.normal(0, 0.04, (P, 1))).astype(F32) + r.normal(0, 0.004, (P, 3)).astype(F32)
    ph = r.normal(0, 0.0011, P).astype(F32)
    ph[r.random(P) < 0.05] -= 0.004               # settled pavers
    ptx = r.normal(0, 0.012, P).astype(F32)
    pty = r.normal(0, 0.012, P).astype(F32)
    missing = r.random(P) < 0.012
    chipped = (r.random(P) < 0.12) & ~missing
    cracked = (r.random(P) < 0.045) & ~missing
    cang = r.random(P) * math.pi
    coff = r.normal(0, 0.012, P)
    hj = (0.0016 + r.random(P) * 0.0013).astype(F32)[pid]

    inside = de - hj
    body = smoothstep(-0.0003, 0.0004, inside)
    prof = np.sqrt(1 - (1 - np.clip(inside / 0.0055, 0, 1)) ** 2)
    hp = ph[pid] + ptx[pid] * lu + pty[pid] * lv - 0.0045 * (1 - prof)
    hjoint = -0.0072 + 0.0008 * g.noise(0.004, 0.05, seed + 3)
    h = hp * body + hjoint * (1 - body)

    grain = g.noise(1.2 * g.px, 6 * g.px, seed + 4, beta=1.0)
    mott = g.noise(0.008, 0.07, seed + 5, beta=1.8)
    spk = g.noise(1.0 * g.px, 3 * g.px, seed + 6, beta=0.0)
    col = pcol[pid] * (1 + 0.05 * grain + 0.03 * mott)[..., None]
    col = mixc(col, C(0.76, 0.74, 0.70), 0.55 * smoothstep(1.8, 2.4, spk))   # exposed light aggregate
    col = col * (1 - 0.3 * smoothstep(-2.0, -2.6, spk))[..., None]           # pores
    # edges of each paver pick up a darker rim of grime
    col = col * (1 - 0.10 * smoothstep(0.012, 0.0, inside))[..., None]
    h = h + 0.00018 * grain * body - 0.0003 * smoothstep(-2.0, -2.6, spk) * body
    # joints: sand, some empty and dark
    jn = g.noise(0.01, 0.25, seed + 7)
    jcol = mixc(C(0.52, 0.46, 0.37) * (1 + 0.12 * grain)[..., None], C(0.20, 0.18, 0.16), smoothstep(0.2, 1.1, jn))
    col = mixc(jcol, col, body)
    sm = (0.17 + 0.03 * mott) * body + 0.05 * (1 - body)

    # chipped edges / corners
    cn = g.noise(0.005, 0.06, seed + 8)
    reach = np.clip(cn - 0.45, 0, 2) * 0.028
    chip = smoothstep(0.0, 0.0018, reach - inside) * chipped[pid] * body
    h = h - 0.0055 * chip + 0.0007 * grain * chip
    col = mixc(col, C(0.60, 0.585, 0.55) * (1 + 0.12 * grain)[..., None], 0.8 * chip)
    sm = sm - 0.06 * chip
    # cracked pavers (one jagged line per paver, one side slightly sunk)
    ca, co = cang[pid], coff[pid]
    sd = lu * np.sin(ca) - lv * np.cos(ca) - co + 0.0025 * g.noise(0.003, 0.03, seed + 9)
    crk = smoothstep(0.0011, 0.0003, np.abs(sd)) * cracked[pid] * body
    h = h - 0.0025 * crk - 0.0008 * (sd > 0) * cracked[pid] * body
    col = mixc(col, C(0.17, 0.155, 0.14), 0.9 * crk)
    # missing pavers: sunken sand / dirt bed with pebbles
    m = missing[pid].astype(F32)
    rub = g.noise(0.003, 0.03, seed + 10)
    hm = -0.006 - 0.022 * smoothstep(0.0, 0.012, de) + 0.003 * rub
    h = h * (1 - m) + hm * m
    mcol = C(0.53, 0.46, 0.36) * (1 + 0.15 * rub)[..., None]
    mcol = mixc(mcol, C(0.68, 0.64, 0.58), 0.7 * smoothstep(1.5, 2.2, spk))
    mcol = mcol * (0.72 + 0.28 * smoothstep(0.0, 0.035, de))[..., None]
    col = mixc(col, mcol, m)
    sm = sm * (1 - m) + 0.04 * m

    col, h, sm = gum_and_stains(g, col, h, sm, seed + 20)
    col, sm, dust = dust_layer(g, col, h, sm, seed + 30, base=0.28, cav_gain=0.15, ao=0.45)
    # foot-traffic polish: very slight darkening + smoother along a band (people walk mid-pavement)
    sm = np.clip(sm, 0.03, 0.6)
    info = finish(g, col, sm, h, "Sidewalk_Interlock", out_dir, normal_strength=1.0)
    info.update(tile_m=[T, T], description="Interlocking I-shape (dog-bone) concrete pavers 20 x 13.3 cm in stretcher "
                "bond: mostly dusty grey, a 2-row faded terracotta band and a yellow row per tile, scattered red/yellow "
                "and replacement pavers, sand joints, chipped / cracked / missing pavers, stains and gum.",
                smoothness=round(float(np.clip(sm, 0, 1).mean()), 2))
    return info


# ============================================================== 2. CEMENT TILES
def tex_cement(N, out_dir, seed=2100):
    T, S, n = 3.2, 0.4, 8
    g = Grid(N, N, T, T)
    X, Y = g.X(), g.Y()
    i = np.clip(np.floor(X / S).astype(np.int32), 0, n - 1)
    j = np.clip(np.floor(Y / S).astype(np.int32), 0, n - 1)
    tid = j * n + i
    lx, ly = X - i * S, Y - j * S
    r = np.random.default_rng(seed)
    NT = n * n
    e = (0.0024 + r.random((4, NT)) * 0.0018).astype(F32)
    eL, eR, eT, eB = e[0][tid], e[1][tid], e[2][tid], e[3][tid]
    dl, dr, dt, db = lx - eL, (S - eR) - lx, ly - eT, (S - eB) - ly
    de = np.minimum(np.minimum(dl, dr), np.minimum(dt, db))
    tw, th = S - eL - eR, S - eT - eB
    ux, uy = dl / tw, dt / th
    cxl, cyl = (ux - 0.5) * tw, (uy - 0.5) * th

    kind = np.zeros(NT, np.int32)                   # 0 = original 3x3 groove
    rr = r.random(NT)
    kind[rr < 0.11] = 1                             # studded-diamond replacement
    kind[(rr >= 0.11) & (rr < 0.17)] = 2            # plain replacement
    kind[(rr >= 0.17) & (rr < 0.20)] = 3            # broken tile patched with mortar
    kind[(rr >= 0.20) & (rr < 0.26)] = 4            # 3x3 groove, newer batch (other shade)
    pal = np.array([[0.585, 0.57, 0.535], [0.645, 0.625, 0.585], [0.505, 0.495, 0.47],
                    [0.555, 0.54, 0.51], [0.62, 0.59, 0.53]], F32)
    tcol = pal[kind] * (1 + r.normal(0, 0.03, (NT, 1))).astype(F32) + r.normal(0, 0.0025, (NT, 3)).astype(F32)
    toff = r.normal(0, 0.0012, NT).astype(F32)
    toff[r.random(NT) < 0.05] -= 0.004
    ttx, tty = r.normal(0, 0.006, NT).astype(F32), r.normal(0, 0.006, NT).astype(F32)
    k = kind[tid]

    inside = de
    body = smoothstep(-0.0003, 0.0004, inside)
    edge = np.sqrt(1 - (1 - np.clip(inside / 0.0045, 0, 1)) ** 2)
    hbase = toff[tid] + ttx[tid] * cxl + tty[tid] * cyl - 0.0035 * (1 - edge)
    # 3x3 pressed grooves
    gx, gy = ux * 3, uy * 3
    dgx = np.minimum(gx - np.floor(gx), np.ceil(gx) - gx) * (tw / 3)
    dgy = np.minimum(gy - np.floor(gy), np.ceil(gy) - gy) * (th / 3)
    dg = np.minimum(dgx, dgy)
    groove = (1 - smoothstep(0.0, 0.007, dg)) * ((k == 0) | (k == 4))
    # studded diamond: raised diamonds on an offset lattice, inside a flat margin
    sp = 0.046
    qy = cyl / sp
    rowi = np.floor(qy + 0.5)
    qx = cxl / sp + 0.5 * np.mod(rowi, 2)
    fx, fy = qx - np.floor(qx + 0.5), qy - rowi
    stud = smoothstep(0.30, 0.22, np.abs(fx) + np.abs(fy)) * (np.maximum(np.abs(cxl), np.abs(cyl)) < S / 2 - 0.024) * (k == 1)
    trowel = g.noise(0.01, 0.2, seed + 1)
    h_t = hbase - 0.0035 * groove + 0.0022 * stud - 0.0012 * (k == 3) + 0.0006 * trowel * (k == 3)
    h = h_t * body + (-0.0065 + 0.0008 * g.noise(0.004, 0.05, seed + 2)) * (1 - body)

    grain = g.noise(1.2 * g.px, 5 * g.px, seed + 3, beta=1.0)
    mott = g.noise(0.01, 0.12, seed + 4, beta=2.0)
    spk = g.noise(1.0 * g.px, 3 * g.px, seed + 5, beta=0.0)
    col = tcol[tid] * (1 + 0.045 * grain + 0.035 * mott + 0.04 * trowel * (k == 3))[..., None]
    col = col * (1 - 0.28 * smoothstep(-2.0, -2.7, spk))[..., None]          # pin holes
    col = mixc(col, C(0.72, 0.70, 0.66), 0.35 * smoothstep(1.9, 2.5, spk))
    col = col * (1 + 0.08 * stud)[..., None]                                 # worn stud tops are lighter
    # dirt packed into the pressed grooves and around the studs
    gcore = (1 - smoothstep(0.0, 0.003, dg)) * ((k == 0) | (k == 4))
    sring = smoothstep(0.42, 0.30, np.abs(fx) + np.abs(fy)) * (1 - stud) * (k == 1) * \
        (np.maximum(np.abs(cxl), np.abs(cyl)) < S / 2 - 0.02)
    gdn = g.noise(0.01, 0.2, seed + 7)
    col = mixc(col, C(0.44, 0.40, 0.34) * (1 + 0.1 * grain)[..., None], np.clip((0.45 + 0.2 * gdn) * gcore + 0.4 * sring, 0, 1))
    h = h + 0.00015 * grain * body
    jn = g.noise(0.01, 0.3, seed + 6)
    jcol = mixc(C(0.30, 0.275, 0.24) * (1 + 0.1 * grain)[..., None], C(0.16, 0.145, 0.13), smoothstep(0.0, 1.0, jn))
    col = mixc(jcol, col, body)
    sm = (0.16 + 0.03 * mott + 0.05 * stud) * body + 0.05 * (1 - body)

    # cracks + broken corners, rasterised per tile window
    cs = N // n
    crack_t = np.where(r.random(NT) < 0.15)[0]
    corner_t = np.where(r.random(NT) < 0.07)[0]
    hcrk = np.zeros((N, N), F32)
    side = np.zeros((N, N), F32)
    for t_ in crack_t:
        ti, tj = t_ % n, t_ // n
        sl = (slice(tj * cs, (tj + 1) * cs), slice(ti * cs, (ti + 1) * cs))
        Xw, Yw = lx[sl], ly[sl]
        edge_pt = lambda s_: [(r.uniform(0.04, 0.36), 0.0), (r.uniform(0.04, 0.36), S), (0.0, r.uniform(0.04, 0.36)),
                              (S, r.uniform(0.04, 0.36))][s_]
        sides = r.choice(4, 2, replace=False)
        (x0, y0), (x1, y1) = edge_pt(sides[0]), edge_pt(sides[1])
        nseg = 14
        pts = []
        for q in range(nseg + 1):
            tq = q / nseg
            jit = 0.0 if q in (0, nseg) else r.normal(0, 0.006)
            pts.append((x0 + (x1 - x0) * tq + jit, y0 + (y1 - y0) * tq + r.normal(0, 0.006) * (0 < q < nseg)))
        dd = seg_dist(Xw, Yw, pts)
        if r.random() < 0.5:                         # a branch
            m_ = pts[r.integers(3, nseg - 3)]
            br = walk(r, m_[0], m_[1], r.random() * 6.28, 8, 0.012, 0.35)
            dd = np.minimum(dd, seg_dist(Xw, Yw, br) + 0.0003)
        hcrk[sl] = np.maximum(hcrk[sl], smoothstep(0.0018, 0.0004, dd))
        sgn = ((Xw - x0) * (y1 - y0) - (Yw - y0) * (x1 - x0)) > 0
        side[sl] = np.where(sgn, 1.0, side[sl])
    sunk = side * (np.isin(tid, crack_t[: max(1, len(crack_t) // 2)]))
    for t_ in corner_t:
        ti, tj = t_ % n, t_ // n
        sl = (slice(tj * cs, (tj + 1) * cs), slice(ti * cs, (ti + 1) * cs))
        cxp, cyp = [(0, 0), (S, 0), (0, S), (S, S)][r.integers(4)]
        rad = r.uniform(0.035, 0.075)
        dist = (np.abs(lx[sl] - cxp) + np.abs(ly[sl] - cyp)) / rad + 0.18 * g.noise(0.004, 0.04, seed + 50)[sl]
        corner = smoothstep(1.0, 0.9, dist)
        hcrk[sl] = np.maximum(hcrk[sl], 0)
        h[sl] = h[sl] - 0.006 * corner * body[sl]
        col[sl] = mixc(col[sl], C(0.47, 0.42, 0.35) * (1 + 0.15 * grain[sl])[..., None], 0.85 * corner)
        sm[sl] = sm[sl] - 0.08 * corner
    h = h - 0.0025 * hcrk * body - 0.0009 * sunk * body
    col = mixc(col, C(0.16, 0.15, 0.135), 0.9 * hcrk * body)

    col, h, sm = gum_and_stains(g, col, h, sm, seed + 20, gum_per_m2=8.0, stain=1.3)
    col, sm, dust = dust_layer(g, col, h, sm, seed + 30, base=0.33, cav_gain=0.2, dust_col=(0.74, 0.67, 0.56), ao=0.4)
    sm = np.clip(sm, 0.03, 0.6)
    info = finish(g, col, sm, h, "Sidewalk_CementTiles", out_dir, normal_strength=1.0)
    info.update(tile_m=[T, T], description="Downtown Cairo pavement: 40 x 40 cm grey pressed cement tiles (3x3 groove "
                "pattern) in an 8 x 8 grid, with replaced tiles in other shades / studded-diamond / plain / mortar "
                "patches, cracked tiles, broken corners, dirty joints, dust, stains and gum.",
                smoothness=round(float(np.clip(sm, 0, 1).mean()), 2))
    return info


# ============================================================== 3. ASPHALT
def tex_asphalt(N, out_dir, dusty=False, seed=3100):
    T = 3.5
    g = Grid(N, N, T, T)
    X, Y = g.X(), g.Y()
    v = Y / T                                          # across the lane (0..1), tracks at 0.27 / 0.73
    r = np.random.default_rng(seed)
    name = "Asphalt_Cairo_Dusty" if dusty else "Asphalt_Cairo"

    wx = g.noise(0.005, 0.04, seed + 1) * 0.003
    wy = g.noise(0.005, 0.04, seed + 2) * 0.003
    F1, _, ID, nc = g.worley(0.017, seed + 3, (wx, wy))
    rad = (0.30 + 0.18 * r.random(nc)).astype(F32)[ID]
    has = (r.random(nc) < 0.82).astype(F32)[ID]
    stone = smoothstep(rad, rad - 0.08, F1) * has
    dome = np.sqrt(np.clip(1 - (F1 / rad) ** 2, 0, 1)) * has
    Fm, _, IDm, ncm = g.worley(0.0075, seed + 4, (wx * 0.6, wy * 0.6))
    radm = (0.26 + 0.16 * r.random(ncm)).astype(F32)[IDm]
    hasm = (r.random(ncm) < 0.6).astype(F32)[IDm]
    stone_m = smoothstep(radm, radm - 0.1, Fm) * hasm * (1 - stone)
    dome_m = np.sqrt(np.clip(1 - (Fm / radm) ** 2, 0, 1)) * hasm * (1 - stone)

    pal = np.array([[0.50, 0.49, 0.47], [0.57, 0.54, 0.49], [0.31, 0.305, 0.30], [0.66, 0.65, 0.62],
                    [0.49, 0.44, 0.40]], F32)
    pw = [0.38, 0.25, 0.22, 0.08, 0.07]
    scol = pal[r.choice(5, nc, p=pw)][ID] * (1 + r.normal(0, 0.06, (nc, 1))).astype(F32)[ID]
    scol_m = pal[r.choice(5, ncm, p=pw)][IDm]
    coat = (r.random(nc) ** 0.8 * 0.75).astype(F32)[ID]
    grain = g.noise(1.2 * g.px, 4 * g.px, seed + 5, beta=0.8)
    macro = g.noise(0.25, 1.2, seed + 6, beta=2.5)
    mid = g.noise(0.03, 0.5, seed + 7, beta=2.0)

    # wheel tracks (wavy edges along the road) + centre oil band
    wob = g.noise(0.2, 3.0, seed + 8, beta=2.5)
    tr = np.zeros_like(v)
    for c_ in (0.27, 0.73):
        tr = np.maximum(tr, smoothstep(0.085, 0.035, np.abs(v - c_ - 0.012 * wob)))
    tr = tr * (0.75 + 0.25 * smoothstep(-1, 1, mid))
    ob = np.exp(-((v - 0.5 - 0.01 * wob) / 0.055) ** 2)
    if dusty:
        tr *= 0.55
    binder = C(0.15, 0.148, 0.146) if not dusty else C(0.25, 0.245, 0.24)
    ox = C(0.26, 0.252, 0.242) if not dusty else C(0.36, 0.35, 0.335)
    bcol = mixc(binder, ox, np.clip(0.5 + 0.08 * macro + 0.05 * mid, 0, 1))
    bcol = bcol * (1 + 0.18 * grain)[..., None]
    bcol = mixc(bcol, C(0.27, 0.265, 0.255), 0.45 * tr)                       # polished, lighter tracks
    expo = stone * (1 - coat * (1 - 0.6 * tr))
    col = mixc(bcol, scol * (1 + 0.1 * grain)[..., None], expo)
    col = mixc(col, scol_m * (1 + 0.1 * grain)[..., None], stone_m * (0.55 + 0.3 * tr))
    spk = g.noise(1.0 * g.px, 2.5 * g.px, seed + 9, beta=0.0)
    col = mixc(col, C(0.55, 0.53, 0.49), 0.35 * smoothstep(1.8, 2.6, spk))    # sand / fines
    h = 0.0011 * dome * (0.5 + 0.5 * (1 - coat)) + 0.0004 * dome_m + 0.00012 * grain - 0.0015 * tr
    sm = 0.13 + 0.06 * expo + 0.13 * tr

    # oil: soaked centre band + drips
    dn = g.noise(0.008, 0.15, seed + 10, beta=2.0)
    oil = smoothstep(1.4, 2.2, dn + 1.0 * ob - 0.3) * (0.35 if dusty else 1.0)
    col = col * (1 - (0.10 if not dusty else 0.05) * ob)[..., None]
    col = mixc(col, C(0.07, 0.066, 0.062), 0.7 * oil)
    sm = sm + 0.35 * oil + 0.05 * ob

    # cracks: block / alligator network in places + longitudinal joint crack + sealed transverse crack
    jag = (g.noise(0.003, 0.02, seed + 25), g.noise(0.003, 0.02, seed + 26))
    cw = (g.noise(0.05, 0.5, seed + 11) * 0.02 + jag[0] * 0.0015, g.noise(0.05, 0.5, seed + 12) * 0.02 + jag[1] * 0.0015)
    ccell = 0.24 if not dusty else 0.2
    c1, c2, _, _ = g.worley(ccell, seed + 13, cw)
    edge_m = (c2 - c1) * ccell
    region = smoothstep(-0.2, 0.6, g.noise(0.4, 2.0, seed + 14, beta=2.5) + (0.4 if dusty else 0.0) + 0.35 * tr)
    cwid = 0.0026 + 0.0016 * smoothstep(-1, 1, g.noise(0.05, 0.5, seed + 15))
    crack = smoothstep(cwid * 1.6, cwid * 0.5, edge_m) * region
    yl = 0.02 + 0.012 * g.noise(0.05, 2.0, seed + 16)
    dyl = np.mod(Y - yl + T / 2, T) - T / 2
    crack = np.maximum(crack, smoothstep(0.0032, 0.0011, np.abs(dyl)) * smoothstep(-1.2, -0.2, g.noise(0.1, 2, seed + 17)))
    ravel = smoothstep(0.014, 0.003, np.minimum(edge_m / np.maximum(region, 0.05), np.abs(dyl))) * 0.6
    col = mixc(col, C(0.05, 0.048, 0.046), 0.92 * crack)
    col = col * (1 - 0.18 * ravel * (1 - crack))[..., None]           # grime packed along the crack edges
    h = h - 0.0035 * crack - 0.0004 * ravel
    sm = sm - 0.05 * crack
    # rectangular repair patches (darker, newer asphalt, black sealed cut edges) - kept subtle so the 3.5 m
    # repeat doesn't read as a grid; use the RepairPatch decal for strong ones
    patches = [(1.4, 3.08, 1.05, 0.24, 0.002, 0.30),        # long utility-trench reinstatement near the lane edge
               (3.2, 1.25, 0.36, 0.30, -0.0015, 0.36)]      # small pothole repair
    if dusty:
        patches = [(1.25, 2.45, 0.45, 0.35, -0.0015, 0.2)]
    pn = g.noise(0.003, 0.05, seed + 20)
    for (pcx, pcy, hw, hh_, poff, strength) in patches:
        dxp = np.mod(X - pcx + T / 2, T) - T / 2
        dyp = np.mod(Y - pcy + T / 2, T) - T / 2
        sdist = np.maximum(np.abs(dxp) - hw, np.abs(dyp) - hh_) + 0.0025 * pn
        ins = smoothstep(0.001, -0.001, sdist)
        newc = mixc(C(0.085, 0.084, 0.085) * (1 + 0.15 * grain)[..., None], scol_m * 0.8, 0.35 * stone_m)
        newc = mixc(newc, scol * 0.75, 0.3 * stone)
        col = mixc(col, newc, ins * strength)
        h = h * (1 - ins) + (poff + 0.0006 * dome_m + 0.0002 * grain) * ins
        sm = sm * (1 - ins) + 0.2 * ins
        bw = 0.006 + 0.006 * smoothstep(-1, 1.5, g.noise(0.02, 0.3, seed + 21))
        tar = smoothstep(bw, bw - 0.003, np.abs(sdist)) * strength
        col = mixc(col, C(0.05, 0.05, 0.052), 0.8 * tar)
        h = h + 0.0006 * tar
        sm = sm + 0.3 * tar

    # dust: pale in the cavities and between the tracks, more at the lane edges
    edge_prox = smoothstep(0.16, 0.0, np.minimum(v, 1 - v))
    dmac = g.noise(0.2, 1.2, seed + 22, beta=2.5)
    dfine = g.noise(0.006, 0.08, seed + 24, beta=1.5)
    cav = cavity(g, h, 0.0025, 0.0007)
    if dusty:
        streak = g.noise(0.01, 0.8, seed + 23, beta=2.0, stretch=(9.0, 1.0))
        dust = np.clip(0.36 + 0.035 * dmac + 0.06 * streak + 0.05 * dfine + 0.22 * cav + 0.12 * edge_prox - 0.08 * tr,
                       0, 0.92)
        dcol = C(0.745, 0.685, 0.585)
    else:
        dust = np.clip(0.17 + 0.035 * dmac + 0.05 * dfine + 0.22 * cav + 0.14 * edge_prox + 0.04 * (1 - tr)
                       - 0.05 * ob, 0, 0.85)
        dcol = C(0.69, 0.635, 0.545)
    dust = dust * (1 - 0.85 * crack)                                  # cracks stay dark (dirt, not pale dust)
    col = mixc(col, dcol * (1 + 0.06 * grain)[..., None], dust)
    col = col * (1 - 0.25 * cavity(g, h, 0.006, 0.003))[..., None]
    sm = np.clip(sm - 0.1 * dust, 0.03, 0.75)
    info = finish(g, col, sm, h, name, out_dir, normal_strength=1.0)
    if dusty:
        desc = ("Sun-bleached, sand-blown asphalt for the Cairo-Ismailia desert road and outskirts: lighter binder, "
                "wind streaks of sand, more block cracking, one faint patch.")
    else:
        desc = ("Aged Cairo asphalt, one tile = one 3.5 m lane (U along the road, V across): visible aggregate, "
                "lighter polished wheel tracks at V 0.27 / 0.73, oil drips along the lane centre, block / alligator "
                "crack networks, a longitudinal joint crack at the lane edge (V 0), two darker rectangular repair "
                "patches with sealed edges, pale dust in the texture and at the lane edges.")
    info.update(tile_m=[T, T], description=desc, smoothness=round(float(sm.mean()), 2),
                uv_layout="U along the road, V across it; V 0..1 = one 3.5 m lane, wheel tracks at V 0.27 and 0.73")
    return info


# ============================================================== 4. KERB
KERB_PROFILE = {"face": [0.0, 0.25], "arris": [0.25, 0.29], "top": [0.29, 0.50]}


def tex_kerb(N, out_dir, variant="BW", seed=4100):
    W, Hh = N, N // 4
    g = Grid(W, Hh, 2.0, 0.5)
    X = g.X()
    Sp = 0.5 - g.Y()                                  # profile distance from road level (m), 0 at the image bottom
    r = np.random.default_rng(seed)
    face = smoothstep(0.252, 0.248, Sp)
    top = smoothstep(0.288, 0.292, Sp)
    arris = np.exp(-((Sp - 0.27) / 0.016) ** 2)
    grain = g.noise(1.2 * g.px, 5 * g.px, seed + 1, beta=1.0)
    mott = g.noise(0.01, 0.4, seed + 2, beta=2.2)
    spk = g.noise(1.0 * g.px, 3 * g.px, seed + 3, beta=0.0)
    concrete = C(0.565, 0.555, 0.525) * (1 + 0.05 * grain + 0.06 * mott)[..., None]
    concrete = concrete * (1 - 0.3 * smoothstep(-2.0, -2.7, spk))[..., None]
    concrete = mixc(concrete, C(0.72, 0.70, 0.66), 0.4 * smoothstep(1.9, 2.5, spk))
    stone_id = np.mod(np.floor(X / 1.0), 2)
    concrete = concrete * (1 + 0.03 * (stone_id - 0.5))[..., None]
    h = 0.00015 * grain - 0.0003 * smoothstep(-2.0, -2.7, spk)

    # concrete spalls along the arris and at the joints
    spn = g.noise(0.008, 0.12, seed + 4)
    dj = np.abs(np.mod(X + 0.5, 1.0) - 0.5)
    spall_zone = np.exp(-((Sp - 0.27) / 0.03) ** 2) + 0.8 * smoothstep(0.05, 0.0, dj)
    spall = smoothstep(1.35, 1.6, spn + 0.9 * spall_zone - 0.4)
    h = h - 0.005 * spall + 0.0008 * grain * spall
    joint = smoothstep(0.0045, 0.0025, dj)
    h = h - 0.005 * joint

    # paint
    paints = {"white": C(0.87, 0.86, 0.81), "black": C(0.095, 0.095, 0.095), "yellow": C(0.88, 0.665, 0.11)}
    if variant == "BW":
        A, B, OLD = paints["black"], paints["white"], paints["yellow"] * 0.95
    else:
        A, B, OLD = paints["yellow"], paints["black"], paints["white"] * 0.92
    xs = X + 0.006 * g.noise(0.008, 0.12, seed + 5)
    sid = np.mod(np.floor(xs / 1.0), 2)
    pcol = mixc(np.broadcast_to(A, X.shape + (3,)), np.broadcast_to(B, X.shape + (3,)), sid)
    old_col = mixc(np.broadcast_to(OLD, X.shape + (3,)), np.broadcast_to(A * 0.9 + 0.05, X.shape + (3,)), sid)
    cn = g.noise(0.015, 0.3, seed + 6, beta=2.2) + 0.3 * g.noise(0.003, 0.03, seed + 13, beta=1.4)
    traffic = g.noise(0.01, 0.5, seed + 7, beta=2.0, stretch=(4.0, 1.0))
    bottom = smoothstep(0.075, 0.02, Sp)
    wear = 1.6 * arris + 1.3 * bottom + top * (0.75 + 0.4 * traffic) + 0.7 * joint
    cov_new = smoothstep(-0.04, 0.04, cn + 1.5 - wear) * (1 - spall)
    cov_old = smoothstep(-0.04, 0.04, cn + 2.1 - wear) * (1 - spall) * (1 - cov_new)
    pfade = 0.93 + 0.07 * g.noise(0.05, 0.6, seed + 8)
    pc = mixc(concrete, old_col * pfade[..., None], cov_old * 0.9)
    pc = mixc(pc, pcol * (1 + 0.04 * grain)[..., None] * pfade[..., None], cov_new)
    h = h + 0.00035 * cov_new + 0.0002 * cov_old
    sm = 0.12 + 0.18 * cov_new + 0.08 * cov_old
    col = pc
    col = mixc(col, C(0.33, 0.31, 0.28) * (1 + 0.1 * grain)[..., None], 0.9 * joint)

    # dirt: tyre scuffs and grime low on the face, sand at the very bottom, dust everywhere (more on top)
    scuff = smoothstep(0.6, 1.6, g.noise(0.01, 0.6, seed + 9, beta=2.0, stretch=(8.0, 1.0))) * band(Sp, 0.09, 0.07, 0.6)
    col = mixc(col, C(0.07, 0.07, 0.07), 0.65 * scuff)
    grime = smoothstep(0.12, 0.0, Sp) * (0.55 + 0.25 * g.noise(0.02, 0.4, seed + 10))
    col = mixc(col, C(0.30, 0.27, 0.23), np.clip(grime, 0, 1) * 0.7)
    sandb = smoothstep(0.045, 0.0, Sp + 0.012 * g.noise(0.02, 0.5, seed + 11))
    col = mixc(col, C(0.70, 0.62, 0.48) * (1 + 0.1 * grain)[..., None], sandb)
    h = h + 0.002 * sandb
    dmac = g.noise(0.05, 0.6, seed + 12, beta=2.2)
    cav = cavity(g, h, 0.003, 0.003)
    dust = np.clip(0.12 + 0.20 * top + 0.05 * dmac + 0.35 * cav + 0.10 * arris + 0.12 * smoothstep(0.15, 0.04, Sp), 0, 0.9)
    col = mixc(col, C(0.74, 0.67, 0.56) * (1 + 0.05 * grain)[..., None], dust * (1 - 0.3 * cov_new * face))
    col = col * (1 - 0.25 * cavity(g, h, 0.006, 0.005))[..., None]
    sm = np.clip(sm - 0.1 * dust + 0.05 * scuff, 0.03, 0.6)
    name = "Kerb_Painted_" + variant
    info = finish(g, col, sm, h, name, out_dir, normal_strength=1.2)
    stripes = "black / white" if variant == "BW" else "yellow / black"
    info.update(tile_m=[2.0, 0.5], description="Painted concrete kerb, %s, 1 m stripes along U (one 2 m repeat), "
                "chipped paint showing an older layer and bare concrete, spalled arris, tyre scuffs, sand at the "
                "bottom, dust on top. Tiles along U only." % stripes,
                smoothness=round(float(sm.mean()), 2),
                uv_layout={"U": "along the kerb, 1.0 = 2 m (stripe change at U 0 and 0.5)",
                           "V": "profile from road level: face V 0.00-0.50 (0-25 cm, bottom ~5 cm usually below the "
                                "asphalt), rounded arris V 0.50-0.58 (25-29 cm), top V 0.58-1.00 (29-50 cm, 21 cm wide)",
                           "profile_m": KERB_PROFILE})
    return info


# ============================================================== 5. DECALS
DECALS = [
    # name, world size (x, y) metres, suggested smoothness, note
    ("Manhole_Round", (1.0, 1.0), 0.45, "cast-iron sewer cover, 62 cm, geometric pattern, concrete collar"),
    ("DrainGrate_Square", (0.7, 0.7), 0.35, "50 cm cast-iron gully grate with slots, concrete collar"),
    ("RepairPatch_Asphalt", (1.6, 1.2), 0.25, "1.4 x 1.0 m newer asphalt patch with sealed cut edges"),
    ("CrackCluster", (1.5, 1.5), 0.15, "branching cracks + small alligator area"),
    ("OilStain", (0.8, 0.8), 0.55, "parked-car oil drip"),
    ("Stain_Large_OilWater", (2.5, 2.5), 0.4, "big wet / oily stain with tide line"),
    ("SandDrift_Kerb", (3.0, 0.6), 0.05, "sand drift strip, +V edge goes against the kerb, ends fade so strips chain"),
    ("DustSandPatch", (2.5, 2.5), 0.05, "soft patch of pale dust / sand"),
    ("ZebraBar_Worn", (0.5, 3.0), 0.3, "one worn white zebra bar 45 x 285 cm; long axis = V"),
    ("LaneArrow_Straight", (1.0, 4.0), 0.3, "worn white straight arrow, points +V"),
    ("LaneArrow_Turn", (1.2, 4.0), 0.3, "worn white right-turn arrow (flip U for left), shaft along +V"),
    ("TyreSkidMarks", (2.0, 6.0), 0.3, "two rubber skid streaks along V, 1.5 m apart"),
    ("Litter_PaperScraps", (1.5, 1.5), 0.15, "paper scraps, wrappers, cigarette butts, bottle caps"),
    ("FallenLeaves", (1.5, 1.5), 0.15, "dry ficus leaves"),
    ("BrokenPaving_Patch", (1.2, 1.2), 0.1, "broken pavement: shards, gaps, exposed soil"),
    ("UtilityCover_SquareLid", (0.7, 0.7), 0.3, "60 cm concrete service slab with a small square cast-iron lid"),
]


def cover(fn, X, Y, g):
    """2x2 supersampled coverage of a boolean shape function fn(X, Y)."""
    acc = np.zeros(X.shape, F32)
    for ox in (-0.25, 0.25):
        for oy in (-0.25, 0.25):
            acc += fn(X + ox * g.px, Y + oy * g.py).astype(F32)
    return acc * 0.25


def over(dst, src_rgb, src_a, src_h=None, h_lift=0.0):
    rgb, a, h = dst
    out_a = src_a + a * (1 - src_a)
    w_src = src_a / np.maximum(out_a, 1e-6)
    rgb = rgb + (src_rgb - rgb) * w_src[..., None]
    if src_h is not None:
        h = np.where(src_a > 0.4, np.maximum(h, src_h + h_lift), h)
    return rgb, out_a, h


def paint_wear(g, X, Y, seed, amount=0.5):
    """Paint coverage multiplier 0..1 (worn / cracked road paint)."""
    n = g.noise(0.01, 0.25, seed, beta=2.2) + 0.35 * g.noise(0.003, 0.03, seed + 5, beta=1.2)
    n2 = g.noise(0.1, 1.5, seed + 1, beta=2.5)
    keep = smoothstep(-0.06, 0.08, n + 1.7 - amount * (2.2 + 1.2 * n2))
    c1, c2, _, _ = g.worley(0.18, seed + 2, (g.noise(0.01, 0.2, seed + 3) * 0.02, g.noise(0.01, 0.2, seed + 4) * 0.02))
    cr = smoothstep(0.004, 0.0012, (c2 - c1) * 0.18) * smoothstep(0.2, 0.9, n2 + 0.3)
    return keep * (1 - cr), cr


def dec_manhole(g, X, Y, r, s):
    R, th = np.hypot(X, Y), np.arctan2(Y, X)
    n1 = g.noise(0.003, 0.06, s)
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 1, beta=0.8)
    Rc = 0.31
    rim = smoothstep(0.281, 0.286, R) * smoothstep(Rc - 0.001, Rc - 0.005, R)
    ring1 = band(R, 0.196, 0.0075)
    ring2 = band(R, 0.094, 0.007)
    a = th * 16 / (2 * math.pi)
    da = np.abs(a - np.round(a)) * (2 * math.pi / 16) * R
    rib = smoothstep(0.0062, 0.004, da) * ((R > 0.1) & (R < 0.283))
    sp = 0.026
    qx, qy = (X + Y) / sp, (X - Y) / sp
    fx, fy = qx - np.round(qx), qy - np.round(qy)
    stud = smoothstep(0.27, 0.19, np.maximum(np.abs(fx), np.abs(fy))) * (((R > 0.209) & (R < 0.27)) | ((R > 0.108) & (R < 0.181)))
    stud = stud * smoothstep(0.004, 0.009, da)
    m = np.maximum(np.abs(X), np.abs(Y))
    cen = (np.mod(m / 0.017, 1.0) < 0.5) * (R < 0.083) + band(R, 0.0, 0.012)
    raised = np.clip(np.maximum.reduce([rim, ring1, ring2, rib, stud, np.clip(cen, 0, 1)]), 0, 1)
    slot = np.zeros_like(R)
    for sx in (-0.235, 0.235):
        slot = np.maximum(slot, smoothstep(0.004, 0.0, np.maximum(np.abs(X - sx) - 0.016, np.abs(Y) - 0.0055)))
    gap = band(R, Rc + 0.0025, 0.0028)
    frame = smoothstep(Rc + 0.005, Rc + 0.007, R) * smoothstep(0.37, 0.366, R)
    collar_r = 0.44 + 0.025 * g.noise(0.03, 0.4, s + 2)
    collar = smoothstep(0.364, 0.37, R)
    alpha = smoothstep(collar_r + 0.03, collar_r - 0.02, R)
    iron = C(0.165, 0.155, 0.145) * (1 + 0.15 * grain)[..., None]
    rust = C(0.34, 0.205, 0.12) * (1 + 0.2 * n1)[..., None]
    cav_iron = (1 - raised) * (R < Rc)
    col = mixc(iron, rust, np.clip(0.35 * cav_iron * smoothstep(-0.5, 1.0, n1) + 0.25 * frame * smoothstep(0.3, 1.5, n1), 0, 1))
    col = mixc(col, C(0.62, 0.55, 0.45), 0.45 * cav_iron * smoothstep(0.0, 1.5, g.noise(0.01, 0.15, s + 3)))
    col = mixc(col, C(0.38, 0.37, 0.355) * (1 + 0.1 * grain)[..., None], raised * (R < Rc) * 0.85)
    col = mixc(col, C(0.02, 0.02, 0.02), np.maximum(gap, slot))
    conc = C(0.50, 0.49, 0.46) * (1 + 0.06 * grain + 0.06 * n1)[..., None]
    cracks = np.zeros_like(R)
    for k_ in range(5):
        a0 = r.random() * 6.28
        pts = walk(r, 0.37 * math.cos(a0), 0.37 * math.sin(a0), a0, 10, 0.012, 0.3)
        cracks = np.maximum(cracks, smoothstep(0.0018, 0.0005, seg_dist(X, Y, pts)))
    conc = mixc(conc, C(0.12, 0.11, 0.1), cracks)
    conc = mixc(conc, C(0.70, 0.64, 0.53), 0.35 * smoothstep(-0.5, 1.5, n1))
    col = mixc(col, conc, collar)
    hgt = 0.003 * raised * (R < Rc) - 0.02 * np.maximum(gap, slot) + 0.001 * frame - 0.002 * collar - 0.002 * cracks * collar
    hgt = hgt + 0.00015 * grain
    smo = 0.3 + 0.3 * raised * (R < Rc) - 0.15 * collar
    return col, alpha, hgt, smo


def dec_grate(g, X, Y, r, s):
    m = np.maximum(np.abs(X), np.abs(Y))
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 1, beta=0.8)
    n1 = g.noise(0.004, 0.08, s)
    inner = m < 0.215
    frame = (m >= 0.215) & (m < 0.255)
    fx = np.mod((X + 0.215) / 0.043, 1.0)
    slot = inner & (fx > 0.42) & (np.abs(Y) > 0.012) & (np.abs(np.abs(Y) - 0.11) > 0.009)
    slot = cover(lambda x, y: (np.maximum(np.abs(x), np.abs(y)) < 0.215) & (np.mod((x + 0.215) / 0.043, 1.0) > 0.42)
                 & (np.abs(y) > 0.012) & (np.abs(np.abs(y) - 0.11) > 0.009), X, Y, g)
    deb = smoothstep(0.3, 1.2, g.noise(0.01, 0.2, s + 2) + 0.6 * smoothstep(0.0, -0.2, Y))
    iron = C(0.17, 0.16, 0.15) * (1 + 0.15 * grain)[..., None]
    col = mixc(iron, C(0.33, 0.21, 0.13), 0.4 * smoothstep(0.0, 1.5, n1))
    col = mixc(col, C(0.36, 0.35, 0.33), 0.5 * inner * (1 - slot))
    void = mixc(np.broadcast_to(C(0.02, 0.018, 0.016), X.shape + (3,)), C(0.50, 0.43, 0.32), 0.8 * deb)
    col = mixc(col, void, slot)
    conc = C(0.50, 0.49, 0.46) * (1 + 0.06 * grain + 0.06 * n1)[..., None]
    conc = mixc(conc, C(0.70, 0.63, 0.52), 0.4 * smoothstep(-0.5, 1.5, n1))
    coll = smoothstep(0.253, 0.258, m)
    col = mixc(col, conc, coll)
    edge = 0.31 + 0.015 * g.noise(0.02, 0.3, s + 3)
    alpha = smoothstep(edge + 0.02, edge - 0.015, m)
    hgt = -0.025 * slot * (1 - 0.5 * deb) + 0.001 * frame - 0.002 * coll + 0.00015 * grain
    smo = 0.32 - 0.1 * coll - 0.2 * slot
    return col, alpha, hgt, smo


def asphalt_fill(g, X, Y, r, s, dark=0.09):
    wx = g.noise(0.002, 0.03, s + 7) * 0.003
    F1, _, ID, nc = g.worley(0.013, s + 8, (wx, wx * 0.7))
    rad = (0.3 + 0.15 * r.random(nc)).astype(F32)[ID]
    st = smoothstep(rad, rad - 0.1, F1) * (r.random(nc) < 0.7).astype(F32)[ID]
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 9, beta=0.8)
    pal = np.array([[0.40, 0.39, 0.37], [0.47, 0.43, 0.37], [0.24, 0.24, 0.24]], F32)
    sc = pal[r.choice(3, nc)][ID]
    col = mixc(C(dark, dark, dark * 1.02) * (1 + 0.2 * grain)[..., None], sc, 0.65 * st)
    spk = g.noise(1.0 * g.px, 2.5 * g.px, s + 10, beta=0.0)
    col = mixc(col, C(0.52, 0.50, 0.46), 0.4 * smoothstep(1.6, 2.4, spk))
    return col, st, grain


def dec_patch(g, X, Y, r, s):
    pn = g.noise(0.003, 0.06, s)
    sd = np.maximum(np.abs(X) - 0.70, np.abs(Y) - 0.50) + 0.003 * pn
    col, st, grain = asphalt_fill(g, X, Y, r, s, 0.20)
    col = mixc(col, C(0.60, 0.55, 0.47), 0.14 + 0.08 * smoothstep(0.0, 1.5, g.noise(0.1, 1.0, s + 1)))
    bw = 0.011 + 0.009 * smoothstep(-1, 1.5, g.noise(0.02, 0.3, s + 2))
    tar = smoothstep(bw, bw - 0.004, np.abs(sd))
    col = mixc(col, C(0.035, 0.035, 0.037), 0.92 * tar)
    ins = smoothstep(0.001, -0.001, sd)
    alpha = np.maximum(ins, tar * 0.95)
    spill = smoothstep(0.035, 0.0, sd) * smoothstep(0.6, 1.4, g.noise(0.01, 0.12, s + 3)) * 0.6
    alpha = np.maximum(alpha, spill)
    col = mixc(col, C(0.04, 0.04, 0.04), spill * (1 - ins))
    hgt = 0.0015 * ins + 0.0004 * st * ins + 0.0007 * tar + 0.00015 * grain
    smo = 0.22 + 0.25 * tar
    return col, alpha, hgt, smo


def dec_cracks(g, X, Y, r, s):
    R = np.hypot(X, Y)
    d = np.full(X.shape, 9.0, F32)
    dthin = np.full(X.shape, 9.0, F32)
    for k_ in range(4):
        a0 = r.random() * 6.28
        pts = walk(r, r.normal(0, 0.05), r.normal(0, 0.05), a0, 26, 0.024, 0.28)
        d = np.minimum(d, seg_dist(X, Y, pts))
        for b_ in range(3):
            p = pts[r.integers(4, len(pts) - 2)]
            br = walk(r, p[0], p[1], a0 + r.choice([-1, 1]) * r.uniform(0.6, 1.3), int(r.integers(6, 14)), 0.018, 0.35)
            dthin = np.minimum(dthin, seg_dist(X, Y, br))
    c1, c2, _, _ = g.worley(0.10, s + 1, (g.noise(0.01, 0.2, s + 2) * 0.012, g.noise(0.01, 0.2, s + 3) * 0.012))
    ag = smoothstep(0.0045, 0.0015, (c2 - c1) * 0.1) * smoothstep(0.30, 0.12, R + 0.06 * g.noise(0.05, 0.5, s + 4))
    crack = np.maximum.reduce([smoothstep(0.0055, 0.002, d), smoothstep(0.0035, 0.0012, dthin), ag])
    halo = smoothstep(0.016, 0.002, np.minimum(d, dthin)) * 0.5 + 0.3 * smoothstep(0.32, 0.1, R)
    fade = smoothstep(0.74, 0.55, R)
    col = mixc(np.broadcast_to(C(0.52, 0.48, 0.41), X.shape + (3,)), C(0.045, 0.043, 0.04), crack)
    alpha = np.clip(np.maximum(crack, halo * 0.35), 0, 1) * fade
    hgt = -0.004 * crack - 0.0004 * halo
    return col, alpha, hgt, 0.12 + 0.0 * R


def blob_radius(g, th, s, base, amp):
    n = g.noise(0.02, 0.5, s, beta=2.5)
    return base * (1 + amp * n)


def dec_oil(g, X, Y, r, s):
    R = np.hypot(X, Y)
    rr = R / (0.24 * (1 + 0.22 * g.noise(0.04, 0.6, s, beta=2.5)))
    core = smoothstep(1.0, 0.7, rr)
    rim = band(rr, 0.97, 0.06, 0.6)
    drops = smoothstep(1.6, 2.2, g.noise(0.01, 0.08, s + 1)) * smoothstep(1.6, 1.0, rr)
    inner = g.noise(0.01, 0.2, s + 2)
    col = mixc(np.broadcast_to(C(0.075, 0.068, 0.06), X.shape + (3,)), C(0.035, 0.032, 0.03), smoothstep(-0.5, 1.0, inner))
    col = mixc(col, C(0.11, 0.10, 0.085), 0.4 * smoothstep(0.3, 0.9, rr))
    alpha = np.clip(core * (0.72 + 0.12 * inner) + 0.25 * rim + 0.6 * drops, 0, 0.95)
    smo = 0.35 + 0.35 * core
    return col, alpha, 0.0 * R, smo


def dec_bigstain(g, X, Y, r, s):
    f = np.zeros(X.shape, F32)
    for k_ in range(5):
        cx, cy = r.normal(0, 0.3), r.normal(0, 0.3)
        sg = r.uniform(0.25, 0.45)
        f += np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / (2 * sg * sg)) * r.uniform(0.6, 1.0)
    f = f + 0.18 * g.noise(0.03, 0.8, s, beta=2.5)
    f = f * smoothstep(1.25, 0.9, np.hypot(X, Y))
    core = smoothstep(0.42, 0.55, f)
    tide = band(f, 0.44, 0.03, 0.7)
    salt = band(f, 0.36, 0.06, 0.7) * (1 - core)
    inner = g.noise(0.02, 0.5, s + 1)
    col = mixc(np.broadcast_to(C(0.11, 0.10, 0.09), X.shape + (3,)), C(0.06, 0.055, 0.05), smoothstep(0.0, 1.5, inner) * core)
    col = mixc(col, C(0.05, 0.045, 0.04), tide)
    col = mixc(col, C(0.72, 0.67, 0.58), salt)
    alpha = np.clip(core * (0.45 + 0.1 * inner) + 0.3 * tide + 0.35 * salt, 0, 0.9)
    smo = 0.18 + 0.35 * core * smoothstep(0.0, 1.0, inner)
    return col, alpha, 0.0 * f, smo


def dec_sand(g, X, Y, r, s):
    dk = 0.3 - Y                                         # distance from the kerb edge (+Y)
    lob = g.noise(0.15, 1.5, s, beta=2.5)[g.h // 2][None, :]          # reach varies along the kerb only
    reach = 0.22 + 0.07 * lob + 0.02 * g.noise(0.03, 0.2, s + 7)
    thick = np.clip(1 - dk / np.maximum(reach, 0.05), 0, 1) ** 1.3
    scat = smoothstep(0.9, 1.8, g.noise(0.03, 0.25, s + 1)) * smoothstep(0.5, 0.2, dk) * 0.5
    thick = np.maximum(thick, scat)
    endf = smoothstep(1.5, 1.1, np.abs(X) + 0.10 * g.noise(0.05, 0.6, s + 2))
    thick = thick * endf
    rip = np.sin((dk + 0.008 * g.noise(0.02, 0.4, s + 3)) / 0.035 * 2 * math.pi + 0.6 * g.noise(0.1, 1.0, s + 4))
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 5, beta=0.5)
    spk = g.noise(1.0 * g.px, 3 * g.px, s + 6, beta=0.0)
    col = C(0.74, 0.66, 0.53) * (1 + 0.06 * grain + 0.035 * rip * thick)[..., None]
    col = mixc(col, C(0.45, 0.40, 0.33), 0.5 * smoothstep(1.9, 2.4, spk))
    col = mixc(col, C(0.64, 0.58, 0.48), 0.4 * smoothstep(0.25, 0.0, thick))
    alpha = smoothstep(0.0, 0.35, thick) * (0.88 + 0.12 * grain)
    hgt = 0.022 * thick + 0.0012 * rip * thick
    return col, np.clip(alpha, 0, 1), hgt, 0.05 + 0.0 * X


def dec_dust(g, X, Y, r, s):
    R = np.hypot(X, Y)
    rr = R / (1.0 * (1 + 0.3 * g.noise(0.05, 1.0, s, beta=2.5)))
    blob = smoothstep(1.0, 0.25, rr)
    n2 = g.noise(0.02, 0.6, s + 1, beta=2.0)
    streak = g.noise(0.01, 0.8, s + 2, beta=2.0, stretch=(1.0, 6.0))
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 3, beta=0.5)
    col = C(0.74, 0.67, 0.555) * (1 + 0.05 * grain + 0.03 * n2)[..., None]
    alpha = np.clip(blob * (0.55 + 0.2 * n2 + 0.12 * streak), 0, 0.85)
    return col, alpha, 0.0008 * blob, 0.04 + 0.0 * X


def road_paint(g, X, Y, r, s, inside_fn, wear_amt=0.5):
    cov = cover(inside_fn, X, Y, g)
    keep, cr = paint_wear(g, X, Y, s, wear_amt)
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 10, beta=0.5)
    dirt = g.noise(0.03, 0.8, s + 11, beta=2.2)
    col = C(0.87, 0.865, 0.83) * (1 + 0.04 * grain)[..., None]
    col = mixc(col, C(0.70, 0.66, 0.58), np.clip(0.2 + 0.15 * dirt, 0, 0.6))
    col = mixc(col, C(0.35, 0.34, 0.33), 0.2 * smoothstep(0.6, 1.8, g.noise(0.02, 0.6, s + 12, stretch=(1, 6))))
    alpha = cov * keep * (0.9 + 0.1 * grain)
    hgt = 0.0012 * cov * keep
    return col, np.clip(alpha, 0, 1), hgt, 0.28 + 0.0 * X


def dec_zebra(g, X, Y, r, s):
    return road_paint(g, X, Y, r, s, lambda x, y: (np.abs(x) < 0.225) & (np.abs(y) < 1.425), 0.45)


def dec_arrow(g, X, Y, r, s):
    def fn(x, y):
        shaft = (np.abs(x) < 0.075) & (y > -1.85) & (y < 0.56)
        head = (y >= 0.55) & (y <= 1.85) & (np.abs(x) <= 0.42 * (1.85 - y) / 1.30)
        return shaft | head
    return road_paint(g, X, Y, r, s, fn, 0.5)


def dec_arrow_turn(g, X, Y, r, s):
    def fn(x, y):
        shaft = (np.abs(x + 0.30) < 0.075) & (y > -1.85) & (y < 0.01)
        rr = np.hypot(x - 0.10, y)
        arc = (np.abs(rr - 0.40) < 0.075) & (x <= 0.105) & (y >= 0.0)
        head = (x >= 0.10) & (x <= 0.56) & (np.abs(y - 0.40) <= 0.31 * (0.56 - x) / 0.46)
        return shaft | arc | head
    return road_paint(g, X, Y, r, s, fn, 0.5)


def dec_skid(g, X, Y, r, s):
    streak = g.noise(0.005, 1.2, s, beta=1.6, stretch=(1.0, 14.0))
    a_all = np.zeros(X.shape, F32)
    for side in (-1, 1):
        cxs = side * 0.76 + 0.07 * np.sin((Y + 3) / 6.0 * math.pi * 0.8) + 0.01 * g.noise(0.1, 2, s + 1 + side)
        w = 0.095 + 0.01 * side
        m = smoothstep(w, w - 0.02, np.abs(X - cxs))
        tread = 0.75 + 0.25 * np.sin((X - cxs) / 0.022 * 2 * math.pi)
        a_all = np.maximum(a_all, m * tread)
    ramp = smoothstep(-2.95, -1.6, Y) * smoothstep(2.95, 2.4, Y)
    alpha = np.clip(a_all * ramp * (0.55 + 0.25 * streak), 0, 0.9)
    col = np.broadcast_to(C(0.035, 0.034, 0.036), X.shape + (3,)).copy()
    return col, alpha, 0.0 * X, 0.3 + 0.0 * X


def convex_poly(r, n, rad):
    angs = np.sort(r.random(n) * 2 * math.pi)
    rads = rad * r.uniform(0.6, 1.0, n)
    return np.stack([np.cos(angs) * rads, np.sin(angs) * rads], 1)


def in_convex(px, py, poly):
    ins = np.ones(px.shape, bool)
    for k_ in range(len(poly)):
        x0, y0 = poly[k_]
        x1, y1 = poly[(k_ + 1) % len(poly)]
        ins &= ((x1 - x0) * (py - y0) - (y1 - y0) * (px - x0)) >= 0
    return ins


def dec_litter(g, X, Y, r, s):
    rgb = np.broadcast_to(C(0.8, 0.78, 0.72), X.shape + (3,)).copy()
    a = np.zeros(X.shape, F32)
    hgt = np.zeros(X.shape, F32)
    crum = g.noise(0.004, 0.04, s, beta=1.5)
    items = []
    for _ in range(18):
        items.append("paper")
    items += ["plastic"] * 4 + ["butt"] * 18 + ["cap"] * 7 + ["wrapper"] * 6
    r.shuffle(items)
    papers = [C(0.89, 0.88, 0.84), C(0.85, 0.81, 0.69), C(0.74, 0.73, 0.70), C(0.56, 0.43, 0.29), C(0.9, 0.9, 0.88)]
    layer_a = np.zeros(X.shape, F32)
    for it in items:
        R = r.uniform(0.15, 0.62) if r.random() < 0.8 else r.uniform(0.0, 0.3)
        ang = r.random() * 6.28
        cx, cy = R * math.cos(ang), R * math.sin(ang)
        rot = r.random() * 6.28
        lx = (X - cx) * math.cos(rot) + (Y - cy) * math.sin(rot)
        ly = -(X - cx) * math.sin(rot) + (Y - cy) * math.cos(rot)
        if it in ("paper", "plastic", "wrapper"):
            size = {"paper": r.uniform(0.035, 0.11), "plastic": r.uniform(0.08, 0.15), "wrapper": r.uniform(0.03, 0.05)}[it]
            poly = convex_poly(r, int(r.integers(4, 7)), size)
            if it == "wrapper":
                poly[:, 0] *= 1.8
            m = cover(lambda x, y: in_convex(x, y, poly), lx, ly, g)
            if it == "paper":
                c = papers[r.integers(len(papers))]
                c = c * (0.86 + 0.14 * crum)[..., None]
                if r.random() < 0.4:  # newsprint-like faint lines
                    c = c * (1 - 0.08 * (np.mod(ly / 0.006, 1.0) < 0.4))[..., None]
                aa = m
            elif it == "plastic":
                c = mixc(np.broadcast_to([C(0.9, 0.9, 0.9), C(0.25, 0.42, 0.7), C(0.15, 0.15, 0.15)][r.integers(3)],
                                         X.shape + (3,)), C(1, 1, 1), 0.2 * smoothstep(0.5, 1.5, crum))
                aa = m * 0.8
            else:
                c = np.broadcast_to([C(0.75, 0.12, 0.10), C(0.9, 0.75, 0.15), C(0.15, 0.35, 0.65)][r.integers(3)],
                                    X.shape + (3,)) * (0.8 + 0.3 * smoothstep(0, 1.5, crum))[..., None]
                aa = m
            hh = 0.002 + 0.002 * crum
        elif it == "butt":
            L_ = 0.012
            dd = np.hypot(np.maximum(np.abs(lx) - L_, 0), ly)
            m = smoothstep(0.0045, 0.003, dd)
            c = mixc(np.broadcast_to(C(0.9, 0.89, 0.85), X.shape + (3,)), C(0.80, 0.55, 0.32), (lx < -0.002).astype(F32))
            c = mixc(c, C(0.25, 0.22, 0.2), (lx > L_ * 0.85).astype(F32))
            aa = m
            hh = 0.004 * np.sqrt(np.clip(1 - (dd / 0.0045) ** 2, 0, 1))
        else:
            rr_ = np.hypot(lx, ly)
            m = smoothstep(0.0145, 0.0125, rr_)
            base = [C(0.62, 0.62, 0.64), C(0.7, 0.12, 0.1), C(0.15, 0.3, 0.6), C(0.85, 0.85, 0.85)][r.integers(4)]
            c = np.broadcast_to(base, X.shape + (3,)) * (0.8 + 0.2 * (np.sin(np.arctan2(ly, lx) * 21) > 0))[..., None]
            aa = m
            hh = 0.003 * m
        layer_a = np.maximum(layer_a, aa)
        rgb, a, hgt = over((rgb, a, hgt), c, aa, hh)
    # soft contact shadow under everything, then the items on top
    sh = np.clip(g.blur(layer_a, 0.006) * 1.3, 0, 1) * 0.35
    a_out = a + sh * (1 - a)
    w = a / np.maximum(a_out, 1e-6)
    rgb = mixc(np.broadcast_to(C(0.12, 0.11, 0.1), X.shape + (3,)), rgb, w)
    return rgb, a_out, hgt, 0.15 + 0.0 * X


def dec_leaves(g, X, Y, r, s):
    rgb = np.broadcast_to(C(0.5, 0.4, 0.25), X.shape + (3,)).copy()
    a = np.zeros(X.shape, F32)
    hgt = np.zeros(X.shape, F32)
    crinkle = g.noise(0.003, 0.03, s, beta=1.2)
    cols = [C(0.42, 0.29, 0.15), C(0.55, 0.42, 0.24), C(0.66, 0.55, 0.26), C(0.36, 0.38, 0.16), C(0.30, 0.20, 0.11),
            C(0.62, 0.50, 0.33)]
    wts = np.array([0.28, 0.22, 0.14, 0.1, 0.12, 0.14])
    layer_a = np.zeros(X.shape, F32)
    for k_ in range(70):
        R = abs(r.normal(0, 0.28))
        if R > 0.62:
            R = r.uniform(0.0, 0.6)
        ang = r.random() * 6.28
        cx, cy = R * math.cos(ang), R * math.sin(ang)
        rot = r.random() * 6.28
        Lh = r.uniform(0.03, 0.05)
        Wl = Lh * r.uniform(0.38, 0.5)
        lx = (X - cx) * math.cos(rot) + (Y - cy) * math.sin(rot)
        ly = -(X - cx) * math.sin(rot) + (Y - cy) * math.cos(rot)
        tt = np.clip(lx / Lh, -1, 1)
        wprof = Wl * np.sqrt(np.clip(1 - tt * tt, 0, 1)) * (1 - 0.35 * np.clip(tt, 0, 1) ** 2)
        inside = lambda x, y: (np.abs(x) < Lh) & (np.abs(y) < Wl * np.sqrt(np.clip(1 - (x / Lh) ** 2, 0, 1))
                                                    * (1 - 0.35 * np.clip(x / Lh, 0, 1) ** 2))
        m = cover(inside, lx, ly, g)
        petiole = smoothstep(0.0012, 0.0005, np.abs(ly)) * ((lx < -Lh) & (lx > -Lh - 0.012))
        m = np.maximum(m, petiole)
        c = cols[r.choice(len(cols), p=wts / wts.sum())] * r.uniform(0.85, 1.1)
        rel = np.abs(ly) / np.maximum(wprof, 1e-4)
        shade = 0.85 + 0.2 * (1 - rel) + 0.06 * crinkle
        rib = smoothstep(0.0011, 0.0004, np.abs(ly)) * (np.abs(lx) < Lh)
        cc = c * shade[..., None]
        cc = mixc(cc, c * 1.2, 0.5 * rib)
        if r.random() < 0.3:
            cc = mixc(cc, C(0.25, 0.17, 0.09), 0.5 * smoothstep(0.8, 1.8, crinkle))
        hh = 0.003 * (1 - rel ** 2) * r.choice([1, -1]) + 0.004
        layer_a = np.maximum(layer_a, m)
        rgb, a, hgt = over((rgb, a, hgt), cc, m, hh)
    sh = np.clip(g.blur(layer_a, 0.005) * 1.3, 0, 1) * 0.3
    a_out = a + sh * (1 - a)
    rgb = mixc(np.broadcast_to(C(0.12, 0.1, 0.08), X.shape + (3,)), rgb, a / np.maximum(a_out, 1e-6))
    return rgb, a_out, hgt, 0.15 + 0.0 * X


def dec_broken(g, X, Y, r, s):
    R = np.hypot(X, Y)
    bnd = 0.40 * (1 + 0.18 * g.noise(0.08, 0.8, s, beta=2.5))
    region = smoothstep(bnd + 0.003, bnd - 0.003, R)
    F1, F2, ID, nc = g.worley(0.10, s + 1, (g.noise(0.03, 0.3, s + 2) * 0.006, g.noise(0.03, 0.3, s + 3) * 0.006))
    present = (r.random(nc) < 0.68).astype(F32)[ID]
    off = (-0.004 - 0.012 * r.random(nc)).astype(F32)[ID]
    sx_, sy_ = (r.normal(0, 0.03, nc)).astype(F32)[ID], (r.normal(0, 0.03, nc)).astype(F32)[ID]
    tone = (0.88 + 0.22 * r.random(nc)).astype(F32)[ID]
    gapw = (F2 - F1) * 0.10
    gap = smoothstep(0.0065, 0.0035, gapw)
    edge_hi = smoothstep(0.014, 0.007, gapw) * (1 - gap)
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 4, beta=0.8)
    n1 = g.noise(0.01, 0.2, s + 5)
    shard = present * (1 - gap)
    conc = C(0.56, 0.55, 0.52) * (tone * (1 + 0.06 * grain + 0.04 * n1))[..., None]
    conc = mixc(conc, C(0.72, 0.66, 0.56), 0.25 * smoothstep(-0.5, 1.5, n1))
    conc = conc * (1 + 0.12 * edge_hi)[..., None]
    soil = C(0.42, 0.355, 0.27) * (1 + 0.15 * grain)[..., None]
    soil = mixc(soil, C(0.64, 0.60, 0.53), 0.6 * smoothstep(1.6, 2.2, g.noise(1.0 * g.px, 3 * g.px, s + 6, beta=0)))
    soil = mixc(soil, C(0.14, 0.12, 0.10), 0.7 * gap * present)
    col = mixc(soil, conc, shard)
    cracks = np.zeros(X.shape, F32)
    for k_ in range(6):
        a0 = r.random() * 6.28
        pts = walk(r, 0.36 * math.cos(a0), 0.36 * math.sin(a0), a0, 9, 0.015, 0.35)
        cracks = np.maximum(cracks, smoothstep(0.0018, 0.0006, seg_dist(X, Y, pts)))
    outer = smoothstep(0.58, 0.45, R)
    col = mixc(col, C(0.12, 0.11, 0.1), cracks * (1 - region))
    alpha = np.maximum(region, cracks * outer * 0.9)
    alpha = np.maximum(alpha, region * 0 + smoothstep(bnd + 0.03, bnd, R) * 0.4)
    col = mixc(col, C(0.68, 0.62, 0.52), (1 - region) * 0.6)
    hgt = region * (shard * (off + sx_ * X + sy_ * Y + 0.0002 * grain) + (1 - shard) * -0.03) - 0.002 * cracks
    return col, np.clip(alpha, 0, 1), hgt, 0.08 + 0.0 * X


def dec_utility(g, X, Y, r, s):
    m = np.maximum(np.abs(X), np.abs(Y))
    grain = g.noise(1.2 * g.px, 4 * g.px, s + 1, beta=0.8)
    n1 = g.noise(0.008, 0.2, s + 2)
    conc = C(0.53, 0.52, 0.49) * (1 + 0.06 * grain + 0.06 * n1)[..., None]
    conc = mixc(conc, C(0.71, 0.65, 0.54), 0.35 * smoothstep(-0.3, 1.5, g.noise(0.02, 0.3, s + 3)))
    fr = smoothstep(0.283, 0.286, m) * smoothstep(0.301, 0.298, m)
    lx, ly = X - 0.05, Y + 0.03
    ml = np.maximum(np.abs(lx), np.abs(ly))
    lid = ml < 0.1
    lfr = (ml >= 0.1) & (ml < 0.115)
    gap = band(ml, 0.1005, 0.0018)
    q1, q2 = (lx + ly) / 0.018, (lx - ly) / 0.018
    tread = smoothstep(0.32, 0.22, np.maximum(np.abs(q1 - np.round(q1)), np.abs(q2 - np.round(q2)))) * lid
    holes = np.zeros(X.shape, F32)
    for hx in (-0.06, 0.06):
        holes = np.maximum(holes, smoothstep(0.003, 0.0, np.maximum(np.abs(lx - hx) - 0.012, np.abs(ly) - 0.005)))
    eyes = np.zeros(X.shape, F32)
    for ey in (-0.22, 0.22):
        eyes = np.maximum(eyes, smoothstep(0.004, 0.0, np.maximum(np.abs(X) - 0.03, np.abs(Y - ey) - 0.012)))
    iron = C(0.18, 0.17, 0.16) * (1 + 0.15 * grain)[..., None]
    iron = mixc(iron, C(0.35, 0.22, 0.13), 0.45 * smoothstep(0.0, 1.5, n1))
    col = conc
    col = mixc(col, iron, fr)
    col = mixc(col, iron, (lid | lfr).astype(F32))
    col = mixc(col, C(0.37, 0.36, 0.34), 0.8 * tread)
    col = mixc(col, C(0.02, 0.02, 0.02), np.maximum.reduce([gap, holes, eyes]))
    cracks = np.zeros(X.shape, F32)
    for k_ in range(2):
        pts = walk(r, -0.29, r.uniform(-0.2, 0.2), r.normal(0, 0.4), 22, 0.015, 0.25)
        cracks = np.maximum(cracks, smoothstep(0.0016, 0.0005, seg_dist(X, Y, pts)))
    cracks *= (m < 0.283) * (1 - (ml < 0.12))
    col = mixc(col, C(0.12, 0.11, 0.1), cracks)
    cn = (np.abs(X - 0.3) + np.abs(Y - 0.3)) / 0.09 + 0.2 * n1
    corner = smoothstep(1.0, 0.9, cn) * (m < 0.3)
    col = mixc(col, C(0.46, 0.40, 0.31), 0.85 * corner)
    edge = 0.305 + 0.01 * g.noise(0.02, 0.3, s + 4)
    alpha = smoothstep(edge + 0.02, edge - 0.004, m)
    hgt = (0.0015 * tread + 0.0008 * fr - 0.02 * np.maximum.reduce([gap, holes, eyes]) - 0.002 * cracks
           - 0.006 * corner + 0.00015 * grain)
    smo = 0.12 + 0.2 * (lid | lfr) + 0.2 * tread
    return col, alpha, hgt, smo


DECAL_FUNCS = [dec_manhole, dec_grate, dec_patch, dec_cracks, dec_oil, dec_bigstain, dec_sand, dec_dust, dec_zebra,
               dec_arrow, dec_arrow_turn, dec_skid, dec_litter, dec_leaves, dec_broken, dec_utility]


def make_decals(N, out_dir, seed=5100, only=None):
    cs = N // 4
    atlas = np.zeros((N, N, 4), F32)
    natl = np.zeros((N, N, 3), F32)
    natl[..., 0:2] = 0.5
    natl[..., 2] = 1.0
    cells = []
    for idx, ((name, (wx, wy), smv, note), fn) in enumerate(zip(DECALS, DECAL_FUNCS)):
        row, colm = idx // 4, idx % 4
        g = Grid(cs, cs, wx, wy)
        X = g.X() - wx / 2
        Y = wy / 2 - g.Y()
        r = np.random.default_rng(seed + idx * 97)
        t0 = time.time()
        col, a, hgt, smo = fn(g, X, Y, r, seed + idx * 131)
        col = np.broadcast_to(col, X.shape + (3,)).astype(F32)
        a = np.broadcast_to(a, X.shape).astype(F32)
        # keep a few px of empty padding at the cell border (mip-map safe)
        ii = np.arange(cs, dtype=F32)
        border = np.minimum(np.minimum(ii, cs - 1 - ii)[None, :], np.minimum(ii, cs - 1 - ii)[:, None])
        a = a * smoothstep(3.0, 10.0, border)
        # bleed colour into transparent pixels so mips don't fringe dark
        wsum = g.blur(a, 6 * g.px) + 1e-4
        fill = g.blur(col * a[..., None], 6 * g.px) / wsum[..., None]
        wfar = g.blur(a, 30 * g.px) + 1e-4
        fill2 = g.blur(col * a[..., None], 30 * g.px) / wfar[..., None]
        fill = mixc(fill2, fill, smoothstep(0.02, 0.2, wsum))
        col = mixc(fill, col, smoothstep(0.0, 0.05, a))
        hb = g.blur(np.broadcast_to(hgt, X.shape).astype(F32), 0.6 * g.px)
        nrm = to_normal(g, hb, 1.0)
        flat = np.broadcast_to(C(0.5, 0.5, 1.0), nrm.shape)
        nrm = mixc(flat, nrm, smoothstep(0.0, 0.15, a))
        sl = (slice(row * cs, (row + 1) * cs), slice(colm * cs, (colm + 1) * cs))
        atlas[sl[0], sl[1], :3] = col
        atlas[sl[0], sl[1], 3] = a
        natl[sl[0], sl[1]] = nrm
        u0, u1 = colm / 4, (colm + 1) / 4
        v0, v1 = 1 - (row + 1) / 4, 1 - row / 4
        cells.append({"index": idx, "name": name, "grid_rc": [row, colm],
                      "uv_rect": [u0, v0, u1, v1], "uv_scale": [0.25, 0.25], "uv_bias": [u0, v0],
                      "world_size_m": [wx, wy], "smoothness": smv, "note": note})
        print("  decal %-24s %.1fs" % (name, time.time() - t0))
    pa = os.path.join(out_dir, "Street_Decals.png")
    pn = os.path.join(out_dir, "Street_Decals_Normal.png")
    save_png(pa, atlas)
    save_png(pn, natl)
    return {"atlas": os.path.basename(pa), "normal": os.path.basename(pn), "size_px": [N, N], "grid": [4, 4],
            "cells": cells, "_alb": atlas, "_nrm": natl}


# ============================================================== jobs / checks / manifest
JOBS = {
    "Sidewalk_Interlock": lambda N, o: tex_interlock(N, o),
    "Sidewalk_CementTiles": lambda N, o: tex_cement(N, o),
    "Asphalt_Cairo": lambda N, o: tex_asphalt(N, o, dusty=False),
    "Asphalt_Cairo_Dusty": lambda N, o: tex_asphalt(N, o, dusty=True, seed=3300),
    "Kerb_Painted_BW": lambda N, o: tex_kerb(N, o, "BW", seed=4100),
    "Kerb_Painted_YB": lambda N, o: tex_kerb(N, o, "YB", seed=4200),
    "Street_Decals": lambda N, o: make_decals(N, o),
}


def downsample(a, f):
    if f <= 1:
        return a
    h, w = a.shape[0] // f * f, a.shape[1] // f * f
    a = a[:h, :w]
    return a.reshape(h // f, f, w // f, f, -1).mean(axis=(1, 3))


def seam_score(rgb):
    """Ratio of the colour step across the wrap edge to the average step inside (about 1.0 = seamless)."""
    inner_x = np.abs(np.diff(rgb, axis=1)).mean()
    edge_x = np.abs(rgb[:, 0] - rgb[:, -1]).mean()
    inner_y = np.abs(np.diff(rgb, axis=0)).mean()
    edge_y = np.abs(rgb[0] - rgb[-1]).mean()
    return round(float(edge_x / inner_x), 3), round(float(edge_y / inner_y), 3)


def write_checks(name, info, checks_dir):
    alb = info["_alb"]
    rgb = alb[..., :3]
    out = {}
    if name == "Street_Decals":
        bg = np.zeros_like(rgb)
        yy, xx = np.mgrid[0:rgb.shape[0], 0:rgb.shape[1]]
        bg[:] = np.where(((yy // 32 + xx // 32) % 2 == 0)[..., None], 0.32, 0.38)
        comp = rgb * alb[..., 3:4] + bg * (1 - alb[..., 3:4])
        save_png(os.path.join(checks_dir, "check_Street_Decals.png"), downsample(comp, max(1, rgb.shape[0] // 1536)))
        return out
    sx, sy = seam_score(rgb)
    out["seam_ratio_u"], out["seam_ratio_v"] = sx, sy
    reps_y = 1 if name.startswith("Kerb") else 3
    f = max(1, rgb.shape[1] // 512)
    small = downsample(rgb, f)
    tiled = np.tile(small, (reps_y, 3, 1))
    save_png(os.path.join(checks_dir, "check_%s_tiled.png" % name), tiled)
    # full-res crop centred on a tile corner (both seams cross here)
    big = np.tile(rgb, (2, 2, 1))
    h, w = rgb.shape[:2]
    c = 384
    crop = big[max(0, h - c): h + c, w - c: w + c]
    save_png(os.path.join(checks_dir, "check_%s_seamcrop.png" % name), crop)
    nb = np.tile(info["_nrm"], (2, 2, 1))[max(0, h - c): h + c, w - c: w + c]
    save_png(os.path.join(checks_dir, "check_%s_seamcrop_normal.png" % name), nb)
    return out


def run_job(args):
    name, N, out_dir, checks_dir, do_checks = args
    t0 = time.time()
    info = JOBS[name](N, out_dir)
    if do_checks:
        info.update(write_checks(name, info, checks_dir))
    info.pop("_alb", None)
    info.pop("_nrm", None)
    print("DONE %s %.1fs" % (name, time.time() - t0))
    return name, info


def write_manifest(out_dir, results, N):
    path = os.path.join(out_dir, "street_textures.json")
    old = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                old = json.load(fh)
        except Exception:
            old = {}
    textures = {t["name"]: t for t in old.get("textures", [])}
    decals = old.get("decals")
    for name, info in results.items():
        if name == "Street_Decals":
            decals = info
            continue
        tm = info["tile_m"]
        entry = {"name": name}
        entry.update(info)
        entry["unity_tiling_if_uv_in_metres"] = [round(1.0 / tm[0], 5), round(1.0 / tm[1], 5)]
        textures[name] = entry
    order = list(JOBS.keys())
    doc = {
        "generator": "Tools/make_street_textures.py (procedural, numpy only - re-run to rebuild)",
        "folder": "Assets/_Project/Art/Environment/Street",
        "conventions": {
            "albedo": "sRGB PNG. RGB = base colour, ALPHA = per-pixel smoothness (URP Lit: Smoothness Source = Albedo "
                      "Alpha, Smoothness slider 1.0). Import with 'Alpha Is Transparency' OFF.",
            "normal": "PNG, OpenGL convention (+Y / green = up), import as Texture Type 'Normal map'.",
            "tile_m": "real-world size of one texture repeat in metres [U, V]. If the mesh UVs are in metres, set the "
                      "material tiling to unity_tiling_if_uv_in_metres.",
            "smoothness": "mean of the albedo alpha - use it as a flat value if you don't use the alpha channel.",
            "anti_repetition": "texture repeats are 2-3.5 m; break them up at 20 m+ with the decals below and, if "
                               "available, a large-scale (10-30 m) macro colour/brightness variation in the shader.",
            "decal_uv": "uv_rect = [u_min, v_min, u_max, v_max] with v measured from the BOTTOM of the image (Unity). "
                        "For a URP DecalProjector set UV Scale = uv_scale and UV Bias = uv_bias, and size = "
                        "world_size_m (x along the cell's U, y along its V).",
        },
        "size_px": N,
        "textures": [textures[n] for n in order if n in textures],
        "decals": decals,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    print("  wrote", path)
    return doc


# ============================================================== Blender preview
def build_preview(root, out_dir, checks_dir):
    import bpy  # noqa
    from mathutils import Vector
    preview_path = os.path.join(root, "Blender", "preview_street_textures.png")
    man = json.load(open(os.path.join(out_dir, "street_textures.json"), encoding="utf-8"))
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene = bpy.context.scene
    T0 = time.time()

    def load(path, noncolor=False):
        img = bpy.data.images.load(path, check_existing=True)
        if noncolor:
            img.colorspace_settings.name = "Non-Color"
        img.alpha_mode = "CHANNEL_PACKED"
        return img

    def tex_mat(name, alb, nrm=None, smooth_from_alpha=True, smooth=0.2, nstrength=1.0, decal=False, rough_flat=None):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nodes, links = nt.nodes, nt.links
        nodes.clear()
        out = nodes.new("ShaderNodeOutputMaterial")
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        ti = nodes.new("ShaderNodeTexImage")
        ti.image = load(os.path.join(out_dir, alb) if not os.path.isabs(alb) else alb)
        ti.interpolation = "Cubic"
        links.new(ti.outputs["Color"], bsdf.inputs["Base Color"])
        if smooth_from_alpha and not decal:
            inv = nodes.new("ShaderNodeMath")
            inv.operation = "SUBTRACT"
            inv.inputs[0].default_value = 1.0
            links.new(ti.outputs["Alpha"], inv.inputs[1])
            links.new(inv.outputs[0], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = 1.0 - smooth if rough_flat is None else rough_flat
        if nrm:
            tn = nodes.new("ShaderNodeTexImage")
            tn.image = load(os.path.join(out_dir, nrm), True)
            nm = nodes.new("ShaderNodeNormalMap")
            nm.inputs["Strength"].default_value = nstrength
            links.new(tn.outputs["Color"], nm.inputs["Color"])
            links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        if decal:
            tr = nodes.new("ShaderNodeBsdfTransparent")
            mx = nodes.new("ShaderNodeMixShader")
            links.new(ti.outputs["Alpha"], mx.inputs[0])
            links.new(tr.outputs[0], mx.inputs[1])
            links.new(bsdf.outputs[0], mx.inputs[2])
            links.new(mx.outputs[0], out.inputs["Surface"])
        else:
            links.new(bsdf.outputs[0], out.inputs["Surface"])
        return m

    def mesh(name, verts, faces, uvs, mat):
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                uvl.data[li].uv = uvs[vi]
        me.update()
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        me.materials.append(mat)
        return ob

    def plane(name, x0, x1, y0, y1, z, uvfn, mat):
        v = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
        return mesh(name, v, [(0, 1, 2, 3)], [uvfn(p[0], p[1]) for p in v], mat)

    tx = {t["name"]: t for t in man["textures"]}
    M = {n: tex_mat("M_" + n, tx[n]["albedo"], tx[n]["normal"]) for n in tx}
    Y0, Y1 = -25.0, 90.0
    RW = 3.5                       # half road width (2 lanes)
    KT = 0.235                     # kerb top width incl. arris
    KZ = 0.22                      # kerb / sidewalk height
    SW = 3.9                       # sidewalk width
    # road
    plane("Road", -RW, RW, Y0, Y1, 0.0, lambda x, y: (y / 3.5, (x + RW) / 3.5), M["Asphalt_Cairo"])
    # dusty road continues past the far junction to show the variant
    # kerbs
    prof = [(0.0, 0.0, 0.055)]
    prof.append((0.0, 0.195, 0.25))
    for k_ in range(1, 7):
        t = k_ / 6 * math.pi / 2
        prof.append((0.025 - 0.025 * math.cos(t), 0.195 + 0.025 * math.sin(t), 0.25 + 0.04 * k_ / 6))
    prof.append((KT, KZ, 0.50))
    prof.append((KT, 0.0, 0.50))

    def kerb(name, side, mat):
        verts, uvs, faces = [], [], []
        n = len(prof)
        for yi, yy in enumerate((Y0, Y1)):
            for (a, z, sv) in prof:
                verts.append((side * (RW + a), yy, z))
                uvs.append((yy / 2.0, sv / 0.5))
        for k_ in range(n - 1):
            f = (k_, k_ + 1, n + k_ + 1, n + k_)
            faces.append(f if side > 0 else tuple(reversed(f)))
        return mesh(name, verts, faces, uvs, mat)

    kerb("Kerb_R", 1, M["Kerb_Painted_YB"])
    kerb("Kerb_L", -1, M["Kerb_Painted_BW"])
    plane("Sidewalk_R", RW + KT, RW + KT + SW, Y0, Y1, KZ, lambda x, y: (y / 3.2, (x - RW - KT) / 3.2),
          M["Sidewalk_Interlock"])
    plane("Sidewalk_L", -RW - KT - SW, -RW - KT, Y0, Y1, KZ, lambda x, y: (y / 3.2, (x + RW + KT) / 3.2),
          M["Sidewalk_CementTiles"])
    # desert-road test strip far away from the street, for the dusty variant
    DX = 400.0
    plane("Road_Desert", DX - RW, DX + RW, -30, 160, 0.0, lambda x, y: (y / 3.5, (x - DX + RW) / 3.5),
          M["Asphalt_Cairo_Dusty"])
    msand = bpy.data.materials.new("M_DesertSand")
    msand.use_nodes = True
    pb = next(n for n in msand.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    pb.inputs["Base Color"].default_value = (0.30, 0.205, 0.115, 1)     # linear (~sRGB 0.58 0.49 0.37)
    pb.inputs["Roughness"].default_value = 1.0
    plane("DesertSand", DX - 300, DX + 300, -60, 600, -0.02, lambda x, y: (0, 0), msand)

    # facades (existing project textures, 12 x 24 m) on both sides
    fac_dir = os.path.join(root, r"HeroesOfEgypt\Assets\_Project\Art\Environment\Facades")
    fac_names = ["Facade_Downtown_Cream", "Facade_Downtown_Ochre", "Facade_Downtown_GreyStone", "Facade_Downtown_White",
                 "Facade_OldCairo_Beige"]
    fmats = []
    for fn in fac_names:
        p = os.path.join(fac_dir, fn + ".png")
        if os.path.exists(p):
            m = tex_mat("M_" + fn, p, None, smooth_from_alpha=False, smooth=0.12)
            fmats.append(m)
    xb = RW + KT + SW
    if fmats:
        for side in (-1, 1):
            yy = Y0
            k_ = 0 if side > 0 else 2
            while yy < Y1 + 50:
                m = fmats[k_ % len(fmats)]
                x = side * xb
                v = [(x, yy, KZ), (x, yy + 12, KZ), (x, yy + 12, KZ + 21.0), (x, yy, KZ + 21.0)]
                uv = [(0, 0), (1, 0), (1, 21.0 / 24), (0, 21.0 / 24)]
                if side > 0:
                    v = [v[1], v[0], v[3], v[2]]
                    uv = [(0, 0), (1, 0), (1, 21.0 / 24), (0, 21.0 / 24)]
                mesh("Facade_%d_%d" % (side, k_), v, [(0, 1, 2, 3)], uv, m)
                yy += 12
                k_ += 1

    # decals
    dec = man["decals"]
    cells = {c["name"]: c for c in dec["cells"]}
    dmats = {}

    def decal(name, x, y, z, rot_deg=0.0, scale=1.0, flip_u=False):
        c = cells[name]
        if name not in dmats:
            dmats[name] = tex_mat("D_" + name, dec["atlas"], dec["normal"], decal=True, smooth=c["smoothness"])
        sx_, sy_ = (scale, scale) if not isinstance(scale, tuple) else scale
        wx, wy = c["world_size_m"][0] * sx_, c["world_size_m"][1] * sy_
        u0, v0, u1, v1 = c["uv_rect"]
        if flip_u:
            u0, u1 = u1, u0
        ca, sa = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
        corners = [(-wx / 2, -wy / 2, u0, v0), (wx / 2, -wy / 2, u1, v0), (wx / 2, wy / 2, u1, v1), (-wx / 2, wy / 2, u0, v1)]
        verts = [(x + a * ca - b * sa, y + a * sa + b * ca, z) for a, b, _, _ in corners]
        ob = mesh("Decal_" + name, verts, [(0, 1, 2, 3)], [(cu, cv) for _, _, cu, cv in corners], dmats[name])
        ob.visible_shadow = False
        return ob

    zr, zs = 0.003, KZ + 0.003
    decal("SandDrift_Kerb", RW - 0.29, 1.5, zr + 0.001, -90)
    decal("SandDrift_Kerb", RW - 0.29, 4.4, zr + 0.001, -90, 1.0, True)
    decal("SandDrift_Kerb", RW - 0.29, 12.0, zr + 0.001, -90)
    decal("SandDrift_Kerb", -RW + 0.29, 3.0, zr + 0.001, 90)
    decal("SandDrift_Kerb", -RW + 0.29, 9.5, zr + 0.001, 90, 1.0, True)
    decal("Manhole_Round", 1.3, 7.5, zr)
    decal("CrackCluster", 2.4, 3.2, zr)
    decal("OilStain", -1.75, 6.0, zr)
    decal("OilStain", -1.6, 11.0, zr, 40, 1.2)
    decal("OilStain", 1.9, 15.5, zr, 120)
    decal("Stain_Large_OilWater", -2.2, 17.0, zr - 0.001, 30)
    decal("RepairPatch_Asphalt", -1.8, 2.0, zr - 0.0015, 0)
    decal("TyreSkidMarks", 0.9, 21.0, zr, 4)
    decal("DustSandPatch", -2.6, 13.0, zr - 0.0015, 0)
    decal("DustSandPatch", 2.2, 27.0, zr - 0.0015, 70)
    decal("DrainGrate_Square", RW - 0.38, 9.0, zr)
    decal("LaneArrow_Straight", -1.75, 30.0, zr)
    decal("LaneArrow_Turn", 1.75, 30.0, zr)
    for k_ in range(7):
        decal("ZebraBar_Worn", -3.0 + k_ * 1.0, 37.0, zr)
    for yy in range(-12, 26, 6):
        decal("ZebraBar_Worn", 0.0, yy + 0.4, zr, 0, (0.3, 1.0))
    decal("Litter_PaperScraps", RW + 1.2, 6.5, zs)
    decal("FallenLeaves", RW + 2.6, 3.0, zs)
    decal("FallenLeaves", RW + 1.0, 14.0, zs, 70)
    decal("BrokenPaving_Patch", RW + 2.2, 10.5, zs)
    decal("UtilityCover_SquareLid", RW + 3.0, 7.0, zs)
    decal("Litter_PaperScraps", -RW - 1.5, 9.0, zs, 50)
    decal("FallenLeaves", -RW - 2.5, 5.0, zs, 20)
    decal("UtilityCover_SquareLid", -RW - 1.2, 2.5, zs)
    decal("BrokenPaving_Patch", -RW - 2.8, 13.0, zs, 30)
    decal("DustSandPatch", -RW - 2.0, 18.0, zs - 0.001)
    decal("DustSandPatch", RW + 2.0, 19.0, zs - 0.001, 40)
    for yy in range(-6, 60, 3):
        decal("SandDrift_Kerb", DX + RW - 0.29, yy + 1.5, zr + 0.001, -90, (1.0, 1.0 + 0.3 * ((yy // 3) % 2)), yy % 2 == 0)
        decal("SandDrift_Kerb", DX - RW + 0.29, yy, zr + 0.001, 90, (1.0, 1.2), yy % 2 == 1)
    for yy in range(-6, 60, 9):
        decal("ZebraBar_Worn", DX, yy, zr, 0, (0.3, 1.0))
    decal("DustSandPatch", DX - 1.2, 7.0, zr - 0.0015, 20)
    decal("TyreSkidMarks", DX + 1.6, 14.0, zr, -3)

    # world + sun
    world = bpy.data.worlds.new("CairoHaze")
    scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    bg.inputs["Color"].default_value = (0.58, 0.64, 0.72, 1)
    bg.inputs["Strength"].default_value = 1.0
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 4.2
    sun.data.color = (1.0, 0.93, 0.82)
    sun.data.angle = math.radians(1.5)
    sdir = Vector((0.13, 0.55, -0.83)).normalized()
    sun.rotation_euler = (-sdir).to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    cam.data.clip_start = 0.05
    cam.data.clip_end = 5000.0
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.transparent_max_bounces = 16
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.view_transform = "Standard"
        except Exception:
            pass
    scene.view_settings.exposure = 0.0

    def aim(loc, target, lens):
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = lens

    shots = [
        ("third_person", (4.9, -3.2, 2.5), (2.4, 5.5, 0.0), 20, 1600, 900, 96),
        ("wide", (-2.0, -14.0, 11.0), (0.5, 12.0, 0.0), 26, 800, 450, 64),
        ("closeup_interlock", (2.4, 1.2, 1.55), (3.9, 4.0, 0.05), 28, 800, 450, 64),
        ("closeup_cement", (-2.3, 0.0, 1.6), (-4.4, 3.0, 0.1), 28, 800, 450, 64),
        ("closeup_asphalt", (0.8, 3.3, 1.7), (1.6, 7.0, 0.0), 30, 800, 450, 64),
        ("desert_dusty", (DX + 1.2, -5.0, 2.5), (DX - 0.3, 8.0, 0.0), 22, 800, 450, 64),
        ("high_20m", (0.0, -6.0, 20.0), (0.0, 22.0, 0.0), 30, 800, 450, 64),
    ]
    paths = []
    for (nm, loc, tgt, lens, w, h, spp) in shots:
        aim(loc, tgt, lens)
        scene.view_settings.exposure = -0.5 if nm == "desert_dusty" else 0.0   # open desert, no building shade
        scene.render.resolution_x, scene.render.resolution_y = w, h
        scene.render.resolution_percentage = 100
        scene.cycles.samples = spp
        p = os.path.join(checks_dir, "preview_%s.png" % nm)
        scene.render.filepath = p
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print("RENDERED", p, "%.1fs" % (time.time() - t0))
        paths.append((p, w, h))

    # compose: big third-person on top, wide + close-up below
    def px(path):
        im = bpy.data.images.load(path)
        w, h = im.size
        a = np.empty(w * h * 4, F32)
        im.pixels.foreach_get(a)
        return a.reshape(h, w, 4)[::-1].copy()     # row 0 = top

    ims = [px(p[0]) for p in paths]
    comp = np.ones((900 + 3 * 456, 1600, 4), F32)
    comp[..., :3] = 0.1
    comp[:900] = ims[0]
    slots = [(906, 0), (906, 800), (1362, 0), (1362, 800), (1818, 0), (1818, 800)]
    for im_, (y0, x0) in zip(ims[1:], slots):
        comp[y0:y0 + 450, x0:x0 + 800] = im_
    comp[906:, 798:802, :3] = 0.1
    img = bpy.data.images.new("street_preview", 1600, comp.shape[0], alpha=False)
    img.pixels.foreach_set(comp[::-1].ravel())
    img.filepath_raw = preview_path
    img.file_format = "PNG"
    img.save()
    print("PREVIEW", preview_path, "%.1fs total" % (time.time() - T0))


# ============================================================== main
def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else ([] if IN_BLENDER else argv[1:])
    opt = {"root": r"G:\GTA Egypt", "size": 2048, "only": None, "preview": True, "preview_only": False,
           "checks": True, "jobs": 3}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--size":
            opt["size"] = int(argv[i + 1]); i += 1
        elif a == "--only":
            opt["only"] = argv[i + 1].split(","); i += 1
        elif a == "--jobs":
            opt["jobs"] = int(argv[i + 1]); i += 1
        elif a == "--no-preview":
            opt["preview"] = False
        elif a == "--preview-only":
            opt["preview_only"] = True
        elif a == "--no-checks":
            opt["checks"] = False
        elif not a.startswith("--"):
            opt["root"] = a
        i += 1
    return opt


def main():
    opt = parse_args()
    root = opt["root"]
    out_dir = os.path.join(root, r"HeroesOfEgypt\Assets\_Project\Art\Environment\Street")
    checks_dir = os.path.join(root, r"Blender\street_texture_checks")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(checks_dir, exist_ok=True)
    N = opt["size"]
    if not opt["preview_only"]:
        names = [n for n in JOBS if not opt["only"] or n in opt["only"]]
        t0 = time.time()
        jobs = [(n, N, out_dir, checks_dir, opt["checks"]) for n in names]
        results = {}
        if not IN_BLENDER and opt["jobs"] > 1 and len(jobs) > 1:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=opt["jobs"]) as ex:
                for name, info in ex.map(run_job, jobs):
                    results[name] = info
        else:
            for j in jobs:
                name, info = run_job(j)
                results[name] = info
        doc = write_manifest(out_dir, results, N)
        for t in doc["textures"]:
            if "seam_ratio_u" in t:
                print("SEAM %-22s u %.2f  v %.2f" % (t["name"], t["seam_ratio_u"], t["seam_ratio_v"]))
        print("TEXTURES DONE %.1fs" % (time.time() - t0))
    if opt["preview"]:
        if IN_BLENDER:
            build_preview(root, out_dir, checks_dir)
        elif os.path.exists(BLENDER_EXE):
            import subprocess
            cmd = [BLENDER_EXE, "--background", "--factory-startup", "--python", os.path.abspath(__file__), "--",
                   root, "--preview-only"]
            print("Launching Blender for the preview ...")
            subprocess.run(cmd, check=False)
        else:
            print("Blender not found - skipped the preview")


if __name__ == "__main__":
    main()
