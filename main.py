"""Cutest Kitten Picture Showdown — entry program.

Renders one 768x768 picture of a kitten in warm afternoon sunlight,
using only the Python standard library. Fully deterministic: a fixed
seed drives every random choice, and the output is byte-identical on
every run.

Scene: a big-faced orange-cream kitten fills most of the frame, large
amber eyes with bright catchlights looking straight at the viewer,
sitting on a sunny windowsill with a small red yarn ball beside one
paw and a tiny butterfly near the other.
"""

import math
import os
import random
import struct
import zlib

WIDTH = 768
HEIGHT = 768
SEED = 20261202
MAX_BYTES = 1048576

# Palette -----------------------------------------------------------------
BG_TOP = (255, 218, 170)
BG_BOTTOM = (243, 168, 96)
GLOW = (255, 240, 208)
BOKEH = (255, 242, 216)
SILL = (201, 138, 75)
SILL_HI = (233, 184, 120)
SILL_GRAIN = (170, 110, 55)
FUR = (246, 165, 92)
FUR_LIGHT = (249, 190, 126)
FUR_DARK = (232, 143, 62)
CREAM = (253, 235, 210)
EAR_INNER = (242, 160, 168)
OUTLINE = (122, 74, 33)
IRIS = (232, 150, 60)
IRIS_LIGHT = (249, 194, 94)
PUPIL = (30, 20, 14)
NOSE = (239, 125, 140)
BLUSH = (244, 150, 140)
WHISKER = (255, 243, 220)
YARN = (232, 75, 75)
YARN_DARK = (198, 52, 52)
WING = (245, 166, 35)
WING_DARK = (226, 138, 30)
BUTTERFLY_BODY = (90, 60, 40)
SHADOW = (120, 60, 20)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


