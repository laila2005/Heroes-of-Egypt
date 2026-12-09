"""Build a kit of OPEN Cairo shop fronts + a hospital for Heroes of Egypt (Ramadan-time Downtown / Islamic Cairo).

Run headless (re-runnable, overwrites its outputs):
  blender --background --factory-startup --python blender_build_shopfronts.py -- [project_root] [--norender]
          [--check=<dir>]   (optional extra inspection renders of every module, written to <dir>)

project_root defaults to G:\\GTA Egypt. Outputs (nothing else is written):
  HeroesOfEgypt/Assets/_Project/Art/Shopfronts/<Module>.glb      one module per file, real metres
  HeroesOfEgypt/Assets/_Project/Art/Shopfronts/shopfronts.json    sign placement + colours per module (Unity coords)
  Blender/preview_shopfronts.png, Blender/preview_hospital.png     Cycles CPU previews

Orientation / origin (every module):
  Street side faces Blender -Y (= Unity +Z). Origin = bottom centre of the shop opening on the facade plane (y = 0).
  The interior box goes into the building (+Y, 3 m); awning / sign / props stick out to -Y by at most 1.2 m
  (hospital canopy + ambulance bay markings excepted). Shop modules are exactly `width` wide (x = -w/2 .. +w/2), so
  they can be lined up edge to edge.
Hierarchy in each .glb:  <Module> (empty)  ->  <Module>_Body (shell + stock + lights)
                                            ->  SignBoard (plain board, front face on -Y, single material)
                                           [->  SignBlade (hotel only: vertical blade sign, faces +-X)]
Materials: Principled BSDF only (base colour / metallic / roughness / emission / alpha + packed PNG textures made
with numpy), one UV set. Emissive ceiling strips / light boxes are meant to bloom in Unity.
"""
import bpy, bmesh, math, os, sys, json, struct, random
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Shopfronts")
OUT_JSON = os.path.join(OUT_DIR, "shopfronts.json")
PREVIEW_SHOPS = os.path.join(ROOT, "Blender", "preview_shopfronts.png")
PREVIEW_HOSP = os.path.join(ROOT, "Blender", "preview_hospital.png")
os.makedirs(OUT_DIR, exist_ok=True)

random.seed(1447)
RNG = np.random.default_rng(1447)
TAU = 2 * math.pi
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


def grime(img, amt=0.08, c=8):
    H, W = img.shape[:2]
    n = vnoise(H, W, c) * 0.6 + vnoise(H, W, c * 4) * 0.4
    return img * (1 - amt + amt * 1.4 * n)[..., None]


def make_image(name, img):
    """numpy sRGB image -> packed Blender PNG image (no file on disk; embedded into the .glb on export)"""
    H, W = img.shape[:2]
    im = bpy.data.images.new(name, W, H, alpha=False)
    rgba = np.ones((H, W, 4), np.float32)
    rgba[:, :, :3] = np.clip(np.flipud(img), 0, 1)
    im.pixels.foreach_set(rgba.ravel())
    im.file_format = "PNG"
    try:
        im.pack()
    except Exception as e:
        print("PACK_FAILED", name, e)
    return im


