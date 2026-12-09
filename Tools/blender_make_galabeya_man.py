"""Turn the Ready Player Me 'arab man' (CC BY, Sketchfab) into an Egyptian galabeya man:
remove the Gulf-style headwear and stray helper meshes, keep the 68-bone humanoid skeleton,
export FBX for Unity's Humanoid rig (so Quaternius/Mixamo walk/idle animations can be retargeted).
blender -b --factory-startup --python blender_make_galabeya_man.py -- <in.gltf> <out.fbx>"""
import bpy, sys, os
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
removed = []
for o in list(bpy.context.scene.objects):
    mats = [m.name for m in getattr(o.data, "materials", []) if m] if o.type == "MESH" else []
    if o.type == "MESH" and (any("Headwear" in m for m in mats) or o.name.startswith("Icosphere")):
        removed.append(o.name); bpy.data.objects.remove(o, do_unlink=True)
# glTFast/Unity: keep one UV map per mesh
for o in bpy.context.scene.objects:
    if o.type == "MESH":
        while len(o.data.uv_layers) > 1:
            o.data.uv_layers.remove(o.data.uv_layers[len(o.data.uv_layers) - 1])
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.export_scene.fbx(filepath=out, use_selection=False, object_types={"ARMATURE", "MESH"},
                         add_leaf_bones=False, bake_anim=False, path_mode="COPY", embed_textures=True,
                         apply_scale_options="FBX_SCALE_UNITS", axis_forward="-Z", axis_up="Y")
with open(out, "r+b") as fh:
    fh.flush(); os.fsync(fh.fileno())
print("REMOVED", removed)
print("FBX", out, os.path.getsize(out))
