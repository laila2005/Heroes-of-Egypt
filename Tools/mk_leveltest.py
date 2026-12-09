# python mk_leveltest.py <id> <StoryChapter> <seconds> [screen_every] -> the autopilot plays that level; log in Captures/<id>_log.txt
import json, sys
rid, level, secs = sys.argv[1], sys.argv[2], float(sys.argv[3])
every = float(sys.argv[4]) if len(sys.argv) > 4 else 15
steps = [{"at": 1, "level": level, "note": "start " + level}, {"at": 5, "follow": "on", "note": "autopilot plays"}]
t = 12.0
while t < secs - 2: steps.append({"at": t, "note": "status"}); t += 12
t = every + 0.5
while t < secs - 2: steps.append({"at": t, "screen": f"s{int(t // every) - 1}", "note": "screen"}); t += every
steps.sort(key=lambda s: s["at"])
steps.append({"at": secs - 1, "screen": "final", "note": "final"})
req = {"id": rid, "rebuild": False, "play": True, "playSeconds": secs, "width": 1600, "height": 900, "steps": steps}
open(r"G:/GTA Egypt/Captures/request.json", "w").write(json.dumps(req, indent=0))
print("request", rid, level, secs, len(steps), "steps")
