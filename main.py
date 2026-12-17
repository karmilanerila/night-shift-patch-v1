#!/usr/bin/env python3
"""Night Shift Operator mission patch: pure-stdlib rasterizer, 1024x1024 PNG."""
import math
import os
import struct
import zlib

SS = 2
W = 1024 * SS
H = 1024 * SS
buf = bytearray(W * H * 3)
clip = None  # (cx, cy, r) in 1024-space

NAVY = (10, 15, 36)
FIELD = (13, 23, 56)
CREAM = (246, 231, 200)
ORANGE = (242, 118, 46)
RED = (217, 58, 43)
TEAL = (31, 168, 160)
CYAN = (127, 231, 220)
YELLOW = (255, 201, 77)
BODY = (18, 59, 79)
DARK = (7, 16, 34)
STEEL = (23, 69, 92)


def span(x0, x1, y, color):
    if clip is not None:
        cx, cy, r = clip
        dy = y - cy
        if abs(dy) >= r:
            return
        half = math.sqrt(r * r - dy * dy)
        x0 = max(x0, cx - half)
        x1 = min(x1, cx + half)
    yi = int(round(y * SS))
    if yi < 0 or yi >= H:
        return
    a = max(0, int(round(x0 * SS)))
    b = min(W - 1, int(round(x1 * SS)))
    if b < a:
        return
    row = yi * W * 3
    px = bytes(color)
    buf[row + a * 3: row + (b + 1) * 3] = px * (b - a + 1)


def rect(x0, y0, x1, y1, color):
    y = y0
    while y <= y1:
        span(x0, x1, y, color)
        y += 1.0 / SS


def circle(cx, cy, r, color):
    y = cy - r
    while y <= cy + r:
        dy = y - cy
        half = math.sqrt(max(0.0, r * r - dy * dy))
        span(cx - half, cx + half, y, color)
        y += 1.0 / SS


def ring(cx, cy, r_out, r_in, color):
    circle(cx, cy, r_out, color)
    circle(cx, cy, r_in, FIELD)


def polygon(points, color):
    ys = [p[1] for p in points]
    y = min(ys)
    n = len(points)
    while y <= max(ys):
        nodes = []
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(nodes[i], nodes[i + 1], y, color)
        y += 1.0 / SS


def thick_line(p, q, width, color):
    dx, dy = q[0] - p[0], q[1] - p[1]
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    polygon([(p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny),
             (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny)], color)
    circle(p[0], p[1], width / 2, color)
    circle(q[0], q[1], width / 2, color)


def polyline(points, width, color):
    for i in range(len(points) - 1):
        thick_line(points[i], points[i + 1], width, color)


def rounded_rect(x0, y0, x1, y1, r, color):
    rect(x0 + r, y0, x1 - r, y1, color)
    rect(x0, y0 + r, x1, y1 - r, color)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, color)


def sparkle(cx, cy, r, color):
    k = r * 0.22
    polygon([(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k),
             (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)], color)


def crescent(cx, cy, r, color, bite_color, dx=0.42):
    circle(cx, cy, r, color)
    circle(cx + r * dx, cy - r * 0.18, r * 0.82, bite_color)


