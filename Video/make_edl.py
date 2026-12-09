# The trailer's edit, timed to Trailer_Theme.ogg (Hijaz, 120 BPM): intro 0-12 s, impact + groove 12-40,
# heroic theme 40-80, climax 80-95, final hit 95 s, ring-out to 102.4 s.
# python make_edl.py  -> edl.json (prints each shot's start time), then python ../Tools/assemble.py
import json

UI = [500, 300, 940, 529]          # crop around the lantern-crafting panel (1920x1080 frame)
RADIO = [1000, 563, 920, 517]     # crop around the ambulance, the radio card and the speedometer (bottom right)


def c(clip, dur, start=0.0, cut=False, cap=None, cap_t0=0.35, cap_t1=None, **kw):
    s = {"clip": clip, "dur": dur, "start": start}
    if cut: s["cut"] = True
    if cap: s["over"] = [{"png": cap, "t0": cap_t0, "t1": cap_t1 if cap_t1 else dur - 0.15, "fade": 0.4}]
    s.update(kw)
    return s


def card(png, dur, **kw):
    s = {"card": 1, "dur": dur, "over": [{"png": png, "t0": 0.0, "t1": dur + 1, "fade": 0.6}]}
    s.update(kw)
    return s


shots = [
    # ---- intro: Cairo, then the title on the 12 s impact ----
    c("nile_glide2", 7.0, 0.0, cap="open_1", cap_t0=1.4, cap_t1=6.6),
    c("lantern_shop", 5.0, 0.0, zoom=1.06),
    card("title_black", 3.8, xd=0.35),
    # ---- groove: who, where, what (to 40 s) ----
    c("sutech_orbit", 3.6, 0.2, cap="open_2", cap_t0=0.3),
    c("sutech_crane2", 3.0, 0.6),
    c("hara_ladder", 3.05, 0.6, cap="cap_city"),
    c("iftar_pots", 3.0, 0.3, cap="cap_levels"),
    c("rush_front", 2.3, 0.2, cut=True),
    c("rush_chase2", 2.5, 0.6),
    c("craft_b", 1.1, 0.3, cut=True, crop=UI),
    c("craft_d", 1.1, 0.3, cut=True, crop=UI),
    c("craft_e", 1.3, 0.3, cut=True, crop=UI),
    c("hussein_lantern", 3.6, 0.2, cap="cap_help", lift=1.15),
    c("family_cannon_hud", 3.8, 0.4, cap="cap_prayer"),
    # ---- heroic theme from 40 s ----
    c("amb_chase", 3.4, 0.4, cut=True, cap="cap_weather"),
    c("amb_low", 2.0, 1.4, cut=True),
    c("radio_2", 1.4, 0.3, cut=True, crop=RADIO),
    c("radio_3", 1.4, 0.9, cut=True, crop=RADIO),
    c("radio_5", 2.4, 0.2, cut=True, cap="cap_radio", cap_t0=0.1),
    c("rush_hud", 2.4, 0.8),
    c("hussein_chase", 2.4, 0.2, cut=True, lift=1.45),
    c("kham_front", 3.2, 0.2, lift=1.35),
    c("kham_chase", 2.6, 0.6, cut=True, lift=1.35),
    c("heli_takeoff", 3.8, 0.2, cap="cap_drive"),
    c("heli_side", 2.4, 0.6, cut=True),
    c("heli_hud", 3.12, 0.4),
    c("jetcar2", 3.0, 0.2),
    c("felucca2", 3.0, 0.6),
    c("rush_chase3", 3.4, 0.3),
    c("coop_hud", 4.0, 0.3, cap="cap_coop"),
    # ---- climax from 80 s ----
    c("grad_board", 4.6, 0.3, cut=True),
    c("grad_mabrouk_hud", 3.5, 0.3),
    c("grad_crane", 5.0, 0.2),
    c("menu_hud", 3.65, 0.4),
    # ---- final hit at 95 s ----
    card("end", 7.2, xd=0.4),
]

if __name__ == "__main__":
    json.dump({"shots": shots}, open("G:/GTA Egypt/Video/edl.json", "w", encoding="utf-8"), indent=1)
    t = 0.0
    for i, s in enumerate(shots):
        if i:
            t -= 0.04 if s.get("cut") else s.get("xd", 0.45)
        print(f"{t:6.2f}  {s['clip'] if 'clip' in s else 'CARD ' + s['over'][0]['png']}")
        t += s["dur"]
    print(f"{len(shots)} shots, {t:.1f} s")
