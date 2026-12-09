# Views over the flyovers with traffic, several moments apart (checks cars sit on the deck, not in the air).
from rec import run
def shot(name, pos, look, fov=45): return {"name": name, "pos": pos, "look": look, "fov": fov}
S = [["s0", [-224.3, 30, 281.8], [-211.6, 7, 249.8]], ["s1", [-57.8, 30, 220.3], [-61.2, 7, 186.1]],
     ["s2", [489.0, 30, -63.2], [476.7, 7, -31.1]], ["s3", [-1324.4, 30, 658.1], [-1358.6, 7, 661.7]]]
steps = [{"at": 1, "teleport": "-60,1,250", "hour": 13.0, "weather": "Clear"}]
for k, t in enumerate((8, 11, 14, 17, 20)):
    steps.append({"at": t, "cams": [shot(f"{n}_{k}", p, l) for n, p, l in S]})
run("flycheck2", steps, 23)
