"""
Zain's suit for presentation day (the Graduation level), made from the Quaternius "Suit" man: same 79-bone rig as
Zain_Hero.fbx, so Unity moves these meshes onto Zain's own skeleton (HeroLookBuilder.AddZainSuit) and keeps Zain's
head, face and hair. Only the body, trousers and shoes are exported; no animations (Zain's animator drives them).

  * charcoal-navy two-piece suit, white shirt, deep burgundy tie, black polished shoes
  * hands and neck in Zain's skin material (Zain_Skin), so the skin tone matches his face
  * one level of subdivision and smooth shading, like the rest of Zain

Material names (HeroLookBuilder.DressZain maps these): Zain_Suit, Zain_Shirt, Zain_Tie, Zain_Shoes, Zain_Skin.

Run:
  blender -b --python Tools/blender_build_zain_suit.py -- <Suit.fbx> <out.fbx> [preview_prefix] [Zain_Hero.fbx for the preview]
"""
import bpy, sys, math, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hero_beautify as hb

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT_FBX = argv[0], argv[1]
PREVIEW = argv[2] if len(argv) > 2 else None
ZAIN = argv[3] if len(argv) > 3 else None


def srgb(r, g, b):
    def c(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(r), c(g), c(b), 1.0)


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
    for l in list(m.node_tree.links):
        if l.to_node == bsdf and l.to_socket.name in ('Base Color', 'Alpha'): m.node_tree.links.remove(l)
    if 'Alpha' in bsdf.inputs: bsdf.inputs['Alpha'].default_value = 1.0
    try: m.blend_method = 'OPAQUE'
    except Exception: pass
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = 0.0
    m.diffuse_color = rgba
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=SRC)
arm = bpy.data.objects['CharacterArmature']
arm.data.pose_position = 'REST'
for a in list(bpy.data.actions): bpy.data.actions.remove(a)
if arm.animation_data: arm.animation_data.action = None

objs = {o.name: o for o in bpy.data.objects if o.type == 'MESH'}
print("meshes:", sorted(objs), "materials:", sorted(m.name for m in bpy.data.materials))
for n, o in list(objs.items()):
    if "Head" in n:
        bpy.data.objects.remove(o, do_unlink=True); objs.pop(n)

M = bpy.data.materials
renames = {
    "Suit": ("Zain_Suit", srgb(40, 46, 64), 0.7),
    "Skin": ("Zain_Skin", srgb(222, 172, 132), 0.7),
    "Tie": ("Zain_Tie", srgb(118, 28, 42), 0.5),
    "White": ("Zain_Shirt", srgb(244, 244, 240), 0.8),
    "Black": ("Zain_Shoes", srgb(22, 20, 20), 0.25),
}
for old, (new, col, rough) in renames.items():
    if old in M: material(new, col, rough, M[old])
    else: print("no material", old)

body = next(o for n, o in objs.items() if "Body" in n)
legs = next(o for n, o in objs.items() if "Legs" in n)
feet = next(o for n, o in objs.items() if "Feet" in n)
for o in (body, legs, feet):
    hb.subdivide(o, 1)
    hb.shade_smooth(o)
body.name = body.data.name = "Zain_Suit_Body"
legs.name = legs.data.name = "Zain_Suit_Legs"
feet.name = feet.data.name = "Zain_Suit_Feet"
for o in (body, legs, feet):
    print(o.name, [m.name for m in o.data.materials if m], len(o.data.vertices), "verts")

bpy.ops.object.select_all(action='DESELECT')
for o in bpy.data.objects:
    if o.type in ('MESH', 'ARMATURE'): o.select_set(True)
arm.data.pose_position = 'POSE'
bpy.ops.export_scene.fbx(filepath=OUT_FBX, use_selection=True, object_types={'ARMATURE', 'MESH'},
                         add_leaf_bones=False, bake_anim=False,
                         mesh_smooth_type='FACE', axis_forward='-Z', axis_up='Y',
                         primary_bone_axis='Y', secondary_bone_axis='X', use_armature_deform_only=False,
                         path_mode='AUTO')
arm.data.pose_position = 'REST'
print("EXPORTED", OUT_FBX)

if PREVIEW:
    scn = bpy.context.scene
    if ZAIN:                                   # Zain's own head on top, as in the game
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=ZAIN)
        for o in set(bpy.data.objects) - before:
            if o.type == 'ARMATURE':
                o.data.pose_position = 'REST'
                if o.animation_data: o.animation_data.action = None
            elif o.type == 'MESH' and not ("Head" in o.name or "Eye" in o.name):
                o.hide_render = True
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
    for tag, loc, rot, scale in [("front", (0, -4, 0.95), (90, 0, 0), 2.1),
                                 ("side34", (-2.6, -3.0, 0.95), (90, 0, -41), 2.1),
                                 ("chest", (0, -4, 1.45), (90, 0, 0), 0.8)]:
        cam.location = loc; cam.rotation_euler = tuple(math.radians(r) for r in rot); cd.ortho_scale = scale
        scn.render.resolution_x = 600; scn.render.resolution_y = 600
        scn.render.filepath = PREVIEW + "_" + tag + ".png"
        bpy.ops.render.render(write_still=True)
