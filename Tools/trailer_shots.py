# The trailer's recording sessions (one Play session each).  python trailer_shots.py nile orient ...  (no args = all)
import sys
from rec import run


def car(p, l, fov=55): return {"follow": "ZainCar", "local": True, "pos": p, "look": l, "fov": fov}
def zl(p, l, fov=55): return {"follow": "Zain", "local": True, "pos": p, "look": l, "fov": fov}     # Zain's own frame
def zw(p, l, fov=55): return {"follow": "Zain", "local": False, "pos": p, "look": l, "fov": fov}    # world offsets from Zain
def w(p, l, fov=55): return {"pos": p, "look": l, "fov": fov}
def rec(at, name, sec, frm=None, to=None, **kw):
    r = {"name": name, "seconds": sec}
    if frm: r["from"] = frm
    if to: r["to"] = to
    r.update(kw)
    return {"at": at, "rec": r}


S = {}
S["nile"] = (40, [
    {"at": 1, "hour": 17.85, "weather": "Clear"},
    rec(6, "nile_glide", 7, w([-1985, 40, -200], [-2350, 12, -520]), w([-2045, 24, -330], [-2350, 8, -540])),
    rec(8, "felucca", 5, w([-2080, 7, -352], [-2110, 5, -381], 50), orbit=35),
    {"at": 10, "hour": 20.6},
    rec(16, "nile_night", 6, w([-2000, 30, -250], [-2300, 8, -480]), w([-2050, 20, -340], [-2300, 6, -500])),
])
S["orient"] = (36, [
    {"at": 1, "level": "Orientation"}, {"at": 5, "follow": "on"},
    rec(10, "sutech_orbit", 4, zw([3.5, 1.7, 3.5], [0, 1.2, 0], 45), orbit=80),
    rec(18, "sutech_crane", 5, zw([-5, 1.5, -7], [0, 1.4, 0], 50), zw([-12, 16, -16], [0, 0, 0], 50)),
    rec(26, "sutech_hud", 3, hud=True),
])
S["hara"] = (78, [
    {"at": 1, "level": "DecorateHara"}, {"at": 5, "follow": "on"},
    rec(31, "hara_ladder", 4, zl([2.5, 1.6, 3.5], [0, 2.2, 0], 50), orbit=30),
    rec(63, "hara_lit", 5, zl([0, 2.5, -4], [0, 4, 12], 55), zl([0, 2.5, 0], [0, 4, 14], 55)),
    rec(70, "hara_lit_hud", 3, hud=True),
])
S["rush"] = (70, [
    {"at": 1, "level": "IftarRush"}, {"at": 5, "follow": "on"},
    rec(9, "iftar_pots", 4, zl([2.2, 1.6, 3.6], [0, 1.0, 1.3], 50), zl([-2.2, 1.6, 3.6], [0, 1.0, 1.3], 50)),
    rec(32, "rush_chase", 4, car([2.4, 1.4, -7], [0, 1, 10]), car([-2.4, 1.6, -6.5], [0, 1, 10])),
    rec(42, "rush_side", 3.5, car([-4.5, 1.1, 2], [0, 0.8, 0.5], 50), car([-4.2, 1.3, -2.5], [0, 0.8, 0.5], 50)),
    rec(50, "rush_hud", 4, hud=True),
    rec(60, "rush_front", 3, car([1.5, 0.7, 7.5], [0, 0.9, 0], 50), car([-1.5, 0.8, 7], [0, 0.9, 0], 50)),
])
S["pick"] = (44, [
    {"at": 1, "level": "Pickpocket"}, {"at": 5, "follow": "on"},
    rec(8, "hussein_lantern", 4, zl([2.5, 2.0, 4], [0, 1.6, 0], 50), orbit=40),
    rec(22, "hussein_chase", 4, zl([0.8, 1.8, -4.5], [0, 1.5, 8], 55)),
    rec(31, "hussein_khan", 3.5, zl([-1.5, 1.6, 4], [0, 1.3, 0], 50), zl([1.5, 1.6, 4.5], [0, 1.3, 0], 50)),
])
S["lantern"] = (44, [
    {"at": 1, "level": "LanternWorkshop"}, {"at": 5, "follow": "on"},
    rec(9, "lantern_shop", 4, zl([1.5, 2.0, -3.5], [0, 2.2, 3], 50), zl([-1.5, 2.2, -2.5], [0, 2.2, 3], 50)),
    {"at": 19, "follow": "off"},
    rec(21, "craft_a", 2, hud=True), {"at": 22, "press": "Enter"},
    rec(23, "craft_b", 2, hud=True), {"at": 24, "press": "Enter"},
    rec(25, "craft_c", 2, hud=True), {"at": 26, "press": "Enter"},
    rec(27, "craft_d", 2, hud=True), {"at": 28, "press": "Enter"},
    rec(29.5, "craft_e", 3, hud=True),
    {"at": 33, "screen": "craft_after"},
    rec(35, "craft_f", 3, hud=True),
])
S["family"] = (74, [
    {"at": 1, "level": "FamilyIftar"}, {"at": 5, "follow": "on"},
    rec(48, "family_cannon_hud", 4, hud=True),
    rec(55, "family_table", 5, heroCam=True),
    rec(64, "family_table2", 4, heroCam=True),
])
S["amb"] = (62, [
    {"at": 1, "level": "AmbulanceShift"}, {"at": 5, "follow": "on"},
    rec(30, "amb_chase", 4, car([2.6, 2.2, -9], [0, 1.2, 10]), car([-2.6, 2.0, -8], [0, 1.2, 10])),
    {"at": 38, "press": "R"},
    rec(38.4, "amb_radio_hud", 4.5, hud=True),
    rec(46, "amb_low", 3, car([-2.2, 0.6, 8], [0, 1.2, 0], 50), car([2.2, 0.8, 7.5], [0, 1.2, 0], 50)),
    {"at": 52, "press": "R"},
    rec(52.4, "amb_radio_hud2", 3.5, hud=True),
])