def disk_mask(H, W, cx, cy, r):
    yy, xx = np.ogrid[:H, :W]
    return (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r


def tex_tiles(base, joint, n=8, res=256, var=0.05, gloss_streak=True):
    """square wall / floor tiles: n x n tiles per texture"""
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    yy, xx = np.mgrid[0:res, 0:res]
    tp = res / n
    jit = RNG.uniform(-var, var, (n + 1, n + 1)).astype(np.float32)
    img *= (1 + jit[(xx // tp).astype(int), (yy // tp).astype(int)])[..., None]
    if gloss_streak:
        img *= (1 + 0.05 * np.sin((xx + yy) / tp * 2.2))[..., None]
    j = ((xx % tp) < 2) | ((yy % tp) < 2)
    img[j] = hexc(joint)
    return grime(img, 0.06)


def tex_pattern_tiles(cols, res=256, n=4):
    """colourful cement-style patterned tiles (juice bars, old cafes): diamond + star motif per tile"""
    img = np.zeros((res, res, 3), np.float32)
    tp = res // n
    yy, xx = np.mgrid[0:tp, 0:tp]
    u, v = (xx + 0.5) / tp - 0.5, (yy + 0.5) / tp - 0.5
    for i in range(n):
        for j in range(n):
            a, b, c = (hexc(cols[(i + j + k) % len(cols)]) for k in range(3))
            t = np.ones((tp, tp, 3), np.float32) * hexc("#f1ead8")
            dia = np.abs(u) + np.abs(v)
            t[dia < 0.48] = a
            t[dia < 0.30] = b
            t[(np.abs(u) < 0.06) | (np.abs(v) < 0.06)] = c
            t[np.maximum(np.abs(u), np.abs(v)) < 0.08] = hexc("#f1ead8")
            corner = (np.abs(u) > 0.40) & (np.abs(v) > 0.40)
            t[corner] = c
            img[j * tp:(j + 1) * tp, i * tp:(i + 1) * tp] = t
    yy, xx = np.mgrid[0:res, 0:res]
    img[((xx % tp) < 2) | ((yy % tp) < 2)] = hexc("#bdb6a5")
    return grime(img, 0.07)


def tex_terrazzo(base, chips, res=256):
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img = grime(img, 0.08, 6)
    r = RNG.random((res, res))
    for k, c in enumerate(chips):
        m = (r > 0.93 - k * 0.025) & (r <= 0.955 - k * 0.025)
        img[m] = hexc(c)
    yy, xx = np.mgrid[0:res, 0:res]
    img[((xx % (res // 2)) < 2) | ((yy % (res // 2)) < 2)] *= 0.8
    return img


def tex_checker(c1, c2, n=8, res=256):
    yy, xx = np.mgrid[0:res, 0:res]
    tp = res // n
    m = ((xx // tp + yy // tp) % 2) == 0
    img = np.where(m[..., None], hexc(c1), hexc(c2)).astype(np.float32)
    return grime(img, 0.1)


def tex_marble(base, vein, res=256):
    H = W = res
    n = vnoise(H, W, 4) * 0.5 + vnoise(H, W, 16) * 0.35 + vnoise(H, W, 64) * 0.15
    yy, xx = np.mgrid[0:H, 0:W]
    v = np.abs(np.sin((xx / W * 3 + yy / H * 1.5 + n * 3.0) * math.pi))
    img = hexc(base) * (1 - 0.35 * (v < 0.06)[..., None]) + 0 * xx[..., None]
    img = img * (1 - (v < 0.06)[..., None]) + hexc(vein) * (v < 0.06)[..., None]
    img = grime(img.astype(np.float32), 0.05, 8)
    img[((xx % (res // 2)) < 1) | ((yy % (res // 2)) < 1)] *= 0.85
    return img


def tex_shutter(base, res=128):
    """roller-shutter slats: horizontal ribs (one rib every 1/16 of the texture)"""
    yy, xx = np.mgrid[0:res, 0:res]
    ph = (yy % (res / 16)) / (res / 16)
    shade = 0.78 + 0.32 * np.sin(ph * math.pi) - 0.25 * (ph > 0.9)
    img = hexc(base) * shade[..., None]
    img = grime(img.astype(np.float32), 0.18, 6)
    rust = vnoise(res, res, 12) > 0.78
    img[rust] = img[rust] * 0.6 + hexc("#6b3b1c") * 0.4
    return img


def tex_stripes(c1, c2, res=64):
    """vertical awning stripes: 2 stripes per texture width (u along x)"""
    xx = np.arange(res)[None, :].repeat(16, 0)
    m = (xx // (res // 2)) % 2 == 0
    img = np.where(m[..., None], hexc(c1), hexc(c2)).astype(np.float32)
    return grime(img, 0.12, 4)


def tex_goods(palette, rows=4, res=256, bg="#e8e6e0", shelf="#cfcfcf", seed=1, tall=(0.55, 0.92), wmin=6, wmax=22,
              label=True):
    """packed shelf: `rows` shelves of boxes / bottles (front view), shelf lips, shadows"""
    rng = np.random.default_rng(seed)
    img = np.ones((res, res, 3), np.float32) * hexc(bg)
    rh = res // rows
    for r in range(rows):
        y_bot = (r + 1) * rh - 6
        x = 2
        while x < res - 2:
            w = int(rng.integers(wmin, wmax))
            h = int(rh * rng.uniform(*tall))
            c = hexc(palette[int(rng.integers(len(palette)))]) * rng.uniform(0.85, 1.1)
            x1 = min(res - 2, x + w)
            img[y_bot - h:y_bot, x:x1] = c
            if label and h > 12:
                ly = y_bot - int(h * 0.62)
                img[ly:ly + max(2, h // 5), x + 1:x1 - 1] = np.clip(c * 0.3 + 0.75, 0, 1)
            img[y_bot - h:y_bot, x:x + 1] *= 0.7
            x = x1 + int(rng.integers(0, 3))
        img[r * rh:r * rh + 6] *= 0.55          # shadow under the shelf above
        img[y_bot:(r + 1) * rh] = hexc(shelf)   # shelf lip
    return grime(img, 0.05)


def tex_menu(bg, head, line, res=256, rows=9, price="#ffd23c"):
    """menu board: coloured header band, rows of 'text' bars (no real text) + price column"""
    img = np.ones((res, res, 3), np.float32) * hexc(bg)
    img[0:int(res * 0.18)] = hexc(head)
    img[int(res * 0.05):int(res * 0.12), int(res * 0.25):int(res * 0.75)] = hexc(line)
    for k in range(rows):
        y = int(res * 0.24 + k * res * 0.083)
        L = int(res * RNG.uniform(0.35, 0.6))
        img[y:y + 7, int(res * 0.32):int(res * 0.32) + L] = hexc(line)
        img[y:y + 7, int(res * 0.08):int(res * 0.22)] = hexc(price)
        img[y + 12:y + 13, int(res * 0.05):int(res * 0.95)] *= 0.8
    img[:, :4] = img[:, -4:] = hexc(head)
    img[-4:] = hexc(head)
    return img


def tex_poster(c1, c2, accent, res=256):
    """promo poster without brands: gradient, big shapes, a 'phone' silhouette, price burst"""
    yy, xx = np.mgrid[0:res, 0:res] / res
    t = (yy * 0.7 + xx * 0.3)[..., None]
    img = hexc(c1) * (1 - t) + hexc(c2) * t
    img = img.astype(np.float32)
    H = W = res
    img[disk_mask(H, W, res * 0.72, res * 0.3, res * 0.26)] = img[disk_mask(H, W, res * 0.72, res * 0.3, res * 0.26)] * 0.6 + 0.4
    ph = (np.abs(xx - 0.38) < 0.13) & (np.abs(yy - 0.52) < 0.27)
    img[ph] = hexc("#15161a")
    sc = (np.abs(xx - 0.38) < 0.11) & (np.abs(yy - 0.52) < 0.24)
    img[sc] = hexc(accent) * 0.6 + hexc("#ffffff") * 0.4 * (1 - yy[sc][..., None])
    img[disk_mask(H, W, res * 0.78, res * 0.78, res * 0.13)] = hexc("#ffd400")
    img[int(res * 0.88):int(res * 0.94), int(res * 0.1):int(res * 0.6)] = hexc("#ffffff")
    return img


def tex_khayamiya(res=256):
    img = np.ones((res, res, 3), np.float32) * hexc("#c8231b")
    yy, xx = np.mgrid[0:res, 0:res]
    cell = res // 4
    u = (xx % cell) / cell - 0.5
    v = (yy % cell) / cell - 0.5
    d = np.abs(u) + np.abs(v)
    alt = ((xx // cell + yy // cell) % 2 == 0)
    img[d < 0.45] = np.where(alt[d < 0.45][..., None], hexc("#f2c23a"), hexc("#1f4fa0"))
    img[d < 0.28] = hexc("#1d7a3b")
    img[d < 0.12] = hexc("#f4ecd8")
    img[(np.abs(u) > 0.47) | (np.abs(v) > 0.47)] = hexc("#14141a")
    return grime(img, 0.08)


def tex_stone_panels(base, res=256, cols=2, rows=4):
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    yy, xx = np.mgrid[0:res, 0:res]
    pw, ph = res / cols, res / rows
    jit = RNG.uniform(-0.04, 0.04, (cols + 1, rows + 1)).astype(np.float32)
    img *= (1 + jit[(xx // pw).astype(int), (yy // ph).astype(int)])[..., None]
    n = vnoise(res, res, 16) * 0.5 + vnoise(res, res, 64) * 0.5
    img *= (0.93 + 0.1 * n)[..., None]
    img[RNG.random((res, res)) > 0.985] *= 0.85
    img[((xx % pw) < 2) | ((yy % ph) < 2)] *= 0.6
    return img


def tex_planks(base, res=256, n=8, vertical=True):
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    yy, xx = np.mgrid[0:res, 0:res]
    a, b = (xx, yy) if vertical else (yy, xx)
    pw = res / n
    jit = RNG.uniform(-0.12, 0.12, n + 1).astype(np.float32)
    img *= (1 + jit[(a // pw).astype(int)])[..., None]
    grain = np.sin(a / pw * 40 + 3 * vnoise(res, res, 8)) * 0.05
    img *= (1 + grain)[..., None]
    img[(a % pw) < 2] *= 0.45
    return grime(img, 0.08)


def tex_bread_rows(res=256, rows=4, per=7):
    """baladi loaves seen edge-on on rack shelves: puffy light-brown discs, flour dust, wooden slats"""
    img = np.ones((res, res, 3), np.float32) * hexc("#4a3020")
    rh = res // rows
    for r in range(rows):
        img[(r + 1) * rh - 8:(r + 1) * rh] = hexc("#8a6038")
        for k in range(per * 2):
            cx = (k + 0.5) * res / (per * 2) + RNG.uniform(-3, 3)
            cy = r * rh + rh * RNG.uniform(0.45, 0.62)
            ry, rx = rh * 0.32, res / per * 0.36
            yy, xx = np.ogrid[:res, :res]
            m = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
            tone = RNG.uniform(0.85, 1.1)
            img[m] = hexc("#c58b4b") * tone
            m2 = ((xx - cx) / (rx * 0.7)) ** 2 + ((yy - cy + ry * 0.25) / (ry * 0.5)) ** 2 <= 1
            img[m2] = hexc("#dcae73") * tone
    return grime(img, 0.06)


def tex_dessert(kind, res=256):
    yy, xx = np.mgrid[0:res, 0:res]
    if kind == "basbousa":
        img = np.ones((res, res, 3), np.float32) * hexc("#c7862f")
        img = grime(img, 0.15, 16)
        d = ((xx + yy) % 48 < 2) | ((xx - yy) % 48 < 2)
        img[d] = hexc("#8a5218")
        for cx in range(24, res, 48):
            for cy in range(0, res, 48):
                img[disk_mask(res, res, cx, cy, 5)] = hexc("#f0e2c0")
    elif kind == "konafa":
        n = vnoise(res, res, 64) * 0.5 + vnoise(res, res, 128) * 0.5
        s = np.sin((xx * 0.9 + yy * 0.4 + n * 40) * 0.8) * 0.5 + 0.5
        img = hexc("#9c4f12") * (1 - s[..., None]) + hexc("#e3973a") * s[..., None]
        img = img.astype(np.float32)
        pist = RNG.random((res, res)) > 0.993
        img[pist] = hexc("#6f9a2c")
    elif kind == "qatayef":
        img = np.ones((res, res, 3), np.float32) * hexc("#e3c48d")
        for cx in range(32, res, 64):
            for cy in range(32, res, 64):
                m = disk_mask(res, res, cx, cy, 26)
                img[m] = hexc("#c89650")
                img[disk_mask(res, res, cx, cy - 6, 14)] = hexc("#f3ead6")
    else:  # dates (dark, glossy piles)
        img = np.ones((res, res, 3), np.float32) * hexc("#3b1a0c")
        for _ in range(140):
            cx, cy = RNG.uniform(0, res), RNG.uniform(0, res)
            yy2, xx2 = np.ogrid[:res, :res]
            m = ((xx2 - cx) / 14) ** 2 + ((yy2 - cy) / 8) ** 2 <= 1
            img[m] = hexc("#5a2a10") * RNG.uniform(0.8, 1.2)
            img[m & (((xx2 - cx) / 6) ** 2 + ((yy2 - cy + 3) / 3) ** 2 <= 1)] = hexc("#9a5a2a")
    return img


def tex_produce(base, hi, r=11, res=256, dark="#1c140c"):
    """crate top densely packed with round produce (tomatoes, oranges, potatoes ...)"""
    img = np.ones((res, res, 3), np.float32) * hexc(dark)
    yy, xx = np.ogrid[:res, :res]
    for _ in range(int(res * res / (r * r * 2.2))):
        cx, cy = RNG.uniform(0, res), RNG.uniform(0, res)
        rr = r * RNG.uniform(0.85, 1.15)
        d2 = (xx - cx) ** 2 + (yy - cy) ** 2
        m = d2 <= rr * rr
        tone = RNG.uniform(0.85, 1.12)
        img[m] = hexc(base) * tone
        img[d2 <= (rr * 0.35) ** 2] = np.clip(hexc(hi) * tone, 0, 1)
    return img


def tex_weave(c1, c2, res=128):
    yy, xx = np.mgrid[0:res, 0:res]
    a = ((xx + yy) // 8) % 2
    b = ((xx - yy) // 8) % 2
    img = np.where((a ^ b)[..., None] == 1, hexc(c1), hexc(c2)).astype(np.float32)
    return grime(img, 0.12, 8)


def tex_brick(res=256):
    img = np.ones((res, res, 3), np.float32) * hexc("#8f4a2a")
    yy, xx = np.mgrid[0:res, 0:res]
    bh, bw = res // 8, res // 4
    row = yy // bh
    xo = (xx + (row % 2) * bw // 2)
    jit = RNG.uniform(-0.12, 0.12, (9, 6)).astype(np.float32)
    img *= (1 + jit[row, (xo // bw) % 6])[..., None]
    img[((yy % bh) < 3) | ((xo % bw) < 3)] = hexc("#b9a68a")
    return grime(img, 0.2, 8)


def tex_phone_wall(res=256):
    """display wall: grid of phones (dark slabs with bright screens) on white panels"""
    img = np.ones((res, res, 3), np.float32) * hexc("#f4f4f2")
    cols = ["#3d7bd9", "#ffb347", "#56c596", "#c75df0", "#ff6f61", "#7fd3ff"]
    for r in range(4):
        img[r * 64 + 58:r * 64 + 64] = hexc("#c9c9c9")
        for c in range(8):
            x0, y0 = c * 32 + 8, r * 64 + 12
            img[y0:y0 + 42, x0:x0 + 18] = hexc("#18181b")
            col = hexc(cols[(r * 8 + c) % len(cols)])
            g = np.linspace(1.0, 0.55, 38)[:, None, None]
            img[y0 + 2:y0 + 40, x0 + 2:x0 + 16] = col * g + (1 - g) * 0.1
    return img


def tex_hosp_window(res=256):
    """ribbon window: blue-green tinted glass with mullions every 1/4, transom bar, reflections"""
    yy, xx = np.mgrid[0:res, 0:res] / res
    img = hexc("#2f5f6d") * (0.75 + 0.35 * (1 - yy))[..., None] + 0 * xx[..., None]
    img = img.astype(np.float32)
    refl = (np.sin((xx * 3 + yy * 1.2) * TAU) > 0.6)
    img[refl] = img[refl] * 0.8 + hexc("#a9c8d2") * 0.2
    m = ((xx * 4) % 1 < 0.03) | (yy < 0.04) | (yy > 0.96) | (np.abs(yy - 0.28) < 0.015)
    img[m] = hexc("#c9ccca")
    return img


def tex_render(base, res=256, joint_m=None):
    img = np.ones((res, res, 3), np.float32) * hexc(base)
    img = grime(img, 0.07, 6)
    n = vnoise(res, res, 4)
    yy = np.mgrid[0:res, 0:res][0] / res
    img *= (1 - 0.06 * n * yy)[..., None]
    if joint_m:
        yy2, xx2 = np.mgrid[0:res, 0:res]
        img[((xx2 % (res // joint_m)) < 1) | ((yy2 % (res // joint_m)) < 1)] *= 0.86
    return img


print("TEXTURES ...")
IM = {
    "tile_white": make_image("tx_tile_white", tex_tiles("#eeeeea", "#c3c3bd", 8)),
    "tile_blue": make_image("tx_tile_blue", tex_tiles("#9fc3dc", "#e9ecef", 8)),
    "tile_green": make_image("tx_tile_green", tex_tiles("#4f8f62", "#d6d8cf", 8)),
    "tile_pattern": make_image("tx_tile_pattern", tex_pattern_tiles(["#1d5fa8", "#f2b705", "#2e8b57", "#d2352b"])),
    "tile_pattern2": make_image("tx_tile_pattern2", tex_pattern_tiles(["#7b2d26", "#2f5d8a", "#c9a227"])),
    "terrazzo": make_image("tx_terrazzo", tex_terrazzo("#b9b1a2", ["#5b5148", "#e9e3d6", "#8c3b2b"])),
    "terrazzo_g": make_image("tx_terrazzo_grey", tex_terrazzo("#8f8c86", ["#3c3a37", "#d8d4cc"])),
    "checker": make_image("tx_checker", tex_checker("#e7e2d6", "#2a2725")),
    "marble": make_image("tx_marble", tex_marble("#e4ded2", "#a59c8d")),
    "marble_dk": make_image("tx_marble_dark", tex_marble("#3a3634", "#77706a")),
    "shutter": make_image("tx_shutter", tex_shutter("#9a9d9f")),
    "shutter_g": make_image("tx_shutter_green", tex_shutter("#5c7d64")),
    "goods_groc": make_image("tx_goods_grocery", tex_goods(["#d62828", "#f77f00", "#fcbf49", "#2a9d8f", "#1d3557",
                                                             "#e9c46a", "#457b9d", "#8ab17d", "#ffffff"], seed=3)),
    "goods_pharm": make_image("tx_goods_pharmacy", tex_goods(["#ffffff", "#e8f1f8", "#cfe3f1", "#f6d6d6", "#d8efd9",
                                                               "#3f88c5", "#e94f37", "#f2f2f2"], rows=6, bg="#f7f7f5",
                                                              shelf="#ffffff", seed=5, wmin=5, wmax=14)),
    "goods_sweet": make_image("tx_goods_sweets", tex_goods(["#c1121f", "#fdf0d5", "#d4a017", "#7b2cbf", "#ffffff",
                                                             "#a7c957", "#e85d04"], rows=4, bg="#f3e9d2", shelf="#d9c69a",
                                                            seed=7, wmin=14, wmax=30, tall=(0.4, 0.7))),
    "goods_clothes": make_image("tx_goods_clothes", tex_goods(["#1d3557", "#e63946", "#f1faee", "#a8dadc", "#2b2d42",
                                                               "#8d99ae", "#bc6c25", "#606c38", "#ffb4a2"], rows=5,
                                                              bg="#e9e4dc", shelf="#b08968", seed=9, wmin=14, wmax=26,
                                                              tall=(0.3, 0.5), label=False)),
    "goods_snacks": make_image("tx_goods_snacks", tex_goods(["#e63946", "#ffb703", "#219ebc", "#8ac926", "#ff006e",
                                                              "#fb8500", "#3a86ff"], rows=3, bg="#d7d2c8", seed=11,
                                                             wmin=10, wmax=16, tall=(0.8, 0.95))),
    "goods_spice": make_image("tx_goods_spice", tex_goods(["#b5651d", "#d4a017", "#7f5539", "#9c6644", "#e6ccb2",
                                                            "#606c38", "#bc4749"], rows=4, bg="#cbbfa8", seed=13,
                                                           wmin=10, wmax=18, tall=(0.45, 0.7), label=False)),
    "menu_koshari": make_image("tx_menu_koshari", tex_menu("#fff3c4", "#c1121f", "#5a1a12")),
    "menu_ful": make_image("tx_menu_ful", tex_menu("#f4f7fb", "#1d5fa8", "#1b2a41")),
    "menu_cafe": make_image("tx_menu_cafe", tex_menu("#1f3d2b", "#c9a227", "#f1ead8", price="#f1ead8")),
    "menu_rest": make_image("tx_menu_rest", tex_menu("#2b1a12", "#c27c2c", "#f3e3c3")),
    "menu_juice": make_image("tx_menu_juice", tex_menu("#fff8e1", "#2e8b57", "#1b4332", price="#e85d04")),
    "poster_a": make_image("tx_poster_a", tex_poster("#2b2d42", "#8d99ae", "#7fd3ff")),
    "poster_b": make_image("tx_poster_b", tex_poster("#f1f1f1", "#bfc0c0", "#ff6f61")),
    "poster_c": make_image("tx_poster_c", tex_poster("#3a506b", "#5bc0be", "#ffd400")),
    "phones": make_image("tx_phone_wall", tex_phone_wall()),
    "khayamiya": make_image("tx_khayamiya", tex_khayamiya()),
    "stone": make_image("tx_stone_panels", tex_stone_panels("#cdbf9f")),
    "stone_grey": make_image("tx_stone_grey", tex_stone_panels("#9d9a94", cols=1, rows=2)),
    "planks": make_image("tx_planks", tex_planks("#6b4226")),
    "planks_dk": make_image("tx_planks_dark", tex_planks("#3d2414", n=6)),
    "bread": make_image("tx_bread_rows", tex_bread_rows()),
    "basbousa": make_image("tx_basbousa", tex_dessert("basbousa")),
    "konafa": make_image("tx_konafa", tex_dessert("konafa")),
    "qatayef": make_image("tx_qatayef", tex_dessert("qatayef")),
    "dates": make_image("tx_dates", tex_dessert("dates")),
    "tomato": make_image("tx_tomato", tex_produce("#c81d11", "#ff6a4d")),
    "orange": make_image("tx_orange", tex_produce("#f08a0c", "#ffc15a", r=13)),
    "potato": make_image("tx_potato", tex_produce("#a8865a", "#cdb48c", r=12)),
    "pepper": make_image("tx_pepper", tex_produce("#3d7d1c", "#7fbf3f", r=9)),
    "lemon": make_image("tx_lemon", tex_produce("#e3c21a", "#fff27a", r=9)),
    "weave": make_image("tx_palm_weave", tex_weave("#b08a4e", "#8a6532")),
    "brick": make_image("tx_brick", tex_brick()),
    "hosp_win": make_image("tx_hosp_window", tex_hosp_window()),
    "render_cream": make_image("tx_render_cream", tex_render("#e9e2cf", joint_m=2)),
    "render_white": make_image("tx_render_white", tex_render("#f1efe8")),
    "plaster_old": make_image("tx_plaster_old", tex_render("#cdb48a")),
}
AWN = {}


def awning_image(c1, c2):
    k = (c1, c2)
    if k not in AWN:
        AWN[k] = make_image("tx_awning_%s_%s" % (c1.strip("#"), c2.strip("#")), tex_stripes(c1, c2))
    return AWN[k]


# ------------------------------------------------------------------ materials (Principled BSDF only)
MATS, TILE = {}, {}


def mat(name, rgb=(0.8, 0.8, 0.8), rough=0.6, metal=0.0, image=None, tile=1.0, alpha=1.0, emit=None, emit_strength=0.0,
        emit_image=False, double=False):
    """rgb = linear colour. image -> base colour texture (tile = metres per texture repeat for box-projected UVs).
    emit_image -> the same image also drives the emission colour (backlit light boxes / screens)."""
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
        t.location = (-400, 200)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if emit_image:
            nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = emit_strength
    if emit is not None and not emit_image:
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


# --- shared materials
WARM_LIGHT, COOL_LIGHT = (1.0, 0.80, 0.55), (0.86, 0.94, 1.0)
M = {
    "plaster_out": mat("Shell_Outside_Plaster", lin("#8c857a"), 0.95),
    "ceiling": mat("Shell_Ceiling_WhitePaint", lin("#e9e7e0"), 0.9),
    "tile_white": tmat("Wall_Tiles_White", "tile_white", 0.25, tile=1.2),
    "tile_blue": tmat("Wall_Tiles_PaleBlue", "tile_blue", 0.25, tile=1.2),
    "tile_green": tmat("Wall_Tiles_Green", "tile_green", 0.3, tile=1.2),
    "tile_pattern": tmat("Wall_Tiles_Patterned", "tile_pattern", 0.35, tile=0.8),
    "tile_pattern2": tmat("Floor_Tiles_Patterned", "tile_pattern2", 0.45, tile=0.8),
    "terrazzo": tmat("Floor_Terrazzo", "terrazzo", 0.4, tile=1.2),
    "terrazzo_g": tmat("Floor_Terrazzo_Grey", "terrazzo_g", 0.45, tile=1.2),
    "checker": tmat("Floor_Checker_BW", "checker", 0.35, tile=2.4),
    "marble": tmat("Marble_Cream", "marble", 0.2, tile=1.6),
    "marble_dk": tmat("Granite_Dark", "marble_dk", 0.25, tile=1.6),
    "paint_green": mat("Wall_Paint_AhwaGreen", lin("#3f7a5a"), 0.7),
    "paint_cream": mat("Wall_Paint_Cream", lin("#e6dcc2"), 0.85),
    "paint_white": mat("Wall_Paint_White", lin("#f2f2ee"), 0.8),
    "paint_yellow": mat("Wall_Paint_Yellow", lin("#e9c46a"), 0.8),
    "paint_blue": mat("Wall_Paint_Blue", lin("#3d6fa8"), 0.75),
    "paint_peach": mat("Wall_Paint_Peach", lin("#e7b48f"), 0.8),
    "shutter": tmat("Shutter_Galvanised", "shutter", 0.5, tile=0.5, metal=0.6),
    "shutter_g": tmat("Shutter_PaintedGreen", "shutter_g", 0.6, tile=0.5, metal=0.3),
    "steel": mat("Steel_Brushed", lin("#b9bcbf"), 0.3, 1.0),
    "steel_dk": mat("Steel_Dark", lin("#3a3c3f"), 0.45, 0.8),
    "alu": mat("Aluminium_Frame", lin("#c8cacc"), 0.35, 0.9),
    "black": mat("Paint_Black", lin("#151515"), 0.5),
    "white_gloss": mat("Laminate_White", lin("#f4f4f2"), 0.25),
    "glass": mat("Glass_Clear", lin("#cfe3e6"), 0.04, 0.0, alpha=0.22),
    "glass_tint": mat("Glass_DisplayTint", lin("#a8c6c9"), 0.05, 0.0, alpha=0.35),
    "mirror": mat("Mirror", lin("#e6eaea"), 0.03, 1.0),
    "brass": mat("Brass_Polished", lin("#d8a94a"), 0.25, 1.0),
    "copper": mat("Copper_Polished", lin("#d0784a"), 0.28, 1.0),
    "gold_frame": mat("Frame_Gilded", lin("#b8862d"), 0.35, 1.0),
    "wood": tmat("Wood_Planks", "planks", 0.6, tile=1.6),
    "wood_dk": tmat("Wood_Dark", "planks_dk", 0.55, tile=1.6),
    "wood_plain": mat("Wood_Varnish", lin("#7a4a28"), 0.45),
    "plastic_red": mat("Plastic_Red", lin("#c62828"), 0.5),
    "plastic_blue": mat("Plastic_Blue", lin("#1e5aa8"), 0.5),
    "plastic_green": mat("Plastic_Green", lin("#2e7d32"), 0.5),
    "plastic_yellow": mat("Plastic_Yellow", lin("#f2b705"), 0.5),
    "plastic_white": mat("Plastic_White", lin("#ececea"), 0.5),
    "rubber": mat("Rubber_Black", lin("#1a1a1a"), 0.9),
    "light_cool": mat("Light_Fluorescent_Cool", lin("#f4fbff"), 0.4, emit=COOL_LIGHT, emit_strength=6.0),
    "light_warm": mat("Light_Fluorescent_Warm", lin("#fff2dc"), 0.4, emit=WARM_LIGHT, emit_strength=5.0),
    "light_bulb": mat("Light_Bulb_Warm", lin("#fff0c8"), 0.3, emit=(1.0, 0.74, 0.42), emit_strength=10.0),
    "housing": mat("Light_Housing_White", lin("#e8e8e4"), 0.5),
    "cardboard": mat("Cardboard", lin("#b48a5a"), 0.9),
    "sack": mat("Sack_Jute", lin("#b89a6a"), 0.95),
}


def sign_mat(key, hex_bg, rough=0.45):
    return mat("Sign_" + key, lin(hex_bg), rough)


def glow(key, hex_col, strength=5.0):
    c = lin(hex_col)
    return mat("Glow_" + key, c, 0.4, emit=c, emit_strength=strength)


# ------------------------------------------------------------------ mesh builder
SIDES = {"-z": lambda a, b: [(a[0], a[1], a[2]), (a[0], b[1], a[2]), (b[0], b[1], a[2]), (b[0], a[1], a[2])],
         "+z": lambda a, b: [(a[0], a[1], b[2]), (b[0], a[1], b[2]), (b[0], b[1], b[2]), (a[0], b[1], b[2])],
         "-y": lambda a, b: [(a[0], a[1], a[2]), (b[0], a[1], a[2]), (b[0], a[1], b[2]), (a[0], a[1], b[2])],
         "+y": lambda a, b: [(b[0], b[1], a[2]), (a[0], b[1], a[2]), (a[0], b[1], b[2]), (b[0], b[1], b[2])],
         "-x": lambda a, b: [(a[0], b[1], a[2]), (a[0], a[1], a[2]), (a[0], a[1], b[2]), (a[0], b[1], b[2])],
         "+x": lambda a, b: [(b[0], a[1], a[2]), (b[0], b[1], a[2]), (b[0], b[1], b[2]), (b[0], a[1], b[2])]}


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
                uv = None if uv is None else list(reversed(uv))
        if uv is not None:
            for l, t in zip(f.loops, uv):
                l[self.uvl].uv = t
            self.fixed_uv.add(f)
        return f

    def bmm(self, lo, hi, m, fm=None, skip=(), flip=False, M4=None, uvfit=None):
        """axis-aligned box from min/max corners; fm = {'+z': mat}; skip = sides to omit; flip = inward normals;
        M4 = optional matrix applied to the corners; uvfit = {'-y': (u0,v0,u1,v1)} explicit 0..1 UVs per side"""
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
        """flat rectangle centred at c, w x h, facing -y +y -x +x +z -z, with explicit UVs (u along w, v along h)"""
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

    def lathe(self, prof, segs, m, smooth=True, cap0=False, cap1=False, mtx=None, phase=0.0, sx=1.0, sy=1.0):
        """revolve (r, z) profile about local Z; profile going up with r > 0 -> outward normals"""
        mtx = mtx if mtx is not None else Matrix.Identity(4)
        ms = m if isinstance(m, list) else [m] * (len(prof) - 1)
        rings = []
        for r, z in prof:
            if r < 1e-7:
                rings.append([self.bm.verts.new(mtx @ Vector((0, 0, z)))])
            else:
                rings.append([self.bm.verts.new(mtx @ Vector((r * sx * math.cos(phase + TAU * i / segs),
                                                               r * sy * math.sin(phase + TAU * i / segs), z)))
                              for i in range(segs)])
        for si, (A, B) in enumerate(zip(rings, rings[1:])):
            if len(A) == 1 and len(B) == 1:
                continue
            idx = self.mi(ms[si])
            for i in range(segs):
                j = (i + 1) % segs
                vs = (A[0], B[j], B[i]) if len(A) == 1 else (A[i], A[j], B[0]) if len(B) == 1 else (A[i], A[j], B[j], B[i])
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

    def sphere(self, c, r, m, u=8, v=5, sz=1.0, smooth=True):
        prof = [(r * math.sin(math.pi * k / v), -r * math.cos(math.pi * k / v) * sz) for k in range(v + 1)]
        self.lathe(prof, u, m, smooth, mtx=Matrix.Translation(Vector(c)), phase=random.uniform(0, 1))

    def mark(self):
        return set(self.bm.verts)

    def transform_since(self, start, M4):
        for v in self.bm.verts:
            if v not in start:
                v.co = M4 @ v.co

    def finish(self, name, parent=None):
        bm = self.bm
        bm.normal_update()
        # box-projected UVs in metres / material tile for every face without explicit UVs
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


Rz = lambda a: Matrix.Rotation(a, 4, "Z")
Rx = lambda a: Matrix.Rotation(a, 4, "X")
Ry = lambda a: Matrix.Rotation(a, 4, "Y")


# ================================================================== SHOP SHELL (shared by every shop module)
H = 3.6            # opening height (sign board sits on top of it)
SIGN_H = 0.9
D = 3.0            # interior depth
PIL = 0.22         # pilaster width (inside the module width)
HC = 3.45          # interior ceiling height
OPEN_TOP = H - 0.42  # bottom bar of the rolled-up shutter = clear opening height
DRUM_R, DRUM_Y, DRUM_Z = 0.19, -0.15, H - 0.21
SIGN_Y0, SIGN_Y1 = -0.06, -0.18   # sign board back / front plane
FLOOR_Z = 0.01


def shell(mb, sb, W, c):
    """Common structure: pilasters, plinths, shutter rails + rolled drum, interior box, ceiling strips, sign board,
    optional lit sign edges and striped awning. c = config dict. Returns the inner half-width."""
    iw = W / 2 - PIL
    # --- pilasters + plinths
    for s in (-1, 1):
        x0, x1 = sorted((s * W / 2, s * iw))
        mb.bmm((x0, -0.08, 0), (x1, 0.0, H), c.get("pil", M["marble_dk"]), skip=("+y", "-z"))
        mb.bmm((x0 - 0.01 * s * 0, -0.11, 0), (x1, 0.0, 0.32), c.get("plinth", M["marble_dk"]), skip=("+y", "-z"))
        # shutter guide rail on the inner edge of the pilaster
        xr = s * (iw - 0.025)
        mb.bmm((xr - 0.025, -0.075, 0), (xr + 0.025, -0.005, OPEN_TOP), M["steel"], skip=("+y", "-z"))
        # drum end plate
        mb.box((s * (iw - 0.02), DRUM_Y + 0.02, DRUM_Z), (0.03, 0.44, 0.44), M["steel_dk"])
    # --- rolled-up shutter drum + bottom bar with handles
    mb.cyl((-iw + 0.035, DRUM_Y, DRUM_Z), (iw - 0.035, DRUM_Y, DRUM_Z), DRUM_R, 14, c.get("shutter", M["shutter"]),
           phase=0.2)
    mb.bmm((-iw + 0.05, -0.11, OPEN_TOP), (iw - 0.05, -0.03, OPEN_TOP + 0.075), M["steel_dk"])
    for hx in (-iw * 0.5, iw * 0.5):
        mb.bmm((hx - 0.08, -0.14, OPEN_TOP + 0.01), (hx + 0.08, -0.11, OPEN_TOP + 0.03), M["steel"])
    # fascia behind the drum (outside) + header (inside)
    mb.face(((-iw, 0, OPEN_TOP), (iw, 0, OPEN_TOP), (iw, 0, H), (-iw, 0, H)), M["steel_dk"], out=(0, -1, 0))
    mb.face(((-iw, 0.002, OPEN_TOP), (iw, 0.002, OPEN_TOP), (iw, 0.002, HC), (-iw, 0.002, HC)),
            c.get("wall_hi", M["paint_white"]), out=(0, 1, 0))
    mb.face(((-iw, -0.001, OPEN_TOP), (iw, -0.001, OPEN_TOP), (iw, 0.002, OPEN_TOP), (-iw, 0.002, OPEN_TOP)),
            M["steel_dk"], out=(0, 0, -1))
    # --- interior box (inward faces)
    dado = c.get("dado", 1.2)
    lo, hi = c.get("wall_lo", M["tile_white"]), c.get("wall_hi", M["paint_white"])
    blo, bhi = c.get("back_lo", lo), c.get("back_hi", hi)
    mb.bmm((-iw, 0, FLOOR_Z), (iw, D, dado), lo, fm={"+y": blo}, skip=("-y", "+z", "-z"), flip=True)
    mb.bmm((-iw, 0, dado), (iw, D, HC), hi, fm={"+y": bhi}, skip=("-y", "+z", "-z"), flip=True)
    mb.face(((-iw, 0, FLOOR_Z), (iw, 0, FLOOR_Z), (iw, D, FLOOR_Z), (-iw, D, FLOOR_Z)), c.get("floor", M["terrazzo"]),
            out=(0, 0, 1))
    mb.face(((-iw, 0, HC), (iw, 0, HC), (iw, D, HC), (-iw, D, HC)), M["ceiling"], out=(0, 0, -1))
    # threshold (granite strip, a little step up from the pavement)
    mb.bmm((-iw, -0.12, 0), (iw, 0.03, FLOOR_Z + 0.015), M["marble_dk"], skip=("-z",))
    # outside of the box (if the module is ever seen from behind / above)
    mb.bmm((-iw - 0.1, 0.0, 0), (iw + 0.1, D + 0.1, HC + 0.1), M["plaster_out"], skip=("-y", "-z"))
    # --- fluorescent ceiling strips (along Y), white housings
    lm = M["light_warm"] if c.get("light") == "warm" else M["light_cool"]
    ncol = c.get("light_cols", max(1, int(round((2 * iw) / 1.35))))
    rows = c.get("light_rows", (0.8, 2.2))
    for i in range(ncol):
        x = -iw + (i + 0.5) * 2 * iw / ncol
        for y in rows:
            mb.bmm((x - 0.07, y - 0.63, HC - 0.05), (x + 0.07, y + 0.63, HC), M["housing"], skip=("+z",))
            mb.bmm((x - 0.03, y - 0.6, HC - 0.085), (x + 0.03, y + 0.6, HC - 0.05), lm, skip=("+z",))
    # --- sign board (separate object) + optional emissive edge strips
    sb.bmm((-W / 2, SIGN_Y1, H), (W / 2, SIGN_Y0, H + SIGN_H), c["sign_mat"], skip=("+y",))
    if c.get("lit"):
        g = glow("SignEdge_" + c["lit"].strip("#"), c["lit"], 6.0)
        e, t, y0, y1 = 0.04, 0.03, SIGN_Y1 - 0.025, SIGN_Y1 + 0.005
        for z0 in (H, H + SIGN_H - e):
            mb.bmm((-W / 2, y0, z0), (W / 2, y1, z0 + e), g)
        for x0 in (-W / 2, W / 2 - e):
            mb.bmm((x0, y0, H + e), (x0 + e, y1, H + SIGN_H - e), g)
    # --- awning (striped fabric on a steel frame)
    if c.get("awning"):
        awning(mb, W, *c["awning"])
    return iw


def awning(mb, W, c1, c2, depth=1.12, drop=0.6, valance=0.22):
    fab = mat("Awning_%s_%s" % (c1.strip("#"), c2.strip("#")), (1, 1, 1), 0.8, image=awning_image(c1, c2), double=True)
    x0, x1 = -W / 2 + 0.05, W / 2 - 0.05
    yb, zb = -0.36, H - 0.03
    yf, zf = -depth, H - drop
    zv = zf - valance
    su = lambda x: (x - x0) / 0.5
    L = math.hypot(yf - yb, zf - zb)
    # sloped canopy (one double-sided face set: top + underside)
    top = [(x0, yb, zb), (x1, yb, zb), (x1, yf, zf), (x0, yf, zf)]
    uv = [(su(x0), 1), (su(x1), 1), (su(x1), 0), (su(x0), 0)]
    mb.face(top, fab, uv=uv, out=(0, -0.7, 1))
    mb.face(top[::-1], fab, uv=uv[::-1], out=(0, 0.7, -1))
    # valance with scallops (one scallop per stripe)
    nsc = max(2, int(round((x1 - x0) / 0.25)))
    for k in range(nsc):
        xa, xb = x0 + (x1 - x0) * k / nsc, x0 + (x1 - x0) * (k + 1) / nsc
        xm = (xa + xb) / 2
        pts = [(xa, yf, zv), (xm, yf, zv - 0.07), (xb, yf, zv), (xb, yf, zf), (xa, yf, zf)]
        uvp = [(su(p[0]), 0) for p in pts]
        mb.face(pts, fab, uv=uvp, out=(0, -1, 0))
        mb.face(pts[::-1], fab, uv=uvp[::-1], out=(0, 1, 0))
    # side cheeks
    for x in (x0, x1):
        pts = [(x, yb, zb), (x, yf, zf), (x, yf, zv)]
        mb.face(pts, fab, uv=[(0.0, 1), (0.0, 0), (0.24, 0)])
    # frame: side arms + front bar + wall rail
    for x in (x0 + 0.02, x1 - 0.02):
        mb.cyl((x, yb, zb - 0.02), (x, yf + 0.02, zf - 0.02), 0.014, 5, M["steel_dk"])
        mb.cyl((x, -0.02, zb - 0.45), (x, (yb + yf) / 2, (zb + zf) / 2 - 0.03), 0.012, 5, M["steel_dk"])
    mb.cyl((x0, yf + 0.03, zf - 0.03), (x1, yf + 0.03, zf - 0.03), 0.016, 6, M["steel_dk"])


# ------------------------------------------------------------------ shared prop helpers
def shelf_unit(mb, M4, w, h, d, goods, frame, rows=4, uscale=1.0, solid_back=None):
    """wall shelving unit built facing -Y (back at y=0, front at y=-d, z 0..h, centred on x) then moved by M4.
    goods = textured panel showing the stock (rows aligned with the boards)."""
    s = mb.mark()
    mb.panel((0, -0.012, h / 2), w, h, "-y", goods, uv=(0, 0, w * uscale, 1))
    for k in range(rows + 1):
        z = h * k / rows
        mb.bmm((-w / 2, -d, z - 0.022 if k else 0), (w / 2, 0, z + (0.0 if k else 0.06)), frame)
    for sx in (-1, 1):
        mb.bmm((sx * w / 2 - 0.02, -d, 0), (sx * w / 2 + 0.02, 0, h), frame)
    if solid_back:
        mb.panel((0, -0.002, h / 2), w, h, "-y", solid_back)
    mb.transform_since(s, M4)


def place(x, y, z=0.0, rz=0.0):
    return Matrix.Translation((x, y, z)) @ Rz(rz)


def wall_left(iw, y, z=0.0):     # unit back on the left side wall, facing +X
    return place(-iw, y, z, math.pi / 2)


def wall_right(iw, y, z=0.0):    # unit back on the right side wall, facing -X
    return place(iw, y, z, -math.pi / 2)


def wall_back(x, z=0.0):
    return place(x, D, z, 0.0)


def counter(mb, lo, hi, body, top, overhang=0.03, top_t=0.04):
    mb.bmm(lo, (hi[0], hi[1], hi[2] - top_t), body)
    mb.bmm((lo[0] - overhang, lo[1] - overhang, hi[2] - top_t), (hi[0] + overhang, hi[1] + overhang, hi[2]), top)


def glass_counter(mb, lo, hi, goods_top=None, tray_mats=None, frame=None):
    """display counter: solid base, glass box on top, trays / goods inside"""
    frame = frame or M["alu"]
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    zb = z0 + 0.45
    mb.bmm((x0, y0, z0), (x1, y1, zb), M["white_gloss"])
    mb.bmm((x0 + 0.01, y0 + 0.01, z1 - 0.012), (x1 - 0.01, y1 - 0.01, z1), M["glass_tint"])
    mb.face(((x0, y0, zb), (x1, y0, zb), (x1, y0, z1), (x0, y0, z1)), M["glass_tint"], out=(0, -1, 0))
    mb.face(((x0, y0, zb), (x0, y1, zb), (x0, y1, z1), (x0, y0, z1)), M["glass_tint"], out=(-1, 0, 0))
    mb.face(((x1, y0, zb), (x1, y1, zb), (x1, y1, z1), (x1, y0, z1)), M["glass_tint"], out=(1, 0, 0))
    for xx in (x0, x1):
        for yy in (y0, y1):
            mb.bmm((xx - 0.015, yy - 0.015, zb), (xx + 0.015, yy + 0.015, z1), frame)
    mb.bmm((x0, y1 - 0.02, zb), (x1, y1, zb + 0.02), frame)
    mb.bmm((x0 + 0.03, y1 - 0.06, z1 - 0.035), (x1 - 0.03, y1 - 0.03, z1 - 0.015), M["light_warm"])
    if tray_mats:
        n = len(tray_mats)
        for k, tm in enumerate(tray_mats):
            xa = x0 + 0.04 + (x1 - x0 - 0.08) * k / n
            xb = x0 + 0.04 + (x1 - x0 - 0.08) * (k + 1) / n - 0.03
            for zz, yy in ((zb + 0.01, 0), (zb + 0.24, 0.05)):
                mb.bmm((xa, y0 + 0.06 + yy, zz), (xb, y1 - 0.06, zz + 0.035), M["steel"], skip=("+z",))
                mb.face(((xa + 0.01, y0 + 0.07 + yy, zz + 0.045), (xb - 0.01, y0 + 0.07 + yy, zz + 0.045),
                         (xb - 0.01, y1 - 0.07, zz + 0.045), (xa + 0.01, y1 - 0.07, zz + 0.045)), tm,
                        uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
            if zb + 0.24 + 0.1 < z1:
                mb.bmm((xa - 0.02, y0 + 0.04, zb + 0.22), (xb + 0.02, y1 - 0.04, zb + 0.235), M["glass_tint"])
    elif goods_top:
        mb.panel(((x0 + x1) / 2, y0 + 0.08, (zb + z1) / 2), x1 - x0 - 0.1, z1 - zb - 0.05, "-y", goods_top,
                 uv=(0, 0, (x1 - x0), 0.5))


def stool(mb, x, y, m, h=0.45):
    mb.cyl((x, y, h - 0.04), (x, y, h), 0.17, 10, m)
    for a in range(4):
        ang = a * math.pi / 2 + math.pi / 4
        mb.cyl((x + 0.12 * math.cos(ang), y + 0.12 * math.sin(ang), h - 0.04),
               (x + 0.17 * math.cos(ang), y + 0.17 * math.sin(ang), 0), 0.012, 4, M["steel"], caps=False)


def chair(mb, x, y, rz, seat, frame=None, back=None):
    """simple chair: seat faces -Y before rotation (backrest at +Y)"""
    frame = frame or M["steel_dk"]
    back = back or seat
    s = mb.mark()
    mb.bmm((-0.21, -0.21, 0.43), (0.21, 0.21, 0.47), seat)
    mb.bmm((-0.21, 0.17, 0.47), (0.21, 0.21, 0.9), back)
    for sx in (-1, 1):
        for sy in (-1, 1):
            mb.bmm((sx * 0.19 - 0.015, sy * 0.19 - 0.015, 0), (sx * 0.19 + 0.015, sy * 0.19 + 0.015, 0.43), frame)
    mb.transform_since(s, place(x, y, 0, rz))


def table(mb, x, y, top, round_=True, size=0.7, h=0.74, leg=None):
    leg = leg or M["steel_dk"]
    if round_:
        mb.cyl((x, y, h - 0.03), (x, y, h), size / 2, 14, top)
        mb.cyl((x, y, 0.02), (x, y, h - 0.03), 0.03, 6, leg)
        mb.cyl((x, y, 0), (x, y, 0.025), 0.22, 10, leg)
    else:
        mb.bmm((x - size / 2, y - size / 2, h - 0.03), (x + size / 2, y + size / 2, h), top)
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = x + sx * (size / 2 - 0.05), y + sy * (size / 2 - 0.05)
                mb.bmm((cx - 0.02, cy - 0.02, 0), (cx + 0.02, cy + 0.02, h - 0.03), leg)


def loaves(mb, x, y, z, w, d, n=4):
    """a few puffy baladi loaves lying slightly tilted on a crate / tray"""
    for k in range(n):
        lx = x + (k % 2 - 0.5) * w * 0.45 + random.uniform(-0.03, 0.03)
        ly = y + (k // 2 - 0.5) * d * 0.4 + random.uniform(-0.03, 0.03)
        st = mb.mark()
        mb.lathe([(0.0, 0.0), (0.1, 0.004), (0.12, 0.018), (0.1, 0.03), (0.0, 0.036)], 8, F["bread"], smooth=True)
        mb.transform_since(st, place(lx, ly, z) @ Rx(random.uniform(-0.25, 0.25)) @ Ry(random.uniform(-0.25, 0.25)))


def crate(mb, x, y, z, w, d, h, produce, wood=None, heap=0.04):
    wood = wood or M["wood"]
    mb.bmm((x - w / 2, y - d / 2, z), (x + w / 2, y + d / 2, z + h), wood, skip=("+z",))
    mb.face(((x - w / 2 + 0.01, y - d / 2 + 0.01, z + h - 0.02), (x + w / 2 - 0.01, y - d / 2 + 0.01, z + h - 0.02),
             (x + w / 2 - 0.01, y + d / 2 - 0.01, z + h + heap), (x - w / 2 + 0.01, y + d / 2 - 0.01, z + h + heap)),
            produce, uv=[(0, 0), (w * 2, 0), (w * 2, d * 2), (0, d * 2)])
    # a few loose pieces on top for silhouette
    return


def mirror_panel(mb, c, w, h, facing, frame=None, t=0.05):
    frame = frame or M["gold_frame"]
    cx, cy, cz = c
    if facing in ("-y", "+y"):
        sgn = -1 if facing == "-y" else 1
        mb.bmm((cx - w / 2 - t, cy, cz - h / 2 - t), (cx + w / 2 + t, cy + sgn * 0.03, cz + h / 2 + t), frame)
        mb.panel((cx, cy + sgn * 0.035, cz), w, h, facing, M["mirror"])
    else:
        sgn = -1 if facing == "-x" else 1
        mb.bmm((cx, cy - w / 2 - t, cz - h / 2 - t), (cx + sgn * 0.03, cy + w / 2 + t, cz + h / 2 + t), frame)
        mb.panel((cx + sgn * 0.035, cy, cz), w, h, facing, M["mirror"])


def lamp_shade(mb, x, y, z_top, drop, shade, r=0.17):
    s = mb.mark()
    mb.cyl((0, 0, 0), (0, 0, -drop), 0.006, 4, M["black"], caps=False, smooth=False)
    mb.lathe([(0.03, -drop), (r, -drop - 0.15), (r * 1.04, -drop - 0.17)], 10, shade, smooth=True)
    mb.sphere((0, 0, -drop - 0.1), 0.05, M["light_bulb"], 8, 4)
    mb.transform_since(s, place(x, y, z_top))


# ================================================================== SHOP TYPES
IM["taameya"] = make_image("tx_taameya", tex_produce("#5a3612", "#8a5a26", r=9))
IM["bread_top"] = make_image("tx_bread_top", tex_produce("#c08445", "#e0b27a", r=34, dark="#8a6236"))
F = {
    "rice": mat("Food_Koshari_RiceLentils", lin("#b0703a"), 0.8),
    "pasta": mat("Food_Koshari_Pasta", lin("#e0b45c"), 0.7),
    "sauce": mat("Food_TomatoSauce", lin("#9c1a0c"), 0.35),
    "onion": mat("Food_FriedOnion", lin("#5a2d0e"), 0.8),
    "ful": mat("Food_Ful_Medames", lin("#6a3a1a"), 0.5),
    "oil": mat("Food_FryingOil", lin("#8a5a0a"), 0.1),
    "taameya": mat("Food_Taameya", lin("#4f3112"), 0.85),
    "taameya_tray": tmat("Food_Taameya_Tray", "taameya", 0.85, tile=0.5),
    "bread": mat("Food_Baladi_Bread", lin("#c58b4b"), 0.85),
    "bread_rows": tmat("Food_Bread_Rack", "bread", 0.85, tile=1.0),
    "bread_top": tmat("Food_Bread_Stack", "bread_top", 0.85, tile=0.8),
    "basbousa": tmat("Food_Basbousa", "basbousa", 0.45, tile=0.5),
    "konafa": tmat("Food_Konafa", "konafa", 0.55, tile=0.6),
    "qatayef": tmat("Food_Qatayef", "qatayef", 0.6, tile=0.5),
    "dates": tmat("Food_Dates", "dates", 0.3, tile=0.4),
    "tea": mat("Food_Tea", lin("#5a1a04"), 0.1),
    "tomato": tmat("Produce_Tomatoes", "tomato", 0.4, tile=0.5),
    "orange": tmat("Produce_Oranges", "orange", 0.5, tile=0.5),
    "potato": tmat("Produce_Potatoes", "potato", 0.8, tile=0.5),
    "pepper": tmat("Produce_Peppers", "pepper", 0.4, tile=0.5),
    "lemon": tmat("Produce_Lemons", "lemon", 0.5, tile=0.5),
}


def menu_board(mb, c, w, h, facing, key, strength=1.6, frame=None):
    m = mat("MenuBoard_" + key, (1, 1, 1), 0.5, image=IM[key], emit_image=True, emit_strength=strength)
    cx, cy, cz = c
    frame = frame or M["alu"]
    t = 0.035
    if facing == "-y":
        mb.bmm((cx - w / 2 - t, cy, cz - h / 2 - t), (cx + w / 2 + t, cy - 0.04, cz + h / 2 + t), frame)
        mb.panel((cx, cy - 0.045, cz), w, h, "-y", m)
    elif facing == "+x":
        mb.bmm((cx, cy - w / 2 - t, cz - h / 2 - t), (cx + 0.04, cy + w / 2 + t, cz + h / 2 + t), frame)
        mb.panel((cx + 0.045, cy, cz), w, h, "+x", m)
    else:
        mb.bmm((cx - 0.04, cy - w / 2 - t, cz - h / 2 - t), (cx, cy + w / 2 + t, cz + h / 2 + t), frame)
        mb.panel((cx - 0.045, cy, cz), w, h, "-x", m)


def pot(mb, x, y, z, r, h, body, food, segs=12):
    mb.lathe([(r * 0.92, z), (r, z + 0.03), (r, z + h), (r * 1.06, z + h + 0.015)], segs, body)
    mb.lathe([(r * 0.97, z + h - 0.05), (0, z + h - 0.05)], segs, food, smooth=False)
    mb.lathe([(r * 1.06, z + h + 0.015), (r * 0.97, z + h + 0.015), (r * 0.97, z + h - 0.05)], segs, body)
    for s in (-1, 1):
        mb.cyl((x + s * r, y, z + h - 0.06), (x + s * (r + 0.06), y, z + h - 0.06), 0.012, 4, body)


def pot_at(mb, x, y, z, r, h, body, food, segs=12, tilt=0.0):
    """tilt > 0 leans the pot mouth towards the street (-Y), like the pots sunk into a koshari counter"""
    s = mb.mark()
    pot(mb, 0, 0, 0, r, h, body, food, segs)
    mb.transform_since(s, place(x, y, z) @ Rx(tilt))


def tea_glass_at(mb, x, y, z):
    s = mb.mark()
    mb.lathe([(0.022, 0), (0.026, 0.085)], 6, M["glass"], cap0=True)
    mb.lathe([(0.020, 0.004), (0.0235, 0.06), (0, 0.06)], 6, F["tea"], cap0=True)
    mb.transform_since(s, place(x, y, z))


def kettle_at(mb, x, y, z, m=None, s=1.0):
    m = m or M["brass"]
    st = mb.mark()
    mb.lathe([(0.0, 0), (0.11, 0.0), (0.13, 0.06), (0.12, 0.14), (0.07, 0.2), (0.05, 0.23), (0.055, 0.25), (0, 0.27)],
             10, m)
    mb.cyl((0.1, 0, 0.07), (0.2, 0, 0.2), 0.016, 5, m)
    mb.cyl((-0.06, 0, 0.24), (-0.14, 0, 0.12), 0.012, 4, M["black"])
    mb.transform_since(st, place(x, y, z) @ Matrix.Scale(s, 4))


def shisha_at(mb, x, y):
    s = mb.mark()
    mb.lathe([(0, 0), (0.09, 0.0), (0.11, 0.08), (0.09, 0.18), (0.035, 0.26), (0.03, 0.3)], 8,
             mat("Shisha_Glass_Green", lin("#1f7a4a"), 0.1))
    mb.lathe([(0.03, 0.3), (0.018, 0.34), (0.03, 0.42), (0.016, 0.5), (0.016, 0.62), (0.05, 0.64), (0.05, 0.7), (0, 0.71)],
             8, M["brass"])
    mb.lathe([(0.12, 0.52), (0.015, 0.53)], 8, M["brass"])
    mb.transform_since(s, place(x, y, FLOOR_Z))


def bread_stack(mb, x, y, z, n=6, r=0.11):
    for k in range(n):
        mb.cyl((x + random.uniform(-0.01, 0.01), y + random.uniform(-0.01, 0.01), z + k * 0.018),
               (x, y, z + k * 0.018 + 0.016), r * random.uniform(0.95, 1.05), 7, F["bread"], smooth=False)


# ------------------------------------------------------------------ 1. ahwa (traditional cafe)
def build_cafe(mb, sb, W):
    pil = mat("Pilaster_Paint_Green", lin("#2f6b4a"), 0.6)
    iw = shell(mb, sb, W, dict(wall_lo=M["paint_green"], wall_hi=M["paint_cream"], floor=M["checker"], light="cool",
                               pil=pil, plinth=M["marble_dk"], shutter=M["shutter_g"],
                               sign_mat=sign_mat("Cafe", "#1f6b45"), lit="#fff2c8", awning=("#1f6b45", "#efe8d6")))
    # back wall: two big gilt mirrors + clock between them
    mw = min(1.25, iw * 0.7)
    for s in (-1, 1):
        mirror_panel(mb, (s * iw * 0.47, D, 1.95), mw, 1.35, "-y")
    mb.cyl((0, D, 2.95), (0, D - 0.05, 2.95), 0.2, 16, M["black"])
    mb.cyl((0, D - 0.05, 2.95), (0, D - 0.055, 2.95), 0.175, 16, M["plastic_white"], caps=False)
    mb.bmm((-0.006, D - 0.062, 2.95), (0.006, D - 0.058, 3.08), M["black"])
    mb.bmm((0.0, D - 0.064, 2.944), (0.1, D - 0.060, 2.956), M["black"])
    # shelf above the mirrors with glasses and jars
    mb.bmm((-iw + 0.1, D - 0.25, 2.72), (iw - 0.1, D, 2.75), M["wood_plain"])
    for k in range(9):
        x = -iw + 0.3 + k * (2 * iw - 0.6) / 8
        if k % 3 == 1:
            kettle_at(mb, x, D - 0.13, 2.75, M["copper"], 0.6)
        else:
            mb.lathe([(0.05, 2.75), (0.05, 2.93), (0.035, 2.96), (0, 2.96)], 6,
                     mat("Jar_Glass_Amber", lin("#9a5a1a"), 0.15), mtx=Matrix.Translation((x, D - 0.12, 0)))
    # tea counter (nasba) along the right wall, patterned tiles, marble top
    cx0 = iw - 0.62
    counter(mb, (cx0, 0.9, FLOOR_Z), (iw, 2.65, 1.02), M["tile_pattern"], M["marble"])
    kettle_at(mb, iw - 0.3, 1.25, 1.02, M["brass"], 1.1)
    kettle_at(mb, iw - 0.3, 1.62, 1.02, M["steel"], 0.9)
    mb.bmm((cx0 + 0.05, 1.9, 1.02), (cx0 + 0.45, 2.3, 1.035), M["brass"])
    for k in range(6):
        tea_glass_at(mb, cx0 + 0.11 + (k % 3) * 0.11, 1.98 + (k // 3) * 0.14, 1.035)
    mb.cyl((iw - 0.25, 2.5, 1.02), (iw - 0.25, 2.5, 1.1), 0.1, 8, M["steel_dk"])
    # shelf with glasses on the right wall + menu
    shelf_unit(mb, wall_right(iw, 1.75, 1.45), 1.5, 0.9, 0.22, mat("Cafe_Shelf_Back", lin("#d9cfb4"), 0.7),
               M["wood_plain"], rows=2)
    for k in range(10):
        tea_glass_at(mb, iw - 0.12, 1.15 + k * 0.12, 1.47)
        tea_glass_at(mb, iw - 0.12, 1.15 + k * 0.12, 1.92)
    menu_board(mb, (iw, 1.75, 2.75), 1.1, 0.6, "-x", "menu_cafe", 0.8, frame=M["wood_plain"])
    # TV for the football match (left wall, high)
    mb.bmm((-iw, 1.0, 2.35), (-iw + 0.08, 2.1, 2.95), M["black"])
    mb.panel((-iw + 0.081, 1.55, 2.65), 1.0, 0.52, "+x", mat("TV_Screen", lin("#1f4a2a"), 0.2, emit=(0.25, 0.6, 0.3),
                                                                emit_strength=1.5))
    # tables + chairs inside, one set outside on the pavement
    marble_top = M["marble"]
    green = {"seat": mat("Chair_Wood_Dark", lin("#3b1d0e"), 0.5)}
    for (tx, ty) in ((-iw + 0.7, 1.0), (-iw + 0.9, 2.3), (0.2, 1.8)):
        if tx > cx0 - 0.4:
            continue
        table(mb, tx, ty, marble_top, True, 0.56)
        chair(mb, tx - 0.5, ty, -math.pi / 2, green["seat"], M["black"])
        chair(mb, tx + 0.5, ty, math.pi / 2, green["seat"], M["black"])
    table(mb, -iw + 0.55, -0.75, marble_top, True, 0.5)
    chair(mb, -iw + 0.55 + 0.45, -0.72, math.pi / 2 + 0.2, green["seat"], M["black"])
    shisha_at(mb, -iw + 0.15, -0.35)
    shisha_at(mb, cx0 - 0.25, 2.75)
    return dict(sign="#1f6b45", text="#f6ecd2", lit=True, area="Downtown / Islamic Cairo")


# ------------------------------------------------------------------ 2. koshari
def build_koshari(mb, sb, W):
    pil = mat("Pilaster_Tile_Red", lin("#a51c1c"), 0.3)
    iw = shell(mb, sb, W, dict(wall_lo=M["tile_white"], wall_hi=M["tile_white"], dado=1.5, floor=M["terrazzo_g"],
                               light="cool", pil=pil, sign_mat=sign_mat("Koshari", "#f6c90e"), lit="#ff3b3b"))
    # front service counter with the big pots (entry gap on the right)
    x0, x1 = -iw + 0.08, iw - 1.0
    counter(mb, (x0, 0.25, FLOOR_Z), (x1, 0.85, 1.0), M["steel"], M["steel"])
    mb.bmm((x0, 0.25 - 0.002, 0.15), (x1, 0.25, 0.9), M["tile_white"])
    foods = [F["rice"], F["pasta"], F["sauce"], F["rice"], F["onion"]]
    pot_alu = mat("Koshari_Pot_Aluminium", lin("#c9ccce"), 0.38, 0.55)
    n = max(2, int((x1 - x0) / 0.7))
    for k in range(n):
        px = x0 + (k + 0.5) * (x1 - x0) / n
        pot_at(mb, px, 0.6, 0.86, 0.3 if k % 2 == 0 else 0.26, 0.42, pot_alu, foods[k % len(foods)], 14, tilt=0.38)
        mb.cyl((px + 0.05, 0.5, 1.2), (px + 0.2, 0.62, 1.62), 0.012, 4, M["steel"])
    red_band = mat("Wall_Tiles_RedBand", lin("#b3121b"), 0.25)
    mb.bmm((-iw + 0.005, 0.0, 1.5), (iw - 0.005, D - 0.005, 1.66), red_band, skip=("-y", "+z", "-z"), flip=True)
    # sneeze guard
    mb.bmm((x0, 0.24, 1.0), (x1, 0.26, 1.45), M["glass"])
    # stacks of foil takeaway boxes
    for j, bx in enumerate((x1 - 0.18, x1 - 0.45)):
        mb.lathe([(0.07, 1.0), (0.12, 1.0 + 0.03 * (6 + j)), (0.13, 1.0 + 0.03 * (6 + j) + 0.02), (0, 1.0 + 0.03 * (6 + j) + 0.02)],
                 10, pot_alu, mtx=Matrix.Translation((bx, 0.45, 0)))
    # menu boards (backlit) on the back wall, crates of drinks, fridge
    bw = min(1.4, iw * 0.7)
    for s in (-1, 1):
        menu_board(mb, (s * iw * 0.45, D, 2.45), bw, 0.85, "-y", "menu_koshari", 1.4)
    fr = M["white_gloss"]
    mb.bmm((iw - 0.75, D - 0.65, FLOOR_Z), (iw - 0.05, D - 0.02, 1.95), fr)
    mb.panel((iw - 0.4, D - 0.651, 1.0), 0.6, 1.6, "-y",
             mat("Fridge_Drinks", (1, 1, 1), 0.2, image=IM["goods_snacks"], emit_image=True, emit_strength=0.8),
             uv=(0, 0, 1, 1))
    mb.bmm((iw - 0.75, D - 0.67, 1.8), (iw - 0.05, D - 0.65, 1.95), M["plastic_red"])
    # tables + stools at the back
    for tx in (-iw + 0.55, -iw + 1.65):
        if tx > iw - 1.0:
            continue
        table(mb, tx, 1.85, M["steel"], False, 0.75)
        stool(mb, tx - 0.25, 1.35, M["plastic_red"])
        stool(mb, tx + 0.25, 1.35, M["plastic_red"])
        stool(mb, tx, 2.4, M["plastic_red"])
    return dict(sign="#f6c90e", text="#b3001b", lit=True, area="Downtown")


# ------------------------------------------------------------------ 3. ful & ta'ameya
def build_ful(mb, sb, W):
    pil = mat("Pilaster_Tile_Blue", lin("#2a5c9a"), 0.3)
    iw = shell(mb, sb, W, dict(wall_lo=M["tile_blue"], wall_hi=M["tile_white"], dado=1.6, floor=M["terrazzo_g"],
                               light="cool", pil=pil, sign_mat=sign_mat("FulTaameya", "#1d5fa8"),
                               awning=("#1d5fa8", "#f1f1f1")))
    x0, x1 = -iw + 0.08, iw - 0.85
    counter(mb, (x0, 0.2, FLOOR_Z), (x1, 0.8, 0.98), M["tile_blue"], M["steel"])
    # frying station: burner + big wok with oil and ta'ameya balls
    fx = x0 + 0.42
    mb.bmm((fx - 0.25, 0.25, 0.98), (fx + 0.25, 0.75, 1.1), M["steel_dk"])
    s = mb.mark()
    mb.lathe([(0.0, 0.0), (0.2, 0.0), (0.33, 0.1), (0.35, 0.14)], 12, M["steel_dk"])
    mb.lathe([(0.30, 0.1), (0.0, 0.1)], 12, F["oil"], smooth=False)
    mb.transform_since(s, place(fx, 0.5, 1.1))
    for k in range(9):
        a = TAU * k / 9
        mb.sphere((fx + 0.16 * math.cos(a), 0.5 + 0.16 * math.sin(a), 1.215), 0.026, F["taameya"], 6, 3)
    # draining tray of ta'ameya, bread stacks, qidra of ful
    tx = fx + 0.55
    if tx + 0.2 < x1:
        mb.bmm((tx - 0.2, 0.28, 0.98), (tx + 0.2, 0.7, 1.02), M["steel"], skip=("+z",))
        mb.face(((tx - 0.19, 0.29, 1.03), (tx + 0.19, 0.29, 1.03), (tx + 0.19, 0.69, 1.03), (tx - 0.19, 0.69, 1.03)),
                F["taameya_tray"], uv=[(0, 0), (0.8, 0), (0.8, 0.8), (0, 0.8)])
    bx = x1 - 0.2
    bread_stack(mb, bx, 0.5, 0.98, 7)
    if x1 - x0 > 2.0:
        bread_stack(mb, bx - 0.25, 0.42, 0.98, 5)
    # copper qidra of ful (behind the counter, on its own stand)
    qx = iw - 0.45
    s = mb.mark()
    mb.lathe([(0.12, 0), (0.24, 0.08), (0.28, 0.25), (0.26, 0.45), (0.15, 0.6), (0.1, 0.68), (0.13, 0.7)], 10, M["copper"])
    mb.lathe([(0.13, 0.7), (0.08, 0.76), (0.02, 0.8), (0, 0.8)], 10, M["brass"])
    mb.transform_since(s, place(qx, 1.25, 0.55))
    mb.bmm((qx - 0.3, 0.95, FLOOR_Z), (qx + 0.3, 1.55, 0.55), M["tile_blue"])
    # back wall: menu, shelf with pickle jars and tahini tubs
    menu_board(mb, (0, D, 2.45), min(1.6, 2 * iw - 0.4), 0.9, "-y", "menu_ful", 1.4)
    mb.bmm((-iw + 0.1, D - 0.3, 1.25), (iw - 0.1, D, 1.29), M["steel"])
    pick = [mat("Pickle_Carrot", lin("#e8731e"), 0.3), mat("Pickle_Turnip", lin("#a3194f"), 0.3),
            mat("Pickle_Pepper", lin("#6b8e23"), 0.3)]
    nj = int((2 * iw - 0.4) / 0.28)
    for k in range(nj):
        jx = -iw + 0.3 + k * 0.28
        mb.lathe([(0.09, 1.29), (0.09, 1.55), (0.06, 1.6), (0, 1.6)], 8, pick[k % 3], mtx=Matrix.Translation((jx, D - 0.15, 0)))
    # small standing table + stools
    table(mb, -iw + 0.5, 2.0, M["steel"], True, 0.6, 1.0)
    return dict(sign="#1d5fa8", text="#ffffff", lit=False, area="Downtown / Islamic Cairo")


# ------------------------------------------------------------------ 4. sweets / patisserie (Groppi, El Abd ...)
def build_sweets(mb, sb, W):
    pil = M["marble"]
    iw = shell(mb, sb, W, dict(wall_lo=M["marble"], wall_hi=M["paint_cream"], back_lo=M["marble"],
                               back_hi=M["paint_cream"], dado=0.9, floor=M["marble"], light="cool",
                               light_rows=(0.5, 1.45, 2.4), pil=pil, plinth=M["marble_dk"],
                               sign_mat=sign_mat("Sweets", "#7a1020"), lit="#ffd27a"))
    trays = [F["basbousa"], F["konafa"], F["qatayef"], F["dates"], F["basbousa"], F["konafa"]]
    n = max(3, int((2 * iw - 0.3) / 0.55))
    glass_counter(mb, (-iw + 0.15, 1.3, FLOOR_Z), (iw - 0.15, 1.95, 1.15), tray_mats=[trays[k % 6] for k in range(n)],
                  frame=M["gold_frame"])
    gift = [mat("GiftBox_" + k, lin(h), 0.4) for k, h in (("Red", "#b5121b"), ("Gold", "#d4a017"), ("Cream", "#f3ead2"),
                                                                ("Purple", "#5b2a86"))]
    for j, gx in enumerate((-iw + 0.45, iw - 0.55)):
        for k in range(4):
            sz = 0.32 - 0.04 * k
            mb.box((gx + 0.02 * (k % 2), 1.62, 1.15 + 0.06 + k * 0.12), (sz, sz * 0.8, 0.11), gift[(k + j) % 4],
                   rot=Rz(0.1 * k))
    mb.bmm((0.2, 1.55, 1.15), (0.55, 1.85, 1.3), M["black"])
    # gift-box shelves + mirror strip on the back wall
    shelf_unit(mb, wall_back(0, 0.95), 2 * iw - 0.2, 1.6, 0.35, mat("Shelf_GiftBoxes", (1, 1, 1), 0.5,
                                                                        image=IM["goods_sweet"], tile=1.0),
               M["gold_frame"], rows=4)
    mirror_panel(mb, (0, D, 2.95), 2 * iw - 0.4, 0.55, "-y")
    # side walls: tall glass cabinets with more trays
    for s in (-1, 1):
        x = s * (iw - 0.3)
        glass_counter(mb, (x - 0.28, 0.25, FLOOR_Z), (x + 0.28, 1.15, 1.0),
                      tray_mats=[F["basbousa"]] if s < 0 else [F["qatayef"]], frame=M["gold_frame"])
    # Ramadan: big round konafa trays on stands at the window + hanging fanous
    for s in (-1, 1):
        x = s * (iw - 0.3)
        mb.cyl((x, 0.7, 1.0), (x, 0.7, 1.05), 0.27, 16, M["copper"])
        mb.cyl((x, 0.7, 1.05), (x, 0.7, 1.075), 0.25, 16, F["konafa"])
    for k, x in enumerate((-iw * 0.5, 0.0, iw * 0.5)):
        lantern(mb, x, 0.45, HC, 0.42, GLASS[k % len(GLASS)], drop=0.3)
    return dict(sign="#7a1020", text="#f2c14e", lit=True, area="Downtown (patisseries) / Islamic Cairo")


# ------------------------------------------------------------------ 5. baladi bakery
def build_bakery(mb, sb, W):
    pil = mat("Pilaster_Paint_Cream", lin("#d8cba8"), 0.85)
    iw = shell(mb, sb, W, dict(wall_lo=M["tile_white"], wall_hi=M["paint_white"], back_lo=M["paint_white"], dado=1.3,
                               floor=M["terrazzo_g"], light="cool", pil=pil,
                               sign_mat=sign_mat("Bakery", "#f2c94c")))
    # oven mouth in the back wall: brick surround, glowing fire box, dark throat
    brick = tmat("Oven_Brick", "brick", 0.85, tile=1.0)
    ow = min(1.9, 2 * iw - 0.6)
    mb.bmm((-ow / 2, D - 0.4, FLOOR_Z), (ow / 2, D, 2.3), brick, skip=("+y",))
    mb.face(((-0.55, D - 0.401, 0.85), (0.55, D - 0.401, 0.85), (0.55, D - 0.401, 1.3), (-0.55, D - 0.401, 1.3)),
            mat("Oven_Fire_Glow", lin("#ff6a10"), 0.6, emit=(1.0, 0.3, 0.04), emit_strength=3.0), out=(0, -1, 0))
    mb.bmm((-0.6, D - 0.6, 0.78), (0.6, D - 0.4, 0.85), M["steel"])
    # wooden peel leaning on the oven
    mb.box((ow / 2 + 0.1, D - 0.5, 1.2), (0.05, 0.05, 2.2), M["wood_plain"], rot=Ry(0.12))
    # bread racks on both side walls
    for s in (-1, 1):
        M4 = wall_left(iw, 1.55) if s < 0 else wall_right(iw, 1.55)
        shelf_unit(mb, M4, 1.9, 2.0, 0.5, F["bread_rows"], M["wood"], rows=4, uscale=1.0)
    # front counter with palm-frond crates full of bread
    counter(mb, (-iw + 0.08, 0.15, FLOOR_Z), (iw - 0.08, 0.75, 0.95), M["tile_white"], M["marble_dk"])
    weave = tmat("Crate_PalmFrond", "weave", 0.9, tile=0.5)
    nc = max(2, int((2 * iw - 0.3) / 0.62))
    for k in range(nc):
        cx = -iw + 0.25 + (k + 0.5) * (2 * iw - 0.5) / nc
        crate(mb, cx, 0.45, 0.95, 0.55, 0.45, 0.16, F["bread_top"], wood=weave, heap=0.07)
        loaves(mb, cx, 0.45, 0.95 + 0.16 + 0.04, 0.55, 0.45)
    # flour sacks
    for k, (sx, sy) in enumerate(((-iw + 0.35, 2.45), (-iw + 0.85, 2.5), (-iw + 0.55, 2.4))):
        mb.box((sx, sy, FLOOR_Z + 0.3 + (0.45 if k == 2 else 0)), (0.5, 0.35, 0.6 if k < 2 else 0.3),
               mat("Sack_Flour", lin("#e8e2d2"), 0.95))
    # cooling bread on the ledge outside (palm crates on the pavement)
    for k, cx in enumerate((-iw + 0.5, iw - 0.5)):
        crate(mb, cx, -0.55, 0.0, 0.6, 0.5, 0.18, F["bread_top"], wood=weave, heap=0.08)
        if k == 0:
            crate(mb, cx, -0.55, 0.26, 0.6, 0.5, 0.18, F["bread_top"], wood=weave, heap=0.08)
        loaves(mb, cx, -0.55, (0.26 if k == 0 else 0.0) + 0.18 + 0.05, 0.6, 0.5)
    return dict(sign="#f2c94c", text="#6b2e0f", lit=False, area="Downtown / Islamic Cairo")


FRUIT = {
    "orange": mat("Fruit_Orange", lin("#f08a0c"), 0.5),
    "banana": mat("Fruit_Banana", lin("#f2cf3a"), 0.5),
    "mango": mat("Fruit_Mango", lin("#e9a224"), 0.45),
    "pomegranate": mat("Fruit_Pomegranate", lin("#9c1a24"), 0.4),
    "cane": mat("SugarCane_Stalk", lin("#7d8a3a"), 0.6),
    "cane_node": mat("SugarCane_Node", lin("#5a4a22"), 0.7),
    "net": mat("Fruit_Net_Red", lin("#b0201c"), 0.8),
}
JUICE = {"asab": mat("Juice_SugarCane", lin("#c9c36a"), 0.25), "karkade": mat("Juice_Karkade", lin("#7a0a1a"), 0.15),
         "tamr": mat("Juice_TamrHindi", lin("#4a2208"), 0.15), "sobia": mat("Juice_Sobia", lin("#efe6d0"), 0.3),
         "mango": mat("Juice_Mango", lin("#f2a516"), 0.25)}


def glass_mug_at(mb, x, y, z, juice, r=0.045, h=0.16):
    s = mb.mark()
    mb.lathe([(r, 0), (r * 1.08, h)], 7, M["glass"], cap0=True)
    mb.lathe([(r * 0.92, 0.005), (r * 1.0, h * 0.85), (0, h * 0.85)], 7, juice, cap0=True)
    mb.transform_since(s, place(x, y, z))


def dispenser_at(mb, x, y, z, juice):
    s = mb.mark()
    mb.lathe([(0.13, 0), (0.13, 0.05)], 10, M["steel"], cap0=True)
    mb.lathe([(0.12, 0.05), (0.12, 0.5), (0.0, 0.52)], 10, M["glass"])
    mb.lathe([(0.11, 0.05), (0.11, 0.36), (0.0, 0.36)], 10, juice)
    mb.lathe([(0.125, 0.5), (0.125, 0.55), (0, 0.56)], 10, M["steel"])
    mb.cyl((0, -0.12, 0.1), (0, -0.17, 0.1), 0.015, 5, M["plastic_white"])
    mb.transform_since(s, place(x, y, z))


def fruit_string(mb, x, y, z_top, kind, n):
    """fruit hanging from the front rod: oranges in a red net, banana bunches, mangoes, pomegranates"""
    mb.cyl((x, y, z_top), (x, y, z_top - 0.12), 0.004, 3, M["black"], caps=False, smooth=False)
    zc = z_top - 0.12
    for k in range(n):
        if kind == "banana":
            for j in range(5):
                a = TAU * j / 5
                s = mb.mark()
                mb.sphere((0, 0, 0), 0.03, FRUIT["banana"], 6, 4, sz=3.2)
                mb.transform_since(s, place(x + 0.05 * math.cos(a), y + 0.05 * math.sin(a), zc - 0.1 - k * 0.22) @ Ry(0.3 * math.cos(a)) @ Rx(0.3 * math.sin(a)))
        else:
            r = {"orange": 0.045, "mango": 0.05, "pomegranate": 0.055}[kind]
            for j in range(3):
                a = TAU * j / 3 + k
                mb.sphere((x + r * 0.9 * math.cos(a), y + r * 0.9 * math.sin(a), zc - r - k * (2.1 * r)), r, FRUIT[kind], 6, 4,
                          sz=1.25 if kind == "mango" else 1.0)
        if kind == "orange" and k == 0:
            mb.cyl((x, y, zc), (x, y, zc - n * 0.095), 0.07, 5, FRUIT["net"], caps=False, smooth=False, r1=0.03)


# ------------------------------------------------------------------ 6. asab / juice bar
def build_juice(mb, sb, W):
    pil = M["tile_pattern"]
    iw = shell(mb, sb, W, dict(wall_lo=M["tile_pattern"], wall_hi=M["tile_pattern"], back_lo=M["tile_pattern"],
                               back_hi=M["tile_pattern"], floor=M["terrazzo"], light="cool", pil=pil,
                               sign_mat=sign_mat("Juice", "#2e8b57"), lit="#b8ff6b", awning=("#f2b705", "#2e8b57")))
    # mirrored side walls (gold frames)
    for s in (-1, 1):
        mirror_panel(mb, (s * iw, 1.75, 2.35), 2.1, 1.25, "-x" if s > 0 else "+x")
    # counter: sugar-cane press on the left end, mugs, Ramadan drink dispensers on the right end
    x0, x1 = -iw + 0.85, iw - 0.08
    counter(mb, (x0, 0.2, FLOOR_Z), (x1, 0.75, 1.05), M["tile_pattern"], M["steel"])
    px = x0 + 0.3
    mb.bmm((px - 0.22, 0.27, 1.05), (px + 0.22, 0.68, 1.45), M["steel"])
    for dz in (0.0, 0.11):
        mb.cyl((px - 0.18, 0.2, 1.52 + dz), (px + 0.18, 0.2, 1.52 + dz), 0.05, 8, M["steel_dk"])
    mb.cyl((px + 0.24, 0.48, 1.4), (px + 0.29, 0.48, 1.4), 0.26, 12, M["plastic_green"])
    mb.bmm((px - 0.06, 0.12, 1.12), (px + 0.06, 0.27, 1.2), M["steel"])
    nm = int((x1 - x0 - 1.0) / 0.12)
    for k in range(max(2, nm)):
        glass_mug_at(mb, px + 0.42 + k * 0.12, 0.35, 1.05, JUICE["asab"] if k % 3 else JUICE["mango"])
    nd = 3 if x1 - x0 > 2.3 else 2
    for k, j in enumerate(("karkade", "tamr", "sobia")[:nd]):
        dispenser_at(mb, x1 - 0.2 - k * 0.3, 0.55, 1.05, JUICE[j])
    # hanging fruit across the opening
    mb.cyl((-iw + 0.05, 0.3, 3.0), (iw - 0.05, 0.3, 3.0), 0.015, 6, M["steel"])
    kinds = ["orange", "banana", "mango", "pomegranate", "banana", "orange", "mango"]
    nf = int((2 * iw - 0.3) / 0.32)
    for k in range(nf):
        fruit_string(mb, -iw + 0.25 + k * (2 * iw - 0.5) / max(1, nf - 1), 0.3, 3.0, kinds[k % len(kinds)], 3)
    # sugar-cane bundle leaning by the left pilaster (inside)
    for k in range(12):
        a = TAU * k / 12
        bx, by = -iw + 0.2 + 0.07 * math.cos(a), 0.35 + 0.07 * math.sin(a)
        mb.cyl((bx, by, FLOOR_Z), (bx + 0.06, by + 0.02, 2.3 + 0.1 * math.sin(k)), 0.018, 5, FRUIT["cane"], caps=False)
    # back wall: menu + crate shelf with oranges, lemons, mangoes
    menu_board(mb, (0, D, 2.55), min(1.6, 2 * iw - 0.4), 0.8, "-y", "menu_juice", 1.5)
    mb.bmm((-iw + 0.1, D - 0.55, FLOOR_Z), (iw - 0.1, D, 0.6), M["tile_pattern"])
    nc = max(2, int((2 * iw - 0.3) / 0.55))
    for k in range(nc):
        cx = -iw + 0.15 + (k + 0.5) * (2 * iw - 0.3) / nc
        crate(mb, cx, D - 0.28, 0.6, 0.48, 0.4, 0.18, [F["orange"], F["lemon"], F["orange"], F["tomato"]][k % 4])
    return dict(sign="#2e8b57", text="#fff3b0", lit=True, area="Downtown / Islamic Cairo")


# ------------------------------------------------------------------ 7. pharmacy (green cross light box)
def green_cross_box(mb, x, z, y0=-0.2, y1=-0.95, size=0.75):
    """Egyptian pharmacy sign: plus-shaped green LED cross on a bracket, perpendicular to the facade
    (big faces towards +-X, glowing edges visible from the front too)."""
    green = glow("PharmacyCross_Green", "#12c74a", 4.0)
    core = glow("PharmacyCross_Core", "#9dffbe", 7.0)
    yc, t, w = (y0 + y1) / 2, 0.14, size * 0.34
    mb.bmm((x - t / 2, yc - w / 2, z - size / 2), (x + t / 2, yc + w / 2, z + size / 2), green)
    mb.bmm((x - t / 2, yc - size / 2, z - w / 2), (x + t / 2, yc + size / 2, z + w / 2), green)
    for sx in (-1, 1):
        xf = x + sx * (t / 2 + 0.004)
        mb.panel((xf, yc, z), w - 0.08, size - 0.08, "+x" if sx > 0 else "-x", core)
        mb.panel((xf, yc, z), size - 0.08, w - 0.08, "+x" if sx > 0 else "-x", core)
    for dz in (-0.18, 0.18):
        mb.bmm((x - 0.02, yc + w / 2, z + dz - 0.02), (x + 0.02, 0.0, z + dz + 0.02), M["steel_dk"])
    mb.bmm((x - 0.05, -0.02, z - 0.3), (x + 0.05, 0.0, z + 0.3), M["steel_dk"])


def build_pharmacy(mb, sb, W):
    pil = mat("Pilaster_Composite_White", lin("#eef0ee"), 0.3, 0.1)
    iw = shell(mb, sb, W, dict(wall_lo=M["paint_white"], wall_hi=M["paint_white"], floor=M["marble"], light="cool",
                               light_rows=(0.5, 1.45, 2.4), pil=pil, plinth=M["marble_dk"],
                               sign_mat=sign_mat("Pharmacy", "#f7f7f5"), lit="#21d45a"))
    goods = mat("Shelf_Medicines", (1, 1, 1), 0.45, image=IM["goods_pharm"], tile=1.0)
    for s in (-1, 1):
        M4 = wall_left(iw, 1.45) if s < 0 else wall_right(iw, 1.45)
        shelf_unit(mb, M4, 2.5, 2.6, 0.32, goods, M["white_gloss"], rows=6)
    shelf_unit(mb, wall_back(0, 0.0), 2 * iw - 0.7, 2.6, 0.32, goods, M["white_gloss"], rows=6)
    # dispensing counter with glass top + monitor
    glass_counter(mb, (-iw + 0.45, 1.85, FLOOR_Z), (iw - 0.45, 2.3, 1.0), goods_top=goods, frame=M["alu"])
    mb.bmm((0.25, 2.05, 1.0), (0.6, 2.12, 1.28), M["black"])
    mb.panel((0.425, 2.049, 1.15), 0.32, 0.2, "-y", mat("Monitor_Screen_Blue", lin("#2a5fa8"), 0.2, emit=(0.3, 0.55, 1.0),
                                                           emit_strength=1.2))
    # weighing scale by the door + gondola in wide shops
    sx = -iw + 0.45
    mb.bmm((sx - 0.2, 0.25, FLOOR_Z), (sx + 0.2, 0.6, 0.08), M["steel"])
    mb.cyl((sx, 0.55, 0.08), (sx, 0.55, 1.2), 0.03, 6, M["steel"])
    mb.cyl((sx, 0.55, 1.3), (sx, 0.5, 1.3), 0.14, 12, M["plastic_white"])
    if iw > 1.8:
        for rz in (0.0, math.pi):
            shelf_unit(mb, place(0.2, 1.05, 0, rz), 1.1, 1.35, 0.25, goods, M["white_gloss"], rows=3)
    green_cross_box(mb, W / 2 - 0.11, 2.72)
    return dict(sign="#f7f7f5", text="#0a8f3c", lit=True, area="Downtown / Islamic Cairo")


# ------------------------------------------------------------------ 8. mobile phone shop (network-neutral)
def build_mobile(mb, sb, W):
    pil = mat("Pilaster_Composite_Grey", lin("#b8bcc0"), 0.3, 0.3)
    iw = shell(mb, sb, W, dict(wall_lo=M["white_gloss"], wall_hi=M["paint_white"], floor=M["marble"], light="cool",
                               light_rows=(0.45, 1.25, 2.05, 2.75), pil=pil, plinth=M["marble_dk"],
                               sign_mat=sign_mat("Mobile", "#f4f4f4"), lit="#ffffff"))
    phones = mat("PhoneWall_Display", (1, 1, 1), 0.3, image=IM["phones"], emit_image=True, emit_strength=0.7)
    pw = 2 * iw - 0.5
    mb.bmm((-pw / 2 - 0.05, D - 0.06, 0.95), (pw / 2 + 0.05, D, 2.55), M["white_gloss"])
    mb.panel((0, D - 0.061, 1.75), pw, 1.5, "-y", phones, uv=(0, 0, pw / 1.2, 1))
    mb.bmm((-pw / 2, D - 0.12, 2.55), (pw / 2, D - 0.06, 2.6), M["light_cool"])
    glass_counter(mb, (-iw + 0.35, 1.55, FLOOR_Z), (iw - 0.35, 2.0, 1.0), goods_top=phones, frame=M["alu"])
    stool(mb, -0.35, 1.2, M["black"], 0.65)
    if iw > 1.8:
        stool(mb, 0.45, 1.2, M["black"], 0.65)
    # promo light boxes (no brands) on the left wall, accessories peg wall on the right
    posters = [mat("Poster_Promo_%s" % k, (1, 1, 1), 0.4, image=IM["poster_" + k], emit_image=True, emit_strength=1.2)
               for k in "abc"]
    for k, y in enumerate((0.85, 2.05)):
        mb.bmm((-iw, y - 0.5, 1.15), (-iw + 0.05, y + 0.5, 2.65), M["alu"])
        mb.panel((-iw + 0.051, y, 1.9), 0.92, 1.4, "+x", posters[k])
    mb.bmm((iw - 0.04, 0.4, 1.0), (iw, 2.6, 2.6), M["white_gloss"])
    mb.panel((iw - 0.041, 1.5, 1.8), 2.1, 1.5, "-x", mat("PegWall_Accessories", (1, 1, 1), 0.5,
                                                          image=IM["goods_snacks"]), uv=(0, 0, 2, 1))
    # A-frame promo stand on the pavement
    for s in (-1, 1):
        mb.box((iw - 0.45, -0.6 + s * 0.12, 0.55), (0.6, 0.03, 1.1), M["alu"], rot=Rx(s * 0.2))
    s0 = mb.mark()
    mb.panel((0, -0.017, 0.55), 0.52, 0.95, "-y", posters[2])
    mb.transform_since(s0, place(iw - 0.45, -0.72, 0.0) @ Rx(-0.2))
    return dict(sign="#f4f4f4", text="#202124", lit=True, area="Downtown")


# ------------------------------------------------------------------ 9. grocery (bakala)
def build_grocery(mb, sb, W):
    pil = M["tile_white"]
    iw = shell(mb, sb, W, dict(wall_lo=M["paint_yellow"], wall_hi=M["paint_yellow"], floor=M["terrazzo_g"], light="cool",
                               pil=pil, sign_mat=sign_mat("Grocery", "#b5121b"), awning=("#c1121f", "#f1f1f1")))
    goods = mat("Shelf_Groceries", (1, 1, 1), 0.5, image=IM["goods_groc"], tile=1.0)
    for s in (-1, 1):
        M4 = wall_left(iw, 1.75) if s < 0 else wall_right(iw, 1.75)
        shelf_unit(mb, M4, 2.3, 2.7, 0.4, goods, M["wood"], rows=4)
    shelf_unit(mb, wall_back(-0.4, 0), 2 * iw - 1.0, 2.7, 0.4, goods, M["wood"], rows=4, uscale=1.3)
    # drinks fridge at the back right
    fx = iw - 0.45
    mb.bmm((fx - 0.38, D - 0.7, FLOOR_Z), (fx + 0.38, D - 0.02, 2.0), M["white_gloss"])
    mb.panel((fx, D - 0.701, 1.0), 0.62, 1.55, "-y",
             mat("Fridge_Drinks_Lit", (1, 1, 1), 0.2, image=IM["goods_snacks"], emit_image=True, emit_strength=0.9))
    mb.bmm((fx - 0.38, D - 0.72, 1.82), (fx + 0.38, D - 0.7, 2.0), M["plastic_blue"])
    # counter with scale + till near the door
    cx0, cx1 = iw - 1.05, iw - 0.08
    counter(mb, (cx0, 0.35, FLOOR_Z), (cx1, 1.0, 0.95), M["wood"], M["glass_tint"])
    mb.bmm((cx0 + 0.1, 0.5, 0.95), (cx0 + 0.45, 0.8, 1.02), M["plastic_white"])
    mb.bmm((cx0 + 0.6, 0.55, 0.95), (cx0 + 0.85, 0.85, 1.1), M["black"])
    # open sacks of rice / lentils / beans
    tops = [mat("Bulk_Rice", lin("#efe8d8"), 0.9), mat("Bulk_Lentils", lin("#d9772b"), 0.9),
            mat("Bulk_Beans", lin("#7a3d1c"), 0.8)]
    for k in range(3 if iw > 1.8 else 2):
        sx = -iw + 0.35 + k * 0.42
        mb.bmm((sx - 0.18, 0.45, FLOOR_Z), (sx + 0.18, 0.8, 0.55), M["sack"], skip=("+z",))
        mb.face(((sx - 0.17, 0.46, 0.5), (sx + 0.17, 0.46, 0.5), (sx + 0.17, 0.79, 0.53), (sx - 0.17, 0.79, 0.53)), tops[k])
    # hanging snack strips either side of the opening
    snacks = mat("Snack_Strips", (1, 1, 1), 0.4, image=IM["goods_snacks"])
    for s in (-1, 1):
        mb.panel((s * (iw - 0.2), 0.1, 2.35), 0.3, 1.25, "-y", snacks, uv=(0.1 + 0.3 * (s > 0), 0, 0.35 + 0.3 * (s > 0), 1))
    # produce crates on a two-step stand outside (either side of the door)
    prod = [F["tomato"], F["orange"], F["potato"], F["pepper"], F["lemon"]]
    k = 0
    for s in (-1, 1):
        xa, xb = (-iw + 0.05, -0.45) if s < 0 else (0.45, iw - 0.05)
        mb.bmm((xa, -0.95, 0), (xb, -0.15, 0.25), M["wood"])
        mb.bmm((xa, -0.5, 0.25), (xb, -0.15, 0.5), M["wood"])
        n = max(1, int((xb - xa) / 0.5))
        for j in range(n):
            cx = xa + (j + 0.5) * (xb - xa) / n
            crate(mb, cx, -0.73, 0.25, (xb - xa) / n - 0.04, 0.4, 0.16, prod[k % 5]); k += 1
            crate(mb, cx, -0.33, 0.5, (xb - xa) / n - 0.04, 0.34, 0.16, prod[k % 5]); k += 1
    return dict(sign="#b5121b", text="#fff4d6", lit=False, area="Downtown / Islamic Cairo")


# ------------------------------------------------------------------ 10. clothes
def mannequin(mb, x, y, rz, dress, skin):
    s = mb.mark()
    mb.cyl((0, 0, FLOOR_Z), (0, 0, FLOOR_Z + 0.03), 0.18, 10, M["steel"])
    mb.cyl((0, 0, 0.03), (0, 0, 0.2), 0.015, 4, M["steel"])
    mb.lathe([(0.0, 0.2), (0.24, 0.2), (0.21, 0.7), (0.16, 1.05), (0.15, 1.15), (0.18, 1.32), (0.2, 1.42), (0.12, 1.5),
              (0.05, 1.53)], 10, dress, sy=0.65)
    mb.lathe([(0.05, 1.53), (0.045, 1.62)], 6, skin)
    mb.sphere((0, 0, 1.72), 0.1, skin, 8, 5, sz=1.2)
    for sx in (-1, 1):
        mb.cyl((sx * 0.2, 0, 1.42), (sx * 0.24, 0.02, 0.95), 0.04, 6, dress)
        mb.cyl((sx * 0.24, 0.02, 0.95), (sx * 0.25, 0.0, 0.78), 0.03, 5, skin)
    mb.transform_since(s, place(x, y, 0, rz))


def garment_rail(mb, xw, y0, y1, z, inward, drop, palette):
    mb.cyl((xw, y0, z), (xw, y1, z), 0.012, 6, M["steel"])
    n = int((y1 - y0) / 0.11)
    for k in range(n):
        yy = y0 + 0.05 + k * (y1 - y0 - 0.1) / max(1, n - 1)
        m = palette[k % len(palette)]
        mb.bmm((xw - 0.25, yy - 0.012, z - drop), (xw + 0.25, yy + 0.012, z - 0.05), m)


def build_clothes(mb, sb, W):
    pil = M["marble"]
    iw = shell(mb, sb, W, dict(wall_lo=M["wood"], wall_hi=M["paint_cream"], floor=M["marble"], light="warm",
                               light_rows=(0.6, 1.5, 2.4), pil=pil, plinth=M["marble_dk"],
                               sign_mat=sign_mat("Clothes", "#151515"), lit="#ffd27a"))
    cols = [mat("Cloth_" + k, lin(h), 0.85) for k, h in (("Navy", "#1d3557"), ("Red", "#c1121f"), ("Cream", "#efe6d0"),
                                                         ("Teal", "#2a9d8f"), ("Black", "#1b1b1f"), ("Mustard", "#d4a017"),
                                                         ("Rose", "#e5989b"), ("Olive", "#606c38"), ("Sky", "#8ecae6"))]
    skin = mat("Mannequin_Matte_White", lin("#e8e4dc"), 0.5)
    nm = 3 if iw > 1.8 else 2
    for k in range(nm):
        x = -iw + 0.55 + k * (2 * iw - 1.1) / max(1, nm - 1)
        mannequin(mb, x, 0.55, 0.0, cols[(k * 3 + 1) % len(cols)], skin)
    garment_rail(mb, -iw + 0.3, 1.0, 2.75, 1.75, 1, 1.05, cols)
    garment_rail(mb, iw - 0.3, 1.0, 2.75, 2.2, -1, 0.6, cols[3:] + cols[:3])
    garment_rail(mb, iw - 0.3, 1.0, 2.75, 1.25, -1, 0.6, cols[5:] + cols[:5])
    for xw in (-iw + 0.3, iw - 0.3):
        mb.cyl((xw, 0.95, FLOOR_Z), (xw, 0.95, 2.25), 0.015, 5, M["steel"])
        mb.cyl((xw, 2.8, FLOOR_Z), (xw, 2.8, 2.25), 0.015, 5, M["steel"])
    shelf_unit(mb, wall_back(0, 0.9), 2 * iw - 0.5, 2.0, 0.4,
               mat("Shelf_FoldedClothes", (1, 1, 1), 0.7, image=IM["goods_clothes"]), M["wood_plain"], rows=5)
    counter(mb, (-0.6, 2.25, FLOOR_Z), (0.6, 2.6, 0.9), M["wood_plain"], M["marble"])
    for k, x in enumerate((-iw * 0.5, iw * 0.5)):
        lamp_shade(mb, x, 1.6, HC, 0.5, M["gold_frame"])
    return dict(sign="#151515", text="#d4af37", lit=True, area="Downtown (Talaat Harb)")


GLASS = [mat("Fanous_Glass_Red", lin("#e0221a"), 0.15, emit=lin("#ff3a1e"), emit_strength=2.5),
         mat("Fanous_Glass_Green", lin("#1fa64a"), 0.15, emit=lin("#3cff6a"), emit_strength=2.5),
         mat("Fanous_Glass_Blue", lin("#2050d8"), 0.15, emit=lin("#3c78ff"), emit_strength=2.8),
         mat("Fanous_Glass_Amber", lin("#f5a312"), 0.15, emit=lin("#ffb02a"), emit_strength=2.5),
         mat("Fanous_Glass_Purple", lin("#8a2be2"), 0.15, emit=lin("#b25cff"), emit_strength=2.5)]
M_FAN_FRAME = mat("Fanous_Frame_Brass", lin("#8a6a2a"), 0.4, 1.0)


def lantern(mb, x, y, z_top, h, glass, drop=0.15, hang=True, z_base=None):
    """hexagonal fanous: tin/brass frame, coloured glowing glass. Hung from z_top (or standing on z_base)."""
    s = mb.mark()
    f, g = M_FAN_FRAME, glass
    prof = [(0.0, 0.0), (0.18, 0.02), (0.3, 0.2), (0.27, 0.3), (0.27, 0.6), (0.34, 0.66), (0.1, 0.9), (0.035, 0.95),
            (0.035, 1.0)]
    mats = [f, g, f, g, f, g, f, f]
    mb.lathe([(r * h, z * h) for r, z in prof], 6, mats, smooth=False, phase=math.pi / 6)
    if hang:
        mb.cyl((0, 0, h), (0, 0, h + drop), 0.004, 3, M["black"], caps=False, smooth=False)
        mb.transform_since(s, place(x, y, z_top - h - drop))
    else:
        mb.transform_since(s, place(x, y, z_base))


# ------------------------------------------------------------------ 11. fawanees (Ramadan lantern shop, Islamic Cairo)
def build_lanterns(mb, sb, W):
    kh = tmat("Fabric_Khayamiya", "khayamiya", 0.85, tile=1.0)
    iw = shell(mb, sb, W, dict(wall_lo=M["wood_dk"], wall_hi=kh, back_hi=kh, dado=1.0, floor=M["tile_pattern2"],
                               light="warm", light_cols=1, light_rows=(1.5,), pil=M["wood_dk"], plinth=M["wood_dk"],
                               sign_mat=sign_mat("Lanterns", "#8b1a1a"), lit="#ffcf5a", awning=("#c8231b", "#f2c23a")))
    rnd = random.Random(7)
    # three rails of hanging lanterns inside
    for y in (0.55, 1.35, 2.2):
        mb.cyl((-iw, y, HC - 0.15), (iw, y, HC - 0.15), 0.012, 5, M["steel_dk"])
        n = int(2 * iw / 0.46)
        for k in range(n):
            x = -iw + 0.25 + k * (2 * iw - 0.5) / max(1, n - 1)
            hh = rnd.choice((0.35, 0.45, 0.55, 0.7))
            lantern(mb, x + rnd.uniform(-0.04, 0.04), y + rnd.uniform(-0.05, 0.05), HC - 0.15, hh, GLASS[(k + int(y * 3)) % 5],
                    drop=rnd.uniform(0.05, 0.45))
    # stepped shelf on the back wall with standing lanterns
    for t, (yy, zz) in enumerate(((D - 0.55, 0.45), (D - 0.2, 0.95))):
        mb.bmm((-iw + 0.05, yy - 0.18, zz - 0.04), (iw - 0.05, yy + 0.18, zz), M["wood_dk"])
        n = int((2 * iw - 0.2) / 0.34)
        for k in range(n):
            lantern(mb, -iw + 0.2 + k * (2 * iw - 0.4) / max(1, n - 1), yy, 0, 0.26 + 0.05 * (k % 2), GLASS[(k + t) % 5],
                    hang=False, z_base=zz)
    mb.bmm((-iw + 0.05, D - 0.75, FLOOR_Z), (iw - 0.05, D, 0.41), M["wood_dk"])
    # outside: low bench with lanterns + a row hanging under the awning
    for s in (-1, 1):
        xa, xb = (-iw, -0.5) if s < 0 else (0.5, iw)
        mb.bmm((xa, -0.85, 0), (xb, -0.35, 0.4), M["wood_dk"])
        n = max(1, int((xb - xa) / 0.32))
        for k in range(n):
            lantern(mb, xa + 0.16 + k * (xb - xa - 0.32) / max(1, n - 1), -0.6, 0, 0.42 + 0.1 * (k % 2),
                    GLASS[(k + (s > 0) * 2) % 5], hang=False, z_base=0.4)
    mb.cyl((-W / 2 + 0.1, -0.95, H - 0.62), (W / 2 - 0.1, -0.95, H - 0.62), 0.012, 5, M["steel_dk"])
    n = int((W - 0.4) / 0.5)
    for k in range(n):
        lantern(mb, -W / 2 + 0.3 + k * (W - 0.6) / max(1, n - 1), -0.95, H - 0.62, 0.4, GLASS[(k + 1) % 5], drop=0.08)
    return dict(sign="#8b1a1a", text="#f6d36b", lit=True, area="Islamic Cairo (Al-Hussein / Khan el-Khalili)")


# ------------------------------------------------------------------ 12. sit-down restaurant / grill
def build_restaurant(mb, sb, W):
    iw = shell(mb, sb, W, dict(wall_lo=M["wood"], wall_hi=M["paint_peach"], back_lo=M["wood"],
                               back_hi=tmat("Wall_Brick_Exposed", "brick", 0.85, tile=1.0), dado=1.1, floor=M["checker"],
                               light="warm", light_cols=1, light_rows=(1.4,), pil=M["wood_dk"], plinth=M["marble_dk"],
                               sign_mat=sign_mat("Restaurant", "#3b2314"), lit="#ffb54a", awning=("#7a1c1c", "#efe1c6")))
    # grill counter at the back with hood + glowing coals + kofta skewers
    gx0, gx1 = -iw + 0.15, min(iw - 0.15, -iw + 2.4)
    counter(mb, (gx0, D - 0.75, FLOOR_Z), (gx1, D - 0.05, 0.95), M["tile_white"], M["steel"])
    mb.face(((gx0 + 0.1, D - 0.65, 0.96), (gx1 - 0.1, D - 0.65, 0.96), (gx1 - 0.1, D - 0.15, 0.96), (gx0 + 0.1, D - 0.15, 0.96)),
            mat("Grill_Coals_Glow", lin("#ff5a14"), 0.7, emit=(1.0, 0.33, 0.06), emit_strength=6.0), out=(0, 0, 1))
    kofta = mat("Food_Kofta", lin("#5a2a12"), 0.7)
    for k in range(int((gx1 - gx0 - 0.2) / 0.09)):
        x = gx0 + 0.15 + k * 0.09
        mb.cyl((x, D - 0.7, 1.0), (x, D - 0.1, 1.0), 0.005, 3, M["steel"], caps=False, smooth=False)
        mb.cyl((x, D - 0.55, 1.0), (x, D - 0.25, 1.0), 0.02, 5, kofta)
    mb.bmm((gx0 - 0.05, D - 0.85, 2.3), (gx1 + 0.05, D, 2.7), M["steel"])
    mb.bmm((gx0 + 0.15, D - 0.6, 2.7), (gx1 - 0.15, D, HC), M["steel"])
    menu_board(mb, (iw, 1.6, 2.35), 1.3, 0.75, "-x", "menu_rest", 1.2, frame=M["wood_dk"])
    # tables with cloths + chairs
    cloth = mat("TableCloth_Checked", lin("#e9e2d0"), 0.8)
    seat = mat("Chair_Wood_Restaurant", lin("#4a2a14"), 0.5)
    spots = [(-iw + 0.75, 0.9), (0.6, 0.95), (-iw + 0.75, 1.95), (0.6, 1.95)]
    for (tx, ty) in spots:
        if tx + 0.5 > iw:
            continue
        table(mb, tx, ty, cloth, False, 0.7, 0.76, leg=M["wood_dk"])
        chair(mb, tx - 0.55, ty, -math.pi / 2, seat, M["wood_dk"])
        chair(mb, tx + 0.55, ty, math.pi / 2, seat, M["wood_dk"])
        lamp_shade(mb, tx, ty, HC, 0.85, mat("Lamp_Shade_Copper", lin("#b8643a"), 0.35, 0.8))
    return dict(sign="#3b2314", text="#f3e3c3", lit=True, area="Downtown")


# ------------------------------------------------------------------ 13. bank branch (glass front + ATM)
def build_bank(mb, sb, W):
    stone = tmat("Cladding_Stone_Beige", "stone", 0.5, tile=1.6)
    iw = shell(mb, sb, W, dict(wall_lo=M["paint_white"], wall_hi=M["paint_white"], floor=M["marble"], light="cool",
                               light_rows=(0.6, 1.5, 2.4), pil=stone, plinth=M["marble_dk"],
                               sign_mat=sign_mat("Bank", "#14305a"), lit="#ffffff"))
    # stone pier with the ATM on the left, glass front with sliding doors on the rest
    ax1 = -iw + 1.0
    mb.bmm((-iw, -0.08, FLOOR_Z), (ax1, 0.3, OPEN_TOP), stone, skip=("-z",))
    mb.bmm((-iw, -0.08, OPEN_TOP), (iw, 0.3, OPEN_TOP + 0.001), stone, skip=("-z", "+z"))
    acx = (-iw + ax1) / 2
    mb.bmm((acx - 0.33, -0.1, 0.9), (acx + 0.33, 0.12, 1.95), M["steel_dk"])
    mb.bmm((acx - 0.36, -0.22, 1.95), (acx + 0.36, -0.08, 2.0), M["steel_dk"])
    mb.panel((acx, -0.101, 1.6), 0.36, 0.27, "-y", mat("ATM_Screen", lin("#1d4f8f"), 0.2, emit=(0.25, 0.55, 1.0),
                                                       emit_strength=2.5))
    mb.box((acx, -0.13, 1.22), (0.32, 0.12, 0.04), M["steel"], rot=Rx(-0.5))
    mb.bmm((acx + 0.12, -0.105, 1.35), (acx + 0.25, -0.1, 1.38), glow("ATM_CardSlot", "#3cff6a", 3))
    mb.bmm((acx - 0.2, -0.105, 1.02), (acx + 0.2, -0.1, 1.05), M["black"])
    # glazing: fixed panes + sliding door pair (one leaf slid open)
    gx0, gx1, gy = ax1, iw, 0.2
    for x in (gx0, gx0 + (gx1 - gx0) * 0.25, gx0 + (gx1 - gx0) * 0.75, gx1):
        mb.bmm((x - 0.03, gy - 0.04, FLOOR_Z), (x + 0.03, gy + 0.04, OPEN_TOP), M["alu"])
    mb.bmm((gx0, gy - 0.04, OPEN_TOP - 0.25), (gx1, gy + 0.04, OPEN_TOP), M["alu"])
    for xa, xb in ((gx0, gx0 + (gx1 - gx0) * 0.25), (gx0 + (gx1 - gx0) * 0.75, gx1)):
        mb.face(((xa, gy, FLOOR_Z), (xb, gy, FLOOR_Z), (xb, gy, OPEN_TOP - 0.25), (xa, gy, OPEN_TOP - 0.25)), M["glass"],
                out=(0, -1, 0))
    dw = (gx1 - gx0) * 0.25
    dc = gx0 + (gx1 - gx0) * 0.5
    for xa, yy in ((dc - dw - 0.05, gy + 0.07), (dc + 0.6, gy - 0.07)):
        mb.bmm((xa, yy - 0.015, FLOOR_Z), (xa + dw, yy + 0.015, OPEN_TOP - 0.25), M["alu"], skip=("-y", "+y"))
        mb.face(((xa, yy, FLOOR_Z), (xa + dw, yy, FLOOR_Z), (xa + dw, yy, OPEN_TOP - 0.25), (xa, yy, OPEN_TOP - 0.25)),
                M["glass"], out=(0, -1, 0))
    # tellers counter with glass screens, queue display, waiting chairs, plant
    counter(mb, (-iw + 0.2, 2.25, FLOOR_Z), (iw - 0.2, 2.7, 1.05), M["wood_plain"], M["marble"])
    mb.bmm((-iw + 0.2, 2.45, 1.05), (iw - 0.2, 2.47, 1.75), M["glass"])
    mb.bmm((-0.5, D - 0.05, 2.55), (0.5, D, 2.85), M["black"])
    mb.panel((0, D - 0.051, 2.7), 0.9, 0.22, "-y", glow("Queue_Display_Red", "#ff2a1a", 3.0))
    seat = mat("Chair_Leather_Blue", lin("#1e3a6e"), 0.5)
    for k in range(3 if iw > 1.8 else 2):
        chair(mb, -0.2 + k * 0.5, 1.3, math.pi, seat, M["steel"])
    s = mb.mark()
    mb.lathe([(0.16, 0), (0.2, 0.45)], 10, M["plastic_white"], cap0=True)
    mb.transform_since(s, place(iw - 0.35, 0.65, FLOOR_Z))
    mb.sphere((iw - 0.35, 0.65, 0.95), 0.32, mat("Plant_Leaves", lin("#2f6b2a"), 0.7), 8, 6, sz=1.4)
    return dict(sign="#14305a", text="#ffffff", lit=True, area="Downtown (Talaat Harb / Kasr El Nil)")


# ------------------------------------------------------------------ 14. hotel / pension entrance (narrow)
def build_hotel(mb, sb, W, blade):
    stone = tmat("Cladding_Stone_Grey", "stone_grey", 0.5, tile=1.6)
    iw = shell(mb, sb, W, dict(wall_lo=M["marble"], wall_hi=M["paint_cream"], dado=1.0, floor=M["marble"], light="warm",
                               light_cols=1, light_rows=(1.2, 2.4), pil=stone, plinth=M["marble_dk"],
                               shutter=M["shutter"], sign_mat=sign_mat("Hotel", "#1c2a44"), lit="#ffd27a"))
    # marble steps out to the pavement
    mb.bmm((-iw - 0.1, -0.42, 0), (iw + 0.1, -0.12, 0.08), M["marble"], skip=("-z",))
    # double door: wooden frames with glass, both leaves swung open inwards
    door_wood = mat("Door_Wood_Varnish", lin("#4a2412"), 0.45)
    dh = OPEN_TOP - 0.55
    for s in (-1, 1):
        hx = s * (iw - 0.05)
        leaf = iw - 0.08
        st = mb.mark()
        mb.bmm((0, -0.03, FLOOR_Z), (-s * leaf, 0.03, dh), door_wood, skip=())
        mb.bmm((-s * 0.12, -0.035, 0.9), (-s * (leaf - 0.12), 0.035, dh - 0.15), M["glass_tint"])
        mb.cyl((-s * (leaf - 0.08), -0.06, 1.0), (-s * (leaf - 0.08), -0.06, 1.3), 0.012, 5, M["brass"])
        mb.transform_since(st, place(hx, 0.1, 0, -s * 1.25))
    # transom (fanlight) above the door
    mb.bmm((-iw, 0.05, dh), (iw, 0.12, dh + 0.06), door_wood)
    mb.face(((-iw, 0.08, dh + 0.06), (iw, 0.08, dh + 0.06), (iw, 0.08, OPEN_TOP), (-iw, 0.08, OPEN_TOP)), M["glass_tint"],
            out=(0, -1, 0))
    for k in range(5):
        x = -iw + (k + 1) * 2 * iw / 6
        mb.bmm((x - 0.015, 0.07, dh + 0.06), (x + 0.015, 0.09, OPEN_TOP), M["black"])
    # lobby: stairs going up at the back, old cage lift on the side, brass plaques
    for k in range(9):
        y0 = 1.6 + k * 0.17
        mb.bmm((-iw + 0.05, y0, FLOOR_Z), (iw * 0.25, min(D, y0 + 0.17), FLOOR_Z + 0.17 * (k + 1)), M["marble"])
    mb.cyl((iw * 0.25 + 0.03, 1.6, 1.0), (iw * 0.25 + 0.03, D, 2.5), 0.02, 6, M["wood_plain"])
    mb.bmm((iw - 0.05, 1.7, FLOOR_Z), (iw, 2.7, 2.3), M["steel_dk"])
    for k in range(9):
        y = 1.75 + k * 0.11
        mb.bmm((iw - 0.08, y - 0.008, FLOOR_Z), (iw - 0.06, y + 0.008, 2.25), M["black"])
    plaque = mat("Hotel_Plaques_Brass", lin("#c9a24a"), 0.3, 0.9)
    for k in range(3):
        mb.bmm((-iw, 0.5 + k * 0.35, 1.5), (-iw + 0.02, 0.8 + k * 0.35, 1.9), plaque)
    lamp_shade(mb, 0, 0.9, HC, 0.5, M["gold_frame"], r=0.22)
    # vertical blade sign on the right pilaster (separate object)
    bx = W / 2 - 0.11
    by0, by1, bz0, bz1 = -0.88, -0.24, 2.05, 4.35
    blade.bmm((bx - 0.07, by0, bz0), (bx + 0.07, by1, bz1), sign_mat("HotelBlade", "#1c2a44"))
    g = glow("SignEdge_ffd27a", "#ffd27a", 6.0)
    for xs in (-1, 1):
        x0 = bx + xs * 0.07
        x1 = x0 + xs * 0.02
        for zz in (bz0, bz1 - 0.04):
            mb.bmm((min(x0, x1), by0, zz), (max(x0, x1), by1, zz + 0.04), g)
        mb.bmm((min(x0, x1), by0, bz0), (max(x0, x1), by0 + 0.04, bz1), g)
    for dz in (bz0 + 0.2, bz1 - 0.2):
        mb.bmm((bx - 0.02, by1, dz - 0.02), (bx + 0.02, 0.0, dz + 0.02), M["steel_dk"])
    extra = [{"name": "SignBlade", "center": [bx, (by0 + by1) / 2, (bz0 + bz1) / 2], "size": [by1 - by0, bz1 - bz0],
              "faces": "both +X and -X (vertical text)", "halfThickness": 0.07}]
    return dict(sign="#1c2a44", text="#ffd27a", lit=True, area="Downtown (Talaat Harb pensions)", extra=extra)


# ------------------------------------------------------------------ 15. Khan el-Khalili brass & copper lamps
def brass_lamp(mb, x, y, z_top, h, metal, glowm, drop):
    s = mb.mark()
    prof = [(0.0, 0.0), (0.06, 0.02), (0.2, 0.12), (0.3, 0.3), (0.32, 0.45), (0.26, 0.62), (0.12, 0.8), (0.05, 0.92),
            (0.03, 1.0)]
    mats = [metal, metal, glowm, metal, metal, metal, metal, metal]
    mb.lathe([(r * h, z * h) for r, z in prof], 8, mats, smooth=True)
    mb.cyl((0, 0, h), (0, 0, h + drop), 0.005, 3, M["black"], caps=False, smooth=False)
    mb.transform_since(s, place(x, y, z_top - h - drop))


def build_brass(mb, sb, W):
    old = tmat("Plaster_Old_Ochre", "plaster_old", 0.9, tile=2.0)
    iw = shell(mb, sb, W, dict(wall_lo=M["wood_dk"], wall_hi=old, back_hi=old, dado=1.0,
                               floor=tmat("Floor_Stone_Old", "stone_grey", 0.8, tile=1.2), light="warm", light_cols=1,
                               light_rows=(0.9, 2.2), pil=M["wood_dk"], plinth=M["wood_dk"],
                               sign_mat=sign_mat("Brass", "#2b1a10")))
    glowm = mat("BrassLamp_Pierced_Glow", lin("#c8781e"), 0.4, emit=(1.0, 0.4, 0.08), emit_strength=0.9)
    rnd = random.Random(11)
    metals = [M["brass"], M["copper"], M["brass"], mat("Brass_Antique", lin("#8a6a2a"), 0.4, 1.0)]
    for y in (0.6, 1.5, 2.4):
        mb.cyl((-iw, y, HC - 0.12), (iw, y, HC - 0.12), 0.012, 5, M["steel_dk"])
        n = int(2 * iw / 0.5)
        for k in range(n):
            x = -iw + 0.28 + k * (2 * iw - 0.56) / max(1, n - 1)
            brass_lamp(mb, x, y + rnd.uniform(-0.05, 0.05), HC - 0.12, rnd.choice((0.35, 0.45, 0.55)),
                       metals[(k + int(y * 2)) % 4], glowm, rnd.uniform(0.1, 0.6))
    # engraved trays on the side + back walls
    for s in (-1, 1):
        xw = s * iw
        for k, (yy, zz, r) in enumerate(((0.7, 1.55, 0.32), (1.5, 1.45, 0.4), (2.35, 1.6, 0.3), (1.0, 2.35, 0.25),
                                         (2.0, 2.4, 0.28))):
            mb.cyl((xw, yy, zz), (xw - s * 0.025, yy, zz), r, 16, metals[(k + (s > 0)) % 4])
            mb.cyl((xw - s * 0.025, yy, zz), (xw - s * 0.03, yy, zz), r * 0.6, 12, metals[(k + 1) % 4], caps=False)
    for k in range(max(2, int(2 * iw / 0.75))):
        x = -iw + 0.45 + k * 0.75
        if x > iw - 0.3:
            break
        mb.cyl((x, D, 2.4), (x, D - 0.025, 2.4), 0.3, 16, metals[k % 4])
    # shelf with dallah coffee pots + plates on the back wall
    mb.bmm((-iw + 0.05, D - 0.35, 0.95), (iw - 0.05, D, 1.0), M["wood_dk"])
    mb.bmm((-iw + 0.05, D - 0.35, FLOOR_Z), (iw - 0.05, D, 0.95), M["wood_dk"])
    for k in range(int((2 * iw - 0.3) / 0.28)):
        kettle_at(mb, -iw + 0.25 + k * 0.28, D - 0.18, 1.0, metals[k % 4], 0.9)
    # outside: trays leaning on the pilasters + a hanging row at the front
    for s in (-1, 1):
        for k in range(2):
            rot = Rx(math.radians(78))
            st = mb.mark()
            mb.cyl((0, 0, 0), (0, 0, 0.02), 0.32 - 0.07 * k, 16, metals[(k + (s > 0)) % 4])
            mb.transform_since(st, place(s * (W / 2 - 0.3), -0.2 - k * 0.05, 0.33 - 0.07 * k) @ rot)
    mb.cyl((-W / 2 + 0.1, -0.5, H - 0.48), (W / 2 - 0.1, -0.5, H - 0.48), 0.012, 5, M["steel_dk"])
    for k in range(int((W - 0.4) / 0.55)):
        brass_lamp(mb, -W / 2 + 0.35 + k * 0.55, -0.5, H - 0.48, 0.4, metals[k % 4], glowm, 0.1)
    return dict(sign="#2b1a10", text="#e0b050", lit=False, area="Islamic Cairo (Khan el-Khalili)")


# ================================================================== HOSPITAL
def crescent(mb, cx, cy, cz, R, front, side, depth=0.06, n=24):
    """Red Crescent emblem in the XZ plane: outer circle (radius R) minus an inner circle (0.85 R) shifted to +X,
    so the horns point to +X. Front face towards -Y at y = cy - depth, back face at y = cy; centred on (cx, cz)."""
    r, d = 0.85 * R, 0.35 * R
    xi = (R * R - r * r + d * d) / (2 * d)
    yi = math.sqrt(max(0.0, R * R - xi * xi))
    a0, b0 = math.atan2(yi, xi), math.atan2(yi, xi - d)
    outer = [(R * math.cos(a0 + (TAU - 2 * a0) * i / n), R * math.sin(a0 + (TAU - 2 * a0) * i / n)) for i in range(n + 1)]
    inner = [(d + r * math.cos(b0 + (TAU - 2 * b0) * i / n), r * math.sin(b0 + (TAU - 2 * b0) * i / n)) for i in range(n + 1)]
    du = (R - xi) / 2
    P = lambda p, y: (cx + p[0] + du, y, cz + p[1])
    for i in range(n):
        for y, out, m in ((cy - depth, (0, -1, 0), front), (cy, (0, 1, 0), side)):
            q = [P(outer[i], y), P(outer[i + 1], y), P(inner[i + 1], y), P(inner[i], y)]
            if i == 0:
                q = q[:3]
            elif i == n - 1:
                q = [q[0], q[1], q[3]]
            mb.face(q, m, out=out)
    for i in range(n):
        for a, b, sgn, c0 in ((outer[i], outer[i + 1], 1, 0.0), (inner[i], inner[i + 1], -1, d)):
            f = mb.face([P(a, cy - depth), P(b, cy - depth), P(b, cy), P(a, cy)], side)
            f.normal_update()
            want = Vector(((a[0] + b[0]) / 2 - c0, 0, (a[1] + b[1]) / 2)) * sgn
            if f.normal.dot(want) < 0:
                f.normal_flip()


H_RED = mat("RedCrescent_Red", lin("#d0101f"), 0.35, emit=lin("#e0101a"), emit_strength=0.6)
H_WHITE = mat("Hospital_Panel_White", lin("#f6f6f4"), 0.35)
H_CLAD = tmat("Hospital_Render_Cream", "render_cream", 0.85, tile=4.0)
H_CLAD_W = tmat("Hospital_Render_White", "render_white", 0.8, tile=4.0)
H_WIN = tmat("Hospital_Glazing_Band", "hosp_win", 0.15, tile=4.0, metal=0.2)
H_STONE = tmat("Hospital_Base_Granite", "marble_dk", 0.3, tile=1.6)
H_ROOF = mat("Hospital_Roof_Concrete", lin("#9b9892"), 0.9)
H_ROAD_Y = mat("Marking_Yellow", lin("#f2c200"), 0.6)
H_ROAD_W = mat("Marking_White", lin("#f0f0ec"), 0.6)
H_ROAD_R = mat("Marking_Red", lin("#c81e1e"), 0.6)
H_SOFFIT = mat("Canopy_Soffit_White", lin("#ecebe6"), 0.7)
H_DOWNLIGHT = mat("Canopy_Downlight", lin("#ffffff"), 0.3, emit=(0.95, 0.98, 1.0), emit_strength=8.0)


def emblem(mb, cx, cy, cz, size, depth=0.06):
    """white square panel with the red crescent, front towards -Y at y = cy"""
    mb.bmm((cx - size / 2, cy, cz - size / 2), (cx + size / 2, cy + 0.08, cz + size / 2), H_WHITE)
    crescent(mb, cx, cy, cz, size * 0.36, H_RED, H_RED, depth)


def build_hospital_entrance(mb, sb, wall_h=4.8, bay=True, W=10.0):
    """hospital entrance add-on (origin = ground centre of the doors on the facade plane, street towards -Y)"""
    hw = W / 2
    dx, dz = 1.6, 3.0          # door opening half-width / height
    gx = 3.2                   # glazing extent
    # facade wall around the entrance
    for x0, x1, z0, z1 in ((-hw, -gx, 0, wall_h), (gx, hw, 0, wall_h), (-gx, gx, dz, wall_h)):
        mb.bmm((x0, -0.12, z0), (x1, 0.0, z1), H_CLAD_W, skip=("+y", "-z"))
    mb.bmm((-hw, -0.16, 0), (-gx, 0.0, 0.6), H_STONE, skip=("+y", "-z"))
    mb.bmm((gx, -0.16, 0), (hw, 0.0, 0.6), H_STONE, skip=("+y", "-z"))
    # lobby box behind the glass
    LD = 3.2
    mb.bmm((-gx, 0, FLOOR_Z), (gx, LD, dz), M["paint_white"], fm={"+y": tmat("Hospital_Lobby_WallPanel", "stone_grey", 0.5, tile=1.6)},
           skip=("-y", "+z", "-z"), flip=True)
    mb.face(((-gx, 0, FLOOR_Z), (gx, 0, FLOOR_Z), (gx, LD, FLOOR_Z), (-gx, LD, FLOOR_Z)), M["terrazzo"], out=(0, 0, 1))
    mb.face(((-gx, 0, dz), (gx, 0, dz), (gx, LD, dz), (-gx, LD, dz)), M["ceiling"], out=(0, 0, -1))
    for x in (-2.0, 0.0, 2.0):
        for y in (0.9, 2.2):
            mb.bmm((x - 0.3, y - 0.3, dz - 0.02), (x + 0.3, y + 0.3, dz), M["light_cool"], skip=("+z",))
    # reception desk, waiting benches, a wheelchair-ish trolley, plant
    counter(mb, (-1.3, LD - 1.0, FLOOR_Z), (1.3, LD - 0.45, 1.05), H_WHITE, M["marble"])
    mb.bmm((-1.3, LD - 1.01, 0.2), (1.3, LD - 1.0, 0.45), H_RED)
    mb.panel((0, LD - 0.01, 2.25), 2.2, 0.5, "-y", mat("Hospital_Lobby_Board", lin("#1e4f8a"), 0.4, emit=(0.15, 0.35, 0.7),
                                                         emit_strength=1.5))
    seat = mat("Bench_Seat_Blue", lin("#2f6db5"), 0.5)
    for s in (-1, 1):
        for k in range(3):
            x = s * 2.0 + (k - 1) * 0.5
            mb.bmm((x - 0.22, 1.0, 0.42), (x + 0.22, 1.45, 0.47), seat)
            mb.bmm((x - 0.22, 1.42, 0.47), (x + 0.22, 1.47, 0.85), seat)
        mb.bmm((s * 2.0 - 0.8, 1.1, FLOOR_Z), (s * 2.0 + 0.8, 1.35, 0.42), M["steel"])
    # glazing: fixed side panes + sliding door leaves (half open) + frames + door operator box
    for xa, xb in ((-gx, -dx), (dx, gx)):
        mb.face(((xa, 0.05, FLOOR_Z), (xb, 0.05, FLOOR_Z), (xb, 0.05, dz), (xa, 0.05, dz)), M["glass"], out=(0, -1, 0))
    for x in (-gx, -dx, -0.0, dx, gx):
        if x == 0.0:
            continue
        mb.bmm((x - 0.05, 0.0, FLOOR_Z), (x + 0.05, 0.1, dz), M["alu"])
    mb.bmm((-gx, 0.0, dz - 0.35), (gx, 0.12, dz), M["alu"])
    for s in (-1, 1):
        xa = s * 0.55
        xb = s * (0.55 + 0.85)
        x0, x1 = min(xa, xb), max(xa, xb)
        mb.bmm((x0, 0.11, FLOOR_Z), (x1, 0.15, dz - 0.35), M["alu"], skip=("-y", "+y"))
        mb.face(((x0, 0.13, FLOOR_Z), (x1, 0.13, FLOOR_Z), (x1, 0.13, dz - 0.35), (x0, 0.13, dz - 0.35)), M["glass"],
                out=(0, -1, 0))
        for xx in (x0, x1):
            mb.bmm((xx - 0.025, 0.1, FLOOR_Z), (xx + 0.025, 0.16, dz - 0.35), M["alu"])
    mb.bmm((-dx, -0.06, 0), (dx, 0.0, 0.02), M["black"])
    # canopy slab, fascia, soffit downlights, columns
    cy0, cz0, cz1 = -4.2, 3.7, 4.1
    mb.bmm((-hw, cy0, cz0), (hw, 0.0, cz1), H_CLAD_W, fm={"-z": H_SOFFIT}, skip=("+y",))
    mb.bmm((-hw - 0.02, cy0 - 0.02, 3.6), (hw + 0.02, cy0 + 0.3, 4.5), H_WHITE, skip=("+y",))
    mb.bmm((-hw - 0.03, cy0 - 0.03, 3.6), (hw + 0.03, cy0 + 0.29, 3.72), H_RED, skip=("+y",))
    for x in (-3.5, -1.2, 1.2, 3.5):
        for y in (-3.0, -1.3):
            mb.bmm((x - 0.25, y - 0.25, cz0 - 0.01), (x + 0.25, y + 0.25, cz0), H_DOWNLIGHT, skip=("+z",))
    for s in (-1, 1):
        mb.cyl((s * 4.3, cy0 + 0.55, 0), (s * 4.3, cy0 + 0.55, cz0), 0.25, 14, H_WHITE)
        mb.cyl((s * 4.3, cy0 + 0.55, 0), (s * 4.3, cy0 + 0.55, 0.35), 0.29, 14, H_STONE)
    # sign board on the canopy fascia + emblems
    sb.bmm((-3.2, cy0 - 0.14, 3.6), (3.2, cy0 - 0.02, 4.5), sign_mat("Hospital_Emergency", "#c81e1e"), skip=("+y",))
    g = glow("SignEdge_ffffff", "#ffffff", 6.0)
    for z0 in (3.6, 4.46):
        mb.bmm((-3.2, cy0 - 0.17, z0), (3.2, cy0 - 0.13, z0 + 0.04), g)
    for x0 in (-3.2, 3.16):
        mb.bmm((x0, cy0 - 0.17, 3.64), (x0 + 0.04, cy0 - 0.13, 4.46), g)
    for s in (-1, 1):
        emblem(mb, s * 4.1, cy0 - 0.06, 4.05, 0.8, 0.05)
    # entrance kerb + ambulance bay markings on the ground in front
    mb.bmm((-hw, cy0 + 0.2, 0), (hw, 0.0, 0.12), mat("Kerb_Walkway_Pavers", lin("#bdb7aa"), 0.8), skip=("-z",))
    mb.bmm((-1.2, cy0 + 0.2, 0), (1.2, cy0 + 0.25, 0.12), M["marble_dk"])
    if bay:
        z = 0.006
        line = lambda x0, y0, x1, y1, m: mb.face(((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)), m, out=(0, 0, 1))
        bx0, bx1, by0, by1 = -1.9, 1.9, -11.5, cy0 + 0.25
        lw = 0.15
        line(bx0, by0, bx0 + lw, by1, H_ROAD_Y)
        line(bx1 - lw, by0, bx1, by1, H_ROAD_Y)
        line(bx0, by0, bx1, by0 + lw, H_ROAD_Y)
        # diagonal hatching (keep clear) in the front third
        for k in range(9):
            y = by0 + 0.35 + k * 0.45
            mb.face(((bx0 + lw, y, z), (bx0 + lw, y + 0.18, z), (bx1 - lw, y + 0.18 + 0.9, z), (bx1 - lw, y + 0.9, z)),
                    H_ROAD_Y, out=(0, 0, 1))
        # painted red crescent + white chevrons towards the door
        for k in range(3):
            y = cy0 - 1.6 - k * 0.9
            mb.face(((-0.9, y, z), (0.0, y + 0.55, z), (0.0, y + 0.8, z), (-0.9, y + 0.25, z)), H_ROAD_W, out=(0, 0, 1))
            mb.face(((0.9, y, z), (0.9, y + 0.25, z), (0.0, y + 0.8, z), (0.0, y + 0.55, z)), H_ROAD_W, out=(0, 0, 1))
        s0 = mb.mark()
        crescent(mb, 0, 0.0, 0, 0.75, H_ROAD_R, H_ROAD_R, 0.003, n=20)
        mb.transform_since(s0, Matrix.Translation((0, -7.6, 0.004)) @ Rx(-math.pi / 2))
        # bollards
        for x in (-2.3, 2.3):
            for y in (cy0 - 0.2, -7.0, -10.5):
                mb.cyl((x, y, 0), (x, y, 0.9), 0.07, 8, H_ROAD_Y)
                mb.cyl((x, y, 0.75), (x, y, 0.83), 0.075, 8, H_ROAD_W)
    return dict(sign="#c81e1e", text="#ffffff", lit=True, area="Downtown")


def hospital_facade(mb, M4, L, floors, ground_h, floor_h, gap=None, fins=6.0):
    """one building face in local coords: x -L/2..L/2 along the face, front at y=0 facing -Y, then moved by M4.
    gap = (x0, x1): ground-floor stretch left open for the integrated entrance."""
    s = mb.mark()
    hl = L / 2
    # ground floor: granite base + window band + cream render
    segs = [(-hl, hl)] if gap is None else [(-hl, gap[0]), (gap[1], hl)]
    for xa, xb in segs:
        if xb - xa < 0.1:
            continue
        mb.bmm((xa, -0.05, 0), (xb, 0.0, 0.8), H_STONE, skip=("+y", "-z"))
        mb.face(((xa, 0.0, 0.8), (xb, 0.0, 0.8), (xb, 0.0, 1.2), (xa, 0.0, 1.2)), H_CLAD, out=(0, -1, 0))
        mb.face(((xa, 0.15, 1.2), (xb, 0.15, 1.2), (xb, 0.15, 3.4), (xa, 0.15, 3.4)), H_WIN,
                uv=[(xa / 4, 0), (xb / 4, 0), (xb / 4, 1), (xa / 4, 1)], out=(0, -1, 0))
        mb.face(((xa, 0.0, 3.4), (xb, 0.0, 3.4), (xb, 0.0, ground_h), (xa, 0.0, ground_h)), H_CLAD, out=(0, -1, 0))
        mb.face(((xa, 0.0, 1.2), (xb, 0.0, 1.2), (xb, 0.15, 1.2), (xa, 0.15, 1.2)), H_CLAD, out=(0, 0, 1))
        mb.face(((xa, 0.0, 3.4), (xb, 0.0, 3.4), (xb, 0.15, 3.4), (xa, 0.15, 3.4)), H_CLAD, out=(0, 0, -1))
        for xx, sgn in ((xa, 1), (xb, -1)):
            mb.face(((xx, 0.0, 1.2), (xx, 0.15, 1.2), (xx, 0.15, 3.4), (xx, 0.0, 3.4)), H_CLAD, out=(sgn, 0, 0))
    # upper floors: spandrels + recessed ribbon windows + sun-shade ledges
    for k in range(floors):
        z0 = ground_h + k * floor_h
        wz0, wz1 = z0 + 0.95, z0 + floor_h - 0.55
        mb.face(((-hl, 0, z0), (hl, 0, z0), (hl, 0, wz0), (-hl, 0, wz0)), H_CLAD, out=(0, -1, 0))
        mb.face(((-hl, 0, wz1), (hl, 0, wz1), (hl, 0, z0 + floor_h), (-hl, 0, z0 + floor_h)), H_CLAD, out=(0, -1, 0))
        mb.face(((-hl, 0.18, wz0), (hl, 0.18, wz0), (hl, 0.18, wz1), (-hl, 0.18, wz1)), H_WIN,
                uv=[(-hl / 4, 0), (hl / 4, 0), (hl / 4, 1), (-hl / 4, 1)], out=(0, -1, 0))
        mb.face(((-hl, 0, wz0), (hl, 0, wz0), (hl, 0.18, wz0), (-hl, 0.18, wz0)), H_CLAD_W, out=(0, 0, 1))
        mb.face(((-hl, 0, wz1), (hl, 0, wz1), (hl, 0.18, wz1), (-hl, 0.18, wz1)), H_CLAD_W, out=(0, 0, -1))
        mb.bmm((-hl, -0.55, wz1 + 0.05), (hl, 0.0, wz1 + 0.15), H_CLAD_W, skip=("+y",))
    # vertical fins every `fins` metres (full height of the upper floors)
    top = ground_h + floors * floor_h
    n = int(L / fins)
    for i in range(n + 1):
        x = -hl + i * L / n
        x0, x1 = max(-hl, x - 0.2), min(hl, x + 0.2)
        mb.bmm((x0, -0.35, ground_h), (x1, 0.0, top), H_CLAD_W, skip=("+y",))
    mb.transform_since(s, M4)


def build_hospital_building(mb, sb, sb_entr):
    L, Dp = 36.0, 18.0
    GH, FH, NF = 4.5, 3.3, 5
    top = GH + NF * FH
    # entrance (integrated, centred on the -Y facade), its board is renamed SignBoard_Entrance in the .glb
    meta = build_hospital_entrance(mb, sb_entr, wall_h=GH, bay=True)
    hospital_facade(mb, Matrix.Identity(4), L, NF, GH, FH, gap=(-5.0, 5.0))
    hospital_facade(mb, place(L / 2, Dp / 2, 0, math.pi / 2), Dp, NF, GH, FH, fins=4.5)
    hospital_facade(mb, place(-L / 2, Dp / 2, 0, -math.pi / 2), Dp, NF, GH, FH, fins=4.5)
    hospital_facade(mb, place(0, Dp, 0, math.pi), L, NF, GH, FH)
    # corners (the fins of adjacent faces meet here) + roof slab + parapet
    for cx in (-L / 2, L / 2):
        for cy in (0, Dp):
            mb.bmm((cx - 0.36, cy - 0.36, 0), (cx + 0.36, cy + 0.36, top + 1.0), H_CLAD_W, skip=("-z",))
    mb.face(((-L / 2, 0, top), (L / 2, 0, top), (L / 2, Dp, top), (-L / 2, Dp, top)), H_ROOF, out=(0, 0, 1))
    for (x0, y0, x1, y1) in ((-L / 2, -0.35, L / 2, 0.25), (-L / 2, Dp - 0.25, L / 2, Dp + 0.35),
                             (-L / 2 - 0.35, 0, -L / 2 + 0.25, Dp), (L / 2 - 0.25, 0, L / 2 + 0.35, Dp)):
        mb.bmm((x0, y0, top), (x1, y1, top + 1.0), H_CLAD_W, skip=("-z",))
    mb.bmm((-L / 2 - 0.4, -0.4, top + 1.0), (L / 2 + 0.4, 0.3, top + 1.12), H_RED, skip=("-z",))
    # stair / lift core on the roof, water tanks, AC units, satellite dish
    mb.bmm((8.0, 9.0, top), (14.0, 15.0, top + 3.4), H_CLAD, skip=("-z",))
    mb.bmm((7.8, 8.8, top + 3.4), (14.2, 15.2, top + 3.6), H_CLAD_W)
    tank = mat("RoofTank_Plastic_Black", lin("#1d1d1f"), 0.6)
    for k in range(4):
        tx, ty = -12.0 + k * 2.6, 13.5
        mb.bmm((tx - 1.1, ty - 1.1, top), (tx + 1.1, ty + 1.1, top + 0.9), M["steel_dk"])
        mb.lathe([(1.0, top + 0.9), (1.05, top + 1.0), (1.05, top + 2.4), (0.6, top + 2.55), (0.25, top + 2.6), (0, top + 2.62)],
                 14, tank if k % 2 == 0 else mat("RoofTank_Plastic_Beige", lin("#cbb991"), 0.6),
                 mtx=Matrix.Translation((tx, ty, 0)))
    ac = mat("AC_Unit_Grey", lin("#c9c9c4"), 0.6)
    fan = mat("AC_Fan_Dark", lin("#2a2a2a"), 0.6)
    for k in range(10):
        ax, ay = -14.0 + (k % 5) * 3.2, 4.0 + (k // 5) * 3.0
        mb.bmm((ax - 0.5, ay - 0.35, top), (ax + 0.5, ay + 0.35, top + 0.8), ac)
        mb.cyl((ax, ay - 0.351, top + 0.42), (ax, ay - 0.36, top + 0.42), 0.27, 10, fan, caps=True)
    mb.cyl((2.0, 14.0, top), (2.0, 14.0, top + 1.2), 0.04, 6, M["steel"])
    s0 = mb.mark()
    mb.lathe([(0.0, 0.0), (0.45, 0.08), (0.6, 0.18)], 12, M["plastic_white"])
    mb.transform_since(s0, place(2.0, 14.0, top + 1.2) @ Rx(math.radians(-60)))
    # rooftop sign frame on the -Y roof edge (board = SignBoard, faces -Y)
    BW, BH, bz0 = 16.0, 2.4, top + 1.6
    by = 0.9
    sb.bmm((-BW / 2, by - 0.15, bz0), (BW / 2, by, bz0 + BH), sign_mat("Hospital_Rooftop", "#f4f4f2"), skip=("+y",))
    st = mat("SignFrame_Steel_Grey", lin("#5a5e63"), 0.5, 0.7)
    for k in range(9):
        x = -BW / 2 + 0.2 + k * (BW - 0.4) / 8
        mb.bmm((x - 0.08, by, top), (x + 0.08, by + 0.16, bz0 + BH), st)
        mb.box((x, by + 1.0, top + (bz0 + BH - top) / 2), (0.1, 0.1, math.hypot(2.0, bz0 + BH - top) * 0.9), st,
               rot=Rx(math.atan2(1.8, bz0 + BH - top)))
        mb.bmm((x - 0.1, by + 1.7, top), (x + 0.1, by + 2.0, top + 0.2), st)
    mb.bmm((-BW / 2, by + 0.16, bz0 - 0.3), (BW / 2, by + 1.0, bz0 - 0.25), st)
    mb.bmm((-BW / 2, by + 0.16, top + 0.8), (BW / 2, by + 0.3, top + 0.9), st)
    g = glow("SignEdge_d71920", "#d71920", 5.0)
    for z0 in (bz0, bz0 + BH - 0.08):
        mb.bmm((-BW / 2, by - 0.19, z0), (BW / 2, by - 0.14, z0 + 0.08), g)
    for x0 in (-BW / 2, BW / 2 - 0.08):
        mb.bmm((x0, by - 0.19, bz0), (x0 + 0.08, by - 0.14, bz0 + BH), g)
    for k in range(5):
        mb.cyl((-BW / 2 + 1.5 + k * (BW - 3) / 4, by - 0.9, bz0 + BH + 0.25),
               (-BW / 2 + 1.5 + k * (BW - 3) / 4, by - 0.1, bz0 + BH + 0.05), 0.04, 6, st)
    # emblems: big one on the roof frame (left of the board) and on the stair-core end of the facade
    emblem(mb, -BW / 2 - 1.6, by - 0.1, bz0 + BH / 2, 2.4, 0.1)
    mb.bmm((-BW / 2 - 1.65, by - 0.02, top), (-BW / 2 - 1.55, by + 0.06, bz0 + 0.2), st)
    emblem(mb, 14.0, -0.72, GH + 3.5 * FH, 3.0, 0.1)
    for dz in (-1.0, 1.0):
        mb.bmm((13.9, -0.64, GH + 3.5 * FH + dz - 0.05), (14.1, 0.0, GH + 3.5 * FH + dz + 0.05), M["steel_dk"])
    meta.update(dict(sign="#f4f4f2", text="#0d3b66", lit=True, area="Downtown / Islamic Cairo",
                     sign_center=(0.0, by - 0.15, bz0 + BH / 2), sign_size=(BW, BH), width=L, height=top, depth=Dp))
    return meta


# ================================================================== BUILD ALL MODULES
SHOPS = [
    ("Shop_Cafe", 4.5, build_cafe),
    ("Shop_Koshari", 4.5, build_koshari),
    ("Shop_FulTaameya", 4.5, build_ful),
    ("Shop_FulTaameya_Narrow", 3.0, build_ful),
    ("Shop_Sweets", 4.5, build_sweets),
    ("Shop_Bakery", 4.5, build_bakery),
    ("Shop_Juice", 4.5, build_juice),
    ("Shop_Juice_Narrow", 3.0, build_juice),
    ("Shop_Pharmacy", 4.5, build_pharmacy),
    ("Shop_Pharmacy_Narrow", 3.0, build_pharmacy),
    ("Shop_Mobile", 4.5, build_mobile),
    ("Shop_Mobile_Narrow", 3.0, build_mobile),
    ("Shop_Grocery", 4.5, build_grocery),
    ("Shop_Grocery_Narrow", 3.0, build_grocery),
    ("Shop_Clothes", 4.5, build_clothes),
    ("Shop_Lanterns", 4.5, build_lanterns),
    ("Shop_Lanterns_Narrow", 3.0, build_lanterns),
    ("Shop_Restaurant", 4.5, build_restaurant),
    ("Shop_Bank", 4.5, build_bank),
    ("Shop_HotelEntrance", 2.5, build_hotel),
    ("Shop_Brass", 4.5, build_brass),
    ("Shop_Brass_Narrow", 3.0, build_brass),
]
SHOP_BUDGET, HOSP_BUDGET = 8000, 40000
MODS = []   # dicts: name, root, renames [(obj, export_name)], meta, budget


def tri_count(root):
    n = 0
    for c in root.children_recursive:
        if c.type == "MESH":
            c.data.calc_loop_triangles()
            n += len(c.data.loop_triangles)
    return n


print("BUILDING ...")
for name, W, fn in SHOPS:
    random.seed(name)
    root = empty(name)
    mb, sb = MB(), MB()
    if fn is build_hotel:
        bl = MB()
        meta = fn(mb, sb, W, bl)
    else:
        meta = fn(mb, sb, W)
    body = mb.finish(name + "_Body", root)
    sign = sb.finish("SignBoard__" + name, root)
    ren = [(sign, "SignBoard")]
    if fn is build_hotel:
        blade = bl.finish("SignBlade__" + name, root)
        ren.append((blade, "SignBlade"))
    meta.update(width=W, height=H, depth=D, sign_center=(0.0, SIGN_Y1, H + SIGN_H / 2), sign_size=(W, SIGN_H))
    MODS.append(dict(name=name, root=root, renames=ren, meta=meta, budget=SHOP_BUDGET))

random.seed("Hospital_Entrance")
root = empty("Hospital_Entrance")
mb, sb = MB(), MB()
meta = build_hospital_entrance(mb, sb)
mb.finish("Hospital_Entrance_Body", root)
sign = sb.finish("SignBoard__Hospital_Entrance", root)
meta.update(width=10.0, height=3.0, depth=3.2, sign_center=(0.0, -4.2 - 0.14, 4.05), sign_size=(6.4, 0.9))
MODS.append(dict(name="Hospital_Entrance", root=root, renames=[(sign, "SignBoard")], meta=meta, budget=SHOP_BUDGET))

random.seed("Hospital_Building")
root = empty("Hospital_Building")
mb, sb, sbe = MB(), MB(), MB()
meta = build_hospital_building(mb, sb, sbe)
mb.finish("Hospital_Building_Body", root)
sign = sb.finish("SignBoard__Hospital_Building", root)
sign_e = sbe.finish("SignBoard_Entrance__Hospital_Building", root)
meta["extra"] = [{"name": "SignBoard_Entrance", "center": [0.0, -4.2 - 0.14, 4.05], "size": [6.4, 0.9],
                  "faces": "-Y (street)", "signColor": "#c81e1e", "textColor": "#ffffff"}]
MODS.append(dict(name="Hospital_Building", root=root, renames=[(sign, "SignBoard"), (sign_e, "SignBoard_Entrance")],
                 meta=meta, budget=HOSP_BUDGET))


# ================================================================== EXPORT (.glb per module) + JSON
def to_unity(p):
    """Blender (x, y, z) -> Unity local (glTFast mirrors X): (-x, z, -y)"""
    x, y, z = p
    return [round(-x + 0.0, 3), round(z, 3), round(-y + 0.0, 3)]


def export_module(md, path):
    for ob, nm in md["renames"]:
        ob.name = nm
    bpy.ops.object.select_all(action="DESELECT")
    md["root"].select_set(True)
    for c in md["root"].children_recursive:
        c.select_set(True)
    bpy.context.view_layer.objects.active = md["root"]
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    fsync(path)
    for ob, nm in md["renames"]:
        ob.name = nm + "__" + md["name"]


stats, jmods = {}, []
for md in MODS:
    path = os.path.join(OUT_DIR, md["name"] + ".glb")
    export_module(md, path)
    OUTPUTS.append(path)
    tris = tri_count(md["root"])
    stats[md["name"]] = {"tris": tris, "budget": md["budget"]}
    if tris > md["budget"]:
        print("BUDGET_EXCEEDED", md["name"], tris, md["budget"])
    m = md["meta"]
    entry = {
        "name": md["name"],
        "file": md["name"] + ".glb",
        "width": m["width"],
        "height": round(m["height"], 3),
        "depthInside": m["depth"],
        "signCenter": to_unity(m["sign_center"]),
        "signSize": [round(m["sign_size"][0], 3), round(m["sign_size"][1], 3)],
        "signColor": srgb_list(m["sign"]),
        "textColor": srgb_list(m["text"]),
        "signLit": bool(m.get("lit")),
        "area": m.get("area", ""),
        "triangles": tris,
        "extraSigns": [],
    }
    for e in m.get("extra", []):
        ee = {"name": e["name"], "center": to_unity(e["center"]), "size": [round(v, 3) for v in e["size"]],
              "faces": e["faces"]}
        if "signColor" in e:
            ee["signColor"], ee["textColor"] = srgb_list(e["signColor"]), srgb_list(e["textColor"])
        else:
            ee["signColor"], ee["textColor"] = entry["signColor"], entry["textColor"]
        entry["extraSigns"].append(ee)
    jmods.append(entry)

doc = {
    "description": "Heroes of Egypt shop-front kit (open Cairo shops) + hospital. One .glb per module.",
    "coordinates": "Unity local space of the module root after glTFast import: x = Unity +X (glTFast mirrors Blender X, "
                   "so the street-view right-hand side is -X), y = up, z = towards the street (+Z). Origin = bottom "
                   "centre of the shop opening on the facade plane (z = 0 is the wall surface; the interior is at -Z).",
    "signCenter": "centre of the sign board FRONT face (put the 3D text at signCenter + small +Z offset, facing +Z).",
    "signSize": "sign board front face [width, height] in metres; keep text inside ~90% of it (edge strips are lit on "
                "signLit modules).",
    "colors": "sRGB 0..1",
    "modules": jmods,
}
with open(OUT_JSON, "w", encoding="utf-8") as fh:
    json.dump(doc, fh, indent=1)
fsync(OUT_JSON)
OUTPUTS.append(OUT_JSON)
print("WROTE_JSON", OUT_JSON)


# ================================================================== PREVIEWS (Cycles CPU, render only)
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")


def ph_mat(name, tid, tile, rgb=(0.5, 0.5, 0.5), rough=0.85):
    p = os.path.join(PH, tid, tid + "_diff_2k.jpg")
    img = bpy.data.images.load(p, check_existing=True) if os.path.exists(p) else None
    return mat(name, rgb if img is None else (1, 1, 1), rough, image=img, tile=tile)


PV_PAVE = ph_mat("Preview_Pavement", "patterned_concrete_pavers", 2.0, (0.45, 0.42, 0.38))
PV_ROAD = ph_mat("Preview_Asphalt", "asphalt_02", 4.0, (0.08, 0.08, 0.09))
PV_FACADE = tmat("Preview_Facade_Cream", "render_cream", 0.85, tile=3.0)
PV_WIN = mat("Preview_Window_Dark", lin("#2a2f38"), 0.2, 0.3)
PV_WIN_LIT = mat("Preview_Window_Lit", lin("#d9b77a"), 0.5, emit=(1.0, 0.75, 0.45), emit_strength=1.2)
PV_SHUT = mat("Preview_Shutters_Green", lin("#40604a"), 0.7)
PV_KERB = mat("Preview_Kerb", lin("#8d8a84"), 0.8)

argv_check = [a.split("=", 1)[1] for a in argv if a.startswith("--check=")]
CHECK_DIR = argv_check[0] if argv_check else None


def street_set(x0, x1, upper=True, depth=5.0):
    pv = MB()
    pv.face(((x0 - 30, -60, -0.15), (x1 + 30, -60, -0.15), (x1 + 30, 30, -0.15), (x0 - 30, 30, -0.15)), PV_ROAD, out=(0, 0, 1))
    pv.bmm((x0 - 8, -depth, -0.15), (x1 + 8, 0.0, 0.0), PV_PAVE, fm={"-y": PV_KERB}, skip=("-z",))
    if upper:
        top = 4.5 + 4 * 3.4 + 1.0
        pv.bmm((x0 - 8, 0.0, 0.0), (x0, 0.4, top), PV_FACADE, skip=("-z",))
        pv.bmm((x1, 0.0, 0.0), (x1 + 8, 0.4, top), PV_FACADE, skip=("-z",))
        pv.face(((x0, 0.0, 4.5), (x1, 0.0, 4.5), (x1, 0.0, top), (x0, 0.0, top)), PV_FACADE, out=(0, -1, 0))
        rnd = random.Random(3)
        for f in range(4):
            z0 = 4.5 + f * 3.4
            pv.bmm((x0 - 8, -0.35, z0 - 0.08), (x1 + 8, 0.0, z0 + 0.04), PV_FACADE)
            nx = int((x1 - x0 + 16) / 3.0)
            for k in range(nx):
                cx = x0 - 8 + 1.5 + k * 3.0
                lit = rnd.random() < 0.35
                pv.face(((cx - 0.6, -0.01, z0 + 0.6), (cx + 0.6, -0.01, z0 + 0.6), (cx + 0.6, -0.01, z0 + 2.8),
                         (cx - 0.6, -0.01, z0 + 2.8)), PV_WIN_LIT if lit else PV_WIN, out=(0, -1, 0))
                for s in (-1, 1):
                    if not lit:
                        pv.bmm((cx + s * 0.6 - (0.45 if s < 0 else 0), -0.06, z0 + 0.6),
                               (cx + s * 0.6 + (0.45 if s > 0 else 0), -0.02, z0 + 2.8), PV_SHUT)
                pv.bmm((cx - 0.9, -0.9, z0 + 0.04), (cx + 0.9, 0.0, z0 + 0.16), PV_FACADE)
                for j in range(10):
                    xx = cx - 0.85 + j * 0.19
                    pv.bmm((xx - 0.01, -0.88, z0 + 0.16), (xx + 0.01, -0.86, z0 + 1.1), M["black"])
                pv.bmm((cx - 0.9, -0.9, z0 + 1.08), (cx + 0.9, -0.85, z0 + 1.12), M["black"])
        pv.bmm((x0 - 8, -0.5, top - 0.6), (x1 + 8, 0.0, top - 0.3), PV_FACADE)
    return pv.finish("Preview_Street")


def lighting(kind):
    world = bpy.data.worlds.get("PreviewWorld") or bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    for o in [o for o in scene.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(o)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    scene.collection.objects.link(sun)
    if kind == "dusk":     # Ramadan evening after iftar: deep blue sky, last warm light
        bg.inputs["Color"].default_value = (0.06, 0.09, 0.2, 1)
        bg.inputs["Strength"].default_value = 1.2
        sun.data.energy = 0.8
        sun.data.color = (1.0, 0.7, 0.45)
        sun.rotation_euler = (math.radians(72), 0, math.radians(-35))
    else:
        bg.inputs["Color"].default_value = (0.55, 0.65, 0.85, 1)
        bg.inputs["Strength"].default_value = 1.0
        sun.data.energy = 3.6
        sun.data.color = (1.0, 0.92, 0.8)
        sun.data.angle = math.radians(2)
        sun.rotation_euler = (math.radians(48), 0, math.radians(-28))


def render(path, cam_loc, target, lens, res=(1920, 820), samples=32, shift_y=0.0):
    cam = bpy.data.objects.get("PreviewCam")
    if cam is None:
        cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
        scene.collection.objects.link(cam)
    cam.location = cam_loc
    cam.rotation_euler = (Vector(target) - Vector(cam_loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36
    cam.data.shift_y = shift_y
    cam.data.clip_end = 500
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
        fsync(path)
        print("PREVIEW", path)
        return True
    except Exception as e:
        print("PREVIEW_FAILED", path, e)
        return False


def show_only(names):
    keep = set()
    for md in MODS:
        on = md["name"] in names
        for o in [md["root"]] + list(md["root"].children_recursive):
            o.hide_render = not on


def layout_row(names, gap=0.0):
    widths = {md["name"]: md["meta"]["width"] for md in MODS}
    total = sum(widths[n] for n in names) + gap * (len(names) - 1)
    x = -total / 2
    for n in names:
        md = next(m for m in MODS if m["name"] == n)
        md["root"].location = (x + widths[n] / 2, 0, 0)
        x += widths[n] + gap
    return -total / 2, total / 2


def clear_preview():
    ob = bpy.data.objects.get("Preview_Street")
    if ob:
        bpy.data.objects.remove(ob)


def shop_row_render(names, path, samples=32, res=(2400, 700)):
    """eye-level elevation of a row of modules (camera 1.7 m high, frame centred 3.1 m up via lens shift)"""
    show_only(names)
    x0, x1 = layout_row(names)
    clear_preview()
    street_set(x0, x1)
    lighting("dusk")
    lens = 24.0
    half = 18.0 / lens
    dist = ((x1 - x0) / 2 + 0.6) / half
    ok = render(path, (0.0, -dist, 1.7), (0.0, 0.0, 1.7), lens, res, samples, shift_y=1.4 / (2 * half * dist))
    return ok


if not NORENDER:
    ROW = ["Shop_Cafe", "Shop_Koshari", "Shop_Pharmacy", "Shop_Juice_Narrow", "Shop_Sweets", "Shop_Mobile",
           "Shop_Grocery", "Shop_Lanterns"]
    if shop_row_render(ROW, PREVIEW_SHOPS, 32):
        OUTPUTS.append(PREVIEW_SHOPS)
    # hospital (daylight)
    show_only(["Hospital_Building"])
    for md in MODS:
        if md["name"] == "Hospital_Building":
            md["root"].location = (0, 0, 0)
    clear_preview()
    pv = MB()
    pv.face(((-120, -120, -0.15), (120, -120, -0.15), (120, 120, -0.15), (-120, 120, -0.15)), PV_ROAD, out=(0, 0, 1))
    pv.bmm((-26, -1.2, -0.15), (26, 26, 0.0), PV_PAVE, fm={"-y": PV_KERB}, skip=("-z",))
    pv.bmm((-26, -13.5, -0.15), (26, -12.0, 0.0), PV_PAVE, skip=("-z",))
    pv.finish("Preview_Street")
    lighting("day")
    if render(PREVIEW_HOSP, (-30.0, -46.0, 9.0), (0.0, 4.0, 9.5), 32, (1600, 900), 32):
        OUTPUTS.append(PREVIEW_HOSP)
    # optional inspection renders (not deliverables): --check=<dir>
    if CHECK_DIR:
        os.makedirs(CHECK_DIR, exist_ok=True)
        names = [n for n, _, _ in SHOPS]
        for gi in range(0, len(names), 6):
            shop_row_render(names[gi:gi + 6], os.path.join(CHECK_DIR, "check_row_%02d.png" % gi), 24)
        for n in ("Shop_Bakery", "Shop_Sweets"):
            show_only([n])
            layout_row([n])
            clear_preview()
            street_set(-3, 3)
            lighting("dusk")
            render(os.path.join(CHECK_DIR, "check_close_%s.png" % n), (2.4, -6.0, 1.7), (0.0, 1.0, 1.9), 24, (1200, 800), 24)
        show_only(["Hospital_Entrance"])
        layout_row(["Hospital_Entrance"])
        clear_preview()
        lighting("dusk")
        render(os.path.join(CHECK_DIR, "check_hospital_entrance.png"), (-7.0, -16.0, 3.5), (0.0, -2.0, 2.0), 26,
               (1400, 800), 24)

# ================================================================== VERIFY OUTPUTS
MAGIC = {".glb": [b"glTF"], ".png": [b"\x89PNG"], ".json": [b"{"]}
ok = True
report = {}
for p in OUTPUTS:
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
            info["nodes"] = [n.get("name") for n in gj.get("nodes", [])]
            info["uv_sets_max"] = max(sum(1 for k in pr["attributes"] if k.startswith("TEXCOORD"))
                                      for me in gj.get("meshes", []) for pr in me["primitives"])
            info["images"] = len(gj.get("images", []))
            info["materials"] = len(gj.get("materials", []))
            good &= "SignBoard" in info["nodes"] and info["uv_sets_max"] <= 1
            info["ok"] = good
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
