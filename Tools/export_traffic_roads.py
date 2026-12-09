"""Export drivable OSM roads around the hero squares for Unity's traffic (JsonUtility can't read nested arrays,
so each road is written as flat xs / ys lists).
Usage: python -I export_traffic_roads.py <layout.json> <out.json>"""
import json, math, os, sys

DRIVE = {"primary", "secondary", "tertiary", "residential", "unclassified", "primary_link", "secondary_link", "tertiary_link"}
# (name, x, y, radius) in layout metres: Talaat Harb Square and Al-Hussein Square
CENTRES = [("TalaatHarb", -1290.0, -34.0, 320.0), ("AlHussein", 1021.7, -22.0, 320.0)]

src, dst = sys.argv[1], sys.argv[2]
data = json.load(open(src, encoding="utf-8"))
out = []
DRIVE |= {"motorway", "motorway_link", "trunk", "trunk_link"}
for r in data["roads"]:
    if r["type"] not in DRIVE or r.get("tunnel"):
        continue
    if r.get("bridge"):
        # flyovers (Al-Azhar Bridge, 6th of October Bridge...): the whole bridge, wherever it is on the map
        L = sum(math.dist(a, b) for a, b in zip(r["pts"], r["pts"][1:]))
        if L >= 60:
            out.append({"zone": "Bridge", "name": r.get("name", ""), "type": r["type"], "w": r["w"], "length": round(L, 1),
                        "xs": [round(p[0], 2) for p in r["pts"]], "ys": [round(p[1], 2) for p in r["pts"]]})
        continue
    for zone, cx, cy, rad in CENTRES:
        # longest run of consecutive points inside the circle
        runs, cur = [], []
        for x, y in r["pts"]:
            if math.hypot(x - cx, y - cy) <= rad:
                cur.append((x, y))
            else:
                if len(cur) > 1: runs.append(cur)
                cur = []
        if len(cur) > 1: runs.append(cur)
        for run in runs:
            L = sum(math.dist(a, b) for a, b in zip(run, run[1:]))
            if L < 50:
                continue
            out.append({"zone": zone, "name": r.get("name", ""), "type": r["type"], "w": r["w"], "length": round(L, 1),
                        "xs": [round(p[0], 2) for p in run], "ys": [round(p[1], 2) for p in run]})
with open(dst, "w", encoding="utf-8") as fh:
    json.dump({"roads": out}, fh)
    fh.flush(); os.fsync(fh.fileno())
print("traffic roads:", {z: sum(1 for o in out if o["zone"] == z) for z in ("TalaatHarb", "AlHussein", "Bridge")})
