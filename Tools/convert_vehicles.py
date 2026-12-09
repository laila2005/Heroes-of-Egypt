"""Turn downloaded (Sketchfab) vehicle models into light, game-ready .glb files for Art/Vehicles.

blender -b --factory-startup --python Tools/convert_vehicles.py -- [model key ...]      (no keys = all)
(set VEH_OUT to write somewhere else first, e.g. to check them before Unity imports them)

For every model: import the glTF, freeze any door animation at frame 0 (doors shut), bake every part into one mesh,
turn the front to Blender -Y (= Unity +Z, so modelYaw 0), scale to its real length, sit it on the ground, cut the
triangle count (small parts keep more of their shape than big smooth ones), shrink the textures, make the glass
see-through for Unity (alpha blend instead of KHR transmission, which Unity's importer ignores), and name the body
paint "Body_Paint" so the scene builder can repaint it in real Cairo colours.
"""
import bpy, bmesh, sys, os, math, re
from mathutils import Vector, Matrix

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(ROOT, "Reference", "Vehicles_incoming")
OUT = os.environ.get("VEH_OUT") or os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Vehicles")

# key: folder, output, yaw (deg about Blender Z that brings the front to -Y), length (m, 0 = keep), triangle budget,
#      max texture size, body-paint materials (regex), extra glass materials (regex)
MODELS = {
    "kona":    dict(src="2024_hyundai_kona_electric", out="HyundaiKona2024.glb", yaw=0, length=4.36, tris=60000, tex=512,
                    paint=r"^CP_CarPaint"),
    "wagon":   dict(src="shc_mc_free_promotion_car", out="SportWagon_SHC.glb", yaw=90, length=4.76, tris=60000, tex=1024,
                    paint=r"^grey_car_paint"),
    "oldwagon": dict(src="car_mr_meat_player_realstic", out="OldWagon_1970s.glb", yaw=90, length=4.5, tris=40000, tex=1024,
                    paint=None),
    "slk":     dict(src="mercedes-benz_slk_55_amg_2012", out="MercedesSLK55.glb", yaw=0, length=4.14, tris=60000, tex=512,
                    paint=r"carpaint"),
    "scooter": dict(src="delivery_electric_scooter", out="Scooter_Delivery.glb", yaw=180, length=1.72, tris=30000, tex=1024,
                    paint=None),
}

GLASS = re.compile(r"glass|window|windshield|lens", re.I)
NOT_GLASS = re.compile(r"black_edge|casing|frame|seal|rubber", re.I)
LAMP = re.compile(r"light|lamp|lens|led|red|amber|orange", re.I)


def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def principled(mat):
    if not mat or not mat.use_nodes:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)


