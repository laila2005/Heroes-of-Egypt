"""The Hanging Church (El-Muallaqa, Coptic Orthodox Church of the Virgin Mary, Old Cairo): exterior + front courtyard.

Run headless:
  blender --background --factory-startup --python blender_build_hanging_church.py -- [project_root] [--norender]

project_root defaults to G:\\GTA Egypt. Real scale (metres, Z up). Origin = centre of the courtyard at ground level;
the church front faces -Y (towards the courtyard / the player walking in from the street at Y = -17).
It is a real, active church: everything is built to be recognisable and respectful (crosses, icons and the mosaic
are simple, non-figurative shapes; no faces).

Objects (all share the world origin):
  HangingChurch_Facade              podium, portico back wall + 3 doors, upper wall, pediment + rose window,
                                    the two bell towers with onion domes and crosses, nave block, side wings
  HangingChurch_WoodBalconyPortico  turned wooden columns, beam, carved arches, lattice frieze, ceiling,
                                    carved balcony (fringe + mashrabiya railing), 3 hanging lanterns
  HangingChurch_Stairs              27 real steps (walkable), side walls, mashrabiya railings, base posts,
                                    landing balustrades
  HangingChurch_StairsCollider      hidden ramp (40 deg) over the step nosings - use as MeshCollider in Unity,
                                    disable its MeshRenderer
  HangingChurch_Courtyard           paving, stepped garden beds + lattice planters, shrubs, pots, wall lanterns
  HangingChurch_SideBuildings       left wall with the blue/white mosaic + icon niches, right building with
                                    mashrabiya windows and the wooden top gallery, palm
Outputs:
  Blender/HangingChurch.blend, Blender/preview_hanging_church.png, Blender/hanging_church_textures/*.png
  HeroesOfEgypt/Assets/_Project/Art/Landmarks/HangingChurch/HangingChurch.glb
Materials are Principled BSDF only (base colour texture / alpha / roughness / metallic / emission).
Lattice (mashrabiya) materials use image alpha -> Math(Round) -> Alpha, which glTF exports as alphaMode MASK.
"""
import bpy, bmesh, math, os, sys, json, struct, random
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pos = [a for a in argv if not a.startswith("--")]
ROOT = pos[0] if pos else r"G:\GTA Egypt"
NORENDER = "--norender" in argv
BLEND_DIR = os.path.join(ROOT, "Blender")
OUT_BLEND = os.path.join(BLEND_DIR, "HangingChurch.blend")
PREVIEW = os.path.join(BLEND_DIR, "preview_hanging_church.png")
TEXDIR = os.path.join(BLEND_DIR, "hanging_church_textures")
OUT_DIR = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Landmarks", "HangingChurch")
OUT_GLB = os.path.join(OUT_DIR, "HangingChurch.glb")
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")
os.makedirs(TEXDIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)
random.seed(1847)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
TAU = 2 * math.pi
SHARP_ANGLE = math.radians(42)
OUTPUTS = []


def fsync(p):
    with open(p, "r+b") as fh:
        fh.flush()
        os.fsync(fh.fileno())


