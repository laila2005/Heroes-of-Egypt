# Family Iftar clips for the video (rc_family_cannon with the HUD, rc_family_table without) in one run that carries on into
# Khamaseen Rescue, checking the level change no longer drops Zain from the 3rd-floor flat.
import json, os, sys, time, re
sys.path.insert(0, os.path.dirname(__file__))
from rec import run
O = (-1295.85, 12.9, -20.63); R = (-0.574, -0.819); F = (0.819, -0.574)      # the flat's frame (x right, z to the balcony)
def P(x, y, z): return [round(O[0] + x * R[0] + z * F[0], 2), round(O[1] + y, 2), round(O[2] + x * R[1] + z * F[1], 2)]
def cam(p, l, fov=55): return {"pos": P(*p), "look": P(*l), "fov": fov}
rid = sys.argv[1] if len(sys.argv) > 1 else "fam420"
steps = [{"at": 1, "level": "FamilyIftar"}, {"at": 5, "follow": "on"}]
for t in [30, 33, 36, 39, 42]: steps.append({"at": t, "useObjective": True})
for t in range(28, 150, 3): steps.append({"at": t + 0.2, "log": True, "note": "pv"})
mode = sys.argv[2] if len(sys.argv) > 2 else "both"
if mode in ("both", "cannon"):
    steps.append({"at": 43.5, "rec": {"name": "rc_family_cannon", "seconds": 9, "hud": True}})
if mode == "both":      # wide, from the corner by the front door (Mama by the shelves, the balcony door and the city)
    steps.append({"at": 44.0, "rec": {"name": "rc_family_table", "seconds": 10,
                  "from": cam((-3.6, 2.4, 0.5), (1.0, 0.9, 4.5)), "to": cam((-2.9, 2.15, 1.15), (1.0, 0.9, 4.6))}})
if mode == "table2":    # the old hero-camera angle (the moonlit window on the left), pushing in slowly; two takes
    steps.append({"at": 52.0, "rec": {"name": "rc_family_table2", "seconds": 10,
                  "from": cam((-2.9, 2.5, 0.45), (0.0, 0.9, 4.5), 58), "to": cam((-2.4, 2.25, 1.1), (0.2, 0.9, 4.7), 58)}})
    steps.append({"at": 52.5, "rec": {"name": "rc_family_table3", "seconds": 10,
                  "from": cam((-2.2, 2.4, 0.4), (0.4, 0.9, 5.0), 58), "to": cam((-1.8, 2.2, 1.0), (0.5, 0.9, 5.1), 58)}})
run(rid, steps, 150)
