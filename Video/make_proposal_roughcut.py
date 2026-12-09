# 5-minute proposal video, ROUGH CUT: game footage where the script says game footage, and a slate with the exact lines
# wherever Laila (the only presenter) still has to film. She can rehearse to this timing; when her shots arrive,
# each slate is swapped for the real clip.
#   python make_proposal_roughcut.py   -> G:/GTA Egypt/Video/Proposal_Video_RoughCut.mp4
import os, sys, json, subprocess, textwrap
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

sys.path.insert(0, "G:/GTA Egypt/Tools")
import assemble as A   # the trailer assembler: per-shot parts, xfades, music bed

V = "G:/GTA Egypt/Video"
CARDS = V + "/cards"
FR = V + "/frames"
CAP = "G:/GTA Egypt/Captures"
PROP = "G:/GTA Egypt/Proposal"
FF = A.FF
W, H = 1920, 1080
NAVY = (0, 42, 91); GREEN = (0, 201, 139); RED = (230, 59, 46)

def fnt(sz, bold=False, italic=False):
    name = {(False, False): "segoeui.ttf", (True, False): "segoeuib.ttf", (False, True): "segoeuii.ttf", (True, True): "segoeuiz.ttf"}[(bold, italic)]
    p = "C:/Windows/Fonts/" + name
    return ImageFont.truetype(p if os.path.exists(p) else "C:/Windows/Fonts/arial.ttf", sz)

def wrap(d, text, f, width):
    out = []
    for para in text.split("\n"):
        line = ""
        for w in para.split():
            t = (line + " " + w).strip()
            if d.textlength(t, font=f) <= width: line = t
            else: out.append(line); line = w
        out.append(line)
    return out

def save(im, name):
    im.save(f"{CARDS}/{name}.png"); return name

def still(name, src, crop=None, lift=None):
    """A still image as a one-frame 'clip' (the assembler holds the last frame for the slot)."""
    os.makedirs(f"{FR}/{name}", exist_ok=True)
    im = Image.open(src).convert("RGB")
    if crop: im = im.crop(crop)
    im = im.resize((W, H), Image.LANCZOS)
    if lift: im = ImageEnhance.Brightness(im).enhance(lift)
    for f in os.listdir(f"{FR}/{name}"): os.remove(f"{FR}/{name}/{f}")
    im.save(f"{FR}/{name}/f_00000.jpg", quality=95)
    for i in range(1, 300):   # 10 s of the same frame, as hard links, so zooms have frames to work with
        os.link(f"{FR}/{name}/f_00000.jpg", f"{FR}/{name}/f_{i:05d}.jpg")
    return name

# ---------- cards ----------
def slate(name, scene, who, lines, note):
    im = Image.new("RGBA", (W, H), NAVY + (255,)); d = ImageDraw.Draw(im)
    for y in range(H):   # soft vertical gradient
        k = y / H; d.line((0, y, W, y), fill=(int(0 + 8 * k), int(42 - 18 * k), int(91 - 40 * k), 255))
    d.rounded_rectangle((110, 96, 470, 160), 32, fill=GREEN)
    d.text((290, 128), "YOUR SHOT", font=fnt(38, True), fill=NAVY, anchor="mm")
    d.text((500, 128), scene, font=fnt(36), fill=(190, 205, 225), anchor="lm")
    d.text((110, 215), who, font=fnt(64, True), fill="white")
    f = fnt(50, italic=True); y = 330
    for ln in wrap(d, lines, f, W - 260):
        d.text((130, y), ln, font=f, fill=(235, 240, 248)); y += 66
    d.rectangle((110, 330, 116, y - 10), fill=GREEN)
    d.text((110, H - 110), note, font=fnt(34), fill=(160, 180, 205))
    return save(im, name)

