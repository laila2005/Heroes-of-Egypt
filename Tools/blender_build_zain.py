"""
Builds the player hero Zain from the Quaternius "Casual_Hoodie" man (same art style as the rest of the cast), with the
softer stylised look of Tools/hero_beautify.py.

What changes on the base model:
  * a varsity-style jacket: royal blue body and hood, light grey sleeves, white cuffs and waistband
  * full-length dark jeans (the base model wears shorts), white sneakers with light blue panels
  * warm Egyptian skin tone, dark brown hair and brows, brown eyes with whites, iris, pupil, catchlights, a fine lash line
  * a smaller, softer nose, slightly bigger eyes, one level of subdivision and smooth shading
  * only the animations the game uses are kept (idle, walk, run, wave, interact, death, hit, roll)

Material names (Unity's HeroLookBuilder.DressZain maps these): Zain_Skin, Zain_Hair, Zain_Brows, Zain_Eyes, Zain_Iris,
Zain_Pupil, Zain_EyeShine, Zain_Lash, Zain_Jacket, Zain_Sleeves, Zain_Trim, Zain_Jeans, Zain_Sneakers, Zain_SneakerAccent.

Run:
  blender -b --python Tools/blender_build_zain.py -- <Casual_Hoodie.fbx> <out.fbx> <out.blend> [preview_prefix]
"""
import bpy, bmesh, sys, math, os
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hero_beautify as hb
from hero_beautify import smoothstep

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT_FBX, OUT_BLEND = argv[0], argv[1], argv[2]
PREVIEW = argv[3] if len(argv) > 3 else None


def srgb(r, g, b):
    def c(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(r), c(g), c(b), 1.0)


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=SRC)
arm = bpy.data.objects['CharacterArmature']
arm.data.pose_position = 'REST'
body = bpy.data.objects['Casual_Body']; head = bpy.data.objects['Casual_Head']
legs = bpy.data.objects['Casual_Legs']; feet = bpy.data.objects['Casual_Feet']

KEEP = {"Idle", "Walk", "Run", "Wave", "Interact", "Death", "HitRecieve", "Roll"}
for a in list(bpy.data.actions):
    short = a.name.split("|")[-1]
    if short in KEEP:
        a.name = short; a.use_fake_user = True
    else:
        bpy.data.actions.remove(a)
if arm.animation_data is None: arm.animation_data_create()
try: arm.animation_data.action = bpy.data.actions.get("Idle")
except Exception as ex: print("action assign:", ex)


def material(name, rgba, rough=0.85, existing=None):
    m = existing or bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.name = name
    try: m.use_nodes = True
    except Exception: pass
    bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        bsdf = m.node_tree.nodes.new('ShaderNodeBsdfPrincipled')
        out = next(n for n in m.node_tree.nodes if n.type == 'OUTPUT_MATERIAL')
        m.node_tree.links.new(bsdf.outputs[0], out.inputs[0])
    for l in list(m.node_tree.links):                     # imported materials may drive colour / alpha from the FBX
        if l.to_node == bsdf and l.to_socket.name in ('Base Color', 'Alpha'): m.node_tree.links.remove(l)
    if 'Alpha' in bsdf.inputs: bsdf.inputs['Alpha'].default_value = 1.0
    try: m.blend_method = 'OPAQUE'
    except Exception: pass
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = 0.0
    m.diffuse_color = rgba
    return m


M = bpy.data.materials
SKIN = material("Zain_Skin", srgb(222, 172, 132), 0.7, M['Skin'])
HAIR = material("Zain_Hair", srgb(52, 36, 28), 0.6, M['Hair'])
BROWS = material("Zain_Brows", srgb(46, 31, 24), 0.9, M['Eyebrows'])
EYES = material("Zain_Eyes", srgb(246, 244, 240), 0.3, M['Eye'])
IRIS = material("Zain_Iris", srgb(98, 62, 36), 0.25)
PUPIL = material("Zain_Pupil", srgb(24, 15, 10), 0.2)
SHINE = material("Zain_EyeShine", srgb(255, 255, 255), 0.1)
LASH = material("Zain_Lash", srgb(34, 24, 20), 0.6)
JACKET = material("Zain_Jacket", srgb(38, 70, 170), 0.8, M['Purple'])
SLEEVES = material("Zain_Sleeves", srgb(214, 215, 220), 0.85)
TRIM = material("Zain_Trim", srgb(242, 242, 240), 0.8)
JEANS = material("Zain_Jeans", srgb(40, 52, 88), 0.9, M['LightBlue'])
SNEAK = material("Zain_SneakerAccent", srgb(150, 192, 232), 0.6, M['White'])       # the soles
SNEAK_UP = material("Zain_Sneakers", srgb(246, 246, 244), 0.55)
ACCENT = SNEAK


def mat_index(obj, m):
    names = [x.name if x else None for x in obj.data.materials]
    if m.name not in names:
        obj.data.materials.append(m); names.append(m.name)
    return names.index(m.name)


# ---------------------------------------------------------------- softer, more expressive look
hb.soften_nose(head, SKIN.name, amount=0.60, y_base=-0.158, z0=1.632, z1=1.694)
hb.enlarge_eyes(head, EYES.name, 1.30, 1.42)
hb.subdivide(head, 1, crease_material_edges=(EYES.name, BROWS.name))

