"""
facecore.py - reference implementation of the Hockey Nation Manager face renderer.

A face is a small "recipe" dictionary (the genome).  render(genome) turns it into a
51 x 65 pixel-art grid.  Everything random that happens *while drawing* comes from
XorShift32 seeded with genome["seed"], so the GDScript port (face_renderer.gd) produces
exactly the same pixels.

Portability rules followed here (so GDScript matches):
  * integer division / modulo go through idiv() / imod()  (floor semantics)
  * rounding goes through rnd()  (floor(x + 0.5))
  * all part tables live in face_parts.json, shared with Godot
"""

import json
import math
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
DATA = json.load(open(os.path.join(_HERE, "face_parts.json")))

GW, GH, CX = DATA["grid"]["w"], DATA["grid"]["h"], DATA["grid"]["cx"]
SCALE, OUT_W, OUT_H = DATA["grid"]["scale"], DATA["grid"]["out_w"], DATA["grid"]["out_h"]
K = tuple(DATA["colors"]["outline"])
WHITE = tuple(DATA["colors"]["white"])
PUPIL = tuple(DATA["colors"]["pupil"])
Z = {"backhair": 0, "body": 1, "neck": 2, "ear": 3, "face": 4, "beard": 5, "hair": 6, "acc": 7}
BODY_TOP = 57


# ---------------------------------------------------------------- portable helpers
def idiv(a, b):
    return math.floor(a / b)


def imod(a, b):
    return a - b * math.floor(a / b)


def rnd(x):
    return int(math.floor(x + 0.5))


def mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def ell(x, y, cx, cy, rx, ry):
    dx = (x - cx) / rx
    dy = (y - cy) / ry
    return dx * dx + dy * dy


def col3(c):
    return (int(c[0]), int(c[1]), int(c[2]))


class XorShift32:
    """Tiny deterministic RNG (shift/xor only) shared with the GDScript port."""

    def __init__(self, seed):
        self.s = (int(seed) & 0xFFFFFFFF) or 0x9E3779B9

    def next(self):
        x = self.s
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.s = x & 0xFFFFFFFF
        return self.s

    def randf(self):
        return self.next() / 4294967296.0

    def randint(self, a, b):
        return a + self.next() % (b - a + 1)

    def pick(self, seq):
        return seq[self.next() % len(seq)]

    def uniform(self, a, b):
        return a + (b - a) * self.randf()


# ---------------------------------------------------------------- grid
class Grid:
    def __init__(self):
        self.c = [[None] * GW for _ in range(GH)]
        self.r = [[None] * GW for _ in range(GH)]

    def ok(self, x, y):
        return 0 <= x < GW and 0 <= y < GH

    def set(self, x, y, col, reg=None):
        if self.ok(x, y) and col is not None:
            self.c[y][x] = col
            if reg is not None:
                self.r[y][x] = reg

    def reg(self, x, y):
        if self.ok(x, y):
            return self.r[y][x]
        return None

    def col(self, x, y):
        if self.ok(x, y):
            return self.c[y][x]
        return None

    def fill(self, pred, colf, reg):
        for y in range(GH):
            for x in range(GW):
                if pred(x, y):
                    self.set(x, y, colf(x, y) if callable(colf) else colf, reg)

    def paint(self, x, y, col):
        if self.ok(x, y) and self.c[y][x] is not None:
            self.c[y][x] = col


# ---------------------------------------------------------------- head geometry
class Head:
    def __init__(self, gn):
        self.R = int(gn["head_r"])
        self.cy = 24
        self.jaw_start = 33
        jaw = DATA["jaws"][gn["jaw"]]
        self.pts = jaw["pts"]
        self.chin_y = 51 + int(jaw["chin_dy"])
        self.chin = max(1, rnd(self.R * self.pts[-1][1]))
        sk = DATA["skulls"][gn["skull"]]
        self.top = int(sk["top"])
        self.skull_pts = sk["pts"]
        self.ry = self.cy - self.top
        self.dy = self.top - 5
        self.definition = gn["definition"]
        self.brow_y = 23
        self.eye_y = 28
        self.nose_y = 37
        self.mouth_y = 43

    @staticmethod
    def _interp(pts, t, default):
        for i in range(len(pts) - 1):
            t0, w0 = pts[i]
            t1, w1 = pts[i + 1]
            if t <= t1:
                return w0 + (w1 - w0) * (t - t0) / max(1e-6, t1 - t0)
        return default

    def skull_frac(self, t):
        if self.skull_pts == "ellipse":
            u = 1 - t
            return math.sqrt(max(0.0, 1 - u * u))
        return self._interp(self.skull_pts, t, 1.0)

    def skull_hw(self, y, pad=0.0):
        yy = y + pad
        if yy < self.top:
            return -1
        if yy >= self.cy:
            return self.R + pad
        return self.R * self.skull_frac((yy - self.top) / self.ry) + pad

    def hw(self, y):
        if y < self.top or y > self.chin_y:
            return -1
        if y <= self.cy:
            return self.skull_hw(y)
        if y <= self.jaw_start:
            k = (y - self.cy) / (self.jaw_start - self.cy)
            return self.R * (1 + (self.pts[0][1] - 1) * k)
        t = (y - self.jaw_start) / (self.chin_y - self.jaw_start)
        return self.R * self._interp(self.pts, t, self.pts[-1][1])

    def inside(self, x, y):
        h = self.hw(y)
        return h >= 0 and abs(x - CX) <= h + 0.35


def skull_outline(h, pad, a0, a1, step):
    pts = []
    a = a0
    while a <= a1 + 1e-6:
        ux = math.cos(math.radians(a))
        uy = math.sin(math.radians(a))
        d = 0.0
        while d < 60:
            x = CX + ux * d
            y = h.cy + uy * d
            yi = rnd(y)
            w = h.skull_hw(yi, pad)
            if w < 0 or abs(x - CX) > w:
                break
            d += 0.5
        pts.append((CX + ux * d, h.cy + uy * d))
        a += step
    return pts


