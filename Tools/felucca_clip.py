# rc_felucca: a felucca with its sail up gliding close past the camera in daylight (the camera rides beside the nearest
# felucca and drifts from its bow to its stern), plus a second take from the other side to choose from.
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rec import run
def tg(name, p, l, fov=50): return {"target": name, "local": True, "pos": p, "look": l, "fov": fov}
rid = sys.argv[1] if len(sys.argv) > 1 else "fel421"
steps = [
    {"at": 1, "teleport": "-1975,0.5,-430", "hour": 15.6, "weather": "Clear"},
    {"at": 3, "hour": 15.6},
    {"at": 6, "rec": {"name": "rc_felucca_hi", "seconds": 7, "from": tg("felucca", [8.5, 4.3, 7.5], [0, 2.0, -0.5]),
                      "to": tg("felucca", [8.5, 4.3, -6.5], [0, 2.0, 0.5])}},
    {"at": 7, "rec": {"name": "rc_felucca_hi_b", "seconds": 7, "from": tg("felucca", [-8.5, 4.3, 7.5], [0, 2.0, -0.5]),
                      "to": tg("felucca", [-8.5, 4.3, -6.5], [0, 2.0, 0.5])}},
    {"at": 8, "log": True, "note": "after"},
]
run(rid, steps, 14)
