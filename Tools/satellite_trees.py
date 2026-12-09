"""Find the trees in the satellite reference images and write their real positions for the scene builder.

Reads Reference/Satellite/<district>.png + .json (Esri World Imagery, fetched by fetch_satellite_reference.py, reference
only - the images are never shipped) and writes ONLY derived tree positions (lat, lon, canopy radius) to
Assets/_Project/Art/Environment/Trees/sat_trees.json. Each canopy is one tree; big green areas (gardens, parks) are filled
with trees about 6 m apart. A check image per district goes to Reference/Satellite/compare/trees_<district>.jpg.

Run:  python Tools/satellite_trees.py
"""
import json, math, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SAT = os.path.join(ROOT, "Reference", "Satellite")
OUT = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Environment", "Trees")
CHECK = os.path.join(SAT, "compare")
DISTRICTS = ["TalaatHarb", "Tahrir", "AlHussein", "AlAzharStreet"]


def vegetation(rgb):
    r, g, b = [rgb[..., i].astype(np.float32) for i in range(3)]
    mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    exg = (2 * g - r - b) / np.maximum(r + g + b, 1.0)            # excess green, normalised
    # tree canopy: clearly green and saturated, not as dark as the deep street shadows (which are only faintly green)
    mask = (g >= r) & (g > b) & (exg > 0.08) & (sat > 0.25) & (mx > 46) & (mx < 200)
    mask = ndimage.binary_opening(mask, iterations=1)
    mask = ndimage.binary_closing(mask, iterations=2)
    return mask


def trees_in(name):
    meta = json.load(open(os.path.join(SAT, name + ".json")))
    img = Image.open(os.path.join(SAT, name + ".png")).convert("RGB")
    rgb = np.asarray(img)
    H, W = rgb.shape[:2]
    mpp = meta["m_per_px"]
    mask = vegetation(rgb)
    mask[:24, :] = False                     # the caption
    mask[H - 70:, :260] = False              # the scale bar
    labels, n = ndimage.label(mask)
    out = []
    min_px = int(2.0 / (mpp * mpp))          # canopies smaller than ~2 m2 are noise
    spacing = int(6.0 / mpp)
    for i, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None:
            continue
        blob = labels[sl] == i
        area = int(blob.sum())
        if area < min_px:
            continue
        ys, xs = np.nonzero(blob)
        if area * mpp * mpp < 110:           # one tree
            cy, cx = ys.mean() + sl[0].start, xs.mean() + sl[1].start
            out.append((cx, cy, math.sqrt(area / math.pi) * mpp))
        else:                                # a garden: trees on a 6 m grid inside it
            for gy in range(sl[0].start + spacing // 2, sl[0].stop, spacing):
                for gx in range(sl[1].start + spacing // 2, sl[1].stop, spacing):
                    if labels[gy, gx] == i:
                        out.append((gx, gy, 3.2))
    lat0, lon0 = meta["lat"], meta["lon"]
    trees = []
    for (px, py, r) in out:
        dx, dy = (px - W / 2) * mpp, (H / 2 - py) * mpp
        trees.append({"lat": round(lat0 + dy / 110860.0, 7), "lon": round(lon0 + dx / (111320.0 * math.cos(math.radians(lat0))), 7),
                      "r": round(min(r, 6.0), 2)})
    # check image
    chk = img.copy()
    d = ImageDraw.Draw(chk)
    for (px, py, r) in out:
        rr = max(3, r / mpp)
        d.ellipse([px - rr, py - rr, px + rr, py + rr], outline=(255, 40, 40), width=2)
    os.makedirs(CHECK, exist_ok=True)
    chk.resize((W // 2, H // 2)).save(os.path.join(CHECK, f"trees_{name}.jpg"), quality=85)
    print(f"{name}: {len(trees)} trees ({n} green patches)")
    return trees


def main():
    all_trees = []
    for n in DISTRICTS:
        if os.path.exists(os.path.join(SAT, n + ".png")):
            all_trees += trees_in(n)
    # the district images overlap: keep one tree per 3 m
    kept = []
    grid = {}
    for t in all_trees:
        k = (round(t["lat"] * 110860 / 3), round(t["lon"] * 96330 / 3))
        if any((k[0] + a, k[1] + b) in grid for a in (-1, 0, 1) for b in (-1, 0, 1)):
            continue
        grid[k] = True
        kept.append(t)
    os.makedirs(OUT, exist_ok=True)
    json.dump({"source": "tree positions derived from Esri World Imagery (reference only; no imagery shipped)", "trees": kept},
              open(os.path.join(OUT, "sat_trees.json"), "w"), indent=0)
    print(f"total {len(kept)} trees -> {os.path.join(OUT, 'sat_trees.json')}")


if __name__ == "__main__":
    main()