def fill_tri(g, a, b, c, colf, reg):
    def side(p, q, x, y):
        return (x - q[0]) * (p[1] - q[1]) - (p[0] - q[0]) * (y - q[1])
    xs = [a[0], b[0], c[0]]
    ys = [a[1], b[1], c[1]]
    for y in range(int(math.floor(min(ys))) - 1, int(math.floor(max(ys))) + 2):
        for x in range(int(math.floor(min(xs))) - 1, int(math.floor(max(xs))) + 2):
            d1 = side(a, b, x, y)
            d2 = side(b, c, x, y)
            d3 = side(c, a, x, y)
            neg = d1 < 0 or d2 < 0 or d3 < 0
            pos = d1 > 0 or d2 > 0 or d3 > 0
            if not (neg and pos):
                g.set(x, y, colf(x, y), reg)


# ---------------------------------------------------------------- body
def draw_body(g, h, gn, skin):
    base, shade, trim = [col3(c) for c in DATA["teams"][int(gn["jersey"])]]
    top = BODY_TOP

    def body_hw(y):
        return min(26, 12 + (y - top) * 6)

    g.fill(lambda x, y: y >= top and abs(x - CX) <= body_hw(y),
           lambda x, y: shade if (x - CX > body_hw(y) - 4 or (x > CX + 9 and y > 61)) else base, "body")
    nw = int(gn["neck"])
    g.fill(lambda x, y: h.chin_y - 8 <= y <= top + 1 and abs(x - CX) <= nw,
           lambda x, y: skin[1] if (y <= h.chin_y + 2 or x >= CX + nw - 1) else skin[0], "neck")
    style = gn["collar"]
    if style == "crew":
        g.fill(lambda x, y: (y == top + 1 or y == top + 2) and abs(x - CX) <= nw + 2, trim, "body")
    elif style == "v":
        g.fill(lambda x, y: top + 1 <= y <= top + 6 and abs(x - CX) <= 7 - (y - top - 1), skin[1], "neck")
        g.fill(lambda x, y: top + 1 <= y <= top + 7 and 7 - (y - top - 1) < abs(x - CX) <= 9 - (y - top - 1),
               trim, "body")
    elif style == "laced":
        g.fill(lambda x, y: (y == top + 1 or y == top + 2) and abs(x - CX) <= nw + 2, trim, "body")
        g.fill(lambda x, y: y >= top + 3 and abs(x - CX) <= 1, base, "body")
        for y in range(top + 3, GH, 2):
            g.set(CX, y, trim, "body")
    else:
        g.fill(lambda x, y: top - 1 <= y <= top + 2 and abs(x - CX) <= nw + 1, trim, "body")
    if gn["stripe"]:
        g.fill(lambda x, y: y >= top + 3 and 21 <= abs(x - CX) <= 22 and g.reg(x, y) == "body", trim, "body")
    return base, trim


def draw_ears(g, h, skin):
    for s in (-1, 1):
        ex = CX + s * (h.R + 1)
        g.fill(lambda x, y: ell(x, y, ex, 29.5, 2.8, 5) <= 1 and y <= h.jaw_start
               and abs(x - CX) <= h.hw(min(y + 2, h.jaw_start)) + 3,
               lambda x, y: skin[1] if s > 0 else skin[0], "ear")
        for y in range(28, 33):
            g.set(ex, y, skin[1])


def draw_face(g, h, skin):
    base, shade, light = skin
    g.fill(h.inside, lambda x, y: shade if (x - CX > h.hw(y) - 4 and y > 18) else base, "face")
    for y in range(h.chin_y - 3, h.chin_y + 1):
        for x in range(CX + 2, GW):
            if h.inside(x, y):
                g.paint(x, y, shade)
    for x in range(CX - 2, CX + 1):
        g.paint(x, 14, light)
    define_face(g, h, skin)


def define_face(g, h, skin):
    base, shade, light = skin
    deep = mix(shade, K, 0.22)
    soft = mix(base, shade, 0.5)
    R = h.R
    kind = h.definition

    def pf(x, y, col):
        if g.reg(x, y) == "face":
            g.paint(x, y, col)

    def edge(y, s):
        return CX + s * int(h.hw(y) + 0.35)

    lower_start = h.jaw_start + int(0.35 * (h.chin_y - h.jaw_start))

    if kind == "plain":
        for x in range(CX - R + 4, CX - R + 8):
            pf(x, 36, light)
    elif kind == "chiseled":
        for s in (-1, 1):
            hi = light if s < 0 else soft
            for i in range(6):
                pf(CX + s * (R - 2 - i), 33, hi)
                if i < 4:
                    pf(CX + s * (R - 3 - i), 34, hi)
            for y in range(35, 43):
                w = 3 if y < 39 else (2 if y < 41 else 1)
                for k in range(1, w + 1):
                    pf(edge(y, s) - s * k, y, shade if s < 0 else deep)
        for y in range(lower_start, h.chin_y):
            pf(edge(y, -1) + 1, y, shade)
            pf(edge(y, -1) + 2, y, soft)
            pf(edge(y, 1) - 1, y, deep)
            pf(edge(y, 1) - 2, y, deep)
        pf(CX - 1, h.chin_y - 2, light)
        pf(CX, h.chin_y - 2, light)
        pf(CX - 1, h.chin_y - 3, light)
        for x in range(CX - 1, CX + 2):
            pf(x, h.mouth_y + 3, soft)
    elif kind == "ugly":
        bump = mix(base, shade, 0.4)
        for (bx, by, rx, ry) in ((CX - R + 5, 38, 3.4, 2.4), (CX + R - 5, 37, 2.6, 2.0), (CX - 3, 17, 3.0, 1.4)):
            for yy in range(int(by - ry) - 1, int(by + ry) + 2):
                for xx in range(int(bx - rx) - 1, int(bx + rx) + 2):
                    e = ell(xx, yy, bx, by, rx, ry)
                    if e <= 1:
                        pf(xx, yy, shade if (e > 0.6 and yy > by) else bump)
            pf(int(bx) - 1, int(by - ry) + 1, light)
        for s in (-1, 1):
            y0 = h.jaw_start + int(0.55 * (h.chin_y - h.jaw_start))
            for k in range(4):
                for j in range(2):
                    pf(edge(y0 + k, s) - s * (1 + j + idiv(k, 2)), y0 + k, shade if s < 0 else deep)
        for (dx, dy) in ((-10, 41), (7, 40), (11, 34)):
            pf(CX + dx, dy, deep)
        for d in range(4):
            pf(CX - 7 - idiv(d, 2), h.mouth_y - 3 + d, shade)
    elif kind == "soft":
        rosy = mix(base, (255, 110, 120), 0.3)
        for s in (-1, 1):
            cx0 = CX + s * (R - 6)
            for yy in range(35, 40):
                for xx in range(cx0 - 3, cx0 + 4):
                    if ell(xx, yy, cx0, 37, 3.0, 1.8) <= 1:
                        pf(xx, yy, rosy)
            pf(cx0 - 1, 36, light)
        for x in range(CX - 2, CX + 3):
            pf(x, h.chin_y, soft)


