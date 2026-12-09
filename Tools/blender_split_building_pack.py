"""Split a building pack .glb into one .glb per building (objects whose footprints touch belong to one building).
blender -b --factory-startup --python blender_split_building_pack.py -- <pack.glb> <out_folder> <prefix>
Each output: origin at the building's footprint centre at ground level, real size kept. Prints footprint sizes."""
import bpy, sys, os, json
from mathutils import Vector, Matrix

_args = sys.argv[sys.argv.index("--") + 1:]
src, out_dir, prefix = _args[:3]
MIN_H = float(_args[3]) if len(_args) > 3 else 3.0      # buildings: 3 m; cars: ~0.8 m
MIN_L = float(_args[4]) if len(_args) > 4 else 4.0
os.makedirs(out_dir, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
# bake transforms so bounding boxes are in world space
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def bbox(o):
    vs = [o.matrix_world @ v.co for v in o.data.vertices]
    return (min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs),
            max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs))


boxes = {o.name: bbox(o) for o in meshes if len(o.data.vertices)}
# drop display turntables / ground plates (flat and much bigger than any single piece)
for n in list(boxes):
    b_ = boxes[n]
    if b_[5] - b_[2] < 0.05 and max(b_[3] - b_[0], b_[4] - b_[1]) > 8.0:
        del boxes[n]; print("SKIP_PLATE", n)
names = list(boxes)
parent = {n: n for n in names}


def find(n):
    while parent[n] != n:
        parent[n] = parent[parent[n]]; n = parent[n]
    return n


TOL = 0.3
for i, a in enumerate(names):
    A = boxes[a]
    for b in names[i + 1:]:
        B = boxes[b]
        if A[0] - TOL <= B[3] and B[0] - TOL <= A[3] and A[1] - TOL <= B[4] and B[1] - TOL <= A[4]:
            parent[find(a)] = find(b)

groups = {}
for n in names:
    groups.setdefault(find(n), []).append(n)

report = []
idx = 0
for members in sorted(groups.values(), key=lambda m: -len(m)):
    bb = [boxes[m] for m in members]
    mn = Vector((min(b[0] for b in bb), min(b[1] for b in bb), min(b[2] for b in bb)))
    mx = Vector((max(b[3] for b in bb), max(b[4] for b in bb), max(b[5] for b in bb)))
    size = mx - mn
    if size.z < MIN_H or max(size.x, size.y) < MIN_L:
        continue                                   # props/ground bits, not a building
    idx += 1
    name = f"{prefix}_{idx:02d}"
    pivot = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    bpy.ops.object.select_all(action="DESELECT")
    for m in members:
        o = bpy.data.objects[m]
        o.data.transform(Matrix.Translation(-pivot))
        o.select_set(True)
    path = os.path.join(out_dir, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True)
    with open(path, "r+b") as fh:
        fh.flush(); os.fsync(fh.fileno())
    for m in members:                               # move back so later groups' bboxes stay valid
        bpy.data.objects[m].data.transform(Matrix.Translation(pivot))
    report.append({"name": name, "w": round(size.x, 1), "d": round(size.y, 1), "h": round(size.z, 1)})
    print("BLOCK", name, round(size.x, 1), round(size.y, 1), round(size.z, 1), len(members))

with open(os.path.join(out_dir, prefix + "_sizes.json"), "w") as fh:
    json.dump(report, fh, indent=1)
    fh.flush(); os.fsync(fh.fileno())
print("SPLIT_DONE", idx)