# =================================================================== textures (numpy, sRGB values, row 0 = bottom)
def C(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def grid(h, w):
    v = np.repeat(((np.arange(h, dtype=np.float32) + 0.5) / h)[:, None], w, 1)
    u = np.repeat(((np.arange(w, dtype=np.float32) + 0.5) / w)[None, :], h, 0)
    return u, v


def vnoise(h, w, ch, cw, seed):
    r = np.random.default_rng(seed).random((ch, cw)).astype(np.float32)
    y = (np.arange(h, dtype=np.float32) + 0.5) / h * ch
    x = (np.arange(w, dtype=np.float32) + 0.5) / w * cw
    y0, x0 = np.floor(y).astype(int), np.floor(x).astype(int)
    fy, fx = y - y0, x - x0
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    y0 %= ch; x0 %= cw
    y1, x1 = (y0 + 1) % ch, (x0 + 1) % cw
    a, b, c, d = r[y0][:, x0], r[y0][:, x1], r[y1][:, x0], r[y1][:, x1]
    fx, fy = fx[None, :], fy[:, None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(h, w, base, octaves, seed, aspect=1.0):
    acc, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        acc = acc + amp * vnoise(h, w, max(1, int(n * aspect)), n, seed + o)
        tot += amp
        amp *= 0.5
    return acc / tot


def save_png(name, rgb, alpha=None):
    h, w = rgb.shape[:2]
    im = bpy.data.images.new(name, w, h, alpha=alpha is not None)
    rgba = np.ones((h, w, 4), np.float32)
    rgba[..., :3] = np.clip(rgb, 0, 1)
    if alpha is not None:
        rgba[..., 3] = np.clip(alpha, 0, 1)
    im.pixels.foreach_set(rgba.ravel())
    path = os.path.join(TEXDIR, name + ".png")
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    fsync(path)
    im.filepath = path
    OUTPUTS.append(path)
    return im


def wood_shade(h, w, seed, grain_dir="u"):
    """subtle wood grain multiplier ~0.85..1.1"""
    g = fbm(h, w, 4, 3, seed, aspect=(6.0 if grain_dir == "u" else 0.15))
    return 0.85 + 0.25 * g


WOOD_LATTICE = C("#7a4429")   # reddish dark-brown turned wood
HOLE = C("#0d0907")


def lattice_mask(u, v, cells):
    """turned-wood mashrabiya: beads at the nodes, spindles between them, round bulges mid-spindle"""
    cu, cv = (u * cells) % 1.0, (v * cells) % 1.0
    du, dv = np.minimum(cu, 1 - cu), np.minimum(cv, 1 - cv)
    dn = np.hypot(du, dv)
    bead = dn < 0.2
    spin = (du < 0.055) | (dv < 0.055)
    bulge = (np.hypot(np.abs(cu - 0.5), dv) < 0.11) | (np.hypot(du, np.abs(cv - 0.5)) < 0.11)
    wood = bead | spin | bulge
    hi = np.clip(1 - dn / 0.2, 0, 1) * bead
    return wood, hi


def star_mask(u, v, n, w=0.03):
    def near(t):
        f = t * n
        return np.abs(f - np.round(f)) / n < w / 2
    m = near(u) | near(v) | near((u + v) / 2) | near((u - v) / 2 + 1)
    cu, cv = (u * n) % 1, (v * n) % 1
    ros = np.hypot(np.minimum(cu, 1 - cu), np.minimum(cv, 1 - cv)) < 0.16
    ring = np.abs(np.hypot(cu - 0.5, cv - 0.5) - 0.22) < 0.05
    return m | ros | ring


def tex_lattice():
    n = 512
    u, v = grid(n, n)
    wood, hi = lattice_mask(u, v, 8)
    sh = wood_shade(n, n, 11) * (0.8 + 0.45 * hi)
    rgb = np.where(wood[..., None], WOOD_LATTICE[None, None, :] * sh[..., None], HOLE[None, None, :])
    return save_png("HC_Lattice_Mashrabiya", rgb, wood.astype(np.float32))


def framed_panel(n, kind, seed):
    u, v = grid(n, n)
    fr = 0.075
    border = (u < fr) | (u > 1 - fr) | (v < fr) | (v > 1 - fr)
    bevel = border & ((np.abs(u - fr) < 0.012) | (np.abs(u - 1 + fr) < 0.012) | (np.abs(v - fr) < 0.012) |
                      (np.abs(v - 1 + fr) < 0.012))
    iu, iv = (u - fr) / (1 - 2 * fr), (v - fr) / (1 - 2 * fr)
    if kind == "star":
        inner = star_mask(iu, iv, 4)
        hi = np.zeros_like(u)
    else:
        inner, hi = lattice_mask(iu, iv, 6)
    wood = border | inner
    sh = wood_shade(n, n, seed) * (0.85 + 0.4 * hi) * np.where(bevel, 1.3, 1.0)
    rgb = np.where(wood[..., None], WOOD_LATTICE[None, None, :] * sh[..., None], HOLE[None, None, :])
    return rgb, wood.astype(np.float32)


def tex_panels():
    a_rgb, a_a = framed_panel(512, "star", 21)
    single = save_png("HC_Panel_Star", a_rgb, a_a)
    b_rgb, b_a = framed_panel(512, "turned", 22)
    double = save_png("HC_Panel_Double", np.concatenate([a_rgb, b_rgb], 1), np.concatenate([a_a, b_a], 1))
    return single, double


def tex_fringe():
    h, w = 256, 512
    u, v = grid(h, w)
    tu = (u * 4) % 1.0
    band = v > 0.6
    hole = ((tu - 0.5) * 128) ** 2 + ((v - 0.8) * 256) ** 2 < 13 ** 2
    steps = np.floor(np.clip((v - 0.06) / 0.54, 0, 1) * 5) / 5
    tooth = (np.abs(tu - 0.5) < 0.5 * (steps + 0.12)) & (v > 0.06)
    thole = (np.abs(tu - 0.5) * 128 + np.abs(v - 0.36) * 256) < 15
    drop = (np.hypot(np.minimum(tu, 1 - tu) * 128, (v - 0.47) * 256) < 11) | \
           ((np.minimum(tu, 1 - tu) * 128 < 3) & (v > 0.47))
    wood = ((band & ~hole) | (tooth & ~thole) | drop)
    edge = (np.abs(v - 0.6) < 0.025) | (np.abs(v - 0.97) < 0.02)
    sh = wood_shade(h, w, 31) * np.where(edge, 1.35, 1.0)
    rgb = np.where(wood[..., None], C("#4d2a1a")[None, None, :] * sh[..., None], HOLE[None, None, :])
    return save_png("HC_Fringe_Carved", rgb, wood.astype(np.float32))


def tex_arch_bracket():
    h, w = 256, 1024
    u, v = grid(h, w)
    x = (u - 0.5) / 0.47
    span = np.abs(x) < 1
    va = 0.6 * np.sqrt(np.clip(1 - x * x, 0, 1)) + 0.07 * np.abs(np.sin(x * np.pi * 2.5)) * (np.abs(x) < 1)
    opening = span & (v < va)
    pend = (np.hypot((u - 0.5) * 1024, (v - 0.42) * 256) < 14) | ((np.abs(u - 0.5) * 1024 < 4) & (v > 0.42))
    top = v > 0.76
    gu, gv = (u * 40) % 1, ((v - 0.76) / 0.24 * 2) % 1
    th = top & (np.abs(gu - 0.5) < 0.28) & (np.abs(gv - 0.5) < 0.3) & (v < 0.97)
    wood = ~(opening | th) | (pend & opening)
    edge = (np.abs(v - va) < 0.03) & span
    sh = wood_shade(h, w, 41) * np.where(edge, 1.35, 1.0)
    rgb = np.where(wood[..., None], C("#552d1b")[None, None, :] * sh[..., None], HOLE[None, None, :])
    return save_png("HC_Arch_Bracket", rgb, wood.astype(np.float32))


def tex_louvre():
    h, w = 512, 256
    u, v = grid(h, w)
    s = (v * 16) % 1.0
    slat = s > 0.22
    sh = 0.55 + 0.6 * s
    rgb = np.where(slat[..., None], C("#4a2d1c")[None, None, :] * sh[..., None] * wood_shade(h, w, 51)[..., None],
                   C("#120c08")[None, None, :])
    frame = (u < 0.06) | (u > 0.94)
    rgb[frame] = C("#3a2215")
    return save_png("HC_Louvre", rgb)


def tex_door():
    h, w = 1024, 512
    u, v = grid(h, w)
    base = C("#3b2014")
    sh = wood_shade(h, w, 61, "v")
    rgb = base[None, None, :] * sh[..., None]
    lighter = C("#6a3f27")
    for lu0, lu1 in ((0.07, 0.47), (0.53, 0.93)):
        for v0, v1 in ((0.05, 0.30), (0.34, 0.62), (0.66, 0.93)):
            inside = (u > lu0) & (u < lu1) & (v > v0) & (v < v1)
            rgb[inside] *= 0.7
            bev = inside & ((np.abs(u - lu0) < 0.012) | (np.abs(u - lu1) < 0.012) |
                            (np.abs(v - v0) < 0.006) | (np.abs(v - v1) < 0.006))
            rgb[bev] = lighter
            cu, cv = (lu0 + lu1) / 2, (v0 + v1) / 2
            pu, pv = (u - cu) / (lu1 - lu0), (v - cv) / ((v1 - v0) * 2)
            if v0 > 0.6:     # carved cross in the upper panels
                cr = ((np.abs(pu) < 0.07) & (np.abs(pv) < 0.2)) | ((np.abs(pv) < 0.035) & (np.abs(pu) < 0.28))
                rgb[inside & cr] = lighter * 1.1
            elif v0 > 0.3:   # diamond inlay
                dm = np.abs(np.abs(pu) + np.abs(pv) * 1.3 - 0.25) < 0.03
                rgb[inside & dm] = lighter
            else:            # star lattice
                sm = star_mask(np.clip(pu + 0.5, 0, 1), np.clip(pv * 1.4 + 0.5, 0, 1), 3, 0.05)
                rgb[inside & sm] = lighter * 0.9
    rgb[np.abs(u - 0.5) < 0.006] = C("#120a06")
    rgb[(u < 0.04) | (u > 0.96) | (v > 0.965) | (v < 0.02)] = C("#2a160d")
    return save_png("HC_Door_Carved", rgb)


def tex_tiles():
    h, w = 256, 512
    u, v = grid(h, w)
    cu, cv = (u * 8) % 1 - 0.5, (v * 4) % 1 - 0.5
    i, j = np.floor(u * 8).astype(int), np.floor(v * 4).astype(int)
    rgb = np.where(((i + j) % 2 == 0)[..., None], C("#1f7f86")[None, None, :], C("#2a5fa8")[None, None, :])
    star = (np.abs(cu) + np.abs(cv) < 0.33) | (np.maximum(np.abs(cu), np.abs(cv)) < 0.23)
    rgb[star] = C("#f2efe4")
    rgb[np.hypot(cu, cv) < 0.1] = C("#e0b33a")
    rgb[(np.abs(cu) > 0.47) | (np.abs(cv) > 0.47)] = C("#d8d2c0")
    rgb[(v < 0.05) | (v > 0.95) | (u < 0.025) | (u > 0.975)] = C("#173a6e")
    return save_png("HC_Tiles_Lunette", rgb)


def tex_mosaic():
    n, lo = 1024, 128
    u, v = grid(lo, lo)
    sky = C("#ffffff")[None, None, :] * (1 - np.clip((v - 0.35) / 0.65, 0, 1))[..., None] + \
        C("#2b5fb4")[None, None, :] * np.clip((v - 0.35) / 0.65, 0, 1)[..., None]
    img = sky.copy()
    # light rays behind the cross
    ang = np.arctan2(v - 0.74, u - 0.5)
    rays = (np.sin(ang * 12) > 0.6) & (v > 0.45)
    img[rays] = img[rays] * 0.75 + C("#dfe9f7") * 0.25
    r = np.hypot(u - 0.5, (v - 0.74))
    img[r < 0.17] = C("#f6f1dc")
    img[np.abs(r - 0.17) < 0.018] = C("#e8b84a")
    cx, cy = u - 0.5, v - 0.74
    cross = ((np.abs(cx) < 0.028) & (np.abs(cy) < 0.12)) | ((np.abs(cy) < 0.028) & (np.abs(cx) < 0.12))
    for ex, ey in ((0, 0.12), (0, -0.12), (0.12, 0), (-0.12, 0)):
        cross |= np.hypot(cx - ex, cy - ey) < 0.035
    img[cross] = C("#1c3f8f")
    # the Nile with white waves
    water = v < 0.3
    img[water] = C("#1d4fa0")
    for k in range(5):
        wl = np.abs(v - (0.04 + k * 0.055 + 0.012 * np.sin(u * 22 + k))) < 0.008
        img[wl & water] = C("#e9f1fb")
    img[(v >= 0.3) & (v < 0.34)] = C("#e4d3a6")
    # felucca (the Holy Family's journey along the Nile, shown only as a boat)
    hull = (v > 0.2) & (v < 0.25) & (np.abs(u - 0.5) < 0.13 - (0.25 - v) * 1.2)
    img[hull] = C("#6b3a1e")
    sail = (u > 0.47) & (v > 0.25) & (v < 0.55) & (u < 0.47 + (0.55 - v) * 0.6)
    img[sail] = C("#fbfbf6")
    img[(np.abs(u - 0.47) < 0.006) & (v > 0.2) & (v < 0.58)] = C("#3b2414")
    # two palms
    for px, lean in ((0.13, 1), (0.87, -1)):
        trunk = (np.abs(u - (px + lean * 0.04 * (v - 0.3))) < 0.014) & (v > 0.3) & (v < 0.64)
        img[trunk] = C("#7a5230")
        top = np.array([px + lean * 0.04 * 0.34, 0.64])
        for k in range(7):
            a = math.pi * (0.1 + 0.8 * k / 6)
            d = np.array([math.cos(a), math.sin(a) * 0.7])
            rel_u, rel_v = u - top[0], v - top[1]
            t = rel_u * d[0] + rel_v * d[1]
            perp = np.abs(-rel_u * d[1] + rel_v * d[0])
            leaf = (t > 0) & (t < 0.13) & (perp < 0.022 * (1 - t / 0.13) + 0.004 + 0.02 * t * t * 40 * 0)
            img[leaf] = C("#2f7a3a")
    # tesserae: upsample with per-tile jitter + grout lines
    f = n // lo
    big = np.kron(img, np.ones((f, f, 1), np.float32))
    jit = np.kron(np.random.default_rng(71).random((lo, lo)).astype(np.float32), np.ones((f, f), np.float32))
    big = big * (0.88 + 0.2 * jit[..., None])
    yy, xx = np.mgrid[0:n, 0:n]
    grout = (yy % f == 0) | (xx % f == 0)
    big[grout] = big[grout] * 0.55 + C("#9a978e") * 0.2
    border = (yy < 24) | (yy > n - 25) | (xx < 24) | (xx > n - 25)
    big[border] = C("#c9a45a") * (0.85 + 0.2 * jit[border][..., None])
    return save_png("HC_Mosaic_BlueWhite", big)


def tex_icon():
    h, w = 384, 256
    u, v = grid(h, w)
    rgb = (C("#c99a3f")[None, None, :] * (0.85 + 0.3 * fbm(h, w, 6, 3, 81))[..., None])
    robe = (v > 0.1) & (v < 0.62) & (np.abs(u - 0.5) < 0.12 + (0.62 - v) * 0.32)
    rgb[robe] = C("#1f3d7a")
    mantle = robe & (np.abs(u - 0.5) > 0.06 + (0.62 - v) * 0.2)
    rgb[mantle] = C("#8c1f22")
    halo = np.hypot(u - 0.5, (v - 0.72) * 1.5) < 0.17
    rgb[halo] = C("#f0cf6e")
    rgb[np.abs(np.hypot(u - 0.5, (v - 0.72) * 1.5) - 0.17) < 0.012] = C("#7a5a20")
    head = np.hypot(u - 0.5, (v - 0.71) * 1.5) < 0.085
    rgb[head] = C("#5a3a26")       # dark veil, no face
    frame = (u < 0.07) | (u > 0.93) | (v < 0.05) | (v > 0.95)
    rgb[frame] = C("#5b1416")
    return save_png("HC_Icon", rgb)


def tex_rose():
    n = 256
    u, v = grid(n, n)
    x, y = u - 0.5, v - 0.5
    r = np.hypot(x, y)
    a = np.arctan2(y, x)
    rgb = np.empty((n, n, 3), np.float32)
    rgb[:] = C("#e7dcc4")
    glass = r < 0.44
    petal = (np.cos(a * 8) > 0)
    rgb[glass] = np.where(petal[glass][..., None], C("#203e74")[None, :], C("#7a3b22")[None, :])
    spokes = (np.abs(np.sin(a * 8 / 2 * 2)) < 0.12) & glass & (r > 0.08)
    rgb[spokes] = C("#e7dcc4")
    rgb[np.abs(r - 0.28) < 0.02] = C("#e7dcc4")
    rgb[r < 0.08] = C("#e7dcc4")
    rgb[r < 0.05] = C("#c9a24a")
    return save_png("HC_RoseWindow", rgb)


def tex_paving():
    n = 1024
    u, v = grid(n, n)
    ti, tj = np.floor(u * 4).astype(int), np.floor(v * 4).astype(int)
    rnd = np.random.default_rng(91).random((4, 4)).astype(np.float32)
    tv = rnd[tj, ti]
    base = C("#8a5546")
    noise = fbm(n, n, 8, 4, 92)
    streak = fbm(n, n, 3, 3, 93, aspect=4.0)
    rgb = base[None, None, :] * (0.82 + 0.25 * tv[..., None] + 0.22 * (noise[..., None] - 0.5) +
                                 0.12 * (streak[..., None] - 0.5))
    gu, gv = (u * 4) % 1, (v * 4) % 1
    grout = (np.minimum(gu, 1 - gu) < 0.006) | (np.minimum(gv, 1 - gv) < 0.006)
    rgb[grout] = C("#5a3d33")
    return save_png("HC_Paving_RedStone", rgb)


def tex_foliage():
    n = 512
    u, v = grid(n, n)
    n1 = fbm(n, n, 16, 4, 101)
    n2 = vnoise(n, n, 64, 64, 102)
    leaf = np.clip((n1 - 0.35) * 2.2 + (n2 - 0.5) * 0.6, 0, 1)
    dark, light = C("#173a10"), C("#6d9a35")
    rgb = dark[None, None, :] * (1 - leaf[..., None]) + light[None, None, :] * leaf[..., None]
    spec = vnoise(n, n, 128, 128, 103) > 0.82
    rgb[spec] = rgb[spec] * 1.25
    return save_png("HC_Foliage", rgb)


def tinted(src_id, variants, size=1024):
    """Load a CC0 PolyHaven diffuse, keep its luminance detail, re-colour it (photo-matched tints)."""
    path = os.path.join(PH, src_id, f"{src_id}_diff_2k.jpg")
    out = []
    try:
        img = bpy.data.images.load(path)
        w, h = img.size
        a = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(h, w, 4)[..., :3]
        f = h // size
        if f > 1:
            a = a[:size * f, :size * f].reshape(size, f, size, f, 3).mean(axis=(1, 3))
        bpy.data.images.remove(img)
        lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    except Exception as e:
        print("TEXTURE_FALLBACK", src_id, e)
        lum = 0.5 + 0.2 * fbm(size, size, 8, 4, hash(src_id) % 1000)
    rel = lum / max(1e-4, float(lum.mean()))
    for name, hx, contrast in variants:
        r = 1 + (rel - 1) * contrast
        out.append(save_png(name, C(hx)[None, None, :] * r[..., None]))
    return out


print("TEXTURES ...")
T_STONE, T_STONE_D = tinted("sandstone_blocks_08", [("HC_Stone_Cream", "#e6d9bb", 1.0), ("HC_Stone_Shadow", "#b8a586", 0.9)])
T_OCHRE, T_OCHRE_D = tinted("old_sandstone_02", [("HC_Stone_Ochre", "#cfb488", 1.1), ("HC_Stone_OchreDark", "#9f8761", 1.0)])
T_PLASTER, = tinted("white_rough_plaster", [("HC_Plaster_Cream", "#ece2c9", 0.12)])
T_MARBLE, = tinted("marble_01", [("HC_Marble_Steps", "#ece8dd", 0.5)])
T_WOODRED, = tinted("old_planks_02", [("HC_Wood_RedBrown", "#7d3f24", 0.8)])
T_WOODDK, = tinted("weathered_brown_planks", [("HC_Wood_Dark", "#4b2a18", 0.8)])
T_LATTICE = tex_lattice()
T_PANEL, T_PANEL2 = tex_panels()
T_FRINGE = tex_fringe()
T_ARCH = tex_arch_bracket()
T_LOUVRE = tex_louvre()
T_DOOR = tex_door()
T_TILES = tex_tiles()
T_MOSAIC = tex_mosaic()
T_ICON = tex_icon()
T_ROSE = tex_rose()
T_PAVE = tex_paving()
T_FOLIAGE = tex_foliage()

# =================================================================== materials
MATS, TILE = {}, {}


def mat(name, rgb=(0.8, 0.8, 0.8), rough=0.7, metal=0.0, tex=None, tile=1.0, cutout=False, emit=0.0,
        emit_rgb=None, double=False):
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
    if tex is not None:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = tex
        t.location = (-500, 250)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if cutout:
            mth = nt.nodes.new("ShaderNodeMath")
            mth.operation = "ROUND"
            mth.location = (-250, 0)
            nt.links.new(t.outputs["Alpha"], mth.inputs[0])
            nt.links.new(mth.outputs[0], b.inputs["Alpha"])
            try:
                m.surface_render_method = "DITHERED"
            except Exception:
                pass
            double = True
    if emit > 0:
        b.inputs["Emission Color"].default_value = (*(emit_rgb or rgb), 1)
        b.inputs["Emission Strength"].default_value = emit
    m.use_backface_culling = not double
    m.diffuse_color = (*rgb, 1)
    MATS[name] = m
    TILE[name] = tile
    return m


M_STONE = mat("HC_Stone_Cream", (0.78, 0.70, 0.52), 0.85, tex=T_STONE, tile=2.4)
M_STONE_D = mat("HC_Stone_Recess", (0.48, 0.40, 0.28), 0.9, tex=T_STONE_D, tile=2.4)
M_OCHRE = mat("HC_Stone_Ochre", (0.62, 0.48, 0.27), 0.85, tex=T_OCHRE, tile=2.0)
M_OCHRE_D = mat("HC_Stone_OchreRecess", (0.36, 0.26, 0.14), 0.9, tex=T_OCHRE_D, tile=2.0)
M_PLASTER = mat("HC_Plaster_Cream", (0.83, 0.76, 0.58), 0.8, tex=T_PLASTER, tile=3.0)
M_DOME = mat("HC_Dome_WhitePlaster", (0.82, 0.80, 0.74), 0.55)
M_MARBLE = mat("HC_Marble_Steps", (0.84, 0.81, 0.74), 0.35, tex=T_MARBLE, tile=1.6)
M_WOOD_RED = mat("HC_Wood_Columns", (0.20, 0.06, 0.025), 0.5, tex=T_WOODRED, tile=1.6)
M_WOOD_DK = mat("HC_Wood_Dark", (0.07, 0.025, 0.01), 0.55, tex=T_WOODDK, tile=1.6)
M_LAT_CUT = mat("HC_Mashrabiya_Cutout", (0.10, 0.04, 0.02), 0.6, tex=T_LATTICE, tile=0.7, cutout=True)
M_LAT_OPQ = mat("HC_Mashrabiya_Window", (0.10, 0.04, 0.02), 0.6, tex=T_LATTICE, tile=0.7)
M_PANEL = mat("HC_LatticePanel_Cutout", (0.10, 0.04, 0.02), 0.6, tex=T_PANEL, cutout=True)
M_PANEL2 = mat("HC_BalconyPanels_Cutout", (0.10, 0.04, 0.02), 0.6, tex=T_PANEL2, cutout=True)
M_FRINGE = mat("HC_CarvedFringe_Cutout", (0.08, 0.03, 0.015), 0.6, tex=T_FRINGE, cutout=True)
M_ARCH = mat("HC_CarvedArch_Cutout", (0.09, 0.03, 0.015), 0.6, tex=T_ARCH, cutout=True)
M_LOUVRE = mat("HC_Tower_Louvre", (0.06, 0.03, 0.015), 0.7, tex=T_LOUVRE)
M_DOOR = mat("HC_Door_CarvedWood", (0.05, 0.02, 0.01), 0.55, tex=T_DOOR)
M_TILES = mat("HC_Tiles_Lunette", (0.05, 0.25, 0.35), 0.3, tex=T_TILES)
M_MOSAIC = mat("HC_Mosaic_BlueWhite", (0.2, 0.35, 0.7), 0.45, tex=T_MOSAIC)
M_ICON = mat("HC_Icon", (0.6, 0.4, 0.1), 0.4, tex=T_ICON)
M_ROSE = mat("HC_RoseWindow", (0.3, 0.3, 0.4), 0.3, tex=T_ROSE)
M_PAVE = mat("HC_Paving_RedStone", (0.27, 0.11, 0.07), 0.32, tex=T_PAVE, tile=2.4)
M_FOLIAGE = mat("HC_Foliage_Shrubs", (0.05, 0.15, 0.03), 0.8, tex=T_FOLIAGE, tile=0.45)
M_PALM = mat("HC_Leaves_Palm", (0.06, 0.16, 0.03), 0.7, double=True)
M_SOIL = mat("HC_Soil", (0.05, 0.035, 0.022), 0.95)
M_TERRA = mat("HC_Terracotta", (0.42, 0.13, 0.06), 0.8)
M_IRON = mat("HC_Iron_Black", (0.015, 0.015, 0.016), 0.45, 0.6)
M_GLASS = mat("HC_Lantern_Glass", (0.9, 0.75, 0.45), 0.2, emit=1.5, emit_rgb=(1.0, 0.78, 0.45))
M_SKIRT = mat("HC_Skirting_RedStone", (0.17, 0.065, 0.045), 0.5)
M_EDGE = mat("HC_Bed_Edging", (0.42, 0.40, 0.36), 0.8)
M_TRUNK = mat("HC_Palm_Trunk", (0.18, 0.12, 0.07), 0.9)


# =================================================================== mesh builder
class MB:
    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []
        self.explicit = set()

    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def face(self, pts, m, uvs=None, out=None, smooth=False):
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.mi(m)
        f.smooth = smooth
        if out is not None:
            f.normal_update()
            if f.normal.dot(Vector(out)) < 0:
                f.normal_flip()
        if uvs is not None:
            d = {v: uv for v, uv in zip(vs, uvs)}
            for l in f.loops:
                l[self.uv].uv = d[l.vert]
            self.explicit.add(f)
        return f

    def plane(self, O, U, V, pts2d, m, uv_rect=None, uv_scale=None, uv_off=(0.0, 0.0)):
        """planar polygon given in a 2D frame (U right, V up as seen from the front; normal = U x V)"""
        O, U, V = Vector(O), Vector(U), Vector(V)
        pts = [O + U * a + V * b for a, b in pts2d]
        uvs = None
        if uv_rect is not None:
            u0, v0, u1, v1 = uv_rect
            uvs = [((a - u0) / (u1 - u0), (b - v0) / (v1 - v0)) for a, b in pts2d]
        elif uv_scale is not None:
            su, sv = uv_scale if isinstance(uv_scale, tuple) else (uv_scale, uv_scale)
            uvs = [((a - uv_off[0]) / su, (b - uv_off[1]) / sv) for a, b in pts2d]
        return self.face(pts, m, uvs)

    def lathe(self, prof, segs, m, smooth=False, cap0=False, cap1=False, closed=False, mtx=None, phase=0.0,
              sx=1.0, sy=1.0):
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

    def bx(self, x0, x1, y0, y1, z0, z1, m):
        return self.box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), m)

    def rbox(self, c, s, bevel, m, segs=2, rot=None):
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

    def cyl(self, p0, p1, r, segs, m, smooth=True, caps=True, r1=None):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.lathe([(r, 0), (r if r1 is None else r1, d.length)], segs, m, smooth, caps, caps,
                   mtx=Matrix.Translation(p0) @ rot)

    def sphere(self, c, r, m, u=10, v=6, sz=1.0, smooth=True):
        prof = [(r * math.sin(math.pi * k / v), -r * math.cos(math.pi * k / v) * sz) for k in range(v + 1)]
        self.lathe(prof, u, m, smooth, mtx=Matrix.Translation(Vector(c)))

    def torus(self, c, R, r, m, segR=16, segr=6, rot=None, smooth=True):
        prof = [(R + r * math.cos(TAU * k / segr), r * math.sin(TAU * k / segr)) for k in range(segr)]
        M = Matrix.Translation(Vector(c)) @ (rot if rot is not None else Matrix.Identity(4))
        self.lathe(prof, segR, m, smooth, closed=True, mtx=M)

    def sweep(self, pts, radii, sides, m, smooth=True, caps=True):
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
        p0, p1 = Vector(p0), Vector(p1)
        z = (p1 - p0).normalized()
        x = Vector(side)
        x = (x - x.dot(z) * z).normalized()
        y = z.cross(x)
        rot = Matrix((x, y, z)).transposed().to_4x4()
        self.box((p0 + p1) / 2, (w, t, (p1 - p0).length), m, rot)

    def prism(self, pts, off, m):
        """extrude a planar polygon by 'off' into a closed prism"""
        off = Vector(off)
        a = [self.bm.verts.new(Vector(p)) for p in pts]
        b = [self.bm.verts.new(Vector(p) + off) for p in pts]
        fs = [self.bm.faces.new(a), self.bm.faces.new(list(reversed(b)))]
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            fs.append(self.bm.faces.new((a[i], a[j], b[j], b[i])))
        bmesh.ops.recalc_face_normals(self.bm, faces=fs)
        idx = self.mi(m)
        for f in fs:
            f.material_index = idx

    def mark(self):
        return set(self.bm.verts)

    def since(self, start):
        return [v for v in self.bm.verts if v not in start]

    def finish(self, name):
        bm = self.bm
        bm.normal_update()
        # box-projected UVs (world metres / material tile size) for every face without explicit UVs
        for f in bm.faces:
            if f in self.explicit:
                continue
            t = TILE.get(self.mats[f.material_index].name, 1.0) if self.mats else 1.0
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            for l in f.loops:
                c = l.vert.co
                if ax == 0:
                    uv = (c.y if n.x > 0 else -c.y, c.z)
                elif ax == 1:
                    uv = (-c.x if n.y > 0 else c.x, c.z)
                else:
                    uv = (c.x, c.y if n.z > 0 else -c.y)
                l[self.uv].uv = (uv[0] / t, uv[1] / t)
        for e in bm.edges:
            if len(e.link_faces) == 2 and all(f.smooth for f in e.link_faces):
                if self.mats[e.link_faces[0].material_index] is M_FOLIAGE:
                    continue      # keep shrubs fully soft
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
        return ob