# ---------------------------------------------------------------- face paint
def draw_paint(g, h, gn, team):
    kind = gn["paint"]
    if kind == "clown":
        g.fill(lambda x, y: g.reg(x, y) == "face",
               lambda x, y: (214, 214, 226) if x - CX > h.hw(y) - 4 else (246, 246, 250), "face")
        red = (220, 30, 50)
        g.fill(lambda x, y: g.reg(x, y) == "face" and ell(x, y, CX, h.mouth_y, 8, 3.6) <= 1, red, "face")
        g.fill(lambda x, y: g.reg(x, y) == "face" and ell(x, y, CX, h.nose_y - 1, 2.6, 2.2) <= 1, red, "face")
        for s in (-1, 1):
            ex = CX + s * 8
            for d in range(5):
                g.paint(ex, h.eye_y - 4 - d, (60, 80, 220))
                g.paint(ex, h.eye_y + 4 + d, (60, 80, 220))
    elif kind == "half":
        g.fill(lambda x, y: g.reg(x, y) == "face" and x < CX and h.brow_y - 4 <= y <= h.nose_y + 2, team[0], "face")
    elif kind == "eyeblack":
        for s in (-1, 1):
            for i in range(7):
                x = CX + s * (6 + i)
                g.paint(x, h.eye_y + 5, K)
                g.paint(x, h.eye_y + 6, K)


# ---------------------------------------------------------------- facial hair
def draw_facial_hair(g, h, gn, skin, hair):
    style = gn["beard"]
    base, shade, light = hair
    my, cyb = h.mouth_y, h.chin_y

    def tex(x, y):
        return shade if (x > CX + 6 or imod(x * 3 + y, 5) == 0) else base

    def stache_tex(x, y):
        return shade if (x > CX + 3 or (imod(x, 2) == 0 and y > my - 4)) else base

    def mouth_hole(x, y):
        return abs(x - CX) <= 5 and my - 1 <= y <= my + 2

    def cheek(x, y, k):
        return h.inside(x, y) and abs(x - CX) >= h.hw(y) - k

    def full(ext, kk, bottom):
        def pred(x, y):
            if y <= cyb:
                if not h.inside(x, y):
                    return False
                if y >= my - 4 and not mouth_hole(x, y):
                    return True
                return y >= h.eye_y + 5 and cheek(x, y, kk + idiv(max(0, y - h.eye_y - 5), 2))
            d = y - cyb
            if d > ext:
                return False
            if bottom == "box":
                wd = h.chin + 4
            elif bottom == "point":
                wd = max(0, (h.chin + 4) - d * (h.chin + 4) / max(1, ext))
            elif bottom == "fork":
                wd = h.chin + 4 - d * 0.6
                if d > ext * 0.5 and abs(x - CX) <= 1:
                    return False
            else:
                q = d / max(1, ext)
                wd = (h.chin + 4) * math.sqrt(max(0.0, 1 - q * q))
            return abs(x - CX) <= wd
        g.fill(pred, tex, "beard")

    for part in DATA["facial_hair"][style]["parts"]:
        if part in ("stubble1", "stubble2", "shadow", "patchy"):
            amt = {"stubble1": 0.3, "stubble2": 0.45, "shadow": 0.28, "patchy": 0.45}[part]
            col = mix(skin[0], shade, amt)
            for y in range(h.eye_y + 6, cyb + 1):
                for x in range(GW):
                    if g.reg(x, y) != "face" or mouth_hole(x, y):
                        continue
                    on = (y >= my - 4 or cheek(x, y, 4)) and not (abs(x - CX) <= 4 and y < my - 4)
                    if not on:
                        continue
                    hit = False
                    if part == "shadow":
                        hit = True
                    elif part == "stubble2":
                        hit = imod(x + y, 3) != 0
                    elif part == "stubble1":
                        hit = imod(x + y, 2) == 0
                    else:
                        hsh = ((idiv(x, 2) * 73856093) ^ (idiv(y, 2) * 19349663)) & 0x7FFFFFFF
                        hit = imod(hsh, 7) < 2 or (abs(x - CX) <= 5 and (y == my - 3 or y == my - 2) and imod(x, 2) == 1)
                    if hit:
                        g.paint(x, y, col)
        elif part == "pencil":
            g.fill(lambda x, y: y == my - 2 and 1 <= abs(x - CX) <= 6, base, "beard")
        elif part == "chevron":
            g.fill(lambda x, y: my - 4 <= y <= my - 2 and abs(x - CX) <= 6 - (1 if y == my - 4 else 0), stache_tex, "beard")
        elif part == "painter":
            g.fill(lambda x, y: my - 4 <= y <= my - 2 and abs(x - CX) <= 4, stache_tex, "beard")
        elif part == "walrus":
            g.fill(lambda x, y: (my - 5 <= y <= my + 1 and abs(x - CX) <= 7 + (1 if y >= my - 2 else 0) - (2 if y == my - 5 else 0))
                   or (my + 1 < y <= my + 3 and 5 <= abs(x - CX) <= 8), stache_tex, "beard")
        elif part == "horseshoe":
            g.fill(lambda x, y: (my - 4 <= y <= my - 2 and abs(x - CX) <= 7) or
                   (my - 2 <= y <= cyb + 2 and 6 <= abs(x - CX) <= 8), stache_tex, "beard")
        elif part == "handlebar":
            g.fill(lambda x, y: (my - 4 <= y <= my - 2 and abs(x - CX) <= 4) or (y == my - 3 and abs(x - CX) <= 7)
                   or (abs(x - CX) == 8 and y == my - 4) or (abs(x - CX) == 9 and y == my - 5)
                   or (abs(x - CX) == 9 and y == my - 6) or (abs(x - CX) == 8 and y == my - 7), stache_tex, "beard")
        elif part == "fumanchu":
            g.fill(lambda x, y: (y == my - 2 and abs(x - CX) <= 6) or (abs(x - CX) == 6 and my - 2 <= y <= cyb + 5),
                   base, "beard")
        elif part == "dali":
            g.fill(lambda x, y: (my - 3 <= y <= my - 2 and abs(x - CX) <= 3) or
                   (abs(x - CX) == 4 + idiv(my - 3 - y, 4) and h.eye_y + 2 <= y <= my - 3), base, "beard")
        elif part == "pornstache":
            g.fill(lambda x, y: (my - 5 <= y <= my - 2 and abs(x - CX) <= 7 - (2 if y == my - 5 else 0))
                   or (my - 2 <= y <= my and 6 <= abs(x - CX) <= 7), stache_tex, "beard")
        elif part == "soulpatch":
            g.fill(lambda x, y: my + 3 <= y <= my + 4 and abs(x - CX) <= 1, base, "beard")
        elif part == "goatee":
            g.fill(lambda x, y: my + 3 <= y <= cyb + 2 and abs(x - CX) <= 4 - (1 if y > cyb else 0), tex, "beard")
            g.fill(lambda x, y: my - 2 <= y <= my + 3 and 5 <= abs(x - CX) <= 6, tex, "beard")
        elif part == "vandyke":
            g.fill(lambda x, y: my + 3 <= y <= cyb + 4 and abs(x - CX) <= max(0, 4 - max(0, y - cyb) * 1.4), tex, "beard")
        elif part == "anchor":
            g.fill(lambda x, y: (my + 3 <= y <= cyb + 1 and abs(x - CX) <= 1) or
                   (cyb - 2 <= y <= cyb + 1 and abs(x - CX) <= h.chin + 2), tex, "beard")
        elif part == "chinstrap":
            g.fill(lambda x, y: (h.inside(x, y) and y >= h.eye_y + 4 and cheek(x, y, 2)) or
                   (cyb - 1 <= y <= cyb + 1 and abs(x - CX) <= h.chin + 1), base, "beard")
        elif part == "curtain":
            g.fill(lambda x, y: (h.inside(x, y) and y >= h.eye_y + 4 and cheek(x, y, 3)) or
                   (cyb - 3 <= y <= cyb + 3 and abs(x - CX) <= h.chin + 3 - max(0, y - cyb)), tex, "beard")
        elif part == "mutton":
            g.fill(lambda x, y: h.inside(x, y) and h.eye_y + 2 <= y <= my + 3 and cheek(x, y, 6), tex, "beard")
        elif part == "neckbeard":
            g.fill(lambda x, y: cyb - 1 <= y <= cyb + 6 and abs(x - CX) <= h.chin + 4 - max(0, y - cyb - 3)
                   and not h.inside(x, y - 1), tex, "beard")
        elif part == "beard_short":
            full(1, 3, "round")
        elif part == "beard_full":
            full(3, 4, "round")
        elif part == "beard_boxed":
            full(3, 4, "box")
        elif part == "beard_big":
            full(7, 5, "round")
        elif part == "beard_round":
            full(6, 6, "round")
        elif part == "beard_duck":
            full(7, 4, "point")
        elif part == "beard_mega":
            full(4, 5, "round")
            top = cyb - 2

            def mega(x, y, top=top):
                if y < top:
                    return False
                q = (y - top) / (GH - 1 - top)
                return abs(x - CX) <= (h.chin + 6) * (1 - 0.55 * q * q)
            g.fill(mega, lambda x, y: shade if (imod(x - CX, 3) == 0 or x > CX + 5) else base, "beard")
        elif part == "beard_wizard":
            full(3, 4, "round")
            top = cyb - 1
            g.fill(lambda x, y: y >= top and abs(x - CX) <= max(1, (h.chin + 3) - (y - top) * 0.35),
                   lambda x, y: shade if imod(x + y, 4) == 0 else base, "beard")
        elif part == "beard_viking":
            full(3, 4, "fork")
            for s in (-1, 1):
                x0 = CX + s * 3
                g.fill(lambda x, y: cyb + 2 <= y < GH - 1 and abs(x - x0) <= 1,
                       lambda x, y: shade if imod(y + x, 3) == 0 else base, "beard")
                for yb in (cyb + 7, GH - 3):
                    g.fill(lambda x, y: y == yb and abs(x - x0) <= 1, (220, 180, 60), "acc")


