"""Build the main entrance + front campus of ElSewedy University of Technology (SUTech, Egypt) for Heroes of Egypt.

Run headless:
  blender --background --factory-startup --python blender_build_sutech_campus.py -- [project_root]

project_root defaults to G:\\GTA Egypt. Real scale (metres, Z up). Origin = centre of the front plaza at ground
level; the entrance building faces -Y toward the plaza. Reference: Reference/ElSewedyUniversity/
sutech_main_entrance_from_website.webp (3-storey grey/charcoal blocks with teal accents, central entrance block
with a strong diagonal cut, recessed glass entrance, black fence, tiled plaza with palms, red flower beds and
purple/blue/red/pink banner flags).

Layout (metres):
  plaza          x -25..25, y -20..20, top z = 0 (light tiles + dark stripe bands, kerbs, beds, planters)
  fence          y = 20.5, x -34..34 with an 8 m gate opening (x -4..4, leaves swung open), side returns to y 31
  forecourt      y 20..30.5 paved, raised planters either side of the entrance walk
  main building  central entrance block x -12..12 (front y 28, roof 15 m) with the diagonal-cut dark panel,
                 glass curtain wall at y 30.5 and a walk-in lobby x -8..6, y 30.5..40.5 (door opening x -6..-2);
                 3-storey wings x +-12..33 (front y 29.5, roof 13 m)  -> 66 m frontage
Objects (all under the empty SUTech_Campus, Principled-BSDF-only materials, textures as PNG/JPG image nodes):
  SUTech_Ground, SUTech_MainBuilding (+ _Glass, _Lobby, _Signs), SUTech_Plaza (+ _Planting, _Furniture),
  SUTech_Fence, SUTech_Palms (empty + DatePalm instances, CC BY model), SUTech_Flags
Outputs:
  Blender/SUTech_Campus.blend, Blender/sutech_textures/*.png, Blender/preview_sutech_campus.png
  HeroesOfEgypt/Assets/_Project/Maps/ElSewedyUniversity/Campus/SUTech_Campus.glb
"""
import bpy, bmesh, math, os, sys, json, struct, random
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ROOT = argv[0] if argv else r"G:\GTA Egypt"
OUT_BLEND = os.path.join(ROOT, "Blender", "SUTech_Campus.blend")
TEXDIR = os.path.join(ROOT, "Blender", "sutech_textures")
PREVIEW = os.path.join(ROOT, "Blender", "preview_sutech_campus.png")
PREVIEW_LOBBY = os.path.join(ROOT, "Blender", "preview_sutech_lobby.png")
OUT_GLB = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Maps", "ElSewedyUniversity", "Campus",
                       "SUTech_Campus.glb")
PH = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "ThirdParty", "PolyHaven", "Textures")
PALM_GLB = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Nature", "DatePalm.glb")
FACE_BUDGET = 150000

random.seed(2019)
RNG = np.random.default_rng(2019)
os.makedirs(TEXDIR, exist_ok=True)
OUTPUTS = []

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
TAU = 2 * math.pi


def fsync(p):
    with open(p, "r+b") as fh:
        fh.flush()
        os.fsync(fh.fileno())