def spline(ctrl, sub):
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


def arch_pts(w, hs, x0=0.0, y0=0.0, segs=12, rise=None):
    """closed arch outline (CCW): bottom edge, right jamb, round head, left jamb"""
    rise = w / 2 if rise is None else rise
    pts = [(x0 - w / 2, y0), (x0 + w / 2, y0)]
    for k in range(segs + 1):
        a = math.pi * k / segs
        pts.append((x0 + w / 2 * math.cos(a), y0 + hs + rise * math.sin(a)))
    return pts


def arch_path(w, hs, x0=0.0, y0=0.0, segs=12, rise=None):
    """open arch outline for a moulding: left foot -> over the head -> right foot"""
    rise = w / 2 if rise is None else rise
    pts = [(x0 - w / 2, y0)]
    for k in range(segs + 1):
        a = math.pi - math.pi * k / segs
        pts.append((x0 + w / 2 * math.cos(a), y0 + hs + rise * math.sin(a)))
    pts.append((x0 + w / 2, y0))
    return pts


def to3d(O, U, V, pts2d):
    O, U, V = Vector(O), Vector(U), Vector(V)
    return [O + U * a + V * b for a, b in pts2d]


def coptic_cross(mb, base, h, m=None):
    """black metal cross with trefoil (three-ball) ends, in the XZ plane (faces -Y)"""
    m = m or M_IRON
    cx, cy, cz = base
    t = 0.075 * h
    arm = 0.30 * h
    zc = cz + 0.62 * h
    mb.bx(cx - t / 2, cx + t / 2, cy - t / 2, cy + t / 2, cz, cz + h, m)
    mb.bx(cx - arm, cx + arm, cy - t / 2, cy + t / 2, zc - t / 2, zc + t / 2, m)
    rb = 0.06 * h
    for ex, ez, dx, dz in ((0, cz + h, 0, 1), (-arm, zc, -1, 0), (arm, zc, 1, 0)):
        tip = Vector((cx + ex + dx * rb * 0.6, cy, ez + dz * rb * 0.6))
        side = Vector((dz, 0, dx))
        for o in (Vector((dx, 0, dz)) * rb * 0.8, side * rb * 1.0, -side * rb * 1.0):
            mb.sphere(tip + o, rb, m, 8, 5)
    mb.sphere((cx, cy, cz + 0.04 * h), 0.09 * h, m, 8, 5)


