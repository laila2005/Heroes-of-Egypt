"""Render a quick preview of every .glb in a folder (one image per model, Cycles CPU).
blender -b --factory-startup --python blender_preview_glbs.py -- <folder> <out_folder>"""
import bpy, sys, os, glob, math
from mathutils import Vector

src, out = sys.argv[sys.argv.index("--") + 1:][:2]
os.makedirs(out, exist_ok=True)
for path in sorted(glob.glob(os.path.join(src, "*.glb")) + glob.glob(os.path.join(src, "*.fbx"))):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if path.lower().endswith(".fbx"):
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        bpy.ops.import_scene.gltf(filepath=path)
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    centre, radius = (mn + mx) / 2, (mx - mn).length / 2
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.scene.collection.objects.link(cam)
    d = Vector((1.0, -1.6, 0.8)).normalized() * radius * 2.6
    cam.location = centre + d
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_end = radius * 20
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = 3
    sun.rotation_euler = (math.radians(45), 0, math.radians(30)); bpy.context.scene.collection.objects.link(sun)
    s = bpy.context.scene; s.camera = cam
    s.world = bpy.data.worlds.new("w"); s.world.use_nodes = True
    s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.6, 0.65, 0.75, 1)
    s.render.engine = "CYCLES"; s.cycles.device = "CPU"; s.cycles.samples = 12; s.cycles.use_denoising = True
    s.render.resolution_x, s.render.resolution_y = 640, 480
    s.view_settings.view_transform = "Standard"
    name = os.path.splitext(os.path.basename(path))[0]
    s.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("PREVIEW", name, [round(v, 2) for v in (mx - mn)])
