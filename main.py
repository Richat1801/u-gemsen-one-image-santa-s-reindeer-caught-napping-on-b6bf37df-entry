#!/usr/bin/env python3
"""Wordless gag: Santa's reindeer caught napping, harness half on, sleigh waiting.

Procedural cartoon rendered with the Python standard library only.
Writes one 1024x1024 PNG to /output/entry.png (MAKEFUN_OUTPUT_DIR overrides
the directory for local previews). Fully deterministic: fixed seed, no clock,
no network.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for antialiasing, downsampled at the end
CW, CH = W * SS, H * SS
buf = bytearray(CW * CH * 3)


def S(v):
    return v * SS


def blend(px, py, color, alpha):
    if alpha <= 0.0 or px < 0 or py < 0 or px >= CW or py >= CH:
        return
    i = (py * CW + px) * 3
    if alpha >= 1.0:
        buf[i], buf[i + 1], buf[i + 2] = color
    else:
        ia = 1.0 - alpha
        buf[i] = int(buf[i] * ia + color[0] * alpha)
        buf[i + 1] = int(buf[i + 1] * ia + color[1] * alpha)
        buf[i + 2] = int(buf[i + 2] * ia + color[2] * alpha)


def bbox(x0, y0, x1, y1):
    return (max(0, int(math.floor(S(x0)))), max(0, int(math.floor(S(y0)))),
            min(CW - 1, int(math.ceil(S(x1)))), min(CH - 1, int(math.ceil(S(y1)))))


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2) + 2
    exty = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2) + 2
    x0, y0, x1, y1 = bbox(cx - ext, cy - exty, cx + ext, cy + exty)
    for py in range(y0, y1 + 1):
        y = (py + 0.5) / SS - cy
        for px in range(x0, x1 + 1):
            x = (px + 0.5) / SS - cx
            u = (x * cr + y * sr) / rx
            v = (-x * sr + y * cr) / ry
            if u * u + v * v <= 1.0:
                blend(px, py, color, alpha)


def ring(cx, cy, rx, ry, width, color, alpha=1.0, rot=0.0, a0=0.0, a1=6.2832):
    cr, sr = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + width + 2
    x0, y0, x1, y1 = bbox(cx - ext, cy - ext, cx + ext, cy + ext)
    for py in range(y0, y1 + 1):
        y = (py + 0.5) / SS - cy
        for px in range(x0, x1 + 1):
            x = (px + 0.5) / SS - cx
            u = x * cr + y * sr
            v = -x * sr + y * cr
            d = math.sqrt((u / rx) ** 2 + (v / ry) ** 2)
            if abs(d - 1.0) * min(rx, ry) <= width / 2:
                ang = math.atan2(v / ry, u / rx)
                if ang < 0:
                    ang += 6.2832
                lo, hi = a0, a1
                inside = (lo <= ang <= hi) if lo <= hi else (ang >= lo or ang <= hi)
                if inside:
                    blend(px, py, color, alpha)


def capsule(xa, ya, xb, yb, width, color, alpha=1.0):
    r = width / 2
    x0, y0, x1, y1 = bbox(min(xa, xb) - r - 2, min(ya, yb) - r - 2,
                          max(xa, xb) + r + 2, max(ya, yb) + r + 2)
    dx, dy = xb - xa, yb - ya
    length2 = dx * dx + dy * dy or 1.0
    for py in range(y0, y1 + 1):
        y = (py + 0.5) / SS
        for px in range(x0, x1 + 1):
            x = (px + 0.5) / SS
            t = max(0.0, min(1.0, ((x - xa) * dx + (y - ya) * dy) / length2))
            ex, ey = x - (xa + t * dx), y - (ya + t * dy)
            if ex * ex + ey * ey <= r * r:
                blend(px, py, color, alpha)


def poly(points, color, alpha=1.0):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, y0, x1, y1 = bbox(min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
    n = len(points)
    for py in range(y0, y1 + 1):
        y = (py + 0.5) / SS
        nodes = []
        for i in range(n):
            xa, ya = points[i]
            xb, yb = points[(i + 1) % n]
            if (ya <= y < yb) or (yb <= y < ya):
                nodes.append(xa + (y - ya) * (xb - xa) / (yb - ya))
        nodes.sort()
        for k in range(0, len(nodes) - 1, 2):
            lo = max(x0, int(math.ceil(S(nodes[k]) - 0.5)))
            hi = min(x1, int(math.floor(S(nodes[k + 1]) - 0.5)))
            for px in range(lo, hi + 1):
                blend(px, py, color, alpha)


def curve(points, width, color, alpha=1.0):
    """Smooth polyline through points (Catmull-Rom), drawn as capsules."""
    pts = [points[0]] + list(points) + [points[-1]]
    samples = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for step in range(14):
            t = step / 14
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            samples.append((x, y))
    samples.append(points[-1])
    for a, b in zip(samples, samples[1:]):
        capsule(a[0], a[1], b[0], b[1], width, color, alpha)


def rrect(cx, cy, w, h, r, color, alpha=1.0, rot=0.0):
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.sqrt((w / 2) ** 2 + (h / 2) ** 2) + 2
    x0, y0, x1, y1 = bbox(cx - ext, cy - ext, cx + ext, cy + ext)
    for py in range(y0, y1 + 1):
        y = (py + 0.5) / SS - cy
        for px in range(x0, x1 + 1):
            x = (px + 0.5) / SS - cx
            u = abs(x * cr + y * sr) - (w / 2 - r)
            v = abs(-x * sr + y * cr) - (h / 2 - r)
            d = math.hypot(max(u, 0.0), max(v, 0.0)) + min(max(u, v), 0.0)
            if d <= r:
                blend(px, py, color, alpha)


# ---- palette -------------------------------------------------------------
INK = (38, 30, 58)          # cartoon outline, deep violet
SKY_TOP = (16, 22, 64)
SKY_BOT = (58, 74, 138)
MOON = (252, 240, 196)
SNOW = (238, 244, 255)
SNOW_SH = (178, 198, 235)
HILL = (96, 118, 178)
PINE = (24, 74, 66)
PINE_L = (34, 104, 84)
BROWN = (166, 106, 62)
BROWN_D = (128, 76, 42)
CREAM = (244, 222, 188)
ANTLER = (214, 178, 128)
RED = (206, 42, 52)
RED_D = (158, 28, 42)
GOLD = (246, 190, 66)
GREEN = (46, 140, 84)
PINK = (244, 138, 158)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def sky():
    for py in range(CH):
        t = py / CH
        c = lerp(SKY_TOP, SKY_BOT, min(1.0, t * 1.25))
        row = bytes(c) * CW
        buf[py * CW * 3:(py + 1) * CW * 3] = row
    # deterministic stars
    seed = 20261224
    for _ in range(240):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 560
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        r = 1.2 + (seed % 20) / 12.0
        ellipse(x, y, r, r, (255, 252, 230), 0.55 + (seed % 40) / 100.0)
    # a few sparkle crosses
    for x, y, r in [(150, 120, 16), (420, 80, 13), (640, 170, 15), (90, 300, 12), (560, 300, 11)]:
        capsule(x - r, y, x + r, y, 3.4, (255, 250, 215), 0.85)
        capsule(x, y - r, x, y + r, 3.4, (255, 250, 215), 0.85)
        ellipse(x, y, 4.5, 4.5, (255, 255, 240))
    # big warm moon, top right
    for r, a in [(132, 0.05), (116, 0.07), (104, 0.09)]:
        ellipse(848, 148, r, r, (255, 238, 180), a)
    ellipse(848, 148, 96, 96, MOON)
    ellipse(812, 118, 17, 14, (238, 222, 170), 0.8)
    ellipse(884, 186, 13, 11, (238, 222, 170), 0.8)
    ellipse(866, 96, 9, 8, (238, 222, 170), 0.7)


def hills_and_pines():
    poly([(0, 640), (180, 560), (380, 618), (560, 548), (760, 612),
          (920, 556), (1024, 600), (1024, 1024), (0, 1024)], HILL)
    poly([(0, 700), (220, 648), (470, 692), (720, 640), (1024, 690),
          (1024, 1024), (0, 1024)], lerp(HILL, SNOW, 0.45))
    # distant pine silhouettes on the ridge
    for x, y, s in [(60, 648, 1.0), (128, 632, 0.75), (330, 640, 0.8),
                    (520, 618, 0.95), (700, 636, 0.7), (958, 622, 0.9)]:
        for i, (w, hh) in enumerate([(64, 78), (50, 66), (36, 54)]):
            top = y - hh * s - i * 34 * s
            poly([(x - w * s / 2, y - i * 34 * s), (x + w * s / 2, y - i * 34 * s),
                  (x, top)], PINE)
        ellipse(x, y - 128 * s, 7 * s, 5 * s, SNOW, 0.9)
    # snowy foreground ground
    poly([(0, 756), (260, 724), (560, 750), (820, 722), (1024, 748),
          (1024, 1024), (0, 1024)], SNOW)
    ellipse(512, 1010, 640, 90, SNOW_SH, 0.35)


def christmas_tree():
    x, base = 136, 806
    rrect(x, base - 6, 26, 44, 8, (104, 66, 38))
    tiers = [(196, 150, 700), (158, 138, 616), (118, 126, 540), (76, 112, 472)]
    for w, hh, yb in tiers:
        poly([(x - w / 2 - 7, yb + 8), (x + w / 2 + 7, yb + 8), (x, yb - hh - 7)], INK)
        poly([(x - w / 2, yb), (x + w / 2, yb), (x, yb - hh)], PINE_L)
        poly([(x - w / 2, yb), (x, yb), (x, yb - hh)], PINE)
        # snow on the tier lip
        curve([(x - w / 2 + 8, yb - 6), (x - w / 6, yb - 18), (x + w / 6, yb - 10),
               (x + w / 2 - 8, yb - 8)], 11, SNOW, 0.95)
    # garland swags + baubles + lights
    cols = [(255, 90, 90), GOLD, (120, 210, 255), (255, 160, 220), (150, 255, 170)]
    seed = 77
    for i in range(46):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        t = (seed % 1000) / 1000.0
        y = 430 + t * 268
        half = 16 + t * 74
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        xoff = ((seed % 1000) / 1000.0 * 2 - 1) * half
        ellipse(x + xoff, y, 8.5, 8.5, cols[i % len(cols)], 0.28)
        ellipse(x + xoff, y, 4.6, 4.6, cols[i % len(cols)])
    # star on top
    sx, sy = x, 398
    for ang in range(0, 360, 72):
        a = math.radians(ang - 90)
        capsule(sx, sy, sx + 30 * math.cos(a), sy + 30 * math.sin(a), 11, GOLD)
    ellipse(sx, sy, 13, 13, (255, 214, 92))
    ellipse(sx, sy, 44, 44, GOLD, 0.16)
    # gifts under the tree
    gift(52, 826, 58, 46, RED, GOLD, -0.06)
    gift(168, 838, 48, 38, (64, 120, 200), (255, 255, 255), 0.08)


def gift(cx, cy, w, h, body, ribbon, rot=0.0):
    rrect(cx, cy, w + 9, h + 9, 10, INK, 1.0, rot)
    rrect(cx, cy, w, h, 7, body, 1.0, rot)
    cr, sr = math.cos(rot), math.sin(rot)
    capsule(cx - (w / 2) * cr, cy - (w / 2) * sr, cx + (w / 2) * cr, cy + (w / 2) * sr,
            11, ribbon)
    capsule(cx + (h / 2) * sr, cy - (h / 2) * cr, cx - (h / 2) * sr, cy + (h / 2) * cr,
            11, ribbon)
    ellipse(cx - 11 * cr, cy - 11 * sr - h / 2 - 4, 12, 7, ribbon, 1.0, rot - 0.5)
    ellipse(cx + 11 * cr, cy + 11 * sr - h / 2 - 4, 12, 7, ribbon, 1.0, rot + 0.5)


def sleigh():
    # waiting sleigh, right side; nose of the scene points left toward hero
    # ground shadow
    ellipse(800, 838, 215, 30, SNOW_SH, 0.75)
    # gift sack bulging behind the seat
    ellipse(888, 566, 92, 94, INK)
    ellipse(888, 566, 84, 86, (64, 140, 84))
    ellipse(858, 534, 44, 50, (86, 168, 104), 0.9)
    curve([(806, 500), (850, 452), (906, 448), (946, 502)], 13, INK)
    curve([(806, 500), (850, 452), (906, 448), (946, 502)], 7, GOLD)
    gift(832, 500, 74, 58, RED, GOLD, -0.18)
    gift(918, 488, 64, 50, (150, 84, 200), (255, 255, 255), 0.14)
    gift(880, 452, 56, 44, (64, 120, 200), GOLD, -0.05)
    # candy cane poking out of the sack
    curve([(952, 540), (972, 478), (962, 438), (926, 436)], 17, (255, 255, 255))
    curve([(952, 540), (972, 478), (962, 438), (926, 436)], 17, RED, 0.0)
    for t in range(6):
        yy = 528 - t * 17
        capsule(950 + (6 if t > 3 else 12), yy, 972, yy - 9, 8, RED)
    # sleigh body: classic curved hull
    hull = [(612, 640), (640, 712), (700, 756), (800, 768), (918, 748),
            (972, 688), (980, 606), (946, 566), (884, 600), (780, 622),
            (690, 628), (632, 616)]
    poly([(x, y + 8) for x, y in hull], INK)
    poly(hull, RED)
    poly([(640, 712), (700, 756), (800, 768), (918, 748), (972, 688),
          (966, 660), (900, 712), (780, 730), (690, 714)], RED_D, 0.85)
    # gold trim along the top edge + scroll at the back
    curve([(632, 616), (720, 606), (830, 600), (920, 578), (962, 592), (976, 640)],
          13, GOLD)
    ring(962, 588, 30, 30, 13, GOLD)
    ring(962, 588, 15, 15, 10, GOLD)
    # snow dusting on the seat edge
    curve([(660, 612), (760, 600), (860, 592)], 10, SNOW, 0.9)
    # holly sprig on the hull
    for dx, dy, rot in [(-16, 0, -0.6), (16, 0, 0.6), (0, -14, 0.0)]:
        ellipse(792 + dx, 682 + dy, 24, 11, GREEN, 1.0, rot)
    for dx, dy in [(-7, 4), (7, 4), (0, -4)]:
        ellipse(792 + dx, 686 + dy, 8, 8, (232, 48, 60))
    ring(706, 690, 34, 26, 9, GOLD, 0.9)
    ring(706, 690, 17, 13, 8, GOLD, 0.9)
    ring(636, 628, 24, 24, 11, GOLD)
    # runners + struts
    for sx in (676, 792, 900):
        capsule(sx, 748, sx - 8, 812, 13, INK)
        capsule(sx, 748, sx - 8, 812, 8, GOLD)
    curve([(612, 824), (760, 836), (920, 826), (986, 788), (992, 742)], 15, INK)
    curve([(612, 824), (760, 836), (920, 826), (986, 788), (992, 742)], 9, GOLD)
    # lantern hanging at the front, still lit and waiting
    capsule(626, 622, 612, 668, 6, INK)
    ellipse(610, 700, 46, 46, (255, 196, 84), 0.22)
    rrect(610, 700, 42, 54, 12, INK)
    rrect(610, 700, 34, 46, 9, (255, 214, 110))
    ellipse(610, 704, 10, 15, (255, 160, 60))
    rrect(610, 668, 30, 12, 5, RED_D)



def hero_reindeer():
    # snow hollow he has sunk into + soft shadow
    ellipse(420, 872, 330, 62, SNOW_SH, 0.85)
    ellipse(420, 856, 300, 52, (214, 228, 250))
    # trailing reins from sleigh front to his loose harness (drawn under body)
    curve([(640, 648), (560, 700), (500, 742), (452, 726)], 9, (120, 72, 40))
    curve([(640, 676), (548, 742), (486, 778), (446, 758)], 9, (120, 72, 40))

    # ---- legs kicked up in the air (he is flat on his back/side) ----
    # far legs, darker, hooves flopped over
    capsule(548, 772, 618, 656, 44, BROWN_D)
    capsule(618, 656, 576, 576, 36, BROWN_D)
    ellipse(570, 564, 31, 20, INK, 1.0, 0.55)
    capsule(356, 788, 306, 676, 44, BROWN_D)
    capsule(306, 676, 348, 592, 36, BROWN_D)
    ellipse(354, 580, 31, 20, INK, 1.0, -0.45)

    # ---- body: big rounded belly-up sprawl ----
    ellipse(424, 776, 238, 128, INK, 1.0, -0.10)
    ellipse(424, 776, 228, 119, BROWN, 1.0, -0.10)
    # cream belly facing the sky
    ellipse(438, 752, 142, 76, CREAM, 1.0, -0.10)
    ellipse(438, 736, 104, 52, (250, 236, 208), 0.9, -0.10)
    # rump patch + tail flopped in the snow
    ellipse(620, 800, 62, 58, BROWN_D, 0.55, -0.2)
    ellipse(648, 856, 34, 24, CREAM, 1.0, 0.7)
    ellipse(648, 856, 34, 24, INK, 0.0)

    # ---- near legs flopped up, hooves dangling ----
    capsule(492, 800, 566, 692, 50, BROWN)
    capsule(566, 692, 516, 602, 40, BROWN)
    ellipse(510, 588, 34, 22, INK, 1.0, 0.5)
    ellipse(510, 588, 27, 16, (74, 52, 66), 1.0, 0.5)
    capsule(428, 812, 392, 700, 50, BROWN)
    capsule(392, 700, 430, 612, 40, BROWN)
    ellipse(436, 598, 34, 22, INK, 1.0, -0.4)
    ellipse(436, 598, 27, 16, (74, 52, 66), 1.0, -0.4)

    # ---- harness HALF ON: one strap buckled, the other hanging loose ----
    # buckled chest strap across the belly
    curve([(300, 700), (348, 780), (420, 838), (500, 842)], 30, INK)
    curve([(300, 700), (348, 780), (420, 838), (500, 842)], 21, RED)
    for bx, by in [(322, 742), (372, 806), (446, 840)]:
        ellipse(bx, by, 15, 15, INK)
        ellipse(bx, by, 12, 12, GOLD)
        ellipse(bx - 4, by - 4, 4, 4, (255, 240, 190))
    # unbuckled strap flopped open onto the snow, bells spilled
    curve([(512, 700), (592, 742), (636, 812), (612, 878), (540, 896)], 26, INK)
    curve([(512, 700), (592, 742), (636, 812), (612, 878), (540, 896)], 17, RED)
    # dangling buckle, clearly undone
    ring(534, 898, 24, 18, 9, GOLD, 1.0, 0.3)
    capsule(534, 898, 556, 886, 7, GOLD)
    for bx, by in [(580, 776), (622, 838), (584, 888), (648, 884)]:
        ellipse(bx, by, 14, 14, INK)
        ellipse(bx, by, 11, 11, GOLD)
        ellipse(bx - 4, by - 4, 3.6, 3.6, (255, 240, 190))
    # loose strap end curling by his neck
    curve([(286, 668), (226, 700), (206, 762), (248, 796)], 22, INK)
    curve([(286, 668), (226, 700), (206, 762), (248, 796)], 14, RED)
    ellipse(252, 800, 13, 13, GOLD)
    ellipse(248, 796, 4, 4, (255, 240, 190))

    curve([(648, 662), (596, 756), (552, 848), (540, 892)], 10, INK)
    curve([(648, 662), (596, 756), (552, 848), (540, 892)], 6, (146, 92, 52))
    curve([(656, 690), (626, 796), (596, 884)], 9, INK)
    curve([(656, 690), (626, 796), (596, 884)], 5, (146, 92, 52))

    # ---- head resting sideways on a snow pillow, left of body ----
    ellipse(196, 838, 118, 40, (214, 228, 250))
    ellipse(196, 826, 104, 34, SNOW)
    # antlers sprawled behind the head, kept clear of the body
    for lean, col, wd in [(-1, ANTLER, 17), (1, (196, 158, 108), 15)]:
        bx = 232 + lean * 24
        curve([(bx, 668), (bx + lean * 52, 592), (bx + lean * 96, 548)], wd, col)
        capsule(bx + lean * 28, 622, bx + lean * 8, 556, wd * 0.72, col)
        capsule(bx + lean * 58, 586, bx + lean * 92, 524, wd * 0.72, col)
        capsule(bx + lean * 80, 562, bx + lean * 132, 540, wd * 0.66, col)
    # ear flopped out
    ellipse(300, 706, 44, 22, INK, 1.0, 0.85)
    ellipse(300, 706, 36, 16, BROWN_D, 1.0, 0.85)
    ellipse(302, 708, 22, 9, PINK, 0.85, 0.85)
    # head
    ellipse(222, 742, 118, 96, INK, 1.0, 0.28)
    ellipse(222, 742, 109, 88, BROWN, 1.0, 0.28)
    # muzzle
    ellipse(140, 792, 66, 48, INK, 1.0, 0.35)
    ellipse(140, 792, 58, 41, CREAM, 1.0, 0.35)
    # dim red nose (battery saving mode) with a faint glow
    ellipse(96, 772, 40, 40, (255, 70, 70), 0.20)
    ellipse(96, 772, 27, 24, INK, 1.0, 0.3)
    ellipse(96, 772, 21, 18, (198, 44, 52), 1.0, 0.3)
    ellipse(88, 763, 7, 5, (255, 170, 160), 0.9, 0.3)
    # tongue lolling out onto the snow
    curve([(128, 826), (112, 862), (126, 890)], 30, INK)
    curve([(128, 826), (112, 862), (126, 890)], 21, PINK)
    capsule(120, 848, 124, 882, 5, (222, 104, 128))
    # drool puddle freezing beside the muzzle
    ellipse(168, 884, 44, 13, (168, 214, 248), 0.85)
    ellipse(150, 880, 16, 5, (226, 246, 255), 0.9)
    # closed eye: happy curved line + lashes, cheek blush
    curve([(192, 756), (222, 772), (254, 758)], 10, INK)
    capsule(208, 766, 202, 782, 7, INK)
    capsule(240, 768, 238, 784, 7, INK)
    ellipse(272, 792, 24, 14, PINK, 0.55, 0.2)
    # Santa hat slipped down over one eye, tip flopping onto the snow
    poly([(182, 692), (238, 612), (300, 600), (322, 668), (268, 724), (196, 728)], INK)
    poly([(190, 688), (242, 622), (294, 612), (312, 666), (264, 714), (198, 718)], RED)
    curve([(306, 640), (352, 622), (378, 652)], 42, INK)
    curve([(306, 640), (352, 622), (378, 652)], 32, RED)
    ellipse(384, 662, 28, 28, INK)
    ellipse(384, 662, 23, 23, SNOW)
    ellipse(376, 654, 9, 8, (214, 228, 250))
    curve([(196, 718), (252, 730), (312, 690)], 36, INK)
    curve([(196, 718), (252, 730), (312, 690)], 27, SNOW)
    # snow cap on the muzzle
    ellipse(150, 752, 34, 13, SNOW, 0.95, 0.3)

    # sleep bubbles drifting up from the nose (wordless Zzz)
    for bx, by, r, a in [(102, 712, 11, 0.85), (128, 662, 16, 0.8),
                         (168, 602, 23, 0.72), (224, 530, 31, 0.62),
                         (296, 448, 41, 0.52)]:
        ellipse(bx, by, r, r, (190, 224, 255), a * 0.35)
        ring(bx, by, r, r, 5, (220, 240, 255), a)
        ellipse(bx - r * 0.35, by - r * 0.35, r * 0.22, r * 0.15, (255, 255, 255), a)


def alarm_clock():
    # tipped-over alarm clock in the snow by his head: hands near midnight
    cx, cy = 398, 918
    ellipse(cx, cy + 52, 76, 16, SNOW_SH, 0.8)
    capsule(cx - 34, cy + 40, cx - 48, cy + 66, 10, INK)
    capsule(cx + 34, cy + 40, cx + 48, cy + 66, 10, INK)
    # bells
    ellipse(cx - 46, cy - 52, 30, 20, INK, 1.0, -0.6)
    ellipse(cx - 46, cy - 52, 24, 15, GOLD, 1.0, -0.6)
    ellipse(cx + 46, cy - 52, 30, 20, INK, 1.0, 0.6)
    ellipse(cx + 46, cy - 52, 24, 15, GOLD, 1.0, 0.6)
    capsule(cx - 30, cy - 38, cx - 14, cy - 58, 8, INK)
    capsule(cx + 30, cy - 38, cx + 14, cy - 58, 8, INK)
    ellipse(cx, cy - 66, 11, 11, RED)
    ellipse(cx, cy, 62, 62, INK)
    ellipse(cx, cy, 55, 55, RED)
    ellipse(cx, cy, 46, 46, (255, 250, 238))
    for k in range(12):
        a = k * math.pi / 6
        r1 = 34 if k % 3 == 0 else 38
        capsule(cx + r1 * math.sin(a), cy - r1 * math.cos(a),
                cx + 43 * math.sin(a), cy - 43 * math.cos(a),
                6 if k % 3 == 0 else 4, INK)
    # hour hand just shy of twelve, minute hand on eleven: nearly midnight
    capsule(cx, cy, cx - 4, cy - 26, 9, INK)
    capsule(cx, cy, cx - 20, cy - 34, 7, RED_D)
    ellipse(cx, cy, 7, 7, INK)
    # motion ticks: it rang, he snoozed through it
    for dx, dy, rot in [(-86, -46, -0.7), (86, -46, 0.7), (-96, 6, -1.2), (96, 6, 1.2)]:
        capsule(cx + dx, cy + dy, cx + dx * 1.22, cy + dy * 1.22 - 6, 7, GOLD)


def string_lights():
    cols = [(255, 96, 96), GOLD, (120, 210, 255), (150, 255, 170), (255, 160, 220)]
    for (xa, ya, xb, yb, sag) in [(-10, 36, 430, 16, 86), (430, 16, 760, 30, 72)]:
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((xa + (xb - xa) * t,
                        ya + (yb - ya) * t + sag * 4 * t * (1 - t)))
        curve(pts[::4], 4, (20, 26, 52), 0.9)
        for i, (x, y) in enumerate(pts):
            if i % 2 == 0 and 0 < i < 24:
                c = cols[(i // 2) % len(cols)]
                capsule(x, y, x, y + 10, 4, (20, 26, 52))
                ellipse(x, y + 20, 15, 15, c, 0.25)
                ellipse(x, y + 20, 8, 10, c)
                ellipse(x - 3, y + 16, 3, 4, (255, 255, 255), 0.85)


def snowfall():
    seed = 424242
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 1024
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        r = 2.0 + (seed % 30) / 7.0
        ellipse(x, y, r, r, (255, 255, 255), 0.35 + (seed % 45) / 100.0)


def render():
    sky()
    string_lights()
    hills_and_pines()
    christmas_tree()
    sleigh()
    hero_reindeer()
    alarm_clock()
    snowfall()
    # downsample SSxSS -> final
    out = bytearray(W * H * 3)
    n = SS * SS
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            j = (y * W + x) * 3
            out[j], out[j + 1], out[j + 2] = r // n, g // n, b // n
    return bytes(out)


def write_png(path, pixels):
    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), render())


if __name__ == "__main__":
    main()
