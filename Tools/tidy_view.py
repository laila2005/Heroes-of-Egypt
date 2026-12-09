# Ask the editor for a clean Scene view (Editor/SceneViewTidy.cs): nothing selected, NavMesh and gizmos hidden, Shaded,
# framed on a showcase view, and a screenshot of the Scene view window.   python tidy_view.py <id> x y z yaw pitch size
import json, os, sys, time
CAP = r"G:/GTA Egypt/Captures"
rid = sys.argv[1]; x, y, z, yaw, pitch, size = map(float, sys.argv[2:8])
log = os.path.join(CAP, rid + "_log.txt")
if os.path.exists(log): os.remove(log)
json.dump({"id": rid, "pivot": [x, y, z], "yaw": yaw, "pitch": pitch, "size": size, "shot": True}, open(os.path.join(CAP, "tidy_request.json"), "w"))
t0 = time.time()
while not (os.path.exists(log) and "DONE" in open(log, encoding="utf-8", errors="replace").read()):
    time.sleep(1)
    if time.time() - t0 > 90: print("no answer (is Unity busy or in Play mode?)"); break
if os.path.exists(log): print(open(log, encoding="utf-8", errors="replace").read())