# ---------------------------------------------------------------- hair
def style_spec(name):
    spec = dict(DATA["hairstyles"][name]["spec"])
    defaults = {"pad": 1.6, "hl": 7, "fringe": "short", "sides": "normal", "crown": "full",
                "back": "none", "texture": "strands", "extra": []}
    for k, v in defaults.items():
        if k not in spec:
            spec[k] = v
    return spec


def draw_back_hair(g, h, gn, hair):
    spec = style_spec(gn["hair"])
    base, shade, _ = hair
    R, back = h.R, spec["back"]
    shapes = {"flow": (30, h.chin_y + 1, R + 2), "mullet": (30, 62, R + 1), "curlymullet": (28, 62, R + 3),
              "long": (22, 64, R + 4), "verylong": (20, 64, R + 6), "shoulder": (26, h.chin_y + 3, R + 3),
              "dreads": (22, 64, R + 5), "wavy": (24, h.chin_y + 4, R + 4)}
    if back not in shapes:
        return
    y0, y1, wd = shapes[back]
    bumpy = back in ("curlymullet", "wavy", "dreads")

    def pred(x, y):
        if y < y0 or y > y1:
            return False
        w = wd - max(0, y - (y1 - 3))
        if bumpy and imod(idiv(y, 2), 2) == 1:
            w += 1
        return abs(x - CX) <= w

    def colf(x, y):
        if back == "dreads":
            return shade if imod(x - CX, 3) == 0 else base
        return shade if (x > CX or (bumpy and imod(x * 5 + y * 3, 7) == 0)) else base

    g.fill(pred, colf, "backhair")
    if back in ("flow", "shoulder", "wavy"):
        for s in (-1, 1):
            for k in range(4):
                c = base if s < 0 else shade
                g.set(CX + s * (wd + 1 + idiv(k, 2)), y1 - 2 + idiv(k, 2), c, "backhair")
                g.set(CX + s * (wd + idiv(k, 2)), y1 - 1 + idiv(k, 2), c, "backhair")


