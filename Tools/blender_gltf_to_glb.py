"""Convert a glTF scene to one .glb, keeping every piece as its own object (for modular kits).
blender -b --factory-startup --python blender_gltf_to_glb.py -- <in.gltf> <out.glb>"""
import bpy, sys, os
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
# glTFast (Unity) supports only UV sets 0 and 1: keep one UV map per mesh and point texture nodes at it
for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
    uvs = o.data.uv_layers
    if len(uvs) > 1:
        keep = uvs.active.name if uvs.active else uvs[0].name
        for name in [u.name for u in uvs if u.name != keep]:
            uvs.remove(uvs[name])
    for m in o.data.materials:
        if m and m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "UVMAP":
                    n.uv_map = uvs[0].name if len(uvs) else ""
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=False)
with open(out, "r+b") as fh:
    fh.flush(); os.fsync(fh.fileno())
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
print("KIT", out, os.path.getsize(out), "pieces:", len(meshes))
for o in meshes:
    print("  PIECE", o.name, [round(v, 2) for v in o.dimensions], len(o.data.polygons))
