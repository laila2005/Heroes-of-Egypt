"""Cairo Tower: the model's solid base block reaches a third of the tower's height. Fold it down into a low entrance
pavilion: keep everything up to PAVILION (doors, glass, steel), collapse the band between PAVILION and BLOCK_TOP, and
move the lattice shaft and the top down to sit on the pavilion.
blender -b --factory-startup --python blender_fix_cairo_tower_base.py -- <CairoTower.glb>"""
import bpy, os, sys

path = sys.argv[sys.argv.index("--") + 1]
PAVILION, BLOCK_TOP = 1.85, 6.09
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=path)
shift = BLOCK_TOP - PAVILION
moved = 0
for o in bpy.context.scene.objects:
    if o.type != "MESH":
        continue
    mw, inv = o.matrix_world, o.matrix_world.inverted()
    for v in o.data.vertices:
        w = mw @ v.co
        if w.z <= PAVILION:
            continue
        w.z = PAVILION if w.z <= BLOCK_TOP + 1e-4 else w.z - shift
        v.co = inv @ w
        moved += 1
    o.data.update()
    while len(o.data.uv_layers) > 1:                      # glTFast reads UV0-1 only
        o.data.uv_layers.remove(o.data.uv_layers[len(o.data.uv_layers) - 1])
bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=False, export_apply=True)
with open(path, "r+b") as fh:
    fh.flush(); os.fsync(fh.fileno())
print("TOWER_BASE_FIXED moved", moved)