def draw_hair(g, h, gn, skin, hair, rng):
    spec = style_spec(gn["hair"])
    base, shade, light = hair
    R, cy, dy = h.R, h.cy, h.dy
    hl = h.top + int(spec["hl"]) + rng.pick([0, 0, 1])
    sb = int(spec["sb"]) if "sb" in spec else rng.pick([27, 29, 31])
    pad = float(spec["pad"])
    fringe, sides, crown, tex = spec["fringe"], spec["sides"], spec["crown"], spec["texture"]
    extra = spec["extra"]
    topw = float(spec.get("topw", 1.0)) * R
    stubble = mix(skin[0], shade, 0.35)

    def hair_col(x, y):
        if ell(x, y, CX - 6, h.top + 3, 5.5, 2.6) <= 1:
            return light
        if x > CX + 7 and y > h.top + 4:
            return shade
        return base

    bangs = {}
    if fringe == "spikybangs":
        x = CX - R
        while x <= CX + R:
            w = rng.randint(3, 5)
            tip = rng.randint(h.brow_y - 4, h.brow_y - 1)
            for xx in range(x, x + w):
                bangs[xx] = tip - int(abs(xx - (x + (w - 1) / 2)) * 1.8)
            x += w
    elif fringe == "choppy":
        x = CX - R
        while x <= CX + R:
            w = rng.randint(2, 4)
            d = hl + rng.randint(1, 3)
            for xx in range(x, x + w):
                bangs[xx] = d
            x += w

    def front(x):
        dx = abs(x - CX)
        if fringe == "bowl":
            return h.brow_y - 3 if dx <= R - 2 else h.eye_y - 1
        if fringe == "side":
            return min(h.brow_y - 2, hl + 1 + idiv(max(0, CX + 5 - x), 2))
        if fringe == "middle":
            return hl - 3 + idiv(min(dx, 9), 2) if dx < R - 3 else hl + 6
        if fringe == "curtain":
            return hl - 3 + idiv(dx, 2) if dx < 8 else min(h.eye_y, hl + 2 + (dx - 4))
        if fringe == "emo":
            return min(h.eye_y + 1, hl + max(0, CX + 6 - x)) if x < CX + 6 else hl
        if fringe == "widow":
            return hl + 2 - idiv(min(dx, 6), 2)
        if fringe == "slick":
            return hl - 1
        if fringe == "receding":
            return hl - 4 + idiv(dx - 3, 3) if 3 <= dx <= R - 3 else hl
        if fringe == "deeprecede":
            return hl - 7 + idiv(dx - 2, 2) if 2 <= dx <= R - 2 else hl - 1
        if fringe == "spikybangs" or fringe == "choppy":
            return bangs.get(x, hl)
        if dx > R - 4:
            return hl + 3
        return hl + (1 if imod(x * 7, 5) == 0 else 0)

    def cap(x, y, p):
        dx = abs(x - CX)
        side_p = min(p, 1.0)
        w = h.skull_hw(y, p) if y < cy - 6 else h.skull_hw(y, side_p)
        if w < 0 or dx > w:
            return False
        if y <= front(x):
            return True
        return (sides == "normal" or sides == "long") and y <= sb and dx >= h.hw(y) - 0.6

    if crown == "bare":
        for (x, y) in ((CX - 7, h.top + 5), (CX - 6, h.top + 4), (CX - 5, h.top + 4), (CX - 8, h.top + 6)):
            g.paint(x, y, WHITE)
        return

    shaved_sides = sides in ("fade", "shaved", "mohawk")

    def keep(x, y):
        dx = abs(x - CX)
        if shaved_sides and dx > topw and y < cy - 2:
            return False
        if crown == "bald" and y <= hl + 3 and dx < R * 0.72:
            return False
        return True

    if shaved_sides or crown == "bald":
        for y in range(GH):
            for x in range(GW):
                if g.reg(x, y) == "face" and cap(x, y, 0.3) and not keep(x, y):
                    if crown == "bald" and abs(x - CX) < R * 0.72:
                        continue
                    if sides == "fade" or imod(x + y, 2) == 0:
                        g.paint(x, y, stubble)
        if crown == "bald":
            for (x, y) in ((CX - 5, h.top + 3), (CX - 4, h.top + 2), (CX - 3, h.top + 2)):
                g.paint(x, y, WHITE)

    g.fill(lambda x, y: cap(x, y, pad) and keep(x, y), hair_col, "hair")
    if sides == "mohawk":
        g.fill(lambda x, y: abs(x - CX) <= max(2, topw) and max(0, h.top - 2) <= y <= hl + 2 and h.skull_hw(y, 3) >= 0,
               hair_col, "hair")

    lift = int(spec.get("lift", 0))
    if lift:
        lw = topw if shaved_sides else R - 3
        g.fill(lambda x, y: ell(x, y, CX - 1, h.top + 2 - idiv(lift, 2), max(2.5, lw), lift / 1.6) <= 1 and y <= hl,
               hair_col, "hair")
    flat = int(spec.get("flat", 0))
    if flat:
        fw = int(h.skull_hw(h.top + 3, pad))
        g.fill(lambda x, y: h.top - flat <= y <= h.top + 3 and abs(x - CX) <= fw, hair_col, "hair")
    ht = int(spec.get("hightop", 0))
    if ht:
        hw_ = int(min(topw, R - 2))
        g.fill(lambda x, y: h.top - ht <= y <= hl and abs(x - CX) <= hw_ - (1 if y == h.top - ht else 0), hair_col, "hair")
    af = int(spec.get("afro", 0))
    if af:
        g.fill(lambda x, y: ell(x, y, CX, cy - 7 + idiv(dy, 2), R + af, 13 + af - idiv(dy, 2)) <= 1
               and (y <= hl or abs(x - CX) > h.hw(y) - 1.5) and y <= cy + 6, hair_col, "hair")
    cu = float(spec.get("curls", 0))
    if cu:
        for (ax, ay) in skull_outline(h, pad * 0.6, 185, 355, 13):
            if sides in ("fade", "shaved") and abs(ax - CX) > topw + 1:
                continue
            g.fill(lambda x, y: ell(x, y, ax, ay, cu, cu) <= 1 and y <= hl + 3, hair_col, "hair")
    sp = spec.get("spikes")
    if sp:
        n, L, wd, a0, a1 = sp
        n = int(n)
        for k in range(n):
            a = a0 + (k * (a1 - a0) / max(1, n - 1)) + rng.uniform(-4, 4)
            bx, by = skull_outline(h, 0.2, a, a, 1)[0]
            if shaved_sides and abs(bx - CX) > topw + 1.5:
                bx = CX + (topw if bx > CX else -topw)
                by = h.top + 1
            ux = math.cos(math.radians(a))
            uy = math.sin(math.radians(a))
            ln = L + pad + rng.pick([-1, 0, 0, 1])
            fill_tri(g, (bx - uy * wd, by + ux * wd), (bx + uy * wd, by - ux * wd), (bx + ux * ln, by + uy * ln),
                     hair_col, "hair")

    region = []
    for y in range(GH):
        for x in range(GW):
            if g.reg(x, y) == "hair" and g.col(x, y) != light:
                region.append((x, y))
    if tex == "strands":
        inreg = set(region)
        x0 = CX - R + 2
        while x0 < CX + R - 1:
            s = -1 if x0 < CX else 1
            for t in range(6):
                x = x0 + idiv(s * t, 3)
                y = front(x0) - 1 - t
                if (x, y) in inreg:
                    g.paint(x, y, shade)
            x0 += 3
    elif tex == "wavy":
        for (x, y) in region:
            if imod(y + int(1.5 * math.sin(x / 2.0)), 4) == 0:
                g.paint(x, y, shade)
    elif tex == "curly":
        for (x, y) in region:
            m = imod(x * 7 + y * 13, 9)
            if m == 0 or m == 4:
                g.paint(x, y, shade)
    elif tex == "dreads":
        for (x, y) in region:
            if imod(x - CX, 3) == 0 or (imod(y, 4) == 0 and imod(x - CX, 3) == 1):
                g.paint(x, y, shade)
    elif tex == "cornrows":
        for (x, y) in region:
            if imod(x - CX, 3) == 0:
                g.paint(x, y, shade)
            elif imod(x - CX, 3) == 1 and imod(y, 2) == 0:
                g.paint(x, y, light)
    elif tex == "spiky":
        for (x, y) in region:
            if imod(x + 2 * y, 5) == 0:
                g.paint(x, y, shade)
    elif tex == "buzz":
        bc = mix(skin[0], base, 0.6)
        bd = mix(bc, shade, 0.4)
        for (x, y) in region:
            g.paint(x, y, bd if imod(x + y, 2) == 1 else bc)
    if fringe == "middle" or fringe == "curtain":
        for y in range(h.top - 1, hl - 2):
            if g.reg(CX, y) == "hair":
                g.paint(CX, y, shade)

    if "frosted" in extra or "twotone" in extra:
        tip = (250, 240, 190) if "frosted" in extra else mix(light, WHITE, 0.6)
        marks = []
        for y in range(GH):
            for x in range(GW):
                if g.reg(x, y) == "hair":
                    if "frosted" in extra and (g.reg(x, y - 1) != "hair" or g.reg(x, y - 2) != "hair"):
                        marks.append((x, y))
                    elif "twotone" in extra and y < h.top + 3:
                        marks.append((x, y))
        for (x, y) in marks:
            g.paint(x, y, tip)
    if "streak" in extra:
        sc = col3(rng.pick(DATA["streak_colors"]))
        for y in range(GH):
            for x in (CX - 4, CX - 3):
                if g.reg(x, y) == "hair":
                    g.paint(x, y, sc)
    if "shavedline" in extra:
        for i in range(5):
            x = CX - R + 2 + i
            y = h.top + 7 - idiv(i, 2)
            if g.reg(x, y) == "hair":
                g.paint(x, y, skin[0])
    if "topknot" in extra or "manbun" in extra or "halfbun" in extra:
        big = "manbun" in extra
        cy0 = h.top - (3 if big else 2)
        rx, ry = (5, 3.8) if big else (4.2, 3.4)
        g.fill(lambda x, y: ell(x, y, CX, cy0, rx, ry) <= 1, lambda x, y: shade if x > CX + 1 else base, "hair")
        g.fill(lambda x, y: y == cy0 + 3 and abs(x - CX) <= 2, (200, 40, 50), "acc")
    if "pineapple" in extra:
        g.fill(lambda x, y: abs(x - CX) <= 1 and h.top - 1 <= y <= h.top + 1, (60, 60, 70), "acc")
        for k in range(5):
            a = 230 + k * 20
            ux = math.cos(math.radians(a))
            uy = math.sin(math.radians(a))
            fill_tri(g, (CX - 2, h.top - 1), (CX + 2, h.top - 1), (CX + ux * 9, h.top - 1 + uy * 9), hair_col, "hair")
    if "ponytail" in extra:
        g.fill(lambda x, y: 30 <= y <= 60 and CX + R - 1 <= x <= CX + R + 2 - (1 if y > 55 else 0)
               and g.reg(x, y) != "face", lambda x, y: shade if imod(y, 3) == 0 else base, "hair")
    if "rattail" in extra:
        g.fill(lambda x, y: 34 <= y <= 62 and CX + R - 2 <= x <= CX + R - 1 and g.reg(x, y) != "face",
               lambda x, y: shade if imod(y, 2) == 1 else base, "hair")
    if "braids" in extra:
        for s in (-1, 1):
            bx0 = CX + s * (R - 1)
            g.fill(lambda x, y: 26 <= y <= 62 and abs(x - bx0) <= 1 and g.reg(x, y) != "face",
                   lambda x, y: shade if imod(y + x, 3) == 0 else base, "hair")
    if "cowlick" in extra:
        bx, by = skull_outline(h, pad * 0.7, 300, 300, 1)[0]
        fill_tri(g, (bx - 2, by + 1), (bx + 1, by + 1), (bx + 3, by - 4), hair_col, "hair")
    if "ahoge" in extra:
        bx, by = skull_outline(h, pad * 0.7, 265, 265, 1)[0]
        for i in range(6):
            off = idiv(i, 2) if i < 4 else 3 - (i - 4)
            g.set(int(bx) + off, int(by) - i, base, "hair")
    if "sidespike" in extra:
        bx, by = skull_outline(h, pad * 0.7, 200, 200, 1)[0]
        fill_tri(g, (bx + 1, by - 3), (bx + 1, by + 3), (bx - 7, by - 2), hair_col, "hair")
    if "flick" in extra:
        for s in (-1, 1):
            fx = CX + s * (R + 1)
            for k in range(3):
                g.set(fx + s * k, sb - 1 + idiv(k, 2), base if s < 0 else shade, "hair")
    if "bandana" in extra:
        bcol = col3(rng.pick(DATA["bandana_colors"]))
        bdark = mix(bcol, K, 0.25)
        g.fill(lambda x, y: h.top - 2 <= y <= h.top + 6 and g.reg(x, y) in ("hair", "face") and abs(x - CX) <= h.skull_hw(y, pad),
               lambda x, y: bdark if imod(x + y, 5) == 0 else bcol, "acc")
        for k in range(4):
            g.set(CX + R + 1 + k, h.top + 6 + k, bcol, "acc")
    if "headband" in extra:
        hcol = col3(rng.pick(DATA["headband_colors"]))
        g.fill(lambda x, y: h.top + 7 <= y <= h.top + 9 and g.reg(x, y) in ("hair", "face"), hcol, "acc")
    if "wet" in extra or "shine" in extra:
        for (x, y) in ((CX - 6, h.top + 2), (CX - 5, h.top + 2), (CX - 4, h.top + 3), (CX + 3, h.top + 1)):
            if g.reg(x, y) == "hair":
                g.paint(x, y, WHITE)


