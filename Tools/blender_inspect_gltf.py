"""List objects, armatures, materials and animations in a glTF (to plan edits)."""
import bpy, sys
src = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
for o in bpy.context.scene.objects:
    extra = ""
    if o.type == "MESH":
        extra = f"faces={len(o.data.polygons)} mats={[m.name for m in o.data.materials if m]} dims={[round(v,2) for v in o.dimensions]}"
    elif o.type == "ARMATURE":
        extra = f"bones={len(o.data.bones)}"
    print("OBJ", o.type, o.name, extra)
print("ACTIONS", [a.name for a in bpy.data.actions])
