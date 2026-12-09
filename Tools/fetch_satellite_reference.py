"""Fetch satellite reference images of the game's districts (Esri World Imagery, reference only).

The images go to Reference/Satellite (git-ignored, never shipped in the game: the imagery's licence covers viewing,
not redistribution). Each district is stitched from zoom-19 tiles (~0.26 m/pixel in Cairo) into one PNG with a
50 m scale bar, north up, plus a JSON with the bounds so it can be matched to Unity coordinates.

Imagery: Esri, Maxar, Earthstar Geographics and the GIS User Community (World Imagery).

Run:  python Tools/fetch_satellite_reference.py [district ...]
"""
import io, json, math, os, sys, time, urllib.request
from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "Reference", "Satellite")
URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
UA = {"User-Agent": "HeroesOfEgypt-reference/1.0"}

# name: (lat, lon, half-size in metres, zoom)
DISTRICTS = {
    "TalaatHarb": (30.04769, 31.23861, 260, 19),
    "Tahrir": (30.0444, 31.2357, 260, 19),
    "AlHussein": (30.0478, 31.2626, 240, 19),
    "AlAzharStreet": (30.0458, 31.2560, 220, 19),
    "SUTech": (30.2332, 31.7061, 260, 18),
    "IsmailiaRoad_Heliopolis": (30.0900, 31.3480, 320, 18),
}


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def fetch(name, lat, lon, half, z):
    m_per_px = 156543.03392 * math.cos(math.radians(lat)) / (2 ** z) / (256 / 256)
    span_tiles = half / (m_per_px * 256)
    cx, cy = tile_xy(lat, lon, z)
    x0, x1 = int(math.floor(cx - span_tiles)), int(math.floor(cx + span_tiles))
    y0, y1 = int(math.floor(cy - span_tiles)), int(math.floor(cy + span_tiles))
    img = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    got = 0
    for ty in range(y0, y1 + 1):
        for tx in range(x0, x1 + 1):
            req = urllib.request.Request(URL.format(z=z, x=tx, y=ty), headers=UA)
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=20) as r:
                        img.paste(Image.open(io.BytesIO(r.read())).convert("RGB"), ((tx - x0) * 256, (ty - y0) * 256))
                    got += 1
                    break
                except Exception as e:  # noqa: BLE001
                    if attempt == 2:
                        print("  tile failed", tx, ty, e)
                    time.sleep(0.5)
            time.sleep(0.05)
    # crop to the exact square around the centre
    px = (cx - x0) * 256, (cy - y0) * 256
    r = half / m_per_px
    img = img.crop((int(px[0] - r), int(px[1] - r), int(px[0] + r), int(px[1] + r)))
    d = ImageDraw.Draw(img)
    bar = 50 / m_per_px
    W, H = img.size
    d.rectangle((20, H - 40, 20 + bar, H - 30), fill=(255, 255, 255))
    d.text((20, H - 58), "50 m", fill=(255, 255, 255))
    d.text((W - 60, 14), "N ^", fill=(255, 255, 255))
    d.text((20, 14), f"{name}  {lat:.5f}, {lon:.5f}  (Esri World Imagery, reference only)", fill=(255, 255, 0))
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{name}.png")
    img.save(path)
    meta = {"name": name, "lat": lat, "lon": lon, "half_m": half, "zoom": z, "m_per_px": m_per_px, "size_px": img.size,
            "attribution": "Esri, Maxar, Earthstar Geographics, and the GIS User Community"}
    json.dump(meta, open(os.path.join(OUT, f"{name}.json"), "w"), indent=1)
    print(f"{name}: {got} tiles, {img.size[0]}x{img.size[1]} px, {m_per_px:.2f} m/px -> {path}")


if __name__ == "__main__":
    names = sys.argv[1:] or list(DISTRICTS)
    for n in names:
        fetch(n, *DISTRICTS[n])