def convert(key, cfg):
    print(f"\n===== {key}: {cfg['src']}")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, cfg["src"], "scene.gltf"))
    scn = bpy.context.scene
    scn.frame_set(0)                                   # door / hood / boot animations: frame 0 has them shut
    bpy.context.view_layer.update()

    # bake every mesh's world pose into its own data, drop the hierarchy, armatures and empties
    meshes = [o for o in scn.objects if o.type == 'MESH' and o.visible_get()]
    for o in [o for o in scn.objects if o.type == 'MESH' and not o.visible_get()]:
        bpy.data.objects.remove(o, do_unlink=True)
    world = {o: o.matrix_world.copy() for o in meshes}   # all of them first: freeing a parent moves its children
    for o in meshes:
        mw = world[o]
        if o.data.users > 1:
            o.data = o.data.copy()
        o.animation_data_clear()
        for m in list(o.modifiers):                    # skinned parts: freeze the pose
            if m.type == 'ARMATURE':
                bpy.context.view_layer.objects.active = o
                with bpy.context.temp_override(object=o, active_object=o):
                    bpy.ops.object.modifier_apply(modifier=m.name)
            else:
                o.modifiers.remove(m)
    for o in meshes:
        mw = world[o]
        o.parent = None
        o.data.transform(mw)
        if mw.determinant() < 0:                       # mirrored parts: keep their faces pointing out
            bm = bmesh.new(); bm.from_mesh(o.data)
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
            bm.to_mesh(o.data); bm.free()
        o.matrix_world = Matrix.Identity(4)
    for o in [o for o in scn.objects if o.type != 'MESH']:
        bpy.data.objects.remove(o, do_unlink=True)
    for o in meshes:
        for a in [a for a in o.data.attributes if a.name == "custom_normal"]:
            o.data.attributes.remove(a)
        if o.data.has_custom_normals:
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
                bpy.ops.mesh.customdata_custom_splitnormals_clear()

    # Unity's glTF importer reads two UV sets. Name every part's sets alike (the importer's own names), so joining
    # does not stack differently named sets into a third, and point the materials at those two.
    KEEP = ("UVMap", "UVMap.001")
    for o in meshes:
        uv = o.data.uv_layers
        while len(uv) > 2:
            uv.remove(uv[-1])
        for i, layer in enumerate(list(uv)):
            layer.name = KEEP[i] + "_tmp"
        for i, layer in enumerate(list(uv)):
            layer.name = KEEP[i]
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        for nd in mat.node_tree.nodes:
            if nd.type == 'UVMAP' and nd.uv_map not in KEEP:
                nd.uv_map = KEEP[0]
            if nd.type == 'NORMAL_MAP' and nd.uv_map and nd.uv_map not in KEEP:
                nd.uv_map = KEEP[0]

    total = sum(tris(o) for o in meshes)
    print(f"   {len(meshes)} parts, {total} triangles")

    # triangle budget: share it out as tris^0.6, so bolts and badges keep their shape while big smooth panels lose
    # the most; never add triangles
    if total > cfg["tris"]:
        w = {o: tris(o) ** 0.6 for o in meshes}
        lo, hi = 0.0, 1e6
        for _ in range(60):                            # find the scale that hits the budget
            k = (lo + hi) / 2
            s = sum(min(tris(o), w[o] * k) for o in meshes)
            lo, hi = (k, hi) if s < cfg["tris"] else (lo, k)
        for o in meshes:
            t = tris(o)
            want = min(t, w[o] * lo)
            if want < t * 0.95 and t > 40:
                # collapsing edges can push a vertex far outside the part (a long spike under the scooter):
                # remember the part's box and pull every vertex back inside it afterwards
                vs = [v.co for v in o.data.vertices]
                pad = 0.002
                bmin = Vector((min(c.x for c in vs) - pad, min(c.y for c in vs) - pad, min(c.z for c in vs) - pad))
                bmax = Vector((max(c.x for c in vs) + pad, max(c.y for c in vs) + pad, max(c.z for c in vs) + pad))
                d = o.modifiers.new("dec", 'DECIMATE')
                d.decimate_type = 'COLLAPSE'
                d.ratio = max(0.01, want / t)
                d.use_collapse_triangulate = False
                with bpy.context.temp_override(object=o, active_object=o):
                    bpy.ops.object.modifier_apply(modifier=d.name)
                moved = 0
                for v in o.data.vertices:
                    c = v.co
                    n = Vector((min(max(c.x, bmin.x), bmax.x), min(max(c.y, bmin.y), bmax.y), min(max(c.z, bmin.z), bmax.z)))
                    if (n - c).length > 1e-6:
                        v.co = n; moved += 1
                if moved:
                    print(f"   pulled {moved} stray vertices back into {o.name}")

    # one mesh, smooth with sharp edges over 40 degrees
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    car = bpy.context.view_layer.objects.active
    car.name = car.data.name = os.path.splitext(cfg["out"])[0]
    me = car.data
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(40))
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_area() < 1e-12], context='FACES')
    bm.to_mesh(me); bm.free()

    # front to -Y, real length, centred, wheels on z = 0
    me.transform(Matrix.Rotation(math.radians(cfg["yaw"]), 4, 'Z'))
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    length = max(ys) - min(ys)
    s = cfg["length"] / length if cfg["length"] else 1.0
    me.transform(Matrix.Translation((-(max(xs) + min(xs)) / 2, -(max(ys) + min(ys)) / 2, -min(zs))))
    me.transform(Matrix.Scale(s, 4))
    me.update()

    # materials: glass, paint, textures
    for slot in car.material_slots:
        mat = slot.material
        p = principled(mat)
        if not p:
            continue
        n = mat.name
        trans = p.inputs.get("Transmission Weight") or p.inputs.get("Transmission")
        is_glass = (GLASS.search(n) and not NOT_GLASS.search(n)) or (trans and not trans.is_linked and trans.default_value > 0.2)
        if is_glass:
            if trans:
                trans.default_value = 0.0
            a = p.inputs["Alpha"]
            if not a.is_linked:
                lamp = bool(LAMP.search(n))
                a.default_value = 0.45 if lamp else 0.32
                bc = p.inputs["Base Color"]
                if not bc.is_linked and not lamp:      # tinted windows: dark, so the interior reads but is not bright
                    bc.default_value = (0.05, 0.06, 0.07, 1.0)
            mat.surface_render_method = 'BLENDED'
            print("   glass:", n)
        if cfg["paint"] and re.search(cfg["paint"], n, re.I):
            mat.name = "Body_Paint" if "Body_Paint" not in bpy.data.materials else "Body_Paint_" + n[:12]
            print("   paint:", n, "->", mat.name)
    for img in bpy.data.images:
        if img.size[0] == 0:
            continue
        big = max(img.size[0], img.size[1])
        f = min(1.0, cfg["tex"] / big)
        # always re-encode: some downloads embed 1/2/4-bit palette PNGs, which Unity's glTF importer cannot load
        img.scale(max(4, int(img.size[0] * f)), max(4, int(img.size[1] * f)))
        img.file_format = 'PNG'
        img.pack()

    # nothing but the car
    for o in [o for o in scn.objects if o is not car]:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    out = os.path.join(OUT, cfg["out"])
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=False, export_apply=True,
                              export_animations=False, export_yup=True, export_image_format='AUTO',
                              export_cameras=False, export_lights=False, export_extras=False)
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    print(f"DONE {cfg['out']}: {tris(car)} triangles, {len(car.material_slots)} materials, "
          f"{max(xs)-min(xs):.2f} x {max(ys)-min(ys):.2f} x {max(zs)-min(zs):.2f} m, {os.path.getsize(out)/1e6:.1f} MB")


keys = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
for k in (keys or list(MODELS)):
    convert(k, MODELS[k])
