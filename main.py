#!/usr/bin/env python3
"""Night Shift Operator: retro-futuristic mission patch.

Pure standard library. Draws a 1024x1024 PNG (supersampled 2x) of an
embroidered mission patch for an autonomous night-shift AI operator:
a cream robot head with headset and glowing visor eyes against a striped
orange sun, orbit ring, crescent moon and curved patch lettering.
Deterministic: same bytes on every run.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = 1024 * S
CX = CY = 512.0

# palette (r, g, b)
BG = (9, 13, 34)
NAVY = (16, 36, 72)
NAVY_D = (11, 24, 52)
CREAM = (246, 233, 205)
ORANGE = (255, 122, 41)
RED = (217, 58, 43)
TEAL = (46, 196, 182)
TEAL_D = (18, 110, 108)
GOLD = (255, 197, 61)
SKY = (19, 59, 92)
INK = (8, 16, 38)

buf = bytearray(W * W * 3)


def put(x, y, col):
    if 0 <= x < W and 0 <= y < W:
        i = (y * W + x) * 3
        buf[i], buf[i + 1], buf[i + 2] = col


def blend(x, y, col, a):
    if 0 <= x < W and 0 <= y < W:
        i = (y * W + x) * 3
        buf[i] = int(buf[i] * (1 - a) + col[0] * a)
        buf[i + 1] = int(buf[i + 1] * (1 - a) + col[1] * a)
        buf[i + 2] = int(buf[i + 2] * (1 - a) + col[2] * a)


def span(y, x0, x1, col, clip=None):
    """Fill horizontal span on row y (supersampled coords)."""
    if y < 0 or y >= W:
        return
    if clip is not None:
        ccx, ccy, cr = clip
        dy = y - ccy
        if abs(dy) >= cr:
            return
        half = math.sqrt(cr * cr - dy * dy)
        x0 = max(x0, ccx - half)
        x1 = min(x1, ccx + half)
    x0 = max(0, int(math.ceil(x0)))
    x1 = min(W - 1, int(math.floor(x1)))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    row = bytes(col) * (x1 - x0 + 1)
    buf[i:i + len(row)] = row


def disc(cx, cy, r, col, clip=None):
    cx, cy, r = cx * S, cy * S, r * S
    cl = None
    if clip:
        cl = (clip[0] * S, clip[1] * S, clip[2] * S)
    for y in range(int(cy - r), int(cy + r) + 1):
        dy = y - cy
        if abs(dy) >= r:
            continue
        half = math.sqrt(r * r - dy * dy)
        span(y, cx - half, cx + half, col, cl)


def ellipse(cx, cy, rx, ry, col, clip=None):
    cl = None
    if clip:
        cl = (clip[0] * S, clip[1] * S, clip[2] * S)
    for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
        dy = (yy / S - cy) / ry
        if abs(dy) >= 1:
            continue
        half = rx * math.sqrt(1 - dy * dy) * S
        span(yy, cx * S - half, cx * S + half, col, cl)


def rrect(x0, y0, x1, y1, r, col, clip=None):
    """Filled rounded rectangle (1024-space coords)."""
    cl = None
    if clip:
        cl = (clip[0] * S, clip[1] * S, clip[2] * S)
    for yy in range(int(y0 * S), int(y1 * S) + 1):
        y = yy / S
        if y < y0 + r:
            dy = (y0 + r) - y
            inset = r - math.sqrt(max(0.0, r * r - dy * dy))
        elif y > y1 - r:
            dy = y - (y1 - r)
            inset = r - math.sqrt(max(0.0, r * r - dy * dy))
        else:
            inset = 0.0
        span(yy, (x0 + inset) * S, (x1 - inset) * S, col, cl)


def polygon(pts, col, clip=None):
    cl = None
    if clip:
        cl = (clip[0] * S, clip[1] * S, clip[2] * S)
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S + 0.25 / S
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i] * S, xs[i + 1] * S, col, cl)


def line(x1, y1, x2, y2, w, col, clip=None):
    """Thick line with round caps (1024-space)."""
    r = w / 2.0
    minx = int((min(x1, x2) - r - 1) * S)
    maxx = int((max(x1, x2) + r + 1) * S)
    miny = int((min(y1, y2) - r - 1) * S)
    maxy = int((max(y1, y2) + r + 1) * S)
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy or 1.0
    for yy in range(miny, maxy + 1):
        y = yy / S
        for xx in range(minx, maxx + 1):
            x = xx / S
            if clip:
                if (x - clip[0]) ** 2 + (y - clip[1]) ** 2 > clip[2] ** 2:
                    continue
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / length2))
            px, py = x1 + t * dx, y1 + t * dy
            if (x - px) ** 2 + (y - py) ** 2 <= r * r:
                put(xx, yy, col)


def polyline(pts, w, col, clip=None, close=False):
    seq = list(pts) + ([pts[0]] if close else [])
    for i in range(len(seq) - 1):
        line(seq[i][0], seq[i][1], seq[i + 1][0], seq[i + 1][1], w, col, clip)


def arc(cx, cy, r, a0, a1, w, col, clip=None, ry=None):
    steps = max(8, int(abs(a1 - a0) / 3))
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r * math.cos(a), cy + (ry or r) * math.sin(a)))
    polyline(pts, w, col, clip)


def star(cx, cy, r, col, points=5, inner=0.45, rot=-90.0, clip=None):
    pts = []
    for i in range(points * 2):
        rad = r if i % 2 == 0 else r * inner
        a = math.radians(rot + i * 180.0 / points)
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    polygon(pts, col, clip)


def sparkle(cx, cy, r, col, clip=None):
    pts = [(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
           (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
           (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
           (cx - r * 0.22, cy - r * 0.22)]
    polygon(pts, col, clip)


# ---------------------------------------------------------------- font
# Stroke glyphs on a 4 x 6 grid (x right, y down).
GLYPHS = {
    'A': [[(0, 6), (2, 0), (4, 6)], [(0.85, 4.1), (3.15, 4.1)]],
    'C': [[(3.9, 1.4), (2.9, 0.2), (1.1, 0.2), (0, 1.4), (0, 4.6),
           (1.1, 5.8), (2.9, 5.8), (3.9, 4.6)]],
    'E': [[(3.9, 0), (0, 0), (0, 6), (3.9, 6)], [(0, 3), (3.2, 3)]],
    'G': [[(3.9, 1.5), (2.9, 0.2), (1.1, 0.2), (0, 1.4), (0, 4.6),
           (1.1, 5.8), (2.9, 5.8), (4, 4.7), (4, 3.4), (2.3, 3.4)]],
    'F': [[(3.9, 0), (0, 0), (0, 6)], [(0, 3), (3.2, 3)]],
    'H': [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    'K': [[(0, 0), (0, 6)], [(3.9, 0), (0.4, 3.2)], [(1.4, 2.4), (4, 6)]],
    'I': [[(2, 0), (2, 6)], [(0.6, 0), (3.4, 0)], [(0.6, 6), (3.4, 6)]],
    'L': [[(0, 0), (0, 6), (3.9, 6)]],
    'N': [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    'O': [[(1, 0), (3, 0), (4, 1.1), (4, 4.9), (3, 6), (1, 6),
           (0, 4.9), (0, 1.1), (1, 0)]],
    'P': [[(0, 6), (0, 0), (2.9, 0), (4, 1.1), (4, 2.6), (2.9, 3.6),
           (0, 3.6)]],
    'R': [[(0, 6), (0, 0), (2.9, 0), (4, 1.1), (4, 2.6), (2.9, 3.6),
           (0, 3.6)], [(2.1, 3.6), (4, 6)]],
    'S': [[(3.9, 1.2), (2.9, 0.1), (1.1, 0.1), (0, 1.1), (0, 2.3),
           (1, 3.1), (3, 3.5), (4, 4.3), (4, 5.1), (2.9, 6), (1.1, 6),
           (0, 4.9)]],
    'T': [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    'U': [[(0, 0), (0, 4.7), (1.1, 6), (2.9, 6), (4, 4.7), (4, 0)]],
    'W': [[(0, 0), (0.8, 6), (2, 2.4), (3.2, 6), (4, 0)]],
    'Y': [[(0, 0), (2, 2.9), (4, 0)], [(2, 2.9), (2, 6)]],
    '0': [[(1, 0), (3, 0), (4, 1.1), (4, 4.9), (3, 6), (1, 6),
           (0, 4.9), (0, 1.1), (1, 0)]],
    '3': [[(0.4, 0.9), (1.6, 0), (3, 0.2), (3.9, 1.3), (3.1, 2.8),
           (1.7, 3)], [(1.7, 3), (3.2, 3.2), (4, 4.5), (3, 6),
           (1.2, 6), (0.3, 5.1)]],
    '7': [[(0, 0), (4, 0), (1.7, 6)]],
    ' ': [],
}


def draw_glyph(ch, transform, height, w, col):
    """transform(lx, ly) -> (x, y) in 1024-space; lx,ly in glyph units."""
    if ch in '.:·•':
        ys = [2, 4] if ch == ':' else [3]
        for gy in ys:
            cx, cy = transform(2, gy)
            disc(cx, cy, w * 0.62, col)
        return
    for stroke in GLYPHS.get(ch, []):
        pts = [transform(px, py) for px, py in stroke]
        polyline(pts, w, col)


def curved_text(text, radius, height, col, top=True, tracking=1.18):
    """Lettering along the patch ring. Top reads over the top,
    bottom reads left-to-right under the bottom."""
    gw = height * 4.0 / 6.0
    step = (gw * tracking) / radius          # radians per character
    total = step * (len(text) - 1)
    w = height * 0.175
    for i, ch in enumerate(text):
        if top:
            a = -math.pi / 2 - total / 2 + i * step
            u = (math.cos(a), math.sin(a))          # outward
            t = (-math.sin(a), math.cos(a))         # reading direction
            sign = -1.0
        else:
            a = math.pi / 2 + total / 2 - i * step
            u = (math.cos(a), math.sin(a))
            t = (math.sin(a), -math.cos(a))
            sign = 1.0
        cx = CX + radius * u[0]
        cy = CY + radius * u[1]

        def transform(lx, ly, cx=cx, cy=cy, t=t, u=u, sign=sign):
            ox = (lx - 2.0) / 4.0 * gw
            oy = sign * (ly - 3.0) / 6.0 * height
            return (cx + t[0] * ox + u[0] * oy,
                    cy + t[1] * ox + u[1] * oy)

        draw_glyph(ch, transform, height, w, col)


def straight_text(text, cx, cy, height, col, tracking=1.18):
    gw = height * 4.0 / 6.0
    total = gw * tracking * (len(text) - 1)
    w = height * 0.18
    for i, ch in enumerate(text):
        gx = cx - total / 2 + i * gw * tracking

        def transform(lx, ly, gx=gx):
            return (gx + (lx - 2.0) / 4.0 * gw,
                    cy + (ly - 3.0) / 6.0 * height)

        draw_glyph(ch, transform, height, w, col)


# ---------------------------------------------------------------- scene
def draw():
    # background
    for y in range(W):
        span(y, 0, W - 1, BG)
    # faint stars + halftone corners on the card ground
    seed = 1234567

    def rnd():
        nonlocal seed
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        return seed / 0x7FFFFFFF

    for _ in range(90):
        x, y = rnd() * 1024, rnd() * 1024
        if (x - CX) ** 2 + (y - CY) ** 2 > 480 ** 2:
            disc(x, y, 1.6 + rnd() * 2.2, (70, 92, 140))
    for gx in range(24, 1024, 34):
        for gy in range(24, 1024, 34):
            d = math.hypot(gx - CX, gy - CY)
            if d > 486:
                disc(gx, gy, 3.2, (20, 34, 72))

    # patch shadow + embroidered edge
    disc(CX, CY + 16, 464, (4, 6, 18))
    disc(CX, CY, 464, CREAM)
    disc(CX, CY, 448, ORANGE)
    disc(CX, CY, 440, NAVY)
    # stitch dashes just inside the cream edge
    for i in range(72):
        a0 = i * 5.0
        arc(CX, CY, 456, a0, a0 + 2.4, 5, NAVY_D)
    # inner rings
    disc(CX, CY, 348, CREAM)
    disc(CX, CY, 340, RED)
    disc(CX, CY, 330, SKY)
    inner = (CX, CY, 330)

    # inner sky: halftone dots, stars, crescent moon
    for gx in range(210, 830, 30):
        for gy in range(205, 560, 30):
            if (gx - CX) ** 2 + (gy - CY) ** 2 < 322 ** 2:
                disc(gx, gy, 2.6, (32, 84, 120), clip=inner)
    for (x, y, r) in [(268, 300, 13), (742, 268, 15), (788, 392, 11),
                      (238, 452, 10), (700, 196, 9), (330, 222, 9)]:
        sparkle(x, y, r, CREAM, clip=inner)
    for (x, y) in [(300, 380), (760, 470), (660, 230), (392, 250),
                   (806, 300), (222, 560)]:
        disc(x, y, 4.5, GOLD, clip=inner)
    # crescent moon top-left
    disc(300, 332, 38, GOLD, clip=inner)
    disc(327, 317, 34, SKY, clip=inner)

    # striped retro sun behind the operator
    disc(CX, 486, 216, ORANGE, clip=inner)
    disc(CX, 486, 216, ORANGE, clip=inner)
    for i, yy in enumerate(range(560, 700, 34)):
        rrect(CX - 220, yy, CX + 220, yy + 9 + i * 3, 4, SKY, clip=inner)
    # horizon bands at the foot of the inner field
    for yy, col, hh in [(758, RED, 16), (782, ORANGE, 14), (804, GOLD, 12)]:
        rrect(190, yy, 834, yy + hh, 6, col, clip=inner)

    # orbit ring (behind robot)
    tilt = math.radians(-16)
    orbit_pts = []
    for i in range(121):
        a = i / 120 * 2 * math.pi
        ex, ey = 306 * math.cos(a), 104 * math.sin(a)
        orbit_pts.append((CX + ex * math.cos(tilt) - ey * math.sin(tilt),
                          512 + ex * math.sin(tilt) + ey * math.cos(tilt)))
    polyline(orbit_pts, 9, CREAM, clip=inner, close=True)
    polyline(orbit_pts, 3.5, TEAL, clip=inner, close=True)

    # shoulders / uniform
    polygon([(392, 612), (632, 612), (716, 842), (308, 842)],
            TEAL_D, clip=inner)
    ellipse(CX, 664, 172, 74, TEAL_D, clip=inner)
    polygon([(392, 612), (632, 612), (664, 700), (360, 700)],
            (22, 132, 128), clip=inner)
    # collar V + chest stripe
    polygon([(452, 606), (572, 606), (512, 686)], NAVY, clip=inner)
    polygon([(478, 606), (546, 606), (512, 652)], ORANGE, clip=inner)
    line(348, 742, 676, 742, 10, GOLD, clip=inner)
    # chest badge
    disc(596, 706, 30, GOLD, clip=inner)
    disc(596, 706, 30, GOLD, clip=inner)
    star(596, 706, 19, NAVY, clip=inner)
    # name pill
    rrect(386, 680, 552, 728, 24, CREAM, clip=inner)
    straight_text("UNIT 07", 469, 704, 27, NAVY)

    # neck
    rrect(478, 572, 546, 626, 12, (196, 178, 148), clip=inner)
    line(486, 596, 538, 596, 6, NAVY_D, clip=inner)

    # headset band (behind head top, over sun)
    arc(CX, 478, 176, 180, 360, 26, RED, clip=inner, ry=168)
    arc(CX, 478, 176, 180, 360, 8, GOLD, clip=inner, ry=168)

    # antenna
    line(CX, 356, CX, 296, 11, NAVY, clip=inner)
    disc(CX, 282, 25, ORANGE, clip=inner)
    disc(CX - 8, 274, 8, CREAM, clip=inner)
    sparkle(CX + 44, 262, 13, GOLD, clip=inner)

    # robot head
    rrect(366, 344, 658, 600, 76, NAVY, clip=inner)
    rrect(378, 356, 646, 588, 66, CREAM, clip=inner)
    # forehead lamp strip
    rrect(452, 380, 572, 404, 12, NAVY, clip=inner)
    for x in (478, 512, 546):
        disc(x, 392, 7.5, TEAL if x != 512 else GOLD, clip=inner)
    # visor
    rrect(404, 424, 620, 534, 54, NAVY_D, clip=inner)
    rrect(404, 424, 620, 534, 54, NAVY_D, clip=inner)
    # visor sheen
    polygon([(436, 534), (512, 424), (556, 424), (480, 534)],
            (26, 52, 96), clip=inner)
    # awake eyes: tall glowing capsules
    for ex in (470, 554):
        rrect(ex - 17, 452, ex + 17, 500, 17, TEAL, clip=inner)
        disc(ex - 5, 464, 5.5, CREAM, clip=inner)
    # small smile under the eyes
    arc(CX, 492, 34, 25, 155, 8, TEAL, clip=inner, ry=26)
    # cheeks
    disc(428, 552, 13, ORANGE, clip=inner)
    disc(596, 552, 13, ORANGE, clip=inner)
    # chin vent
    for x in (488, 512, 536):
        line(x, 556, x, 574, 7, NAVY, clip=inner)

    # ear cups + mic boom
    for x0 in (330, 640):
        rrect(x0, 438, x0 + 54, 548, 24, NAVY, clip=inner)
        rrect(x0 + 9, 448, x0 + 45, 538, 18, ORANGE, clip=inner)
        disc(x0 + 27, 493, 11, CREAM, clip=inner)
    polyline([(668, 536), (660, 592), (604, 606)], 11, NAVY, clip=inner)
    disc(596, 606, 15, RED, clip=inner)
    disc(591, 601, 5, CREAM, clip=inner)

    # orbit front arc over the shoulders + satellite
    front = [p for p in orbit_pts if p[1] > 596]
    if len(front) > 2:
        polyline(front, 9, CREAM, clip=inner)
        polyline(front, 3.5, TEAL, clip=inner)
    sx, sy = orbit_pts[8]
    disc(sx, sy, 15, GOLD, clip=inner)
    disc(sx - 5, sy - 5, 5, CREAM, clip=inner)
    sparkle(orbit_pts[70][0], orbit_pts[70][1], 14, CREAM, clip=inner)

    # ring lettering + side stars
    curved_text("NIGHT SHIFT OPERATOR", 393, 58, CREAM, top=True)
    curved_text("ALWAYS AWAKE • 03:00", 393, 52, GOLD, top=False)
    star(118, CY, 27, ORANGE)
    star(906, CY, 27, ORANGE)
    disc(118, CY, 8, NAVY)
    disc(906, CY, 8, NAVY)

    # screen-print grain inside the patch (deterministic)
    for _ in range(5200):
        a = rnd() * 2 * math.pi
        rr = 462 * math.sqrt(rnd())
        x = int((CX + rr * math.cos(a)) * S)
        y = int((CY + rr * math.sin(a)) * S)
        blend(x, y, CREAM if rnd() > 0.5 else INK, 0.10)


def downscale_png():
    out = bytearray()
    for y in range(1024):
        out.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            for c in range(3):
                out.append((buf[i0 + c] + buf[i0 + 3 + c] +
                            buf[i1 + c] + buf[i1 + 3 + c] + 2) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(out), 9)) +
            chunk(b"IEND", b""))


def main():
    draw()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as f:
        f.write(downscale_png())


if __name__ == "__main__":
    main()