S["kham"] = (72, [
    {"at": 1, "level": "KhamaseenRescue"}, {"at": 5, "follow": "on"},
    rec(24, "kham_chase", 4, car([2.2, 1.8, -8], [0, 1.2, 10]), car([-2.2, 1.6, -7.5], [0, 1.2, 10])),
    rec(40, "kham_front", 3.5, car([2.5, 1.0, 9], [0, 1.2, 0], 50), car([-2.5, 1.1, 8], [0, 1.2, 0], 50)),
    rec(58, "kham_camels", 5, car([-3.5, 2.2, -9], [0, 1.0, 14], 55)),
])
S["air"] = (70, [
    {"at": 1, "level": "AirAmbulance"}, {"at": 5, "follow": "on"},
    rec(15, "heli_takeoff", 4, car([6, 3, -12], [0, 0, 4], 50), car([4, 8, -16], [0, 0, 8], 50)),
    rec(24, "heli_chase", 5, car([0, 4.5, -17], [0, 0, 12], 55), car([-5, 3.5, -15], [0, 0, 12], 55)),
    rec(34, "heli_side", 4, car([-14, 1, 2], [0, 0, 2], 45), car([-14, 2, -4], [0, 0, 3], 45)),
    rec(44, "heli_hud", 4, hud=True),
    rec(58, "heli_rain", 4, car([5, 3, -12], [0, 0, 4], 50), orbit=30),
])

