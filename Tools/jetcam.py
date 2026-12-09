# Nile jet car: is the red jet car in view of the chase camera? (status line logs its body size and the camera offset)
import json
steps = [{"at": 1, "level": "NileSuhoor"},
         {"at": 14, "teleport": "car:the red jet car (8 min rental)"}, {"at": 15, "press": "E"},
         {"at": 17, "hold": "W"}, {"at": 19, "note": "status"}, {"at": 21, "screen": "drive1"}, {"at": 23, "note": "status"},
         {"at": 24, "hold": "W,D"}, {"at": 26, "screen": "drive2"}, {"at": 27, "hold": ""}, {"at": 28, "follow": "on"},
         {"at": 40, "screen": "auto1"}, {"at": 52, "screen": "auto2"}, {"at": 53, "note": "status"}]
req = {"id": "jetcam", "rebuild": False, "play": True, "playSeconds": 56, "width": 1600, "height": 900, "steps": steps}
open(r"G:/GTA Egypt/Captures/request.json", "w").write(json.dumps(req))
