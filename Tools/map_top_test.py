# Stills for choosing rc_map_top's start and end framing (one-frame recs, deleted afterwards).
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rec import run
rid = sys.argv[1]; hour = float(sys.argv[2]) if len(sys.argv) > 2 else 15.5
def w(p, l, fov=50): return {"pos": p, "look": l, "fov": fov}
C = {
    "A": w([-675, 2925, -50], [-675, 0, -40]),        # straight down: Nile + Gezira to the east end of the street map
    "B": w([-675, 2800, -560], [-675, 0, -60]),       # about 80 degrees down, looking north
    "D": w([-400, 3260, -290], [-400, 0, -280]),      # wider: the whole Moqattam ridge too
    "S": w([-1900, 260, -535], [-1900, 0, -440]),     # start: Tahrir, the Nile and Qasr el-Nil bridge
}
steps = [{"at": 1, "level": "FamilyIftar"},
         {"at": 7, "weather": "Clear", "hour": hour, "noCull": True, "noFog": True},
         {"at": 8.5, "hour": hour, "noCull": True, "noFog": True}]
t = 9.0
for k, v in C.items():
    steps.append({"at": t, "rec": {"name": "_mt_" + rid + "_" + k, "seconds": 0.034, "from": v}}); t += 0.5
steps.append({"at": t + 0.5, "log": True})
run(rid, steps, t + 3)
