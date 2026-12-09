# can a hero walk from the Corniche up the dock ramp and down the gangway onto the pontoon?
import json
steps = [{"at": 1, "level": "NileSuhoor"}, {"at": 9, "hour": 13, "weather": "Clear"},
         {"at": 14, "teleport": "-1985.6,0.3,-425.0"},
         {"at": 15, "cams": [{"name": "side", "pos": [-1984, 4, -436], "look": [-1993, 0.5, -424], "fov": 55},
                             {"name": "top", "pos": [-1990, 22, -426], "look": [-1993, 0, -424.5], "fov": 60},
                             {"name": "back", "pos": [-1980, 3, -425], "look": [-1995, 0.6, -424], "fov": 55}]},
         {"at": 16, "faceObjective": True, "routeCheck": True}, {"at": 16.5, "hold": "W"}]
for t in (17.5, 18.5, 19.5, 20.5, 21.5, 23, 25): steps.append({"at": t, "log": True, "note": "status"})
steps += [{"at": 19, "screen": "walk"}, {"at": 22, "faceObjective": True}, {"at": 25.5, "hold": ""}, {"at": 26, "screen": "end"}]
req = {"id": "gangway", "rebuild": False, "play": True, "playSeconds": 28, "width": 1600, "height": 900, "steps": steps}
open(r"G:/GTA Egypt/Captures/request.json", "w").write(json.dumps(req))