# ------------------------------------------------------------------ colour helpers
def hexc(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def lin(h):
    c = hexc(h)
    return tuple(float(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c)


# ------------------------------------------------------------------ textures (numpy, row 0 = top of the image)
def vnoise(H, W, c, rng=RNG):
    """tileable smooth value noise in [0,1] with c x c lattice cells"""
    g = rng.random((c, c))
    y = np.arange(H) * c / H
    x = np.arange(W) * c / W
    y0 = np.floor(y).astype(int)
    x0 = np.floor(x).astype(int)
    fy = (y - y0)[:, None]
    fx = (x - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy)
    fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % c
    x1 = (x0 + 1) % c
    a, b = g[y0][:, x0], g[y0][:, x1]
    cc, d = g[y1][:, x0], g[y1][:, x1]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + cc * (1 - fx) * fy + d * fx * fy


def save_png(name, img):
    H, W = img.shape[:2]
    im = bpy.data.images.new(name, W, H, alpha=False)
    rgba = np.ones((H, W, 4), np.float32)
    rgba[:, :, :3] = np.clip(np.flipud(img), 0, 1)
    im.pixels.foreach_set(rgba.ravel())
    path = os.path.join(TEXDIR, name + ".png")
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    fsync(path)
    im.filepath = path
    OUTPUTS.append(path)
    return im


def tex_cladding(name, base, tile_m=4.0, res=512, cols=3, row_m=0.5, joint="#000000"):
    """facade cladding panels (cols x rows per tile), dark joints, per-panel tone jitter, fine weathering"""
    H = W = res
    px_m = res / tile_m
    img = np.ones((H, W, 3), np.float32) * hexc(base)
    yy, xx = np.mgrid[0:H, 0:W]
    pw = W / cols
    ph = row_m * px_m
    ci = (xx // pw).astype(int)
    ri = (yy // ph).astype(int)
    jit = RNG.uniform(-0.035, 0.035, (cols + 1, int(H / ph) + 2)).astype(np.float32)
    img *= (1 + jit[ci, ri])[..., None]
    n = vnoise(H, W, 16) * 0.6 + vnoise(H, W, 64) * 0.4
    img *= (0.95 + 0.08 * n)[..., None]
    streak = vnoise(H, W, 8)[:, :] * 0.04
    img *= (1 - streak * (yy / H))[..., None]
    jx = (xx % pw) < 2.5
    jy = (yy % ph) < 2.0
    img[jx | jy] = img[jx | jy] * 0.55 + hexc(joint) * 0.1
    return save_png(name, img)


def tex_tiles(name, base, res=1024, tile_px=128, var=0.035):
    H = W = res
    img = np.ones((H, W, 3), np.float32) * hexc(base)
    yy, xx = np.mgrid[0:H, 0:W]
    ti, tj = xx // tile_px, yy // tile_px
    jit = RNG.uniform(-var, var, (W // tile_px + 1, H // tile_px + 1)).astype(np.float32)
    img *= (1 + jit[ti, tj])[..., None]
    n = vnoise(H, W, 32) * 0.5 + vnoise(H, W, 128) * 0.5
    img *= (0.95 + 0.08 * n)[..., None]
    speck = RNG.random((H, W)) > 0.985
    img[speck] *= 0.85
    joint = ((xx % tile_px) < 3) | ((yy % tile_px) < 3)
    img[joint] *= 0.72
    return save_png(name, img)


def tex_foliage(name, base, dark, res=256, flowers=None):
    H = W = res
    n = vnoise(H, W, 16) * 0.5 + vnoise(H, W, 64) * 0.5
    img = hexc(dark) * (1 - n[..., None]) + hexc(base) * n[..., None]
    spots = RNG.random((H, W))
    img[spots > 0.93] *= 1.25
    img[spots < 0.06] *= 0.6
    if flowers:
        yy, xx = np.mgrid[0:H, 0:W]
        for _ in range(170):
            cx, cy, r = RNG.uniform(0, W), RNG.uniform(0, H), RNG.uniform(3, 7)
            dx = np.minimum(np.abs(xx - cx), W - np.abs(xx - cx))
            dy = np.minimum(np.abs(yy - cy), H - np.abs(yy - cy))
            m = dx * dx + dy * dy < r * r
            img[m] = hexc(flowers) * RNG.uniform(0.8, 1.1)
    return save_png(name, img)


def tex_soil(name, res=256):
    n = vnoise(res, res, 24) * 0.5 + vnoise(res, res, 96) * 0.5
    img = hexc("#3e2f22") * (1 - n[..., None]) + hexc("#7a6248") * n[..., None]
    img[RNG.random((res, res)) > 0.96] *= 1.3
    return save_png(name, img)


# --- 5x7 block font for the signs (letters made of square cells)
FONT = {
    "C": [" ### ", "#   #", "#    ", "#    ", "#    ", "#   #", " ### "],
    "D": ["#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "],
    "E": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    "F": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#    "],
    "G": [" ### ", "#   #", "#    ", "# ###", "#   #", "#   #", " ### "],
    "H": ["#   #", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "I": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "#####"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "P": ["#### ", "#   #", "#   #", "#### ", "#    ", "#    ", "#    "],
    "R": ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    "S": [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "U": ["#   #", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "V": ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    "W": ["#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"],
    "Y": ["#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "],
    "-": ["     ", "     ", "     ", " ### ", "     ", "     ", "     "],
}


def text_w(text, cell):
    return len(text) * 6 * cell - cell


def draw_text(img, text, x, y, cell, col):
    for ch in text:
        if ch != " ":
            for r, row in enumerate(FONT[ch]):
                for c, p in enumerate(row):
                    if p == "#":
                        img[y + r * cell:y + (r + 1) * cell, x + c * cell:x + (c + 1) * cell] = col
        x += 6 * cell


def disk(img, cx, cy, r, col):
    H, W = img.shape[:2]
    yy, xx = np.ogrid[:H, :W]
    img[(xx - cx) ** 2 + (yy - cy) ** 2 <= r * r] = col


def logo(img, x, y, s):
    """SUTech mark: red + purple 'heads' side by side, teal drop below (approximation)"""
    red, pur, teal = hexc("#e0262f"), hexc("#5b2d91"), hexc("#13a6b8")
    disk(img, x + 0.30 * s, y + 0.34 * s, 0.25 * s, red)
    disk(img, x + 0.20 * s, y + 0.22 * s, 0.14 * s, red)
    disk(img, x + 0.72 * s, y + 0.34 * s, 0.25 * s, pur)
    disk(img, x + 0.82 * s, y + 0.22 * s, 0.14 * s, pur)
    disk(img, x + 0.51 * s, y + 0.80 * s, 0.22 * s, teal)
    disk(img, x + 0.51 * s, y + 0.62 * s, 0.12 * s, teal)


def tex_main_sign():
    H, W = 448, 1024                              # plaque 7.0 x 3.06 m
    img = np.ones((H, W, 3), np.float32) * hexc("#55585d")
    img *= (0.97 + 0.04 * vnoise(H, W, 16))[..., None]
    # corner sign at the top of the dark panel (gallery photo): logo left, ELSEWEDY UNIVERSITY OF TECHNOLOGY,
    # POLYTECHNIC OF EGYPT underneath, white letters on the dark-grey cladding
    logo(img, 30, 70, 300)
    white = hexc("#f4f4f2")
    draw_text(img, "ELSEWEDY", 372, 36, 12, white)
    draw_text(img, "UNIVERSITY", 374, 144, 9, white)
    draw_text(img, "OF TECHNOLOGY", 376, 228, 7, white)
    draw_text(img, "- POLYTECHNIC OF EGYPT -", 376, 318, 4, hexc("#cfd2d6"))
    return save_png("sutech_sign_main", img)


def tex_feature_wall():
    """lobby reception feature wall (7.0 x 4.6 m): big grey stone panels, logo + dark navy lettering"""
    H, W = 672, 1024
    img = np.ones((H, W, 3), np.float32) * hexc("#bdbcb8")
    yy, xx = np.mgrid[0:H, 0:W]
    pw, ph = W / 3, H / 2
    jit = RNG.uniform(-0.03, 0.03, (4, 3)).astype(np.float32)
    img *= (1 + jit[(xx // pw).astype(int), (yy // ph).astype(int)])[..., None]
    n = vnoise(H, W, 24) * 0.5 + vnoise(H, W, 96) * 0.5
    img *= (0.93 + 0.1 * n)[..., None]
    img[RNG.random((H, W)) > 0.99] *= 0.88
    img[((xx % pw) < 2) | ((yy % ph) < 2)] *= 0.7
    navy = hexc("#26304a")
    logo(img, 250, 150, 170)
    draw_text(img, "ELSEWEDY", 440, 160, 8, navy)
    draw_text(img, "UNIVERSITY", 440, 228, 6, navy)
    draw_text(img, "OF TECHNOLOGY", 440, 280, 5, navy)
    draw_text(img, "- POLYTECHNIC OF EGYPT -", 440, 330, 3, navy)
    return save_png("sutech_lobby_feature_wall", img)


def tex_poly_sign():
    H, W = 640, 512                               # plaque 3.2 x 4.0 m
    img = np.ones((H, W, 3), np.float32) * hexc("#b9b0a4")
    img *= (0.97 + 0.04 * vnoise(H, W, 16))[..., None]
    dark, teal = hexc("#3b3e43"), hexc("#13a6b8")
    img[40:600, 36:50] = teal
    draw_text(img, "SUT", 80, 70, 22, dark)
    draw_text(img, "POLYTECHNIC", 80, 300, 6, dark)
    draw_text(img, "OF EGYPT", 80, 380, 9, dark)
    logo(img, 330, 470, 130)
    img[450:456, 80:470] = teal
    return save_png("sutech_sign_polytechnic", img)


def tex_banner(name, col):
    H, W = 1024, 256                              # banner 0.8 x 3.0 m
    c = hexc(col)
    img = np.ones((H, W, 3), np.float32) * c
    yy = np.arange(H)[:, None]
    img *= (0.92 + 0.10 * (1 - yy / H))[..., None] * np.ones((1, W, 1))
    white = hexc("#ffffff")
    disk(img, 128, 120, 62, white)
    disk(img, 128, 120, 44, c)
    disk(img, 128, 120, 22, white)
    draw_text(img, "SU", 128 - text_w("SU", 12) // 2, 240, 12, white)
    draw_text(img, "TECH", 128 - text_w("TECH", 8) // 2, 350, 8, white)
    for k in range(4):
        img[480 + k * 70:480 + k * 70 + 16, 40:216 - (k % 2) * 50] = white
    img[860:930, 0:W] = c * 0.6 + white * 0.4
    return save_png(name, img)


# ------------------------------------------------------------------ materials (Principled BSDF only)
MATS, TILE = {}, {}


def mat(name, rgb, rough=0.6, metal=0.0, image=None, tile=1.0, alpha=1.0, emit=None, emit_strength=0.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        b = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if image is not None:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = image
        t.location = (-400, 200)
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:
            try:
                m.blend_method = "BLEND"
            except Exception:
                pass
    m.diffuse_color = (*rgb, alpha)
    m.roughness = rough
    m.metallic = metal
    MATS[name] = m
    TILE[name] = tile
    return m


def ph_image(tid):
    p = os.path.join(PH, tid, tid + "_diff_2k.jpg")
    if os.path.exists(p):
        return bpy.data.images.load(p, check_existing=True)
    print("MISSING_TEXTURE", p)
    return None


print("TEXTURES ...")
IM_CLAD_LIGHT = tex_cladding("sutech_cladding_light", "#b8afa3")
IM_CLAD_MID = tex_cladding("sutech_cladding_mid", "#8e8f91", cols=2, row_m=1.0)
IM_CLAD_DARK = tex_cladding("sutech_cladding_dark", "#5c5f63", cols=4, row_m=1.0)
IM_TILE_L = tex_tiles("sutech_plaza_tiles_light", "#d9d7d2")
IM_TILE_D = tex_tiles("sutech_plaza_tiles_dark", "#6b6e72", var=0.02)
IM_LEAF = tex_foliage("sutech_foliage", "#5b8a34", "#1f3d16")
IM_BED = tex_foliage("sutech_flowerbed", "#4f7f2e", "#1c3813", flowers="#d01e28")
IM_SOIL = tex_soil("sutech_soil")
IM_SIGN = tex_main_sign()
IM_POLY = tex_poly_sign()
IM_FEATURE = tex_feature_wall()
BANNER_COLS = [("Purple", "#6a2a8e"), ("Blue", "#1b86d6"), ("Red", "#d72b35"), ("Pink", "#e0407e")]
IM_BANNERS = {n: tex_banner("sutech_banner_" + n.lower(), c) for n, c in BANNER_COLS}

M_CLAD_L = mat("SUTech_Cladding_LightGrey", lin("#b8afa3"), 0.75, image=IM_CLAD_LIGHT, tile=4.0)
M_CLAD_M = mat("SUTech_Cladding_Grey", lin("#8e8f91"), 0.7, image=IM_CLAD_MID, tile=4.0)
M_CLAD_D = mat("SUTech_Cladding_Charcoal", lin("#5c5f63"), 0.65, image=IM_CLAD_DARK, tile=4.0)
M_SLOT = mat("SUTech_Facade_Slot_Black", lin("#202225"), 0.5)
M_TEAL = mat("SUTech_Accent_Teal", lin("#14a9b9"), 0.35, 0.1)
M_GLASS_D = mat("SUTech_Glass_Dark", lin("#26313b"), 0.08, 0.6)
M_GLASS_C = mat("SUTech_Glass_Clear", lin("#a9c4cc"), 0.05, 0.0, alpha=0.28)
M_MULLION = mat("SUTech_Mullion_DarkGrey", lin("#2c2f33"), 0.4, 0.6)
M_ROOF = mat("SUTech_Roof_Concrete", lin("#9a9893"), 0.9, image=ph_image("concrete_floor_worn_001"), tile=6.0)
M_INT_WALL = mat("SUTech_Lobby_Wall_White", lin("#e6e3dd"), 0.8)
M_INT_CEIL = mat("SUTech_Lobby_Ceiling", lin("#f0efec"), 0.9)
M_INT_FLOOR = mat("SUTech_Lobby_Floor_Marble", lin("#d8d5cf"), 0.25, image=ph_image("marble_01"), tile=3.0)
M_DESK = mat("SUTech_Lobby_Desk_White", lin("#f2f2f0"), 0.35)
M_FEATURE = mat("SUTech_Lobby_FeatureWall_Stone", (1, 1, 1), 0.7, image=IM_FEATURE)
M_STONE = mat("SUTech_Lobby_Stone_Grey", lin("#bdbcb8"), 0.7)
M_SLAT = mat("SUTech_Lobby_WoodSlat_Warm", lin("#a8683a"), 0.55)
M_SLAT_BACK = mat("SUTech_Lobby_WoodSlat_Backing", lin("#3a2a1e"), 0.8)
M_CEIL_LIGHT = mat("SUTech_Ceiling_LightPanel_Emissive", lin("#fff4e0"), 0.4, emit=(1.0, 0.88, 0.70), emit_strength=2.5)
M_LAB_FLOOR = mat("SUTech_Lab_Floor_Vinyl", lin("#b9bbbd"), 0.45)
M_LAB_DESK = mat("SUTech_Lab_Desk_White", lin("#eeeeec"), 0.35)
M_LAB_DARK = mat("SUTech_Lab_Monitor_Black", lin("#121314"), 0.35, 0.3)
M_SCREEN = mat("SUTech_Lab_Monitor_Screen", lin("#0c1a10"), 0.15, emit=(0.25, 0.85, 0.35), emit_strength=0.8)
M_STOOL = mat("SUTech_Lab_Stool_Grey", lin("#4a4d52"), 0.5, 0.4)
M_WHITEBOARD = mat("SUTech_Lab_Whiteboard", lin("#f6f6f4"), 0.15)
M_SIGN = mat("SUTech_Sign_Main", (1, 1, 1), 0.5, image=IM_SIGN)
M_POLY = mat("SUTech_Sign_Polytechnic", (1, 1, 1), 0.6, image=IM_POLY)
M_TILE_L = mat("SUTech_Paving_Light", lin("#d9d7d2"), 0.75, image=IM_TILE_L, tile=4.8)
M_TILE_D = mat("SUTech_Paving_DarkBand", lin("#6b6e72"), 0.75, image=IM_TILE_D, tile=4.8)
M_KERB = mat("SUTech_Kerb_Concrete", lin("#b5b3ae"), 0.85, image=ph_image("concrete_floor_worn_001"), tile=3.0)
M_SOIL = mat("SUTech_Planter_Soil", lin("#5a4632"), 0.95, image=IM_SOIL, tile=2.0)
M_BED = mat("SUTech_FlowerBed_Foliage", lin("#4f7f2e"), 0.85, image=IM_BED, tile=1.5)
M_LEAF = mat("SUTech_Shrub_Foliage", lin("#4a7a2c"), 0.85, image=IM_LEAF, tile=1.5)
M_FLOWER = mat("SUTech_Flower_Red", lin("#d21f2a"), 0.6)
M_TRUNK = mat("SUTech_Topiary_Trunk", lin("#5a4430"), 0.9)
M_SAND = mat("SUTech_Ground_Sand", lin("#c9b48f"), 0.95, image=ph_image("sand_01"), tile=6.0)
M_GRAVEL = mat("SUTech_Ground_Gravel", lin("#b8a98e"), 0.95, image=ph_image("sandy_gravel_02"), tile=3.0)
M_METAL = mat("SUTech_Metal_Black", lin("#141516"), 0.45, 0.6)
M_POLE = mat("SUTech_FlagPole_Steel", lin("#3a3c3f"), 0.35, 0.8)
M_WOOD = mat("SUTech_Bench_Wood", lin("#8a5a32"), 0.6)
M_BENCH_C = mat("SUTech_Bench_Concrete", lin("#a8a6a1"), 0.85, image=ph_image("concrete_floor_worn_001"), tile=2.0)
M_LAMP = mat("SUTech_Lamp_Lens", lin("#f2f0e6"), 0.3)
M_BANNERS = {n: mat("SUTech_Banner_" + n, (1, 1, 1), 0.7, image=IM_BANNERS[n]) for n, _ in BANNER_COLS}


# ------------------------------------------------------------------ mesh builder
class MB:
    def __init__(self):
        self.bm = bmesh.new()
        self.uvl = self.bm.loops.layers.uv.new("UVMap")
        self.mats = []
        self.fixed_uv = set()

    def mi(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def face(self, pts, m, uv=None, out=None):
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.mi(m)
        if out is not None:
            f.normal_update()
            if f.normal.dot(Vector(out)) < 0:
                f.normal_flip()
        if uv is not None:
            for l, t in zip(f.loops, uv):
                l[self.uvl].uv = t
            self.fixed_uv.add(f)
        return f

    def boxmm(self, lo, hi, m, fm=None, skip=(), flip=False):
        """axis-aligned box from min/max corners; fm = {'+z': mat, ...} per side; skip = sides to omit"""
        x0, y0, z0 = (min(a, b) for a, b in zip(lo, hi))
        x1, y1, z1 = (max(a, b) for a, b in zip(lo, hi))
        F = {"-z": [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)],
             "+z": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
             "-y": [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
             "+y": [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)],
             "-x": [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)],
             "+x": [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]}
        out = []
        for k, pts in F.items():
            if k in skip:
                continue
            if flip:
                pts = pts[::-1]
            out.append(self.face(pts, (fm or {}).get(k, m)))
        return out

    def lathe(self, prof, segs, m, cap0=False, cap1=False, mtx=None, sx=1.0, sy=1.0):
        mtx = mtx if mtx is not None else Matrix.Identity(4)
        rings = []
        for r, z in prof:
            if r < 1e-7:
                rings.append([self.bm.verts.new(mtx @ Vector((0, 0, z)))])
            else:
                rings.append([self.bm.verts.new(mtx @ Vector((r * sx * math.cos(TAU * i / segs),
                                                               r * sy * math.sin(TAU * i / segs), z)))
                              for i in range(segs)])
        idx = self.mi(m)
        for A, B in zip(rings, rings[1:]):
            if len(A) == 1 and len(B) == 1:
                continue
            for i in range(segs):
                j = (i + 1) % segs
                vs = (A[0], B[j], B[i]) if len(A) == 1 else (A[i], A[j], B[0]) if len(B) == 1 else (A[i], A[j], B[j], B[i])
                self.bm.faces.new(vs).material_index = idx
        if cap0 and len(rings[0]) > 1:
            self.bm.faces.new(list(reversed(rings[0]))).material_index = idx
        if cap1 and len(rings[-1]) > 1:
            self.bm.faces.new(rings[-1]).material_index = idx

    def cyl(self, p0, p1, r, segs, m, caps=True, r1=None):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        rot = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        self.lathe([(r, 0), (r if r1 is None else r1, d.length)], segs, m, caps, caps, mtx=Matrix.Translation(p0) @ rot)

    def sphere(self, c, r, m, u=8, v=5, sz=1.0):
        prof = [(r * math.sin(math.pi * k / v), -r * math.cos(math.pi * k / v) * sz) for k in range(v + 1)]
        self.lathe(prof, u, m, mtx=Matrix.Translation(Vector(c)) @ Matrix.Rotation(random.uniform(0, TAU), 4, "Z"))

    def mark(self):
        return set(self.bm.verts)

    def transform_since(self, start, M):
        for v in self.bm.verts:
            if v not in start:
                v.co = M @ v.co

    def finish(self, name, parent=None):
        bm = self.bm
        bm.normal_update()
        # world-space box UVs (metres / tile size of the material) for every face without explicit UVs
        for f in bm.faces:
            if f in self.fixed_uv:
                continue
            n = f.normal
            ax = max(range(3), key=lambda i: abs(n[i]))
            t = TILE.get(self.mats[f.material_index].name, 1.0) if f.material_index < len(self.mats) else 1.0
            for l in f.loops:
                c = l.vert.co
                if ax == 2:
                    u, v = c.x, c.y
                elif ax == 0:
                    u, v = (c.y if n.x > 0 else -c.y), c.z
                else:
                    u, v = (-c.x if n.y > 0 else c.x), c.z
                l[self.uvl].uv = (u / t, v / t)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        if parent is not None:
            ob.parent = parent
        return ob


def empty(name, parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_size = 2
    scene.collection.objects.link(e)
    e.parent = parent
    return e


ROOT_E = empty("SUTech_Campus")

# ================================================================== 1. MAIN BUILDING
CY_FRONT = 28.0          # central block front
GLASS_Y = 30.5           # recessed curtain wall
WING_FRONT = 29.5        # wing pier front
WING_CORE = 30.3         # wing recessed bay wall
ROOF_C, ROOF_W = 15.0, 13.0
FH = 4.3                 # storey height
DX0, DZ0, DX1, DZ1 = -8.0, 15.0, 9.8, 1.6     # the diagonal cut: top-left -> bottom-right
SLOPE = (DZ0 - DZ1) / (DX1 - DX0)


def zdiag(x):
    return DZ1 + SLOPE * (DX1 - x)


def xdiag(z):
    return DX1 - (z - DZ1) / SLOPE


bld = MB()
glass = MB()
signs = MB()
lobby = MB()

# --- central block shell (front is the curtain wall)
bld.boxmm((-12, GLASS_Y, -0.1), (12, 47, ROOF_C), M_CLAD_M, fm={"+z": M_ROOF}, skip=("-y", "-z"))
for lo, hi in (((-12, 46.7, ROOF_C), (12, 47, ROOF_C + 0.5)), ((-12, GLASS_Y, ROOF_C), (-11.7, 47, ROOF_C + 0.5)),
               ((11.7, GLASS_Y, ROOF_C), (12, 47, ROOF_C + 0.5))):
    bld.boxmm(lo, hi, M_CLAD_M, skip=("-z",))
# --- light pier left of the entrance
bld.boxmm((-12, CY_FRONT, -0.1), (DX0, GLASS_Y, ROOF_C + 0.5), M_CLAD_L, skip=("-z", "+y"))
# --- diagonal-cut dark panel: prism from y 28 to the glass, front polygon split into a triangle + a rectangle
yb = GLASS_Y
A, Bt, E = (DX0, DZ0), (DX1, DZ0), (DX1, DZ1)
bld.face([(A[0], CY_FRONT, A[1]), (E[0], CY_FRONT, E[1]), (Bt[0], CY_FRONT, Bt[1])], M_CLAD_D, out=(0, -1, 0))
bld.boxmm((DX1, CY_FRONT, -0.1), (12, yb, ROOF_C + 0.5), M_CLAD_D, skip=("+y", "-z", "-x"))
bld.face([(DX1, CY_FRONT, -0.1), (DX1, yb, -0.1), (DX1, yb, DZ1), (DX1, CY_FRONT, DZ1)], M_CLAD_D, out=(-1, 0, 0))
# sloping soffit (the diagonal cut surface) + top of the triangle part (raised parapet)
bld.face([(A[0], CY_FRONT, A[1]), (A[0], yb, A[1]), (E[0], yb, E[1]), (E[0], CY_FRONT, E[1])], M_CLAD_D,
         out=(-SLOPE, 0, -1))
bld.face([(A[0], CY_FRONT, ROOF_C + 0.5), (DX1, CY_FRONT, ROOF_C + 0.5), (DX1, yb, ROOF_C + 0.5),
          (A[0], yb, ROOF_C + 0.5)], M_ROOF, out=(0, 0, 1))
bld.face([(A[0], CY_FRONT, DZ0), (DX1, CY_FRONT, DZ0), (DX1, CY_FRONT, ROOF_C + 0.5), (A[0], CY_FRONT, ROOF_C + 0.5)],
         M_CLAD_D, out=(0, -1, 0))
# --- vertical black slots on the dark panel (x, z0, z1) from the photo; clear of the cut and of the sign
SIGN_X0, SIGN_X1, SIGN_Z0, SIGN_Z1 = 4.4, 11.6, 11.9, 14.95
for x, z0, z1 in ((-1.3, 10.4, 14.2), (-0.45, 9.6, 14.2), (1.65, 11.2, 14.2), (2.5, 8.6, 14.2), (4.5, 8.3, 12.3),
                  (5.5, 5.6, 12.3), (7.5, 5.4, 8.6), (8.5, 4.2, 8.6)):
    z0 = max(z0, zdiag(x + 0.13) + 0.5)
    if SIGN_X0 - 0.3 < x < SIGN_X1:
        z1 = min(z1, SIGN_Z0 - 0.4)
    bld.boxmm((x - 0.12, CY_FRONT - 0.06, z0), (x + 0.12, CY_FRONT, z1), M_SLOT, skip=("+y",))
# --- rooftop slatted screen above the entrance block + solid plant box behind it
SCR_Y = 29.2
bld.boxmm((-9.5, SCR_Y + 0.25, ROOF_C + 0.5), (9.5, 36, ROOF_C + 1.6), M_SLOT, skip=("-z",))
for k in range(48):
    x = -9.4 + k * 0.4
    bld.boxmm((x, SCR_Y, ROOF_C + 0.5), (x + 0.12, SCR_Y + 0.12, ROOF_C + 1.75), M_CLAD_M, skip=("-z",))
bld.boxmm((-9.5, SCR_Y, ROOF_C + 1.75), (9.5, SCR_Y + 0.3, ROOF_C + 1.9), M_CLAD_M)
# --- teal canopy over the ground-floor glazing (runs into the diagonal)
bld.boxmm((-12.0, CY_FRONT - 0.6, 4.6), (xdiag(4.6) + 0.2, GLASS_Y, 4.95), M_TEAL)
# --- entrance portal (light grey frame) around the door opening x -6..-2
DOOR_X0, DOOR_X1, DOOR_H = -6.0, -2.0, 3.0
bld.boxmm((DOOR_X0 - 0.45, 29.7, 0), (DOOR_X0, GLASS_Y + 0.1, DOOR_H + 0.55), M_CLAD_L, skip=("-z",))
bld.boxmm((DOOR_X1, 29.7, 0), (DOOR_X1 + 0.45, GLASS_Y + 0.1, DOOR_H + 0.55), M_CLAD_L, skip=("-z",))
bld.boxmm((DOOR_X0, 29.7, DOOR_H), (DOOR_X1, GLASS_Y + 0.1, DOOR_H + 0.55), M_CLAD_L)

# --- curtain wall: glass cells below the diagonal, mullions
XS = [DX0 + 2.0 * i for i in range(11)]              # -8 .. 12
ZS = [0.0, DOOR_H, 4.6, 8.6]                     # 2-storey glazing; light wall above (photo)
for xa, xb in zip(XS, XS[1:]):
    if xa >= DX1:
        continue
    for za, zb in zip(ZS, ZS[1:]):
        if za >= zdiag(min(xb, DX1)):
            continue
        if DOOR_X0 <= xa and xb <= DOOR_X1 and zb <= DOOR_H:
            continue                                   # the walk-in door opening
        clear = xb <= 6.0 and zb <= 4.6
        glass.boxmm((xa, GLASS_Y - 0.03, za), (xb, GLASS_Y + 0.03, zb), M_GLASS_C if clear else M_GLASS_D,
                    skip=("-z", "+z", "-x", "+x") if clear else ("-z",))
for x in XS:
    if x > DX1:
        continue
    top = min(ZS[-1], zdiag(x))
    if DOOR_X0 < x < DOOR_X1:
        bld.boxmm((x - 0.05, GLASS_Y - 0.18, DOOR_H), (x + 0.05, GLASS_Y - 0.03, top), M_MULLION, skip=("+y",))
    else:
        bld.boxmm((x - 0.05, GLASS_Y - 0.18, 0), (x + 0.05, GLASS_Y - 0.03, top), M_MULLION, skip=("+y", "-z"))
for z in ZS[1:] + [0.0]:
    xe = min(DX1, xdiag(z))
    bld.boxmm((DX0, GLASS_Y - 0.16, z - 0.05 if z > 0 else 0), (xe, GLASS_Y - 0.03, z + 0.05 if z > 0 else 0.12),
              M_MULLION, skip=("+y",))
# recessed light-grey wall above the glazing, left of the diagonal (the part above the cut is inside the prism)
bld.face([(DX0, GLASS_Y, ZS[-1]), (xdiag(ZS[-1]), GLASS_Y, ZS[-1]), (xdiag(ZS[-1]), GLASS_Y, ROOF_C),
          (DX0, GLASS_Y, ROOF_C)], M_CLAD_L, out=(0, -1, 0))
# light-grey column between the pier and the glazing (photo), running down to the ground
bld.boxmm((DX0, GLASS_Y - 0.9, -0.1), (DX0 + 1.0, GLASS_Y, ZS[-1]), M_CLAD_L, skip=("-z", "+y"))

# --- wings (3 storeys, x 12..33 mirrored)
BAYS = [("pier", 1.4, M_CLAD_D), ("win", 2.8, None), ("pier", 3.6, M_CLAD_M), ("win", 2.8, None),
        ("pier", 3.6, M_CLAD_M), ("win", 2.8, None), ("pier", 4.0, M_CLAD_L)]
WX0 = 12.0
WX1 = WX0 + sum(w for _, w, _ in BAYS)


def X(s, a, b):
    return (min(s * a, s * b), max(s * a, s * b))


for s in (-1, 1):
    inner = "-x" if s > 0 else "+x"
    x0, x1 = X(s, WX0, WX1)
    bld.boxmm((x0, WING_CORE, -0.1), (x1, 45, ROOF_W), M_CLAD_M, fm={"+z": M_ROOF, "-y": M_CLAD_D},
              skip=("-z", inner))
    bld.boxmm((x0, WING_FRONT, ROOF_W - 0.1), (x1, WING_CORE, ROOF_W + 0.5), M_CLAD_M, skip=("+y",))    # cornice
    bld.boxmm((x0, 44.7, ROOF_W), (x1, 45, ROOF_W + 0.5), M_CLAD_M, skip=("-z",))
    ox0, ox1 = X(s, WX1 - 0.3, WX1)
    bld.boxmm((ox0, WING_CORE, ROOF_W), (ox1, 44.7, ROOF_W + 0.5), M_CLAD_M, skip=("-z",))
    a = WX0
    for kind, w, m in BAYS:
        b = a + w
        xa, xb = X(s, a, b)
        if kind == "pier":
            bld.boxmm((xa, WING_FRONT, -0.1), (xb, WING_CORE, ROOF_W - 0.1), m, skip=("+y", "-z"))
            if w > 3.0 and m is M_CLAD_M:            # narrow vertical window strips in the wide piers
                cx = s * (a + b) / 2
                for f in range(3):
                    z0 = f * FH
                    for off in (-0.65, 0.65):
                        glass.boxmm((cx + off - 0.16, WING_FRONT - 0.04, z0 + 0.8), (cx + off + 0.16, WING_FRONT, z0 + 3.5),
                                    M_GLASS_D, skip=("+y",))
        else:
            for f in range(3):
                z0 = f * FH
                ga, gb = X(s, a + 0.12, b - 0.12)
                glass.boxmm((ga, WING_CORE - 0.12, z0 + (0.0 if f == 0 else 0.45)), (gb, WING_CORE, z0 + 3.7),
                            M_GLASS_D, skip=("+y", "-z"))
                for t in (1 / 3, 2 / 3):              # vertical mullions
                    mx = s * (a + 0.12 + (w - 0.24) * t)
                    bld.boxmm((mx - 0.04, WING_CORE - 0.2, z0 + (0.0 if f == 0 else 0.45)), (mx + 0.04, WING_CORE - 0.12, z0 + 3.7),
                              M_MULLION, skip=("+y", "-z"))
                bld.boxmm((ga, WING_CORE - 0.2, z0 + 1.9), (gb, WING_CORE - 0.12, z0 + 1.98), M_MULLION, skip=("+y",))
                ta, tb = X(s, a - 0.05, b + 0.05)     # teal cap over each window
                bld.boxmm((ta, WING_FRONT - 0.35, z0 + 3.72), (tb, WING_CORE, z0 + 4.0), M_TEAL, skip=("+y",))
        a = b
    # tall teal fins framing the outer window bay
    for fx in (WX0 + 1.4 + 2.8 + 3.6 + 2.8 + 3.6, WX0 + 1.4 + 2.8 + 3.6 + 2.8 + 3.6 + 2.8):
        fa, fb = X(s, fx - 0.09, fx + 0.09)
        bld.boxmm((fa, WING_FRONT - 0.6, 0.6), (fb, WING_FRONT, ROOF_W + 0.7), M_TEAL, skip=("+y",))
    # fin + teal band where the wing meets the central block
    fa, fb = X(s, WX0 + 0.25, WX0 + 0.45)
    bld.boxmm((fa, WING_FRONT - 0.5, 0.0), (fb, WING_FRONT, ROOF_W - 0.1), M_TEAL, skip=("+y", "-z"))

# --- signs: SUTech plaque on the dark panel, "SUT Polytechnic of Egypt" plaque on the left wing end
SY = CY_FRONT - 0.1
signs.boxmm((SIGN_X0, SY, SIGN_Z0), (SIGN_X1, CY_FRONT, SIGN_Z1), M_SLOT, skip=("-y", "+y"))
signs.face([(SIGN_X0, SY, SIGN_Z0), (SIGN_X1, SY, SIGN_Z0), (SIGN_X1, SY, SIGN_Z1), (SIGN_X0, SY, SIGN_Z1)], M_SIGN,
           uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
PX0, PX1, PZ0, PZ1 = -WX1 + 0.4, -WX1 + 3.6, 5.6, 9.6
PY = WING_FRONT - 0.06
signs.boxmm((PX0, PY, PZ0), (PX1, WING_FRONT, PZ1), M_CLAD_L, skip=("-y", "+y"))
signs.face([(PX0, PY, PZ0), (PX1, PY, PZ0), (PX1, PY, PZ1), (PX0, PY, PZ1)], M_POLY, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])

# --- lobby: walk-in box behind the glass (inward-facing). Gallery photo: grey stone feature wall with the logo and
#     "ELSEWEDY UNIVERSITY OF TECHNOLOGY - POLYTECHNIC OF EGYPT -", warm wood slat wall beside it, light counter
LX0, LX1, LY0, LY1, LZ = DX0, 6.0, GLASS_Y, 40.5, 4.6
LAB_DOOR_Y0, LAB_DOOR_Y1, LAB_DOOR_H = 35.2, 36.8, 2.6
lobby.boxmm((LX0, LY0, 0.0), (LX1, LY1, LZ), M_INT_WALL, fm={"-z": M_INT_FLOOR, "+z": M_INT_CEIL},
            skip=("-y", "+x"), flip=True)
for (ya, yb_, za, zb) in ((LY0, LAB_DOOR_Y0, 0, LZ), (LAB_DOOR_Y1, LY1, 0, LZ), (LAB_DOOR_Y0, LAB_DOOR_Y1, LAB_DOOR_H, LZ)):
    lobby.face([(LX1, ya, za), (LX1, yb_, za), (LX1, yb_, zb), (LX1, ya, zb)], M_INT_WALL, out=(-1, 0, 0))
lobby.face([(DX0, CY_FRONT, 0.0), (12.0, CY_FRONT, 0.0), (12.0, GLASS_Y, 0.0), (DX0, GLASS_Y, 0.0)], M_INT_FLOOR,
           out=(0, 0, 1))                         # stone floor under the cut (entrance porch)
# feature wall (7.0 x 4.6 m grey stone panel, textured front)
FW0, FW1, FWY = -3.5, 3.5, LY1 - 0.3
lobby.boxmm((FW0, FWY, 0.0), (FW1, LY1, LZ), M_STONE, skip=("-y", "+y", "-z", "+z"))
lobby.face([(FW0, FWY, 0.0), (FW1, FWY, 0.0), (FW1, FWY, LZ), (FW0, FWY, LZ)], M_FEATURE,
           uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
# warm wood vertical slats left of the feature wall
lobby.face([(LX0, LY1 - 0.02, 0), (FW0, LY1 - 0.02, 0), (FW0, LY1 - 0.02, LZ), (LX0, LY1 - 0.02, LZ)], M_SLAT_BACK,
           out=(0, -1, 0))
x = LX0 + 0.08
while x + 0.07 < FW0 - 0.04:
    lobby.boxmm((x, LY1 - 0.14, 0.0), (x + 0.07, LY1 - 0.02, LZ), M_SLAT, skip=("+y", "-z", "+z"))
    x += 0.14
# light reception counter in front of the feature wall (white body, light top, thin teal line)
lobby.boxmm((-2.8, 37.3, 0), (2.8, 38.1, 1.05), M_DESK, skip=("-z",))
lobby.boxmm((-2.8, 37.28, 0.12), (2.8, 37.3, 0.16), M_TEAL, skip=("-z", "+y"))
lobby.boxmm((-2.9, 37.2, 1.05), (2.9, 38.2, 1.1), M_STONE)
lobby.boxmm((-2.4, 38.1, 0), (2.4, 38.7, 0.75), M_DESK, skip=("-z",))      # low staff desk behind
for cx in (-5.0, 3.0):                             # two round columns
    lobby.cyl((cx, 34.0, 0), (cx, 34.0, LZ), 0.3, 12, M_INT_WALL, caps=False)
# emissive ceiling light strips (point-light-friendly: Unity can drop point lights at the SUTech_LightMarker_* empties)
LIGHT_MARKERS = []
for y in (32.2, 34.8, 37.4, 39.6):
    lobby.face([(LX0 + 1.0, y - 0.12, LZ - 0.01), (LX1 - 1.0, y - 0.12, LZ - 0.01), (LX1 - 1.0, y + 0.12, LZ - 0.01),
                (LX0 + 1.0, y + 0.12, LZ - 0.01)], M_CEIL_LIGHT, out=(0, 0, -1))
    for x in (-4.5, 2.5):
        LIGHT_MARKERS.append(("Lobby", (x, y, LZ - 0.35)))

# --- computer lab off the lobby (x 6.25..11.8): white benches with monitors, stools, whiteboard
lab = MB()
KX0, KX1, KY0, KY1, KZ = 6.25, 11.8, 31.0, 46.6, 4.0
lab.boxmm((KX0, KY0, 0.0), (KX1, KY1, KZ), M_INT_WALL, fm={"-z": M_LAB_FLOOR, "+z": M_INT_CEIL}, skip=("-x",),
          flip=True)
for (ya, yb_, za, zb) in ((KY0, LAB_DOOR_Y0, 0, KZ), (LAB_DOOR_Y1, KY1, 0, KZ), (LAB_DOOR_Y0, LAB_DOOR_Y1, LAB_DOOR_H, KZ)):
    lab.face([(KX0, ya, za), (KX0, yb_, za), (KX0, yb_, zb), (KX0, ya, zb)], M_INT_WALL, out=(1, 0, 0))
# door reveal between lobby and lab
lab.face([(LX1, LAB_DOOR_Y0, 0), (KX0, LAB_DOOR_Y0, 0), (KX0, LAB_DOOR_Y0, LAB_DOOR_H), (LX1, LAB_DOOR_Y0, LAB_DOOR_H)],
         M_INT_WALL, out=(0, 1, 0))
lab.face([(LX1, LAB_DOOR_Y1, 0), (KX0, LAB_DOOR_Y1, 0), (KX0, LAB_DOOR_Y1, LAB_DOOR_H), (LX1, LAB_DOOR_Y1, LAB_DOOR_H)],
         M_INT_WALL, out=(0, -1, 0))
lab.face([(LX1, LAB_DOOR_Y0, LAB_DOOR_H), (KX0, LAB_DOOR_Y0, LAB_DOOR_H), (KX0, LAB_DOOR_Y1, LAB_DOOR_H),
          (LX1, LAB_DOOR_Y1, LAB_DOOR_H)], M_INT_WALL, out=(0, 0, -1))
lab.face([(LX1, LAB_DOOR_Y0, 0.001), (KX0, LAB_DOOR_Y0, 0.001), (KX0, LAB_DOOR_Y1, 0.001), (LX1, LAB_DOOR_Y1, 0.001)],
         M_LAB_FLOOR, out=(0, 0, 1))
lab.face([(KX0 + 0.02, KY0 + 0.6, 1.0), (KX0 + 0.02, KY0 + 0.6, 2.2), (KX0 + 0.02, KY0 + 3.6, 2.2),
          (KX0 + 0.02, KY0 + 3.6, 1.0)], M_TEAL, out=(1, 0, 0))                         # teal accent board
lab.boxmm((7.2, KY1 - 0.05, 1.0), (10.8, KY1 - 0.01, 2.3), M_WHITEBOARD, skip=("+y",))  # whiteboard


def monitor(x, y, face_dir):
    """monitor on a stand; face_dir = -1 (screen faces -x) or +1"""
    xs = x - face_dir * 0.03
    lab.boxmm((xs - 0.025, y - 0.28, 0.95), (xs + 0.025, y + 0.28, 1.28), M_LAB_DARK)
    lab.face([(xs + face_dir * 0.0251, y - 0.26, 0.97), (xs + face_dir * 0.0251, y + 0.26, 0.97),
              (xs + face_dir * 0.0251, y + 0.26, 1.26), (xs + face_dir * 0.0251, y - 0.26, 1.26)], M_SCREEN,
             out=(face_dir, 0, 0))
    lab.boxmm((xs - face_dir * 0.05 - 0.02, y - 0.03, 0.76), (xs - face_dir * 0.05 + 0.02, y + 0.03, 0.96), M_LAB_DARK)
    lab.boxmm((xs - face_dir * 0.05 - 0.1, y - 0.1, 0.76), (xs - face_dir * 0.05 + 0.1, y + 0.1, 0.775), M_LAB_DARK)
    kx = x + face_dir * 0.3
    lab.boxmm((kx - 0.08, y - 0.22, 0.76), (kx + 0.08, y + 0.22, 0.78), M_LAB_DARK)


def stool(x, y):
    lab.cyl((x, y, 0.0), (x, y, 0.03), 0.2, 8, M_STOOL)
    lab.cyl((x, y, 0.03), (x, y, 0.62), 0.03, 6, M_STOOL, caps=False)
    lab.cyl((x, y, 0.62), (x, y, 0.68), 0.18, 8, M_STOOL)


def lab_bench(x0, x1, y0, y1):
    lab.boxmm((x0, y0, 0.72), (x1, y1, 0.76), M_LAB_DESK)
    n = max(2, int((y1 - y0) / 3.0) + 1)
    for k in range(n):
        yy = y0 + 0.02 + k * (y1 - y0 - 0.06) / (n - 1)
        lab.boxmm((x0 + 0.05, yy, 0.0), (x1 - 0.05, yy + 0.04, 0.72), M_LAB_DESK, skip=("-z",))


lab_bench(11.0, KX1 - 0.02, 32.2, 46.0)                 # wall bench (screens face -x)
lab_bench(7.6, 8.9, 33.0, 45.4)                         # double-sided island
for k in range(11):
    y = 32.8 + k * 1.24
    monitor(11.5, y, -1)
    stool(10.45, y)
for k in range(10):
    y = 33.6 + k * 1.24
    monitor(8.2, y, -1)
    monitor(8.3, y, 1)
    stool(7.05, y)
    stool(9.4, y)
for y in (33.0, 36.5, 40.0, 43.5):
    for x in (7.6, 10.2):
        lab.face([(x - 0.15, y - 1.2, KZ - 0.01), (x + 0.15, y - 1.2, KZ - 0.01), (x + 0.15, y + 1.2, KZ - 0.01),
                  (x - 0.15, y + 1.2, KZ - 0.01)], M_CEIL_LIGHT, out=(0, 0, -1))
    LIGHT_MARKERS.append(("Lab", (9.0, y, KZ - 0.35)))

OB_BUILD = bld.finish("SUTech_MainBuilding", ROOT_E)
OB_GLASS = glass.finish("SUTech_MainBuilding_Glass", OB_BUILD)
OB_SIGNS = signs.finish("SUTech_MainBuilding_Signs", OB_BUILD)
OB_LOBBY = lobby.finish("SUTech_MainBuilding_Lobby", OB_BUILD)
OB_LAB = lab.finish("SUTech_MainBuilding_ComputerLab", OB_BUILD)
OB_MARKERS = empty("SUTech_LightMarkers", OB_BUILD)
for k, (room, p) in enumerate(LIGHT_MARKERS):
    e = empty("SUTech_LightMarker_%s_%02d" % (room, k + 1), OB_MARKERS)
    e.empty_display_type = "SPHERE"
    e.empty_display_size = 0.2
    e.location = p

# ================================================================== 2. PLAZA
PW, PD = 25.0, 20.0
plaza = MB()
plant = MB()
furn = MB()
flags = MB()


def is_band(x, y):
    if abs(x) > PW - 0.5 or y < -PD + 0.5:                       # border band
        return True
    if 5.5 < abs(x) < 6.0:                                       # walkway edges
        return True
    for k, yb in enumerate((-15.0, -8.0, -1.0, 6.0, 13.0)):      # dashed transverse bands
        if yb < y < yb + 0.5:
            segs = ((-23, -15), (-11, -3), (3, 11), (15, 23)) if k % 2 == 0 else ((-21, -13), (-9, 9), (13, 21))
            if any(a < x < b for a, b in segs):
                return True
    return False


CELL = 0.5
nx, ny = int(2 * PW / CELL), int(2 * PD / CELL)
for j in range(ny):
    y0 = -PD + j * CELL
    i = 0
    while i < nx:
        x0 = -PW + i * CELL
        band = is_band(x0 + CELL / 2, y0 + CELL / 2)
        k = i
        while k < nx and is_band(-PW + k * CELL + CELL / 2, y0 + CELL / 2) == band:
            k += 1
        x1 = -PW + k * CELL
        plaza.face([(x0, y0, 0), (x1, y0, 0), (x1, y0 + CELL, 0), (x0, y0 + CELL, 0)], M_TILE_D if band else M_TILE_L)
        i = k
# kerbs around the plaza
plaza.boxmm((-PW - 0.3, -PD - 0.3, -0.12), (PW + 0.3, -PD, 0.1), M_KERB, skip=("-z",))
for s in (-1, 1):
    plaza.boxmm((s * PW, -PD, -0.12), (s * (PW + 0.3), PD, 0.1), M_KERB, skip=("-z",))
# forecourt paving between fence and building + side kerbs
FC_X = 34.0
plaza.face([(-FC_X, PD, 0), (FC_X, PD, 0), (FC_X, GLASS_Y, 0), (-FC_X, GLASS_Y, 0)], M_TILE_L)
for s in (-1, 1):
    plaza.boxmm((s * PW, PD, -0.12), (s * (FC_X + 0.3), PD + 0.3, 0.1), M_KERB, skip=("-z",))
    plaza.boxmm((s * FC_X, PD, -0.12), (s * (FC_X + 0.3), 45, 0.1), M_KERB, skip=("-z",))
# forecourt dark bands leading to the door
for s in (-1, 1):
    plaza.face([(s * 6.0, PD + 0.3, 0.004), (s * 5.5, PD + 0.3, 0.004), (s * 5.5, CY_FRONT - 0.7, 0.004),
                (s * 6.0, CY_FRONT - 0.7, 0.004)], M_TILE_D, out=(0, 0, 1))


def planter(x0, y0, x1, y1, h, top, kerb=0.22):
    plaza.boxmm((x0, y0, -0.05), (x1, y0 + kerb, h), M_KERB, skip=("-z",))
    plaza.boxmm((x0, y1 - kerb, -0.05), (x1, y1, h), M_KERB, skip=("-z",))
    plaza.boxmm((x0, y0 + kerb, -0.05), (x0 + kerb, y1 - kerb, h), M_KERB, skip=("-z", "-y", "+y"))
    plaza.boxmm((x1 - kerb, y0 + kerb, -0.05), (x1, y1 - kerb, h), M_KERB, skip=("-z", "-y", "+y"))
    zt = h - 0.06
    plaza.face([(x0 + kerb, y0 + kerb, zt), (x1 - kerb, y0 + kerb, zt), (x1 - kerb, y1 - kerb, zt),
                (x0 + kerb, y1 - kerb, zt)], top, out=(0, 0, 1))
    return (x0 + kerb, y0 + kerb, x1 - kerb, y1 - kerb, zt)


def flowers(area, spacing=0.32, cover=1.0):
    x0, y0, x1, y1, z = area
    nx_, ny_ = int((x1 - x0) / spacing), int((y1 - y0) / spacing)
    for i in range(nx_):
        for j in range(ny_):
            if random.random() > cover:
                continue
            cx = x0 + (i + 0.5) * spacing + random.uniform(-0.08, 0.08)
            cy = y0 + (j + 0.5) * spacing + random.uniform(-0.08, 0.08)
            r = random.uniform(0.11, 0.17)
            h = random.uniform(0.12, 0.22)
            a = random.uniform(0, TAU)
            base = [(cx + r * math.cos(a + k * TAU / 4), cy + r * math.sin(a + k * TAU / 4), z - 0.02) for k in range(4)]
            top = (cx, cy, z + h)
            for k in range(4):
                plant.face([base[k], base[(k + 1) % 4], top], M_FLOWER, out=(0, 0, 1))


def shrub(x, y, z, r, sz=0.8):
    plant.sphere((x, y, z + r * sz * 0.7), r, M_LEAF, u=8, v=5, sz=sz)


# red flower beds either side of the gate walk (near the fence)
for s in (-1, 1):
    bx0, bx1 = X(s, 8.2, 18.2)
    area = planter(bx0, 14.6, bx1, 18.6, 0.35, M_BED)
    flowers(area, cover=0.85)
    for k in range(4):
        shrub(s * (9.6 + k * 2.7), 17.6, area[4], 0.55)
# central planter on the plaza axis (palm + shrubs + topiary)
area = planter(-1.7, -13.0, 1.7, -3.0, 0.45, M_SOIL)
flowers((area[0], area[1], area[2], area[1] + 1.6, area[4]), cover=0.9)
flowers((area[0], area[3] - 1.6, area[2], area[3], area[4]), cover=0.9)
for (x, y, r) in ((-0.7, -10.6, 0.55), (0.8, -10.2, 0.5), (-0.6, -5.8, 0.6), (0.7, -6.4, 0.5)):
    shrub(x, y, area[4], r)
for (x, y) in ((0.6, -11.4), (-0.4, -4.9)):
    plant.cyl((x, y, area[4]), (x, y, area[4] + 1.1), 0.06, 6, M_TRUNK, caps=False)
    plant.sphere((x, y, area[4] + 1.45), 0.55, M_LEAF, u=8, v=6, sz=1.0)
# side palm planters
PALM_SPOTS = [(0.0, -8.0)]
for s in (-1, 1):
    for y in (-14.0, -2.0, 10.0):
        a = planter(s * 21 - 1.3, y - 1.3, s * 21 + 1.3, y + 1.3, 0.45, M_SOIL)
        PALM_SPOTS.append((s * 21.0, y))
        for k in range(3):
            ang = k * TAU / 3 + 0.4
            shrub(s * 21 + 0.7 * math.cos(ang), y + 0.7 * math.sin(ang), a[4], 0.35)
# forecourt planters along the building (inside the fence): hedge on the fence side, shrubs, red flowers, palms
for s in (-1, 1):
    xa, xb = X(s, 8.0, 31.5)
    a = planter(xa, 21.4, xb, 26.6, 0.4, M_BED)
    plant.boxmm((a[0] + 0.1, a[1] + 0.05, a[4]), (a[2] - 0.1, a[1] + 0.75, a[4] + 0.85), M_LEAF, skip=("-z",))
    flowers((a[0], a[1] + 0.9, a[2], a[1] + 2.0, a[4]), spacing=0.36, cover=0.8)
    for k in range(7):
        shrub(s * (9.6 + k * 3.2), 25.2 + random.uniform(-0.3, 0.3), a[4], random.uniform(0.45, 0.7))
    PALM_SPOTS.append((s * 11.5, 24.0))
# hedges along the inside of the side fence returns
for s in (-1, 1):
    xa, xb = X(s, 32.6, 33.6)
    plant.boxmm((xa, 21.0, 0), (xb, 29.0, 0.9), M_LEAF, skip=("-z",))

# --- benches (concrete pedestals + wooden slats), lamps
def bench(x, y, rot):
    st = furn.mark()
    for py in (-0.75, 0.75):
        furn.boxmm((-0.22, py - 0.18, 0), (0.22, py + 0.18, 0.40), M_BENCH_C, skip=("-z",))
    for k in range(5):
        sx = -0.24 + k * 0.12
        furn.boxmm((sx - 0.045, -1.0, 0.40), (sx + 0.045, 1.0, 0.45), M_WOOD)
    furn.transform_since(st, Matrix.Translation((x, y, 0)) @ Matrix.Rotation(rot, 4, "Z"))


def lamp(x, y, s):
    furn.cyl((x, y, 0), (x, y, 0.15), 0.16, 10, M_METAL)
    furn.cyl((x, y, 0.15), (x, y, 5.2), 0.075, 10, M_METAL, r1=0.055)
    furn.boxmm((x - s * 0.05, y - 0.1, 5.05), (x - s * 0.75, y + 0.1, 5.2), M_METAL)
    furn.boxmm((x - s * 0.15, y - 0.09, 5.0), (x - s * 0.7, y + 0.09, 5.05), M_LAMP)


for s in (-1, 1):
    for y in (-12.0, -1.5, 9.0):
        bench(s * 10.5, y, 0.0)
    for y in (-16.0, -4.5, 7.0):
        lamp(s * 13.5, y, s)
    furn.cyl((s * 9.0, 12.0, 0), (s * 9.0, 12.0, 0.9), 0.25, 10, M_METAL)            # bin

OB_PLAZA = plaza.finish("SUTech_Plaza", ROOT_E)
OB_PLANT = plant.finish("SUTech_Plaza_Planting", OB_PLAZA)
OB_FURN = furn.finish("SUTech_Plaza_Furniture", OB_PLAZA)

# --- banner flags (purple, blue, red, pink) on poles along the walkway
names = [n for n, _ in BANNER_COLS]
pi = 0
for y in (-13.0, -6.0, 1.0, 8.0, 15.0):
    for s in (-1, 1):
        x = s * 7.0
        col = names[pi % 4]
        pi += 1
        flags.cyl((x, y, 0), (x, y, 0.12), 0.18, 10, M_POLE)
        flags.cyl((x, y, 0.12), (x, y, 6.8), 0.065, 10, M_POLE, r1=0.05)
        flags.sphere((x, y, 6.83), 0.08, M_POLE, u=8, v=4)
        bx0, bx1 = X(s, 7.12, 7.92)
        for z in (3.25, 6.45):
            flags.cyl((x, y, z), (x + s * 0.92, y, z), 0.02, 6, M_POLE)
        z0, z1 = 3.3, 6.4
        yy = y - 0.01
        flags.face([(bx0, yy, z0), (bx1, yy, z0), (bx1, yy, z1), (bx0, yy, z1)], M_BANNERS[col],
                   uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
                   out=(0, -1, 0))
        flags.face([(bx1, yy + 0.02, z0), (bx0, yy + 0.02, z0), (bx0, yy + 0.02, z1), (bx1, yy + 0.02, z1)],
                   M_BANNERS[col], uv=[(0, 0), (1, 0), (1, 1), (0, 1)],
                   out=(0, 1, 0))
OB_FLAGS = flags.finish("SUTech_Flags", ROOT_E)

# ================================================================== 3. FENCE
fence = MB()
FY = PD + 0.5


def fence_run(a0, a1, c, axis):
    """black bar fence on a low concrete plinth between grey pillars; axis 'x' -> runs along x at y=c"""
    def P(a, cc, z):
        return (a, cc, z) if axis == "x" else (cc, a, z)

    def BX(a0_, c0, z0, a1_, c1, z1, m, skip=()):
        fence.boxmm(P(a0_, c0, z0), P(a1_, c1, z1), m, skip=skip)

    L = a1 - a0
    BX(a0, c - 0.18, -0.1, a1, c + 0.18, 0.45, M_KERB, skip=("-z",))
    n = max(1, math.ceil(abs(L) / 6.0))
    pts = [a0 + L * i / n for i in range(n + 1)]
    for p in pts:
        BX(p - 0.25, c - 0.25, 0.0, p + 0.25, c + 0.25, 2.5, M_CLAD_M, skip=("-z",))
        BX(p - 0.3, c - 0.3, 2.5, p + 0.3, c + 0.3, 2.6, M_CLAD_D)
    for p, q in zip(pts, pts[1:]):
        lo, hi = min(p, q) + 0.25, max(p, q) - 0.25
        for z in (0.62, 2.22):
            BX(lo, c - 0.025, z, hi, c + 0.025, z + 0.05, M_METAL)
        nb = int((hi - lo) / 0.13)
        for k in range(nb):
            b = lo + (k + 0.5) * (hi - lo) / nb
            BX(b - 0.0125, c - 0.0125, 0.45, b + 0.0125, c + 0.0125, 2.38, M_METAL, skip=("-z",))


GATE = 4.0
for s in (-1, 1):
    fence_run(s * (GATE + 0.8), s * FC_X, FY, "x")
    fence_run(FY, 31.0, s * FC_X, "y")
    xa, xb = X(s, WX1 - 0.1, FC_X)
    fence_run(xa, xb, 31.0, "x")
    # gate pillars
    ga, gb = X(s, GATE, GATE + 0.8)
    fence.boxmm((ga, FY - 0.4, -0.1), (gb, FY + 0.4, 2.9), M_CLAD_M, skip=("-z",))
    fence.boxmm((ga - 0.05, FY - 0.45, 2.9), (gb + 0.05, FY + 0.45, 3.0), M_CLAD_D)
    # gate leaf (4 m) swung open into the forecourt, lying along +y at x = +-3.95
    gx = s * (GATE - 0.06)
    g0, g1 = FY + 0.45, FY + 0.45 + 3.9
    for z in (0.12, 1.2, 2.25):
        fence.boxmm((gx - 0.03, g0, z), (gx + 0.03, g1, z + 0.06), M_METAL)
    for yy in (g0, g1 - 0.06):
        fence.boxmm((gx - 0.03, yy, 0.05), (gx + 0.03, yy + 0.06, 2.35), M_METAL)
    nb = int((g1 - g0) / 0.13)
    for k in range(1, nb):
        yy = g0 + k * (g1 - g0) / nb
        fence.boxmm((gx - 0.0125, yy - 0.0125, 0.12), (gx + 0.0125, yy + 0.0125, 2.31), M_METAL, skip=("-z", "+z"))
    fence.cyl((gx, g1 - 0.03, 0.0), (gx, g1 - 0.03, 0.05), 0.06, 8, M_METAL)          # wheel
OB_FENCE = fence.finish("SUTech_Fence", ROOT_E)

# ================================================================== ground
ground = MB()
G = 110.0
ground.face([(-G, -G, -0.05), (G, -G, -0.05), (G, G, -0.05), (-G, G, -0.05)], M_SAND, out=(0, 0, 1))
OB_GROUND = ground.finish("SUTech_Ground", ROOT_E)

# ================================================================== palms (DatePalm.glb instances, CC BY)
OB_PALMS = empty("SUTech_Palms", ROOT_E)
palm_objs = []
before = set(bpy.data.objects)
try:
    bpy.ops.import_scene.gltf(filepath=PALM_GLB)
    imported = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
except Exception as e:
    print("PALM_IMPORT_FAILED", e)
    imported = []
if imported:
    src = imported[0]
    src_me = src.data
    src_me.name = "SUTech_DatePalm_Mesh"
    zmin = min(v.co.z for v in src_me.vertices)
    for o in [o for o in bpy.data.objects if o not in before]:
        bpy.data.objects.remove(o, do_unlink=True)
    for k, (x, y) in enumerate(PALM_SPOTS):
        ob = bpy.data.objects.new("SUTech_Palm_%02d" % (k + 1), src_me)
        scene.collection.objects.link(ob)
        ob.parent = OB_PALMS
        sc = random.uniform(0.55, 0.66)
        ob.location = (x, y, 0.3 - zmin * sc)          # planted in the planter soil (top ~0.34-0.39 m)
        ob.rotation_euler = (0, 0, random.uniform(0, TAU))
        ob.scale = (sc, sc, sc)
        palm_objs.append(ob)
else:   # fallback: simple low-poly palms
    pm = MB()
    M_PT = mat("SUTech_Palm_Trunk", lin("#7a6046"), 0.9)
    M_PF = mat("SUTech_Palm_Frond", lin("#3f6b26"), 0.7)
    for (x, y) in PALM_SPOTS:
        pm.cyl((x, y, 0.4), (x, y, 7.0), 0.22, 8, M_PT, r1=0.17)
        for k in range(9):
            a = k * TAU / 9
            d = Vector((math.cos(a), math.sin(a), 0))
            t = Vector((-d.y, d.x, 0))
            p0 = Vector((x, y, 7.0))
            p1 = p0 + d * 2.6 + Vector((0, 0, 0.3))
            p2 = p0 + d * 3.6 - Vector((0, 0, 1.0))
            pm.face([p0 - t * 0.1, p1 - t * 0.45, p2, p1 + t * 0.45, p0 + t * 0.1], M_PF, out=(0, 0, 1))
    palm_objs.append(pm.finish("SUTech_Palm_LowPoly", OB_PALMS))

# ================================================================== stats
PARTS = [OB_BUILD, OB_GLASS, OB_SIGNS, OB_LOBBY, OB_LAB, OB_PLAZA, OB_PLANT, OB_FURN, OB_FENCE, OB_FLAGS, OB_GROUND] + palm_objs
stats = {}
total = 0
for ob in PARTS:
    n = len(ob.data.polygons)
    ob.data.calc_loop_triangles()
    stats[ob.name] = {"faces": n, "tris": len(ob.data.loop_triangles)}
    total += n
stats["_palms_total_faces"] = sum(len(o.data.polygons) for o in palm_objs)
stats["_TOTAL_faces"] = total
if total > FACE_BUDGET:
    print("BUDGET_EXCEEDED", total, FACE_BUDGET)

# ================================================================== save + export
os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
fsync(OUT_BLEND)
OUTPUTS.append(OUT_BLEND)
print("SAVED_BLEND", OUT_BLEND)

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
bpy.ops.object.select_all(action="DESELECT")
campus = [ROOT_E] + list(ROOT_E.children_recursive)
for ob in campus:
    ob.select_set(True)
bpy.context.view_layer.objects.active = ROOT_E
bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB", use_selection=True, export_apply=True,
                          export_lights=False, export_cameras=False)
fsync(OUT_GLB)
OUTPUTS.append(OUT_GLB)
print("EXPORTED_GLB", OUT_GLB)

# ================================================================== preview render (Cycles CPU)
world = bpy.data.worlds.new("ClearSky")
scene.world = world
try:
    world.use_nodes = True
except Exception:
    pass
bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
bg.inputs["Color"].default_value = (0.30, 0.52, 0.92, 1)
bg.inputs["Strength"].default_value = 0.85
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
sun.data.energy = 3.6
sun.data.color = (1.0, 0.95, 0.86)
sun.data.angle = math.radians(1.5)
sun.rotation_euler = (math.radians(48), 0, math.radians(32))
scene.collection.objects.link(sun)
cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
scene.collection.objects.link(cam)
cam.location = (0.0, -37.0, 9.0)
target = Vector((0.0, 25.0, 6.0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 30
cam.data.clip_end = 500
scene.camera = cam
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.cycles.transparent_max_bounces = 16
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"
# preview-only warm point lights at the light markers (not exported: export_lights=False, created after export)
for k, (room, p) in enumerate(LIGHT_MARKERS):
    L = bpy.data.objects.new("PreviewLight_%02d" % k, bpy.data.lights.new("PreviewLight_%02d" % k, "POINT"))
    L.data.energy = 45 if room == "Lobby" else 60
    L.data.color = (1.0, 0.9, 0.76)
    L.data.shadow_soft_size = 0.4
    L.location = p
    scene.collection.objects.link(L)


def render_to(path):
    scene.render.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
        fsync(path)
        OUTPUTS.append(path)
        print("PREVIEW", path)
    except Exception as e:
        print("PREVIEW_FAILED", path, e)


render_to(PREVIEW)
# lobby preview: from the entrance side looking at the feature wall, wood slats and counter
cam.location = (0.6, 31.0, 1.65)
target = Vector((-1.6, 40.5, 2.0))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 17
render_to(PREVIEW_LOBBY)

# ================================================================== verify outputs
MAGIC = {".glb": [b"glTF"], ".png": [b"\x89PNG"], ".blend": [b"BLENDER", b"\x28\xb5\x2f\xfd"]}
ok = True
report = {}
for p in OUTPUTS:
    try:
        fsync(p)
        with open(p, "rb") as fh:
            head = fh.read(8)
        size = os.path.getsize(p)
        good = size > 0 and any(head.startswith(mg) for mg in MAGIC[os.path.splitext(p)[1]])
        info = {"bytes": size, "header_ok": good}
        if p.endswith(".glb") and good:
            with open(p, "rb") as fh:
                data = fh.read()
            jlen = struct.unpack_from("<I", data, 12)[0]
            gj = json.loads(data[20:20 + jlen])
            info["meshes"] = len(gj.get("meshes", []))
            info["nodes"] = len(gj.get("nodes", []))
            info["materials"] = len(gj.get("materials", []))
            info["images"] = len(gj.get("images", []))
            info["blend_mats"] = sorted(m["name"] for m in gj.get("materials", []) if m.get("alphaMode") == "BLEND")
        report[os.path.basename(p)] = info
        ok &= good
    except Exception as e:
        report[os.path.basename(p)] = {"error": str(e)}
        ok = False
print("STATS_JSON", json.dumps(stats))
print("FILES_JSON", json.dumps(report))
print("ALL_OK", ok)
