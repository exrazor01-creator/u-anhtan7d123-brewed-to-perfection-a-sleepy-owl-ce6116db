#!/usr/bin/env python3
"""Brewed to Perfection: a sleepy owl barista's first latte art.

Pure-stdlib procedural illustration. Draws at 2x supersampling with
scanline span fills, then box-downsamples to a 1024x1024 PNG written
by a hand-rolled encoder. Deterministic: no clock, no randomness
beyond a fixed-seed LCG used for feather/wood speckle.
"""
import math
import os
import struct
import sys
import zlib

S = 2                      # supersample factor
W = 1024 * S
H = 1024 * S
buf = bytearray(W * H * 3)


def C(hexstr):
    return (int(hexstr[0:2], 16), int(hexstr[2:4], 16), int(hexstr[4:6], 16))


def blend(dst, src, a):
    return (int(dst[0] + (src[0] - dst[0]) * a),
            int(dst[1] + (src[1] - dst[1]) * a),
            int(dst[2] + (src[2] - dst[2]) * a))


def span(y, x0, x1, col, a=1.0):
    """Fill one supersampled scanline span (coords already scaled)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if a >= 0.999:
        buf[i:i + n * 3] = bytes(col) * n
    else:
        ia = 1.0 - a
        r, g, b = col
        for k in range(i, i + n * 3, 3):
            buf[k] = int(buf[k] * ia + r * a)
            buf[k + 1] = int(buf[k + 1] * ia + g * a)
            buf[k + 2] = int(buf[k + 2] * ia + b * a)


def rect(x, y, w, h, col, a=1.0):
    x0, x1 = int(x * S), int((x + w) * S) - 1
    for yy in range(int(y * S), int((y + h) * S)):
        span(yy, x0, x1, col, a)


def vgrad(x, y, w, h, top, bot):
    y0, y1 = int(y * S), int((y + h) * S)
    x0, x1 = int(x * S), int((x + w) * S) - 1
    for yy in range(y0, y1):
        t = (yy - y0) / max(1, y1 - y0 - 1)
        span(yy, x0, x1, blend(top, bot, t))


def ellipse(cx, cy, rx, ry, col, a=1.0):
    y0, y1 = int((cy - ry) * S), int((cy + ry) * S)
    for yy in range(y0, y1 + 1):
        dy = (yy / S - cy) / ry
        if abs(dy) >= 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        span(yy, int((cx - dx) * S), int((cx + dx) * S), col, a)


def ring(cx, cy, rx, ry, thick, col, a=1.0, a0=0.0, a1=math.tau):
    steps = max(24, int(max(rx, ry) * 2.2))
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        ellipse(cx + rx * math.cos(t), cy + ry * math.sin(t),
                thick, thick, col, a)


def polygon(pts, col, a=1.0):
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys) * S), int(max(ys) * S)
    n = len(pts)
    for yy in range(y0, y1 + 1):
        y = yy / S
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                xs.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, int(xs[i] * S), int(xs[i + 1] * S), col, a)


def capsule(x1, y1, x2, y2, r, col, a=1.0):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * 1.6))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, col, a)


def polyline(pts, r, col, a=1.0):
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], r, col, a)


def bezier(p0, p1, p2, p3, r0, r1, col, a=1.0):
    steps = 90
    for i in range(steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        ellipse(x, y, r0 + (r1 - r0) * t, r0 + (r1 - r0) * t, col, a)


class LCG:
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF


# ---------------------------------------------------------------- palette
WALL_T, WALL_B = C("f7e3c0"), C("eebd8d")
WOOD, WOOD_D, WOOD_L = C("96683e"), C("744c28"), C("b08252")
OWL, OWL_D, OWL_L = C("845231"), C("5f3a20"), C("a06a3e")
FACE, BELLY = C("f8e7c6"), C("f3ddba")
APRON, APRON_D, APRON_L = C("3f7d74"), C("2f6059"), C("57a093")
CREAM = C("fff6e0")
INK = C("38241a")
AMBER = C("e59a2f")
BLUSH = C("f0a08a")
TEAL_MUG, TEAL_D = C("1f6f6a"), C("175550")
COFFEE, COFFEE_L = C("4a2a16"), C("6b4125")
FOAM, FOAM_SH = C("fff3d4"), C("e8cfa0")
STEEL, STEEL_D, STEEL_L = C("ccd5d9"), C("93a3ab"), C("eef3f5")
MILK = C("fffaf0")


def background():
    vgrad(0, 0, 1024, 1024, WALL_T, WALL_B)
    # soft morning glow, upper left
    for r, a in ((520, 0.10), (400, 0.10), (290, 0.12)):
        ellipse(150, 150, r, r * 0.85, C("fff0c4"), a)
    # arched window behind the owl, left
    polygon([(52, 560), (52, 250), (90, 150), (170, 96), (262, 96),
             (344, 150), (382, 250), (382, 560)], WOOD_D)
    polygon([(72, 544), (72, 256), (106, 168), (176, 118), (258, 118),
             (328, 168), (362, 256), (362, 544)], C("ffe6ae"))
    ellipse(150, 235, 62, 62, C("ffd76e"))
    ellipse(150, 235, 46, 46, C("ffe89a"))
    # distant rooftops in the window
    polygon([(72, 544), (72, 470), (150, 420), (228, 470), (228, 544)], C("e0a878"))
    polygon([(200, 544), (200, 492), (282, 446), (362, 492), (362, 544)], C("cf8f5f"))
    rect(208, 128, 14, 416, WOOD_D)          # mullions
    rect(72, 330, 290, 13, WOOD_D)
    rect(40, 548, 354, 22, WOOD)             # sill
    # hanging pendant lamps
    for lx, ly in ((560, 0), (880, 0)):
        rect(lx - 3, 0, 6, 92, INK)
        polygon([(lx - 52, 150), (lx - 20, 88), (lx + 20, 88), (lx + 52, 150)], C("b5503c"))
        ellipse(lx, 152, 52, 13, C("8f3d2d"))
        ellipse(lx, 160, 20, 16, C("ffe9a8"))
        ellipse(lx, 210, 95, 62, C("ffedb5"), 0.16)
    # chalk menu board, top right
    rect(716, 196, 268, 190, WOOD_D)
    rect(730, 210, 240, 162, C("33413c"))
    # chalk doodle: a little cup + steam + menu lines (no lettering)
    polyline([(792, 300), (800, 336), (848, 336), (856, 300)], 3.5, CREAM, 0.85)
    ring(862, 316, 14, 13, 3.5, CREAM, 0.85, -1.2, 1.2)
    bezier((812, 288), (802, 268), (824, 258), (814, 238), 3, 3, CREAM, 0.8)
    bezier((838, 288), (828, 268), (850, 258), (840, 238), 3, 3, CREAM, 0.8)
    for i, wlen in enumerate((86, 64, 76)):
        capsule(896, 248 + i * 34, 896 + wlen * 0.62, 248 + i * 34, 3.2, CREAM, 0.55)
    capsule(762, 352, 938, 352, 3, CREAM, 0.4)
    # bunting across the top
    cols = [C("c4503c"), C("e59a2f"), APRON, C("e8b4b8"), C("7d9ec4")]
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((20 + 984 * t, 26 + 58 * math.sin(math.pi * t)))
    polyline(pts, 2.6, WOOD_D, 0.8)
    for i in range(11):
        t = (i + 0.5) / 11
        x = 20 + 984 * t
        y = 26 + 58 * math.sin(math.pi * t)
        polygon([(x - 26, y), (x + 26, y), (x, y + 52)], cols[i % len(cols)], 0.92)


def counter():
    vgrad(0, 800, 1024, 224, WOOD_L, WOOD_D)
    rect(0, 788, 1024, 26, WOOD)
    rect(0, 788, 1024, 7, C("c99a63"))
    rng = LCG(4242)
    for i in range(7):                        # plank seams + grain
        y = 842 + i * 28
        rect(0, y, 1024, 3, WOOD_D, 0.55)
    for _ in range(260):
        x, y = rng.next() * 1024, 820 + rng.next() * 195
        capsule(x, y, x + 18 + rng.next() * 46, y, 1.6, WOOD_D, 0.20)


def owl_body():
    # tail feathers peeking left, feet on the counter
    for i, ang in enumerate((-0.5, -0.22, 0.05)):
        polygon([(196, 700), (118 + i * 8, 786 + i * 6), (196, 792)], OWL_D)
    ellipse(268, 806, 52, 20, C("d98a3a"))
    ellipse(552, 806, 52, 20, C("d98a3a"))
    for fx in (240, 268, 296, 524, 552, 580):
        capsule(fx, 796, fx, 820, 7, C("c4762c"))
    # big round body
    ellipse(408, 520, 252, 308, OWL)
    ellipse(408, 520, 252, 308, OWL_L, 0.0)
    ellipse(330, 430, 190, 250, OWL_L, 0.35)     # morning light side
    ellipse(560, 560, 130, 240, OWL_D, 0.30)     # shade side
    # ruffled feather speckle on the body edges
    rng = LCG(777)
    for _ in range(420):
        ang = rng.next() * math.tau
        rr = 0.82 + rng.next() * 0.16
        x = 408 + 252 * rr * math.cos(ang)
        y = 520 + 308 * rr * math.sin(ang)
        if y > 800:
            continue
        capsule(x, y, x + 6, y + 12, 2.4, OWL_D, 0.35)
    # cream belly showing above the apron bib
    ellipse(408, 612, 168, 196, BELLY)
    for row in range(4):
        for col_i in range(5):
            x = 306 + col_i * 52 + (26 if row % 2 else 0)
            y = 500 + row * 44
            if ((x - 408) / 150) ** 2 + ((y - 612) / 180) ** 2 < 0.9:
                ring(x, y, 24, 17, 2.6, C("dcbd8f"), 0.8, 0.15, math.pi - 0.15)


def apron():
    # straps over the shoulders
    capsule(300, 470, 352, 560, 17, APRON_D)
    capsule(516, 470, 464, 560, 17, APRON_D)
    # bib + skirt of the apron
    polygon([(318, 548), (498, 548), (540, 806), (276, 806)], APRON)
    polygon([(318, 548), (392, 548), (386, 806), (276, 806)], APRON_L, 0.55)
    polygon([(470, 548), (498, 548), (540, 806), (492, 806)], APRON_D, 0.6)
    rect(310, 540, 196, 20, APRON_D)                    # bib top band
    # stitched edge
    polyline([(330, 576), (486, 576), (522, 792), (294, 792), (330, 576)],
             2.4, CREAM, 0.55)
    # waist tie bow on the left
    polygon([(292, 687), (244, 662), (248, 700)], APRON_D)
    polygon([(292, 687), (250, 716), (282, 724)], APRON_D)
    ellipse(292, 687, 12, 12, APRON_L)
    # pocket with a spoon poking out
    capsule(452, 700, 478, 648, 6, STEEL_D)
    ellipse(482, 640, 13, 17, STEEL)
    polygon([(356, 700), (462, 700), (452, 782), (366, 782)], APRON_D)
    polyline([(356, 700), (462, 700)], 4, APRON_L)
    polyline([(368, 714), (450, 714), (442, 770), (376, 770)],
             2.2, CREAM, 0.5)
    # little heart pin on the bib -- neat, unlike the latte
    heart(408, 618, 26, 1.0, 1.0, 0.0, C("e0654f"))
    heart(400, 610, 9, 1.0, 1.0, 0.0, C("f08a72"))


def heart(cx, cy, size, left_scale, right_scale, tilt_deg, col, a=1.0,
          bend=0.0, squash=1.0):
    """Parametric heart; asymmetric lobe scales make it crooked on purpose."""
    pts = []
    tilt = math.radians(tilt_deg)
    for i in range(120):
        t = i / 120 * math.tau
        x = 16 * math.sin(t) ** 3
        y = (13 * math.cos(t) - 5 * math.cos(2 * t)
             - 2 * math.cos(3 * t) - math.cos(4 * t))
        sx = left_scale if x < 0 else right_scale
        px = x * sx * size / 16.0
        py = -y * size / 16.0 * squash
        px += bend * max(0.0, py) * py / max(1.0, size)   # tip flops sideways
        rx = px * math.cos(tilt) - py * math.sin(tilt)
        ry = px * math.sin(tilt) + py * math.cos(tilt)
        pts.append((cx + rx, cy + ry))
    polygon(pts, col, a)
    return pts


def crooked_heart(cx, cy, scale, col, a=1.0):
    """Hand-plotted lopsided heart outline (Catmull-Rom spline).

    The left lobe is enormous, the right lobe is an apologetic nub,
    and the tip flops far to the right -- the whole joke, readable
    at a glance even squashed onto a coffee surface.
    """
    ctrl = [(4, -16), (-34, -70), (-102, -74), (-134, -26), (-104, 34),
            (-44, 66), (30, 90), (70, 44), (94, 0), (68, -38),
            (38, -58)]
    pts = []
    n = len(ctrl)
    for i in range(n):
        p0, p1 = ctrl[i - 1], ctrl[i]
        p2, p3 = ctrl[(i + 1) % n], ctrl[(i + 2) % n]
        for j in range(14):
            t = j / 14
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            # slight lean: the whole heart slumps to the left
            pts.append((cx + (x - 0.10 * y) * scale, cy + y * scale))
    polygon(pts, col, a)


def owl_head():
    # ear tufts, ruffled: layered zigzag spikes
    polygon([(238, 300), (196, 168), (262, 232), (252, 150), (322, 240),
             (330, 300)], OWL_D)
    polygon([(578, 300), (620, 168), (554, 232), (564, 150), (494, 240),
             (486, 300)], OWL_D)
    polygon([(252, 286), (228, 196), (282, 246), (286, 186), (330, 262)],
             OWL)
    polygon([(564, 286), (588, 196), (534, 246), (530, 186), (486, 262)],
             OWL)
    # one stray feather sticking up, still half asleep
    bezier((408, 196), (400, 140), (438, 118), (462, 132), 7, 3, OWL_D)
    bezier((408, 196), (392, 146), (404, 112), (432, 104), 6, 3, OWL)
    # head disc
    ellipse(408, 356, 212, 196, OWL)
    ellipse(330, 300, 150, 140, OWL_L, 0.35)
    # heart-shaped cream face
    ellipse(326, 368, 104, 112, FACE)
    ellipse(490, 368, 104, 112, FACE)
    polygon([(252, 410), (564, 410), (408, 548)], FACE)
    ellipse(408, 430, 120, 92, FACE)
    # feather scallops framing the face
    for i in range(15):
        t = math.pi * (0.06 + 0.88 * i / 14)
        x = 408 + 196 * math.cos(t + math.pi)
        y = 356 - 182 * math.sin(t)
        ring(x, y + 8, 21, 15, 3.0, OWL_D, 0.45, 0.2, math.pi - 0.2)
    # droopy sleepy brows
    polyline([(258, 300), (322, 282), (382, 298)], 9, OWL_D, 0.85)
    polyline([(434, 298), (494, 282), (558, 300)], 9, OWL_D, 0.85)
    # LEFT eye: half-shut, lid heavy with lashes
    ellipse(322, 372, 62, 66, CREAM)
    ellipse(322, 382, 40, 44, AMBER)
    ellipse(322, 388, 21, 25, INK)
    ellipse(310, 372, 9, 11, CREAM)
    polygon([(256, 366), (262, 312), (322, 292), (382, 312), (388, 366),
             (352, 388), (322, 394), (292, 388)], OWL)     # heavy lid
    polyline([(262, 362), (294, 386), (322, 392), (350, 386), (382, 362)],
             7, OWL_D)
    for ax in (292, 322, 352):
        ring(ax, 330, 20, 14, 3.0, OWL_D, 0.55, 0.2, math.pi - 0.2)
        ring(ax, 356, 20, 14, 3.0, OWL_D, 0.45, 0.2, math.pi - 0.2)
    for lx, ly, dx in ((284, 382, -12), (322, 392, 0), (360, 382, 12)):
        capsule(lx, ly, lx + dx, ly + 20, 4.5, INK)
    # RIGHT eye: open, glancing down at the mug, quietly proud
    ellipse(494, 372, 62, 66, CREAM)
    ellipse(506, 388, 40, 44, AMBER)
    ellipse(512, 396, 21, 25, INK)
    ellipse(500, 380, 10, 12, CREAM)
    ellipse(524, 408, 5, 6, CREAM, 0.9)
    polygon([(432, 340), (440, 300), (494, 284), (548, 300), (556, 340),
             (520, 322), (494, 318), (468, 322)], OWL)     # light lid
    polyline([(436, 338), (468, 320), (494, 317), (522, 320), (552, 338)],
             6, OWL_D)
    # blush + tiny proud beak, slightly open
    ellipse(262, 452, 34, 20, BLUSH, 0.75)
    ellipse(554, 452, 34, 20, BLUSH, 0.75)
    polygon([(376, 436), (440, 436), (408, 478)], C("e08a35"))
    polygon([(388, 462), (428, 462), (408, 492)], C("b96a24"))
    ellipse(408, 440, 30, 9, C("f0a04e"))
    # sleepy Zzz drifting up-left
    for zx, zy, zs, za in ((196, 210, 30, 0.95), (146, 150, 40, 0.8),
                           (88, 78, 52, 0.62)):
        polyline([(zx - zs * 0.5, zy - zs * 0.5), (zx + zs * 0.5, zy - zs * 0.5),
                  (zx - zs * 0.5, zy + zs * 0.5), (zx + zs * 0.5, zy + zs * 0.5)],
                 zs * 0.13, C("7d9ec4"), za)


def wings_and_pitcher():
    # left wing drooping, clutching a striped bar towel
    polygon([(216, 520), (140, 640), (150, 760), (226, 742), (252, 600)], OWL)
    polygon([(216, 520), (170, 620), (176, 736), (226, 742), (252, 600)],
             OWL_L, 0.5)
    for i in range(4):
        capsule(168 + i * 4, 600 + i * 34, 232, 588 + i * 34, 3.4, OWL_D, 0.5)
    polygon([(150, 726), (238, 714), (252, 842), (168, 856)], CREAM)
    for i, col in enumerate((C("c4503c"), APRON, C("c4503c"))):
        polygon([(158 + i * 6, 756 + i * 30), (242 + i * 3, 744 + i * 30),
                 (246 + i * 3, 762 + i * 30), (162 + i * 6, 774 + i * 30)], col)
    ellipse(196, 728, 42, 26, OWL)                    # wing tip over towel
    # right wing reaching out to the pitcher handle
    polygon([(566, 520), (652, 452), (700, 478), (640, 580), (580, 612)], OWL)
    polygon([(566, 520), (640, 466), (668, 486), (606, 584), (580, 612)],
             OWL_L, 0.45)
    for i in range(3):
        capsule(592 + i * 26, 566 - i * 22, 640 + i * 22, 540 - i * 22,
                3.4, OWL_D, 0.5)
    # --- steel milk pitcher, tipped hard toward the mug ---
    ring(632, 498, 38, 60, 13, STEEL_D, 1.0, 1.3, 4.6)     # handle
    ring(632, 498, 38, 60, 7, STEEL, 1.0, 1.3, 4.6)
    polygon([(636, 414), (762, 448), (736, 590), (612, 556)], STEEL)
    polygon([(636, 414), (690, 428), (674, 574), (612, 556)], STEEL_L, 0.8)
    polygon([(726, 440), (762, 448), (736, 590), (704, 580)], STEEL_D, 0.75)
    polygon([(762, 448), (818, 496), (804, 522), (740, 510)], STEEL)  # spout
    polygon([(762, 448), (818, 496), (776, 498), (742, 482)], STEEL_L)
    ellipse(699, 431, 66, 23, STEEL_D)                  # mouth
    ellipse(699, 429, 55, 17, MILK)                     # milk inside
    ellipse(668, 502, 13, 50, CREAM, 0.55)              # highlight
    ellipse(612, 462, 30, 36, OWL)                      # wing tip on handle
    for i in range(3):
        capsule(594 + i * 17, 488, 600 + i * 17, 454, 4.5, OWL_D, 0.6)
    # the pour: a confident white ribbon, slightly wobbling
    bezier((806, 512), (818, 584), (762, 632), (772, 700), 10, 6, MILK)
    bezier((806, 512), (810, 584), (768, 634), (772, 700), 4.5, 2.5, CREAM)
    for dx, dy, dr in ((736, 668, 7), (806, 660, 6), (822, 690, 5),
                       (724, 696, 5)):
        ellipse(dx, dy, dr, dr * 1.25, MILK, 0.95)


def mug_and_latte():
    # saucer + shadow on the counter
    ellipse(772, 962, 238, 40, C("5d3a20"), 0.35)
    ellipse(772, 950, 232, 42, CREAM)
    ellipse(772, 944, 196, 34, C("e9dcc2"))
    # handle, right side
    ring(952, 812, 58, 86, 26, TEAL_D, 1.0, -1.25, 1.25)
    ring(952, 812, 58, 86, 17, TEAL_MUG, 1.0, -1.25, 1.25)
    # mug body, big in the foreground
    polygon([(578, 692), (966, 692), (938, 928), (606, 928)], TEAL_MUG)
    ellipse(772, 928, 166, 30, TEAL_MUG)
    polygon([(578, 692), (668, 692), (650, 928), (606, 928)], APRON_L, 0.5)
    polygon([(880, 692), (966, 692), (938, 928), (884, 928)], TEAL_D, 0.65)
    ellipse(646, 800, 17, 92, CREAM, 0.28)              # glaze highlight
    # a neat little printed heart on the mug -- the goal, not the result
    heart(772, 826, 34, 1.0, 1.0, 0.0, CREAM, 0.9)
    # rim + coffee surface, deep enough for the heart to read at a glance
    ellipse(772, 694, 198, 74, TEAL_D)
    ellipse(772, 692, 186, 67, C("2b7a72"))
    ellipse(772, 692, 174, 61, COFFEE)
    ellipse(700, 674, 110, 36, COFFEE_L, 0.55)
    # foam ripple where the milk lands, on the apologetic little lobe
    ring(812, 700, 30, 13, 4, FOAM, 0.8)
    ring(812, 700, 48, 20, 3, FOAM, 0.45)
    # === THE PAYOFF: hilariously crooked heart ===
    # one enormous lobe, one apologetic nub, slumped toward the left rim,
    # tip flopped sideways. Tan underlay first so the foam pops off coffee.
    crooked_heart(740, 714, 1.0, FOAM_SH, 0.95)
    crooked_heart(736, 708, 0.96, FOAM, 1.0)
    ellipse(668, 648, 32, 15, CREAM, 0.9)               # foam highlight
    ellipse(700, 636, 17, 9, CREAM, 0.7)
    # foam escaping over the left rim and dribbling down the mug
    ellipse(592, 700, 26, 16, FOAM)
    bezier((590, 706), (584, 756), (600, 792), (594, 838), 13, 8, FOAM)
    ellipse(594, 846, 10, 13, FOAM)
    # stray foam blobs that missed the heart entirely
    for bx, by, br in ((892, 674, 13), (918, 700, 9), (862, 728, 8),
                       (652, 738, 9)):
        ellipse(bx, by, br, br * 0.45, FOAM, 0.9)
    # steam curls, kept clear of the heart and the pour
    for sx, ph in ((936, 1.4),):
        pts = [(sx + 20 * math.sin(ph + i * 0.55), 636 - i * 17)
               for i in range(9)]
        polyline(pts, 6.5, CREAM, 0.5)
        polyline(pts, 3.0, CREAM, 0.55)


def props():
    # croissant on a plate, bottom left
    ellipse(150, 946, 128, 30, C("5d3a20"), 0.3)
    ellipse(150, 936, 126, 32, CREAM)
    ellipse(150, 932, 98, 24, C("e9dcc2"))
    for cx, cy, rx, ry in ((92, 918, 34, 24), (132, 904, 40, 30),
                           (176, 904, 40, 30), (214, 918, 32, 23)):
        ellipse(cx, cy, rx, ry, C("d99a4e"))
        ellipse(cx - 6, cy - 8, rx * 0.55, ry * 0.5, C("eebd7d"), 0.8)
    for gx in (112, 154, 196):
        capsule(gx, 884, gx + 6, 926, 4, C("b5762f"), 0.7)
    # scattered coffee beans
    rng = LCG(99)
    for _ in range(16):
        x = 320 + rng.next() * 210
        y = 884 + rng.next() * 96
        ellipse(x, y, 13, 9, C("5a3520"))
        capsule(x - 8, y, x + 8, y, 2.2, C("38200f"))
    # warm vignette
    for r, a in ((800, 0.03), (920, 0.03), (1040, 0.04)):
        ring(512, 500, r, r * 0.92, 90, C("6b3d1e"), a)


def render():
    background()
    counter()
    owl_body()
    apron()
    owl_head()
    wings_and_pitcher()
    mug_and_latte()
    props()
    # box downsample 2x2
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
            o += 3
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = 1024 * 3
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    assert len(png) <= 1048576, "PNG over the 1 MiB gate"
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    n = write_png(out, render())
    print(f"wrote {out}: 1024x1024, {n} bytes")


if __name__ == "__main__":
    main()