# =================================================================== layout constants
CW = 6.0                      # courtyard half width (12 m)
Y_ENT = -17.0                 # street end of the courtyard
STAIR_Y0 = 10.6               # front of the first step
NR = 27                       # risers
DECK_Z = 6.0                  # portico floor
RISE = DECK_Z / NR            # 0.222
TREAD = 0.27
PODIUM_Y = STAIR_Y0 + (NR - 1) * TREAD   # 17.62: last riser / front of the portico deck
SW = 2.2                      # half clear width of the stairs (4.4 m)
SX0, SX1 = 2.2, 2.55          # stair side walls
Y_C = PODIUM_Y + 0.3          # column line
WALL_Y = PODIUM_Y + 3.6       # portico back wall face
COLS_X = [-5.7, -2.4, 2.4, 5.7]
Z_CAP, Z_BEAM0, Z_BEAM1 = 10.6, 10.9, 11.25
Z_SLAB0, Z_SLAB1 = 11.9, 12.12
Z_UPPER = 16.0
TW_X, TW_Y0 = 3.75, WALL_Y + 0.35
SLOPE = RISE / TREAD


def zline(y):
    """top of the stair side walls (parallel to the nosing line)"""
    return RISE + 0.3 + (y - STAIR_Y0) * SLOPE


