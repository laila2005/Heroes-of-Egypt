"""Convert an Overpass OSM JSON export into a simple local-metre layout for Blender.

Usage:  python -I osm_to_layout.py <input.osm.json> <output.layout.json>

Output coordinates are metres east (x) / north (y) of ORIGIN (lat, lon).
Keep ORIGIN in sync with the CesiumGeoreference origin in Unity so the
Blender map lines up with the real globe.
"""
import json, math, os, random, sys

ORIGIN_LAT, ORIGIN_LON = 30.0480, 31.2520          # between Downtown and Al-Azhar Street
DOWNTOWN_MAX_LON = 31.2490                           # west of this = Downtown (taller blocks)
BBOX = (30.0400, 31.2360, 30.0560, 31.2680)
# hero zones: no generated filler here; instead "hero slots" where Unity places real 3D building models
HERO_ZONES = [("TalaatHarb", 30.04769, 31.23861, 90.0), ("AlHussein", 30.0478, 31.2626, 100.0)]   # Talaat Harb: where Talaat Harb St meets Kasr El Nil St
HERO_FRONT, HERO_DEPTH, HERO_STEP = 26.0, 18.0, 28.0
HERO_SLOTS_OUT = r"G:\GTA Egypt\HeroesOfEgypt\Assets\_Project\Maps\IslamicCairo\Greybox\hero_slots.json"          # south, west, north, east: the study area
M_PER_DEG_LAT = 110_540.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(ORIGIN_LAT))

ROAD_WIDTH = {  # full carriageway width in metres
    "motorway": 16, "trunk": 14, "primary": 14, "primary_link": 7, "secondary": 11,
    "secondary_link": 6, "tertiary": 9, "tertiary_link": 6, "residential": 6,
    "unclassified": 6, "living_street": 5, "service": 4, "pedestrian": 6,
    "footway": 2.5, "path": 2, "steps": 2.5,
}
FILL_ON = {"primary", "secondary", "tertiary", "residential", "unclassified", "living_street", "pedestrian"}

random.seed(7)


def to_xy(lat, lon):
    return ((lon - ORIGIN_LON) * M_PER_DEG_LON, (lat - ORIGIN_LAT) * M_PER_DEG_LAT)


def zone_of(x, y):
    for name, lat, lon, radius in HERO_ZONES:
        zx, zy = to_xy(lat, lon)
        if math.hypot(x - zx, y - zy) <= radius:
            return name
    return None


def poly_area(pts):
    a = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        a += x1 * y2 - x2 * y1
    return a / 2.0


def point_in_poly(x, y, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]; xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy)


def parse_height(tags, x):
    def num(v):
        try:
            return float(str(v).split()[0].replace(",", "."))
        except ValueError:
            return None
    h = num(tags.get("height", "")) if "height" in tags else None
    if h:
        return h
    lv = num(tags.get("building:levels", "")) if "building:levels" in tags else None
    if lv:
        return lv * 3.3
    downtown = x < (DOWNTOWN_MAX_LON - ORIGIN_LON) * M_PER_DEG_LON
    if downtown:   # mostly 5-7 historic floors, some modern 10-16-floor towers
        return random.randint(10, 16) * 3.3 if random.random() < 0.15 else random.randint(5, 7) * 3.6
    # old city: mostly 3-5 floors, some newer 6-9-floor red-brick blocks squeezed in
    return random.randint(6, 9) * 3.0 if random.random() < 0.2 else random.randint(3, 5) * 3.2


class Grid:
    """Tiny spatial hash for collision checks."""
    def __init__(self, cell=25.0):
        self.cell, self.items = cell, {}

    def _keys(self, x0, y0, x1, y1):
        c = self.cell
        for i in range(int(math.floor(x0 / c)), int(math.floor(x1 / c)) + 1):
            for j in range(int(math.floor(y0 / c)), int(math.floor(y1 / c)) + 1):
                yield (i, j)

    def add(self, bbox, obj):
        for k in self._keys(*bbox):
            self.items.setdefault(k, []).append(obj)

    def near(self, bbox):
        seen = set()
        for k in self._keys(*bbox):
            for o in self.items.get(k, ()):
                if id(o) not in seen:
                    seen.add(id(o)); yield o


