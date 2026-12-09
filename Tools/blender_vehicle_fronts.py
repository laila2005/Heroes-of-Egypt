"""Work out which way each vehicle model faces, so traffic never drives backwards.
blender -b --factory-startup --python blender_vehicle_fronts.py -- <out.json> <folder_or_glb> [...]
Writes {"<file name>": {"modelYaw": deg, "method": "..."}} where modelYaw is what Unity's TrafficCar needs
(0 = the model's front is Unity +Z). Method 1: headlight vs tail-light materials. Method 2: the roof/cabin sits
behind the middle on cars (in front of it on pickups and trucks)."""
import bpy, sys, os, re, json, glob
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
out = args[0]
files = []
for a in args[1:]:
    files += sorted(glob.glob(os.path.join(a, "*.glb"))) if os.path.isdir(a) else [a]
result = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else {}
HEAD = re.compile(r"head|front|drl|xenon|white light|clear glass|glass_light", re.I)
TAIL = re.compile(r"tail|rear|brake|stop|red|reverse", re.I)
for f in files:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    try:
        bpy.ops.import_scene.gltf(filepath=f)
    except Exception as e:
        print("FAIL", f, e); continue
    pts, head, tail = [], [], []
    for o in bpy.context.scene.objects:
        if o.type != "MESH":
            continue
        mw = o.matrix_world
        me = o.data
        pts += [mw @ v.co for v in me.vertices]
        for p in me.polygons:
            if not me.materials or p.material_index >= len(me.materials) or me.materials[p.material_index] is None:
                continue
            n = me.materials[p.material_index].name
            c = mw @ p.center
            if HEAD.search(n) and not TAIL.search(n): head.append(c)
            elif TAIL.search(n): tail.append(c)
    if not pts:
        continue
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    axis = 0 if (mx.x - mn.x) > (mx.y - mn.y) else 1                 # long axis in Blender: 0 = X, 1 = Y
    mid = (mn[axis] + mx[axis]) / 2
    method, front = None, 0
    if len(head) > 5 and len(tail) > 5:
        h = sum(p[axis] for p in head) / len(head); t = sum(p[axis] for p in tail) / len(tail)
        if abs(h - t) > 0.5:
            front = 1 if h > t else -1; method = "lights"
    if not front:
        roof = [p for p in pts if p.z > mn.z + 0.85 * (mx.z - mn.z)]
        r = sum(p[axis] for p in roof) / max(1, len(roof)) - mid
        front = -1 if r > 0 else 1                                      # cabin behind the middle on cars
        name = os.path.basename(f).lower()
        if re.search(r"pickup|saveiro|truck|tricycle", name):
            front = -front                                             # cab at the front, load bed behind
        method = "roof"
    # Blender -> Unity (glTF): Blender -Y = Unity +Z, Blender +Y = Unity -Z, Blender +X = Unity -X, Blender -X = Unity +X
    yaw = {(1, -1): 0, (1, 1): 180, (0, 1): 90, (0, -1): -90}[(axis, front)]
    result[os.path.basename(f)] = {"modelYaw": yaw, "method": method, "length": round(mx[axis] - mn[axis], 2)}
    print("FRONT", os.path.basename(f), yaw, method)
json.dump(result, open(out, "w", encoding="utf-8"), indent=1)
print("FRONTS_DONE", len(result))
