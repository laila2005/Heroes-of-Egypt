"""Optimise downloaded Sketchfab photo-scans for the game (the PC has a 4 GB GPU).

For each extracted Sketchfab glTF folder in Reference/ThirdPartyRaw/Sketchfab/<name>/:
  import -> join meshes -> apply transforms -> origin at bottom centre -> decimate to a face budget
  -> shrink textures larger than 2048 -> export .glb into Assets/_Project/Art/Landmarks/ -> report stats.
Run: blender --background --factory-startup --python blender_optimize_scans.py
"""
import bpy, os, glob, json, math, sys
from mathutils import Vector

RAW = r"G:\GTA Egypt\Reference\ThirdPartyRaw\Sketchfab"
OUT = r"G:\GTA Egypt\HeroesOfEgypt\Assets\_Project\Art\Landmarks"
REPORT = os.path.join(OUT, "_optimise_report.json")
os.makedirs(OUT, exist_ok=True)

# face budgets (big landmarks get more detail; props less)
BUDGET = {
    "al-aqmar_mosque__-_cairo__egypt": ("AlAqmarMosque", 90000),
    "madrasa_of_sultan_al_ashraf_barsbay_cairo": ("MadrasaBarsbay", 90000),
    "muhamed_bek_abu_al_dahab_mosque": ("AbuAlDahabMosque", 90000),
    "khan_al_zarakisha_cairo": ("KhanAlZarakisha", 70000),
    "muhammed_ali_mosque": ("MuhammadAliMosque", 60000),
    "cairo_tower": ("CairoTower", 350000),
    "mashrabiya": ("Mashrabiya", 15000),
    "ramadan_lantern_model": ("RamadanLantern", 5000),
    "cairo_street_elements": ("CairoCarvedStonePanel", 30000),
    "luxor": ("Luxor", 90000),
    "1990_toyota_hiace_h100": ("Microbus_ToyotaHiace", 20000),
    "low_poly_autorickshaw_aka_tuktuk": ("TukTuk", 15000),
    "lada_taxi": ("Taxi_Lada", 15000, 4.1),
    "ambulance_car_-_low_poly": ("Ambulance", 20000),
    "old_scooter": ("Scooter_Old", 15000, 1.8),
    "retro_scooter_2": ("Scooter_Retro", 15000, 1.8),
    "tricycle": ("Tricycle", 20000, 1.9),
    "aswan_high_dam": ("AswanHighDam", 60000),
    "chapel_6_at_the_khonsu_temple_karnak_egypt": ("KarnakKhonsuChapel6", 80000),
}
# optional: only process the folders named after "--", or a JSON spec file:
#   {"folder": ["OutName", face_budget, real_length_m_or_null, "OutSubfolder under Art"], ...}
_only = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_FOR = {}
PACKS = set()
HEIGHTS = {}
if _only and _only[0].lower().endswith(".json"):
    _spec = json.load(open(_only[0], encoding="utf-8"))
    BUDGET = {k: (v[0], v[1], v[2]) for k, v in _spec.items()}
    HEIGHTS = {k: v[5] for k, v in _spec.items() if len(v) > 5 and v[5]}   # real height in metres
    PACKS = {k for k, v in _spec.items() if len(v) > 4 and v[4]}
    OUT_FOR = {k: os.path.join(os.path.dirname(OUT), v[3]) for k, v in _spec.items() if len(v) > 3 and v[3]}
elif _only:
    BUDGET = {k: v for k, v in BUDGET.items() if k in _only}
MAX_TEX = 2048
report = {}