FONT = {
    'N': "10001 11001 10101 10011 10001 10001 10001",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'G': "01110 10001 10000 10111 10001 10001 01111",
    'H': "10001 10001 10001 11111 10001 10001 10001",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'O': "01110 10001 10001 10001 10001 10001 01110",
    'P': "11110 10001 10001 11110 10000 10000 10000",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'R': "11110 10001 10001 11110 10100 10010 10001",
    'A': "01110 10001 10001 11111 10001 10001 10001",
    '0': "01110 10001 10011 10101 11001 10001 01110",
    '3': "11110 00001 00001 01110 00001 00001 11110",
    ':': "00000 00100 00100 00000 00100 00100 00000",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def glyph_block(cx, cy, block, angle_deg, color):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    h = block * 0.46
    pts = []
    for lx, ly in ((-h, -h), (h, -h), (h, h), (-h, h)):
        pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    polygon(pts, color)


def arc_text(text, cx, cy, radius, block, color, bottom=False):
    step = (block * 6.4) / radius
    total = step * (len(text) - 1)
    for i, ch in enumerate(text):
        if bottom:
            ang = math.pi / 2 + total / 2 - i * step
            rot = math.degrees(ang) - 90
        else:
            ang = -math.pi / 2 - total / 2 + i * step
            rot = math.degrees(ang) + 90
        gx = cx + radius * math.cos(ang)
        gy = cy + radius * math.sin(ang)
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        rows = FONT[ch].split()
        for r_i, row in enumerate(rows):
            for c_i, bit in enumerate(row):
                if bit == '1':
                    lx = (c_i - 2) * block
                    ly = (r_i - 3) * block
                    glyph_block(gx + lx * ca - ly * sa,
                                gy + lx * sa + ly * ca, block, rot, color)


def straight_text(text, cx, cy, block, color):
    width = len(text) * block * 6 - block
    x = cx - width / 2
    for ch in text:
        rows = FONT[ch].split()
        for r_i, row in enumerate(rows):
            for c_i, bit in enumerate(row):
                if bit == '1':
                    bx = x + c_i * block
                    by = cy + (r_i - 3) * block
                    rect(bx, by, bx + block * 0.92, by + block * 0.92, color)
        x += block * 6


def orbit_points(cx, cy, rx, ry, tilt_deg, a0, a1, steps=90):
    t = math.radians(tilt_deg)
    pts = []
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * math.cos(t) - ey * math.sin(t),
                    cy + ex * math.sin(t) + ey * math.cos(t)))
    return pts


