# Real-gameplay clips for the hackathon video (rc_* folders in G:/GTA Egypt/Video/frames, 1920x1080, 30 fps).
#   python rc_shots.py hara chat amb kham agent nile      (no args = all)
import sys
from rec import run
from trailer_shots import car, zl, zw, w, rec

S = {}
# 1) the end of Decorate the Hara: "That evening..." - the lit alley, the big fanous, the string lights (no HUD)
S["hara"] = (80, [
    {"at": 1, "level": "DecorateHara"}, {"at": 5, "follow": "on"},
    {"at": 58, "screen": "hara_check"},
    rec(61, "rc_hara_lit", 9, zl([0.6, 2.2, -4.5], [0, 3.8, 12], 55), zl([-0.4, 2.6, -1.5], [0, 4.2, 14], 52)),
])
# 2) chatting with Mido: type a question into the chat box, his reply appears (HUD on)
# (the recorder holds the step clock while it records, so the typing starts just before the clip; it runs on game time)
# warm-up: the same question once, so the local model has Mido's prompt cached before the clip
S["chatwarm"] = (170, [
    {"at": 1, "level": "DecorateHara"},
    {"at": 12, "talkTo": "Mido", "chatTimeout": 150},
    {"at": 14.6, "chat": "Who paid for all this?"},
    {"at": 60, "screen": "chatwarm_60"}, {"at": 160, "screen": "chatwarm_160"},
])
S["chat"] = (40, [
    {"at": 1, "level": "DecorateHara"},
    {"at": 12, "talkTo": "Mido", "chatTimeout": 90},
    {"at": 14.6, "chat": "Who paid for all this?"},
    rec(14.7, "rc_chat_mido", 20, hud=True),
    {"at": 16, "screen": "chat_check"},
])
# 3-4) Ambulance Shift: siren on through Downtown in the rain (HUD), then traffic pulling over (free camera)
S["amb"] = (58, [
    {"at": 1, "level": "AmbulanceShift"}, {"at": 3, "weather": "Rain"}, {"at": 5, "follow": "on"},
    rec(28, "rc_amb_downtown", 10, hud=True),
    rec(41, "rc_amb_traffic", 8, car([3.2, 5.5, -15], [0, 0.8, 16], 55), car([-3.0, 4.2, -12], [0, 0.8, 18], 55)),
])
# 5) Khamaseen Rescue: the rescue van driving front-first into the sandstorm (camera ahead of it, looking back)
S["kham"] = (66, [
    {"at": 1, "level": "KhamaseenRescue"}, {"at": 5, "follow": "on"},
    rec(50, "rc_kham_microbus", 10, car([3.4, 1.4, 9.5], [0, 1.1, 0], 50), car([-3.6, 1.7, 8.5], [0, 1.1, 0], 50)),
])
# 6) the test autopilot playing Iftar Rush from its objective (raw, HUD on)
S["agent"] = (36, [
    {"at": 1, "level": "IftarRush"}, {"at": 5, "follow": "on"},
    rec(10, "rc_agent_play", 20, hud=True),
])
# 7) Suhoor on the Nile: the jet car heading for a felucca, the lit ones behind
S["nile"] = (128, [
    {"at": 1, "level": "NileSuhoor"}, {"at": 5, "follow": "on"},
    {"at": 70, "screen": "nile_check"},
    rec(110, "rc_nile_level", 10, heroCam=True),                 # Zain's chase camera (the free camera can't follow the jet car)
])
# 8-10) SUTech campus on Orientation Day morning (no HUD): establishing crane, students at the welcome desk, Zain walking in
X = 43756.8
S["sutech"] = (40, [
    {"at": 1, "level": "Orientation"},
    rec(6, "rc_sutech_establish", 8, w([X - 12, 24, 20516], [X + 1, 5, 20445], 55), w([X - 7, 6.5, 20498], [X + 1, 6, 20440], 55)),
    rec(7, "rc_sutech_students", 5, w([X + 11.5, 2.4, 20484.5], [X + 6, 1.6, 20476], 50), w([X + 9.5, 2.2, 20486], [X + 6, 1.6, 20476], 50)),
    # Zain strolls in from the dirt strip just outside the plaza, west of the central planter (the bus shelter and the
    # lamp rows stay out of the shot), at a walking pace instead of the game's jog
    {"at": 8, "teleport": f"{X - 3.5},0.2,20494"}, {"at": 8.5, "zainPace": 2.2},
    {"at": 8.9, "hold": "W"},
    rec(9, "rc_sutech_zain", 7, zw([-0.8, 2.0, 4.8], [0.3, 1.5, -8], 55), zw([-1.6, 2.3, 3.4], [0.3, 1.6, -8], 55)),
    {"at": 9.2, "hold": ""}, {"at": 9.3, "log": True, "note": "after the walk"},
])

# 11) split-screen co-op on the open plaza (HUD on): the autopilot talks to Yara, the wind scatters the welcome pack, then
# Zain jogs from the dirt strip toward the main building; 1 s into the clip a gamepad is plugged in, the screen splits and
# Nour joins beside him and jogs along (her stick held forward)
S["coop"] = (24, [
    {"at": 1, "level": "Orientation"}, {"at": 3, "follow": "on"},
    {"at": 11.8, "log": True, "note": "before the clip"},
    {"at": 12, "follow": "off"}, {"at": 12.1, "hold": ""},
    {"at": 12.3, "teleport": f"{X - 3.5},0.2,20494"}, {"at": 12.5, "heroYaw": 180},
    {"at": 12.6, "padStick": [0.0, 1.0]}, {"at": 13.0, "hold": "W"},
    rec(13.2, "rc_coop_campus", 7, hud=True, padAt=1.0),
    {"at": 13.4, "hold": ""}, {"at": 13.5, "log": True, "note": "after the clip"}, {"at": 13.7, "screen": "coop_after"},
])

if __name__ == "__main__":
    names = sys.argv[1:] or list(S)
    for n in names:
        secs, steps = S[n]
        run("rc_" + n, steps, secs)
