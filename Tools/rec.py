# Recording sessions for the demo trailer through the CaptureBridge (see Editor/CaptureBridge.cs "rec" steps).
#   from rec import run, cam
#   run("recA", [ {"at": 1, "level": "FamilyIftar"}, {"at": 9, "rec": {...}} ], seconds=60)
# Frames land in G:/GTA Egypt/Video/frames/<clip name>/f_00000.jpg (30 fps); this waits and prints the clip lines.
import json, os, time, re

CAP = r"G:/GTA Egypt/Captures"


def cam(pos, look, fov=55, follow="", target="", local=False):
    """A camera pose (world coordinates, or offsets from a hero / "ZainCar" / an object with follow / target)."""
    return {"pos": list(pos), "look": list(look), "fov": fov, "follow": follow, "target": target, "local": local}


def run(rid, steps, seconds, width=1920, height=1080, scene=""):
    req = os.path.join(CAP, "request.json")
    while os.path.exists(req):
        time.sleep(2)
    body = {"id": rid, "rebuild": False, "play": True, "playSeconds": seconds, "width": width, "height": height,
            "steps": sorted(steps, key=lambda s: s["at"])}
    if scene:
        body["scene"] = scene
    with open(req, "w") as f:
        json.dump(body, f)
    log = os.path.join(CAP, rid + "_log.txt")
    t0 = time.time()
    while True:
        if os.path.exists(log):
            txt = open(log, encoding="utf-8", errors="replace").read()
            if re.search(r"^DONE", txt, re.M):
                break
        time.sleep(4)
    keep = [l for l in txt.splitlines() if re.search(r"HoE Rec|Exception|NullReference|LEVEL (DONE|FAILED)|chapter now", l)
            and "Cesium" not in l]
    print(f"{rid}: {time.time() - t0:.0f} s")
    for l in keep:
        print("  " + l[:220])