# =================================================================== 1. facade
def build_facade():
    mb = MB()
    # podium under the portico + marble deck (its front = the last riser)
    mb.bx(-6.0, 6.0, PODIUM_Y, WALL_Y + 0.6, 0, DECK_Z - RISE - 0.01, M_STONE)
    mb.bx(-6.0, 6.0, PODIUM_Y, WALL_Y + 0.05, DECK_Z - RISE - 0.01, DECK_Z, M_MARBLE)
    mb.bx(-6.0, 6.0, PODIUM_Y - 0.06, PODIUM_Y + 0.05, DECK_Z - RISE - 0.12, DECK_Z - RISE - 0.01, M_STONE)
    # ground-floor doors under the landings (lattice transom, stone frame)
    F = (0, -1, 0)
    for sx in (-1, 1):
        x = sx * 4.25
        O = (x, PODIUM_Y - 0.02, 0)
        mb.plane(O, (1, 0, 0), (0, 0, 1), [(-0.6, 0), (0.6, 0), (0.6, 2.45), (-0.6, 2.45)], M_DOOR,
                 uv_rect=(-0.6, 0, 0.6, 2.45))
        mb.plane(O, (1, 0, 0), (0, 0, 1), [(-0.6, 2.55), (0.6, 2.55), (0.6, 3.15), (-0.6, 3.15)], M_LAT_OPQ,
                 uv_scale=0.6)
        mb.bx(x - 0.78, x - 0.6, PODIUM_Y - 0.1, PODIUM_Y, 0, 3.3, M_STONE)
        mb.bx(x + 0.6, x + 0.78, PODIUM_Y - 0.1, PODIUM_Y, 0, 3.3, M_STONE)
        mb.bx(x - 0.85, x + 0.85, PODIUM_Y - 0.12, PODIUM_Y, 3.3, 3.5, M_STONE)
        mb.bx(x - 0.6, x + 0.6, PODIUM_Y - 0.06, PODIUM_Y, 2.45, 2.55, M_WOOD_DK)

    # ---- portico back wall (ochre ashlar) with three doors
    mb.bx(-6.0, 6.0, WALL_Y, WALL_Y + 0.6, DECK_Z, Z_BEAM1 + 0.05, M_OCHRE)
    zf = DECK_Z
    O = (0, WALL_Y - 0.02, zf)
    U, V = (1, 0, 0), (0, 0, 1)
    # central door: rectangular, stone surround, tile lunette and a carved stone panel above
    mb.plane(O, U, V, [(-0.78, 0), (0.78, 0), (0.78, 2.9), (-0.78, 2.9)], M_DOOR, uv_rect=(-0.78, 0, 0.78, 2.9))
    for x0, x1 in ((-1.05, -0.78), (0.78, 1.05)):
        mb.bx(x0, x1, WALL_Y - 0.12, WALL_Y, zf, zf + 3.15, M_STONE)
    mb.bx(-1.2, 1.2, WALL_Y - 0.15, WALL_Y, zf + 2.9, zf + 3.2, M_STONE)
    mb.plane((0, WALL_Y - 0.025, zf), U, V, arch_pts(1.7, 0.05, 0, 3.3, 12, 0.42), M_TILES,
             uv_rect=(-0.85, 3.3, 0.85, 3.77))
    mb.bx(-0.95, 0.95, WALL_Y - 0.08, WALL_Y, zf + 3.95, zf + 4.45, M_OCHRE_D)
    mb.sweep(to3d((0, WALL_Y - 0.03, zf), U, V, arch_path(1.85, 0.05, 0, 3.25, 12, 0.5)), 0.06, 6, M_STONE)
    # side doors in tall round-arched recesses
    for sx in (-1, 1):
        x = sx * 4.05
        Orec = (x, WALL_Y - 0.015, zf)
        mb.plane(Orec, U, V, arch_pts(2.3, 2.75), M_OCHRE_D, uv_scale=2.0)
        mb.sweep(to3d((x, WALL_Y - 0.03, zf), U, V, arch_path(2.42, 2.75)), 0.09, 6, M_STONE)
        Od = (x, WALL_Y - 0.035, zf)
        mb.plane(Od, U, V, [(-0.65, 0), (0.65, 0), (0.65, 2.45), (-0.65, 2.45)], M_DOOR,
                 uv_rect=(-0.65, 0, 0.65, 2.45))
        mb.bx(x - 0.8, x + 0.8, WALL_Y - 0.14, WALL_Y - 0.02, zf + 2.45, zf + 2.62, M_STONE)
        mb.plane((x, WALL_Y - 0.04, zf), U, V, arch_pts(1.6, 0.05, 0, 2.68, 12, 0.36), M_TILES,
                 uv_rect=(-0.8, 2.68, 0.8, 3.09))
        mb.plane((x, WALL_Y - 0.04, zf), U, V, [(-0.3, 3.35), (0.3, 3.35), (0.3, 3.85), (-0.3, 3.85)], M_LAT_OPQ,
                 uv_scale=0.5)
    # ---- upper wall behind the balcony, three arched lattice windows
    mb.bx(-6.2, 6.2, WALL_Y, WALL_Y + 0.6, Z_BEAM1, Z_UPPER, M_PLASTER)
    for x in (-4.0, 0.0, 4.0):
        w = 1.35 if x == 0 else 1.2
        mb.plane((x, WALL_Y - 0.02, 0), U, V, arch_pts(w, 1.75, 0, Z_SLAB1 + 0.25), M_LAT_OPQ,
                 uv_scale=0.6)
        mb.sweep(to3d((x, WALL_Y - 0.04, 0), U, V, arch_path(w + 0.12, 1.75, 0, Z_SLAB1 + 0.25)), 0.07, 6,
                 M_WOOD_DK)
        mb.sweep(to3d((x, WALL_Y - 0.03, 0), U, V, arch_path(w + 0.42, 1.8, 0, Z_SLAB1 + 0.2)), 0.08, 6,
                 M_STONE)
    # moulded cornice on top of the upper wall
    mb.bx(-6.45, 6.45, WALL_Y - 0.18, WALL_Y + 0.6, Z_UPPER - 0.45, Z_UPPER - 0.25, M_STONE)
    mb.bx(-6.6, 6.6, WALL_Y - 0.32, WALL_Y + 0.6, Z_UPPER - 0.25, Z_UPPER, M_STONE)
    mb.bx(-6.2, 6.2, WALL_Y - 0.1, WALL_Y + 0.6, Z_SLAB1 + 2.95, Z_SLAB1 + 3.1, M_STONE)
    # ---- pediment with rose window and cross
    PY = WALL_Y - 0.12
    apex = 18.15
    mb.bx(-2.95, 2.95, PY - 0.22, PY + 0.75, Z_UPPER, Z_UPPER + 0.18, M_STONE)
    mb.prism([(-2.75, PY, Z_UPPER + 0.18), (2.75, PY, Z_UPPER + 0.18), (0, PY, apex)], (0, 0.75, 0), M_PLASTER)
    for sx in (-1, 1):
        mb.bar((sx * 2.98, PY + 0.25, Z_UPPER + 0.12), (0, PY + 0.25, apex + 0.16), 1.0, 0.2, M_STONE, side=(0, 1, 0))
    rc = Vector((0, PY - 0.012, 17.0))
    circ = [(0.46 * math.cos(TAU * k / 24), 0.46 * math.sin(TAU * k / 24)) for k in range(24)]
    mb.plane(rc, U, V, circ, M_ROSE, uv_rect=(-0.5, -0.5, 0.5, 0.5))
    mb.torus(rc + Vector((0, -0.01, 0)), 0.5, 0.06, M_STONE, 24, 6, rot=Matrix.Rotation(math.pi / 2, 4, "X"))
    coptic_cross(mb, (0, PY + 0.3, apex + 0.22), 1.15)
    # wall behind the pediment, between the towers
    mb.bx(-2.6, 2.6, WALL_Y + 0.6, TW_Y0 + 2.3, 15.0, 18.05, M_PLASTER)
    mb.bx(-2.7, 2.7, WALL_Y + 0.5, TW_Y0 + 2.4, 18.05, 18.2, M_STONE)
    # ---- the two bell towers
    # slim square towers (photo proportions: tier1 ~1.9x its width, tier2 ~1.25x, tall pointed onion dome)
    H1, H2 = 1.15, 0.98                  # half widths of the two tiers
    Z1, Z2 = 19.75, 22.55                # tops of tier 1 / tier 2 shafts
    for sx in (-1, 1):
        cx = sx * TW_X
        y0 = TW_Y0
        cy = y0 + H1
        mb.bx(cx - H1, cx + H1, cy - H1, cy + H1, 15.0, Z1, M_PLASTER)
        mb.bx(cx - H1 - 0.08, cx + H1 + 0.08, cy - H1 - 0.08, cy + H1 + 0.08, Z_UPPER - 0.05, Z_UPPER + 0.25, M_STONE)
        mb.bx(cx - H1 - 0.06, cx + H1 + 0.06, cy - H1 - 0.06, cy + H1 + 0.06, Z1 - 0.18, Z1, M_STONE)
        mb.bx(cx - H1 - 0.14, cx + H1 + 0.14, cy - H1 - 0.14, cy + H1 + 0.14, Z1, Z1 + 0.14, M_STONE)
        mb.bx(cx - H1 - 0.26, cx + H1 + 0.26, cy - H1 - 0.26, cy + H1 + 0.26, Z1 + 0.14, Z1 + 0.32, M_STONE)
        mb.bx(cx - H2, cx + H2, cy - H2, cy + H2, Z1 + 0.32, Z2, M_PLASTER)
        mb.bx(cx - H2 - 0.05, cx + H2 + 0.05, cy - H2 - 0.05, cy + H2 + 0.05, Z1 + 0.32, Z1 + 0.5, M_STONE)
        mb.bx(cx - H2 - 0.1, cx + H2 + 0.1, cy - H2 - 0.1, cy + H2 + 0.1, Z2, Z2 + 0.12, M_STONE)
        mb.bx(cx - H2 - 0.22, cx + H2 + 0.22, cy - H2 - 0.22, cy + H2 + 0.22, Z2 + 0.12, Z2 + 0.3, M_STONE)
        sides = lambda hw: [((cx, cy - hw - 0.012, 0), (1, 0, 0)), ((cx, cy + hw + 0.012, 0), (-1, 0, 0)),
                            ((cx - hw - 0.012, cy, 0), (0, -1, 0)), ((cx + hw + 0.012, cy, 0), (0, 1, 0))]
        for O, Ud in sides(H1):
            mb.plane(O, Ud, V, arch_pts(0.72, 2.2, 0, 16.75), M_LOUVRE, uv_rect=(-0.36, 16.75, 0.36, 19.31))
            Of = Vector(O) - Vector(Ud).cross(Vector(V)) * 0.02
            mb.sweep(to3d(Of, Ud, V, arch_path(0.88, 2.2, 0, 16.7)), 0.065, 6, M_PLASTER)
        for O, Ud in sides(H2):
            mb.plane(O, Ud, V, arch_pts(0.6, 1.5, 0, 20.4), M_LOUVRE, uv_rect=(-0.3, 20.4, 0.3, 22.2))
            Of = Vector(O) - Vector(Ud).cross(Vector(V)) * 0.02
            mb.sweep(to3d(Of, Ud, V, arch_path(0.74, 1.5, 0, 20.35)), 0.055, 6, M_PLASTER)
        # drum + tall pointed onion dome + finial + cross
        z0 = Z2 + 0.3
        prof = [(0.0, 0.0), (0.8, 0.0), (0.8, 0.26), (0.87, 0.28), (0.87, 0.37), (0.74, 0.41), (0.82, 0.6),
                (0.87, 0.82), (0.84, 1.02), (0.73, 1.22), (0.56, 1.42), (0.37, 1.6), (0.2, 1.76), (0.09, 1.88),
                (0.05, 1.97), (0.11, 2.02), (0.05, 2.09), (0.0, 2.12)]
        mb.lathe([(r, z0 + z) for r, z in prof], 20, M_DOME, smooth=True, mtx=Matrix.Translation((cx, cy, 0)))
        coptic_cross(mb, (cx, cy, z0 + 2.1), 1.0)
    # ---- nave block, side wings (frame the courtyard end), roof parapets
    mb.bx(-6.0, 6.0, WALL_Y + 0.6, 42.0, 0, 15.4, M_PLASTER)
    mb.bx(-11.5, -6.0, 13.0, 36.0, 0, 12.4, M_STONE)
    mb.bx(-11.7, -5.8, 12.8, 36.0, 12.4, 12.75, M_STONE)
    mb.bx(-11.5, -6.0, 12.95, 13.0, 9.0, 9.15, M_STONE)
    mb.bx(6.0, 11.5, PODIUM_Y, 36.0, 0, 13.5, M_PLASTER)
    # small windows on the left wing (seen above the courtyard wall)
    for y in (14.6, 16.3):
        mb.plane((-5.99, y, 0), (0, 1, 0), V, arch_pts(0.7, 1.0, 0, 8.0), M_LAT_OPQ, uv_scale=0.5)
    for x in (-10.0, -8.0):
        mb.plane((x, 12.99, 0), (1, 0, 0), V, arch_pts(0.8, 1.2, 0, 8.4), M_LAT_OPQ, uv_scale=0.5)
    return mb.finish("HangingChurch_Facade")


# =================================================================== 2. wooden balcony + portico
def hanging_lantern(mb, x, y, z_top, z_lamp, s=1.0):
    mb.cyl((x, y, z_top), (x, y, z_lamp), 0.012, 4, M_IRON, smooth=False)
    prof = [(0.0, -0.62), (0.04, -0.58), (0.12, -0.54), (0.16, -0.47), (0.13, -0.47), (0.13, -0.17),
            (0.18, -0.17), (0.17, -0.14), (0.04, -0.03), (0.0, 0.0)]
    prof = [(r * s, z * s) for r, z in prof]
    ms = [M_IRON] * 4 + [M_GLASS] + [M_IRON] * 4
    mb.lathe(prof, 6, ms, False, mtx=Matrix.Translation((x, y, z_lamp)))