def cast_shadow(g, skin):
    for y in range(GH - 1, 0, -1):
        for x in range(GW):
            if g.reg(x, y) == "face" and g.reg(x, y - 1) in ("hair", "acc"):
                g.paint(x, y, skin[1])
                if g.reg(x, y + 1) == "face":
                    g.paint(x, y + 1, skin[1])


def outline(g):
    out = [row[:] for row in g.c]
    for y in range(GH):
        for x in range(GW):
            rg = g.r[y][x]
            if rg is None:
                continue
            for (a, b) in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                nb = g.reg(a, b)
                if nb is None or Z[nb] > Z[rg]:
                    out[y][x] = K
                    break
    g.c = out


# ---------------------------------------------------------------- features
def stamp(g, tpl, x0, y0, cmap, mirror=False):
    w = len(tpl[0])
    for j in range(len(tpl)):
        row = tpl[j]
        for i in range(len(row)):
            ch = row[i]
            if ch == ".":
                continue
            x = x0 + (w - 1 - i if mirror else i)
            g.set(x, y0 + j, cmap[ch])


def draw_features(g, h, gn, skin, hair, iris, rng, mouth_set="mouths"):
    lid = mix(skin[1], K, 0.35)
    cmap = {"K": K, "W": WHITE, "H": WHITE, "I": iris, "P": PUPIL, "L": lid,
            "R": (150, 20, 40), "S": skin[1], "B": mix(skin[1], (90, 60, 120), 0.45),
            "V": mix(skin[1], (110, 60, 150), 0.6)}
    # brows
    browc = mix(hair[1], K, 0.55)
    bmap = {"K": browc, "D": mix(browc, K, 0.5), "L": mix(browc, hair[2], 0.5), "X": (14, 10, 14)}
    b = DATA["brows"][gn["brow"]]
    left = b["left"]
    right = b["right"] if b["right"] else left
    stamp(g, left, CX - 15, h.brow_y + 2 - len(left), bmap)
    stamp(g, right, CX + 5, h.brow_y + 2 - len(right), bmap, True)
    if "connect" in b["flags"]:
        for x in range(CX - 5, CX + 6):
            g.set(x, h.brow_y, browc)
            g.set(x, h.brow_y + 1 if abs(x - CX) > 1 else h.brow_y - 1, browc)
    # eyes
    e = DATA["eyes"][gn["eye"]]
    cmap["R"] = (220, 60, 60)
    left = e["left"]
    right = e["right"] if e["right"] else left
    for (tpl, x0, mir) in ((left, CX - 14, False), (right, CX + 4, e["mirror_right"])):
        top = h.eye_y + 1 - idiv(len(tpl), 2) - (1 if len(tpl) >= 6 else 0)
        stamp(g, tpl, x0, top, cmap, mir)
    # nose
    n = DATA["noses"][gn["nose"]]
    lum = (0.3 * skin[0][0] + 0.59 * skin[0][1] + 0.11 * skin[0][2]) / 255
    nshade = mix(mix(skin[1], (110, 50, 30), 0.25), K, 0.2 + 0.35 * (1 - lum))
    nmap = {"K": K, "S": nshade, "D": mix(nshade, K, 0.5), "H": mix(skin[2], WHITE, 0.15 * (1 - lum)),
            "R": (214, 70, 70), "V": mix(skin[1], (110, 60, 150), 0.6), "X": (150, 60, 60),
            "W": (250, 236, 210), "G": (250, 210, 60)}
    stamp(g, n["tpl"], CX - 5, h.nose_y + 2 - len(n["tpl"]), nmap, n["mirror"])
    # mouth
    if gn["beard"] not in DATA["hides_mouth"]:
        m = DATA[mouth_set][gn["mouth"]]
        mmap = {"K": K, "W": (250, 250, 245), "R": (110, 30, 40), "S": skin[1],
                "P": mix(skin[0], (210, 110, 110), 0.3), "M": mix(skin[1], K, 0.55),
                "U": mix(skin[1], (150, 60, 70), 0.35), "g": (196, 196, 206), "Q": (230, 130, 140),
                "T": (230, 110, 130), "X": (40, 16, 24), "G": (240, 200, 60),
                "V": mix(skin[1], (120, 60, 140), 0.55), "D": (150, 210, 255),
                "B": col3(DATA["guard_colors"][int(gn.get("guard", 0)) % len(DATA["guard_colors"])])}
        if mouth_set == "mouths_outlined":
            mmap["W"] = WHITE
            mmap["R"] = (150, 20, 40)
            mmap["P"] = mix(skin[1], (190, 70, 80), 0.35)
        stamp(g, m["tpl"], CX - 6, h.mouth_y - 1, mmap)


