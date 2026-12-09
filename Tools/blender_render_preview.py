"""Render a quick CPU (Cycles) preview of a .blend: blender -b file.blend --python blender_render_preview.py -- out.png"""
import bpy, sys
out = sys.argv[sys.argv.index("--") + 1]
s = bpy.context.scene
if s.world is None:
    s.world = bpy.data.worlds.new("Sky")
s.world.use_nodes = True
bg = s.world.node_tree.nodes.get("Background")
bg.inputs["Color"].default_value = (0.55, 0.65, 0.80, 1); bg.inputs["Strength"].default_value = 0.6
s.render.engine = "CYCLES"; s.cycles.device = "CPU"; s.cycles.samples = 16; s.cycles.use_denoising = True
s.render.resolution_x, s.render.resolution_y = 1280, 720
s.render.filepath = out
bpy.ops.render.render(write_still=True)
print("RENDERED", out)