def bbox_of(pts, pad=0.0):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def main(src, dst):
    data = json.load(open(src, encoding="utf-8"))
    nodes = {e["id"]: to_xy(e["lat"], e["lon"]) for e in data["elements"] if e["type"] == "node"}
    bx0, by0 = to_xy(BBOX[0], BBOX[1]); bx1, by1 = to_xy(BBOX[2], BBOX[3])

    def inside(x, y, pad=0.0):
        return bx0 - pad <= x <= bx1 + pad and by0 - pad <= y <= by1 + pad
    ways = {e["id"]: e for e in data["elements"] if e["type"] == "way"}

    buildings, roads, parks = [], [], []

    def ring(way):
        pts = [nodes[n] for n in way.get("nodes", []) if n in nodes]
        if len(pts) > 3 and pts[0] == pts[-1]:
            pts = pts[:-1]
        return pts

    def add_building(pts, tags):
        if len(pts) < 3 or abs(poly_area(pts)) < 6:
            return
        if not inside(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)):
            return
        if poly_area(pts) < 0:
            pts = pts[::-1]
        kind = "mosque" if (tags.get("building") == "mosque" or tags.get("amenity") == "place_of_worship") else "building"
        buildings.append({"pts": [[round(x, 2), round(y, 2)] for x, y in pts],
                          "h": round(parse_height(tags, pts[0][0]), 1), "kind": kind,
                          "name": tags.get("name:en") or tags.get("name") or "", "osm": True})

    for w in ways.values():
        t = w.get("tags", {})
        if "building" in t or t.get("amenity") == "place_of_worship":
            add_building(ring(w), t)
        elif "highway" in t and t["highway"] in ROAD_WIDTH:
            pts = [nodes[n] for n in w.get("nodes", []) if n in nodes]
            # keep only the stretch of the road inside the study area (+30 m)
            keep = [i for i, q in enumerate(pts) if inside(*q, pad=30)]
            pts = pts[keep[0]:keep[-1] + 1] if keep else []
            if len(pts) >= 2:
                layer = 0
                try:
                    layer = int(t.get("layer", "0"))
                except ValueError:
                    pass
                roads.append({"pts": [[round(x, 2), round(y, 2)] for x, y in pts], "type": t["highway"],
                              "w": ROAD_WIDTH[t["highway"]], "bridge": t.get("bridge") == "yes",
                              "tunnel": t.get("tunnel") == "yes", "layer": layer,
                              "name": t.get("name:en") or t.get("name") or ""})
        elif t.get("leisure") in ("park", "garden"):
            pts = ring(w)
            if len(pts) >= 3 and inside(*pts[0], pad=100):
                parks.append({"pts": [[round(x, 2), round(y, 2)] for x, y in pts]})

    for e in data["elements"]:          # multipolygon buildings: outer rings only
        if e["type"] == "relation" and "building" in e.get("tags", {}):
            for m in e.get("members", []):
                if m["type"] == "way" and m.get("role") == "outer" and m["ref"] in ways:
                    add_building(ring(ways[m["ref"]]), e["tags"])

    # ---- procedural filler along streets where OSM has no buildings ----
    bgrid, rgrid = Grid(), Grid()
    for b in buildings:
        bgrid.add(bbox_of(b["pts"]), b)
    road_segs = []
    for r in roads:
        if r["tunnel"]:
            continue
        for a, c in zip(r["pts"], r["pts"][1:]):
            s = (a[0], a[1], c[0], c[1], r["w"] / 2.0 + (1.5 if r["w"] > 6 else 0.4))  # half width + sidewalk
            road_segs.append(s); rgrid.add(bbox_of([a, c], s[4] + 2), s)

    filler = []
    fgrid = Grid()
    FRONT, DEPTH, STEP = 9.0, 11.0, 9.5
    for r in roads:
        if r["type"] not in FILL_ON or r["bridge"] or r["tunnel"]:
            continue
        for a, c in zip(r["pts"], r["pts"][1:]):
            dx, dy = c[0] - a[0], c[1] - a[1]
            L = math.hypot(dx, dy)
            if L < STEP:
                continue
            ux, uy = dx / L, dy / L
            nx, ny = -uy, ux
            off = r["w"] / 2.0 + (1.5 if r["w"] > 6 else 0.5) + DEPTH / 2.0
            n = int(L // STEP)
            for k in range(n):
                t = (k + 0.5) * L / n
                for side in (1, -1):
                    cx = a[0] + ux * t + nx * off * side
                    cy = a[1] + uy * t + ny * off * side
                    if not inside(cx, cy) or zone_of(cx, cy) == "AlHussein":   # Downtown stays fully built up (filler + models)
                        continue
                    hf, hd = FRONT / 2.0, DEPTH / 2.0
                    corners = [(cx + ux * sx * hf + nx * sy * hd, cy + uy * sx * hf + ny * sy * hd)
                               for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                    bb = bbox_of(corners)
                    test_pts = corners + [(cx, cy)]
                    # not on any road
                    if any(seg_dist(px, py, *s[:4]) < s[4] for s in rgrid.near(bb) for px, py in test_pts):
                        continue
                    # not overlapping OSM buildings
                    if any(point_in_poly(px, py, b["pts"]) for b in bgrid.near(bb) for px, py in test_pts):
                        continue
                    # not overlapping other filler blocks
                    if any(math.hypot(cx - f[0], cy - f[1]) < FRONT * 0.9 for f in fgrid.near(bb)):
                        continue
                    pts = corners if poly_area(corners) > 0 else corners[::-1]
                    blk = {"pts": [[round(x, 2), round(y, 2)] for x, y in pts],
                           "h": round(parse_height({}, cx), 1), "kind": "filler", "name": "", "osm": False}
                    filler.append(blk)
                    fgrid.add(bb, (cx, cy))

    # ---- hero slots: bigger plots facing the street inside the hero zones ----
    slots, sgrid = [], Grid(40.0)
    # (a) real OSM footprints inside a hero zone become slots: the generated box is removed and a 3D model goes there
    keep = []
    for b in buildings:
        z = zone_of(*(sum(p[i] for p in b["pts"]) / len(b["pts"]) for i in (0, 1))) if b["osm"] and b["kind"] != "mosque" else None
        area = abs(poly_area([tuple(p) for p in b["pts"]])) if z else 0
        if not z or not (120.0 <= area <= 2500.0):
            keep.append(b); continue
        pts = [tuple(p) for p in b["pts"]]
        # orientation from the longest edge, then the oriented footprint size
        best = max(zip(pts, pts[1:] + pts[:1]), key=lambda e: math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1]))
        ang = math.atan2(best[1][1] - best[0][1], best[1][0] - best[0][0])
        ca, sa = math.cos(-ang), math.sin(-ang)
        rx = [p[0] * ca - p[1] * sa for p in pts]; ry = [p[0] * sa + p[1] * ca for p in pts]
        w, d = max(rx) - min(rx), max(ry) - min(ry)
        cxr, cyr = (max(rx) + min(rx)) / 2, (max(ry) + min(ry)) / 2
        cx, cy = cxr * math.cos(ang) - cyr * math.sin(ang), cxr * math.sin(ang) + cyr * math.cos(ang)
        # face the nearest road
        bestd, fx, fy = 1e9, 0.0, 1.0
        for sg in rgrid.near((cx - 60, cy - 60, cx + 60, cy + 60)):
            ax, ay, bx2, by2 = sg[:4]
            ddx, ddy = bx2 - ax, by2 - ay; L2 = ddx * ddx + ddy * ddy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((cx - ax) * ddx + (cy - ay) * ddy) / L2))
            px, py = ax + t * ddx, ay + t * ddy
            dist = math.hypot(px - cx, py - cy)
            if dist < bestd and dist > 1e-3:
                bestd, fx, fy = dist, (px - cx) / dist, (py - cy) / dist
        # the model's front (+Z, its width axis = X) faces the road, squared to the footprint: pick the footprint side
        # whose outward direction is closest to the road (facing the road exactly would turn models off their plots)
        along = (math.cos(ang), math.sin(ang)); across = (-math.sin(ang), math.cos(ang))
        face = max((along, (-along[0], -along[1]), across, (-across[0], -across[1])), key=lambda v: v[0] * fx + v[1] * fy)
        if abs(face[0] * along[0] + face[1] * along[1]) > 0.5:
            w, d = d, w                                        # front is a short side: width runs across
        slots.append({"zone": z, "x": round(cx, 2), "y": round(cy, 2), "yaw": round(math.degrees(math.atan2(face[0], face[1])), 1),
                      "front": round(w, 1), "depth": round(d, 1), "osm": True, "h": b["h"]})
        sgrid.add(bbox_of(pts), (cx, cy))
    buildings[:] = keep
    for r in roads:
        if r["type"] not in FILL_ON or r["bridge"] or r["tunnel"]:
            continue
        for a, c in zip(r["pts"], r["pts"][1:]):
            dx, dy = c[0] - a[0], c[1] - a[1]
            L = math.hypot(dx, dy)
            if L < HERO_FRONT * 0.8:
                continue
            ux, uy = dx / L, dy / L
            nx, ny = -uy, ux
            off = r["w"] / 2.0 + 2.0 + HERO_DEPTH / 2.0
            n = max(1, int(L // HERO_STEP))
            for k in range(n):
                t = (k + 0.5) * L / n
                for side in (1, -1):
                    cx = a[0] + ux * t + nx * off * side
                    cy = a[1] + uy * t + ny * off * side
                    zone = zone_of(cx, cy)
                    if not zone or zone == "TalaatHarb":                 # Talaat Harb's street fronts are filled by filler blocks
                        continue
                    hf, hd = HERO_FRONT / 2.0, HERO_DEPTH / 2.0
                    corners = [(cx + ux * sx * hf + nx * sy * hd, cy + uy * sx * hf + ny * sy * hd)
                               for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                    bb = bbox_of(corners)
                    test = corners + [(cx, cy)] + [((corners[i][0] + corners[(i + 1) % 4][0]) / 2, (corners[i][1] + corners[(i + 1) % 4][1]) / 2) for i in range(4)]
                    if any(seg_dist(px, py, *sg[:4]) < sg[4] for sg in rgrid.near(bb) for px, py in test):
                        continue
                    if any(point_in_poly(px, py, b["pts"]) for b in bgrid.near(bb) for px, py in test):
                        continue
                    if any(math.hypot(cx - o[0], cy - o[1]) < HERO_FRONT * 0.95 for o in sgrid.near(bb)):
                        continue
                    face_x, face_y = -nx * side, -ny * side          # direction from the plot to the street
                    slots.append({"zone": zone, "x": round(cx, 2), "y": round(cy, 2),
                                  "yaw": round(math.degrees(math.atan2(face_x, face_y)), 1),
                                  "front": HERO_FRONT, "depth": HERO_DEPTH})
                    sgrid.add(bb, (cx, cy))
    with open(HERO_SLOTS_OUT, "w", encoding="utf-8") as fh:
        json.dump({"note": "x = metres east, y = metres north of the map origin (Unity: x, z). yaw: degrees, model front (+Z) faces the street.",
                   "slots": slots}, fh, indent=1)
        fh.flush(); os.fsync(fh.fileno())
    print("hero slots:", {z[0]: sum(1 for s_ in slots if s_["zone"] == z[0]) for z in HERO_ZONES})

    out = {"origin": {"lat": ORIGIN_LAT, "lon": ORIGIN_LON},
           "attribution": "Map data (c) OpenStreetMap contributors, ODbL",
           "buildings": buildings + filler, "roads": roads, "parks": parks,
           "stats": {"osm_buildings": len(buildings), "filler_buildings": len(filler),
                     "roads": len(roads), "parks": len(parks),
                     "mosques": sum(b["kind"] == "mosque" for b in buildings)}}
    json.dump(out, open(dst, "w", encoding="utf-8"))
    xs = [p[0] for b in out["buildings"] for p in b["pts"]]; ys = [p[1] for b in out["buildings"] for p in b["pts"]]
    print(json.dumps(out["stats"]), "extent_m", round(max(xs) - min(xs)), "x", round(max(ys) - min(ys)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
