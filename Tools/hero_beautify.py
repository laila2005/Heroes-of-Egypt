"""
Shared "beautify" steps for the two player heroes, used by blender_build_nour_hijabi.py and blender_build_zain.py.

The cast comes from the Quaternius modular characters (flat-shaded low poly). The heroes get a softer, more expressive
stylised look on top of that, in the spirit of stylised cartoon game characters:
  * a smaller, softer nose and slightly bigger eyes
  * one level of Catmull-Clark subdivision on the head, body, legs and shoes (rounder shapes), smooth shading with
    crisp creases only where the surface really folds
  * eyes with a white, a warm iris, a pupil and two catchlights (so they look alive), and a fine lash line

Everything works in world space on the rest pose (the FBX import puts the character at the origin).
"""
import bpy, bmesh, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def _slot(obj, name):
    names = [m.name if m else None for m in obj.data.materials]
    return names.index(name) if name in names else -1


def material_verts(obj, name):
    i = _slot(obj, name)
    s = set()
    for p in obj.data.polygons:
        if p.material_index == i: s.update(p.vertices)
    return s


def soften_nose(head, skin_name, amount=0.45, y_base=-0.160, z0=1.628, z1=1.682, half_w=0.026):
    """Pull the nose back toward the face (amount = share of its protrusion removed)."""
    mw, mi = head.matrix_world, head.matrix_world.inverted()
    n = 0
    for i in material_verts(head, skin_name):
        v = head.data.vertices[i]
        co = mw @ v.co
        if co.y >= y_base or abs(co.x) > half_w or not (z0 < co.z < z1): continue
        w = (1 - smoothstep(half_w * 0.45, half_w, abs(co.x))) * smoothstep(z0, z0 + 0.010, co.z) * (1 - smoothstep(z1 - 0.014, z1, co.z))
        co.y += (y_base - co.y) * amount * w
        v.co = mi @ co
        n += 1
    return n


def enlarge_eyes(head, eye_name, sx=1.15, sz=1.22):
    """Scale each eye about its centre (wider and a bit taller)."""
    mw, mi = head.matrix_world, head.matrix_world.inverted()
    ev = material_verts(head, eye_name)
    for side in (-1.0, 1.0):
        ids = [i for i in ev if (mw @ head.data.vertices[i].co).x * side > 0]
        if not ids: continue
        c = sum((mw @ head.data.vertices[i].co for i in ids), Vector()) / len(ids)
        for i in ids:
            co = mw @ head.data.vertices[i].co
            d = co - c
            head.data.vertices[i].co = mi @ (c + Vector((d.x * sx, d.y, d.z * sz)))


def subdivide(obj, levels=1, crease_material_edges=(), crease=0.85):
    """Catmull-Clark subdivision, applied (vertex groups and UVs follow). Edges between a material in
    crease_material_edges and another material keep their line (eyes and brows stay crisp)."""
    if crease_material_edges:
        idx = {_slot(obj, n) for n in crease_material_edges} - {-1}
        bm = bmesh.new(); bm.from_mesh(obj.data)
        cl = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
        for e in bm.edges:
            if len(e.link_faces) == 2:
                a, b = e.link_faces[0].material_index, e.link_faces[1].material_index
                if a != b and (a in idx or b in idx): e[cl] = crease
        bm.to_mesh(obj.data); bm.free()
    mod = obj.modifiers.new("Subsurf", 'SUBSURF')
    mod.levels = levels; mod.render_levels = levels
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)
        bpy.ops.object.modifier_apply(modifier=mod.name)


def shade_smooth(obj, sharp_deg=62.0):
    bm = bmesh.new(); bm.from_mesh(obj.data)
    lim = math.radians(sharp_deg)
    for f in bm.faces: f.smooth = True
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0.0) > lim)
    bm.to_mesh(obj.data); bm.free()


def bind_head(obj, arm, bone="Head"):
    obj.parent = arm
    mod = obj.modifiers.new("Armature", 'ARMATURE'); mod.object = arm
    g = obj.vertex_groups.new(name=bone)
    g.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')


