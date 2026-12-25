#!/usr/bin/env python3
"""Draw an exam-style, hand-drawn diagram PDF from a JSON spec.

    python3 draw.py spec.json -o diagram.pdf

Writes the PDF, a PNG preview of every page beside it, and prints a check report.
Exit code 0: clean. 1: the report lists errors to fix. 2: the spec could not be read.
Needs only Python 3.8+. The spec format is described in references/spec.md.
"""
import argparse
import json
import math
import os
import random
import re
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import handfont as hf  # noqa: E402
import render  # noqa: E402

UNIT = 0.523            # points per canvas unit
A4 = (595.28, 841.89)
MARGIN = 69             # units
PORTRAIT_W, LANDSCAPE_W = 1000, 1472
INK = {"black": (28, 28, 34), "blue": (24, 48, 150), "red": (190, 38, 38), "green": (22, 110, 62), "pencil": (120, 120, 128)}
PAPER = (255, 255, 255)
PEN, TEXT = 2.3, 26
MIN_TEXT = 17


class SpecError(Exception):
    pass


def num(v, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise SpecError("%s must be a number, got %r" % (what, v))
    return float(v)


def pt(v, what="point"):
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise SpecError("%s must be [x, y], got %r" % (what, v))
    return (num(v[0], what), num(v[1], what))


# ---------------------------------------------------------------- geometry

def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def length(pts):
    return sum(dist(a, b) for a, b in zip(pts, pts[1:]))


def along(pts, t):
    """Point and direction at fraction t of a polyline."""
    want, run = length(pts) * t, 0.0
    for a, b in zip(pts, pts[1:]):
        d = dist(a, b)
        if d and run + d >= want - 1e-9:
            u = (want - run) / d
            return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u), ((b[0] - a[0]) / d, (b[1] - a[1]) / d)
        run += d
    a, b = pts[-2], pts[-1]
    d = dist(a, b) or 1.0
    return b, ((b[0] - a[0]) / d, (b[1] - a[1]) / d)


def seg_hits_box(a, b, box):
    x0, y0, x1, y1 = box
    t0, t1 = 0.0, 1.0
    for p, d, lo, hi in ((a[0], b[0] - a[0], x0, x1), (a[1], b[1] - a[1], y0, y1)):
        if abs(d) < 1e-9:
            if p <= lo or p >= hi:
                return False
            continue
        u, v = (lo - p) / d, (hi - p) / d
        if u > v:
            u, v = v, u
        t0, t1 = max(t0, u), min(t1, v)
        if t0 >= t1:
            return False
    return True


def line_hits_box(pts, box):
    return any(seg_hits_box(a, b, box) for a, b in zip(pts, pts[1:]))


def boxes_hit(a, b, pad=0.0):
    return a[0] < b[2] + pad and b[0] < a[2] + pad and a[1] < b[3] + pad and b[1] < a[3] + pad


def grow(b, d):
    return (b[0] - d, b[1] - d, b[2] + d, b[3] + d)


def bounds(pts):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def inside(p, poly):
    hit = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < x0 + (p[1] - y0) * (x1 - x0) / (y1 - y0):
            hit = not hit
    return hit


