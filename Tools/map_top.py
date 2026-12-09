# rc_map_top: from low over Tahrir and the Nile, rise smoothly until the whole map is in frame (Zamalek and the Nile,
# Downtown, Islamic Cairo, the flyovers, the start of the desert road to SUTech), then hold. Daylight, fog and the
# detail culler off. Frames: Video/frames/rc_map_top_rise + rc_map_top_hold (joined afterwards into rc_map_top).
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rec import run
rid = sys.argv[1] if len(sys.argv) > 1 else "maptop431"
def w(p, l, fov=50): return {"pos": p, "look": l, "fov": fov}
START = w([-1900, 260, -535], [-1900, 0, -440])            # about 70 degrees down: the Nile, feluccas, Qasr el-Nil bridge
END = w([-635, 2820, 252], [-635, 0, 262])                # straight down: Cairo Tower island to the east end of the street map
steps = [
    {"at": 1, "level": "FamilyIftar"},
    {"at": 7, "weather": "Clear", "hour": 16.3, "noCull": True, "noFog": True},
    {"at": 8.5, "hour": 16.3, "noCull": True, "noFog": True},
    {"at": 9, "rec": {"name": "rc_map_top_rise", "seconds": 7, "from": START, "to": END, "rise": True}},
    {"at": 9.5, "rec": {"name": "rc_map_top_hold", "seconds": 3, "from": END}},
    {"at": 10, "log": True, "note": "after"},
]
run(rid, steps, 14)