def eye_details(head, eye_name, name, mats, arm, iris_r=0.0092, pupil_r=0.0041, drop=0.0012, lash=None):
    """Iris, pupil and catchlights on each eye, plus an optional lash line along the upper lid.
    mats = (iris, pupil, shine[, lash]) materials. lash = (thickness_inner, thickness_outer) in metres."""
    mw = head.matrix_world
    hv = [mw @ v.co for v in head.data.vertices]
    ei = _slot(head, eye_name)
    eye_polys = [list(p.vertices) for p in head.data.polygons if p.material_index == ei]
    bvh = BVHTree.FromPolygons(hv, eye_polys)
    face_bvh = BVHTree.FromPolygons(hv, [list(p.vertices) for p in head.data.polygons])
    ev = set(i for p in eye_polys for i in p)
    bm = bmesh.new()

    def surf(x, z, lift, tree=None):
        hit = (tree or bvh).ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
        return hit[0].y - lift if hit[0] is not None else None

    def disc(cx, cz, r, lift, mi, n=18, ry=None):
        ry = ry or r
        cy = surf(cx, cz, lift)
        if cy is None: return
        cv = bm.verts.new((cx, cy, cz))
        ring = []
        for k in range(n):
            a = 2 * math.pi * k / n
            x, z = cx + r * math.cos(a), cz + ry * math.sin(a)
            y = surf(x, z, lift)
            ring.append(bm.verts.new((x, cy if y is None else y, z)))
        for k in range(n):
            f = bm.faces.new((cv, ring[k], ring[(k + 1) % n]))         # counter-clockwise seen from the front: faces -y
            f.material_index = mi

    for side in (-1.0, 1.0):
        pts = [hv[i] for i in ev if hv[i].x * side > 0]
        if not pts: continue
        cx = sum(p.x for p in pts) / len(pts)
        zs = [p.z for p in pts]
        cz = (min(zs) + max(zs)) * 0.5 - drop                                # the upper lid covers a little of the iris
        disc(cx, cz, iris_r, 0.0006, 0, ry=iris_r * 1.04)
        disc(cx, cz - 0.0004, pupil_r, 0.0010, 1)
        disc(cx + side * 0.0034, cz + 0.0040, 0.0022, 0.0014, 2, n=12)       # the big catchlight, up and out
        disc(cx - side * 0.0030, cz - 0.0036, 0.0010, 0.0014, 2, n=8)        # the small one, down and in
        if lash:
            # a fine dark line along the upper lid, a touch thicker at the outer corner
            xs = sorted(p.x for p in pts)
            x0, x1 = xs[0], xs[-1]
            def top(x):
                near = [p.z for p in pts if abs(p.x - x) < 0.004]
                return max(near) if near else None
            N = 9
            lo, hi = [], []
            for i in range(N):
                u = i / (N - 1)
                x = x0 + (x1 - x0) * (0.06 + 0.88 * u)
                zt = top(x)
                if zt is None: continue
                # thicker toward the outer corner (|x| larger)
                outer = u if side > 0 else 1.0 - u
                th = lash[0] + (lash[1] - lash[0]) * outer ** 1.4
                ylo = surf(x, zt - 0.0006, 0.0016, face_bvh); yhi = surf(x, zt + th, 0.0016, face_bvh)
                if ylo is None or yhi is None: continue
                lo.append(bm.verts.new((x, ylo, zt - 0.0006))); hi.append(bm.verts.new((x, yhi, zt + th)))
            for i in range(len(lo) - 1):
                f = bm.faces.new((lo[i], lo[i + 1], hi[i + 1], hi[i]))
                f.material_index = 3
    # make every face point to the front (-y), whatever the winding came out as
    bm.normal_update()
    back = [f for f in bm.faces if f.normal.y > 0]
    if back: bmesh.ops.reverse_faces(bm, faces=back)
    for f in bm.faces: f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    for m in mats: obj.data.materials.append(m)
    bind_head(obj, arm)
    return obj