def sub(name, text, label=None):
    """Transparent overlay: a subtitle band at the bottom (voice-over lines)."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    f = fnt(44, True); rows = wrap(d, text, f, W - 360)
    bh = 40 + 58 * len(rows) + (44 if label else 0)
    d.rectangle((0, H - bh - 40, W, H - 40), fill=(0, 18, 40, 185))
    d.rectangle((150, H - bh - 40, 158, H - 40), fill=GREEN + (255,))
    y = H - bh - 20
    if label:
        d.text((180, y), label, font=fnt(30, italic=True), fill=(150, 230, 200)); y += 44
    for r in rows:
        d.text((180, y), r, font=f, fill="white"); y += 58
    return save(im, name)

def tag(name, text, color=RED):
    """Transparent overlay: a 'still to record' tag at the top."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    f = fnt(38, True); tw = d.textlength(text, font=f)
    d.rounded_rectangle((W / 2 - tw / 2 - 34, 60, W / 2 + tw / 2 + 34, 132), 36, fill=color + (235,))
    d.text((W / 2, 96), text, font=f, fill="white", anchor="mm")
    return save(im, name)

def bigtext(name, title, subtitle=None, bg=(12, 16, 26)):
    im = Image.new("RGBA", (W, H), bg + (255,)); d = ImageDraw.Draw(im)
    d.text((W / 2, H / 2 - (40 if subtitle else 0)), title, font=fnt(110, True), fill="white", anchor="mm")
    ty = H / 2 - (40 if subtitle else 0)
    d.rectangle((W / 2 - 90, ty + 84, W / 2 + 90, ty + 92), fill=GREEN)
    if subtitle: d.text((W / 2, ty + 160), subtitle, font=fnt(46), fill=(185, 195, 210), anchor="mm")
    return save(im, name)

def overlay_text(name, text, y=0.72, sz=72):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.text((W / 2 + 3, H * y + 3), text, font=fnt(sz, True), fill=(0, 0, 0, 160), anchor="mm")
    d.text((W / 2, H * y), text, font=fnt(sz, True), fill="white", anchor="mm")
    return save(im, name)

def lower_third(name, title, line):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle((110, 560, 1000, 700), fill=(0, 20, 45, 215)); d.rectangle((110, 560, 122, 700), fill=GREEN + (255,))
    d.text((150, 570), title, font=fnt(70, True), fill="white")
    d.text((152, 652), line, font=fnt(36), fill=(170, 230, 210))
    return save(im, name)

def team_card(name):
    """Transparent overlay: the five team names on a dark panel, above the subtitle band (Laila presents alone)."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((360, 150, 1560, 690), 28, fill=(0, 20, 45, 205))
    d.rectangle((360, 150, 1560, 158), fill=GREEN + (255,))
    d.text((W / 2, 225), "OUR TEAM", font=fnt(40, True), fill=GREEN, anchor="mm")
    d.text((W / 2, 320), "Laila Mohamed", font=fnt(66, True), fill="white", anchor="mm")
    d.text((W / 2, 378), "team leader", font=fnt(32, italic=True), fill=(170, 230, 210), anchor="mm")
    d.text((W / 2, 460), "Judy Adham   ·   Mariam Shebl", font=fnt(54, True), fill="white", anchor="mm")
    d.text((W / 2, 535), "Mostafa Fathy   ·   Rahma Mohamed", font=fnt(54, True), fill="white", anchor="mm")
    d.text((W / 2, 625), "El Sewedy University of Technology (SUTech)", font=fnt(36), fill=(185, 200, 220), anchor="mm")
    return save(im, name)

def caption_pill(name, text):
    """Transparent overlay: a small honest-disclosure caption just under the game clock."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    f = fnt(30, True); tw = d.textlength(text, font=f)
    d.rounded_rectangle((W / 2 - tw / 2 - 26, 130, W / 2 + tw / 2 + 26, 184), 27, fill=(0, 20, 45, 215))
    d.text((W / 2, 157), text, font=f, fill=(235, 240, 248), anchor="mm")
    return save(im, name)

