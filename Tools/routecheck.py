# Eid Eve: play up to the drive, then log how the route to the Corniche is found
import json, sys
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 235
steps = [{"at": 1, "level": "EidEve"}, {"at": 5, "follow": "on"}]
for t in range(150, int(secs) - 2, 8): steps.append({"at": t, "routeCheck": True, "log": True})
steps += [{"at": 214, "screen": "drive_start"}, {"at": 226, "screen": "drive_on"}]
steps.sort(key=lambda s: s["at"])
req = {"id": "routecheck", "rebuild": False, "play": True, "playSeconds": secs, "width": 1600, "height": 900, "steps": steps}
open(r"G:/GTA Egypt/Captures/request.json", "w").write(json.dumps(req))