def draw_mark(g, h, gn):
    kind = gn["mark"]
    if kind == "scar":
        for i in range(8):
            g.set(CX + 9 + idiv(i, 2), h.brow_y - 4 + i, (120, 40, 50))
    elif kind == "bandaid":
        y0 = h.nose_y - 7
        for x in range(CX - 4, CX + 5):
            g.set(x, y0, K)
            g.set(x, y0 + 3, K)
            g.set(x, y0 + 1, (250, 226, 180))
            g.set(x, y0 + 2, (250, 226, 180))
        for y in (y0 + 1, y0 + 2):
            g.set(CX - 5, y, K)
            g.set(CX + 5, y, K)
    elif kind == "shiner":
        for x in range(CX + 5, CX + 14):
            for y in (h.eye_y + 3, h.eye_y + 4):
                if g.col(x, y) not in (K, WHITE, PUPIL):
                    g.set(x, y, (110, 70, 150))
    elif kind == "earring":
        g.set(CX - h.R - 1, 33, (250, 210, 60))
        g.set(CX - h.R - 1, 34, (250, 210, 60))


# ---------------------------------------------------------------- render
def render_grid(gn, mouth_set="mouths"):
    rng = XorShift32(gn["seed"])
    skin = tuple(col3(c) for c in DATA["skins"][int(gn["skin"])])
    hair = tuple(col3(c) for c in DATA["hairs"][int(gn["hair_color"])])
    iris = col3(DATA["irises"][int(gn["iris"])])
    h = Head(gn)
    g = Grid()
    draw_back_hair(g, h, gn, hair)
    team = draw_body(g, h, gn, skin)
    draw_ears(g, h, skin)
    draw_face(g, h, skin)
    draw_paint(g, h, gn, team)
    draw_facial_hair(g, h, gn, skin, hair)
    draw_hair(g, h, gn, skin, hair, rng)
    cast_shadow(g, skin)
    outline(g)
    draw_features(g, h, gn, skin, hair, iris, rng, mouth_set)
    draw_mark(g, h, gn)
    return g