def build_portico():
    mb = MB()
    # turned wooden columns on stone pedestals
    for x in COLS_X:
        mb.bx(x - 0.3, x + 0.3, Y_C - 0.3, Y_C + 0.3, DECK_Z, DECK_Z + 0.68, M_STONE)
        mb.bx(x - 0.34, x + 0.34, Y_C - 0.34, Y_C + 0.34, DECK_Z + 0.68, DECK_Z + 0.78, M_STONE)
        zb = DECK_Z + 0.78
        prof = [(0.0, zb), (0.25, zb), (0.25, zb + 0.06), (0.2, zb + 0.1), (0.22, zb + 0.16), (0.17, zb + 0.24),
                (0.165, zb + 0.7), (0.152, Z_CAP - 0.6), (0.148, Z_CAP - 0.32), (0.19, Z_CAP - 0.27),
                (0.19, Z_CAP - 0.2), (0.15, Z_CAP - 0.16), (0.16, Z_CAP - 0.08), (0.24, Z_CAP), (0.0, Z_CAP)]
        mb.lathe(prof, 12, M_WOOD_RED, smooth=True, mtx=Matrix.Translation((x, Y_C, 0)))
        mb.bx(x - 0.27, x + 0.27, Y_C - 0.27, Y_C + 0.27, Z_CAP, Z_CAP + 0.12, M_WOOD_DK)
        mb.bx(x - 0.6, x + 0.6, Y_C - 0.16, Y_C + 0.16, Z_CAP + 0.12, Z_BEAM0, M_WOOD_DK)
    # beam, lattice frieze, carved cusped arches between the columns
    mb.bx(-6.0, 6.0, Y_C - 0.2, Y_C + 0.2, Z_BEAM0, Z_BEAM1, M_WOOD_DK)
    mb.bx(-6.0, 6.0, Y_C - 0.15, Y_C + 0.2, Z_BEAM1, Z_SLAB0, M_WOOD_DK)
    mb.plane((0, Y_C - 0.2, 0), (1, 0, 0), (0, 0, 1),
             [(-6.0, Z_BEAM1 + 0.02), (6.0, Z_BEAM1 + 0.02), (6.0, Z_SLAB0 - 0.02), (-6.0, Z_SLAB0 - 0.02)], M_PANEL2,
             uv_scale=(1.5, Z_SLAB0 - Z_BEAM1 - 0.04), uv_off=(-6.0, Z_BEAM1 + 0.02))
    xs = [-6.0] + COLS_X + [6.0]
    for xa, xb in zip(xs, xs[1:]):
        a, b = xa + (0.25 if xa > -6 else 0.0), xb - (0.25 if xb < 6 else 0.0)
        if b - a < 0.8:
            continue
        mb.plane((0, Y_C - 0.02, 0), (1, 0, 0), (0, 0, 1), [(a, 10.12), (b, 10.12), (b, Z_BEAM0), (a, Z_BEAM0)],
                 M_ARCH, uv_rect=(a, 10.12, b, Z_BEAM0))
    # wooden ceiling of the portico
    mb.bx(-6.0, 6.0, Y_C + 0.2, WALL_Y, Z_BEAM1 - 0.08, Z_BEAM1, M_WOOD_DK)
    for k in range(9):
        y = Y_C + 0.5 + k * 0.36
        mb.bx(-6.0, 6.0, y - 0.06, y + 0.06, Z_BEAM1 - 0.2, Z_BEAM1 - 0.08, M_WOOD_DK)
    # balcony: slab, moulding, carved fringe under the front edge, mashrabiya railing
    yf = Y_C - 0.62
    mb.bx(-6.15, 6.15, yf, WALL_Y, Z_SLAB0, Z_SLAB1, M_WOOD_DK)
    mb.bx(-6.22, 6.22, yf - 0.07, yf + 0.12, Z_SLAB1 - 0.06, Z_SLAB1 + 0.05, M_WOOD_DK)
    mb.bx(-6.15, 6.15, yf + 0.05, Y_C - 0.15, Z_SLAB0 - 0.12, Z_SLAB0, M_WOOD_DK)
    mb.plane((0, yf - 0.005, 0), (1, 0, 0), (0, 0, 1),
             [(-6.15, Z_SLAB0 - 0.46), (6.15, Z_SLAB0 - 0.46), (6.15, Z_SLAB0 + 0.0), (-6.15, Z_SLAB0 + 0.0)], M_FRINGE,
             uv_scale=(0.8, 0.46), uv_off=(-6.15, Z_SLAB0 - 0.46))
    yr = yf + 0.07
    npan = 12
    pw = 12.2 / npan
    for k in range(npan + 1):
        x = -6.1 + k * pw
        mb.bx(x - 0.055, x + 0.055, yr - 0.055, yr + 0.055, Z_SLAB1, Z_SLAB1 + 1.08, M_WOOD_DK)
        mb.sphere((x, yr, Z_SLAB1 + 1.16), 0.06, M_WOOD_DK, 8, 4)
    mb.bx(-6.15, 6.15, yr - 0.09, yr + 0.09, Z_SLAB1 + 1.0, Z_SLAB1 + 1.09, M_WOOD_DK)
    mb.bx(-6.15, 6.15, yr - 0.05, yr + 0.05, Z_SLAB1, Z_SLAB1 + 0.08, M_WOOD_DK)
    mb.plane((0, yr, 0), (1, 0, 0), (0, 0, 1),
             [(-6.1, Z_SLAB1 + 0.08), (6.1, Z_SLAB1 + 0.08), (6.1, Z_SLAB1 + 1.0), (-6.1, Z_SLAB1 + 1.0)], M_PANEL2,
             uv_scale=(2 * pw, 0.92), uv_off=(-6.1, Z_SLAB1 + 0.08))
    # three hanging lanterns
    for x in (-4.05, 0.0, 4.05):
        hanging_lantern(mb, x, Y_C + 1.7, Z_BEAM1 - 0.2, 9.75, 1.0)
    return mb.finish("HangingChurch_WoodBalconyPortico")


# =================================================================== 3. stairs + railings (+ hidden ramp collider)
def slope_railing(mb, x, ya, yb, h=1.0, seg=1.25):
    n = max(1, round((yb - ya) / seg))
    L = (yb - ya) / n
    mb.bar((x, ya, zline(ya) + 0.05), (x, yb, zline(yb) + 0.05), 0.12, 0.08, M_WOOD_DK)
    mb.bar((x, ya, zline(ya) + h), (x, yb, zline(yb) + h), 0.17, 0.09, M_WOOD_DK)
    for k in range(n + 1):
        y = ya + k * L
        mb.bx(x - 0.06, x + 0.06, y - 0.06, y + 0.06, zline(y), zline(y) + h + 0.04, M_WOOD_DK)
    for k in range(n):
        y0, y1 = ya + k * L + 0.06, ya + (k + 1) * L - 0.06
        pts = [(x, y0, zline(y0) + 0.09), (x, y1, zline(y1) + 0.09), (x, y1, zline(y1) + h - 0.04),
               (x, y0, zline(y0) + h - 0.04)]
        mb.face(pts, M_PANEL, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])


def flat_railing(mb, xa, xb, y, z, h=1.0, n=3):
    L = (xb - xa) / n
    mb.bx(xa, xb, y - 0.09, y + 0.09, z + h, z + h + 0.09, M_WOOD_DK)
    mb.bx(xa, xb, y - 0.06, y + 0.06, z, z + 0.08, M_WOOD_DK)
    for k in range(n + 1):
        x = xa + k * L
        mb.bx(x - 0.06, x + 0.06, y - 0.06, y + 0.06, z, z + h + 0.02, M_WOOD_DK)
    for k in range(n):
        x0, x1 = xa + k * L + 0.06, xa + (k + 1) * L - 0.06
        mb.plane((0, y, 0), (1, 0, 0), (0, 0, 1), [(x0, z + 0.08), (x1, z + 0.08), (x1, z + h), (x0, z + h)], M_PANEL,
                 uv_rect=(x0, z + 0.08, x1, z + h))


def build_stairs():
    mb = MB()
    for k in range(1, NR):
        y = STAIR_Y0 + (k - 1) * TREAD
        z = k * RISE
        mb.bx(-SW - 0.1, SW + 0.1, y, PODIUM_Y + 0.02, 0 if k == 1 else z - RISE - 0.02, z - 0.035, M_MARBLE)
        mb.bx(-SW - 0.1, SW + 0.1, y - 0.03, y + TREAD + 0.01, z - 0.035, z, M_MARBLE)   # tread slab with nosing
    yp = STAIR_Y0 - 0.1
    for s in (-1, 1):
        x0, x1 = sorted((s * SX0, s * SX1))
        xc = (x0 + x1) / 2
        poly = [(x0, yp, 0), (x0, Y_C, 0), (x0, Y_C, zline(Y_C)), (x0, yp, zline(yp))]
        mb.prism(poly, (x1 - x0, 0, 0), M_PLASTER)
        mb.bar((xc, yp, zline(yp)), (xc, Y_C - 0.3, zline(Y_C - 0.3)), 0.46, 0.08, M_MARBLE)
        # stone post at the foot of the stairs
        mb.bx(xc - 0.27, xc + 0.27, yp - 0.27, yp + 0.27, 0, 1.55, M_STONE)
        mb.bx(xc - 0.33, xc + 0.33, yp - 0.33, yp + 0.33, 1.55, 1.68, M_STONE)
        mb.bx(xc - 0.2, xc + 0.2, yp - 0.2, yp + 0.2, 1.68, 1.78, M_STONE)
        slope_railing(mb, xc, yp + 0.3, Y_C - 0.32)
        # landing balustrade at the portico level
        flat_railing(mb, s * 2.72 if s > 0 else -5.38, 5.38 if s > 0 else -2.72, PODIUM_Y + 0.08, DECK_Z, 1.0, 3)
        mb.bx(min(s * 5.4, s * 6.0), max(s * 5.4, s * 6.0), PODIUM_Y + 0.02, PODIUM_Y + 0.14, DECK_Z, DECK_Z + 1.1,
              M_STONE)
    stairs = mb.finish("HangingChurch_Stairs")
    # hidden walkable ramp through the step nosings (~39.5 deg)
    cm = MB()
    cm.prism([(-SW, STAIR_Y0 - TREAD, 0), (-SW, PODIUM_Y + 0.6, 0), (-SW, PODIUM_Y + 0.6, DECK_Z),
              (-SW, PODIUM_Y, DECK_Z)], (2 * SW, 0, 0), M_MARBLE)
    col = cm.finish("HangingChurch_StairsCollider")
    col.data.materials.clear()
    col.hide_render = True
    col.display_type = "WIRE"
    return stairs, col


# =================================================================== 4. courtyard
def shrub(mb, c, r, sz=0.8):
    s0 = mb.mark()
    mb.sphere(c, r, M_FOLIAGE, 10, 6, sz=sz)
    for v in mb.since(s0):
        v.co += Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-0.6, 0.8))) * r * 0.11


def lattice_box(mb, x0, x1, y0, y1, z0, z1, post=0.08):
    for x in (x0, x1):
        for y in (y0, y1):
            mb.bx(x - post / 2, x + post / 2, y - post / 2, y + post / 2, z0, z1 + 0.04, M_WOOD_DK)
    mb.bx(x0, x1, y0 - 0.05, y0 + 0.05, z1 - 0.06, z1 + 0.02, M_WOOD_DK)
    mb.bx(x0, x1, y1 - 0.05, y1 + 0.05, z1 - 0.06, z1 + 0.02, M_WOOD_DK)
    mb.bx(x0 - 0.05, x0 + 0.05, y0, y1, z1 - 0.06, z1 + 0.02, M_WOOD_DK)
    mb.bx(x1 - 0.05, x1 + 0.05, y0, y1, z1 - 0.06, z1 + 0.02, M_WOOD_DK)
    h = z1 - z0 - 0.06
    for (O, U, L) in (((0, y0, z0), (1, 0, 0), (x0, x1)), ((0, y1, z0), (-1, 0, 0), (-x1, -x0)),
                      ((x0, 0, z0), (0, -1, 0), (-y1, -y0)), ((x1, 0, z0), (0, 1, 0), (y0, y1))):
        a, b = L
        n = max(1, round((b - a) / 0.9))
        for k in range(n):
            ua, ub = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
            mb.plane(O, U, (0, 0, 1), [(ua, 0), (ub, 0), (ub, h), (ua, h)], M_PANEL, uv_rect=(ua, 0, ub, h))
        for k in range(1, n):
            u = a + (b - a) * k / n
            p = Vector(O) + Vector(U) * u
            mb.bx(p.x - 0.04, p.x + 0.04, p.y - 0.04, p.y + 0.04, z0, z1, M_WOOD_DK)


