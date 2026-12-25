"""Write pen strokes to PDF and PNG using only the Python standard library.

A page is (width_pt, height_pt, ops) with y pointing down. Ops:
  ("stroke", points, width_pt, rgb)
  ("fill", points, rgb)
  ("text", x, baseline_y, size_pt, string, width_pt)   invisible, so the PDF can be searched and copied
  ("link", x0, y0, x1, y1, url)
"""
import struct
import zlib

_PLAIN = {
    "\u2192": "->", "\u2190": "<-", "\u2194": "<->", "\u21d2": "=>", "\u21cc": "<=>", "\u2191": "^", "\u2193": "v",
    "\u2264": "<=", "\u2265": ">=", "\u2260": "!=", "\u2248": "~", "\u2212": "-", "\u221e": "infinity",
    "\u221a": "sqrt", "\u2211": "sum", "\u03c0": "pi", "\u03bb": "lambda", "\u03b1": "alpha", "\u03b2": "beta",
    "\u03b3": "gamma", "\u03b4": "delta", "\u0394": "delta", "\u2206": "delta", "\u03b8": "theta", "\u03bc": "mu",
    "\u03c3": "sigma", "\u03c9": "omega", "\u03a9": "ohm", "\u03c1": "rho", "\u03c6": "phi", "\u03b7": "eta",
    "\u03b5": "epsilon", "\u03c4": "tau", "\u03a3": "sigma", "\u03a6": "phi", "\u20b9": "Rs", "\u2234": "therefore",
}
_DIGITS = str.maketrans("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207a\u207b\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089",
                        "0123456789+-0123456789")
# Helvetica advance widths for the characters 32-126, in 1/1000 em.
_HELV = [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278] + [556] * 10 + \
    [278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
     667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556,
     278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334,
     260, 334, 584]


def _latin(text):
    text = "".join(_PLAIN.get(c, c) for c in text.translate(_DIGITS))
    return text.encode("cp1252", "replace")


def _escape(raw):
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _content(height, ops):
    out = ["1 J 1 j"]
    color = width = None
    for op in ops:
        kind = op[0]
        if kind == "stroke":
            _, pts, w, rgb = op
            if len(pts) < 2:
                continue
            if rgb != color:
                out.append("%.3f %.3f %.3f RG" % tuple(c / 255.0 for c in rgb))
                color = rgb
            if w != width:
                out.append("%.2f w" % w)
                width = w
            out.append("%.2f %.2f m " % (pts[0][0], height - pts[0][1]) +
                       " ".join("%.2f %.2f l" % (x, height - y) for x, y in pts[1:]) + " S")
        elif kind == "fill":
            _, pts, rgb = op
            out.append("%.3f %.3f %.3f rg " % tuple(c / 255.0 for c in rgb) +
                       "%.2f %.2f m " % (pts[0][0], height - pts[0][1]) +
                       " ".join("%.2f %.2f l" % (x, height - y) for x, y in pts[1:]) + " h f")
        elif kind == "text":
            _, x, y, size, text, w = op
            raw = _latin(text)
            natural = sum(_HELV[b - 32] if 32 <= b < 127 else 556 for b in raw) * size / 1000.0
            stretch = max(20.0, min(300.0, 100.0 * w / natural)) if natural else 100.0
            out.append("BT 3 Tr /F1 %.2f Tf %.1f Tz %.2f %.2f Td (%s) Tj ET"
                       % (size, stretch, x, height - y, _escape(raw).decode("latin-1")))
    return "\n".join(out).encode("latin-1")


