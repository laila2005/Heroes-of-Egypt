"""Recolour the Cairo Tower model to match the real tower (light grey-beige concrete lattice, light grey top,
dark smoked-glass restaurant band) and remove a stray helper cube. Edits the glb in place."""
import bpy, os
path = r"G:\GTA Egypt\HeroesOfEgypt\Assets\_Project\Art\Landmarks\CairoTower.glb"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=path)
for o in list(bpy.context.scene.objects):
    if o.type == "MESH" and o.name.startswith("Cube") and len(o.data.polygons) <= 12:
        bpy.data.objects.remove(o, do_unlink=True)
COLORS = {  # material name prefix -> (base colour, metallic, roughness, keep texture?)
    "Yellow_plaster_stucco_wall": ((0.74, 0.71, 0.66), 0.0, 0.8, False),   # the lattice: weathered concrete
    "tripo_mat": ((0.80, 0.77, 0.71), 0.0, 0.85, False),                   # base / pavilion stone
    "2048_Steel_Painted": ((0.82, 0.82, 0.80), 0.3, 0.5, False),          # top drum and balcony
    "Metal_material": ((0.62, 0.63, 0.65), 0.8, 0.4, False),
    "Blue_Smoked_Glass": ((0.16, 0.22, 0.28), 0.6, 0.15, False),           # restaurant glass band
    "2048_Plastic": ((0.12, 0.12, 0.13), 0.0, 0.6, False),
}
for m in bpy.data.materials:
    if not m.use_nodes: continue
    spec = next((v for k, v in COLORS.items() if m.name.startswith(k)), None)
    if not spec: continue
    col, metal, rough, keep = spec
    nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    if b is None: continue
    if not keep:
        for l in list(b.inputs["Base Color"].links): nt.links.remove(l)
        for l in list(b.inputs["Metallic"].links): nt.links.remove(l)
        for l in list(b.inputs["Roughness"].links): nt.links.remove(l)
    b.inputs["Base Color"].default_value = (*col, 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    print("RECOLOURED", m.name, col)
for o in bpy.context.scene.objects:
    if o.type == "MESH":
        while len(o.data.uv_layers) > 1:
            o.data.uv_layers.remove(o.data.uv_layers[len(o.data.uv_layers) - 1])
bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=False, export_apply=True,
                          export_image_format="JPEG", export_jpeg_quality=88)
with open(path, "r+b") as fh:
    fh.flush(); os.fsync(fh.fileno())
print("TOWER_DONE", os.path.getsize(path))