def wall_lantern(mb, base, out, s=1.0):
    B, O, Z = Vector(base), Vector(out).normalized(), Vector((0, 0, 1))
    P = lambda a, z: B + O * a * s + Z * z * s
    mb.sweep(spline([P(0, 0), P(0.2, 0.13), P(0.45, 0.15), P(0.62, 0.06), P(0.64, -0.03)], 3), 0.018 * s, 5, M_IRON)
    mb.sweep(spline([P(0, -0.42), P(0.1, -0.3), P(0.26, -0.05), P(0.4, 0.13)], 3), 0.014 * s, 5, M_IRON)
    mb.bar(P(0.01, -0.5), P(0.01, 0.12), 0.1 * s, 0.02 * s, M_IRON, side=O.cross(Z))
    prof = [(0.0, -0.62), (0.04, -0.58), (0.11, -0.54), (0.15, -0.47), (0.12, -0.47), (0.12, -0.17),
            (0.17, -0.17), (0.16, -0.14), (0.03, -0.03), (0.0, 0.0)]
    ms = [M_IRON] * 4 + [M_GLASS] + [M_IRON] * 4
    c = P(0.64, -0.03)
    mb.lathe([(r * s, z * s) for r, z in prof], 6, ms, False, mtx=Matrix.Translation(c))


def potted_plant(mb, x, y, s=1.0, tall=False):
    T = Matrix.Translation((x, y, 0))
    prof = [(0, 0), (0.15, 0), (0.19, 0.05), (0.23, 0.38), (0.26, 0.4), (0.26, 0.45), (0.22, 0.45), (0.21, 0.42),
            (0, 0.42)]
    mb.lathe([(r * s, z * s) for r, z in prof], 10, [M_TERRA] * 7 + [M_SOIL], False, mtx=T)
    ztop = 0.42 * s
    nb = 9
    for k in range(nb):
        a = TAU * k / nb + random.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        L = (1.1 if tall else 0.75) * s * random.uniform(0.8, 1.15)
        rr = random.uniform(0.25, 0.45) * L
        base = Vector((x, y, ztop))
        mid = base + d * rr * 0.5 + Vector((0, 0, L * 0.6))
        tip = base + d * rr * 1.5 + Vector((0, 0, L * 0.85))
        w = 0.05 * s
        mb.face([base - side * w, base + side * w, mid + side * w * 1.4, mid - side * w * 1.4], M_PALM)
        mb.face([mid - side * w * 1.4, mid + side * w * 1.4, tip], M_PALM)


def build_courtyard():
    mb = MB()
    ys = [Y_ENT + k * (PODIUM_Y - Y_ENT) / 6 for k in range(7)]
    for ya, yb in zip(ys, ys[1:]):
        for xa, xb in ((-CW, 0), (0, CW)):
            mb.face([(xa, ya, 0), (xb, ya, 0), (xb, yb, 0), (xa, yb, 0)], M_PAVE, out=(0, 0, 1))
    # --- bed A (nearest the street): low stone edging, dense shrubs
    x0, x1, y0, y1 = -3.1, 3.1, -12.6, -6.4
    for a in ((x0 - 0.15, x0, y0, y1), (x1, x1 + 0.15, y0, y1), (x0 - 0.15, x1 + 0.15, y0 - 0.15, y0),
              (x0 - 0.15, x1 + 0.15, y1, y1 + 0.15)):
        mb.bx(a[0], a[1], a[2], a[3], 0, 0.32, M_EDGE)
    mb.bx(x0, x1, y0, y1, 0, 0.26, M_SOIL)
    mb.rbox((0, (y0 + y1) / 2, 0.35), (x1 - x0 - 0.2, y1 - y0 - 0.2, 0.5), 0.18, M_FOLIAGE, segs=2)
    for k in range(70):
        r = random.uniform(0.22, 0.4)
        shrub(mb, (random.uniform(x0 + 0.3, x1 - 0.3), random.uniform(y0 + 0.3, y1 - 0.3),
                   0.55 + random.uniform(0.0, 0.25)), r, 0.75)
    # --- bed B: dark-wood lattice planter with a trimmed hedge
    x0, x1, y0, y1 = -2.85, 2.85, -4.6, 0.6
    mb.bx(x0 - 0.1, x1 + 0.1, y0 - 0.1, y1 + 0.1, 0, 0.12, M_EDGE)
    lattice_box(mb, x0, x1, y0, y1, 0.12, 0.72)
    mb.rbox((0, (y0 + y1) / 2, 0.5), (x1 - x0 - 0.12, y1 - y0 - 0.12, 0.7), 0.15, M_FOLIAGE, segs=2)
    for k in range(16):
        r = random.uniform(0.3, 0.45)
        shrub(mb, (random.uniform(x0 + 0.4, x1 - 0.4), random.uniform(y0 + 0.4, y1 - 0.4), 0.85), r, 0.5)
    # --- bed C: raised (stone plinth + lattice), nearest the stairs
    x0, x1, y0, y1 = -2.05, 2.05, 4.2, 8.3
    mb.bx(x0 - 0.12, x1 + 0.12, y0 - 0.12, y1 + 0.12, 0, 0.4, M_STONE)
    lattice_box(mb, x0, x1, y0, y1, 0.4, 1.02)
    mb.rbox((0, (y0 + y1) / 2, 0.82), (x1 - x0 - 0.1, y1 - y0 - 0.1, 0.7), 0.15, M_FOLIAGE, segs=2)
    for k in range(12):
        r = random.uniform(0.28, 0.42)
        shrub(mb, (random.uniform(x0 + 0.35, x1 - 0.35), random.uniform(y0 + 0.35, y1 - 0.35), 1.15), r, 0.5)
    # --- lattice cubes and potted plants along the walls
    for x, y in ((-5.3, 6.0), (5.25, -1.5), (5.25, 9.0)):
        lattice_box(mb, x - 0.36, x + 0.36, y - 0.36, y + 0.36, 0.0, 0.95)
        mb.bx(x - 0.34, x + 0.34, y - 0.34, y + 0.34, 0.85, 0.9, M_SOIL)
    for x, y, s, tall in ((-5.4, -13.5, 0.9, True), (-5.4, -4.0, 0.85, False), (-5.45, 0.9, 0.85, True), (-5.4, 8.3, 0.85, True),
                          (5.4, -10.5, 0.85, True), (5.4, 4.0, 0.9, True), (-3.2, 16.9, 0.8, False),
                          (3.2, 16.9, 0.8, False), (-5.4, 9.0, 0.9, False)):
        potted_plant(mb, x, y, s, tall)
    # --- wall lanterns on curved iron brackets
    for y in (-12.0, -6.0, 0.6, 5.8, 8.3):
        wall_lantern(mb, (-CW, y, 3.5), (1, 0, 0))
    for y in (-8.2, -3.0, 2.2, 7.5, 13.2):
        wall_lantern(mb, (CW, y, 3.6), (-1, 0, 0))
    for x in (-4.25, 4.25):
        wall_lantern(mb, (x, PODIUM_Y, 4.1), (0, -1, 0), 0.9)
    return mb.finish("HangingChurch_Courtyard")


# =================================================================== 5. side buildings
def proj_window(mb, face_x, y, z0, z1, w=1.2, d=0.45):
    """projecting mashrabiya window box on a wall facing -X"""
    x = face_x
    mb.bx(x - d, x, y - w / 2, y + w / 2, z0, z1, M_WOOD_DK)
    mb.plane((x - d - 0.01, y, 0), (0, -1, 0), (0, 0, 1), [(-w / 2 + 0.07, z0 + 0.1), (w / 2 - 0.07, z0 + 0.1),
                                                          (w / 2 - 0.07, z1 - 0.1), (-w / 2 + 0.07, z1 - 0.1)],
             M_LAT_OPQ, uv_scale=0.9)
    mb.bx(x - d - 0.1, x, y - w / 2 - 0.1, y + w / 2 + 0.1, z1, z1 + 0.12, M_WOOD_DK)
    mb.bx(x - d + 0.08, x, y - w / 2 + 0.05, y + w / 2 - 0.05, z0 - 0.18, z0, M_WOOD_DK)


def palm(mb, x, y, h):
    pts = [Vector((x + 0.25 * math.sin(t * 1.2) * t, y, h * t)) for t in [k / 8 for k in range(9)]]
    mb.sweep(pts, [0.24 - 0.09 * k / 8 for k in range(9)], 8, M_TRUNK)
    top = pts[-1]
    for k in range(13):
        a = TAU * k / 13 + random.uniform(-0.15, 0.15)
        d = Vector((math.cos(a), math.sin(a), 0))
        side = Vector((-d.y, d.x, 0))
        L = random.uniform(2.6, 3.3)
        lift = random.uniform(0.2, 0.9)
        spine = [top + d * L * t + Vector((0, 0, lift * math.sin(t * math.pi * 0.8) * 1.2 - 1.6 * t * t))
                 for t in (0, 0.25, 0.5, 0.75, 1.0)]
        wid = [0.05, 0.32, 0.36, 0.25, 0.02]
        for i in range(4):
            a0, a1 = spine[i], spine[i + 1]
            mb.face([a0 - side * wid[i], a1 - side * wid[i + 1], a1 + side * wid[i + 1], a0 + side * wid[i]], M_PALM)


