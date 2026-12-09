"""Touch up the LADA taxi (Sketchfab, abbmo, CC-BY-4.0) for Cairo:

blender -b --factory-startup --python Tools/fix_taxi_lada.py -- [in.glb] [out.glb]
(both default to Art/Vehicles/Taxi_Lada.glb; safe to run again on its own output)

- most of its faces pointed INTO the car, so Unity (which hides back faces) showed the body as see-through: merge the
  split vertices, turn every face outward, keep sharp edges over 35 degrees
- Alexandria black-and-yellow livery -> Cairo black-and-white
- drop the dark display slab the model stands on (material BRICK_1)
- glossy paint, see-through tinted windows (alpha blend, which Unity's glTF importer reads)
"""
import bpy, bmesh, sys, os, math
from mathutils import Vector

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DEF = os.path.join(ROOT, "HeroesOfEgypt", "Assets", "_Project", "Art", "Vehicles", "Taxi_Lada.glb")
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC = args[0] if args else DEF
OUT = args[1] if len(args) > 1 else DEF

# old name (or the name this script gives it) -> new name, colour (linear), roughness, metallic, alpha
RECIPE = {
    ("Material.001", "Taxi_White"): ("Taxi_White", (0.80, 0.80, 0.78), 0.28, 0.0, 1.0),
    ("Material.002", "Taxi_Black"): ("Taxi_Black", (0.012, 0.012, 0.013), 0.25, 0.0, 1.0),
    ("Material.003", "Taxi_Glass"): ("Taxi_Glass", (0.05, 0.06, 0.07), 0.05, 0.0, 0.35),
    ("metal", "metal"):             ("metal", (0.85, 0.85, 0.85), 0.2, 1.0, 1.0),
    ("metal.2", "metal.2"):         ("metal.2", (0.6, 0.6, 0.6), 0.3, 1.0, 1.0),
}


def inward_share(objs):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    c = sum(pts, Vector()) / len(pts)
    a = ai = 0.0
    for o in objs:
        r = o.matrix_world.to_3x3()
        for p in o.data.polygons:
            a += p.area
            if (r @ p.normal).dot(o.matrix_world @ p.center - c) < 0:
                ai += p.area
    return ai / a


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
print(f"before: {inward_share(meshes):.0%} of the surface faces inward")

for o in meshes:
    me = o.data
    for a in [a for a in me.attributes if a.name == "custom_normal"]:
        me.attributes.remove(a)
    if me.has_custom_normals:
        with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bm = bmesh.new(); bm.from_mesh(me)
    slab = [i for i, sl in enumerate(o.material_slots) if sl.material and sl.material.name.startswith("BRICK_1")]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in slab], context='FACES')
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)      # glTF splits vertices at every seam
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)               # outward, per closed piece
    bm.to_mesh(me); bm.free()
    for i in sorted(slab, reverse=True):
        o.data.materials.pop(index=i)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(35))

print(f"after: {inward_share(meshes):.0%} of the surface faces inward")

# real size: a Lada 2107 is 4.1 m long and about 1.65 m wide. Length runs along Blender X in this model. Scale length
# and height alike (wheels stay round) and set the width on its own (the low-poly body is chunkier than the real car);
# centre it and stand it on z = 0. The slab used to set the bounds, so the game scaled the car to only 3.3 m.
L, W = 4.1, 1.70
pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
s, sw = L / (hi.x - lo.x), W / (hi.y - lo.y)
ctr = Vector(((hi.x + lo.x) / 2, (hi.y + lo.y) / 2, lo.z))
for o in meshes:
    mw = o.matrix_world.copy()
    for v in o.data.vertices:
        p = mw @ v.co - ctr
        v.co = mw.inverted() @ Vector((p.x * s, p.y * sw, p.z * s))
    o.data.update()
pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
print("size %.2f x %.2f x %.2f m" % tuple(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)))

for mat in bpy.data.materials:
    key = next((k for k in RECIPE if mat.name in k), None)
    if not key or not mat.use_nodes:
        continue
    name, col, rough, metal, alpha = RECIPE[key]
    p = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not p:
        continue
    mat.name = name
    p.inputs["Base Color"].default_value = (*col, 1.0)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Alpha"].default_value = alpha
    mat.surface_render_method = 'BLENDED' if alpha < 1.0 else 'DITHERED'
    print("   material", key[0], "->", name)

bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_apply=True, export_animations=False,
                          export_yup=True, export_cameras=False, export_lights=False, export_extras=False)
print("DONE", OUT, f"{os.path.getsize(OUT)/1e6:.2f} MB")