def render_image(gn, mouth_set="mouths", bg=None):
    from PIL import Image
    g = render_grid(gn, mouth_set)
    img = Image.new("RGBA", (GW, GH), (0, 0, 0, 0))
    img.putdata([(p[0], p[1], p[2], 255) if p else (0, 0, 0, 0) for row in g.c for p in row])
    img = img.resize((GW * SCALE, GH * SCALE), Image.NEAREST)
    canvas = Image.new("RGBA", (OUT_W, OUT_H), (bg[0], bg[1], bg[2], 255) if bg else (0, 0, 0, 0))
    canvas.paste(img, (idiv(OUT_W - GW * SCALE, 2), OUT_H - GH * SCALE), img)
    return canvas


# ---------------------------------------------------------------- random recipe (Python side)
def _wpick(rng, names, weights):
    total = sum(weights)
    r = rng.random() * total
    acc = 0.0
    for n, w in zip(names, weights):
        acc += w
        if r < acc:
            return n
    return names[-1]


def random_genome(rng, age=20, wild=1):
    """rng is a random.Random.  The game has its own GDScript generator with the same weights."""
    older = age >= 26
    p_skin = [0, 0.02, 0.12][wild]
    p_hair = [0, 0.12, 0.3][wild]
    nsk, nhc, nir = DATA["skin_natural_count"], DATA["hair_natural_count"], DATA["iris_natural_count"]
    gn = {"v": 1, "seed": rng.randint(1, 2 ** 31 - 1)}
    gn["skin"] = (nsk + rng.randrange(len(DATA["skins"]) - nsk)) if rng.random() < p_skin else \
        int(_wpick(rng, list(range(nsk)), DATA["skin_natural_weights"]))
    gn["hair_color"] = (nhc + rng.randrange(len(DATA["hairs"]) - nhc)) if rng.random() < p_hair else \
        int(_wpick(rng, list(range(nhc)), DATA["hair_natural_weights"]))
    gn["iris"] = (nir + rng.randrange(len(DATA["irises"]) - nir)) if rng.random() < p_skin * 0.5 else rng.randrange(nir)
    gn["head_r"] = rng.choice([16, 17, 17, 18])
    jaws = list(DATA["jaws"])
    gn["jaw"] = _wpick(rng, jaws, [DATA["jaws"][n]["weight"] * (1.6 if older and n in ("brute", "square", "lantern", "broad", "strongchin") else 1) for n in jaws])
    gn["definition"] = _wpick(rng, list(DATA["definitions"]), list(DATA["definitions"].values()))
    sk = list(DATA["skulls"])
    gn["skull"] = _wpick(rng, sk, [DATA["skulls"][n]["weight"] for n in sk])
    punk = [0.3, 1, 2][wild]
    hs = list(DATA["hairstyles"])
    hw = []
    for n in hs:
        w = DATA["hairstyles"][n]["weight"]
        tags = DATA["hairstyles"][n]["tags"]
        if "anime" in tags or "wild" in tags:
            w *= punk
        if older and n in ("receding", "deeprecede", "thinning", "monk", "bald", "shinybald", "badcombover", "baldfringe"):
            w *= 3
        if not older and n in ("deeprecede", "monk", "badcombover", "baldfringe", "thinning"):
            w *= 0.2
        hw.append(w)
    gn["hair"] = _wpick(rng, hs, hw)
    fh = list(DATA["facial_hair"])
    fw = []
    for n in fh:
        w = DATA["facial_hair"][n]["weight"]
        tags = DATA["facial_hair"][n]["tags"]
        if n == "clean":
            w *= 0.6 if older else 1.0
        else:
            if older:
                w *= 2.0 if "vet" in tags else 1.4
            elif "vet" in tags:
                w *= 0.4
            if "young" in tags and older:
                w *= 0.3
        fw.append(w)
    gn["beard"] = _wpick(rng, fh, fw)
    for part in ("brows", "eyes", "noses", "mouths"):
        names = list(DATA[part])
        gn[part[:-1] if part != "brows" else "brow"] = _wpick(rng, names, [DATA[part][n]["weight"] for n in names])
    gn["eye"] = gn.pop("eye", gn.get("eye"))
    p = [0, 0.05, 0.14][wild]
    roll = rng.random()
    gn["paint"] = "clown" if roll < p * 0.15625 else ("half" if roll < p * 0.5 else ("eyeblack" if roll < p + 0.06 else "none"))
    roll = rng.random()
    gn["mark"] = "scar" if roll < 0.07 else ("bandaid" if roll < 0.13 else ("shiner" if roll < 0.19 else ("earring" if roll < 0.27 else "none")))
    gn["jersey"] = rng.randrange(len(DATA["teams"]))
    gn["neck"] = rng.choice([8, 9, 9, 10])
    gn["collar"] = rng.choice(DATA["collars"])
    gn["stripe"] = rng.random() < 0.6
    gn["guard"] = rng.randrange(len(DATA["guard_colors"]))
    return gn