def build_side_buildings():
    mb = MB()
    V = (0, 0, 1)
    # ---- left courtyard wall (faces +X) with the mosaic niche and icon niches
    mb.bx(-6.7, -CW, Y_ENT, 13.0, 0, 6.0, M_STONE)
    mb.bx(-6.8, -5.88, Y_ENT, 13.0, 6.0, 6.22, M_STONE)
    mb.bx(-CW - 0.01, -CW + 0.04, Y_ENT, 13.0, 0, 0.32, M_SKIRT)
    Ul = (0, 1, 0)
    yc = 3.2
    mb.plane((-CW + 0.012, yc, 0), Ul, V, arch_pts(3.6, 2.5, 0, 1.0), M_MOSAIC, uv_rect=(-1.8, 1.0, 1.8, 5.3))
    mb.sweep(to3d((-CW + 0.03, yc, 0), Ul, V, arch_path(3.82, 2.5, 0, 1.0, 16)), 0.14, 6, M_STONE)
    mb.bx(-CW, -CW + 0.22, yc - 2.05, yc + 2.05, 0.82, 1.0, M_STONE)
    for yi in (7.0, 9.6):
        mb.plane((-CW + 0.012, yi, 0), Ul, V, arch_pts(1.1, 1.25, 0, 1.55), M_STONE_D, uv_scale=2.4)
        mb.plane((-CW + 0.02, yi, 0), Ul, V, [(-0.36, 1.7), (0.36, 1.7), (0.36, 2.78), (-0.36, 2.78)], M_ICON,
                 uv_rect=(-0.36, 1.7, 0.36, 2.78))
        mb.sweep(to3d((-CW + 0.03, yi, 0), Ul, V, arch_path(1.22, 1.25, 0, 1.55)), 0.07, 6, M_STONE)
        mb.bx(-CW, -CW + 0.14, yi - 0.65, yi + 0.65, 1.45, 1.55, M_STONE)
    for yi in (-3.0, -9.0):   # blind arches nearer the street
        mb.plane((-CW + 0.012, yi, 0), Ul, V, arch_pts(1.6, 2.0, 0, 0.9), M_STONE_D, uv_scale=2.4)
        mb.sweep(to3d((-CW + 0.03, yi, 0), Ul, V, arch_path(1.72, 2.0, 0, 0.9)), 0.07, 6, M_STONE)
    palm(mb, -9.4, 1.5, 10.5)
    # ---- right side: lower two-storey front part with stone pilasters + lattice panels (faces -X)
    Ur = (0, -1, 0)
    mb.bx(CW, 10.0, Y_ENT, 4.0, 0, 7.0, M_STONE)
    mb.bx(CW - 0.15, 10.0, Y_ENT, 4.0, 7.0, 7.3, M_STONE)
    mb.bx(CW - 0.04, CW + 0.01, Y_ENT, 4.0, 0, 0.32, M_SKIRT)
    pil = [Y_ENT + 1.0 + k * 2.6 for k in range(8)]
    for y in pil:
        mb.bx(CW - 0.28, CW, y - 0.32, y + 0.32, 0, 6.7, M_STONE)
        mb.bx(CW - 0.36, CW, y - 0.4, y + 0.4, 6.7, 6.95, M_STONE)
    for ya, yb in zip(pil, pil[1:]):
        yc_ = (ya + yb) / 2
        mb.plane((CW - 0.01, yc_, 0), Ur, V, [(-0.75, 0.75), (0.75, 0.75), (0.75, 3.5), (-0.75, 3.5)], M_LAT_OPQ,
                 uv_scale=0.9)
        mb.bx(CW - 0.08, CW, yc_ - 0.85, yc_ + 0.85, 0.62, 0.75, M_STONE)
        mb.plane((CW - 0.01, yc_, 0), Ur, V, [(-0.55, 4.4), (0.55, 4.4), (0.55, 5.9), (-0.55, 5.9)], M_LAT_OPQ,
                 uv_scale=0.9)
    # roof terrace railing on the lower part
    mb.bx(CW + 0.05, CW + 0.15, Y_ENT, 4.0, 7.3, 8.15, M_WOOD_DK)
    # ---- right tall block with projecting mashrabiya windows
    mb.bx(CW, 14.0, 4.0, PODIUM_Y, 0, 15.0, M_PLASTER)
    mb.bx(CW - 0.04, CW + 0.01, 4.0, PODIUM_Y, 0, 0.32, M_SKIRT)
    mb.plane((CW - 0.01, 6.4, 0), Ur, V, [(-0.55, 0), (0.55, 0), (0.55, 2.4), (-0.55, 2.4)], M_DOOR,
             uv_rect=(-0.55, 0, 0.55, 2.4))
    mb.bx(CW - 0.12, CW, 6.4 - 0.75, 6.4 + 0.75, 2.4, 2.6, M_STONE)
    for y in (9.6, 12.6, 15.6):
        mb.plane((CW - 0.01, y, 0), Ur, V, [(-0.6, 0.8), (0.6, 0.8), (0.6, 3.2), (-0.6, 3.2)], M_LAT_OPQ,
                 uv_scale=0.9)
    for y, z0, z1 in ((7.2, 8.4, 10.6), (10.6, 8.4, 10.6), (14.2, 8.4, 10.6), (8.9, 11.6, 13.6), (12.9, 11.6, 13.6),
                      (9.0, 4.2, 6.2), (14.4, 4.2, 6.2)):
        proj_window(mb, CW, y, z0, z1)
    for x in (11.2, 13.0):   # windows on the street-facing end above the lower part
        mb.plane((x, 3.99, 0), (1, 0, 0), V, [(-0.55, 9.0), (0.55, 9.0), (0.55, 11.0), (-0.55, 11.0)], M_LAT_OPQ,
                 uv_scale=0.9)
    mb.plane((8.0, 3.99, 0), (1, 0, 0), V, [(-0.6, 8.2), (0.6, 8.2), (0.6, 10.6), (-0.6, 10.6)], M_LAT_OPQ,
             uv_scale=0.9)
    # wooden mashrabiya top gallery (set back) + carved cornice with fringe, parapet urn
    gx0, gy0 = 7.0, 4.6
    mb.bx(gx0, 13.8, gy0, PODIUM_Y - 0.2, 15.0, 17.6, M_WOOD_DK)
    for (O, U, a, b) in (((gx0 - 0.01, 0, 0), Ur, -(PODIUM_Y - 0.2), -gy0), ((0, gy0 - 0.01, 0), (1, 0, 0), gx0, 13.8)):
        n = max(1, round((b - a) / 1.2))
        for k in range(n):
            ua, ub = a + (b - a) * k / n + 0.06, a + (b - a) * (k + 1) / n - 0.06
            mb.plane(O, U, V, [(ua, 15.25), (ub, 15.25), (ub, 17.3), (ua, 17.3)], M_LAT_OPQ, uv_scale=0.9)
    for k in range(int((PODIUM_Y - 0.2 - gy0) / 1.2) + 2):
        y = min(gy0 + k * (PODIUM_Y - 0.2 - gy0) / round((PODIUM_Y - 0.2 - gy0) / 1.2), PODIUM_Y - 0.2)
        mb.bx(gx0 - 0.08, gx0 + 0.02, y - 0.06, y + 0.06, 15.0, 17.6, M_WOOD_DK)
    mb.bx(gx0 - 0.45, 14.2, gy0 - 0.45, PODIUM_Y, 17.6, 17.95, M_WOOD_DK)
    mb.bx(gx0 - 0.3, 14.1, gy0 - 0.3, PODIUM_Y, 17.95, 18.1, M_WOOD_DK)
    mb.plane((gx0 - 0.46, 0, 0), Ur, V, [(-PODIUM_Y, 17.2), (-(gy0 - 0.45), 17.2), (-(gy0 - 0.45), 17.6),
                                         (-PODIUM_Y, 17.6)], M_FRINGE, uv_scale=(0.8, 0.4), uv_off=(0, 17.2))
    mb.plane((0, gy0 - 0.46, 0), (1, 0, 0), V, [(gx0 - 0.45, 17.2), (14.2, 17.2), (14.2, 17.6), (gx0 - 0.45, 17.6)],
             M_FRINGE, uv_scale=(0.8, 0.4), uv_off=(0, 17.2))
    mb.bx(CW - 0.05, 14.0, 4.0 - 0.05, PODIUM_Y, 15.0, 15.25, M_STONE)
    flat_rail_y = []
    for (xa, xb, y) in ((CW + 0.1, 13.9, 4.1),):
        flat_railing(mb, xa, xb, y, 15.25, 0.85, 6)
    for k in range(5):
        y0, y1 = 4.15 + k * (PODIUM_Y - 4.2) / 5, 4.15 + (k + 1) * (PODIUM_Y - 4.2) / 5
        mb.plane((CW + 0.1, 0, 0), Ur, V, [(-y1, 15.33), (-y0, 15.33), (-y0, 16.1), (-y1, 16.1)], M_PANEL,
                 uv_rect=(-y1, 15.33, -y0, 16.1))
        mb.bx(CW + 0.05, CW + 0.15, y0 - 0.05, y0 + 0.05, 15.25, 16.2, M_WOOD_DK)
    mb.bx(CW + 0.04, CW + 0.16, 4.1, PODIUM_Y, 16.1, 16.2, M_WOOD_DK)
    mb.lathe([(0, 0), (0.18, 0), (0.18, 0.08), (0.1, 0.14), (0.22, 0.3), (0.26, 0.45), (0.2, 0.6), (0.1, 0.66),
              (0.14, 0.72), (0.0, 0.76)], 12, M_PLASTER, True, mtx=Matrix.Translation((CW + 0.35, 4.35, 15.25)))
    return mb.finish("HangingChurch_SideBuildings")


# =================================================================== build all
print("GEOMETRY ...")
facade = build_facade()
portico = build_portico()
stairs, collider = build_stairs()
court = build_courtyard()
sides = build_side_buildings()
OBJS = [facade, portico, stairs, collider, court, sides]

stats = {}
total = 0
for ob in OBJS:
    me = ob.data
    me.calc_loop_triangles()
    stats[ob.name] = {"faces": len(me.polygons), "tris": len(me.loop_triangles), "materials": len(me.materials)}
    if ob is not collider:
        total += len(me.polygons)
stats["TOTAL_faces_visible"] = total
print("STATS_JSON", json.dumps(stats))
if total > 120000:
    print("BUDGET_EXCEEDED", total)

# =================================================================== scene: sky, sun, camera (photo viewpoint)
world = bpy.data.worlds.new("CairoMorning")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
bg.inputs["Color"].default_value = (0.24, 0.45, 0.88, 1)
bg.inputs["Strength"].default_value = 0.9
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 4.2
sun.data.color = (1.0, 0.93, 0.82)
sun.data.angle = math.radians(2)
sun.rotation_euler = (math.radians(38), 0, math.radians(-58))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("PhotoCam_hanging_church_01", bpy.data.cameras.new("PhotoCam"))
scene.collection.objects.link(cam)
cam.location = (0.35, -15.8, 1.62)
cam.rotation_euler = (math.radians(90), 0, 0)
cam.data.lens = 36.0
cam.data.sensor_fit = "AUTO"
cam.data.shift_y = 0.19
cam.data.clip_end = 400
scene.camera = cam

os.makedirs(BLEND_DIR, exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
fsync(OUT_BLEND)
OUTPUTS.append(OUT_BLEND)
print("SAVED_BLEND", OUT_BLEND)

bpy.ops.object.select_all(action="DESELECT")
for ob in OBJS:
    ob.select_set(True)
bpy.context.view_layer.objects.active = facade
bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB", use_selection=True, export_apply=True,
                          export_lights=False, export_cameras=False)
fsync(OUT_GLB)
OUTPUTS.append(OUT_GLB)
print("EXPORTED_GLB", OUT_GLB)

if not NORENDER:
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.transparent_max_bounces = 24
    scene.cycles.max_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = 900, 1200
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = PREVIEW
    try:
        bpy.ops.render.render(write_still=True)
        fsync(PREVIEW)
        OUTPUTS.append(PREVIEW)
        print("PREVIEW", PREVIEW)
    except Exception as e:
        print("PREVIEW_FAILED", e)

# =================================================================== verify outputs
MAGIC = {".glb": [b"glTF"], ".png": [b"\x89PNG"], ".blend": [b"BLENDER", b"\x28\xb5\x2f\xfd"]}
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
            info["images"] = len(gj.get("images", []))
            info["mask_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "MASK")
            info["blend_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "BLEND")
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
