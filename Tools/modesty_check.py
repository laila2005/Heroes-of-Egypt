# Screenshots of the re-dressed characters: Hannah the tourist (Pickpocket) and Mama (Family Iftar), in front of Zain's camera.
#   python modesty_check.py   -> Captures/modesty_*.png
import json, os, time, re

CAP = r"G:/GTA Egypt/Captures"


def run(rid, steps, secs):
    req = os.path.join(CAP, "request.json")
    while os.path.exists(req):
        time.sleep(2)
    log = os.path.join(CAP, rid + "_log.txt")
    if os.path.exists(log):
        os.remove(log)
    json.dump({"id": rid, "rebuild": False, "play": True, "playSeconds": secs, "width": 1600, "height": 900, "steps": steps},
              open(req, "w"))
    while not (os.path.exists(log) and re.search(r"^DONE", open(log, encoding="utf-8", errors="replace").read(), re.M)):
        time.sleep(3)
    print(rid, "done")


run("modesty_hannah", [{"at": 1, "level": "Pickpocket"}, {"at": 8, "talkTo": "Hannah"}, {"at": 10, "screen": "hannah"},
                       {"at": 10.5, "log": True, "note": "hannah"}], 12)
run("modesty_mama", [{"at": 1, "level": "FamilyIftar"}, {"at": 8, "talkTo": "Mama"}, {"at": 10, "screen": "mama"},
                     {"at": 10.5, "log": True, "note": "mama"}], 12)
