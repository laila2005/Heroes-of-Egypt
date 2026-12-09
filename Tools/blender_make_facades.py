"""Generate tiling Cairo building-facade textures (albedo) from the CC0 plaster photos.

Run:  blender --background --factory-startup --python blender_make_facades.py
Each texture covers 12 m wide x 24 m tall (4 bays x 1 shop floor + 6 upper floors), 1024 x 2048 px.
The city mesh UVs are in metres, so in Unity set material tiling to (1/12, 1/24).
Styles:
  Downtown  - cream/ochre belle-epoque blocks: tall shuttered windows, balconies with railings, cornices, shop fronts.
  OldCairo  - worn ochre/beige plaster: small irregular windows, wooden mashrabiya, AC units, shops with painted doors.
"""
import bpy, numpy as np, os, random

ROOT = r"G:\GTA Egypt\HeroesOfEgypt\Assets\_Project"
TEX = os.path.join(ROOT, r"ThirdParty\PolyHaven\Textures")
OUT = os.path.join(ROOT, r"Art\Environment\Facades")
os.makedirs(OUT, exist_ok=True)

W, H = 1024, 2048
PPM = W / 12.0                         # pixels per metre
GROUND_H, FLOOR_H, BAYS, BAY_W = 3.6, 3.4, 4, 3.0


def load_rgb(name):
    p = os.path.join(TEX, name, f"{name}_diff_2k.jpg")
    img = bpy.data.images.load(p)
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)[:, :, :3].copy()     # row 0 = bottom


