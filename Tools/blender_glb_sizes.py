"""Print the bounding-box size (metres) of every .glb in the folders given after --."""
import bpy, sys, os, glob
from mathutils import Vector
for folder in sys.argv[sys.argv.index("--") + 1:]:
    for path in sorted(glob.glob(os.path.join(folder, "*.glb"))):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=path)
        pts = [o.matrix_world @ Vector(c) for o in bpy.context.scene.objects if o.type == "MESH" for c in o.bound_box]
        if not pts: continue
        mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        s = mx - mn
        print(f"SIZE {os.path.basename(path):45} {s.x:8.2f} x {s.y:8.2f} x {s.z:8.2f}   bottom z={mn.z:.2f}")