for folder, spec in BUDGET.items():
    out_name, budget = spec[0], spec[1]
    target_len = spec[2] if len(spec) > 2 else None   # real length in metres (longest horizontal side)
    src_dir = os.path.join(RAW, folder)
    gltfs = glob.glob(os.path.join(src_dir, "**", "*.gltf"), recursive=True) + glob.glob(os.path.join(src_dir, "**", "*.glb"), recursive=True)
    if not gltfs:
        print("SKIP (no gltf)", folder); continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=gltfs[0])
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        print("SKIP (no meshes)", folder); continue
    faces_before = sum(len(o.data.polygons) for o in meshes)

    # bake every transform (Sketchfab files carry a Y-up root with rotations/scales) and join
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    # unparent while keeping world transform, then apply
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if folder in PACKS:
        # asset pack: keep every piece as its own object, decimate each by the same ratio, export as is
        for o in list(bpy.context.scene.objects):
            if o.type != "MESH":
                bpy.data.objects.remove(o, do_unlink=True)
        ratio = min(1.0, budget / max(1, faces_before))
        for o in meshes:
            if ratio < 0.999 and len(o.data.polygons) > 200:
                bpy.context.view_layer.objects.active = o
                if o.data.shape_keys:
                    o.shape_key_clear()          # shape keys block modifier_apply
                m = o.modifiers.new("Decimate", "DECIMATE"); m.ratio = ratio; m.use_collapse_triangulate = True
                bpy.ops.object.modifier_apply(modifier=m.name)
            uvs = o.data.uv_layers
            while len(uvs) > 1:
                uvs.remove(uvs[len(uvs) - 1])
        for img in bpy.data.images:
            if img.size[0] > MAX_TEX or img.size[1] > MAX_TEX:
                k = MAX_TEX / max(img.size); img.scale(max(1, int(img.size[0] * k)), max(1, int(img.size[1] * k)))
        out_dir = OUT_FOR.get(folder, OUT); os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, out_name + ".glb")
        bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=False, export_apply=True,
                                  export_image_format="JPEG", export_jpeg_quality=88)
        with open(out, "r+b") as fh:
            fh.flush(); os.fsync(fh.fileno())
        report[out_name] = {"source": folder, "pack_pieces": len(meshes), "faces_before": faces_before,
                            "faces_after": sum(len(o.data.polygons) for o in meshes), "glb_mb": round(os.path.getsize(out) / 1e6, 1)}
        print("OPT", out_name, json.dumps(report[out_name]))
        continue
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = out_name
    for o in list(bpy.context.scene.objects):          # remove empties left from the import
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    # decimate
    ratio = min(1.0, budget / max(1, faces_before))
    if ratio < 0.999:
        if obj.data.shape_keys:
            obj.shape_key_clear()          # shape keys block modifier_apply
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
    faces_after = len(obj.data.polygons)

    # origin at the bottom centre, placed at world origin
    bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    mn = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
    mx = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
    pivot = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    obj.data.transform(__import__("mathutils").Matrix.Translation(-pivot))
    obj.location = (0, 0, 0)
    size = mx - mn
    if folder in HEIGHTS and size.z > 1e-6:          # rescale to a real-world height
        k = HEIGHTS[folder] / size.z
        obj.data.transform(__import__("mathutils").Matrix.Scale(k, 4))
        size = size * k
    elif target_len and max(size.x, size.y) > 1e-6:   # rescale to real-world size
        k = target_len / max(size.x, size.y)
        obj.data.transform(__import__("mathutils").Matrix.Scale(k, 4))
        size = size * k

    # shrink big textures
    shrunk = []
    for img in bpy.data.images:
        if img.size[0] > MAX_TEX or img.size[1] > MAX_TEX:
            s = MAX_TEX / max(img.size)
            img.scale(max(1, int(img.size[0] * s)), max(1, int(img.size[1] * s)))
            shrunk.append(img.name)

    # glTFast (Unity) only supports UV sets 0 and 1: keep a single UV map and point every texture node at it
    uvs = obj.data.uv_layers
    if len(uvs) > 1:
        keep = uvs.active.name if uvs.active else uvs[0].name
        for name in [u.name for u in uvs if u.name != keep]:
            uvs.remove(uvs[name])
    for m in obj.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "UVMAP":
                    n.uv_map = uvs[0].name if len(uvs) else ""
    has_vcol = len(obj.data.color_attributes) > 0
    out_dir = OUT_FOR.get(folder, OUT)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, out_name + ".glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=False, export_apply=True,
                              export_image_format="JPEG", export_jpeg_quality=88)
    with open(out, "r+b") as fh:
        fh.flush(); os.fsync(fh.fileno())
    report[out_name] = {"source": folder, "faces_before": faces_before, "faces_after": faces_after,
                        "size_m_xyz_blender": [round(size.x, 2), round(size.y, 2), round(size.z, 2)],
                        "vertex_colors": has_vcol, "textures_shrunk": shrunk,
                        "glb_mb": round(os.path.getsize(out) / 1e6, 1)}
    print("OPT", out_name, json.dumps(report[out_name]))

old = json.load(open(REPORT)) if os.path.exists(REPORT) else {}
old.update(report)
with open(REPORT, "w") as fh:
    json.dump(old, fh, indent=2)
print("OPT_DONE")