def write_pdf(path, pages, title="", subject=""):
    objs = [None, None, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for width, height, ops in pages:
        data = zlib.compress(_content(height, ops), 9)
        objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
        stream = len(objs)
        annots = []
        for op in ops:
            if op[0] == "link":
                _, x0, y0, x1, y1, url = op
                uri = _escape(url.encode("ascii", "ignore")).decode("ascii")
                objs.append(("<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%.2f %.2f %.2f %.2f] "
                             "/A << /S /URI /URI (%s) >> >>" % (x0, height - y1, x1, height - y0, uri)).encode())
                annots.append("%d 0 R" % len(objs))
        objs.append(("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /Font << /F1 3 0 R >> >> "
                     "/Contents %d 0 R /Annots [%s] >>" % (width, height, stream, " ".join(annots))).encode())
        kids.append("%d 0 R" % len(objs))
    objs[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[1] = ("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids), len(kids))).encode()

    def info(s):
        return b"<" + (b"\xfe\xff" + s.encode("utf-16-be")).hex().encode() + b">"
    objs.append(b"<< /Title " + info(title) + b" /Subject " + info(subject) + b" /Creator (exam-diagram) >>")
    with open(path, "wb") as f:
        f.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for i, body in enumerate(objs, 1):
            offsets.append(f.tell())
            f.write(b"%d 0 obj\n" % i + body + b"\nendobj\n")
        start = f.tell()
        f.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
        for off in offsets:
            f.write(b"%010d 00000 n \n" % off)
        f.write(b"trailer\n<< /Size %d /Root 1 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
                % (len(objs) + 1, len(objs), start))


def write_png(path, page, px_width=1000):
    width, height, ops = page
    k = px_width / float(width)
    W, H = px_width, int(round(height * k))
    buf = bytearray(b"\xff" * (W * H * 3))
    for op in ops:
        if op[0] == "stroke":
            _, pts, w, rgb = op
            r = max(0.45, w * k / 2.0)
            q = [(x * k, y * k) for x, y in pts]
            # Merge points closer than half a pixel: same picture, far less work.
            keep = [q[0]]
            for p in q[1:-1]:
                if abs(p[0] - keep[-1][0]) + abs(p[1] - keep[-1][1]) > 0.7:
                    keep.append(p)
            keep.append(q[-1])
            for a, b in zip(keep, keep[1:]):
                _segment(buf, W, H, a, b, r, rgb)
        elif op[0] == "fill":
            _polygon(buf, W, H, [(x * k, y * k) for x, y in op[1]], op[2])
    raw = b"".join(b"\x00" + bytes(buf[y * W * 3:(y + 1) * W * 3]) for y in range(H))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _segment(buf, W, H, a, b, r, rgb):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    dd = dx * dx + dy * dy
    reach = r + 0.5
    steps = max(1, int(max(abs(dx), abs(dy)) / 12))  # long lines in short boxes, to skip empty pixels
    for s in range(steps):
        t0, t1 = s / float(steps), (s + 1) / float(steps)
        xa, xb = ax + dx * t0, ax + dx * t1
        ya, yb = ay + dy * t0, ay + dy * t1
        x0, x1 = max(0, int(min(xa, xb) - reach)), min(W - 1, int(max(xa, xb) + reach) + 1)
        y0, y1 = max(0, int(min(ya, yb) - reach)), min(H - 1, int(max(ya, yb) + reach) + 1)
        for y in range(y0, y1 + 1):
            py = y + 0.5 - ay
            row = y * W
            for x in range(x0, x1 + 1):
                px = x + 0.5 - ax
                t = (px * dx + py * dy) / dd if dd else 0.0
                t = 0.0 if t < 0 else (1.0 if t > 1 else t)
                ex, ey = px - t * dx, py - t * dy
                c = reach - (ex * ex + ey * ey) ** 0.5
                if c <= 0:
                    continue
                c = 1.0 if c > 1 else c
                i = (row + x) * 3
                for n in (0, 1, 2):
                    v = int(255 - (255 - rgb[n]) * c)
                    if v < buf[i + n]:
                        buf[i + n] = v


def _polygon(buf, W, H, pts, rgb):
    ys = [p[1] for p in pts]
    for y in range(max(0, int(min(ys))), min(H - 1, int(max(ys)) + 1) + 1):
        c, xs = y + 0.5, []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            if (y0 <= c) != (y1 <= c):
                xs.append(x0 + (c - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for a, b in zip(xs[::2], xs[1::2]):
            a, b = max(0, int(a + 0.5)), min(W, int(b + 0.5))
            if b > a:
                buf[(y * W + a) * 3:(y * W + b) * 3] = bytes(rgb) * (b - a)