def picture_card(name, src, bg="white", margin=60):
    im = Image.new("RGBA", (W, H), bg); pic = Image.open(src).convert("RGB")
    s = min((W - 2 * margin) / pic.width, (H - 2 * margin) / pic.height)
    pic = pic.resize((int(pic.width * s), int(pic.height * s)), Image.LANCZOS)
    im.paste(pic, ((W - pic.width) // 2, (H - pic.height) // 2))
    return save(im, name)

def sdg_card(name):
    im = Image.new("RGBA", (W, H), (248, 249, 251, 255)); d = ImageDraw.Draw(im)
    d.text((W / 2, 150), "Impact: three UN Sustainable Development Goals", font=fnt(60, True), fill=NAVY, anchor="mm")
    tiles = [((197, 25, 45), "SDG 4", "Quality Education", "traditions, Masri phrases, safety, teamwork"),
             ((253, 157, 36), "SDG 11.4", "Cultural heritage", "Historic Cairo, Bab Zuweila, fanous making"),
             ((76, 159, 56), "SDG 3", "Good Health", "ambulances, giving way, getting help fast")]
    tw = 520; gap = 60; x0 = (W - 3 * tw - 2 * gap) / 2
    for i, (c, a, b, t) in enumerate(tiles):
        x = x0 + i * (tw + gap)
        d.rounded_rectangle((x, 280, x + tw, 820), 30, fill=c)
        d.text((x + tw / 2, 390), a, font=fnt(84, True), fill="white", anchor="mm")
        d.text((x + tw / 2, 500), b, font=fnt(48, True), fill="white", anchor="mm")
        yy = 590
        for r in wrap(d, t, fnt(36), tw - 70):
            d.text((x + tw / 2, yy), r, font=fnt(36), fill="white", anchor="mm"); yy += 50
    return save(im, name)

def local_card(name):
    im = Image.new("RGBA", (W, H), NAVY + (255,)); d = ImageDraw.Draw(im)
    d.text((W / 2, 230), "Responsible AI", font=fnt(84, True), fill="white", anchor="mm")
    items = ["Runs on your own PC: nothing you type leaves it", "No account, never asks for personal data",
             "Stays in character if you try to make it misbehave", "Written fallback lines if the model is slow"]
    y = 400
    for t in items:
        d.ellipse((380, y - 14, 408, y + 14), fill=GREEN); d.text((440, y), t, font=fnt(52), fill="white", anchor="lm"); y += 120
    return save(im, name)

def end_card(name):
    im = Image.new("RGBA", (W, H), (10, 14, 24, 255)); d = ImageDraw.Draw(im)
    d.text((W / 2, 300), "HEROES OF EGYPT", font=fnt(120, True), fill="white", anchor="mm")
    d.rectangle((W / 2 - 120, 385, W / 2 + 120, 393), fill=GREEN)
    d.text((W / 2, 470), "Laila Mohamed  ·  Judy Adham  ·  Mariam Shebl  ·  Mostafa Fathy  ·  Rahma Mohamed", font=fnt(44), fill=(225, 232, 242), anchor="mm")
    d.text((W / 2, 545), "El Sewedy University of Technology (SUTech)  ·  AI Hackathon 2026, Track 1", font=fnt(38), fill=(160, 180, 205), anchor="mm")
    d.text((W / 2, 900), "Built with Unity 6, Ollama (Hermes 3 in this video), Claude API (optional) and Claude Code. Full disclosure in the proposal.",
           font=fnt(30), fill=(130, 145, 165), anchor="mm")
    return save(im, name)

# ---------- stills ----------
still("pv_hara_lit", CAP + "/haranight387_hud30.png")
still("pv_chat", CAP + "/haranight385_hud18.png")
still("pv_amb_user", PROP + "/img/user_ambulance_clean.png")
kh = Image.open(CAP + "/kham_van_check.jpg"); still("pv_kham", CAP + "/kham_van_check.jpg", crop=(kh.width // 2, 0, kh.width, kh.height), lift=1.25)

# ---------- the edit ----------
S = []
def clip(c, dur, **k): S.append(dict(clip=c, dur=dur, **k))
def card(png, dur, over=(), **k): S.append(dict(card=1, dur=dur, over=[dict(png=png, t0=0, t1=dur + 1, fade=0.3)] + list(over), **k))
def ov(png, t0=0.3, t1=None, fade=0.35): return dict(png=png, t0=t0, t1=t1, fade=fade)

def rec_len(rc):
    p = f"{FR}/{rc}"
    return len([f for f in os.listdir(p) if f.endswith(".jpg")]) / 30.0 if os.path.isdir(p) else 0.0

def rec(rc, fallback, dur, start=0.0, speed=1.0):
    """A real screen recording (Video/frames/rc_*) when it exists, else the still it replaces. Returns (shot params, real?)."""
    have = rec_len(rc)
    if have >= 1.0:
        return dict(clip=rc, start=round(max(0.0, min(start, have - dur * speed)), 2), speed=speed), True
    return (dict(clip=fallback, zoom=1.06, nograde=True) if fallback.startswith("pv_") else dict(clip=fallback)), False

def shot(params, dur, over=(), **k): S.append(dict(dur=dur, over=list(over), **params, **k))

# Scene 1, cold open (15 s)
clip("nile_dusk", 4.2, over=[ov(overlay_text("pv_coming", "Ramadan is coming..."), 0.4, 4.1)])
shot(rec("rc_hara_lit", "pv_hara_lit", 4.0)[0], 4.0, over=[ov(overlay_text("pv_eve", "Cairo. The eve of Ramadan."), 0.4, 3.9)])
clip("amb_low", 3.6, cut=True)
S.append(dict(card=1, dur=4.6, over=[dict(png="title_black", t0=0, t1=5.6, fade=0.5)], cut=True))

# Scene 2, hook and team (30 s). Laila presents alone; we film before Ramadan, so she says Ramadan is coming.
# She films the whole scene to camera; from "We built" the picture cuts to the team card and game footage under her voice.
# Voice-over only (decided 2026-12-09): Laila is never on camera; every line is a subtitle over gameplay.
VO = "Laila Mohamed · team leader"
clip("menu_hud", 4.6, over=[ov(sub("pv_s2v1", "\"Ramadan is just around the corner! I'm Laila Mohamed, team leader,", VO), 0.3, 4.5)])
clip("sutech_orbit", 4.0, over=[ov(sub("pv_s2v2", "presenting for our team of five from El Sewedy University of Technology.\""), 0.2, 3.9)])
clip("grad_crane", 3.6, over=[ov("pv_s2v2", 0, 3.5, 0.05)])
VO = None
shot(rec("rc_hara_lit", "pv_hara_lit", 11.15, start=0.5)[0], 11.15,
     over=[ov(team_card("pv_team"), 0.4, 11.0),
           ov(sub("pv_s2s1", "\"For Track 1, we built Heroes of Egypt: an AI-driven open-world game set in real Cairo during Ramadan.\""), 0.6, 11.0)])
clip("amb_radio_hud2", 4.6, over=[ov(sub("pv_s2s2", "\"Every mission is about helping people,\""), 0.3, 4.5)])
clip("hussein_khan", 4.6, over=[ov(sub("pv_s2s3", "\"and the people in the street actually talk back.\""), 0.3, 4.5)])

# Scene 3, problem (35 s)
clip("rush_chase2", 4.6, over=[ov(sub("pv_s3v1", "\"We grew up on open-world games. But they're set in foreign cities,"), 0.3, 4.5)])
clip("rush_chase4", 4.6, over=[ov(sub("pv_s3v2", "they reward stealing cars and fighting the police, and their characters repeat the same two lines forever.\""), 0.2, 4.5)])
for n, (a, b) in enumerate([("Foreign cities", "the streets we play in are not ours"), ("Crime as gameplay", "steal, fight, run from the police"),
                            ("Characters that repeat 2 lines", "you cannot really talk to anyone")]):
    card(bigtext(f"pv_prob{n}", a, b), 3.6, cut=True)
clip("lantern_shop", 4.0, over=[ov(sub("pv_s3s1", "\"When Egypt appears in a game, it's pyramids and mummies, not the Cairo we live in:", VO))])
shot(rec("rc_hara_lit", "pv_hara_lit", 4.2, start=3.0)[0], 4.2, over=[ov(sub("pv_s3s2", "the hara, the fanous makers, the iftar table.\""))])
shot(rec("rc_family_table", "lantern_shop", 4.0)[0], 4.0, over=[ov(sub("pv_s3s3", "\"And our heritage is something young people watch, not something they take part in.\""))])
shot(rec("rc_family_table", "rc_hara_lit", 5.4, start=3.6)[0], 5.4)   # old family_* clips show Mama in a sleeveless dress

# Scene 4, heroes (25 s)
# The campus first (wide, no HUD), then Zain walking in across the plaza. The old sutech_hud / sutech_front clips showed him
# pressed against the gate fence, and sutech_crane flies into a wall, so they are no longer used.
shot(rec("rc_sutech_establish", "sutech_crane2", 3.0)[0], 3.0,
     over=[ov(sub("pv_s4s1", "\"Meet Zain, a cybersecurity student at SUTech,", VO), 0.3, 3.0)])
shot(rec("rc_sutech_zain", "sutech_orbit", 3.45, start=0.5)[0], 3.45,
     over=[ov(lower_third("pv_zain", "ZAIN", "Cybersecurity, SUTech"), 0.2, 3.4), ov("pv_s4s1", 0, 3.4, 0.05)])
clip("iftar_pots", 5.3, over=[ov(lower_third("pv_nour", "NOUR", "Computer Science & AI, SUTech"), 0.4, 5.2),
                              ov(sub("pv_s4s2", "and Nour, who studies computer science and AI. It's their first Ramadan at university, and Cairo needs them.\""), 0.3, 5.2)])
shot(rec("rc_coop_campus", "coop_hud", 6.0)[0], 6.0, over=[ov(sub("pv_s4s3", "\"Play alone as Zain, or plug in a gamepad and a friend joins as Nour, in split screen.\""), 0.3, 5.9)])
shot(rec("rc_sutech_students", "sutech_orbit", 5.3)[0], 5.3)
if rec_len("rc_sutech_establish") >= 8.0:   # the end of the same campus crane move
    shot(rec("rc_sutech_establish", "sutech_crane2", 4.7, start=3.3)[0], 4.7)
else:
    shot(dict(clip="sutech_crane2", start=1.5), 4.7)

# Scene 5, missions (45 s)
m = [("hara_ladder", 4.0, "\"Eleven levels. Decorate the hara with the neighbourhood kids.\""),
     (("rc_hara_lit", "pv_hara_lit", 5.0), 3.4, None),
     ("rush_chase", 4.2, "\"Race hot iftar meals across Al-Azhar Street before the Adhan.\""),
     ("rush_side", 3.0, None),
     ("hussein_chase", 4.4, "\"Chase a pickpocket through the Al-Hussein crowd, and let the police make the arrest.\""),
     ("craft_c", 2.3, "\"Make a fanous by hand.\""),
     ("craft_e", 1.65, None),
     (("rc_amb_downtown", "pv_amb_user", 0.0), 4.2, "\"Drive an ambulance through the rain.\""),
     ("amb_chase", 3.2, None),
     (("rc_kham_microbus", "pv_kham", 0.0), 4.4, "\"Rescue a microbus in a sandstorm.\""),
     ("heli_takeoff", 4.4, "\"And fly an air ambulance over Cairo.\""),
     ("heli_chase", 3.4, None),
     (("rc_felucca", "nile_glide2", 0.0), 4.3, None)]   # felucca2 passengers predate the modesty fix; rc_nile_level too dark
for i, (c, dur, line) in enumerate(m):
    dur += 0.3
    if isinstance(c, tuple):
        params, real = rec(c[0], c[1], dur, start=c[2])
    else:
        params, real = dict(clip=c), True
    o = [ov(sub(f"pv_s5s{i}", line, VO if i == 0 else None), 0.25, dur - 0.1)] if line else []
    if params["clip"] == "pv_kham": o.append(ov(tag("pv_tag_kham", "NEW FOOTAGE TO RECORD: the fixed microbus"), 0.2, dur))
    S.append(dict(dur=dur, over=o, **params))

# Scene 6, the AI (60 s)
clip("craft_a", 2.6, over=[ov(sub("pv_s6v1", "\"Here's the heart of our project: AI characters. In most games you pick from three fixed answers."), 0.2, 5.4)])
clip("craft_b", 2.6, xd=0.3, over=[ov("pv_s6v1", 0, 2.5, 0.05)])
clip("jetcar", 4.0, over=[ov(sub("pv_s6v2", "Here, you type anything, and the character answers in character.\""), 0.2, 3.9)])
# the chat recording gets as long a slot as it has footage (up to 17 s); the diagram gives the time back
chat_len = min(17.0, rec_len("rc_chat_mido")) if rec_len("rc_chat_mido") >= 6.0 else 0.0
if chat_len:
    # a real Hermes 3 reply; the recorder slows game time, so the ~15 s real wait looks shorter: say so on screen
    shot(rec("rc_chat_mido", "pv_chat", chat_len)[0], chat_len,
         over=[ov(caption_pill("pv_chat_note", "Real reply from Hermes 3 running on this PC  ·  waiting time shortened"), 0.3, chat_len - 0.1)])
else:
    chat_len = 9.0
    shot(rec("rc_chat_mido", "pv_chat", 9.0)[0], 9.0, over=[ov(tag("pv_tag_chat", "SCREEN RECORDING TO COME: type \"Who paid for all this?\", Mido answers", NAVY), 0.2, 9.0)])
arch_dur = 30.0 - (chat_len - 9.0)
seg = arch_dur / 3
arch_lines = ["\"Mido isn't reading a script. The game sends his persona, the live mission state, and your last few messages to our dialogue server.\"",
              "\"It builds a layered prompt: world rules, then the character, then the mission, then the conversation.\"",
              "\"An open-weight language model running right here on this PC writes his reply, in English with Masri words. No internet, no cost, and nothing you type leaves the PC.\""]
picture_card("pv_arch", PROP + "/img/architecture.png")
S.append(dict(card=1, dur=arch_dur, over=[dict(png="pv_arch", t0=0, t1=arch_dur + 1, fade=0.3)] +
              [ov(sub(f"pv_s6s{i}", t, VO if i == 0 else None), 0.4 + seg * i, seg * (i + 1)) for i, t in enumerate(arch_lines)]))
shot(rec("rc_hara_lit", "pv_hara_lit", 6.0, start=1.5)[0], 6.0, over=[ov(sub("pv_s6s3", "\"If the model is slow, the character falls back to lines we wrote, so the game never freezes.\""), 0.3, 5.9)])
clip("hara_lit_hud", 3.8)
shot(rec("rc_amb_downtown", "amb_chase", 5.4, start=4.6)[0], 5.4)   # was hussein_lantern: a hiker in shorts walks into frame

# Scene 7, a living city (30 s)
shot(rec("rc_map_top", "sutech_crane2", 7.5, speed=1.3)[0], 7.5,
     over=[ov(caption_pill("pv_map_note", "The whole game map, generated from real OpenStreetMap data"), 0.4, 7.4), ov(sub("pv_s7s1", "\"The city is built with data and AI too: our tools generate Cairo's streets from real OpenStreetMap data.\"", VO), 0.3, 7.4)])
p, real = rec("rc_amb_traffic", "amb_radio_hud", 6.0)
if not real: p = dict(clip="amb_radio_hud")
shot(p, 6.0, over=[ov(sub("pv_s7s2", "\"Traffic pulls over when your siren is on,\""), 0.3, 5.9)] +
     ([] if real else [ov(tag("pv_tag_traffic", "TO RECORD: traffic pulling over for the ambulance"), 0.2, 6.0)]))
shot(rec("rc_family_cannon", "rc_amb_downtown", 5.3, start=0.0)[0], 5.3, over=[ov(sub("pv_s7s3", "\"and the clock follows real prayer times, so the iftar cannon fires exactly at Maghrib.\""), 0.3, 5.2)])
p, real = rec("rc_agent_play", "rush_chase2", 5.3, start=4.0, speed=3.0)   # skip most of the level-title card
if not real: p = dict(clip="rush_chase2")
shot(p, 5.3, over=[ov(sub("pv_s7s4", "\"We even built an AI tester that plays every level by itself and reports the bugs.\""), 0.3, 5.2)] +
     ([ov(overlay_text("pv_agent_x3", "AI TEST AGENT  ×3", y=0.2, sz=54), 0.2, 5.2)] if real else
      [ov(tag("pv_tag_agent", "TO RECORD: the test agent playing a level, sped up"), 0.2, 5.3)]))
clip("nile_glide", 4.9)
clip("heli_side", 3.9)

# Scene 8, impact (35 s)
clip("grad_board", 4.4, over=[ov(sub("pv_s8v1", "\"For this year's theme, AI for sustainable innovation, our game supports three UN goals:"), 0.3, 4.3)])
card(sdg_card("pv_sdg"), 6.4, over=[ov(sub("pv_s8v2", "quality education, our cities' heritage, and good health."), 0.3, 6.3)])
clip("felucca", 3.6)
clip("radio_1", 3.3, over=[ov(sub("pv_s8v3", "Ask a character about an emergency, and they give the right number, like 123 for an ambulance.\""), 0.2, 6.2)])
clip("radio_3", 3.3, xd=0.3, over=[ov("pv_s8v3", 0, 3.2, 0.05)])
S.append(dict(card=1, dur=9.0, over=[dict(png=local_card("pv_local"), t0=0, t1=10, fade=0.3),
                                     ov(sub("pv_s8s1", "\"Running the AI locally keeps it free, private and safe: no account, no personal data, and characters stay in character if you try to misuse them.\"", VO), 0.3, 8.9)]))
clip("nile_glide2", 4.2, over=[ov(sub("pv_s8s2", "\"And because missions are modular, the next team can add Eid, Sham el-Nessim,"), 0.3, 4.1)])
clip("nile_dusk", 4.6, over=[ov(sub("pv_s8s3", "or a whole new city.\""), 0.3, 4.5)])

# Scene 9, close (25 s)
clip("heli_rain", 4.4, over=[ov(sub("pv_s9v1", "\"Eleven levels, five teammates, and one city that talks back."), 0.3, 4.3)])
clip("jetcar2", 4.2, over=[ov(sub("pv_s9v2", "Thank you to my team: Judy, Mariam, Mostafa and Rahma."), 0.2, 4.1)])
shot(rec("rc_hara_lit", "pv_hara_lit", 4.6, start=4.0)[0], 4.6, over=[ov(sub("pv_s9v3", "Heroes of Egypt. See you in Ramadan!\""), 0.2, 4.5)])
END = dict(card=1, dur=15.0, over=[dict(png=end_card("pv_end"), t0=0, t1=16, fade=0.6)])
S.append(END)

for sh_ in S:   # overlays without an end time last until just before the shot ends
    for o in sh_.get("over", []):
        if o.get("t1") is None: o["t1"] = sh_["dur"] - 0.1
# make the total exactly 300 s: every join (except hard cuts) overlaps by the dissolve length
def total(shots): return sum(s["dur"] for s in shots) - sum(0.04 if s.get("cut") else s.get("xd", 0.45) for s in shots[1:])
END["dur"] = round(END["dur"] + 295.0 - total(S), 3)
END["over"][0]["t1"] = END["dur"] + 1
assert END["dur"] >= 6.0, END["dur"]
print("shots:", len(S), "total:", round(total(S), 2), "end card:", END["dur"])

t = 0.0
for i, sh_ in enumerate(S):
    if i: t -= 0.04 if sh_.get("cut") else sh_.get("xd", 0.45)
    names = [o["png"] for o in sh_.get("over", [])]
    if any(n.startswith(("pv_s2a", "pv_s3", "pv_zain", "pv_s5s0", "pv_s6", "pv_s7s1", "pv_s8", "pv_s9a")) and not n[5:6].isdigit() or n in ("pv_s3", "pv_s6", "pv_s8") for n in names):
        print(f"  {t:6.1f} s  {names[0]}")
    t += sh_["dur"]
for sh_ in S:
    if "clip" in sh_:
        n = len([f for f in os.listdir(f"{FR}/{sh_['clip']}") if f.endswith(".jpg")]) / 30.0
        if n / 0.75 < sh_["dur"] - 0.3: print(f"  short clip: {sh_['clip']} {n:.1f} s recorded for {sh_['dur']:.1f} s (freezes {sh_['dur'] - n / 0.75:.1f} s)")
if os.environ.get("CARDS_ONLY"): sys.exit(0)
# music: the trailer theme, then the game's Leil Lo-Fi radio tracks under the talking, cross-faded, 300 s
music = V + "/music/proposal_bed.m4a"
radio = "G:/GTA Egypt/HeroesOfEgypt/Assets/_Project/Audio/Resources/HoE_Radio/"
r = subprocess.run([FF, "-y", "-loglevel", "error", "-i", V + "/music/Trailer_Theme.ogg", "-i", radio + "LeilLofi_1.ogg", "-i", radio + "LeilLofi_2.ogg",
                    "-i", V + "/music/Trailer_Theme.ogg",
                    "-filter_complex", "[0:a][1:a]acrossfade=d=4[a1];[a1][2:a]acrossfade=d=4[a2];[a2][3:a]acrossfade=d=4,atrim=duration=302[a]",
                    "-map", "[a]", "-c:a", "aac", "-b:a", "192k", music], capture_output=True, text=True)
if r.returncode: print(r.stderr[-1500:]); sys.exit(1)
json.dump({"shots": S}, open(V + "/edl_proposal_roughcut.json", "w"), indent=1)
A.TMP = V + "/_parts_proposal"
A.assemble(S, music, V + "/Proposal_Video_RoughCut.mp4")
