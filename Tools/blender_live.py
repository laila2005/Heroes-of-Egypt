"""
Live Blender session for designing the characters together.

Start Blender with it:
    blender [file.blend] --python Tools/blender_live.py

Inside Blender it polls Captures/blender_live/ for cmd_<id>.py files, runs each one in a shared namespace (variables
persist from one command to the next, so a build can be sent step by step) and writes the printed output to
res_<id>.txt. The viewport shows what is being worked on ("Claude: ..."), so whoever watches can follow along, and
can orbit, inspect or edit the model at any time between steps.

Helpers available to the commands: status(text), redraw(), shot(path), frame(objects, view), shading(mode),
object_mode(), view3d().
Send commands with Tools/live_send.py.
"""
import bpy, os, io, sys, time, traceback, contextlib
import blf

LIVE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Captures", "blender_live"))
os.makedirs(LIVE, exist_ok=True)
TOOLS = os.path.dirname(os.path.abspath(__file__))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

STATE = {"text": "Claude: connected - ready", "sub": ""}
NS = {"bpy": bpy, "__name__": "__live__"}


def view3d():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == 'VIEW_3D':
                r = next((r for r in a.regions if r.type == 'WINDOW'), None)
                if r:
                    return w, a, r
    return None, None, None


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()
    try:
        w, a, r = view3d()
        if w:
            with bpy.context.temp_override(window=w, area=a, region=r):
                bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)
    except Exception:
        pass


def status(text, sub=""):
    STATE["text"] = "Claude: " + text
    STATE["sub"] = sub
    print("[status]", text, sub)
    redraw()


def object_mode():
    w, a, r = view3d()
    ob = bpy.context.view_layer.objects.active
    if ob and ob.mode != 'OBJECT' and w:
        with bpy.context.temp_override(window=w, area=a, region=r, active_object=ob, object=ob):
            bpy.ops.object.mode_set(mode='OBJECT')


def shading(mode='MATERIAL'):
    w, a, r = view3d()
    if a:
        a.spaces.active.shading.type = mode
        if mode == 'SOLID':
            a.spaces.active.shading.color_type = 'MATERIAL'


def frame(objects=None, view='FRONT', zoom_out=0):
    w, a, r = view3d()
    if not w:
        return
    with bpy.context.temp_override(window=w, area=a, region=r):
        if view:
            bpy.ops.view3d.view_axis(type=view)
        if objects:
            for o in bpy.context.view_layer.objects:
                o.select_set(False)
            for o in objects:
                if o and o.name in bpy.context.view_layer.objects:
                    o.select_set(True)
            bpy.ops.view3d.view_selected()
            for o in objects:
                if o and o.name in bpy.context.view_layer.objects:
                    o.select_set(False)
        for _ in range(zoom_out):
            bpy.ops.view3d.zoom(delta=-1)
    redraw()


def orbit(degrees=30.0, pitch=0.0):
    w, a, r = view3d()
    if not w:
        return
    with bpy.context.temp_override(window=w, area=a, region=r):
        if degrees:
            bpy.ops.view3d.view_orbit(angle=__import__("math").radians(degrees), type='ORBITRIGHT')
        if pitch:
            bpy.ops.view3d.view_orbit(angle=__import__("math").radians(pitch), type='ORBITUP')
    redraw()


def shot(path):
    """A screenshot of the 3D viewport (what the person watching sees)."""
    w, a, r = view3d()
    if not w:
        return
    redraw()
    with bpy.context.temp_override(window=w, area=a, region=r):
        bpy.ops.screen.screenshot_area(filepath=path)


def _draw():
    # bottom left of the viewport (the top left has Blender's own view info)
    blf.enable(0, blf.SHADOW)
    blf.shadow(0, 5, 0.0, 0.0, 0.0, 0.85)
    blf.shadow_offset(0, 1, -1)
    blf.size(0, 24)
    blf.color(0, 1.0, 0.82, 0.32, 1.0)
    blf.position(0, 64, 64, 0)
    blf.draw(0, STATE["text"])
    if STATE["sub"]:
        blf.size(0, 17)
        blf.color(0, 0.93, 0.93, 0.93, 0.95)
        blf.position(0, 64, 36, 0)
        blf.draw(0, STATE["sub"])
    blf.disable(0, blf.SHADOW)


if not getattr(bpy, "_hoe_live_handler", None):
    bpy._hoe_live_handler = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_PIXEL')


def _poll():
    try:
        files = sorted(f for f in os.listdir(LIVE) if f.startswith("cmd_") and f.endswith(".py"))
        if not files:
            return 0.25
        f = files[0]
        path = os.path.join(LIVE, f)
        cid = f[4:-3]
        try:
            code = open(path, encoding="utf-8").read()
        except Exception:
            return 0.25          # still being written
        os.remove(path)
        buf = io.StringIO()
        ok = True
        t0 = time.time()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                exec(compile(code, f, "exec"), NS)
            except Exception:
                traceback.print_exc(file=buf)
                ok = False
        with open(os.path.join(LIVE, f"res_{cid}.txt"), "w", encoding="utf-8") as fh:
            fh.write(buf.getvalue() + f"\n{'OK' if ok else 'FAILED'} {time.time() - t0:.1f}s\n")
        redraw()
    except Exception:
        traceback.print_exc()
    return 0.15


NS.update(dict(status=status, redraw=redraw, shot=shot, frame=frame, orbit=orbit, shading=shading,
               object_mode=object_mode, view3d=view3d, LIVE=LIVE, TOOLS=TOOLS))
bpy.app.timers.register(_poll, first_interval=1.0, persistent=True)
print("[HoE live] listening on", LIVE)