def draw():
    global clip
    rect(0, 0, 1024, 1024, NAVY)
    # halftone corners
    for gx in range(36, 1024, 44):
        for gy in range(36, 1024, 44):
            if math.hypot(gx - 512, gy - 512) > 478:
                circle(gx, gy, 4, (28, 44, 84))
    for sx, sy, sr in ((90, 120, 10), (940, 150, 12), (120, 900, 11),
                       (920, 880, 9), (70, 520, 8), (960, 500, 8)):
        sparkle(sx, sy, sr, TEAL)

    # patch rings + lettering band
    circle(512, 512, 456, RED)
    circle(512, 512, 446, CREAM)
    circle(512, 512, 382, ORANGE)
    circle(512, 512, 368, FIELD)
    arc_text("NIGHT SHIFT", 512, 512, 414, 7.4, NAVY)
    arc_text("OPERATOR", 512, 512, 414, 7.4, NAVY, bottom=True)
    sparkle(98, 512, 17, RED)
    sparkle(926, 512, 17, RED)

    clip = (512, 512, 368)
    # stars in the field
    for sx, sy, sr in ((250, 300, 13), (790, 270, 15), (220, 520, 10),
                       (820, 500, 11), (310, 210, 9), (720, 190, 10),
                       (180, 700, 9), (850, 690, 10)):
        sparkle(sx, sy, sr, CREAM)
    for sx, sy in ((285, 420), (760, 390), (205, 610), (835, 600),
                   (380, 185), (650, 175)):
        circle(sx, sy, 5, CYAN)

    # retro striped moon behind the helmet
    circle(512, 458, 242, CREAM)
    clip = (512, 458, 242)
    rect(270, 548, 754, 566, ORANGE)
    rect(270, 584, 754, 610, RED)
    rect(270, 630, 754, 662, ORANGE)
    clip = (512, 512, 368)

    # horizon stripes
    rect(144, 806, 880, 826, TEAL)
    rect(144, 838, 880, 862, ORANGE)
    rect(144, 872, 880, 900, RED)

    # orbit behind the operator
    polyline(orbit_points(512, 478, 336, 112, -16, 0, 2 * math.pi), 9, CREAM)

    # shoulders / torso silhouette with cream keyline
    polygon([(318, 884), (706, 884), (656, 690), (368, 690)], CREAM)
    polygon([(330, 884), (694, 884), (646, 700), (378, 700)], BODY)
    # collar + scarf knot
    polygon([(428, 700), (596, 700), (512, 792)], RED)
    polygon([(462, 700), (562, 700), (512, 762)], ORANGE)
    circle(512, 716, 17, YELLOW)

    # neck and helmet head
    rect(476, 596, 548, 712, STEEL)
    rect(476, 632, 548, 644, ORANGE)
    rect(476, 664, 548, 676, TEAL)
    rounded_rect(352, 290, 672, 622, 96, CREAM)
    rounded_rect(364, 302, 660, 610, 88, STEEL)
    rounded_rect(390, 330, 634, 584, 72, DARK)
    # visor with teal frame
    rounded_rect(396, 376, 628, 504, 58, TEAL)
    rounded_rect(406, 386, 618, 494, 50, (5, 10, 26))
    circle(462, 440, 27, CYAN)
    circle(562, 440, 27, CYAN)
    circle(462, 440, 12, DARK)
    circle(562, 440, 12, DARK)
    circle(470, 431, 6, CREAM)
    circle(570, 431, 6, CREAM)
    crescent(512, 362, 17, YELLOW, DARK)
    # mouth grille + cheek bolts
    for i in range(4):
        rect(472 + i * 22, 528, 484 + i * 22, 556, TEAL)
    circle(420, 540, 11, ORANGE)
    circle(604, 540, 11, ORANGE)

    # headset: band, ear discs, mic boom
    band = [(512 + 170 * math.cos(math.radians(a)),
             478 + 170 * math.sin(math.radians(a))) for a in range(180, 361, 6)]
    polyline(band, 20, ORANGE)
    circle(356, 478, 48, ORANGE)
    circle(668, 478, 48, ORANGE)
    circle(356, 478, 27, CREAM)
    circle(668, 478, 27, CREAM)
    circle(356, 478, 12, RED)
    circle(668, 478, 12, RED)
    polyline([(668, 500), (636, 562), (588, 574)], 13, CREAM)
    circle(582, 574, 15, RED)

    # antenna + star
    thick_line((512, 306), (512, 228), 14, NAVY)
    sparkle(512, 196, 36, YELLOW)
    circle(512, 196, 9, RED)

    # chest gauge clock at 03:00
    circle(512, 812, 54, CREAM)
    circle(512, 812, 45, NAVY)
    for a in range(0, 360, 30):
        ar = math.radians(a)
        circle(512 + 36 * math.cos(ar), 812 + 36 * math.sin(ar), 3.5, CREAM)
    thick_line((512, 812), (512, 780), 8, CYAN)
    thick_line((512, 812), (542, 812), 8, ORANGE)
    circle(512, 812, 7, YELLOW)
    crescent(408, 796, 30, YELLOW, BODY)
    sparkle(622, 792, 24, CYAN)

    # coffee mug, night-shift gear, held low right
    rounded_rect(634, 748, 724, 836, 16, CREAM)
    ring_mug = [(724 + 24 * math.cos(math.radians(a)),
                 792 + 24 * math.sin(math.radians(a))) for a in range(-80, 81, 8)]
    polyline(ring_mug, 13, CREAM)
    rect(634, 748, 724, 766, RED)
    crescent(679, 800, 19, ORANGE, CREAM)
    for mx in (662, 692):
        steam = [(mx + 10 * math.sin(t / 9.0), 736 - t) for t in range(0, 44, 6)]
        polyline(steam, 7, CYAN)
    circle(736, 812, 22, BODY)

    # orbit front arc + satellite
    polyline(orbit_points(512, 478, 336, 112, -16,
                          math.radians(18), math.radians(162)), 9, ORANGE)
    sat = orbit_points(512, 478, 336, 112, -16,
                       math.radians(-38), math.radians(-38), 1)[0]
    polygon([(sat[0] - 52, sat[1] - 13), (sat[0] - 18, sat[1] - 20),
             (sat[0] - 14, sat[1] + 8), (sat[0] - 48, sat[1] + 15)], TEAL)
    polygon([(sat[0] + 18, sat[1] - 20), (sat[0] + 52, sat[1] - 13),
             (sat[0] + 48, sat[1] + 15), (sat[0] + 14, sat[1] + 8)], TEAL)
    rounded_rect(sat[0] - 17, sat[1] - 17, sat[0] + 17, sat[1] + 17, 7, YELLOW)
    circle(sat[0], sat[1], 7, RED)

    clip = None


def write_png(path):
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            for c in range(3):
                raw.append((buf[i0 + c] + buf[i0 + 3 + c] +
                            buf[i1 + c] + buf[i1 + 3 + c]) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


if __name__ == "__main__":
    draw()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    size = write_png(out)
    print("wrote", out, size, "bytes")
