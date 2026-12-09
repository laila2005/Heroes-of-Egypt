"""Turn the Downtown block models' New-York brick facades into Cairo plastered facades.

The DowntownBlock_XX.glb buildings (a downloaded city pack) carry facade atlases ("building_XX": windows set in red /
brown brick) and plain brick side walls ("brick_modern_XX", "BrickSmall*"). Downtown Cairo's Belle-Epoque streets are
rendered and painted: cream, ochre, sand, pale yellow, dusty pink, light grey, weathered and streaked.

For every facade atlas this script:
  1. finds the wall colour (the biggest colour cluster) and marks wall pixels; thin lines (brick joints) are folded into
     the wall by a morphological opening of the "not wall" mask, so windows and their frames stay and the brick goes;
  2. repaints the wall as plaster in a Cairo palette colour with low-frequency stains, a little fine grain and darker
     grime towards the bottom of each floor band;
and writes plain plaster tiles for the side walls.

Outputs (PNG) to HeroesOfEgypt/Assets/_Project/Art/Buildings/DowntownBlocks/Cairo/ and cairo_facades.json mapping each
source material name to its new texture. RamadanSceneBuilder swaps the materials when it places the hero buildings.

Run:  python -I Tools/cairo_plaster_facades.py   (system Python with numpy + Pillow)
"""
import json, os, struct, sys, glob, io
import numpy as np
from PIL import Image, ImageFilter

ROOT = sys.argv[1] if len(sys.argv) > 1 else r"G:\GTA Egypt"
SRC = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Buildings", "DowntownBlocks")
OUT = os.path.join(SRC, "Cairo")
os.makedirs(OUT, exist_ok=True)
RNG = np.random.default_rng(1919)

PALETTE = {                       # sRGB 0..255, Downtown Cairo plaster colours
    "cream": (226, 211, 178), "ochre": (214, 176, 118), "sand": (205, 184, 148), "paleyellow": (228, 206, 146),
    "dustypink": (212, 172, 150), "lightgrey": (196, 190, 178), "warmwhite": (232, 224, 205),
}
ORDER = ["cream", "ochre", "sand", "paleyellow", "dustypink", "lightgrey", "warmwhite"]


def glb_images(path):
    b = open(path, "rb").read()
    jl = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + jl])
    bo = 20 + jl
    bl = struct.unpack("<I", b[bo:bo + 4])[0]
    binary = b[bo + 8:bo + 8 + bl]
    imgs = {}
    for im in j.get("images", []):
        bv = j["bufferViews"][im["bufferView"]]
        o = bv.get("byteOffset", 0)
        imgs[im.get("name", "")] = Image.open(io.BytesIO(binary[o:o + bv["byteLength"]])).convert("RGB")
    return imgs


def smooth_noise(h, w, cells, rng):
    g = rng.random((cells + 1, cells + 1)).astype(np.float32)
    img = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return np.asarray(img, np.float32) / 255.0


def fbm(h, w, rng, octaves=((3, .5), (7, .25), (17, .15), (41, .1))):
    n = np.zeros((h, w), np.float32)
    for c, a in octaves:
        n += a * smooth_noise(h, w, c, rng)
    return n


def kmeans(x, k, iters=12, rng=RNG):
    c = x[rng.choice(len(x), k, replace=False)]
    for _ in range(iters):
        d = ((x[:, None, :] - c[None, :, :]) ** 2).sum(-1)
        lab = d.argmin(1)
        for i in range(k):
            if (lab == i).any():
                c[i] = x[lab == i].mean(0)
    return c, lab