def tiled(src, metres, calm=0.45):
    """Box-filter src (covering `metres` x `metres`) down to canvas resolution, tile it, and calm its contrast."""
    sh, sw = src.shape[:2]
    target = int(round(metres * PPM))                 # pixels per tile on the canvas
    f = max(1, sw // target)
    small = src[: (sh // f) * f, : (sw // f) * f].reshape(sh // f, f, sw // f, f, 3).mean(axis=(1, 3))
    small = small[:target, :target]
    mean = small.reshape(-1, 3).mean(axis=0)
    small = small * (1 - calm) + mean * calm            # keep the plaster feel, lose the heavy blotches
    reps_y = H // small.shape[0] + 1; reps_x = W // small.shape[1] + 1
    return np.tile(small, (reps_y, reps_x, 1))[:H, :W]


class Canvas:
    def __init__(self, base):
        self.a = base

    def px(self, m):
        return int(round(m * PPM))

    def rect(self, x0, y0, x1, y1, col, alpha=1.0, wrap=True):
        X0, X1, Y0, Y1 = self.px(x0), self.px(x1), self.px(y0), self.px(y1)
        Y0, Y1 = max(0, Y0), min(H, Y1)
        if Y1 <= Y0 or X1 <= X0:
            return
        cols = np.arange(X0, X1) % W if wrap else np.clip(np.arange(X0, X1), 0, W - 1)
        region = self.a[Y0:Y1][:, cols]
        c = np.array(col, np.float32)
        self.a[Y0:Y1, cols] = region * (1 - alpha) + c * alpha

    def shade(self, x0, y0, x1, y1, factor):
        X0, X1, Y0, Y1 = self.px(x0), self.px(x1), self.px(y0), self.px(y1)
        Y0, Y1 = max(0, Y0), min(H, Y1)
        if Y1 > Y0 and X1 > X0:
            cols = np.arange(X0, X1) % W
            self.a[Y0:Y1, cols] *= factor

    def stripes_h(self, x0, y0, x1, y1, col_a, col_b, period):
        y = y0
        i = 0
        while y < y1:
            self.rect(x0, y, x1, min(y1, y + period / 2), col_a if i % 2 == 0 else col_b)
            y += period / 2
            i += 1

    def grid(self, x0, y0, x1, y1, col_bg, col_line, cell, line):
        self.rect(x0, y0, x1, y1, col_bg)
        x = x0
        while x <= x1:
            self.rect(x, y0, x + line, y1, col_line); x += cell
        y = y0
        while y <= y1:
            self.rect(x0, y, x1, y + line, col_line); y += cell


def glass(c, x0, y0, x1, y1, lit=False):
    if lit:
        c.rect(x0, y0, x1, y1, (0.95, 0.72, 0.38))                    # warm room light (night look in daylight is subtle)
        c.rect(x0, y0 + (y1 - y0) * 0.6, x1, y1, (0.85, 0.62, 0.32))
    else:
        c.rect(x0, y0, x1, y1, (0.09, 0.11, 0.14))
        c.rect(x0, y0 + (y1 - y0) * 0.55, x1, y1, (0.22, 0.27, 0.33), 0.8)  # sky reflection near the top
    c.rect(x0 + (x1 - x0) / 2 - 0.03, y0, x0 + (x1 - x0) / 2 + 0.03, y1, (0.25, 0.2, 0.15))  # mullion


def shop_front(c, rnd, x0, x1, style):
    y0, y1 = 0.0, GROUND_H
    c.rect(x0, y0, x1, y1, (0.2, 0.19, 0.18))                                   # opening frame
    sign_cols = [(0.75, 0.12, 0.1), (0.1, 0.35, 0.65), (0.1, 0.45, 0.25), (0.85, 0.65, 0.1), (0.95, 0.95, 0.9)]
    sc = rnd.choice(sign_cols)
    c.rect(x0 + 0.1, 2.85, x1 - 0.1, 3.45, sc)                                  # sign band
    for k in range(rnd.randint(3, 6)):                                          # "lettering"
        lx = x0 + 0.35 + k * 0.38
        if lx + 0.25 < x1 - 0.3:
            c.rect(lx, 3.0, lx + 0.25, 3.3, (1, 1, 1) if sum(sc) < 1.6 else (0.1, 0.1, 0.1), 0.85)
    if rnd.random() < 0.55:                                                     # rolled-down shutter
        base = rnd.choice([(0.55, 0.56, 0.58), (0.42, 0.5, 0.45), (0.38, 0.45, 0.6)])
        c.stripes_h(x0 + 0.15, 0.0, x1 - 0.15, 2.75, base, tuple(v * 0.78 for v in base), 0.09)
        c.shade(x0 + 0.15, 0.0, x1 - 0.15, 0.9, 0.85)                           # dirt at the bottom
    else:                                                                       # open shop: bright interior + goods
        c.rect(x0 + 0.15, 0.0, x1 - 0.15, 2.75, (0.75, 0.6, 0.42))
        for k in range(10):
            gx = x0 + 0.25 + rnd.random() * (x1 - x0 - 0.7)
            gy = 0.2 + rnd.random() * 2.0
            c.rect(gx, gy, gx + 0.3, gy + 0.25, (rnd.random(), rnd.random() * 0.8, rnd.random() * 0.6))
        c.rect(x0 + 0.15, 2.55, x1 - 0.15, 2.75, (0.98, 0.95, 0.85))           # shop light strip
    if style == "old" and rnd.random() < 0.5:                                    # painted wooden door instead
        dc = rnd.choice([(0.12, 0.42, 0.55), (0.2, 0.45, 0.25), (0.55, 0.3, 0.15)])
        c.rect(x0 + 0.6, 0.0, x0 + 1.6, 2.4, dc)
        c.rect(x0 + 1.05, 0.0, x0 + 1.15, 2.4, tuple(v * 0.6 for v in dc))


def downtown_floor(c, rnd, fy, bay_x0, balcony, lit):
    wx0, wx1 = bay_x0 + 0.85, bay_x0 + 2.15
    wy0, wy1 = fy + 0.55, fy + 2.85
    c.rect(wx0 - 0.12, wy0 - 0.12, wx1 + 0.12, wy1 + 0.25, (0.93, 0.9, 0.82))   # moulded surround
    c.rect(wx0 - 0.2, wy1 + 0.12, wx1 + 0.2, wy1 + 0.32, (0.97, 0.94, 0.87))    # pediment
    c.shade(wx0 - 0.2, wy1 + 0.07, wx1 + 0.2, wy1 + 0.12, 0.7)
    glass(c, wx0, wy0, wx1, wy1, lit)
    if rnd.random() < 0.6:                                                      # wooden louvred shutters, half open
        sc = rnd.choice([(0.25, 0.32, 0.22), (0.35, 0.22, 0.14), (0.42, 0.4, 0.33)])
        c.stripes_h(wx0, wy0, wx0 + 0.45, wy1, sc, tuple(v * 0.7 for v in sc), 0.1)
        c.stripes_h(wx1 - 0.45, wy0, wx1, wy1, sc, tuple(v * 0.7 for v in sc), 0.1)
    if balcony:
        c.shade(bay_x0 + 0.35, fy + 0.05, bay_x0 + 2.65, fy + 0.4, 0.6)        # shadow under slab
        c.rect(bay_x0 + 0.35, fy + 0.4, bay_x0 + 2.65, fy + 0.58, (0.88, 0.86, 0.8))
        x = bay_x0 + 0.4
        while x < bay_x0 + 2.6:                                                 # iron railing
            c.rect(x, fy + 0.58, x + 0.035, fy + 1.55, (0.08, 0.08, 0.08))
            x += 0.12
        c.rect(bay_x0 + 0.35, fy + 1.5, bay_x0 + 2.65, fy + 1.58, (0.08, 0.08, 0.08))
    if rnd.random() < 0.15:                                                     # satellite dish / AC
        c.rect(bay_x0 + 2.3, fy + 2.2, bay_x0 + 2.9, fy + 2.6, (0.82, 0.82, 0.8))


def oldcairo_floor(c, rnd, fy, bay_x0, lit):
    jitter = rnd.uniform(-0.25, 0.25)
    if rnd.random() < 0.3:                                                      # mashrabiya bay window
        mx0, mx1 = bay_x0 + 0.6 + jitter, bay_x0 + 2.3 + jitter
        my0, my1 = fy + 0.6, fy + 2.7
        c.shade(mx0 - 0.1, my0 - 0.35, mx1 + 0.1, my0, 0.65)
        c.grid(mx0, my0, mx1, my1, (0.32, 0.19, 0.1), (0.18, 0.1, 0.05), 0.11, 0.035)
        c.rect(mx0 - 0.08, my1, mx1 + 0.08, my1 + 0.15, (0.25, 0.15, 0.08))
        c.rect(mx0 - 0.08, my0 - 0.12, mx1 + 0.08, my0, (0.25, 0.15, 0.08))
        return
    if rnd.random() < 0.2:
        return                                                                  # blank wall section
    wx0, wx1 = bay_x0 + 0.95 + jitter, bay_x0 + 1.95 + jitter
    wy0, wy1 = fy + 1.0, fy + 2.35
    c.rect(wx0 - 0.1, wy0 - 0.1, wx1 + 0.1, wy1 + 0.1, (0.55, 0.42, 0.3))     # wooden frame
    glass(c, wx0, wy0, wx1, wy1, lit)
    if rnd.random() < 0.45:
        sc = rnd.choice([(0.15, 0.4, 0.5), (0.3, 0.45, 0.25), (0.45, 0.3, 0.18)])
        c.stripes_h(wx0, wy0, wx1, wy1, sc, tuple(v * 0.7 for v in sc), 0.12)
    c.shade(wx0, wy0 - 0.9, wx1, wy0 - 0.1, 0.88)                               # rain streak
    if rnd.random() < 0.35:                                                     # split AC unit
        ax = wx1 + 0.2
        c.rect(ax, fy + 1.2, ax + 0.75, fy + 1.7, (0.86, 0.86, 0.84))
        c.rect(ax + 0.05, fy + 1.25, ax + 0.7, fy + 1.32, (0.55, 0.55, 0.55))
    if rnd.random() < 0.2:                                                      # laundry line
        c.rect(wx0 - 0.3, wy0 - 0.25, wx1 + 0.3, wy0 - 0.22, (0.2, 0.2, 0.2))
        for k in range(4):
            lx = wx0 - 0.2 + k * 0.35
            c.rect(lx, wy0 - 0.75, lx + 0.25, wy0 - 0.25, (rnd.random(), rnd.random(), rnd.random()))


def brick_floor(c, rnd, fy, bay_x0, lit):
    """Unplastered red-brick infill: plain openings, some with aluminium frames, some still empty."""
    wx0, wx1 = bay_x0 + 0.9 + rnd.uniform(-0.15, 0.15), bay_x0 + 2.05 + rnd.uniform(-0.15, 0.15)
    wy0, wy1 = fy + 0.95, fy + 2.35
    kind = rnd.random()
    if kind < 0.2:                                                    # unfinished: dark empty opening
        c.rect(wx0, wy0, wx1, wy1, (0.07, 0.06, 0.05))
    else:
        c.rect(wx0 - 0.05, wy0 - 0.05, wx1 + 0.05, wy1 + 0.05, (0.72, 0.72, 0.70))   # aluminium frame
        glass(c, wx0, wy0, wx1, wy1, lit)
        if rnd.random() < 0.4:
            sc = rnd.choice([(0.55, 0.55, 0.52), (0.3, 0.45, 0.25), (0.6, 0.5, 0.35)])
            c.stripes_h(wx0, wy0, wx1, wy0 + (wy1 - wy0) * rnd.uniform(0.4, 1.0), sc, tuple(v * 0.75 for v in sc), 0.1)
    if rnd.random() < 0.35:                                           # split AC
        c.rect(wx1 + 0.2, fy + 1.2, wx1 + 0.95, fy + 1.7, (0.86, 0.86, 0.84))
    if rnd.random() < 0.25:                                           # small concrete balcony slab + railing
        c.shade(bay_x0 + 0.5, fy + 0.15, bay_x0 + 2.5, fy + 0.45, 0.6)
        c.rect(bay_x0 + 0.5, fy + 0.45, bay_x0 + 2.5, fy + 0.6, (0.62, 0.62, 0.6))
        x = bay_x0 + 0.55
        while x < bay_x0 + 2.45:
            c.rect(x, fy + 0.6, x + 0.03, fy + 1.45, (0.12, 0.12, 0.12)); x += 0.14
        c.rect(bay_x0 + 0.5, fy + 1.42, bay_x0 + 2.5, fy + 1.48, (0.12, 0.12, 0.12))


def concrete_frame(c, floors):
    grey, dark = (0.58, 0.57, 0.55), (0.45, 0.44, 0.42)
    for f in range(floors + 1):                                       # floor beams
        y = GROUND_H + f * FLOOR_H
        c.rect(0, y - 0.18, 12, y + 0.17, grey)
        c.shade(0, y - 0.24, 12, y - 0.18, 0.7)
    for b in range(BAYS + 1):                                         # columns
        x = b * BAY_W
        c.rect(x - 0.16, GROUND_H, x + 0.16, 24, grey)
        c.rect(x + 0.1, GROUND_H, x + 0.16, 24, dark)


def modern_facade(c, rnd, style, floors, tint):
    """Modern Cairo: glass office towers, modern apartment blocks, commercial buildings with big signs."""
    if style == "glass":
        H_ = c.a.shape[0]
        ys = np.arange(H_, dtype=np.float32)[:, None] / PPM
        sky = np.clip((ys % FLOOR_H) / FLOOR_H, 0, 1)                   # reflection gradient per floor
        base = np.array(tint, np.float32)
        c.a[:] = np.broadcast_to(base[None, None, :] * (0.55 + 0.45 * sky)[:, :, None], c.a.shape)
        for f in range(floors + 1):                                    # dark spandrel bands
            y = GROUND_H + f * FLOOR_H
            c.rect(0, y - 0.45, 12, y + 0.15, (0.16, 0.18, 0.2))
        x = 0.0
        while x <= 12.0:                                               # aluminium mullions
            c.rect(x - 0.04, GROUND_H, x + 0.04, 24, (0.62, 0.64, 0.66)); x += 1.5
        c.rect(0, 0, 12, GROUND_H, (0.25, 0.3, 0.33))                  # glass lobby
        c.rect(0, 0, 12, 0.3, (0.3, 0.3, 0.3))
        for k in range(4):
            c.rect(1 + k * 3, 0, 1.08 + k * 3, GROUND_H - 0.2, (0.6, 0.62, 0.64))
        c.rect(4.6, 0, 7.4, 2.6, (0.12, 0.14, 0.16))                   # entrance doors
        c.rect(3.5, GROUND_H - 0.75, 8.5, GROUND_H - 0.2, (0.9, 0.9, 0.92))   # company name band
        return
    if style == "modernres":
        for f in range(floors):
            fy = GROUND_H + f * FLOOR_H
            for b in range(2):                                         # two wide units per floor
                x0 = b * 6.0
                wx0, wx1 = x0 + 0.8, x0 + 4.4
                c.rect(wx0, fy + 0.35, wx1, fy + 2.55, (0.68, 0.7, 0.72))          # aluminium sliding doors
                glass(c, wx0 + 0.08, fy + 0.43, wx1 - 0.08, fy + 2.47, rnd.random() < 0.12)
                c.rect(wx0 + (wx1 - wx0) / 2 - 0.04, fy + 0.4, wx0 + (wx1 - wx0) / 2 + 0.04, fy + 2.5, (0.68, 0.7, 0.72))
                if rnd.random() < 0.5:
                    c.rect(x0 + 4.7, fy + 1.3, x0 + 5.5, fy + 1.8, (0.88, 0.88, 0.86))   # AC unit
            c.shade(0, fy - 0.05, 12, fy + 0.2, 0.62)                  # continuous balcony slab + shadow
            c.rect(0, fy + 0.2, 12, fy + 0.42, (0.93, 0.93, 0.9))
            c.rect(0, fy + 0.42, 12, fy + 1.4, (0.6, 0.72, 0.78), 0.45)        # glass railing
            c.rect(0, fy + 1.36, 12, fy + 1.42, (0.75, 0.76, 0.78))
            c.rect(5.6, fy + 0.42, 6.4, fy + FLOOR_H - 0.1, tuple(np.clip(np.array(tint) * 0.75, 0, 1)))  # accent column
        for k in range(4):                                             # ground floor: shops with glass fronts
            x0 = k * 3.0
            c.rect(x0 + 0.2, 0.0, x0 + 2.8, 3.0, (0.2, 0.22, 0.24))
            glass(c, x0 + 0.3, 0.1, x0 + 2.7, 2.9, True)
            c.rect(x0 + 0.2, 3.0, x0 + 2.8, 3.5, rnd.choice([(0.8, 0.1, 0.1), (0.1, 0.35, 0.7), (0.95, 0.75, 0.1), (0.1, 0.5, 0.3)]))
        return
    if style == "commercial":
        for f in range(floors):                                        # ribbon windows
            fy = GROUND_H + f * FLOOR_H
            c.rect(0.3, fy + 0.9, 11.7, fy + 2.3, (0.5, 0.52, 0.55))
            glass(c, 0.35, fy + 0.95, 11.65, fy + 2.25, rnd.random() < 0.2)
            x = 0.35
            while x < 11.7:
                c.rect(x, fy + 0.95, x + 0.06, fy + 2.25, (0.5, 0.52, 0.55)); x += 1.9
        for k in range(2):                                             # huge billboards
            by = GROUND_H + rnd.choice([1, 2, 3]) * FLOOR_H + 0.2
            bx = 0.6 + k * 5.8
            col = rnd.choice([(0.85, 0.1, 0.15), (0.05, 0.35, 0.75), (0.98, 0.78, 0.05), (0.1, 0.55, 0.3), (0.95, 0.45, 0.05)])
            c.rect(bx, by, bx + 5.0, by + 2.8, col)
            c.rect(bx + 0.3, by + 0.4, bx + 2.4, by + 2.4, (1, 1, 1), 0.9)
            for j in range(3):
                c.rect(bx + 2.7, by + 0.5 + j * 0.7, bx + 4.6, by + 0.9 + j * 0.7, (1, 1, 1) if sum(col) < 1.8 else (0.1, 0.1, 0.1))
        for k in range(2):                                             # big shop windows on the ground floor
            x0 = k * 6.0
            c.rect(x0 + 0.2, 0.0, x0 + 5.8, 3.2, (0.18, 0.18, 0.2))
            glass(c, x0 + 0.3, 0.1, x0 + 5.7, 3.1, True)
        c.rect(0, 3.2, 12, 3.6, (0.15, 0.15, 0.17))
        return


def make(name, plaster, tint, style, seed):
    rnd = random.Random(seed)
    base = tiled(load_rgb(plaster), 1.6 if style == "brick" else 3.0, calm=0.15 if style == "brick" else 0.45) * np.array(tint, np.float32)
    c = Canvas(base)
    if style in ("glass", "modernres", "commercial"):
        floors_m = int(round((24 - GROUND_H) / FLOOR_H))
        modern_facade(c, rnd, style, floors_m, tint)
        c.a = np.clip(c.a, 0, 1)
        img = bpy.data.images.new(name, W, H, alpha=False)
        rgba = np.ones((H, W, 4), np.float32); rgba[:, :, :3] = c.a
        img.pixels.foreach_set(rgba.ravel())
        path = os.path.join(OUT, name + ".png")
        img.filepath_raw = path; img.file_format = "PNG"; img.save()
        with open(path, "r+b") as fh:
            fh.flush(); os.fsync(fh.fileno())
        print("FACADE", path, os.path.getsize(path))
        return
    # ground-floor plinth and shops
    c.rect(0, 0, 12, 0.35, tuple(np.array(tint) * 0.45))
    for b in range(BAYS):
        x0 = b * BAY_W
        shop_front(c, rnd, x0 + 0.2, x0 + BAY_W - 0.2, style)
    c.rect(0, GROUND_H - 0.1, 12, GROUND_H + 0.12, tuple(np.clip(np.array(tint) * 1.1, 0, 1)))
    # upper floors
    floors = int(round((24 - GROUND_H) / FLOOR_H))
    for f in range(floors):
        fy = GROUND_H + f * FLOOR_H
        if style == "downtown":
            c.rect(0, fy + FLOOR_H - 0.12, 12, fy + FLOOR_H + 0.04, tuple(np.clip(np.array(tint) * 1.12, 0, 1)))  # cornice
            c.shade(0, fy + FLOOR_H - 0.2, 12, fy + FLOOR_H - 0.12, 0.75)
            balcony_floor = (f % 2 == 0)
        for b in range(BAYS):
            lit = rnd.random() < 0.12
            if style == "brick":
                brick_floor(c, rnd, fy, b * BAY_W, lit)
            elif style == "downtown":
                downtown_floor(c, rnd, fy, b * BAY_W, balcony_floor and rnd.random() < 0.85, lit)
            else:
                oldcairo_floor(c, rnd, fy, b * BAY_W, lit)
    if style == "brick":
        concrete_frame(c, floors)
    # grime: darker towards the bottom, slight variation
    ys = np.arange(H, dtype=np.float32)[:, None] / PPM
    c.a *= (0.82 + 0.18 * np.clip(ys / 6.0, 0, 1))[:, :, None]
    noise = np.random.default_rng(seed).normal(1.0, 0.025, (H // 64 + 2, W // 64 + 2)).astype(np.float32)
    yi = np.arange(H) / 64.0; xi = np.arange(W) / 64.0           # bilinear upsample = soft weathering patches
    y0 = yi.astype(int); x0 = xi.astype(int); fy = (yi - y0)[:, None]; fx = (xi - x0)[None, :]
    n = (noise[y0][:, x0] * (1 - fy) * (1 - fx) + noise[y0 + 1][:, x0] * fy * (1 - fx)
         + noise[y0][:, x0 + 1] * (1 - fy) * fx + noise[y0 + 1][:, x0 + 1] * fy * fx)
    c.a *= n[:, :, None]
    c.a = np.clip(c.a, 0, 1)

    img = bpy.data.images.new(name, W, H, alpha=False)
    rgba = np.ones((H, W, 4), np.float32); rgba[:, :, :3] = c.a
    img.pixels.foreach_set(rgba.ravel())
    path = os.path.join(OUT, name + ".png")
    img.filepath_raw = path; img.file_format = "PNG"; img.save()
    with open(path, "r+b") as fh:          # make sure the PNG is really on disk (the drive lost data on a restart)
        fh.flush(); os.fsync(fh.fileno())
    print("FACADE", path, os.path.getsize(path))


make("Facade_Downtown_Cream", "painted_plaster_wall", (1.05, 1.0, 0.88), "downtown", 11)
make("Facade_Downtown_Ochre", "white_rough_plaster", (0.95, 0.82, 0.62), "downtown", 12)
make("Facade_OldCairo_Ochre", "yellow_plaster", (1.0, 0.82, 0.6), "old", 21)
make("Facade_OldCairo_Beige", "rough_plaster_brick", (1.0, 0.93, 0.8), "old", 22)
make("Facade_OldCairo_RedBrick", "red_bricks_04", (1.0, 0.95, 0.9), "brick", 31)
make("Facade_OldCairo_Pink", "white_rough_plaster", (1.0, 0.8, 0.78), "old", 32)
make("Facade_OldCairo_PaleBlue", "white_rough_plaster", (0.82, 0.92, 1.0), "old", 33)
make("Facade_Downtown_GreyStone", "old_sandstone_02", (0.82, 0.82, 0.8), "downtown", 34)
make("Facade_Downtown_White", "white_rough_plaster", (1.08, 1.06, 1.02), "downtown", 35)
make("Facade_Modern_Glass", "white_rough_plaster", (0.35, 0.55, 0.62), "glass", 41)
make("Facade_Modern_Apartment", "white_rough_plaster", (1.0, 0.97, 0.92), "modernres", 42)
make("Facade_Modern_Commercial", "concrete_floor_worn_001", (0.85, 0.86, 0.88), "commercial", 43)
print("FACADES_DONE")