# ---------------------------------------------------------------- jeans: the bare shins below the shorts become denim
jm, sm = mat_index(legs, JEANS), mat_index(legs, SKIN)
hem = min(v.co.z for p in legs.data.polygons if p.material_index == jm for v in [legs.data.vertices[i] for i in p.vertices])
skin_v = set(i for p in legs.data.polygons if p.material_index == sm for i in p.vertices)
for side in (-1.0, 1.0):
    ids = [i for i in skin_v if legs.data.vertices[i].co.x * side > 0]
    if not ids: continue
    ax = sum(legs.data.vertices[i].co.x for i in ids) / len(ids)
    ay = sum(legs.data.vertices[i].co.y for i in ids) / len(ids)
    for i in ids:
        co = legs.data.vertices[i].co
        # a straight leg as wide as the shorts' hem near the knee, tapering a little to the shoe
        s = 1.0 + 0.42 * smoothstep(hem + 0.02, hem - 0.06, co.z) - 0.10 * smoothstep(0.35, 0.08, co.z)
        co.x = ax + (co.x - ax) * s
        co.y = ay + (co.y - ay) * s
for p in legs.data.polygons:
    if p.material_index == sm: p.material_index = jm

# ---------------------------------------------------------------- the varsity jacket (classified after subdividing: finer edges)
hb.subdivide(body, 1)
ji = mat_index(body, JACKET); sli = mat_index(body, SLEEVES); ti = mat_index(body, TRIM)
jp = [p for p in body.data.polygons if p.material_index == ji]
xmax = max(abs(p.center.x) for p in jp)
zmin = min(p.center.z for p in jp if abs(p.center.x) < 0.2)
n_sl = n_tr = 0
for p in jp:
    c = p.center
    if abs(c.x) > xmax - 0.032: p.material_index = ti; n_tr += 1          # cuffs
    elif abs(c.x) > 0.185: p.material_index = sli; n_sl += 1             # sleeves
    elif c.z < zmin + 0.032: p.material_index = ti; n_tr += 1            # waistband
print("jacket: sleeves", n_sl, "trim", n_tr, "xmax %.3f zmin %.3f" % (xmax, zmin))

# sneakers: the coloured panels go light blue
# white sneakers (the base model's coloured upper) on light blue soles
for i, m in enumerate(feet.data.materials):
    if m and m.name == "Purple": feet.data.materials[i] = SNEAK_UP
    elif m and m.name == SNEAK.name: feet.data.materials[i] = ACCENT

for _o in (legs, feet): hb.subdivide(_o, 1)

# ---------------------------------------------------------------- eyes
hb.eye_details(head, EYES.name, "Zain_EyeDetails", (IRIS, PUPIL, SHINE, LASH), arm, iris_r=0.0104, pupil_r=0.0046,
               drop=0.0016, lash=(0.0009, 0.0018))

for _o in (body, head, legs, feet): hb.shade_smooth(_o)
body.name = body.data.name = "Zain_Body"; head.name = head.data.name = "Zain_Head"
legs.name = legs.data.name = "Zain_Legs"; feet.name = feet.data.name = "Zain_Feet"

# ---------------------------------------------------------------- save, export
bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
bpy.ops.object.select_all(action='DESELECT')
for o in bpy.data.objects:
    if o.type in ('MESH', 'ARMATURE'): o.select_set(True)
arm.data.pose_position = 'POSE'
bpy.ops.export_scene.fbx(filepath=OUT_FBX, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=True,
                         bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                         mesh_smooth_type='FACE', axis_forward='-Z', axis_up='Y',
                         primary_bone_axis='Y', secondary_bone_axis='X', use_armature_deform_only=False,
                         path_mode='AUTO')
arm.data.pose_position = 'REST'
print("EXPORTED", OUT_FBX)

if PREVIEW:
    scn = bpy.context.scene
    if arm.animation_data: arm.animation_data.action = None
    scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = 24
    try: scn.cycles.use_denoising = True
    except Exception: pass
    world = bpy.data.worlds.new('w'); scn.world = world
    try:
        world.use_nodes = True
        world.node_tree.nodes['Background'].inputs[0].default_value = (0.55, 0.58, 0.62, 1)
        world.node_tree.nodes['Background'].inputs[1].default_value = 0.9
    except Exception: pass
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); scn.collection.objects.link(sun)
    sun.data.energy = 3.0; sun.rotation_euler = (math.radians(50), 0, math.radians(-30))
    cd = bpy.data.cameras.new("cam"); cd.type = 'ORTHO'; cd.clip_start = 0.01; cd.clip_end = 50
    cam = bpy.data.objects.new("cam", cd); scn.collection.objects.link(cam); scn.camera = cam
    shots = [("front", (0, -4, 1.0), (90, 0, 0), 2.1),
             ("face", (0, -4, 1.66), (90, 0, 0), 0.42),
             ("face34", (-2.6, -3.0, 1.66), (90, 0, -41), 0.46)]
    for tag, loc, rot, scale in shots:
        cam.location = loc; cam.rotation_euler = tuple(math.radians(r) for r in rot); cd.ortho_scale = scale
        scn.render.resolution_x = 600; scn.render.resolution_y = 600
        scn.render.filepath = PREVIEW + "_" + tag + ".png"
        bpy.ops.render.render(write_still=True)
    arm.data.pose_position = 'POSE'
    a_ = bpy.data.actions.get("Idle")
    if a_:
        arm.animation_data.action = a_
        try:
            if a_.slots: arm.animation_data.action_slot = a_.slots[0]
        except Exception: pass
        scn.frame_set(12)
        cam.location = (0, -4, 1.0); cam.rotation_euler = (math.radians(90), 0, 0); cd.ortho_scale = 2.1
        scn.render.filepath = PREVIEW + "_idle_front.png"
        bpy.ops.render.render(write_still=True)