def plaster(h, w, colour, rng, floors=None):
    base = np.array(colour, np.float32) / 255.0
    stain = fbm(h, w, rng)                                    # 0..1 big blotches
    grain = rng.random((h, w)).astype(np.float32)
    grain = np.asarray(Image.fromarray((grain * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), np.float32) / 255.0
    shade = 0.86 + 0.18 * stain + 0.05 * (grain - 0.5)
    img = base[None, None, :] * shade[..., None]
    # rain streaks / grime under each floor band (darker towards the bottom of the band)
    if floors:
        y = np.arange(h, dtype=np.float32)[:, None] / h
        band = (y * floors) % 1.0
        streak = smooth_noise(h, w, max(8, w // 24), rng)          # vertical-ish variation
        img *= (1.0 - 0.10 * band ** 3 * (0.5 + streak))[..., None]
    # dust: warm grey veil low on the wall
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    img = img * (1 - 0.08 * y ** 4) + np.array([0.62, 0.56, 0.47], np.float32) * 0.08 * y ** 4
    return np.clip(img, 0, 1)


def otsu(values, bins=96):
    hist, edges = np.histogram(values, bins=bins)
    hist = hist.astype(np.float64); centres = (edges[:-1] + edges[1:]) / 2
    best, thr = -1.0, centres[len(centres) // 2]
    for i in range(1, bins):
        w0, w1 = hist[:i].sum(), hist[i:].sum()
        if w0 == 0 or w1 == 0: continue
        m0 = (hist[:i] * centres[:i]).sum() / w0; m1 = (hist[i:] * centres[i:]).sum() / w1
        v = w0 * w1 * (m0 - m1) ** 2
        if v > best: best, thr = v, centres[i]
    return thr


def repaint_facade(img, colour, rng):
    a = np.asarray(img, np.float32) / 255.0
    h, w, _ = a.shape
    # classify on a blurred copy: the brick pattern averages out, windows (much bigger) stay distinct
    r = max(2.0, w / 90.0)
    ab = np.asarray(img.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255.0
    small = np.asarray(Image.fromarray((ab * 255).astype(np.uint8)).resize((max(32, w // 4), max(32, h // 4))), np.float32).reshape(-1, 3) / 255.0
    cents, lab = kmeans(small, 3, rng=rng)
    wall = cents[np.bincount(lab, minlength=3).argmax()]
    d = np.sqrt(((ab - wall) ** 2).sum(-1))
    thr = otsu(d.ravel())
    nonwall = (d > thr)
    nw = Image.fromarray((nonwall * 255).astype(np.uint8))
    k = max(3, (w // 160) * 2 + 1)
    nw = nw.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))          # drop specks
    # windows are rectangles: keep each detected opening's whole bounding box from the original (frames, sills,
    # shutters stay intact); repaint only the wall between them
    from scipy import ndimage
    m = np.asarray(nw) > 127
    lab, n = ndimage.label(m)
    rect = np.zeros((h, w), np.float32)
    pad = max(1, w // 400)
    for i, sl in enumerate(ndimage.find_objects(lab)):
        if sl is None: continue
        ys, xs = sl
        area = (ys.stop - ys.start) * (xs.stop - xs.start)
        if area < (w * h) * 0.0004: continue                                    # a speck
        if area > (w * h) * 0.22:                                               # a whole band (shop row...): keep its own shape
            rect[lab == i + 1] = 1.0; continue
        rect[max(0, ys.start - pad):ys.stop + pad, max(0, xs.start - pad):xs.stop + pad] = 1.0
    keep = np.asarray(Image.fromarray((rect * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), np.float32)[..., None] / 255.0
    floors = max(1, round(h / w * 4))
    p = plaster(h, w, colour, rng, floors)
    win = a * np.array([0.92, 0.95, 0.97], np.float32)
    out = p * (1 - keep) + win * keep
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))


def main():
    mapping = {}
    done = set()
    i = 0
    for glb in sorted(glob.glob(os.path.join(SRC, "DowntownBlock_*.glb"))):
        for name, img in glb_images(glb).items():
            mat = name.replace("_baseColor", "")
            if mat in done or "specular" in name or name.startswith(("Shops", "Roof", "Concrete")):
                continue
            done.add(mat)
            colour_key = ORDER[i % len(ORDER)]; i += 1
            rng = np.random.default_rng(abs(hash(mat)) % (2 ** 32))
            if mat.lower().startswith("building"):
                out = repaint_facade(img, PALETTE[colour_key], rng)
            else:                                                     # plain brick side walls -> plaster
                w, h = img.size
                out = Image.fromarray((plaster(h, w, PALETTE[colour_key], rng, floors=None) * 255).astype(np.uint8))
            fn = f"{mat}_cairo.png"
            out.save(os.path.join(OUT, fn))
            mapping[mat] = {"texture": fn, "colour": colour_key}
            print(f"{mat:28s} -> {fn} ({colour_key})")
    json.dump({"description": "Downtown block materials repainted as Cairo plaster (Tools/cairo_plaster_facades.py)",
               "materials": mapping}, open(os.path.join(OUT, "cairo_facades.json"), "w"), indent=1)
    # contact sheet for review
    fs = sorted(glob.glob(os.path.join(OUT, "building*_cairo.png")))
    W = 300
    sheet = Image.new("RGB", (W * 5, W * ((len(fs) + 4) // 5)), (255, 255, 255))
    for k, f in enumerate(fs):
        im = Image.open(f); im.thumbnail((W - 6, W - 6)); sheet.paste(im, ((k % 5) * W + 3, (k // 5) * W + 3))
    sheet.save(os.path.join(ROOT, "Blender", "preview_cairo_facades.png"))


if __name__ == "__main__":
    main()