S["grad"] = (88, [
    {"at": 1, "level": "Graduation"}, {"at": 3, "weather": "Clear", "hour": 10.2}, {"at": 5, "follow": "on"},
    rec(22, "grad_board", 4.5, zl([2.5, 1.7, 3.5], [0, 1.4, 0], 48), orbit=35),
    rec(30, "grad_crane", 5, zw([-4, 1.6, -6], [0, 1.4, 0], 50), zw([-14, 15, -18], [0, 0, 0], 50)),
    {"at": 70, "weather": "Clear"},
    rec(78, "grad_mabrouk_hud", 4, hud=True),
])
S["coop"] = (26, [
    {"at": 1, "level": "Orientation"}, {"at": 3, "addPad": True}, {"at": 5, "follow": "on"},
    {"at": 8, "padStick": [0.2, 1.0]},
    rec(12, "coop_hud", 4.5, hud=True),
    {"at": 18, "screen": "coop_check"},
])
S["menu"] = (12, [
    rec(4, "menu_hud", 4, hud=True),
])

def tg(name, p, l, fov=55): return {"target": name, "local": True, "pos": p, "look": l, "fov": fov}
S["nile2"] = (34, [
    {"at": 1, "teleport": "-1975,0.5,-430", "hour": 18.1, "weather": "Clear"},
    rec(6, "nile_glide2", 6, w([-1985, 40, -200], [-2350, 12, -520]), w([-2045, 24, -330], [-2350, 8, -540])),
    rec(9, "felucca2", 5, tg("felucca", [7, 3, -9], [0, 3, 0], 50), orbit=40),
    rec(12, "jetcar", 4, tg("jet car", [2.5, 1.6, -6], [0, 0.6, 6], 55)),
    rec(15, "jetcar2", 3.5, tg("jet car", [-4, 0.8, 3], [0, 0.6, 0], 50), tg("jet car", [-4, 0.8, -2], [0, 0.6, 0], 50)),
    {"at": 18, "hour": 19.0},
    rec(24, "nile_dusk", 6, w([-1985, 40, -200], [-2350, 12, -520]), w([-2045, 24, -330], [-2350, 8, -540])),
])
S["orient2"] = (26, [
    {"at": 1, "level": "Orientation"}, {"at": 5, "follow": "on"},
    rec(14, "sutech_crane2", 5, zw([4, 1.8, 4], [0, 1.3, 0], 50), zw([12, 14, 12], [0, 0, 0], 50)),
    rec(20, "sutech_front", 3.5, zl([-1.2, 1.5, 3.5], [0, 1.3, 0], 45), zl([1.2, 1.6, 3.2], [0, 1.3, 0], 45)),
])

S["rush2"] = (62, [
    {"at": 1, "level": "IftarRush"}, {"at": 5, "follow": "on"},
    rec(22, "rush_chase2", 4, car([2.4, 1.5, -7], [0, 1, 10]), car([-2.4, 1.7, -6.5], [0, 1, 10])),
    rec(36, "rush_chase3", 4, car([-3.2, 1.0, -5.5], [0, 0.9, 8], 50), car([3.0, 1.2, -6], [0, 0.9, 8], 50)),
    rec(48, "rush_chase4", 4, car([2.4, 1.5, -7], [0, 1, 10]), car([-2.4, 1.7, -6.5], [0, 1, 10])),
])

S["radio"] = (52, [
    {"at": 1, "level": "AmbulanceShift"}, {"at": 5, "follow": "on"},
    {"at": 24, "press": "R"}, rec(24.4, "radio_1", 2.6, hud=True),
    {"at": 28, "press": "R"}, rec(28.4, "radio_2", 2.6, hud=True),
    {"at": 32, "press": "R"}, rec(32.4, "radio_3", 2.6, hud=True),
    {"at": 36, "press": "R"}, rec(36.4, "radio_4", 2.6, hud=True),
    {"at": 40, "press": "R"}, rec(40.4, "radio_5", 2.6, hud=True),
    {"at": 44, "press": "R"}, rec(44.4, "radio_6", 2.6, hud=True),
])

if __name__ == "__main__":
    names = sys.argv[1:] or list(S)
    for n in names:
        secs, steps = S[n]
        run("tr_" + n, steps, secs, scene="MainMenu" if n == "menu" else "")