class Canvas:
    """Row-based canvas; fills use fast slice assignment, blends use a
    per-pixel loop only where translucency is really needed."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.rows = [bytearray(w * 3) for _ in range(h)]

    def span(self, y, x0, x1, rgb):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(math.floor(x0)))
        x1 = min(self.w, int(math.ceil(x1)))
        if x1 <= x0:
            return
        row = self.rows[y]
        row[x0 * 3:x1 * 3] = bytes(rgb) * (x1 - x0)

    def blend_span(self, y, x0, x1, rgb, alpha):
        if alpha <= 0.0:
            return
        if alpha >= 1.0:
            self.span(y, x0, x1, rgb)
            return
        x0 = max(0, int(math.floor(x0)))
        x1 = min(self.w, int(math.ceil(x1)))
        if x1 <= x0 or y < 0 or y >= self.h:
            return
        row = self.rows[y]
        ia = int(round(alpha * 255))
        inv = 255 - ia
        r, g, b = rgb
        for i in range(x0 * 3, x1 * 3, 3):
            row[i] = (r * ia + row[i] * inv) // 255
            row[i + 1] = (g * ia + row[i + 1] * inv) // 255
            row[i + 2] = (b * ia + row[i + 2] * inv) // 255

    def circle(self, cx, cy, r, rgb):
        y0 = max(0, int(math.floor(cy - r)))
        y1 = min(self.h - 1, int(math.ceil(cy + r)))
        r2 = r * r
        for y in range(y0, y1 + 1):
            dy = (y + 0.5) - cy
            dx = math.sqrt(max(0.0, r2 - dy * dy))
            self.span(y, cx - dx, cx + dx, rgb)

    def circle_soft(self, cx, cy, r, rgb, feather=1.6, alpha=0.45):
        """Soft-edged circle: a faint halo, then the solid core."""
        y0 = max(0, int(math.floor(cy - r - feather)))
        y1 = min(self.h - 1, int(math.ceil(cy + r + feather)))
        r2 = (r + feather) * (r + feather)
        for y in range(y0, y1 + 1):
            dy = (y + 0.5) - cy
            dx = math.sqrt(max(0.0, r2 - dy * dy))
            self.blend_span(y, cx - dx, cx + dx, rgb, alpha)
        self.circle(cx, cy, r, rgb)

    def ellipse(self, cx, cy, rx, ry, rgb):
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(self.h - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            dy = ((y + 0.5) - cy) / ry
            dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            self.span(y, cx - dx, cx + dx, rgb)

    def ellipse_blend(self, cx, cy, rx, ry, rgb, alpha):
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(self.h - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            dy = ((y + 0.5) - cy) / ry
            dx = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            self.blend_span(y, cx - dx, cx + dx, rgb, alpha)

    def poly(self, pts, rgb):
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.ceil(min(ys))))
        y1 = min(self.h - 1, int(math.floor(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], rgb)

    def poly_blend(self, pts, rgb, alpha):
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.ceil(min(ys))))
        y1 = min(self.h - 1, int(math.floor(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.blend_span(y, xs[i], xs[i + 1], rgb, alpha)

    def line(self, x0, y0, x1, y1, rgb, width=1):
        x0 = int(round(x0))
        y0 = int(round(y0))
        x1 = int(round(x1))
        y1 = int(round(y1))
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            for wy in range(width):
                self.span(y0 + wy, x0, x0 + 1, rgb)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def curve(self, pts, rgb, width=2):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      rgb, width)

    def vignette(self, strength=0.16, band=90):
        # Top / bottom: per-row constant alpha spans.
        for y in range(band):
            a = strength * (1.0 - y / band) ** 2
            self.blend_span(y, 0, self.w, (60, 30, 10), a)
            self.blend_span(self.h - 1 - y, 0, self.w, (60, 30, 10), a)
        # Left / right: per-pixel alpha rising toward the edge.
        for y in range(self.h):
            row = self.rows[y]
            for x in range(band):
                a = strength * (1.0 - x / band) ** 2
                ia = int(round(a * 255))
                inv = 255 - ia
                for xx in (x, self.w - 1 - x):
                    i = xx * 3
                    row[i] = (60 * ia + row[i] * inv) // 255
                    row[i + 1] = (30 * ia + row[i + 1] * inv) // 255
                    row[i + 2] = (10 * ia + row[i + 2] * inv) // 255


def encode_png(canvas):
    raw = bytearray()
    for row in canvas.rows:
        raw.append(0)
        raw += row
    data = zlib.compress(bytes(raw), 6)

    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload +
                struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", data) + chunk(b"IEND", b""))


def render():
    rng = random.Random(SEED)
    c = Canvas(WIDTH, HEIGHT)

    # --- Warm background: peach-to-gold vertical gradient ------------------
    for y in range(HEIGHT):
        c.span(y, 0, WIDTH, lerp(BG_TOP, BG_BOTTOM, y / (HEIGHT - 1)))

    # --- Sun glow, top right ----------------------------------------------
    c.ellipse_blend(620, 95, 260, 190, GLOW, 0.10)
    c.ellipse_blend(620, 95, 180, 130, GLOW, 0.12)
    c.ellipse_blend(620, 95, 110, 80, GLOW, 0.14)

    # --- Soft bokeh ---------------------------------------------------------
    for (bx, by, br, ba) in [
            (90, 150, 45, 0.14), (680, 120, 55, 0.12), (120, 420, 35, 0.12),
            (700, 380, 40, 0.12), (60, 560, 28, 0.14), (720, 540, 30, 0.12),
            (330, 80, 30, 0.12), (560, 60, 22, 0.14), (150, 250, 20, 0.10),
            (640, 470, 24, 0.10)]:
        c.ellipse_blend(bx, by, br, br, BOKEH, ba)

    # --- Diagonal sunbeam ---------------------------------------------------
    c.poly_blend([(60, 0), (220, 0), (520, HEIGHT), (360, HEIGHT)],
                 (255, 244, 214), 0.10)
    c.poly_blend([(300, 0), (370, 0), (640, HEIGHT), (580, HEIGHT)],
                 (255, 244, 214), 0.07)

    # --- Windowsill ---------------------------------------------------------
    for y in range(600, HEIGHT):
        c.span(y, 0, WIDTH, SILL)
    c.span(600, 0, WIDTH, SILL_HI)
    c.span(601, 0, WIDTH, SILL_HI)
    c.line(0, 648, WIDTH, 648, SILL_GRAIN, 1)
    c.line(0, 700, WIDTH, 700, SILL_GRAIN, 1)
    c.line(0, 742, WIDTH, 742, SILL_GRAIN, 1)

    # Soft shadow where the kitten sits.
    c.ellipse_blend(384, 722, 285, 26, SHADOW, 0.18)

    # --- Chest / shoulders --------------------------------------------------
    c.ellipse(384, 645, 205, 115, FUR)
    c.ellipse(384, 660, 150, 90, FUR_LIGHT)

    # --- Ears (drawn before the head so their bases tuck under it) --------
    # Tall and wide-set so they read clearly above the fluffy head.
    c.poly([(205, 232), (272, 22), (372, 200)], FUR)
    c.poly([(563, 232), (496, 22), (396, 200)], FUR)
    c.poly([(244, 206), (280, 78), (342, 190)], EAR_INNER)
    c.poly([(524, 206), (488, 78), (426, 190)], EAR_INNER)

    # --- Head ---------------------------------------------------------------
    c.ellipse(384, 330, 250, 235, FUR)

    # Fluffy outline: small overlapping circles in soft fur shades only,
    # so the rim reads as fur, not a dotted border.
    tuft_cols = [FUR, FUR_LIGHT, (242, 176, 106)]
    for k in range(64):
        ang = 2.0 * math.pi * k / 64.0
        tx = 384 + 248 * math.cos(ang)
        ty = 330 + 233 * math.sin(ang)
        tr = rng.uniform(7, 13)
        c.circle(tx, ty, tr, rng.choice(tuft_cols))
    # Re-fill the face centre so tufts only roughen the rim.
    c.ellipse(384, 330, 238, 223, FUR)

    # Forehead tabby stripes.
    for sx in (348, 384, 420):
        c.ellipse(sx, 195, 9, 24, FUR_DARK)
    c.ellipse(366, 185, 7, 18, FUR_DARK)
    c.ellipse(402, 185, 7, 18, FUR_DARK)

    # Fur speckle on the forehead (deterministic dashes).
    for y in range(130, 272, 2):
        dy = (y - 330) / 235.0
        if abs(dy) >= 1.0:
            continue
        half = 250 * math.sqrt(1.0 - dy * dy)
        for _ in range(5):
            sx = rng.uniform(384 - half + 12, 384 + half - 12)
            col = rng.choice([FUR_DARK, FUR_LIGHT])
            c.span(y, sx, sx + rng.uniform(4, 8), col)

    # --- Muzzle, nose, mouth -----------------------------------------------
    c.ellipse(384, 445, 145, 90, CREAM)
    c.ellipse(384, 470, 95, 55, (253, 244, 228))

    # Eyes: big amber rounds with dark rims, pupils and catchlights.
    for ex in (300, 468):
        c.circle_soft(ex, 320, 58, OUTLINE)
        c.circle(ex, 320, 54, OUTLINE)
        c.circle(ex, 320, 50, IRIS)
        c.circle(ex, 312, 38, IRIS_LIGHT)
        c.circle(ex, 320, 24, PUPIL)
        c.circle(ex - 15, 304, 11, (255, 255, 255))
        c.circle(ex + 13, 332, 5, (255, 255, 255))

    # Nose + mouth.
    c.poly([(368, 415), (400, 415), (384, 440)], NOSE)
    c.circle(384, 418, 4, (250, 170, 180))
    c.curve([(384, 440), (372, 456), (356, 462)], OUTLINE, 2)
    c.curve([(384, 440), (396, 456), (412, 462)], OUTLINE, 2)

    # Blush.
    c.ellipse_blend(258, 448, 34, 20, BLUSH, 0.30)
    c.ellipse_blend(510, 448, 34, 20, BLUSH, 0.30)

    # Whiskers.
    for (wx0, wy0, wx1, wy1) in [
            (272, 428, 178, 412), (272, 444, 172, 444), (272, 460, 186, 476),
            (496, 428, 590, 412), (496, 444, 596, 444), (496, 460, 582, 476)]:
        c.line(wx0, wy0, wx1, wy1, WHISKER, 2)

    # --- Front paws on the sill ---------------------------------------------
    c.ellipse(305, 655, 56, 30, CREAM)
    c.ellipse(463, 655, 56, 30, CREAM)
    for px in (305, 463):
        c.line(px - 14, 640, px - 14, 668, (220, 180, 150), 2)
        c.line(px + 14, 640, px + 14, 668, (220, 180, 150), 2)

    # --- Red yarn ball + loose thread ---------------------------------------
    c.circle_soft(615, 665, 44, YARN)
    c.circle(615, 665, 42, YARN)
    c.curve([(578, 640), (600, 665), (578, 690)], YARN_DARK, 3)
    c.curve([(640, 630), (620, 660), (642, 692)], YARN_DARK, 3)
    c.curve([(590, 628), (615, 650), (640, 630)], YARN_DARK, 3)
    c.curve([(573, 668), (520, 672), (480, 668)], YARN_DARK, 3)

    # --- Tiny butterfly near the left paw ------------------------------------
    c.ellipse(155, 522, 24, 16, WING)
    c.ellipse(190, 522, 24, 16, WING)
    c.ellipse(158, 548, 18, 12, WING_DARK)
    c.ellipse(187, 548, 18, 12, WING_DARK)
    c.ellipse(172, 536, 5, 15, BUTTERFLY_BODY)
    c.line(170, 522, 158, 505, BUTTERFLY_BODY, 1)
    c.line(175, 522, 187, 505, BUTTERFLY_BODY, 1)

    # --- Gentle vignette ------------------------------------------------------
    c.vignette(0.14, 80)

    return c


def main():
    out = os.environ.get("MF_OUTPUT", "/output/entry.png")
    out_dir = os.path.dirname(out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    png = encode_png(render())
    with open(out, "wb") as f:
        f.write(png)
    os.chmod(out, 0o644)
    # Gate guard: the entry is only valid as a whole PNG <= 1 MiB and
    # <= 1024x1024 px, so verify the bytes we just wrote before reporting.
    if len(png) > MAX_BYTES:
        raise SystemExit("entry.png exceeds the 1 MiB gate: %d bytes"
                         % len(png))
    width, height = struct.unpack(">II", png[16:24])
    if width != WIDTH or height != HEIGHT or width > 1024 or height > 1024:
        raise SystemExit("unexpected entry.png dimensions: %dx%d"
                         % (width, height))
    print("wrote %s (%d bytes, %dx%d)" % (out, len(png), WIDTH, HEIGHT))


if __name__ == "__main__":
    main()
