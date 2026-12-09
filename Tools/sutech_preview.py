import json
X = 43756.8
cams = [{"name": "gate_out", "pos": [X, 3, 20502], "look": [X, 2, 20480], "fov": 60},
        {"name": "high", "pos": [X - 12, 24, 20516], "look": [X + 1, 5, 20445], "fov": 55},
        {"name": "low", "pos": [X - 7, 6.5, 20498], "look": [X + 1, 6, 20440], "fov": 55},
        {"name": "desk", "pos": [X + 11, 2.5, 20484], "look": [X + 6, 1.5, 20476], "fov": 50},
        {"name": "inside", "pos": [X, 2, 20484], "look": [X, 3.5, 20440], "fov": 60},
        {"name": "top", "pos": [X, 75, 20468], "look": [X, 0, 20467], "fov": 60}]
steps = [{"at": 1, "level": "Orientation"}, {"at": 6, "cams": cams}, {"at": 7, "screen": "hud"}]
req = {"id": "sutechpv", "rebuild": False, "play": True, "playSeconds": 9, "width": 1600, "height": 900, "steps": steps}
open(r"G:/GTA Egypt/Captures/request.json", "w").write(json.dumps(req))
