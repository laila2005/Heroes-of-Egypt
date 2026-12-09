"""Split a Sketchfab "car pack" (cars standing around a display turntable) into one straight .glb per car.
blender -b --factory-startup --python blender_split_car_pack.py -- <pack.glb> <out_folder> <prefix>
Bodies are grouped by the name before "Body" (Sedan Body_Body, Sedan Body_Glass, ...); every other piece (wheels)
goes to the car whose body centre is nearest. Each car is turned so its long axis runs along Blender Y
(Unity Z), centred, wheels on z = 0. Flat display plates are dropped."""
import bpy, bmesh, sys, os, re, math
from mathutils import Vector, Matrix

src, out_dir, prefix = sys.argv[sys.argv.index("--") + 1:][:3]
os.makedirs(out_dir, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH" and len(o.data.vertices)]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def world_pts(o):
    return [v.co.copy() for v in o.data.vertices]


def centre(o):
    ps = world_pts(o)
    return sum(ps, Vector()) / len(ps)


def bbox(o):
    ps = world_pts(o)
    return (Vector((min(p.x for p in ps), min(p.y for p in ps), min(p.z for p in ps))),
            Vector((max(p.x for p in ps), max(p.y for p in ps), max(p.z for p in ps))))


cars, others = {}, []
for o in meshes:
    mn, mx = bbox(o)
    if mx.z - mn.z < 0.05 and max(mx.x - mn.x, mx.y - mn.y) > 8.0:
        print("SKIP_PLATE", o.name); bpy.data.objects.remove(o); continue
    m = None if o.name.lower().startswith("wheel") else re.match(r"(.+?)\s*body", o.name, re.I)
    if m:
        cars.setdefault(m.group(1).strip().title(), []).append(o)
    else:
        others.append(o)
body_c = {k: sum((centre(o) for o in v), Vector()) / len(v) for k, v in cars.items()}
for o in others:
    c = centre(o)
    k = min(body_c, key=lambda k: (body_c[k].xy - c.xy).length)
    if (body_c[k].xy - c.xy).length < 4.0:
        cars[k].append(o)

for name, parts in cars.items():
    # long axis of the car in plan (principal axis of the body vertices)
    pts = [p for o in parts for p in world_pts(o)]
    cx = sum(p.x for p in pts) / len(pts); cy = sum(p.y for p in pts) / len(pts)
    sxx = sum((p.x - cx) ** 2 for p in pts); syy = sum((p.y - cy) ** 2 for p in pts); sxy = sum((p.x - cx) * (p.y - cy) for p in pts)
    ang = 0.5 * math.atan2(2 * sxy, sxx - syy)                      # angle of the major axis from +X
    rot = Matrix.Rotation(math.pi / 2 - ang, 4, "Z")                # major axis -> +Y
    zmin = min(p.z for p in pts)
    m = rot @ Matrix.Translation((-cx, -cy, -zmin))
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts:
        o.data.transform(m)
        o.select_set(True)
    path = os.path.join(out_dir, f"{prefix}_{name.replace(' ', '')}.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True)
    with open(path, "r+b") as fh:
        fh.flush(); os.fsync(fh.fileno())
    q = [p for o in parts for p in world_pts(o)]
    print("CAR", name, len(parts), "size", round(max(p.x for p in q) - min(p.x for p in q), 2), round(max(p.y for p in q) - min(p.y for p in q), 2), round(max(p.z for p in q), 2))
    for o in parts:                                                  # keep the next car's maths clean
        o.data.transform(m.inverted())
print("CARS_DONE", len(cars))
