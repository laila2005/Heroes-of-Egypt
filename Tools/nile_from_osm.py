"""The real Nile around Cairo from OpenStreetMap (riverbank multipolygon, islands are holes) -> rows of water
intervals in game metres, for the Unity builder.
python -I nile_from_osm.py <nile_water.json (Overpass, out geom)> <out nile_rows.json>
Scanline fill with the even-odd rule, so Gezira / Zamalek and Roda islands stay land."""
import json, math, sys

ORIGIN_LAT, ORIGIN_LON = 30.0480, 31.2520
M_LAT = 110540.0
M_LON = 111320.0 * math.cos(math.radians(ORIGIN_LAT))
ROW = 8.0
XMIN, XMAX, ZMIN, ZMAX = -6500.0, 1500.0, -6000.0, 6000.0

src, dst = sys.argv[1], sys.argv[2]
data = json.load(open(src, encoding="utf-8"))
ways = []
for e in data["elements"]:
    if e["type"] == "relation":
        for m in e.get("members", []):
            if m.get("type") == "way" and m.get("geometry"):
                ways.append([((g["lon"] - ORIGIN_LON) * M_LON, (g["lat"] - ORIGIN_LAT) * M_LAT) for g in m["geometry"]])
    elif e["type"] == "way" and e.get("geometry"):
        ways.append([((g["lon"] - ORIGIN_LON) * M_LON, (g["lat"] - ORIGIN_LAT) * M_LAT) for g in e["geometry"]])

# join member ways into closed rings
def close(a, b): return abs(a[0] - b[0]) < 0.5 and abs(a[1] - b[1]) < 0.5
rings, pool = [], [w[:] for w in ways if len(w) > 1]
while pool:
    r = pool.pop()
    changed = True
    while not close(r[0], r[-1]) and changed:
        changed = False
        for i, w in enumerate(pool):
            if close(r[-1], w[0]): r += w[1:]
            elif close(r[-1], w[-1]): r += w[::-1][1:]
            elif close(r[0], w[-1]): r = w[:-1] + r
            elif close(r[0], w[0]): r = w[::-1][:-1] + r
            else: continue
            pool.pop(i); changed = True; break
    rings.append(r)
closed = [r for r in rings if close(r[0], r[-1])]
print("rings", len(rings), "closed", len(closed))

edges = []
for r in closed:
    for a, b in zip(r, r[1:]):
        if a[1] != b[1]:
            edges.append((a, b))
rows = []
z = ZMIN + ROW / 2
while z < ZMAX:
    xs = []
    for a, b in edges:
        (x1, z1), (x2, z2) = a, b
        if (z1 <= z < z2) or (z2 <= z < z1):
            xs.append(x1 + (z - z1) * (x2 - x1) / (z2 - z1))
    xs.sort()
    iv = []
    for i in range(0, len(xs) - 1, 2):
        a, b = max(xs[i], XMIN), min(xs[i + 1], XMAX)
        if b - a > 1.0:
            iv += [round(a, 1), round(b, 1)]
    if iv:
        rows.append({"z": round(z, 1), "x": iv})
    z += ROW
json.dump({"rowHeight": ROW, "rows": rows, "attribution": "Nile outline (c) OpenStreetMap contributors, ODbL"}, open(dst, "w", encoding="utf-8"))
area = sum((r["x"][i + 1] - r["x"][i]) * ROW for r in rows for i in range(0, len(r["x"]), 2))
print("rows", len(rows), "water km2", round(area / 1e6, 2))