def arc(cx, cy, rx, ry, a0, a1, n=None):
    n = n or max(6, int(abs(a1 - a0) / 9))
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def curve_through(points, closed=False):
    pts = [tuple(p) for p in points]
    if closed:
        ring = [(p[0], p[1], False) for p in [pts[-1]] + pts + [pts[0], pts[1]]]
        full = hf.smooth(ring, 9)
        i = min(range(len(full) // 2), key=lambda k: dist(full[k], pts[0]))
        j = min(range(len(full) // 2, len(full)), key=lambda k: dist(full[k], pts[0]))
        return full[i:j + 1]
    return hf.smooth([(p[0], p[1], False) for p in pts], 9)


# ------------------------------------------------------------------ shapes
# Each shape gives (outline polygon, strokes, sharp?). `sharp` shapes are drawn edge by edge, as with a ruler.

def shape_geometry(kind, x, y, w, h):
    r, b, cx, cy = x + w, y + h, x + w / 2.0, y + h / 2.0

    def poly(pts):
        return pts, [[p, q] for p, q in zip(pts, pts[1:] + pts[:1])]

    def closed(pts, extra=()):
        return pts, [pts + [pts[0]]] + list(extra)
    if kind in ("box", "double_box"):
        out, st = poly([(x, y), (r, y), (r, b), (x, b)])
        if kind == "double_box":
            d = min(8, w * .1, h * .1)
            st += poly([(x + d, y + d), (r - d, y + d), (r - d, b - d), (x + d, b - d)])[1]
        return out, st
    if kind == "round":
        q = min(w, h) * .24
        return closed(arc(r - q, y + q, q, q, -90, 0, 5) + arc(r - q, b - q, q, q, 0, 90, 5) +
                      arc(x + q, b - q, q, q, 90, 180, 5) + arc(x + q, y + q, q, q, 180, 270, 5))
    if kind == "pill":
        q = min(w, h) / 2.0
        return closed(arc(r - q, y + q, q, q, -90, 0) + arc(r - q, b - q, q, q, 0, 90) +
                      arc(x + q, b - q, q, q, 90, 180) + arc(x + q, y + q, q, q, 180, 270))
    if kind in ("ellipse", "circle", "double_circle"):
        out = arc(cx, cy, w / 2.0, h / 2.0, -100, 254, 44)
        extra = [arc(cx, cy, w / 2.0 - 8, h / 2.0 - 8, -60, 302, 40)] if kind == "double_circle" else []
        return closed(out, extra)
    if kind == "diamond":
        return poly([(cx, y), (r, cy), (cx, b), (x, cy)])
    if kind == "parallelogram":
        s = min(w * .2, h * .6)
        return poly([(x + s, y), (r, y), (r - s, b), (x, b)])
    if kind == "hexagon":
        s = min(w * .22, h * .5)
        return poly([(x + s, y), (r - s, y), (r, cy), (r - s, b), (x + s, b), (x, cy)])
    if kind == "triangle":
        return poly([(cx, y), (r, b), (x, b)])
    if kind == "triangle_down":
        return poly([(x, y), (r, y), (cx, b)])
    if kind in ("triangle_right", "opamp"):
        out, st = poly([(x, y), (r, cy), (x, b)])
        if kind == "opamp":
            m, n = y + h * .28, y + h * .72
            st += [[(x + 10, m), (x + 26, m)], [(x + 10, n), (x + 26, n)], [(x + 18, n - 8), (x + 18, n + 8)]]
        return out, st
    if kind == "trapezoid":
        s = w * .18
        return poly([(x + s, y), (r - s, y), (r, b), (x, b)])
    if kind == "mux":
        s = h * .2
        return poly([(x, y), (r, y + s), (r, b - s), (x, b)])
    if kind == "alu":
        s = w * .22
        return poly([(x, y), (cx - w * .1, y), (cx, y + h * .24), (cx + w * .1, y), (r, y), (r - s, b), (x + s, b)])
    if kind == "cylinder":
        e = min(h * .14, w * .2)
        side = [(x, y + e)] + arc(cx, y + e, w / 2.0, e, 180, 360, 16) + arc(cx, b - e, w / 2.0, e, 0, 180, 16)
        return side, [side + [side[0]], arc(cx, y + e, w / 2.0, e, 180, 0, 16)]
    if kind == "document":
        wave = [(r - w * i / 12.0, b - h * .08 + h * .07 * math.sin(i / 12.0 * 2 * math.pi)) for i in range(13)]
        out = [(x, y), (r, y)] + wave
        return out, [[(x, y), (r, y)], [(r, y), wave[0]], wave, [wave[-1], (x, y)]]
    if kind == "cloud":
        out, n = [], 9
        for i in range(n):
            a = 360.0 * i / n
            px, py = cx + w * .36 * math.cos(math.radians(a)), cy + h * .32 * math.sin(math.radians(a))
            out += arc(px, py, w * .155, h * .2, a - 62, a + 62, 7)
        return closed(out)
    if kind == "actor":
        hr = min(w * .3, h * .15)
        neck, hip = y + 2 * hr, y + h * .64
        out = [(x, y), (r, y), (r, b), (x, b)]
        return out, [arc(cx, y + hr, hr, hr, -90, 270, 18), [(cx, neck), (cx, hip)], [(x, neck + h * .13), (r, neck + h * .13)],
                     [(cx, hip), (x, b)], [(cx, hip), (r, b)]]
    if kind in ("and", "nand"):
        e = r - (14 if kind == "nand" else 0)
        q = min((e - x) * .5, h / 2.0)
        out = [(x, y), (e - q, y)] + arc(e - q, cy, q, h / 2.0, -90, 90, 14) + [(x, b)]
        st = [[(x, y), (x, b)], out[:1] + out[1:-1] + [(x, b)]]
    elif kind in ("or", "nor", "xor", "xnor"):
        e = r - (14 if kind in ("nor", "xnor") else 0)
        sx = x + (12 if kind[0] == "x" else 0)
        back = [(sx + (e - sx) * .2 * math.sin(math.pi * i / 10.0), b - h * i / 10.0) for i in range(11)]
        top = hf.smooth([(sx, y, True), (sx + (e - sx) * .5, y + h * .05, False), (e, cy, True)], 9)
        low = hf.smooth([(e, cy, True), (sx + (e - sx) * .5, b - h * .05, False), (sx, b, True)], 9)
        out, st = top + low + back[1:-1], [top, low, back]
        if kind[0] == "x":
            st.append([(px - 12, py) for px, py in back])
    elif kind in ("not", "buffer"):
        e = r - (14 if kind == "not" else 0)
        out, st = poly([(x, y), (e, cy), (x, b)])
    elif kind == "beaker":
        return [(x, y), (r, y), (r, b), (x, b)], [[(x - w * .06, y), (x, y + h * .05), (x, b)], [(x, b), (r, b)], [(r, b), (r, y)]]
    elif kind == "flask":
        n = w * .16
        out = [(cx - n, y), (cx + n, y), (cx + n, y + h * .35), (r, b), (x, b), (cx - n, y + h * .35)]
        return out, [[(cx - n * 1.3, y), (cx + n * 1.3, y)], [out[1], out[2], out[3]], [out[3], out[4]], [out[4], out[5], out[0]]]
    elif kind == "test_tube":
        q = w / 2.0
        body = [(x, y)] + arc(cx, b - q, q, q, 180, 0, 14) + [(r, y)]
        return body, [body, [(x - 6, y), (r + 6, y)]]
    elif kind == "convex_lens":
        lft = [(cx - w / 2.0 * math.sin(math.pi * i / 16.0), y + h * i / 16.0) for i in range(17)]
        rgt = [(cx + w / 2.0 * math.sin(math.pi * i / 16.0), b - h * i / 16.0) for i in range(17)]
        return lft + rgt[1:-1], [lft, rgt]
    elif kind == "concave_lens":
        lft = [(x + w * .36 * math.sin(math.pi * i / 16.0), y + h * i / 16.0) for i in range(17)]
        rgt = [(r - w * .36 * math.sin(math.pi * i / 16.0), b - h * i / 16.0) for i in range(17)]
        return lft + rgt, [lft, [(x, b), (r, b)], rgt, [(r, y), (x, y)]]
    else:
        raise SpecError("unknown shape type %r" % kind)
    if kind in ("nand", "nor", "xnor", "not"):
        st.append(arc(r - 7, cy, 7, 7, 180, 540, 12))
        out = [p for p in out]
        i = max(range(len(out)), key=lambda k: out[k][0])
        out.insert(i + 1, (r, cy))
    return out, st


SHAPES = ("box double_box round pill ellipse circle double_circle diamond parallelogram hexagon triangle triangle_down "
          "triangle_right opamp trapezoid mux alu cylinder document cloud actor and nand or nor xor xnor not buffer "
          "beaker flask test_tube convex_lens concave_lens").split()
UNLABELLED_OK = set("actor and nand or nor xor xnor not buffer opamp beaker flask test_tube convex_lens concave_lens".split())
COMPONENTS = ("resistor capacitor cell battery diode led zener inductor switch lamp ammeter voltmeter galvanometer "
              "ac_source fuse wire").split()


class Page:
    """Collects pen strokes for one page, plus what the checks need to know."""

    def __init__(self, seed, neat=1.0):
        self.rng = random.Random(seed)
        self.neat = neat
        self.ops = []
        self.step = 0
        self.errors, self.warnings = [], []
        self.shapes = {}      # id -> dict(outline, box)
        self.texts = []       # (box, string, owner)
        self.lines = []       # (points, name, ends, kind)
        self.regions = []     # (box, name, outline) of shapes, for the overlap checks
        self.pending = []
        self.effort = 0.0
        self.loose = set()

    # -- pen

    def wobble(self, pts, amount=1.0, overshoot=0.0):
        total = length(pts)
        if total < 1e-6:
            return pts
        n = max(8, min(700, int(total / 4.5)))
        amp = min(1.5, 0.3 + total * 0.0032) * amount * self.neat
        p1, p2 = self.rng.uniform(0, 6.28), self.rng.uniform(0, 6.28)
        f1, f2 = self.rng.uniform(240, 420), self.rng.uniform(70, 120)
        out = []
        for i in range(n + 1):
            (x, y), (dx, dy) = along(pts, i / float(n))
            s = total * i / n
            o = amp * (0.75 * math.sin(s / f1 * 6.28 + p1) + 0.25 * math.sin(s / f2 * 6.28 + p2))
            out.append((x - dy * o, y + dx * o))
        if overshoot:
            (x0, y0), (dx, dy) = out[0], along(pts, 0)[1]
            out[0] = (x0 - dx * overshoot, y0 - dy * overshoot)
            (x1, y1), (dx, dy) = out[-1], along(pts, 1)[1]
            out[-1] = (x1 + dx * overshoot, y1 + dy * overshoot)
        return out

    def pen(self, pts, color="black", width=PEN, dashed=False, wobble=1.0, overshoot=0.0):
        if color not in INK:
            raise SpecError("unknown color %r; use one of %s" % (color, ", ".join(INK)))
        if wobble:
            pts = self.wobble(pts, wobble, overshoot)
        if not dashed:
            self.ops.append(["stroke", pts, width, INK[color], self.step])
            return
        on, off = (3, 9) if dashed == "dots" else (13, 9)
        total, s = length(pts), 0.0
        while s < total:
            e = min(total, s + on * self.rng.uniform(.85, 1.15))
            piece = [along(pts, s / total)[0]] + [along(pts, (s + (e - s) * j / 3.0) / total)[0] for j in (1, 2, 3)]
            self.ops.append(["stroke", piece, width, INK[color], self.step])
            s = e + off

    def fill(self, pts, rgb):
        self.ops.append(["fill", list(pts), rgb, self.step])

    def dot(self, p, r=4.5, color="black"):
        self.fill(arc(p[0], p[1], r, r, 0, 340, 12), INK[color])

    def hatch(self, poly, style, color="pencil"):
        if style == "dots":
            x0, y0, x1, y1 = bounds(poly)
            y, row = y0 + 9, 0
            while y < y1:
                x = x0 + 9 + (row % 2) * 9
                while x < x1:
                    p = (x + self.rng.uniform(-2.5, 2.5), y + self.rng.uniform(-2.5, 2.5))
                    if inside(p, poly):
                        self.dot(p, 1.5, color)
                    x += 18
                y, row = y + 13, row + 1
            return
        styles = {"hatch": [(45, 15)], "dense": [(45, 8)], "cross": [(45, 15), (-45, 15)], "horizontal": [(0, 12)], "vertical": [(90, 12)]}
        if style not in styles:
            raise SpecError("unknown fill %r; use hatch, dense, cross, horizontal, vertical or dots" % style)
        for angle, gap in styles[style]:
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            rot = [(x * c - y * s, x * s + y * c) for x, y in poly]
            _, y0, _, y1 = bounds(rot)
            y = y0 + gap * .6
            while y < y1:
                xs = sorted(ax + (y - ay) * (bx - ax) / (by - ay)
                            for (ax, ay), (bx, by) in zip(rot, rot[1:] + rot[:1]) if (ay <= y) != (by <= y))
                for a, b in zip(xs[::2], xs[1::2]):
                    if b - a > 5:
                        a, b = a + 2, b - 2
                        self.pen([(a * c + y * s, -a * s + y * c), (b * c + y * s, -b * s + y * c)], color, 1.2, wobble=.6)
                y += gap * self.rng.uniform(.88, 1.12)

    # -- text

    def write(self, x, y, text, size=TEXT, color="blue", align="center", valign="middle", width=PEN, max_w=None,
              owner=None, rotate=0, underline=False, backing=False, check=True, line_gap=1.28):
        """Write text with its anchor at (x, y); returns the box it covers."""
        text = str(text)
        bad = hf.unsupported(text)
        if bad:
            self.errors.append("cannot write %s in \"%s\": use plain letters, Greek or common maths symbols"
                               % (" ".join(repr(c) for c in bad), hf.plain(text)[:50]))
        lines = wrap(text, size, max_w)
        gap = size * line_gap
        cap, desc = size * 8 / hf.EM, size * 2.6 / hf.EM
        block = cap + gap * (len(lines) - 1)
        top = {"top": 0.0, "middle": -block / 2.0, "bottom": -block}[valign]
        wide = max(hf.width(t, size) for t in lines)
        left = {"left": 0.0, "center": -wide / 2.0, "right": -wide}[align]
        ca, sa = math.cos(math.radians(rotate)), math.sin(math.radians(rotate))

        def place(px, py):
            return (x + px * ca - py * sa, y + px * sa + py * ca)
        tail = desc if any(c in "gjpqy,;()[]{}|_" for c in lines[-1]) else size * .1
        corners = [place(left, top), place(left + wide, top), place(left, top + block + tail), place(left + wide, top + block + tail)]
        box = bounds(corners)
        if backing:
            self.fill([place(left - 4, top - 4), place(left + wide + 4, top - 4),
                       place(left + wide + 4, top + block + tail + 3), place(left - 4, top + block + tail + 3)], PAPER)
        pen = width * max(.62, min(1.5, size / float(TEXT)))
        for i, t in enumerate(lines):
            w = hf.width(t, size)
            lx = {"left": 0.0, "center": -w / 2.0, "right": -w}[align]
            base = top + cap + i * gap
            for st in hf.strokes(t, size, self.rng, .8 * self.neat):
                self.ops.append(["stroke", [place(lx + px, base + py) for px, py in st], pen, INK[color], self.step])
            if underline:
                self.pen([place(lx - 3, base + desc * .8), place(lx + w + 3, base + desc * .8)], color, pen, wobble=.8)
            if not rotate:
                self.ops.append(["text", x + lx, y + base, size * .8, hf.plain(t), w, self.step])
            else:
                self.ops.append(["text", box[0], box[3], size * .8, hf.plain(t), w, self.step])
        if check:
            self.texts.append((box, hf.plain(text).replace("\n", " "), owner))
            self.effort += 1.5 + .45 * len(text)
        return box

    # -- checks

    def report(self, W, H):
        name = lambda s: '"%s"' % (s if len(s) < 42 else s[:39] + "...")
        for i, (a, ta, _) in enumerate(self.texts):
            if a[0] < -8 or a[1] < -8 or a[2] > W + 8 or a[3] > H + 8:
                self.errors.append("text %s runs off the page (box %s, page is %d x %d)" % (name(ta), [int(v) for v in a], W, H))
            for b, tb, _ in self.texts[i + 1:]:
                if boxes_hit(a, b, 3):
                    self.errors.append("text %s overlaps or almost touches text %s near (%d, %d)" % (name(ta), name(tb), (max(a[0], b[0])), max(a[1], b[1])))
        for pts, who, ends, kind in self.lines:
            box = bounds(pts)
            if box[0] < -8 or box[1] < -8 or box[2] > W + 8 or box[3] > H + 8:
                self.errors.append("%s runs off the page" % who)
            for tb, t, owner in self.texts:
                if owner is not None and owner == who:
                    continue
                if line_hits_box(pts, tb):
                    self.errors.append("%s crosses or touches the text %s; move one of them or route the line around it" % (who, name(t)))
            if kind == "arrow":
                for rb, rn, outline in self.regions:
                    if rn in ends or rn in self.loose:
                        continue
                    if inside(pts[0], outline) and inside(pts[-1], outline):
                        continue
                    if line_hits_box(pts, grow(rb, -5)) and any(inside(along(pts, k / 40.0)[0], outline) for k in range(2, 39)):
                        if not inside(pts[0], outline) and not inside(pts[-1], outline):
                            self.errors.append("%s passes through \"%s\"; route it around with \"via\" or an elbow" % (who, rn))
        for i, (a, an, ao) in enumerate(self.regions):
            if a[0] < -8 or a[1] < -8 or a[2] > W + 8 or a[3] > H + 8:
                self.errors.append("\"%s\" runs off the page (box %s, page is %d x %d)" % (an, [int(v) for v in a], W, H))
            for tb, t, owner in self.texts:
                if owner == an or an in self.loose:
                    continue
                ring = ao + ao[:1]
                if line_hits_box(ring, tb):
                    self.errors.append("the outline of \"%s\" cuts through the text %s" % (an, name(t)))
            for b, bn, _ in self.regions[i + 1:]:
                if an in self.loose or bn in self.loose or not boxes_hit(grow(a, -4), grow(b, -4)):
                    continue
                small, big = (a, b) if (a[2] - a[0]) * (a[3] - a[1]) < (b[2] - b[0]) * (b[3] - b[1]) else (b, a)
                if not (small[0] >= big[0] - 4 and small[1] >= big[1] - 4 and small[2] <= big[2] + 4 and small[3] <= big[3] + 4):
                    self.warnings.append("\"%s\" and \"%s\" partly overlap; if that is intended set \"overlap_ok\": true on one" % (an, bn))
        arrows = [l for l in self.lines if l[3] == "arrow" and l[1].startswith("arrow ")]
        for i, a in enumerate(arrows):
            for b in arrows[i + 1:]:
                if dist(a[0][-1], b[0][-1]) < 12:
                    self.warnings.append("%s and %s end in the same spot; spread them with \"id.side:0.3\"" % (a[1], b[1]))
                elif min(dist(p, q) for p in (a[0][0], a[0][-1]) for q in (b[0][0], b[0][-1])) > 12 and \
                        any(cross(p, q, u, v) for p, q in zip(a[0], a[0][1:]) for u, v in zip(b[0], b[0][1:])):
                    self.warnings.append("%s and %s cross each other" % (a[1], b[1]))
        leaders = [l for l in self.lines if l[3] == "leader"]
        for i, a in enumerate(leaders):
            for b in leaders[i + 1:]:
                if any(cross(p, q, r, s) for p, q in zip(a[0], a[0][1:]) for r, s in zip(b[0], b[0][1:])):
                    self.warnings.append("%s and %s cross each other" % (a[1], b[1]))


def cross(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def wrap(text, size, max_w, indent=0.0, cut=False):
    """Break text into lines; `indent` is space already used on the first line, `cut` splits overlong words such as links."""
    lines = []
    for para in str(text).split("\n"):
        if not max_w:
            lines.append(para)
            continue
        cur = ""
        for word in para.split():
            trial = word if not cur else cur + " " + word
            if hf.width(trial, size) > max_w - (0 if lines else indent) and (cur or (indent and not lines)):
                lines.append(cur)
                cur = word
            else:
                cur = trial
            while cut and hf.width(cur, size) > max_w and len(cur) > 4:
                n = len(cur)
                while n > 1 and hf.width(cur[:n], size) > max_w:
                    n -= 1
                lines.append(cur[:n])
                cur = cur[n:]
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- elements

SIDES = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}


def side_point(shape, side, frac):
    out = shape["outline"]
    x0, y0, x1, y1 = shape["box"]
    ring = list(zip(out, out[1:] + out[:1]))
    if side in ("left", "right"):
        y = y0 + (y1 - y0) * frac
        xs = [a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in ring if (a[1] <= y) != (b[1] <= y)]
        return ((min(xs) if side == "left" else max(xs)) if xs else (x0 if side == "left" else x1), y)
    x = x0 + (x1 - x0) * frac
    ys = [a[1] + (x - a[0]) * (b[1] - a[1]) / (b[0] - a[0]) for a, b in ring if (a[0] <= x) != (b[0] <= x)]
    return (x, (min(ys) if side == "top" else max(ys)) if ys else (y0 if side == "top" else y1))


def center(shape):
    x0, y0, x1, y1 = shape["box"]
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)


def edge_towards(shape, target):
    c = center(shape)
    best, out = None, shape["outline"]
    for a, b in zip(out, out[1:] + out[:1]):
        rx, ry, sx, sy = target[0] - c[0], target[1] - c[1], b[0] - a[0], b[1] - a[1]
        den = rx * sy - ry * sx
        if abs(den) < 1e-9:
            continue
        t = ((a[0] - c[0]) * sy - (a[1] - c[1]) * sx) / den
        u = ((a[0] - c[0]) * ry - (a[1] - c[1]) * rx) / den
        if t > 0 and -1e-6 <= u <= 1 + 1e-6 and (best is None or t > best):
            best = t
    return c if best is None else (c[0] + (target[0] - c[0]) * best, c[1] + (target[1] - c[1]) * best)


def resolve(page, ref, what):
    """Returns (point or None, shape or None, side or None, id or None)."""
    if isinstance(ref, (list, tuple)):
        return pt(ref, what), None, None, None
    if not isinstance(ref, str):
        raise SpecError("%s must be an id, \"id.side\" or [x, y], got %r" % (what, ref))
    if ref in page.shapes:
        return None, page.shapes[ref], None, ref
    m = re.match(r"^(.*)\.(left|right|top|bottom)(?::([0-9.]+))?$", ref)
    if not m or m.group(1) not in page.shapes:
        raise SpecError("%s refers to %r, but no such shape was drawn before it. Known ids: %s"
                        % (what, ref, ", ".join(sorted(page.shapes)) or "none"))
    shape = page.shapes[m.group(1)]
    return side_point(shape, m.group(2), float(m.group(3) or .5)), shape, m.group(2), m.group(1)


def connect(page, el):
    if "from" not in el or "to" not in el:
        raise SpecError("an %s needs \"from\" and \"to\"" % el["type"])
    p, ps, pside, pid = resolve(page, el["from"], "\"from\"")
    q, qs, qside, qid = resolve(page, el["to"], "\"to\"")
    via = [pt(v, "via point") for v in el.get("via", [])]
    route = el.get("route", "straight")
    if route not in ("straight", "elbow", "curve"):
        raise SpecError("unknown route %r; use straight, elbow or curve" % route)
    if ps and qs and p is None and q is None and not via and route != "curve":
        a, b = ps["box"], qs["box"]
        ox0, ox1, oy0, oy1 = max(a[0], b[0]), min(a[2], b[2]), max(a[1], b[1]), min(a[3], b[3])
        apart_y, apart_x = a[3] <= b[1] or b[3] <= a[1], a[2] <= b[0] or b[2] <= a[0]
        if apart_y and ox1 - ox0 > 16:
            x, down = (ox0 + ox1) / 2.0, a[3] <= b[1]
            p = side_point(ps, "bottom" if down else "top", (x - a[0]) / (a[2] - a[0]))
            q = side_point(qs, "top" if down else "bottom", (x - b[0]) / (b[2] - b[0]))
        elif apart_x and oy1 - oy0 > 16:
            y, right = (oy0 + oy1) / 2.0, a[2] <= b[0]
            p = side_point(ps, "right" if right else "left", (y - a[1]) / (a[3] - a[1]))
            q = side_point(qs, "left" if right else "right", (y - b[1]) / (b[3] - b[1]))
    if route == "elbow" and not via:
        ca, cb = p or center(ps), q or center(qs)
        horizontal = abs(cb[0] - ca[0]) >= abs(cb[1] - ca[1])
        if pside is None and ps and p is None:
            pside = ("right" if cb[0] > ca[0] else "left") if horizontal else ("bottom" if cb[1] > ca[1] else "top")
            p = side_point(ps, pside, .5)
        if qside is None and qs and q is None:
            if pside in ("left", "right"):
                qside = "left" if cb[0] > ca[0] else "right"
            else:
                qside = "top" if cb[1] > ca[1] else "bottom"
            q = side_point(qs, qside, .5)
        ph = pside in ("left", "right") if pside else horizontal
        qh = qside in ("left", "right") if qside else ph
        mid = num(el.get("mid", .5), "mid")
        if ph and qh:
            m = p[0] + (q[0] - p[0]) * mid
            via = [(m, p[1]), (m, q[1])]
        elif not ph and not qh:
            m = p[1] + (q[1] - p[1]) * mid
            via = [(p[0], m), (q[0], m)]
        else:
            via = [(q[0], p[1])] if ph else [(p[0], q[1])]
    first = via[0] if via else (q or center(qs))
    last = via[-1] if via else (p or center(ps))
    p = p or edge_towards(ps, first)
    q = q or edge_towards(qs, last)
    pts = [p] + via + [q]
    if route == "curve":
        if via:
            pts = curve_through(pts)
        else:
            bend = num(el.get("bend", .22), "bend")
            d = dist(p, q)
            nx, ny = (q[1] - p[1]) / d, -(q[0] - p[0]) / d
            mid = ((p[0] + q[0]) / 2.0 + nx * d * bend, (p[1] + q[1]) / 2.0 + ny * d * bend)
            pts = curve_through([p, mid, q])
    else:
        pts = [a for i, a in enumerate(pts) if i == 0 or dist(a, pts[i - 1]) > .5]
    return pts, {i for i in (pid, qid) if i}


def arrowhead(page, tip, direction, color, size=17, width=PEN):
    a = math.atan2(direction[1], direction[0])
    for s in (-1, 1):
        t = a + math.pi + s * math.radians(page.rng.uniform(23, 29))
        d = size * page.rng.uniform(.9, 1.1)
        page.pen([(tip[0] + d * math.cos(t), tip[1] + d * math.sin(t)), tip], color, width, wobble=.4)


def do_arrow(page, el, plain_line=False):
    pts, ids = connect(page, el)
    color = el.get("color", "black")
    width = PEN * (1.7 if el.get("thick") else 1.0)
    heads = el.get("heads", "none" if plain_line else "end")
    if heads not in ("end", "start", "both", "none"):
        raise SpecError("\"heads\" must be end, start, both or none")
    who = "%s %s \u2192 %s" % ("line" if plain_line else "arrow", _ref(el["from"]), _ref(el["to"]))
    tip = 0
    if el.get("bus"):
        tip = _bus(page, pts, color, heads)
    else:
        runs = [pts] if el.get("route") == "curve" else [[a, b] for a, b in zip(pts, pts[1:])]
        for run in runs:
            page.pen(run, color, width, el.get("dashed", False), wobble=.8)
        if heads in ("end", "both"):
            arrowhead(page, pts[-1], along(pts, 1 - min(.5, 12 / max(12.1, length(pts))))[1], color, 21 if el.get("thick") else 17, width)
        if heads in ("start", "both"):
            d = along(pts, min(.5, 12 / max(12.1, length(pts))))[1]
            arrowhead(page, pts[0], (-d[0], -d[1]), color, 21 if el.get("thick") else 17, width)
    page.lines.append((pts, who, ids, "arrow"))
    page.effort += 4
    if el.get("label"):
        page.pending.append((pts, el, who, 14 if tip else 0, page.step))


def _ref(r):
    return r if isinstance(r, str) else "[%d,%d]" % (r[0], r[1])


def _bus(page, pts, color, heads):
    """A wide double-lined arrow, as used for data and address buses."""
    a, b = pts[0], pts[-1]
    d = dist(a, b) or 1.0
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    h, wing, tip = 8.0, 17.0, min(24.0, d * .3)

    def at(s, o):
        return (a[0] + ux * s - uy * o, a[1] + uy * s + ux * o)
    s0 = tip if heads in ("start", "both") else 0.0
    s1 = d - tip if heads in ("end", "both") else d
    for o in (-h, h):
        page.pen([at(s0, o), at(s1, o)], color, PEN, wobble=.7)
    if heads in ("end", "both"):
        for o in (-1, 1):
            page.pen([at(s1, o * h), at(s1, o * wing)], color, PEN, wobble=.3)
            page.pen([at(s1, o * wing), at(d, 0)], color, PEN, wobble=.3)
    if heads in ("start", "both"):
        for o in (-1, 1):
            page.pen([at(s0, o * h), at(s0, o * wing)], color, PEN, wobble=.3)
            page.pen([at(s0, o * wing), at(0, 0)], color, PEN, wobble=.3)
    return True


def place_label(page, pts, el, who, extra, step, W, H):
    """Put a connector's label where it touches nothing."""
    page.step = step
    text, size = str(el["label"]), num(el.get("size", 22), "size")
    color = el.get("label_color", "blue")
    if "label_at" in el:
        x, y = pt(el["label_at"], "label_at")
        page.write(x, y, text, size, color, max_w=el.get("label_width"))
        return
    max_w = num(el.get("label_width", 240), "label_width")
    lines = wrap(text, size, max_w)
    w, h = max(hf.width(t, size) for t in lines), size * (.75 + 1.28 * (len(lines) - 1))
    best = None
    spots = [(rank, t, flip, more) for rank, t in enumerate((.5, .4, .6, .3, .7, .2, .8)) for flip in (0, 1) for more in (0, 10, 24)]
    for rank, t, flip, more in spots:
        (x, y), (dx, dy) = along(pts, t)
        nx, ny = (dy, -dx) if (dy > 0.05 or (abs(dy) <= .05 and dx > 0)) else (-dy, dx)
        if flip:
            nx, ny = -nx, -ny
        off = abs(nx) * w / 2.0 + abs(ny) * h / 2.0 + 9 + extra + more
        cx, cy = x + nx * off, y + ny * off
        box = (cx - w / 2.0 - 3, cy - h / 2.0 - 3, cx + w / 2.0 + 3, cy + h / 2.0 + size * .28)
        cost = rank * .3 + flip * .2 + more * .06
        cost += 10 * sum(boxes_hit(box, tb, 3) for tb, _, _ in page.texts)
        cost += 8 * sum(line_hits_box(lp, box) for lp, _, _, _ in page.lines)
        cost += 8 * sum(line_hits_box(o + o[:1], box) for _, _, o in page.regions)
        cost += 20 * (box[0] < 0 or box[1] < 0 or box[2] > W or box[3] > H)
        if best is None or cost < best[0]:
            best = (cost, cx, cy)
    page.write(best[1], best[2], text, size, color, max_w=max_w)


def do_shape(page, el):
    kind = el["type"]
    x, y = num(el.get("x"), kind + " x"), num(el.get("y"), kind + " y")
    w, h = num(el.get("w", el.get("d")), kind + " w"), num(el.get("h", el.get("d", el.get("w"))), kind + " h")
    if w <= 0 or h <= 0:
        raise SpecError("%s %r needs a positive width and height" % (kind, el.get("id", el.get("text", ""))))
    outline, strokes = shape_geometry(kind, x, y, w, h)
    name = str(el.get("id") or hf.plain(str(el.get("text", ""))).split("\n")[0] or "%s at (%d,%d)" % (kind, x, y))
    if el.get("fill"):
        page.hatch(outline, el["fill"], el.get("fill_color", "pencil"))
    color, width = el.get("color", "black"), PEN * (1.6 if el.get("thick") else 1.0)
    for st in strokes:
        page.pen(st, color, width, el.get("dashed", False), overshoot=page.rng.uniform(.5, 2.2) if len(st) == 2 else 0)
    page.effort += 3 + .6 * len(strokes)
    text = el.get("text")
    if text:
        pad = {"diamond": .62, "ellipse": .8, "circle": .8, "double_circle": .74, "cloud": .74, "triangle": .5, "triangle_down": .5,
               "triangle_right": .6, "opamp": .6, "parallelogram": .74, "hexagon": .8, "flask": .6}.get(kind, .9)
        size, floor = num(el.get("size", TEXT), "size"), MIN_TEXT
        room = w * pad if kind != "actor" else 400
        tall = h * {"diamond": .62, "ellipse": .78, "circle": .78, "triangle": .5, "cylinder": .72}.get(kind, .92)
        while True:
            lines = wrap(text, size, room)
            fits = max(hf.width(t, size) for t in lines) <= room and size * (.75 + 1.28 * (len(lines) - 1)) <= tall
            if fits or size <= floor or kind == "actor":
                break
            size -= 1
        if not fits and kind != "actor":
            page.errors.append("text \"%s\" does not fit inside its %s; make it at least %d wide or shorten the text"
                               % (hf.plain(text).replace("\n", " "), kind, int(max(hf.width(t, MIN_TEXT) for t in lines) / pad) + 6))
        pos = el.get("text_pos", "below" if kind == "actor" else "center")
        tx, ty, va = x + w / 2.0, y + h / 2.0, "middle"
        if kind == "cylinder":
            ty += h * .07
        if kind in ("triangle", "flask"):
            ty = y + h * .68
        if kind == "triangle_down":
            ty = y + h * .32
        if kind == "triangle_right":
            tx = x + w * .38
        if pos == "top":
            ty, va = y + 12 + (h * .2 if kind == "cylinder" else 0), "top"
        elif pos == "bottom":
            ty, va = y + h - 14, "bottom"
        elif pos == "above":
            ty, va = y - 12, "bottom"
        elif pos == "below":
            ty, va = y + h + 12, "top"
        elif pos != "center":
            raise SpecError("text_pos must be center, top, bottom, above or below")
        page.write(tx, ty, text, size, el.get("text_color", "blue"), "center", va, max_w=room, owner=name,
                   underline=el.get("underline", False), backing=bool(el.get("fill")) and pos in ("center", "top", "bottom"))
    elif kind not in UNLABELLED_OK and not el.get("no_label"):
        page.warnings.append("%s has no text. Label it, or set \"no_label\": true if a separate label names it" % name)
    if el.get("overlap_ok"):
        page.loose.add(name)
    page.regions.append((bounds(outline), name, outline))
    if el.get("id"):
        if el["id"] in page.shapes:
            raise SpecError("the id %r is used twice" % el["id"])
        page.shapes[el["id"]] = {"outline": outline, "box": bounds(outline)}


def do_text(page, el):
    color = el.get("color", "blue")
    page.write(num(el.get("x"), "text x"), num(el.get("y"), "text y"), el.get("text", ""), num(el.get("size", TEXT), "size"), color,
               el.get("align", "center"), el.get("valign", "middle"), max_w=el.get("w"), rotate=num(el.get("rotate", 0), "rotate"),
               underline=el.get("underline", False), backing=el.get("backing", False), width=PEN * (1.35 if el.get("bold") else 1))


def do_curve(page, el):
    points = [pt(p) for p in el.get("points", [])]
    if len(points) < 2:
        raise SpecError("a %s needs at least two points" % el["type"])
    closed = el.get("closed", False)
    if el["type"] == "polyline":
        pts = points + ([points[0]] if closed else [])
        runs = [[a, b] for a, b in zip(pts, pts[1:])]
    else:
        pts = curve_through(points, closed)
        runs = [pts]
    if el.get("fill"):
        page.hatch(pts[:-1] if closed else pts, el["fill"], el.get("fill_color", "pencil"))
    color, width = el.get("color", "black"), PEN * (1.6 if el.get("thick") else 1.0)
    for r in runs:
        page.pen(r, color, width, el.get("dashed", False), wobble=.7)
    heads = el.get("heads", "none")
    if heads in ("end", "both"):
        arrowhead(page, pts[-1], along(pts, .97)[1], color)
    if heads in ("start", "both"):
        d = along(pts, .03)[1]
        arrowhead(page, pts[0], (-d[0], -d[1]), color)
    page.effort += 3 + length(pts) / 160.0
    name = str(el.get("id") or "curve at (%d,%d)" % points[0])
    page.lines.append((pts, name, set(), "curve"))
    if el.get("id"):
        page.shapes[el["id"]] = {"outline": pts, "box": bounds(pts)}


def do_tube(page, el):
    """Two parallel walls along a centre line: vessels, tubules, pipes, nerve fibres. It covers what it is drawn over."""
    points = [pt(p) for p in el.get("points", [])]
    if len(points) < 2:
        raise SpecError("a tube needs at least two points")
    mid = curve_through(points) if len(points) > 2 else [along(points, i / 20.0)[0] for i in range(21)]
    w0 = num(el.get("width", 30), "tube width") / 2.0
    w1 = num(el.get("end_width", w0 * 2), "tube end_width") / 2.0
    left, right = [], []
    for i, p in enumerate(mid):
        a, b = mid[max(0, i - 1)], mid[min(len(mid) - 1, i + 1)]
        d = dist(a, b) or 1.0
        nx, ny, w = -(b[1] - a[1]) / d, (b[0] - a[0]) / d, w0 + (w1 - w0) * i / (len(mid) - 1.0)
        left.append((p[0] + nx * w, p[1] + ny * w))
        right.append((p[0] - nx * w, p[1] - ny * w))
    for i in range(len(mid) - 1):  # cover what is underneath, piece by piece so that coils stay solid
        page.fill([left[i], left[i + 1], right[i + 1], right[i]], PAPER)
    if el.get("fill"):
        page.hatch(left + right[::-1], el["fill"], el.get("fill_color", "pencil"))
    color, name = el.get("color", "black"), str(el.get("id") or "tube at (%d,%d)" % points[0])
    for wall in (left, right):
        page.pen(wall, color, PEN * (1.6 if el.get("thick") else 1.0), wobble=.5)
        page.lines.append((wall, name, set(), "curve"))
    if el.get("cap") in ("start", "both"):
        page.pen([left[0], right[0]], color, wobble=.3)
    if el.get("cap") in ("end", "both"):
        page.pen([left[-1], right[-1]], color, wobble=.3)
    for t in el.get("flow", []):  # small arrows inside the tube
        (x, y), (dx, dy) = along(mid, num(t, "flow position"))
        page.pen([(x - dx * 16, y - dy * 16), (x + dx * 12, y + dy * 12)], "blue", PEN * .9, wobble=.3)
        arrowhead(page, (x + dx * 12, y + dy * 12), (dx, dy), "blue", 11, PEN * .9)
    page.effort += 6 + length(mid) / 90.0
    if el.get("id"):
        out = left + right[::-1]
        page.shapes[el["id"]] = {"outline": out, "box": bounds(out)}


def leader(page, box, target, who, color="black", dot=True):
    cy = (box[1] + box[3]) / 2.0
    start = (box[2] + 7, cy) if target[0] > box[2] else (box[0] - 7, cy)
    if box[0] <= target[0] <= box[2]:
        start = (target[0], box[3] + 5) if target[1] > cy else (target[0], box[1] - 5)
    page.pen([start, target], color, PEN * .7, wobble=.5)
    if dot:
        page.dot(target, 3.4, color)
    page.lines.append(([start, target], who, set(), "leader"))
    page.effort += 1.5


def do_label(page, el):
    x, y = pt(el.get("at"), "label \"at\"")
    to = el.get("to")
    targets = [pt(t, "label \"to\"") for t in (to if to and isinstance(to[0], (list, tuple)) else [to] if to else [])]
    side = el.get("align") or ("left" if not targets else "right" if targets[0][0] > x else "left")
    who = "leader of \"%s\"" % hf.plain(str(el.get("text", "")))
    box = page.write(x, y, el.get("text", ""), num(el.get("size", 24), "size"), el.get("color", "blue"), side, max_w=el.get("w"), owner=who)
    for t in targets:
        leader(page, box, t, who, dot=el.get("dot", True))


def do_labels(page, el):
    """A tidy column of labels with leader lines that do not cross."""
    side, size = el.get("side", "right"), num(el.get("size", 24), "size")
    if side not in ("left", "right"):
        raise SpecError("labels \"side\" must be left or right")
    x, max_w = num(el.get("x"), "labels x"), el.get("w")
    items = sorted((dict(i, to=pt(i.get("to"), "label \"to\"")) for i in el.get("items", [])), key=lambda i: i["to"][1])
    if not items:
        raise SpecError("labels needs \"items\"")
    heights = [size * 1.28 * len(wrap(i["text"], size, max_w)) for i in items]
    gap = num(el.get("gap", 14), "gap")
    ys = []
    for i, h in zip(items, heights):  # start level with the target, then push down to keep clear
        y = i["to"][1]
        if ys:
            y = max(y, ys[-1] + (heights[len(ys) - 1] + h) / 2.0 + gap)
        ys.append(y)
    # Pushing down only ever moves labels below their targets; shift the column back to centre it.
    off = sum(y - i["to"][1] for y, i in zip(ys, items)) / len(ys)
    ys = [y - off for y in ys]
    lo, hi = el.get("range", [None, None])
    if lo is not None and ys[0] - heights[0] / 2 < lo:
        ys = [y + lo - (ys[0] - heights[0] / 2) for y in ys]
    if hi is not None and ys[-1] + heights[-1] / 2 > hi:
        ys = [y - (ys[-1] + heights[-1] / 2 - hi) for y in ys]
    for i, y in zip(items, ys):
        do_label(page, {"type": "label", "text": i["text"], "at": [x, y], "to": list(i["to"]), "size": size, "w": max_w,
                        "align": "left" if side == "right" else "right", "color": el.get("color", "blue")})


def do_brace(page, el):
    a, b = pt(el.get("from"), "brace from"), pt(el.get("to"), "brace to")
    d = dist(a, b)
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    depth = num(el.get("depth", 22), "depth")
    s = -1 if el.get("flip") else 1

    def at(t, o, corner=False):
        return (a[0] + ux * d * t + uy * o * s, a[1] + uy * d * t - ux * o * s, corner)
    e = min(.16, 26 / d)
    pts = hf.smooth([at(0, 0), at(e, depth * .5), at(.5 - e, depth * .5), at(.5, depth, True), at(.5 + e, depth * .5), at(1 - e, depth * .5), at(1, 0)], 9)
    page.pen(pts, el.get("color", "black"), wobble=.4)
    page.lines.append((pts, "brace", set(), "curve"))
    page.effort += 2
    if el.get("text"):
        x, y, _ = at(.5, depth + 12)
        nx, ny = uy * s, -ux * s
        al = "center" if abs(nx) < .5 else "left" if nx > 0 else "right"
        va = "middle" if abs(nx) >= .5 else "top" if ny > 0 else "bottom"
        page.write(x, y, el["text"], num(el.get("size", 24), "size"), "blue", al, va, max_w=el.get("w"))


def do_component(page, el):
    kind = el.get("kind")
    if kind not in COMPONENTS:
        raise SpecError("unknown component %r; use one of %s" % (kind, ", ".join(COMPONENTS)))
    a, _, _, ia = resolve(page, el.get("from"), "component from")
    b, _, _, ib = resolve(page, el.get("to"), "component to")
    if a is None or b is None:
        raise SpecError("a component needs exact ends: [x, y] or \"id.side\"")
    d = dist(a, b)
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    half = {"resistor": 42, "inductor": 46, "capacitor": 7, "cell": 7, "battery": 24, "diode": 15, "led": 15, "zener": 15, "switch": 28,
            "fuse": 34, "wire": 0}.get(kind, 25)
    if d < 2 * half + 6:
        raise SpecError("the %s from %s to %s needs at least %d units of length" % (kind, _ref(el["from"]), _ref(el["to"]), 2 * half + 20))
    m, color = d / 2.0, el.get("color", "black")

    def at(s, o=0.0):
        return (a[0] + ux * (m + s) - uy * o, a[1] + uy * (m + s) + ux * o)

    def pen(*pts, **kw):
        page.pen([at(*p) for p in pts], color, kw.get("width", PEN), wobble=.35)
    if kind == "wire":
        page.pen([a, b], color, wobble=.8)
    else:
        page.pen([a, at(-half)], color, wobble=.6)
        page.pen([at(half), b], color, wobble=.6)
    if kind == "resistor":
        z = [(-42, 0)] + [(-35 + 14 * i, 15 * (-1) ** (i + 1)) for i in range(6)] + [(42, 0)]
        for p, q in zip(z, z[1:]):
            pen(p, q)
    elif kind == "inductor":
        page.pen([at(-46 + 23 * i + 11.5 - 11.5 * math.cos(t / 8.0 * math.pi), -17 * math.sin(t / 8.0 * math.pi)) for i in range(4) for t in range(9)],
                 color, wobble=.2)
    elif kind == "capacitor":
        pen((-7, -24), (-7, 24)), pen((7, -24), (7, 24))
    elif kind == "cell":
        pen((-7, -26), (-7, 26)), pen((7, -13), (7, 13), width=PEN * 1.8)
    elif kind == "battery":
        for s in (-24, 9):
            pen((s, -26), (s, 26)), pen((s + 14, -13), (s + 14, 13), width=PEN * 1.8)
        pen((-8, 0), (-4, 0)), pen((2, 0), (6, 0))
    elif kind in ("diode", "led", "zener"):
        pen((-15, -17), (-15, 17)), pen((-15, -17), (15, 0)), pen((-15, 17), (15, 0)), pen((15, -18), (15, 18))
        if kind == "zener":
            pen((15, -18), (22, -24)), pen((15, 18), (8, 24))
        if kind == "led":
            for s in (-4, 10):
                p, q = at(s, -22), at(s + 14, -42)
                page.pen([p, q], color, wobble=.2)
                arrowhead(page, q, ((q[0] - p[0]) / 24, (q[1] - p[1]) / 24), color, 9)
    elif kind == "switch":
        page.dot(at(-28), 4), page.dot(at(28), 4)
        pen(*(((-28, 0), (28, 0)) if el.get("closed") else ((-28, 0), (22, -26))))
    elif kind == "fuse":
        pen((-34, -11), (34, -11)), pen((34, -11), (34, 11)), pen((34, 11), (-34, 11)), pen((-34, 11), (-34, -11)), pen((-34, 0), (34, 0))
    elif kind != "wire":
        c = at(0)
        page.pen(arc(c[0], c[1], 25, 25, -90, 272, 30), color, wobble=.5)
        if kind == "lamp":
            for t in (45, 135):
                v = (25 * math.cos(math.radians(t)), 25 * math.sin(math.radians(t)))
                page.pen([(c[0] - v[0], c[1] - v[1]), (c[0] + v[0], c[1] + v[1])], color, wobble=.2)
        elif kind == "ac_source":
            page.pen([(c[0] - 14 + 28 * i / 16.0, c[1] - 9 * math.sin(i / 8.0 * math.pi)) for i in range(17)], color, wobble=.1)
        else:
            page.write(c[0], c[1], {"ammeter": "A", "voltmeter": "V", "galvanometer": "G"}[kind], 26, "black", owner="component")
    pts = [a, b]
    who = "%s %s \u2192 %s" % (kind, _ref(el["from"]), _ref(el["to"]))
    page.lines.append((pts, "component" if kind in ("ammeter", "voltmeter", "galvanometer") else who, {i for i in (ia, ib) if i}, "arrow"))
    if kind != "wire":
        r = 26 if half <= 25 else half
        ring = [at(-r, -28), at(r, -28), at(r, 28), at(-r, 28)]
        page.lines.append((ring[:2], who, set(), "curve")), page.lines.append((ring[2:], who, set(), "curve"))
        page.effort += 5
    if el.get("id"):
        r = max(half, 20)
        ring = [at(-r, -26), at(r, -26), at(r, 26), at(-r, 26)]
        page.shapes[el["id"]] = {"outline": ring, "box": bounds(ring)}
    if el.get("label"):
        page.pending.append((pts, el, who, {"wire": 0, "led": 44}.get(kind, 28), page.step))


def do_ground(page, el):
    x, y = pt(el.get("at"), "ground at")
    page.pen([(x, y), (x, y + 18)], wobble=.3)
    for i, w in enumerate((24, 15, 7)):
        page.pen([(x - w, y + 18 + i * 9), (x + w, y + 18 + i * 9)], wobble=.3)
    page.effort += 2


def do_table(page, el):
    x, y, w = num(el.get("x"), "table x"), num(el.get("y"), "table y"), num(el.get("w"), "table w")
    header, rows = el.get("header"), [[("" if c is None else str(c)) for c in r] for r in el.get("rows", [])]
    grid = ([[str(c) for c in header]] if header else []) + rows
    if not grid or any(len(r) != len(grid[0]) for r in grid):
        raise SpecError("every table row must have the same number of cells as the header")
    n, size = len(grid[0]), num(el.get("size", 22), "size")
    shares = el.get("cols") or [1] * n
    if len(shares) != n:
        raise SpecError("table \"cols\" needs one number per column")
    widths = [w * s / float(sum(shares)) for s in shares]
    xs = [x + sum(widths[:i]) for i in range(n + 1)]
    ys = [y]
    for r in grid:
        tall = max(len(wrap(c, size, cw - 18)) for c, cw in zip(r, widths))
        ys.append(ys[-1] + max(num(el.get("row_h", 0), "row_h"), size * (1.28 * tall + .75)))
    name = str(el.get("id") or "table at (%d,%d)" % (x, y))
    for yy in ys:
        page.pen([(x, yy), (x + w, yy)], overshoot=1.5)
    for xx in xs:
        page.pen([(xx, y), (xx, ys[-1])], overshoot=1.5)
    for ri, r in enumerate(grid):
        for ci, c in enumerate(r):
            if not c:
                continue
            head = header and ri == 0
            for t in wrap(c, size, widths[ci] - 18):
                if hf.width(t, size) > widths[ci] - 6:
                    page.errors.append("the word \"%s\" is wider than its table column" % t)
            left = el.get("align") == "left" and not head
            page.write(xs[ci] + (10 if left else widths[ci] / 2.0), (ys[ri] + ys[ri + 1]) / 2.0, c, size, "black" if head else "blue",
                       "left" if left else "center", max_w=widths[ci] - 18, owner=name, width=PEN * (1.3 if head else 1))
    out = [(x, y), (x + w, y), (x + w, ys[-1]), (x, ys[-1])]
    page.regions.append((bounds(out), name, out))
    page.effort += 2 * (len(xs) + len(ys))
    if el.get("id"):
        page.shapes[el["id"]] = {"outline": out, "box": bounds(out)}
    return ys[-1]


def wave(kind, cycles, n=64):
    out = []
    for i in range(int(n * cycles) + 1):
        t = i / float(n)
        s = math.sin(2 * math.pi * t)
        v = {"sine": s, "half": max(0.0, s), "full": abs(s), "square": 1.0 if t % 1 < .5 else -1.0,
             "triangle": 2 / math.pi * math.asin(s), "sawtooth": 2 * (t % 1) - 1, "damped": s * math.exp(-t * .7)}.get(kind)
        if v is None:
            raise SpecError("unknown wave %r; use sine, half, full, square, triangle, sawtooth or damped" % kind)
        if kind in ("square", "sawtooth") and out and abs(out[-1][1] - v) > 1:
            out.append((t, out[-1][1]))
        out.append((t, v))
    return out


def do_graph(page, el):
    x, y, w, h = (num(el.get(k), "graph " + k) for k in "xywh")
    (x0, x1), (y0, y1) = el.get("xrange", [0, 10]), el.get("yrange", [0, 10])
    name = str(el.get("id") or "graph at (%d,%d)" % (x, y))

    def at(p):
        return (x + (p[0] - x0) * w / float(x1 - x0), y + h - (p[1] - y0) * h / float(y1 - y0))
    ox, oy = at((max(x0, min(x1, 0)), max(y0, min(y1, 0))))
    axes = [[(x if x0 < 0 else ox, oy), (x + w + 16, oy)], [(ox, y + h if y0 < 0 else oy), (ox, y - 16)]]
    for a in axes:
        page.pen(a, wobble=.7)
        page.lines.append((a, name, set(), "curve"))
        arrowhead(page, a[1], along(a, 1)[1], "black", 15)
    if el.get("xlabel") and (y0 < 0 or el.get("xlabel_end")):  # the curve goes below the axis, so the name goes past its end
        page.write(x + w + 28, oy, el["xlabel"], 23, "blue", "left", max_w=el.get("xlabel_w", 90), owner=name)
    elif el.get("xlabel"):
        page.write(x + w + 16, oy + 18, el["xlabel"], 23, "blue", "right", "top", owner=name)
    if el.get("ylabel"):
        if el.get("ylabel_rotate"):
            page.write(ox - 26, y + h / 2.0, el["ylabel"], 23, "blue", rotate=-90, owner=name)
        else:
            page.write(ox, y - 26, el["ylabel"], 23, "blue", "center", "bottom", owner=name)
    if el.get("origin", True) and x0 >= 0 and y0 >= 0:
        page.write(ox - 12, oy + 14, "O", 21, "blue", "right", "top", owner=name)
    for axis in ("x", "y"):
        for t in el.get(axis + "ticks", []):
            v, s = (t["at"], t.get("text", "")) if isinstance(t, dict) else (t, "%g" % t)
            p = at((v, 0))[0] if axis == "x" else at((0, v))[1]
            if axis == "x":
                page.pen([(p, oy - 6), (p, oy + 6)], wobble=.2)
                page.write(p, oy + 12, s, 20, "blue", "center", "top", owner=name)
            else:
                page.pen([(ox - 6, p), (ox + 6, p)], wobble=.2)
                page.write(ox - 12, p, s, 20, "blue", "right", owner=name)
    for a in el.get("areas", []):
        page.hatch([at(pt(p)) for p in a["points"]], a.get("fill", "hatch"))
        if a.get("label"):
            q = at(pt(a["label_at"])) if "label_at" in a else tuple(sum(at(pt(p))[i] for p in a["points"]) / len(a["points"]) for i in (0, 1))
            page.write(q[0], q[1], a["label"], 21, "blue", owner=name, backing=True)
    for c in el.get("curves", []):
        if "wave" in c:
            amp, cyc = num(c.get("amp", 1), "amp"), num(c.get("cycles", 2), "cycles")
            start, period = num(c.get("start", 0), "start"), num(c.get("period", (x1 - max(0, x0)) / cyc), "period")
            pts = [at((start + t * period, num(c.get("offset", 0), "offset") + v * amp)) for t, v in wave(c["wave"], cyc)]
            page.pen(pts, c.get("color", "blue"), PEN * 1.25, c.get("dashed", False), wobble=.25)
        else:
            raw = [at(pt(p)) for p in c.get("points", [])]
            if len(raw) < 2:
                raise SpecError("a graph curve needs \"points\" or \"wave\"")
            pts = curve_through(raw) if c.get("smooth", True) and len(raw) > 2 else raw
            page.pen(pts, c.get("color", "blue"), PEN * 1.25, c.get("dashed", False), wobble=.5)
        page.effort += 6
        page.lines.append((pts, name + " curve", set(), "curve"))
        if c.get("label"):
            q = at(pt(c["label_at"])) if "label_at" in c else (pts[-1][0] + 10, pts[-1][1])
            page.write(q[0], q[1], c["label"], 23, "blue", "center" if "label_at" in c else "left", owner=name + " curve" if "label_at" not in c else None)
    for p in el.get("points", []):
        q = at(pt(p["at"]))
        page.dot(q, 5)
        guide = p.get("guide")
        if guide in (True, "x", "both"):
            page.pen([q, (q[0], oy)], "pencil", PEN * .8, True, wobble=.3)
        if guide in (True, "y", "both"):
            page.pen([q, (ox, q[1])], "pencil", PEN * .8, True, wobble=.3)
        if p.get("text"):
            dx, dy = {"ne": (12, -14), "nw": (-12, -14), "se": (12, 16), "sw": (-12, 16), "n": (0, -20), "s": (0, 22), "e": (14, 0), "w": (-14, 0)}[p.get("pos", "ne")]
            page.write(q[0] + dx, q[1] + dy, p["text"], 22, "blue", "left" if dx > 0 else "right" if dx < 0 else "center", owner=None)
    out = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    if el.get("id"):
        page.shapes[el["id"]] = {"outline": out, "box": bounds(out)}


def do_tree(page, el):
    x, y, w = num(el.get("x", 0), "tree x"), num(el.get("y", 0), "tree y"), num(el.get("w", PORTRAIT_W), "tree w")
    size, across = num(el.get("size", 23), "size"), el.get("direction", "down") == "right"
    gap = num(el.get("level_gap", 60), "level_gap")

    def norm(n):
        n = {"text": n} if isinstance(n, str) else dict(n)
        n["children"] = [norm(c) for c in n.get("children", [])]
        n["leaves"] = sum(c["leaves"] for c in n["children"]) or 1
        return n
    root = norm(el.get("root") or {})
    if "text" not in root:
        raise SpecError("a tree needs a \"root\" with \"text\" and \"children\"")

    def levels(n):
        return 1 + max([levels(c) for c in n["children"]] or [0])
    boxed = el.get("boxed", True)
    if across:
        depth = levels(root)
        col = (w - gap * (depth - 1)) / depth

        def tall(n):
            n["h"] = size * (1.28 * len(wrap(n["text"], size, col - 12)) + .6)
            n["span"] = max(n["h"] + 16, sum(tall(c) for c in n["children"]))
            return n["span"]
        tall(root)

        def place(n, level, top):
            nx, cy = x + level * (col + gap), top + n["span"] / 2.0
            n["box"] = (nx, cy - n["h"] / 2.0, nx + col, cy + n["h"] / 2.0)
            t = top + (n["span"] - sum(c["span"] for c in n["children"])) / 2.0
            for c in n["children"]:
                place(c, level + 1, t)
                t += c["span"]
        place(root, 0, y)
    else:
        unit = w / float(root["leaves"])
        rows = {}

        def measure(n, level):
            room = min(unit * n["leaves"] - 14, 330)
            lines = wrap(n["text"], size, room - 18)
            wide = max(hf.width(t, size) for t in lines)
            if wide > room - 8:
                page.errors.append("tree box \"%s\" is too narrow; use \"direction\": \"right\", a smaller size or fewer branches" % n["text"])
            n["w"], n["h"] = wide + 24, size * (1.28 * len(lines) + .6)
            rows[level] = max(rows.get(level, 0), n["h"])
            for c in n["children"]:
                measure(c, level + 1)
        measure(root, 0)

        def place(n, level, left):
            cx, top = left + unit * n["leaves"] / 2.0, y + sum(rows[i] + gap for i in range(level))
            n["box"] = (cx - n["w"] / 2.0, top, cx + n["w"] / 2.0, top + n["h"])
            for c in n["children"]:
                place(c, level + 1, left)
                left += unit * c["leaves"]
        place(root, 0, x)

    def draw(n):
        a = n["box"]
        nid = n.get("id") or n["text"].replace("\n", " ")
        if boxed:
            out, st = shape_geometry("box", a[0], a[1], a[2] - a[0], a[3] - a[1])
            for s in st:
                page.pen(s, overshoot=1.5)
        out = [(a[0], a[1]), (a[2], a[1]), (a[2], a[3]), (a[0], a[3])]
        page.write((a[0] + a[2]) / 2.0, (a[1] + a[3]) / 2.0, n["text"], size, max_w=a[2] - a[0] - 12, owner=nid)
        page.regions.append((a, nid, out))
        page.shapes[nid] = {"outline": out, "box": a}
        page.effort += 5
        if n["children"]:
            kids = [c["box"] for c in n["children"]]
            if across:
                sx, sy = a[2], (a[1] + a[3]) / 2.0
                m = sx + gap / 2.0
                mids = [(k[1] + k[3]) / 2.0 for k in kids]
                page.pen([(sx, sy), (m, sy)], wobble=.4)
                if len(kids) > 1:
                    page.pen([(m, min(mids + [sy])), (m, max(mids + [sy]))], wobble=.6)
                for k, c in zip(kids, mids):
                    page.pen([(m, c), (k[0], c)], wobble=.4)
                    arrowhead(page, (k[0], c), (1, 0), "black", 12)
            else:
                sx, sy = (a[0] + a[2]) / 2.0, a[3]
                m = kids[0][1] - gap / 2.0
                mids = [(k[0] + k[2]) / 2.0 for k in kids]
                page.pen([(sx, sy), (sx, m)], wobble=.4)
                if len(kids) > 1:
                    page.pen([(min(mids + [sx]), m), (max(mids + [sx]), m)], wobble=.6)
                for k, c in zip(kids, mids):
                    page.pen([(c, m), (c, k[1])], wobble=.4)
                    arrowhead(page, (c, k[1]), (0, 1), "black", 12)
        for c in n["children"]:
            draw(c)
    draw(root)


def do_dot(page, el):
    p = pt(el.get("at"), "dot at")
    page.dot(p, num(el.get("r", 5), "r"), el.get("color", "black"))
    if el.get("id"):
        out = arc(p[0], p[1], 5, 5, 0, 330, 11)
        page.shapes[el["id"]] = {"outline": out, "box": bounds(out)}


def do_arc(page, el):
    x, y = pt(el.get("at"), "arc at")
    r = num(el.get("r"), "arc r")
    a0, a1 = num(el.get("start", 0), "start"), num(el.get("end", 360), "end")
    pts = arc(x, y, r, num(el.get("ry", r), "ry"), -a0, -a1)  # degrees anticlockwise from the right, as in maths
    page.pen(pts, el.get("color", "black"), dashed=el.get("dashed", False), wobble=.4)
    if el.get("heads") in ("end", "both"):
        arrowhead(page, pts[-1], along(pts, .97)[1], "black", 13)
    page.effort += 2
    if el.get("text"):
        m = math.radians(-(a0 + a1) / 2.0)
        page.write(x + (r + 20) * math.cos(m), y + (r + 20) * math.sin(m), el["text"], num(el.get("size", 23), "size"))


ELEMENTS = {"text": do_text, "arrow": do_arrow, "line": lambda p, e: do_arrow(p, e, True), "curve": do_curve, "polyline": do_curve, "tube": do_tube,
            "label": do_label, "labels": do_labels, "brace": do_brace, "component": do_component, "ground": do_ground,
            "table": do_table, "graph": do_graph, "tree": do_tree, "dot": do_dot, "arc": do_arc}
for _s in SHAPES:
    ELEMENTS[_s] = do_shape


# ------------------------------------------------------------------- pages

def ops_bounds(ops):
    pts = [p for op in ops if op[0] in ("stroke", "fill") for p in op[1]]
    return bounds(pts) if pts else (0, 0, 0, 0)


def place_ops(ops, dx, dy, k=1.0):
    """Canvas units to points on the page."""
    out = []
    for op in ops:
        if op[0] == "stroke":
            out.append(("stroke", [((x * k + dx) * UNIT, (y * k + dy) * UNIT) for x, y in op[1]], round(max(.45, op[2] * UNIT * (k ** .6)), 2), op[3]))
        elif op[0] == "fill":
            out.append(("fill", [((x * k + dx) * UNIT, (y * k + dy) * UNIT) for x, y in op[1]], op[2]))
        elif op[0] == "text":
            out.append(("text", (op[1] * k + dx) * UNIT, (op[2] * k + dy) * UNIT, op[3] * k * UNIT, op[4], op[5] * k * UNIT))
        elif op[0] == "link":
            out.append(("link",) + tuple((v * k + (dx if i % 2 == 0 else dy)) * UNIT for i, v in enumerate(op[1:5])) + (op[5],))
    return out


def paper(style, w_pt, h_pt):
    if style in (None, "plain"):
        return []
    if style not in ("ruled", "grid"):
        raise SpecError("paper must be plain, ruled or grid")
    ops, faint = [], (196, 212, 232)
    gap = 21.0 if style == "ruled" else 14.2
    y = 62.0 if style == "ruled" else gap
    while y < h_pt - 14:
        ops.append(("stroke", [(0, y), (w_pt, y)], .5, faint))
        y += gap
    if style == "grid":
        x = gap
        while x < w_pt:
            ops.append(("stroke", [(x, 0), (x, h_pt)], .5, faint))
            x += gap
    else:
        ops.append(("stroke", [(28, 0), (28, h_pt)], .6, (238, 160, 160)))
    return ops


def simplify(text):
    text = "".join(hf._SUB.get(c, hf._SUP.get(c, c)) for c in hf.plain(str(text)))
    return " ".join(re.findall(r"[a-z0-9\u00c0-\uffff]+", text.lower()))


def diagram_page(spec, page_spec, seed):
    landscape = page_spec.get("orientation") == "landscape"
    W = LANDSCAPE_W if landscape else PORTRAIT_W
    size_pt = (A4[1], A4[0]) if landscape else A4
    title = page_spec.get("title", "")
    H = int(size_pt[1] / UNIT - 2 * MARGIN) - (66 if title else 0) - 62
    page = Page(seed, num(spec.get("wobble", 1), "wobble"))
    for i, el in enumerate(page_spec.get("elements", [])):
        if not isinstance(el, dict) or el.get("type") not in ELEMENTS:
            raise SpecError("element %d has unknown type %r. Types: %s" % (i + 1, el.get("type") if isinstance(el, dict) else el, ", ".join(sorted(ELEMENTS))))
        page.step = int(el.get("step", 0))
        try:
            ELEMENTS[el["type"]](page, el)
        except SpecError as e:
            raise SpecError("element %d (%s %s): %s" % (i + 1, el["type"], el.get("id") or el.get("text") or "", e))
        except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as e:
            raise SpecError("element %d (%s %s) is incomplete or malformed: %s %s" % (i + 1, el["type"], el.get("id") or "", type(e).__name__, e))
    for args in page.pending:
        place_label(page, *args, W=W, H=H)
    page.report(W, H)
    body = list(page.ops)
    if not body:
        raise SpecError("page \"%s\" has no elements" % title)
    said = " " + " ".join(simplify(t) for _, t, _ in page.texts) + " "
    for term in page_spec.get("must_have", []):
        if " " + simplify(term) + " " not in said:
            page.errors.append("missing from the diagram: \"%s\" (listed in must_have)" % term)
    if not page_spec.get("must_have"):
        page.warnings.append("no \"must_have\" list, so nothing checked that every label from the research is there")
    b = ops_bounds(body)
    extra = Page(seed + 1, page.neat)
    top = MARGIN + (66 if title else 0)
    head = []
    if title:
        extra.write(W / 2.0, 16, title, 37, "black", "center", "middle", width=PEN * .95, underline=True, check=False)
        if hf.width(title, 37) > W:
            page.errors.append("the title is too long for the page width")
        head, extra.ops = extra.ops, []
    if page_spec.get("caption"):
        extra.write(W / 2.0, min(b[3] + 44, H + 40), page_spec["caption"], 25, "black", check=False, underline=False)
        if hf.width(page_spec["caption"], 25) > W:
            page.errors.append("the caption is too long for one line")
    # Centre a drawing that sits to one side.
    shift = 0.0 if page_spec.get("keep_position") else (W - (b[0] + b[2])) / 2.0
    placed = paper(spec.get("paper"), *size_pt) + place_ops(head, MARGIN, MARGIN) + place_ops(body, MARGIN + shift, top) + place_ops(extra.ops, MARGIN, top)
    return (size_pt[0], size_pt[1], placed), page, body


class Notes:
    """Flows headings, lists and tables over as many pages as they need."""

    def __init__(self, spec, seed):
        self.spec, self.seed, self.pages, self.page, self.problems = spec, seed, [], None, []
        self.W, self.H = PORTRAIT_W, A4[1] / UNIT - 2 * MARGIN
        self.new()

    def new(self):
        self.flush()
        self.seed += 1
        self.page, self.y = Page(self.seed, num(self.spec.get("wobble", 1), "wobble")), 0.0

    def flush(self):
        if self.page and self.page.ops:
            self.problems += self.page.errors
            self.pages.append((A4[0], A4[1], paper(self.spec.get("paper"), *A4) + place_ops(self.page.ops, MARGIN, MARGIN)))
        self.page = None

    def need(self, h):
        if self.y + h > self.H and self.y > 0:
            self.new()

    def para(self, text, x=0.0, size=23, color="blue", gap=9.0, lead=None, url=None):
        lines = wrap(text, size, self.W - x, cut=True)
        h = size * 1.32 * len(lines)
        self.need(h)
        if lead:
            lead()
        box = self.page.write(x, self.y, "\n".join(lines), size, color, "left", "top", check=False, line_gap=1.32)
        if url:
            self.page.ops.append(["link", box[0], box[1], box[2], box[3], url])
        self.y += h + gap

    def heading(self, text, keep=70):
        self.need(52 + keep)
        self.y += 14 if self.y else 0
        self.page.write(0, self.y, text, 29, "black", "left", "top", width=PEN * .95, underline=True, check=False)
        self.y += 50

    def section(self, sec, diagrams):
        keep = 70
        if "stages" in sec:
            keep = 330
        if "table" in sec:
            t = dict(sec["table"], x=0, w=self.W, type="table")
            t.setdefault("align", "left")
            table_h = do_table(Page(1), dict(t, y=0))
            if not any(sec.get(k) for k in ("text", "numbered", "bullets", "terms")):
                keep = table_h + 10  # a heading stays with its table
        if sec.get("heading"):
            self.heading(sec["heading"], keep)
        if sec.get("text"):
            for p in str(sec["text"]).split("\n"):
                self.para(p, gap=10)
        for n, item in enumerate(sec.get("numbered", []), 1):
            self.para(item, 46, lead=lambda n=n: self.page.write(34, self.y, "%d." % n, 23, "black", "right", "top", check=False))
        for item in sec.get("bullets", []):
            self.para(item, 30, lead=lambda: self.page.dot((13, self.y + 10), 4))
        for name, desc in sec.get("terms", []):
            x = hf.width(name + " \u2013 ", 23)
            lines = wrap(str(desc), 23, self.W - 20, x)
            h = 23 * 1.32 * len(lines)
            self.need(h)
            self.page.dot((5, self.y + 10), 3.5)
            self.page.write(20, self.y, name + " \u2013", 23, "black", "left", "top", width=PEN * 1.25, check=False)
            self.page.write(20 + x, self.y, lines[0], 23, "blue", "left", "top", check=False)
            if lines[1:]:
                self.page.write(20, self.y + 23 * 1.32, "\n".join(lines[1:]), 23, "blue", "left", "top", check=False, line_gap=1.32)
            self.y += h + 9
        if "table" in sec:
            self.need(table_h + 10)
            self.y = do_table(self.page, dict(t, y=self.y)) + 22
        if "stages" in sec:
            self.stages(sec, diagrams)
        for s in sec.get("sources", []):
            s = {"title": s} if isinstance(s, str) else s
            self.para(s["title"], 30, 20, gap=4 if s.get("url") else 8, lead=lambda: self.page.dot((13, self.y + 9), 3.5), url=s.get("url"))
            if s.get("url"):
                self.para(s["url"], 30, 17, "pencil", 9, url=s["url"])

    def stages(self, sec, diagrams):
        """Small copies of the diagram, one per `step`, showing the order to draw it in."""
        i = int(sec.get("page", 1)) - 1
        if not 0 <= i < len(diagrams):
            raise SpecError("stages \"page\" must be the number of a diagram page, counting only diagrams")
        ops = diagrams[i]
        steps = sorted({op[-1] for op in ops})
        names = sec["stages"]
        if len(names) != len(steps):
            raise SpecError("stages lists %d captions but the diagram's elements use %d different \"step\" values (%s)"
                            % (len(names), len(steps), ", ".join(map(str, steps))))
        b = ops_bounds(ops)
        tall_one = (b[3] - b[1]) > .8 * (b[2] - b[0])
        cols = 1 if len(names) == 1 else 3 if tall_one and len(names) != 2 and len(names) != 4 else 2
        pw, pitch = (310.0, 345.0) if cols == 3 else (470.0, 530.0)
        k = min(pw / (b[2] - b[0]), 330.0 / (b[3] - b[1]))
        for r in range(0, len(names), cols):
            so_far = ops_bounds([op for op in ops if op[-1] <= steps[min(r + cols, len(names)) - 1]])
            ph = (so_far[3] - b[1]) * k
            caps = [wrap("%d. %s" % (r + c + 1, names[r + c]), 21, pw) for c in range(cols) if r + c < len(names)]
            tall = max(len(c) for c in caps) * 21 * 1.3
            self.need(ph + tall + 26)
            for c, cap in enumerate(caps):
                x = c * pitch
                self.page.write(x, self.y, "\n".join(cap), 21, "black", "left", "top", check=False, line_gap=1.3)
                for op in ops:
                    if op[-1] > steps[r + c] or op[0] == "text":
                        continue
                    new = op[-1] == steps[r + c]
                    q = [((px - b[0]) * k + x + (pw - (b[2] - b[0]) * k) / 2.0, (py - b[1]) * k + self.y + tall) for px, py in op[1]]
                    if op[0] == "stroke":
                        self.page.ops.append(["stroke", q, max(.9, op[2] * k ** .8), op[3] if new else (176, 176, 184), 0])
                    else:
                        self.page.ops.append(["fill", q, op[2] if new or op[2] == PAPER else (176, 176, 184), 0])
            self.y += ph + tall + 34


def build(spec):
    """Returns (pages for the renderer, report lines, error count)."""
    if not isinstance(spec, dict) or not isinstance(spec.get("pages"), list) or not spec["pages"]:
        raise SpecError("the spec needs a \"pages\" list")
    seed = int(spec.get("seed", zlib.crc32(str(spec.get("title", "")).encode("utf-8"))))
    pages, report, errors, diagrams = [], [], 0, []
    for n, p in enumerate(spec["pages"], 1):
        kind = p.get("type", "diagram")
        if kind == "diagram":
            done, page, body = diagram_page(spec, p, seed + n * 101)
            pages.append(done)
            diagrams.append(body)
            minutes = max(1, int(round(page.effort * 2 / 60.0)))
            report.append("Page %d, diagram \"%s\": %d labels, roughly %d min to redraw" % (len(pages), p.get("title", ""), len(page.texts), minutes))
            limit = p.get("max_minutes")
            if limit and minutes > limit:
                page.warnings.append("takes longer to redraw than the %s min allowed; simplify it or split it" % limit)
            errs, warns = list(dict.fromkeys(page.errors)), list(dict.fromkeys(page.warnings))
        elif kind == "notes":
            notes = Notes(spec, seed + n * 101)
            if p.get("title"):
                notes.page.write(notes.W / 2.0, 16, p["title"], 37, "black", width=PEN * .95, underline=True, check=False)
                notes.y = 66.0
            for sec in p.get("sections", []):
                try:
                    notes.section(sec, diagrams)
                except (KeyError, TypeError, ValueError) as e:
                    raise SpecError("notes section \"%s\" is malformed: %s %s" % (sec.get("heading", ""), type(e).__name__, e))
            notes.flush()
            first = len(pages) + 1
            pages += notes.pages
            report.append("Page %d%s, notes" % (first, "-%d" % len(pages) if len(pages) > first else ""))
            errs, warns = list(dict.fromkeys(notes.problems)), []
        else:
            raise SpecError("page %d has unknown type %r; use diagram or notes" % (n, kind))
        report += ["  ERROR: " + e for e in errs] + ["  warning: " + w for w in warns]
        errors += len(errs)
    return pages, report, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description="Draw a hand-drawn diagram PDF from a JSON spec.")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out", help="PDF to write (default: the spec's name with .pdf)")
    ap.add_argument("--no-png", action="store_true", help="skip the PNG previews")
    ap.add_argument("--png-dir", help="where to put the previews (default: beside the PDF)")
    ap.add_argument("--png-width", type=int, default=1100)
    args = ap.parse_args(argv)
    try:
        with open(args.spec, encoding="utf-8") as f:
            spec = json.load(f)
        pages, report, errors = build(spec)
    except (OSError, ValueError) as e:
        print("Could not read the spec: %s" % e)
        return 2
    except SpecError as e:
        print("Problem in the spec: %s" % e)
        return 2
    out = args.out or os.path.splitext(args.spec)[0] + ".pdf"
    render.write_pdf(out, pages, str(spec.get("title", "Diagram")), str(spec.get("subject", "")))
    print("\n".join(report))
    print("PDF: %s (%d page%s)" % (out, len(pages), "" if len(pages) == 1 else "s"))
    if not args.no_png:
        folder = args.png_dir or os.path.dirname(os.path.abspath(out))
        os.makedirs(folder, exist_ok=True)
        stem = os.path.splitext(os.path.basename(out))[0]
        for i, page in enumerate(pages, 1):
            path = os.path.join(folder, "%s-%d.png" % (stem, i))
            render.write_png(path, page, int(args.png_width * page[0] / A4[0]))
            print("Preview: %s" % path)
    print("RESULT: %s" % ("clean" if not errors else "%d error%s to fix" % (errors, "" if errors == 1 else "s")))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
