"""Hot-air balloons for Luxor's sunrise (our own models, no licence limits).

Run: blender --background --factory-startup --python blender_build_balloons.py
Builds 4 balloons with procedurally painted envelopes, exports each to
Assets/_Project/Art/Luxor/Balloons/Balloon_<Style>.glb and renders Blender/preview_balloons.png.
Each balloon: root empty -> Envelope, Basket, Rigging (burner frame + cables), Flame (emissive, separate so the
game can turn the burner on/off). Real size: envelope ~17 m wide, total ~24 m tall; basket at the origin.
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix

ROOT = r"G:\GTA Egypt"
OUT = os.path.join(ROOT, r"HeroesOfEgypt\Assets\_Project\Art\Luxor\Balloons")
TEXDIR = os.path.join(ROOT, r"Blender\balloon_textures")
os.makedirs(OUT, exist_ok=True); os.makedirs(TEXDIR, exist_ok=True)

GORES = 24            # vertical panels
ROWS = 48             # rings from throat to crown
TEX_W, TEX_H = 512, 1024
REPEAT = 6            # pattern repeats around the envelope

# ---------------------------------------------------------------- patterns (numpy, u across, v up)
def hexc(h):
    h = h.lstrip("#"); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def canvas():
    v = (np.arange(TEX_H, dtype=np.float32) + 0.5)[:, None] / TEX_H   # 0 bottom .. 1 top
    u = (np.arange(TEX_W, dtype=np.float32) + 0.5)[None, :] / TEX_W
    return np.broadcast_to(u, (TEX_H, TEX_W)).copy(), np.broadcast_to(v, (TEX_H, TEX_W)).copy()


def bands(v, cols, edges):
    """Horizontal stripes: edges are v positions where the colour changes."""
    img = np.zeros(v.shape + (3,), np.float32)
    idx = np.searchsorted(np.array(edges), v)
    for i, c in enumerate(cols):
        img[idx == i] = hexc(c)
    return img


def zigzag(u, v, centre, amp, freq, width):
    tri = np.abs((u * freq) % 1.0 - 0.5) * 2.0           # 0..1 triangle wave
    return np.abs(v - (centre + (tri - 0.5) * amp)) < width / 2


def pattern_nubian():
    u, v = canvas()
    cols = ["#2f7d3a", "#f29f1b", "#ffd23f", "#e4572e", "#f29f1b", "#3bb3c3", "#ffd23f", "#e4572e",
            "#2f7d3a", "#f29f1b", "#3bb3c3", "#ffd23f", "#e4572e", "#2f7d3a"]
    edges = np.linspace(0, 1, len(cols) + 1)[1:-1]
    img = bands(v, cols, edges)
    fine = (np.floor(v * 160) % 2 == 0) & (v < 0.55)                          # thin pinstripes in the lower half
    img[fine] = img[fine] * 0.82
    img[zigzag(u, v, 0.72, 0.12, 2.0, 0.07)] = hexc("#3bb3c3")                 # the bold turquoise zigzag belt
    img[zigzag(u, v, 0.72, 0.12, 2.0, 0.018)] = hexc("#ffffff")
    img[np.abs(v - 0.86) < 0.012] = hexc("#ffffff")
    return img


def pattern_chevron():
    u, v = canvas()
    tri = np.abs((u * 2.0) % 1.0 - 0.5)                                       # V shape across each repeat
    k = np.floor((v + tri * 0.35) * 14).astype(int)
    pal = [hexc(c) for c in ("#7b2d8b", "#e83e8c", "#ffcc33", "#a03ca8", "#ff6fb5", "#5b1f6b")]
    img = np.zeros(v.shape + (3,), np.float32)
    for i, c in enumerate(pal):
        img[k % len(pal) == i] = c
    img[v < 0.06] = hexc("#5b1f6b")
    return img


def pattern_khayamiya():
    u, v = canvas()
    gx, gy = (u * 2.0) % 1.0, (v * 9.0) % 1.0                                 # cells: 2 across, 9 up per repeat
    d = np.abs(gx - 0.5) + np.abs(gy - 0.5)                                    # diamond distance
    step = np.floor(d * 6) / 6                                                 # stepped (pixel-art) diamonds
    img = np.zeros(v.shape + (3,), np.float32)
    img[:] = hexc("#c2187a")
    img[step < 0.5] = hexc("#7fd6d2")
    img[step < 0.34] = hexc("#e94fa0")
    img[step < 0.17] = hexc("#ffe066")
    row = np.floor(v * 9).astype(int)
    img[(row % 2 == 1) & (step >= 0.5)] = hexc("#8e1d6f")
    return img


def pattern_egypt():
    u, v = canvas()
    img = np.zeros(v.shape + (3,), np.float32)
    img[:] = hexc("#e8b04b")                                                   # desert gold
    img[v > 0.82] = hexc("#1d4e89")                                            # night-blue crown
    waves = np.abs(v - (0.30 + 0.025 * np.sin(u * 2 * np.pi * 3))) < 0.03      # the Nile
    img[waves] = hexc("#2bb3b1")
    img[np.abs(v - (0.38 + 0.02 * np.sin(u * 2 * np.pi * 3 + 1))) < 0.012] = hexc("#2bb3b1")
    # a belt of pyramids
    pu = (u * 4.0) % 1.0
    base, top = 0.52, 0.68
    inside = (v > base) & (v < top) & (np.abs(pu - 0.5) < (top - v) / (top - base) * 0.45)
    img[inside] = hexc("#c98a2e")
    img[inside & (pu > 0.5)] = hexc("#a96f1f")                                 # shaded face
    img[np.abs(v - 0.50) < 0.01] = hexc("#1d4e89")
    img[np.abs(v - 0.80) < 0.01] = hexc("#ffffff")
    stars = (v > 0.85) & (((u * 40).astype(int) * 7 + (v * 30).astype(int) * 13) % 37 == 0)
    img[stars] = hexc("#ffffff")
    return img


STYLES = {"Nubian": pattern_nubian, "Chevron": pattern_chevron, "Khayamiya": pattern_khayamiya, "Egypt": pattern_egypt}


def save_png(name, img):
    im = bpy.data.images.new(name, TEX_W, TEX_H, alpha=False)
    rgba = np.ones((TEX_H, TEX_W, 4), np.float32); rgba[:, :, :3] = np.clip(img, 0, 1)
    im.pixels.foreach_set(rgba.ravel())
    path = os.path.join(TEXDIR, name + ".png")
    im.filepath_raw = path; im.file_format = "PNG"; im.save()
    with open(path, "r+b") as fh:
        fh.flush(); os.fsync(fh.fileno())
    im.filepath = path
    return im


# ---------------------------------------------------------------- materials
def mat(name, rgb=(1, 1, 1), rough=0.6, metal=0.0, image=None, emit=None, emit_strength=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if image is not None:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = image
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = emit_strength
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    m.diffuse_color = (*rgb, 1)
    return m


def new_obj(name, bm, mats, parent):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    ob.parent = parent
    for p in me.polygons: p.use_smooth = True
    return ob


# ---------------------------------------------------------------- geometry
BASKET_H, THROAT_Z, ENV_H = 1.1, 4.6, 19.5


def envelope_radius(t):
    """Balloon profile (upside-down teardrop): t=0 at the throat (bottom opening) .. 1 at the crown."""
    EQ = 0.58                          # height fraction of the widest point
    R = 8.6
    if t < EQ:                         # full, convex lower body from the throat to the equator
        s = t / EQ
        return 1.7 + (R - 1.7) * math.sin(s * math.pi / 2) ** 0.85
    s = (t - EQ) / (1.0 - EQ)          # round dome: a squashed half-sphere on top
    return R * math.sqrt(max(0.0, 1.0 - s * s)) + 0.001


def build_envelope(parent, material):
    bm = bmesh.new(); uv = bm.loops.layers.uv.new()
    rings = []
    for r in range(ROWS + 1):
        t = r / ROWS
        z = THROAT_Z + t * ENV_H
        ring = []
        for g in range(GORES * 4):     # 4 subdivisions per gore so each gore bulges
            a = 2 * math.pi * g / (GORES * 4)
            bulge = 1.0 + 0.035 * math.sin(math.pi * (g % 4) / 4)
            rad = envelope_radius(t) * bulge
            ring.append(bm.verts.new((rad * math.cos(a), rad * math.sin(a), z)))
        rings.append(ring)
    n = GORES * 4
    for r in range(ROWS):
        for g in range(n):
            a, b = rings[r][g], rings[r][(g + 1) % n]
            c, d = rings[r + 1][(g + 1) % n], rings[r + 1][g]
            f = bm.faces.new((a, b, c, d))
            u0, u1 = g / n * REPEAT, (g + 1) / n * REPEAT
            v0, v1 = r / ROWS, (r + 1) / ROWS
            for loop, (uu, vv) in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                loop[uv].uv = (uu, vv)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return new_obj("Envelope", bm, [material], parent)


def box(bm, cx, cy, z0, sx, sy, sz):
    m = Matrix.Translation((cx, cy, z0 + sz / 2)) @ Matrix.Diagonal((sx, sy, sz, 1))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def cylinder(bm, p0, p1, radius, segs=8):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    m = Matrix.Translation((p0 + p1) / 2) @ rot
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=radius, radius2=radius, depth=d.length, matrix=m)


def build_balloon(style, pattern_fn, x_offset):
    root = bpy.data.objects.new(f"Balloon_{style}", None); bpy.context.scene.collection.objects.link(root)
    root.location = (x_offset, 0, 0)
    tex = save_png(f"Balloon_{style}_envelope", pattern_fn())
    env_mat = mat(f"Envelope_{style}", image=tex, rough=0.55)
    build_envelope(root, env_mat)

    wicker = mat("Wicker", (0.45, 0.30, 0.16), rough=0.9)
    leather = mat("LeatherRim", (0.18, 0.11, 0.06), rough=0.7)
    steel = mat("BurnerSteel", (0.75, 0.75, 0.78), rough=0.3, metal=1.0)
    rope = mat("Rope", (0.85, 0.82, 0.74), rough=0.8)
    flame = mat("Flame", (1.0, 0.55, 0.15), rough=1.0, emit=(1.0, 0.5, 0.1), emit_strength=25.0, alpha=0.85)

    # basket: walls with a padded rim and a floor
    bm = bmesh.new()
    s, h, w = 1.45, BASKET_H, 0.06
    box(bm, 0, 0, 0, s, s, 0.08)                                     # floor
    for sx, sy, cx, cy in ((s, w, 0, s / 2), (s, w, 0, -s / 2), (w, s, s / 2, 0), (w, s, -s / 2, 0)):
        box(bm, cx, cy, 0, sx, sy, h)
    basket = new_obj("Basket", bm, [wicker], root)
    bm = bmesh.new()
    for sx, sy, cx, cy in ((s + 0.1, 0.14, 0, s / 2), (s + 0.1, 0.14, 0, -s / 2), (0.14, s + 0.1, s / 2, 0), (0.14, s + 0.1, -s / 2, 0)):
        box(bm, cx, cy, h - 0.06, sx, sy, 0.12)
    new_obj("BasketRim", bm, [leather], root)

    # rigging: burner frame poles, burner, cables from basket corners to the throat ring
    bm = bmesh.new()
    burner_z = 3.0
    corners = [(sx * s / 2, sy * s / 2) for sx in (-1, 1) for sy in (-1, 1)]
    for (cx, cy) in corners:
        cylinder(bm, (cx * 0.95, cy * 0.95, h), (cx * 0.35, cy * 0.35, burner_z - 0.1), 0.025)
    rig = new_obj("Rigging", bm, [steel], root)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.32, radius2=0.26, depth=0.45,
                          matrix=Matrix.Translation((0, 0, burner_z)))
    new_obj("Burner", bm, [steel], root)
    bm = bmesh.new()
    throat_r = envelope_radius(0.0)
    for i in range(8):
        a = 2 * math.pi * i / 8 + math.pi / 8
        top = (throat_r * math.cos(a), throat_r * math.sin(a), THROAT_Z)
        cx, cy = corners[i % 4]
        cylinder(bm, (cx * 0.98, cy * 0.98, h), top, 0.012, 6)
    new_obj("Cables", bm, [rope], root)

    # flame (separate object: the game turns it on when the player holds the burner button)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.22, radius2=0.02, depth=1.6,
                          matrix=Matrix.Translation((0, 0, burner_z + 0.25 + 0.8)))
    new_obj("Flame", bm, [flame], root)
    return root


# ---------------------------------------------------------------- build, export, preview
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
roots = []
for i, (style, fn) in enumerate(STYLES.items()):
    roots.append((style, build_balloon(style, fn, i * 22.0)))

for style, root in roots:
    bpy.ops.object.select_all(action="DESELECT")
    root.select_set(True)
    for c in root.children_recursive: c.select_set(True)
    saved = root.location.copy(); root.location = (0, 0, 0)
    path = os.path.join(OUT, f"Balloon_{style}.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True)
    with open(path, "r+b") as fh:
        fh.flush(); os.fsync(fh.fileno())
    root.location = saved
    print("BALLOON", path, os.path.getsize(path), "faces", sum(len(c.data.polygons) for c in root.children if c.type == "MESH"))

# preview: balloons rising at different heights in a dawn sky
for i, (style, root) in enumerate(roots):
    root.location.z = (0, 9, 4, 14)[i]
    root.location.y = (0, 12, -10, 20)[i]
w = bpy.data.worlds.new("Dawn"); scene.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.95, 0.72, 0.55, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.9
sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); sun.data.energy = 3.0
sun.rotation_euler = (math.radians(70), 0, math.radians(-40)); scene.collection.objects.link(sun)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); scene.collection.objects.link(cam)
cam.location = (33, -78, 18); target = Vector((33, 0, 16))
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = 35
scene.camera = cam
scene.render.engine = "CYCLES"; scene.cycles.device = "CPU"; scene.cycles.samples = 16; scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.view_settings.view_transform = "Standard"
prev = os.path.join(ROOT, r"Blender\preview_balloons.png")
scene.render.filepath = prev
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, r"Blender\Balloons.blend"))
print("BALLOONS_DONE", prev)
