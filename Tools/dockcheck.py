# where can a car / a walker reach near the Nile Jet Cars dock? (+ overhead views of the dock and the Corniche)
import json
G = "Corniche by the Nile Jet Cars dock"
steps = [{"at": 1, "level": "EidEve"},
         {"at": 8, "routeCheck": True, "routeGoal": G},
         {"at": 9, "routeCheck": True, "routeGoal": "Abu Yassin's car (Corniche, if left far away)"},
         {"at": 9.5, "routeCheck": True, "routeGoal": "Yassin (on the pontoon)"},
         {"at": 10, "hour": 13, "weather": "Clear"},
         {"at": 12, "cams": [
             {"name": "top", "pos": [-1990, 70, -421], "look": [-1991, 0, -420], "fov": 60},
             {"name": "oblique", "pos": [-1955, 25, -405], "look": [-1995, 0, -420], "fov": 55},
             {"name": "land", "pos": [-1990, 12, -460], "look": [-1990, 0, -415], "fov": 60}]}]
req = {"id": "dockcheck", "rebuild": False, "play": True, "playSeconds": 16, "width": 1600, "height": 900, "steps": steps}
open(r"G:/GTA Egypt/Captures/request.json", "w").write(json.dumps(req))
