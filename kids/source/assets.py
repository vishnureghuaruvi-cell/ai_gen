# -*- coding: utf-8 -*-
"""Shared assets: drawing pen, backgrounds, props, text overlays, audio."""
import os, sys, math, random, hashlib, subprocess, wave, time
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from episodes import SERIES  # noqa: F401  (original series name, used by youtube.py)
import cast
from cast import NAMES, NAME_COL, XPOS, PHASE, VOICES, scene_parts  # noqa: F401  live tables of the active cast

W, H, FPS, SR = 1280, 720, 24, 24000
BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(BASE)
CACHE = os.path.join(BASE, "cache")
os.makedirs(CACHE, exist_ok=True)
FONT_B = "/usr/share/fonts/opentype/malayalam/Manjari-Bold.otf"
OL = "#2b2b3a"
CS = 1.2            # character scale
GY = 605            # ground line (feet)
NUMW = ["", "ഒന്ന്", "രണ്ട്", "മൂന്ന്", "നാല്", "അഞ്ച്", "ആറ്", "ഏഴ്", "എട്ട്", "ഒൻപത്", "പത്ത്"]


@lru_cache(None)
def font(size):
    return ImageFont.truetype(FONT_B, size, layout_engine=ImageFont.Layout.RAQM)


# ---------------------------------------------------------------- drawing pen
class P:
    """Supersampled drawing canvas; coordinates are given in output pixels."""

    def __init__(s, w, h, scale=1.0, ss=3, mode="RGBA", bg=(0, 0, 0, 0)):
        s.w, s.h, s.scale, s.k = w, h, scale, scale * ss
        s.img = Image.new(mode, (int(w * s.k), int(h * s.k)), bg)
        s.d = ImageDraw.Draw(s.img)

    def _b(s, cx, cy, rx, ry):
        k = s.k
        return [(cx - rx) * k, (cy - ry) * k, (cx + rx) * k, (cy + ry) * k]

    def e(s, cx, cy, rx, ry, fill, ol=OL, ow=3):
        s.d.ellipse(s._b(cx, cy, rx, ry), fill=fill, outline=ol, width=max(1, int(ow * s.k)) if ol else 0)

    def poly(s, pts, fill, ol=OL, ow=3):
        pp = [(x * s.k, y * s.k) for x, y in pts]
        s.d.polygon(pp, fill=fill)
        if ol:
            s.d.line(pp + [pp[0], pp[1]], fill=ol, width=int(ow * s.k), joint="curve")

    def line(s, pts, fill, w=3):
        s.d.line([(x * s.k, y * s.k) for x, y in pts], fill=fill, width=max(1, int(w * s.k)), joint="curve")

    def thick(s, pts, fill, w, ol=OL, ow=3, cap0=True):
        s.line(pts, ol, w + 2 * ow)
        ends = [pts[-1]] + ([pts[0]] if cap0 else [])
        for x, y in ends:
            s.e(x, y, w / 2 + ow, w / 2 + ow, ol, None)
        s.line(pts, fill, w)
        for x, y in ends:
            s.e(x, y, w / 2, w / 2, fill, None)

    def arc(s, cx, cy, rx, ry, a0, a1, fill=OL, w=3):
        s.d.arc(s._b(cx, cy, rx, ry), a0, a1, fill=fill, width=max(1, int(w * s.k)))

    def pie(s, cx, cy, rx, ry, a0, a1, fill, ol=OL, ow=3):
        s.d.pieslice(s._b(cx, cy, rx, ry), a0, a1, fill=fill, outline=ol, width=int(ow * s.k) if ol else 0)

    def rect(s, x0, y0, x1, y1, r, fill, ol=OL, ow=3):
        k = s.k
        s.d.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], r * k, fill=fill, outline=ol,
                              width=int(ow * k) if ol else 0)

    def text(s, x, y, t, size, fill):
        s.d.text((x * s.k, y * s.k), t, font=font(int(size * s.k)), fill=fill, anchor="mm")

    def done(s):
        return s.img.resize((int(s.w * s.scale), int(s.h * s.scale)), Image.LANCZOS)


@lru_cache(None)
def shadow(w):
    p = P(w, 24)
    p.e(w / 2, 12, w / 2 - 2, 9, (0, 0, 0, 70), None)
    return p.done()


# ---------------------------------------------------------------- props
@lru_cache(None)
def prop_img(name, tmode):
    if name == "mango":
        p = P(90, 95)
        p.e(45, 57, 30, 36, "#ffb300")
        p.e(37, 46, 8, 12, "#ffe082", None)
        p.line([(45, 22), (48, 10)], "#6d4c41", 4)
        p.poly([(48, 14), (74, 6), (64, 22)], "#43a047")
    elif name == "ball":
        p = P(90, 90)
        p.e(45, 45, 40, 40, "#ffffff")
        for a0, c in ((0, "#e53935"), (120, "#1e88e5"), (240, "#fdd835")):
            p.pie(45, 45, 40, 40, a0, a0 + 60, c, None)
        p.arc(45, 45, 40, 40, 0, 360, OL, 3)
        p.e(45, 45, 7, 7, "#ffffff", OL, 2)
    elif name in ("pot", "flowerpot"):
        p = P(120, 120)
        p.e(60, 74, 48, 42, "#c1663a")
        p.rect(40, 18, 80, 42, 6, "#c1663a")
        p.rect(33, 12, 87, 24, 5, "#a0522d")
        p.arc(60, 70, 44, 36, 20, 160, "#ffd54f", 3)
        if name == "flowerpot":
            for a in range(0, 360, 60):
                p.e(60 + 12 * math.cos(math.radians(a)), 72 + 12 * math.sin(math.radians(a)), 8, 8, "#f06292", None)
            p.e(60, 72, 7, 7, "#ffeb3b", None)
    elif name == "brokenpot":
        p = P(200, 80)
        for pts in (((20, 70), (50, 30), (75, 70)), ((80, 72), (100, 40), (130, 50), (125, 72)),
                    ((140, 70), (160, 35), (185, 70)), ((60, 40), (75, 20), (90, 42))):
            p.poly(list(pts), "#c1663a")
    elif name == "nest":
        p = P(170, 90)
        p.e(68, 38, 12, 10, "#b3e5fc")
        p.e(96, 36, 12, 10, "#b3e5fc")
        p.pie(85, 40, 75, 45, 0, 180, "#8d6e63")
        rnd = random.Random(3)
        for _ in range(16):
            x = rnd.uniform(20, 150); y = rnd.uniform(44, 76)
            p.line([(x - 18, y + rnd.uniform(-5, 5)), (x + 18, y)], "#5d4037", 2)
        p.e(40, 50, 8, 6, "#66bb6a", None)
        p.e(130, 52, 8, 6, "#66bb6a", None)
    elif name == "brokennest":
        p = P(220, 60)
        rnd = random.Random(5)
        for _ in range(18):
            x = rnd.uniform(15, 205); y = rnd.uniform(20, 55)
            a = rnd.uniform(0, math.pi)
            p.line([(x - 18 * math.cos(a), y - 6 * math.sin(a)), (x + 18 * math.cos(a), y + 6 * math.sin(a))], "#6d4c41", 3)
    elif name == "pookalam":
        p = P(380, 110)
        cols = ["#c62828", "#ff9800", "#fdd835", "#ffffff", "#8e24aa", "#ff7043", "#fdd835"]
        for i, c in enumerate(cols):
            f = 1 - i / len(cols)
            p.e(190, 55, 185 * f, 52 * f, c, "#5d4037" if i == 0 else None, 2)
        for a in range(0, 360, 30):
            p.e(190 + 120 * math.cos(math.radians(a)), 55 + 34 * math.sin(math.radians(a)), 10, 4, "#2e7d32", None)
    elif name == "sign":
        p = P(300, 200)
        p.rect(60, 100, 74, 200, 2, "#6d4c41")
        p.rect(226, 100, 240, 200, 2, "#6d4c41")
        p.rect(10, 10, 290, 130, 14, "#d7a86e", "#5d4037", 4)
        p.text(150, 50, "പുഴ നമ്മുടെ അമ്മ", 28, "#1b5e20")
        p.text(150, 94, "വൃത്തിയായി സൂക്ഷിക്കൂ!", 24, "#b71c1c")
    elif name == "cake":
        p = P(160, 170)
        p.rect(15, 105, 145, 160, 10, "#8d6e63")
        p.rect(30, 62, 130, 110, 10, "#ffcc80")
        p.rect(15, 100, 145, 112, 6, "#fff3e0", None)
        p.rect(30, 58, 130, 70, 6, "#ffffff", None)
        for x, c in ((55, "#e53935"), (80, "#1e88e5"), (105, "#43a047")):
            p.rect(x - 4, 28, x + 4, 60, 2, c)
            p.e(x, 20, 5, 9, "#ffca28", "#ff6f00", 2)
        for x in (40, 70, 100, 125):
            p.e(x, 132, 7, 7, "#ffeb3b", None)
    elif name == "pumpkin":
        p = P(170, 130)
        for dx, rx in ((-40, 45), (40, 45), (-15, 50), (15, 50)):
            p.e(85 + dx, 75, rx, 50, "#fb8c00")
        p.e(85, 75, 30, 50, "#ffa726")
        p.thick([(85, 28), (90, 10)], "#558b2f", 10)
    elif name == "trophy":
        p = P(130, 160)
        p.arc(28, 55, 20, 22, 90, 270, "#f9a825", 7)
        p.arc(102, 55, 20, 22, 270, 90, "#f9a825", 7)
        p.pie(65, 30, 45, 70, 0, 180, "#fbc02d")
        p.rect(57, 95, 73, 125, 2, "#fbc02d")
        p.rect(30, 125, 100, 150, 6, "#8d6e63")
        p.text(65, 50, "1", 34, "#e65100")
    elif name == "umbrella":
        p = P(170, 170)
        p.thick([(85, 40), (85, 150)], "#5d4037", 6)
        p.arc(97, 150, 12, 12, 0, 180, "#5d4037", 6)
        p.pie(85, 70, 78, 60, 180, 360, "#e53935")
        for x0, c in ((7, "#fdd835"), (59, "#1e88e5"), (111, "#fdd835")):
            p.pie(x0 + 26, 70, 26, 18, 0, 180, c)
        p.e(85, 8, 5, 5, "#5d4037", None)
    elif name == "kite":
        p = P(150, 210)
        p.poly([(75, 6), (135, 70), (75, 150), (15, 70)], "#ec407a")
        p.poly([(75, 6), (135, 70), (75, 70)], "#ffeb3b", OL, 2)
        p.poly([(15, 70), (75, 150), (75, 70)], "#42a5f5", OL, 2)
        p.line([(75, 150), (65, 170), (85, 185), (70, 205)], "#5d4037", 3)
        for x, y in ((66, 172), (84, 186)):
            p.poly([(x - 8, y - 6), (x + 8, y + 6), (x + 8, y - 6), (x - 8, y + 6)], "#ff7043", None)
    elif name == "lantern":
        p = P(100, 150)
        p.arc(50, 22, 20, 18, 180, 360, "#5d4037", 4)
        p.e(50, 85, 52, 52, (255, 213, 79, 70), None)
        p.rect(28, 40, 72, 128, 10, "#ffe082", "#6d4c41", 4)
        p.e(50, 84, 12, 18, "#ff9800", None)
        p.e(50, 88, 6, 9, "#fff59d", None)
        p.rect(22, 30, 78, 42, 4, "#6d4c41")
        p.rect(22, 126, 78, 138, 4, "#6d4c41")
    elif name == "flower":
        p = P(110, 150)
        p.thick([(55, 60), (55, 148)], "#43a047", 7)
        p.e(38, 112, 16, 7, "#66bb6a")
        for a in range(0, 360, 45):
            p.e(55 + 24 * math.cos(math.radians(a)), 46 + 24 * math.sin(math.radians(a)), 15, 15, "#f06292")
        p.e(55, 46, 14, 14, "#ffeb3b")
    elif name == "gift":
        p = P(130, 130)
        p.rect(12, 48, 118, 126, 6, "#8e24aa")
        p.rect(6, 34, 124, 56, 6, "#ab47bc")
        p.rect(56, 34, 74, 126, 0, "#fdd835")
        p.e(50, 24, 18, 11, "#fdd835")
        p.e(80, 24, 18, 11, "#fdd835")
        p.e(65, 30, 8, 8, "#fbc02d")
    elif name == "book":
        p = P(150, 100)
        p.poly([(10, 20), (75, 34), (75, 96), (10, 82)], "#fffde7")
        p.poly([(140, 20), (75, 34), (75, 96), (140, 82)], "#fff8e1")
        for k in range(4):
            p.line([(20, 38 + k * 11), (65, 48 + k * 11)], "#90a4ae", 2)
            p.line([(85, 48 + k * 11), (130, 38 + k * 11)], "#90a4ae", 2)
        p.line([(10, 86), (75, 100), (140, 86)], "#1e88e5", 5)
    elif name == "basket":
        p = P(160, 120)
        p.arc(80, 50, 52, 44, 180, 360, "#8d6e63", 7)
        for x, c in ((48, "#e53935"), (78, "#ffb300"), (108, "#43a047"), (64, "#fb8c00"), (94, "#c62828")):
            p.e(x, 52 if x in (64, 94) else 58, 15, 15, c)
        p.poly([(18, 60), (142, 60), (126, 116), (34, 116)], "#c19a6b")
        for k in range(1, 4):
            p.line([(22 + k * 3, 60 + k * 14), (138 - k * 3, 60 + k * 14)], "#8d6e63", 2)
    else:
        return None
    return tint(p.done(), tmode)


@lru_cache(None)
def trash_layer(tmode):
    p = P(W, 160)
    rnd = random.Random(11)
    for i in range(14):
        x = 80 + i * 85 + rnd.uniform(-20, 20)
        y = rnd.uniform(30, 120)
        if i % 3 == 0:
            p.e(x, y, 22, 14, rnd.choice(["#e0e0e0", "#90caf9", "#ef9a9a"]), "#616161", 2)
        else:
            a = rnd.uniform(-0.6, 0.6)
            dx, dy = 28 * math.cos(a), 28 * math.sin(a)
            p.thick([(x - dx, y - dy), (x + dx, y + dy)], rnd.choice(["#b3e5fc", "#c8e6c9", "#fff59d"]), 14, "#546e7a", 2)
    return tint(p.done(), tmode)


# ---------------------------------------------------------------- backgrounds
def sky(p, c1, c2, y1):
    a = np.array(Image.new("RGB", (1, 1), c1).getpixel((0, 0)), float)
    b = np.array(Image.new("RGB", (1, 1), c2).getpixel((0, 0)), float)
    hh = int(H * p.k)
    t = np.clip(np.arange(hh) / (y1 * p.k), 0, 1)[:, None]
    col = (a * (1 - t) + b * t).astype(np.uint8)
    arr = np.repeat(col[:, None, :], int(W * p.k), axis=1)
    p.img.paste(Image.fromarray(arr, "RGB"))


def tree(p, x, y, s, c1="#4caf50", c2="#388e3c", trunk="#795548", ol="#2e5d32"):
    p.rect(x - 11 * s, y - 115 * s, x + 11 * s, y, 4 * s, trunk, ol, 2)
    for dx, dy, r, c in ((-38, -130, 46, c2), (38, -130, 46, c2), (0, -170, 56, c1), (-26, -112, 40, c1), (28, -110, 40, c1)):
        p.e(x + dx * s, y + dy * s, r * s, r * s, c, ol, 2)


def palm(p, x, y, h, lean, leaf="#2e7d32", trunk="#8d6e63", ol="#1b3d1f"):
    pts = [(x + lean * (i / 10) ** 2, y - h * i / 10) for i in range(11)]
    p.thick(pts, trunk, 16, ol, 2)
    tx, ty = pts[-1]
    for ang in (200, 230, 260, 290, 320, 345, 165, 15):
        a = math.radians(ang)
        L = 95
        cen = [(tx + math.cos(a) * L * j / 8, ty + math.sin(a) * L * j / 8 + 40 * (j / 8) ** 2) for j in range(9)]
        left, right = [], []
        for j, (cx, cy) in enumerate(cen):
            wdt = 12 * math.sin(math.pi * j / 8) + 1
            nx, ny = -math.sin(a), math.cos(a)
            left.append((cx + nx * wdt, cy + ny * wdt))
            right.append((cx - nx * wdt, cy - ny * wdt))
        p.poly(left + right[::-1], leaf, ol, 2)
    for dx in (-9, 6, -2):
        p.e(tx + dx, ty + 10 + abs(dx), 8, 8, "#6d4c41", ol, 2)


def hills(p, cols):
    for i, c in enumerate(cols):
        y = 420 + i * 30
        for j in range(-1, 6):
            p.e(j * 300 + (i * 140) % 300, y + 40, 230, 120, c, None)


def ground(p, y, c1, c2, flowers=True):
    p.rect(-10, y, W + 10, H + 10, 0, c1, None)
    p.rect(-10, y, W + 10, y + 14, 0, c2, None)
    if flowers:
        rnd = random.Random(2)
        for _ in range(45):
            x = rnd.uniform(0, W); yy = rnd.uniform(y + 20, H - 10)
            c = rnd.choice(["#fff176", "#f48fb1", "#ffffff", "#ce93d8"])
            for a in range(0, 360, 72):
                p.e(x + 4 * math.cos(math.radians(a)), yy + 4 * math.sin(math.radians(a)), 3, 3, c, None)
            p.e(x, yy, 2, 2, "#ff9800", None)
        for _ in range(60):
            x = rnd.uniform(0, W); yy = rnd.uniform(y + 10, H)
            p.line([(x, yy), (x - 3, yy - 9)], c2, 2)
            p.line([(x, yy), (x + 3, yy - 9)], c2, 2)


def house(p):
    p.rect(440, 335, 840, 520, 0, "#fff8e1", "#5d4037", 3)
    p.poly([(395, 345), (640, 215), (885, 345)], "#b5523b", "#5d4037", 3)
    for i in range(1, 5):
        y = 215 + 130 * i / 5
        dx = 245 * (y - 215) / 130
        p.line([(640 - dx + 6, y), (640 + dx - 6, y)], "#8d3b2a", 2)
    p.rect(605, 410, 675, 520, 4, "#8d6e63", "#4e342e", 3)
    p.e(662, 465, 4, 4, "#ffd54f", None)
    for wx in (480, 740):
        p.rect(wx, 380, wx + 70, 445, 3, "#5d4037", "#3e2723", 3)
        for k in range(1, 4):
            p.line([(wx + 17.5 * k, 382), (wx + 17.5 * k, 443)], "#a1887f", 3)
    p.rect(590, 515, 690, 530, 2, "#bdbdbd", "#757575", 2)


def bunting(p):
    cols = ["#e53935", "#fdd835", "#43a047", "#1e88e5", "#fb8c00", "#8e24aa"]
    pts = [(x, 40 + 70 * math.sin(math.pi * x / W)) for x in range(0, W + 1, 40)]
    p.line(pts, "#5d4037", 2)
    for i, (x, y) in enumerate(pts[:-1]):
        p.poly([(x + 6, y), (x + 34, y + 2), (x + 20, y + 34)], cols[i % len(cols)], "#5d4037", 1.5)
    for bx, by, c in ((90, 200, "#e53935"), (140, 180, "#fdd835"), (1180, 190, "#1e88e5"), (1130, 215, "#ec407a")):
        p.line([(bx, by + 38), (bx + 8, by + 140)], "#757575", 1.5)
        p.e(bx, by, 28, 36, c, "#424242", 2)
        p.e(bx - 9, by - 12, 6, 9, (255, 255, 255, 140), None)


@lru_cache(None)
def background(name):
    if "|" in name:
        return scene_background(*scene_parts(name))
    p = P(W, H, 1.0, 2, "RGB", (0, 0, 0))
    if name == "night":
        sky(p, "#0a1a35", "#2b4a7a", 470)
        rnd = random.Random(9)
        for _ in range(90):
            x, y = rnd.uniform(0, W), rnd.uniform(0, 400)
            r = rnd.uniform(1, 2.6)
            p.e(x, y, r, r, "#fffde7", None)
        p.e(1040, 110, 70, 70, (255, 246, 200, 40), None)
        p.e(1040, 110, 50, 50, "#fff6c8", None)
        p.e(1025, 98, 9, 9, "#efe3a8", None)
        p.e(1058, 124, 7, 7, "#efe3a8", None)
        hills(p, ["#16304f", "#1a3a5c"])
        for x, s in ((120, 1.1), (360, 0.9), (930, 1.0), (1180, 1.2)):
            tree(p, x, 500, s, "#173b4f", "#12303f", "#1b2a33", "#0c1d26")
        palm(p, 560, 505, 260, 40, "#143a3a", "#2a2f35", "#0c1d26")
        palm(p, 760, 505, 230, -40, "#143a3a", "#2a2f35", "#0c1d26")
        ground(p, 495, "#1f4a3a", "#2a5e48", False)
    else:
        rain = name == "rain"
        if rain:
            sky(p, "#6f8091", "#b5c1cc", 470)
        else:
            sky(p, "#5fb8ef", "#dff3ff", 470)
            p.e(1110, 105, 85, 85, (255, 241, 118, 70), None)
            p.e(1110, 105, 55, 55, "#ffeb3b", "#fbc02d", 3)
        hc = ["#9ccc65", "#7cb342"] if not rain else ["#7f9a6a", "#6b8a5a"]
        hills(p, hc)
        tc = ("#4caf50", "#388e3c") if not rain else ("#5b8a5c", "#4a7a4c")
        if name == "river":
            for x in range(-40, W + 80, 95):
                tree(p, x, 420, 0.55, *tc)
            p.rect(-10, 405, W + 10, 432, 0, "#8bc34a" if not rain else "#6f8f5a", None)
            band = Image.new("RGB", (int(W * p.k), int(120 * p.k)))
            arr = np.zeros((band.height, band.width, 3), np.uint8)
            t = np.linspace(0, 1, band.height)[:, None]
            arr[:] = (np.array([129, 212, 250]) * (1 - t) + np.array([2, 119, 189]) * t).astype(np.uint8)[:, None, :]
            p.img.paste(Image.fromarray(arr), (0, int(428 * p.k)))
            ground(p, 545, "#7cc35a", "#5aa83d")
            for x, rx in ((70, 40), (330, 26), (560, 34), (980, 30), (1230, 44)):
                p.e(x, 548, rx, rx * 0.5, "#9e9e9e", "#616161", 2)
            for x in (20, 260, 1010, 1180):
                for k in range(5):
                    p.line([(x + k * 6, 548), (x + k * 6 + (k - 2) * 4, 500)], "#558b2f", 3)
        else:
            for x, s in ((60, 0.8), (300, 0.7), (1000, 0.75), (1230, 0.85)):
                tree(p, x, 470, s, *tc)
            if name != "home":
                palm(p, 470, 500, 270, 50)
                palm(p, 840, 500, 250, -50)
            else:
                palm(p, 360, 500, 300, -30)
                palm(p, 930, 500, 290, 40)
                house(p)
            ground(p, 495, "#7cc35a" if not rain else "#5f8f4a", "#5aa83d" if not rain else "#4a7a3a", not rain)
            if name == "festival":
                bunting(p)
            if rain:
                for x, y in ((150, 90), (520, 60), (900, 100), (1180, 70)):
                    for dx, dy, r in ((-50, 10, 45), (0, -10, 60), (55, 8, 48), (100, 18, 35)):
                        p.e(x + dx, y + dy, r, r * 0.8, "#5d6b78", None)
    return p.done()


SKY = {"morning": ("#9fd3f0", "#ffe7c2"), "day": ("#5fb8ef", "#dff3ff"),
       "evening": ("#7a5fa8", "#ffb27a"), "night": ("#0a1a35", "#2b4a7a")}


def water_band(p, y0, y1, c0=(129, 212, 250), c1=(2, 119, 189)):
    band = Image.new("RGB", (int(W * p.k), int((y1 - y0) * p.k)))
    arr = np.zeros((band.height, band.width, 3), np.uint8)
    t = np.linspace(0, 1, band.height)[:, None]
    arr[:] = (np.array(c0) * (1 - t) + np.array(c1) * t).astype(np.uint8)[:, None, :]
    p.img.paste(Image.fromarray(arr), (0, int(y0 * p.k)))


def palm_row(p, y, n, h, x0=0, x1=W, seed=1):
    rnd = random.Random(seed)
    for i in range(n):
        x = x0 + (x1 - x0) * (i + 0.5) / n + rnd.uniform(-20, 20)
        palm(p, x, y, h * rnd.uniform(0.8, 1.15), rnd.uniform(-25, 25))


def plain_ground(p, y, c1, c2):
    p.rect(-10, y, W + 10, H + 10, 0, c1, None)
    p.rect(-10, y, W + 10, y + 10, 0, c2, None)


def kerala_roof(p, x0, x1, y_eave, y_top, col="#b5523b", ol="#5d4037", tiers=1):
    cx = (x0 + x1) / 2
    for k in range(tiers):
        sh = k * (y_eave - y_top) * 0.55
        w = (x1 - x0) / 2 * (1 - 0.3 * k)
        p.poly([(cx - w - 30, y_eave - sh), (cx - w * 0.35, y_top - sh), (cx + w * 0.35, y_top - sh), (cx + w + 30, y_eave - sh)], col, ol, 3)
        for j in range(1, 4):
            yy = y_top - sh + (y_eave - y_top) * j / 4
            f = j / 4
            p.line([(cx - w * 0.35 - (w * 0.65 + 30) * f + 6, yy), (cx + w * 0.35 + (w * 0.65 + 30) * f - 6, yy)], shade_hex(col, 0.8), 2)


def shade_hex(h, f):
    c = Image.new("RGB", (1, 1), h).getpixel((0, 0))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in c)


def landscape_more(p, pl, wet):
    """The extra Kerala places (beach, paddy, backwaters, temple, school, village, hills, indoor)."""
    if pl == "beach":
        water_band(p, 380, 540, (96, 190, 230), (20, 110, 170))
        for i in range(10):
            y = 400 + i * 14
            for x in range(-40, W, 140):
                p.arc(x + (i * 53) % 140, y, 30, 4, 200, 340, (230, 245, 255), 2)
        p.poly([(860, 470), (1010, 470), (990, 492), (880, 492)], "#8d4b2d", OL, 2)
        p.line([(935, 470), (935, 420)], "#5d4037", 3)
        p.poly([(937, 422), (980, 462), (937, 462)], "#f5ecd7", OL, 2)
        plain_ground(p, 520, "#f3d9a4", "#e3c387")
        p.rect(-10, 520, W + 10, 540, 0, "#e8cf98", None)
        rnd = random.Random(4)
        for _ in range(40):
            x, y = rnd.uniform(0, W), rnd.uniform(560, H)
            p.e(x, y, 3, 2, rnd.choice(["#ffffff", "#f8bbd0", "#d7ccc8"]), None)
        palm(p, 70, 560, 330, 90)
        palm(p, 1210, 560, 300, -80)
        p.poly([(140, 600), (330, 600), (310, 628), (160, 628)], "#a0522d", OL, 3)
    elif pl == "paddy":
        hills(p, ["#9ccc65", "#7cb342"])
        palm_row(p, 440, 9, 150, seed=3)
        p.rect(-10, 430, W + 10, H + 10, 0, "#8bc34a", None)
        for r_ in range(9):
            y = 445 + r_ * 16 + r_ * r_ * 0.8
            gap = 14 + r_ * 3
            for x in range(-10, W + 10, gap):
                p.line([(x, y + 8), (x - 3, y - 4 - r_)], "#558b2f", 2)
                p.line([(x, y + 8), (x + 3, y - 4 - r_)], "#689f38", 2)
            if r_ % 2:
                p.line([(0, y + 6), (W, y + 6)], (180, 220, 240), 1)
        p.rect(-10, 575, W + 10, H + 10, 0, "#a1887f", None)
        p.rect(-10, 572, W + 10, 584, 0, "#8d6e63", None)
        for x in range(0, W, 60):
            p.line([(x, 640), (x - 3, 628)], "#7cb342", 2)
        p.line([(1080, 560), (1080, 440)], "#6d4c41", 4)
        p.line([(1050, 470), (1110, 470)], "#6d4c41", 4)
        p.e(1080, 432, 14, 14, "#f5ecd7")
        p.pie(1080, 424, 22, 10, 180, 360, "#d4a63a")
        p.rect(1066, 470, 1094, 520, 4, "#e57373", OL, 2)
    elif pl == "backwaters":
        hills(p, ["#9ccc65", "#7cb342"])
        p.rect(-10, 395, W + 10, 430, 0, "#7cb342", None)
        palm_row(p, 420, 11, 170, seed=7)
        water_band(p, 428, 548, (110, 190, 200), (20, 110, 140))
        hx, hy = 650, 492
        p.poly([(hx - 190, hy - 20), (hx + 200, hy - 20), (hx + 230, hy - 45), (hx + 175, hy + 10), (hx - 165, hy + 10), (hx - 215, hy - 45)], "#6d3b1f", OL, 3)
        p.pie(hx, hy - 20, 170, 55, 180, 360, "#d7a86e", OL, 3)
        for k in range(-6, 7):
            p.line([(hx + k * 25, hy - 22), (hx + k * 25 * 0.92, hy - 20 - 52 * math.sqrt(max(0, 1 - (k / 6.8) ** 2)))], "#a1784a", 2)
        for k in range(-2, 3):
            p.rect(hx + k * 55 - 14, hy - 48, hx + k * 55 + 14, hy - 28, 3, "#4e342e", None)
        ground(p, 545, "#7cc35a", "#5aa83d")
        p.poly([(40, 520), (210, 520), (190, 540), (60, 540)], "#5d4037", OL, 2)
        for x in (300, 1000, 1200):
            for k in range(5):
                p.line([(x + k * 6, 548), (x + k * 6 + (k - 2) * 4, 500)], "#558b2f", 3)
    elif pl == "temple":
        hills(p, ["#9ccc65", "#7cb342"])
        for x, s_ in ((60, 0.8), (1230, 0.85)):
            tree(p, x, 470, s_)
        palm(p, 250, 500, 280, -30)
        p.rect(330, 300, 950, 500, 0, "#f5e6c8", "#8d6e63", 3)
        p.rect(330, 470, 950, 500, 0, "#c1663a", "#8d6e63", 2)
        for x in range(380, 940, 70):
            p.rect(x, 330, x + 14, 470, 2, "#e0cda6", None)
        p.rect(585, 350, 695, 500, 6, "#6d4c41", "#3e2723", 3)
        p.line([(640, 352), (640, 498)], "#3e2723", 2)
        for y in (390, 430, 470):
            for x in (605, 625, 655, 675):
                p.e(x, y, 3, 3, "#d4a63a", None)
        kerala_roof(p, 330, 950, 305, 200, "#a0522d", "#4e342e", tiers=2)
        p.e(640, 102, 8, 14, "#d4a63a", "#8d6e63", 2)
        x = 1060
        p.rect(x - 8, 290, x + 8, 520, 3, "#c8a23c", "#7a5a12", 2)
        for k, y in enumerate(range(300, 500, 22)):
            r = 34 - k * 2.2
            p.e(x, y, r, 6, "#d4a63a", "#7a5a12", 2)
            p.e(x - r + 4, y - 7, 3, 5, "#ff9800", None)
            p.e(x + r - 4, y - 7, 3, 5, "#ff9800", None)
        p.rect(x - 30, 515, x + 30, 535, 4, "#c8a23c", "#7a5a12", 2)
        plain_ground(p, 500, "#ead8ad", "#d9c391")
        p.rect(560, 500, 720, H + 10, 0, "#cfc6b4", None)
        for y in range(510, H, 26):
            p.line([(560, y), (720, y)], "#b0a690", 2)
    elif pl == "school":
        hills(p, ["#9ccc65", "#7cb342"])
        for x, s_ in ((60, 0.8), (1220, 0.85)):
            tree(p, x, 470, s_)
        p.rect(170, 330, 1010, 505, 0, "#ffe8a3", "#8d6e63", 3)
        p.rect(170, 485, 1010, 505, 0, "#c1663a", None)
        kerala_roof(p, 170, 1010, 335, 250)
        for x in (220, 330, 440, 760, 870):
            p.rect(x, 380, x + 70, 450, 3, "#2e7d32", "#1b5e20", 3)
            for k in range(1, 4):
                p.line([(x + 17.5 * k, 382), (x + 17.5 * k, 448)], "#a5d6a7", 3)
        p.rect(560, 380, 640, 505, 4, "#795548", "#4e342e", 3)
        p.rect(520, 340, 680, 372, 4, "#1565c0", "#0d47a1", 2)
        p.text(600, 356, "സ്കൂൾ", 22, "#ffffff")
        fx = 1120
        p.line([(fx, 520), (fx, 250)], "#9e9e9e", 5)
        for k, c in enumerate(("#ff9933", "#ffffff", "#138808")):
            p.rect(fx + 3, 255 + k * 16, fx + 75, 271 + k * 16, 0, c, None)
        p.e(fx + 39, 279, 6, 6, "#000080", None)
        plain_ground(p, 505, "#d8b07a", "#c69c66")
    elif pl == "village":
        hills(p, ["#9ccc65", "#7cb342"])
        for x, s_ in ((700, 0.7), (1230, 0.85)):
            tree(p, x, 470, s_)
        for hx in (900, 1060):
            p.rect(hx, 420, hx + 110, 490, 0, "#fff3e0", "#6d4c41", 2)
            p.poly([(hx - 15, 425), (hx + 55, 385), (hx + 125, 425)], "#b5523b", "#5d4037", 2)
        ground(p, 495, "#7cc35a", "#5aa83d", False)
        p.rect(-10, 555, W + 10, 680, 0, "#7d7d82", None)
        p.rect(-10, 552, W + 10, 560, 0, "#a5a5aa", None)
        for x in range(0, W, 120):
            p.rect(x + 20, 640, x + 80, 646, 1, "#f5f5f5", None)
        p.rect(110, 360, 470, 520, 0, "#e8c99b", "#6d4c41", 3)
        p.poly([(80, 372), (290, 290), (500, 372)], "#c9a26b", "#6d4c41", 3)
        for k in range(1, 8):
            p.line([(80 + 30 * k, 372 - 11 * k * (1 if k < 7 else 0)), (290, 290)], "#a8834f", 1.5)
        p.rect(130, 430, 450, 470, 3, "#8d6e63", "#4e342e", 2)
        for x in (160, 200, 240):
            p.e(x, 420, 14, 16, (220, 240, 250, 200), "#78909c", 2)
            p.e(x, 424, 9, 8, ["#ffb300", "#e53935", "#8d6e63"][(x // 40) % 3], None)
        p.rect(300, 382, 440, 410, 3, "#ffffff", "#c62828", 2)
        p.text(370, 396, "ചായക്കട", 18, "#c62828")
        p.rect(150, 520, 430, 532, 3, "#8d6e63", "#4e342e", 2)
        for x in (165, 415):
            p.rect(x - 4, 530, x + 4, 552, 1, "#6d4c41", None)
        p.line([(800, 552), (800, 250)], "#757575", 7)
        p.line([(770, 270), (830, 270)], "#616161", 5)
        p.line([(0, 300), (770, 272)], "#424242", 1.5)
        p.line([(830, 272), (W, 310)], "#424242", 1.5)
    elif pl == "hills":
        for i, c in enumerate(["#81c784", "#66bb6a", "#4caf50"]):
            y = 360 + i * 55
            for j in range(-1, 6):
                p.e(j * 330 + (i * 170) % 330, y + 60, 260, 150, c, None)
        rnd = random.Random(12)
        for row in range(10):
            y = 430 + row * 14
            for x in range(-20, W + 20, 34):
                p.e(x + (row % 2) * 17, y + 3 * math.sin(x / 90 + row), 16, 8, "#2e7d32" if row % 2 else "#388e3c", "#1b5e20", 1)
        for x in (180, 560, 990):
            p.line([(x, 520), (x + 5, 300)], "#6d4c41", 5)
            for k in range(6):
                p.e(x + rnd.uniform(-25, 25), 300 + k * 30, 18, 10, "#558b2f", None)
        plain_ground(p, 560, "#a1887f", "#8d6e63")
        for x in range(0, W, 45):
            p.line([(x, 562), (x - 4, 548)], "#558b2f", 2)
    elif pl == "indoor":
        p.rect(-10, -10, W + 10, 530, 0, "#f3e0c0", None)
        p.rect(-10, -10, W + 10, 40, 0, "#8d6e63", None)
        for x in range(0, W, 90):
            p.rect(x, 0, x + 12, 40, 0, "#6d4c41", None)
        p.rect(830, 150, 1110, 400, 0, (0, 0, 0, 0), "#5d4037", 14)
        p.rect(843, 163, 1097, 387, 0, (0, 0, 0, 0), None)
        for k in range(1, 6):
            p.line([(830 + 46.7 * k, 160), (830 + 46.7 * k, 390)], "#5d4037", 6)
        p.rect(815, 395, 1125, 412, 3, "#6d4c41", "#4e342e", 2)
        p.rect(260, 140, 420, 260, 4, "#8d6e63", "#4e342e", 4)
        p.rect(272, 152, 408, 248, 2, "#a5d6a7", None)
        p.pie(340, 247, 66, 40, 180, 360, "#66bb6a", None)
        p.e(375, 180, 16, 16, "#fff176", None)
        p.rect(-10, 518, W + 10, 532, 0, "#6d4c41", None)
        plain_ground(p, 530, "#a0412d", "#8a3524")
        for x in range(0, W, 160):
            p.line([(x, 530), (x - 60, H)], "#922f20", 2)
        cx = 150
        p.line([(cx - 60, 600), (cx + 10, 430)], "#5d4037", 9)
        p.line([(cx + 70, 600), (cx + 40, 470)], "#5d4037", 9)
        p.poly([(cx - 30, 440), (cx + 25, 440), (cx + 60, 560), (cx - 20, 560)], "#c8a27c", "#5d4037", 3)
        p.line([(cx - 70, 520), (cx + 90, 520)], "#5d4037", 8)
        lx = 640
        p.e(lx, 600, 40, 10, "#c8a23c", "#7a5a12", 2)
        p.rect(lx - 6, 470, lx + 6, 600, 2, "#d4a63a", "#7a5a12", 2)
        p.e(lx, 470, 30, 8, "#d4a63a", "#7a5a12", 2)
        for dx in (-22, 0, 22):
            p.e(lx + dx, 452, 4, 9, "#ff9800", None)
            p.e(lx + dx, 455, 2, 5, "#fff59d", None)


def landscape(p, pl, wet):
    """Hills, trees, ground etc. in daylight colors; time of day / weather are applied afterwards by grading."""
    if pl in ("beach", "paddy", "backwaters", "temple", "school", "village", "hills", "indoor"):
        return landscape_more(p, pl, wet)
    hills(p, ["#9ccc65", "#7cb342"])
    tc = ("#4caf50", "#388e3c")
    if pl == "river":
        for x in range(-40, W + 80, 95):
            tree(p, x, 420, 0.55, *tc)
        p.rect(-10, 405, W + 10, 432, 0, "#8bc34a", None)
        band = Image.new("RGB", (int(W * p.k), int(120 * p.k)))
        arr = np.zeros((band.height, band.width, 3), np.uint8)
        t = np.linspace(0, 1, band.height)[:, None]
        arr[:] = (np.array([129, 212, 250]) * (1 - t) + np.array([2, 119, 189]) * t).astype(np.uint8)[:, None, :]
        p.img.paste(Image.fromarray(arr), (0, int(428 * p.k)))
        ground(p, 545, "#7cc35a", "#5aa83d")
        for x, rx in ((70, 40), (330, 26), (560, 34), (980, 30), (1230, 44)):
            p.e(x, 548, rx, rx * 0.5, "#9e9e9e", "#616161", 2)
        for x in (20, 260, 1010, 1180):
            for k in range(5):
                p.line([(x + k * 6, 548), (x + k * 6 + (k - 2) * 4, 500)], "#558b2f", 3)
        return
    for x, s_ in ((60, 0.8), (300, 0.7), (1000, 0.75), (1230, 0.85)):
        tree(p, x, 470, s_, *tc)
    if pl == "home":
        palm(p, 360, 500, 300, -30)
        palm(p, 930, 500, 290, 40)
        house(p)
    else:
        palm(p, 470, 500, 270, 50)
        palm(p, 840, 500, 250, -50)
    ground(p, 495, "#7cc35a", "#5aa83d", not wet)
    if pl == "festival":
        bunting(p)


def grade(scene):
    """RGB multipliers for a scene's light (time of day x weather), or None for plain daylight."""
    if not scene:
        return None
    if "|" not in scene:
        return TINTS.get(scene)
    _, tm, wx = scene_parts(scene)
    f = {"morning": (1.0, 0.96, 0.90), "evening": (1.0, 0.82, 0.72), "night": (0.55, 0.62, 0.92)}.get(tm, (1, 1, 1))
    g = {"cloudy": (0.92, 0.94, 0.97), "rainy": (0.80, 0.85, 0.95), "stormy": (0.70, 0.75, 0.88)}.get(wx, (1, 1, 1))
    r = tuple(round(a * b, 3) for a, b in zip(f, g))
    return None if r == (1, 1, 1) else r


@lru_cache(None)
def scene_background(pl, tm, wx):
    wet = wx in ("rainy", "stormy")
    sk = P(W, H, 1.0, 2, "RGB", (0, 0, 0))
    c1, c2 = SKY.get(tm, SKY["day"])
    night = tm == "night"
    if wx == "cloudy":
        g1, g2 = ("#232c3a", "#3a4656") if night else ("#9aa6b2", "#c9d1d8")
        c1, c2 = mix_hex(c1, g1, 0.45), mix_hex(c2, g2, 0.45)
    elif wet:
        g1 = ("#141a24" if wx == "stormy" else "#1c2430") if night else ("#56626e" if wx == "stormy" else "#6f8091")
        c1, c2 = mix_hex(c1, g1, 0.75), mix_hex(c2, "#36414f" if night else "#9aa7b3", 0.7)
    sky(sk, c1, c2, 470)
    if tm == "night" and not wet:
        rnd = random.Random(9)
        for _ in range(90 if wx != "cloudy" else 30):
            x, y = rnd.uniform(0, W), rnd.uniform(0, 400)
            r = rnd.uniform(1, 2.6)
            sk.e(x, y, r, r, "#fffde7", None)
        sk.e(1040, 110, 70, 70, (255, 246, 200, 40), None)
        sk.e(1040, 110, 50, 50, "#fff6c8", None)
        sk.e(1025, 98, 9, 9, "#efe3a8", None)
        sk.e(1058, 124, 7, 7, "#efe3a8", None)
    elif not wet and wx != "cloudy":
        x, y, r, col = {"morning": (170, 300, 60, "#ffd54f"), "evening": (1080, 330, 75, "#ff8a3d")}.get(tm, (1110, 105, 55, "#ffeb3b"))
        sk.e(x, y, r * 1.55, r * 1.55, (255, 241, 118, 70), None)
        sk.e(x, y, r, r, col, "#fbc02d" if tm == "day" else None, 3)
    sk = sk.done()
    land = P(W, H, 1.0, 2, "RGBA", (0, 0, 0, 0))
    landscape(land, pl, wet)
    land = tint(land.done(), make_grade_key(tm, wx))
    sk.paste(land, (0, 0), land)
    if (wet or wx == "cloudy") and pl != "indoor":
        p = P(W, 260, 1.0, 2, "RGBA", (0, 0, 0, 0))
        col = "#4a5662" if wx == "stormy" else "#5d6b78" if wet else "#aeb8c2"
        if night:
            col = mix_hex(col, "#0d1420", 0.45)
        for x, y in ((150, 90), (520, 60), (900, 100), (1180, 70)):
            for dx, dy, r in ((-50, 10, 45), (0, -10, 60), (55, 8, 48), (100, 18, 35)):
                p.e(x + dx, y + dy, r, r * 0.8, col, None)
        cl = p.done()
        if tm == "night":
            cl = tint(cl, "night")
        sk.paste(cl, (0, 0), cl)
    return sk


def make_grade_key(tm, wx):
    return f"forest|{tm}|{wx}"


def mix_hex(a, b, f):
    ca = Image.new("RGB", (1, 1), a).getpixel((0, 0))
    cb = Image.new("RGB", (1, 1), b).getpixel((0, 0))
    return "#%02x%02x%02x" % tuple(int(x * (1 - f) + y * f) for x, y in zip(ca, cb))


@lru_cache(None)
def cloud_t(i, tm):
    return tint(cloud(i), tm)


@lru_cache(None)
def leaf(i):
    p = P(26, 16)
    p.e(13, 8, 11, 5, ["#66bb6a", "#9ccc65", "#ffb74d", "#43a047"][i % 4], "#2e5d32", 1.5)
    return p.done()


def flashes(scene, t):
    """Lightning flash this frame?"""
    if scene == "rain":
        return (t % 5.3) < 0.12
    return "|stormy" in scene and ((t % 4.1) < 0.1 or 1.9 < (t % 7.7) < 1.97)


@lru_cache(None)
def cloud(i):
    p = P(240, 100)
    for dx, dy, r in ((60, 60, 35), (105, 45, 45), (155, 55, 38), (190, 68, 26), (35, 72, 24)):
        p.e(dx, dy, r, r * 0.85, "#ffffff", "#e1f0fb", 2)
    p.rect(30, 62, 205, 88, 12, "#ffffff", None)
    return p.done()


@lru_cache(None)
def glow():
    n = 40
    y, x = np.mgrid[0:n, 0:n] - n / 2 + 0.5
    d = np.sqrt(x * x + y * y) / (n / 2)
    a = np.clip(1 - d, 0, 1) ** 2.2
    arr = np.zeros((n, n, 4), np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = 230, 255, 120
    arr[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


# ---------------------------------------------------------------- text overlays
def wrap(text, f, maxw, first_indent=0):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        cand = (cur + " " + w_).strip()
        lim = maxw - (first_indent if not lines else 0)
        if cur and f.getlength(cand) > lim:
            lines.append(cur)
            cur = w_
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def subtitle(spk, text):
    f = font(30)
    name = (NAMES[spk] + " : ") if spk in NAMES else ""
    nw = f.getlength(name) if name else 0
    lines = wrap(text, f, W - 140, nw)
    lh = 42
    hgt = 26 + lh * len(lines)
    img = Image.new("RGBA", (W, hgt + 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([40, 0, W - 40, hgt], 18, fill=(15, 20, 35, 185))
    y = 13
    for i, ln in enumerate(lines):
        x = 70
        if i == 0 and name:
            d.text((x, y), name, font=f, fill=NAME_COL[spk])
            x += nw
        d.text((x, y), ln, font=f, fill="#ffe082" if spk == "N" else "#ffffff")
        y += lh
    return img


def logo(n):
    f = font(22)
    t = f"{cast.CUR['name']}  •  ഭാഗം {n}"
    w = int(f.getlength(t)) + 36
    img = Image.new("RGBA", (w, 44), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, 43], 20, fill=(255, 255, 255, 190), outline="#2e7d32", width=2)
    d.text((18, 9), t, font=f, fill="#1b5e20")
    return img


def panel_title(n, ep):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([170, 26, W - 170, 312], 34, fill=(255, 251, 238, 238), outline="#ff9800", width=7)
    name = cast.CUR["name"]
    fs = 64
    while fs > 34 and font(fs).getlength(name) > W - 400:
        fs -= 4
    d.text((W / 2, 92), name, font=font(fs), fill="#2e7d32", anchor="mm")
    d.rounded_rectangle([W / 2 - 95, 146, W / 2 + 95, 196], 25, fill="#ff9800")
    d.text((W / 2, 172), f"ഭാഗം {n}", font=font(34), fill="#ffffff", anchor="mm")
    fs = 56
    while fs > 30 and font(fs).getlength(ep["title"]) > W - 380:
        fs -= 4
    d.text((W / 2, 252), ep["title"], font=font(fs), fill="#1565c0", anchor="mm")
    return img


def panel_end(ep, last):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if not (cast.style()["narrator"] or cast.style()["moral"]):      # no lesson card: just a goodbye
        d.rounded_rectangle([240, 60, W - 240, 250], 34, fill=(255, 251, 238, 240), outline="#43a047", width=7)
        name = cast.CUR["name"]
        fs = 46
        while fs > 28 and font(fs).getlength(name) > W - 560:
            fs -= 4
        d.text((W / 2, 118), name, font=font(fs), fill="#2e7d32", anchor="mm")
        foot = "വീണ്ടും കാണാം കൂട്ടുകാരേ!" if last else "അടുത്ത ഭാഗത്തിൽ വീണ്ടും കാണാം!"
        d.text((W / 2, 196), foot, font=font(36), fill="#6a1b9a", anchor="mm")
        return img
    d.rounded_rectangle([140, 20, W - 140, 318], 34, fill=(255, 251, 238, 240), outline="#43a047", width=7)
    d.text((W / 2, 72), "ഇന്നത്തെ ഗുണപാഠം", font=font(46), fill="#e65100", anchor="mm")
    f = font(40)
    lines = wrap(ep["moral"], f, W - 360)
    y = 152 - (len(lines) - 1) * 26
    for ln in lines:
        d.text((W / 2, y), ln, font=f, fill="#1b5e20", anchor="mm")
        y += 54
    foot = "വീണ്ടും കാണാം കൂട്ടുകാരേ!" if last else "അടുത്ത ഭാഗത്തിൽ വീണ്ടും കാണാം!"
    d.text((W / 2, 280), foot, font=font(32), fill="#6a1b9a", anchor="mm")
    return img


# ---------------------------------------------------------------- audio
def sh(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def tts_mp3(text):
    path = os.path.join(CACHE, hashlib.md5(text.encode()).hexdigest() + ".mp3")
    if not os.path.exists(path):
        from gtts import gTTS
        for attempt in range(6):
            try:
                gTTS(text, lang="ml").save(path + ".tmp")
                os.replace(path + ".tmp", path)
                break
            except Exception as ex:
                print("  tts retry", attempt, ex, flush=True)
                time.sleep(3 + attempt * 4)
        else:
            raise RuntimeError("TTS failed: " + text)
    return path


def read_wav(path):
    with wave.open(path) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


def voice(text, spk):
    if spk == "X":
        parts = [voice(text, c) for c in cast.CODES]
        n = max(len(a) for a in parts)
        mix = sum(np.pad(a, (0, n - len(a))) for a in parts) * min(0.42, 1.7 / len(parts))
        return mix
    import sound
    if sound.engine() == "edge":          # only when asked for with --voices edge
        return read_wav(sound.make_voice(text, spk, CACHE, tts_mp3))
    pitch, speed = VOICES[spk]            # the original method: Google voice, pitch-shifted per character
    key = (spk + text) if cast.CUR.get("legacy") else f"{pitch:.3f}/{speed:.3f}/{text}"
    out = os.path.join(CACHE, hashlib.md5(key.encode()).hexdigest() + ".wav")
    if not os.path.exists(out):
        mp3 = tts_mp3(text)
        af = (f"asetrate={int(SR * pitch)},aresample={SR},atempo={speed / pitch:.4f},"
              "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
              "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
              "highpass=f=80,loudnorm=I=-18:TP=-2")
        sh(["ffmpeg", "-y", "-i", mp3, "-af", af, "-ac", "1", "-ar", str(SR), out])
    return read_wav(out)


def music(total, segs):
    n = int(total * SR)
    out = np.zeros(n, np.float32)
    beat = 60 / 108
    scale = [60, 62, 64, 67, 69, 72, 74, 76]
    rnd = random.Random(21)
    phrase = [rnd.choice(scale) if rnd.random() > 0.2 else None for _ in range(16)]
    chords = [48, 53, 55, 48]

    def tone(freq, dur, amp, decay):
        t = np.arange(int(dur * SR)) / SR
        return (amp * np.exp(-t * decay) * (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t))).astype(np.float32)

    i = 0
    while i * beat / 2 < total:
        st = int(i * beat / 2 * SR)
        nt = phrase[i % 16]
        if nt:
            tn = tone(440 * 2 ** ((nt - 69) / 12), beat * 0.9, 0.5, 5)
            out[st:st + len(tn)] += tn[:max(0, n - st)]
        if i % 4 == 0:
            m = chords[(i // 16) % 4]
            tn = tone(440 * 2 ** ((m - 69) / 12), beat * 1.9, 0.45, 2)
            out[st:st + len(tn)] += tn[:max(0, n - st)]
        i += 1
    # loud during title/end cards, quiet under dialogue
    g = np.full(int(total * 100) + 2, 0.05, np.float32)
    for s in segs:
        if s["kind"] != "line":
            g[int(s["start"] * 100):int((s["start"] + s["dur"]) * 100)] = 0.16
    k = np.ones(40) / 40
    g = np.convolve(g, k, mode="same")
    gain = np.interp(np.arange(n) / SR * 100, np.arange(len(g)), g)
    return out * gain


def envelope(a):
    hop = SR // FPS
    nfr = int(math.ceil(len(a) / hop))
    env = np.array([np.sqrt(np.mean(a[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(nfr)])
    ref = np.percentile(env, 90) + 1e-6
    env = env / ref
    return np.where(env < 0.22, 0, np.where(env < 0.6, 1, 2))


# ---------------------------------------------------------------- timeline
def build_timeline(n, ep):
    segs, t = [], 0.0
    every = "".join(cast.CODES)
    num = NUMW[n] if n < len(NUMW) else str(n)
    title_txt = f"{cast.CUR['name']}. ഭാഗം {num}. {ep['title']}."
    narr = cast.style()["narrator"]
    silence = lambda sec: np.zeros(int(SR * sec), np.float32)
    a = voice(title_txt, "N") if narr else silence(2.4)
    segs.append(dict(kind="title", start=t, sp=t + 1.2, dur=1.2 + len(a) / SR + 1.6, spk="N", text="",
                     audio=a, scene=ep["scene"], cast=every, prop=None))
    t += segs[-1]["dur"]
    scene, cast_, prop = ep["scene"], ep["cast"], None
    lines, carry = [], {}
    for ln in ep["lines"]:          # without a narrator, narrator lines only pass their stage changes on
        spk, text = ln[0], ln[1]
        opt = dict(ln[2]) if len(ln) > 2 else {}
        if carry:
            merged = dict(carry)
            acts = {k: v for k, v in (carry.get("a") or {}).items()}
            for k, v in (opt.get("a") or {}).items():
                acts[k] = (acts[k] + ", " + v) if k in acts else v
            merged.update({k: v for k, v in opt.items() if k != "a"})
            if acts:
                merged["a"] = acts
            opt, carry = merged, {}
        if spk == "N" and not narr:
            carry = opt
            continue
        lines.append((spk, text, opt))
    for spk, text, opt in lines:
        scene = opt.get("s", scene)
        cast_ = opt.get("c", cast_)
        if "p" in opt:
            prop = None if opt["p"] == "-" else opt["p"]
        a = voice(text, spk)
        lead = 0.6 if "s" in opt else 0.25
        segs.append(dict(kind="line", start=t, sp=t + lead, dur=lead + len(a) / SR + 0.45, spk=spk, text=text,
                         audio=a, scene=scene, cast=cast_, prop=prop, opt=opt))
        t += segs[-1]["dur"]
    last = n == len(cast.CUR["episodes"])
    end_txt = "ഇന്നത്തെ ഗുണപാഠം. " + ep["moral"] + (" വീണ്ടും കാണാം കൂട്ടുകാരേ!" if last else " അടുത്ത ഭാഗത്തിൽ വീണ്ടും കാണാം!")
    a = voice(end_txt, "N") if narr or cast.style()["moral"] else silence(1.6)
    segs.append(dict(kind="end", start=t, sp=t + 0.8, dur=0.8 + len(a) / SR + 3.0, spk="N", text="",
                     audio=a, scene=ep["scene"] if ep["scene"] != "rain" else "forest", cast=every, prop=None))
    t += segs[-1]["dur"]
    for s in segs:
        s["env"] = envelope(s["audio"]) if s["audio"].any() else np.zeros(1, int)
    return segs, t


def mix_audio(segs, total, path):
    n = int(total * SR) + SR
    import sound
    opts = sound.settings()
    track = np.zeros(n, np.float32)
    for s in segs:
        st = int(s["sp"] * SR)
        a = sound.room(s["audio"], s["scene"]) if opts.get("room") else s["audio"]
        a = a[:max(0, n - st)]
        track[st:st + len(a)] += a * 0.9
    track[:len(track)] += np.pad(music(total, segs), (0, SR))[:n] * (0.75 if opts["ambience"] else 1.0)
    if opts["ambience"]:
        track += sound.ambience_track(segs, total, flashes)[:n]
    track = np.clip(track, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((track * 32767).astype(np.int16).tobytes())


# ---------------------------------------------------------------- frames
def overlay_fx(frame, scene, t):
    if "|" in scene:
        return overlay_fx_scene(frame, scene, t)
    if scene in ("forest", "river", "home", "festival"):
        for i, (y, sp, off) in enumerate(((70, 14, 0), (150, 9, 500), (40, 6, 900))):
            x = (off + t * sp) % (W + 300) - 260
            c = cloud(i)
            frame.paste(c, (int(x), y), c)
    if scene == "river":
        d = ImageDraw.Draw(frame)
        for i in range(16):
            y = 440 + (i * 37) % 100
            ln = 25 + (i * 13) % 40
            x = (i * 157 + t * (25 + i % 4 * 8)) % (W + 100) - 50
            d.line([(x, y), (x + ln, y)], fill=(210, 240, 255), width=2)
    if scene == "rain":
        d = ImageDraw.Draw(frame)
        rnd = random.Random(4)
        for i in range(150):
            x0, y0, sp = rnd.uniform(0, W + 200), rnd.uniform(0, H), rnd.uniform(650, 950)
            y = (y0 + t * sp) % (H + 40) - 20
            x = x0 - y * 0.25
            d.line([(x, y), (x - 5, y + 20)], fill=(205, 225, 245), width=2)
    if scene == "night":
        g = glow()
        rnd = random.Random(8)
        for i in range(26):
            x0, y0 = rnd.uniform(40, W - 40), rnd.uniform(200, 560)
            f1, f2, ph = rnd.uniform(0.3, 0.8), rnd.uniform(0.4, 0.9), rnd.uniform(0, 6.28)
            b = 0.5 + 0.5 * math.sin(t * 3 + ph)
            if b > 0.25:
                x = x0 + math.sin(t * f1 + ph) * 50
                y = y0 + math.cos(t * f2 + ph) * 30
                frame.paste(g, (int(x) - 20, int(y) - 20), g if b > 0.6 else g.point(lambda v: v // 2))


def overlay_fx_scene(frame, scene, t):
    pl, tm, wx = scene_parts(scene)
    wet = wx in ("rainy", "stormy")
    if pl == "indoor":
        return
    if not wet and tm != "night":
        g = grade(scene) and scene
        n = 5 if wx == "cloudy" else 3
        sp = 4.0 if wx == "windy" else 1.0
        for i, (y, v, off) in enumerate(((70, 14, 0), (150, 9, 500), (40, 6, 900), (110, 11, 250), (20, 8, 700))[:n]):
            x = (off + t * v * sp) % (W + 300) - 260
            c = cloud_t(i % 3, g)
            frame.paste(c, (int(x), y), c)
    if pl == "beach":
        d = ImageDraw.Draw(frame)
        for i in range(4):
            u = ((t * 0.35 + i * 0.25) % 1.0)
            y = 512 + 22 * math.sin(math.pi * u)
            x0 = (i * 330) % W
            d.line([(x0 - 200, y), (x0 + 260, y)], fill=(250, 252, 255), width=3)
    if pl in ("river", "backwaters"):
        d = ImageDraw.Draw(frame)
        col = (210, 240, 255) if tm != "night" else (120, 150, 200)
        for i in range(16):
            y = 440 + (i * 37) % 100
            ln = 25 + (i * 13) % 40
            x = (i * 157 + t * (25 + i % 4 * 8) * (2 if wx == "windy" else 1)) % (W + 100) - 50
            d.line([(x, y), (x + ln, y)], fill=col, width=2)
    if wx == "windy":
        rnd = random.Random(6)
        for i in range(18):
            y0, sp, ph = rnd.uniform(80, 600), rnd.uniform(260, 480), rnd.uniform(0, 10)
            x = (rnd.uniform(0, W) + t * sp) % (W + 80) - 40
            y = y0 + 30 * math.sin(t * 2 + ph)
            lf = leaf(i).rotate((t * 220 + ph * 40) % 360, expand=True)
            frame.paste(lf, (int(x), int(y)), lf)
    if wet:
        d = ImageDraw.Draw(frame)
        rnd = random.Random(4)
        slant = 0.45 if wx == "stormy" else 0.25
        col = (205, 225, 245) if tm != "night" else (150, 170, 210)
        for i in range(230 if wx == "stormy" else 150):
            x0, y0, sp = rnd.uniform(0, W + 300), rnd.uniform(0, H), rnd.uniform(650, 950)
            y = (y0 + t * sp) % (H + 40) - 20
            x = x0 - y * slant
            d.line([(x, y), (x - 20 * slant, y + 20)], fill=col, width=2)
    if tm == "night" and not wet:
        g = glow()
        rnd = random.Random(8)
        for i in range(26):
            x0, y0 = rnd.uniform(40, W - 40), rnd.uniform(200, 560)
            f1, f2, ph = rnd.uniform(0.3, 0.8), rnd.uniform(0.4, 0.9), rnd.uniform(0, 6.28)
            b = 0.5 + 0.5 * math.sin(t * 3 + ph)
            if b > 0.25:
                x = x0 + math.sin(t * f1 + ph) * 50
                y = y0 + math.cos(t * f2 + ph) * 30
                frame.paste(g, (int(x) - 20, int(y) - 20), g if b > 0.6 else g.point(lambda v: v // 2))


def draw_prop(frame, prop, t, tmode):
    if not prop:
        return
    if prop == "trash":
        lay = trash_layer(tmode)
        frame.paste(lay, (0, 410 + int(math.sin(t * 1.5) * 3)), lay)
        return
    if prop == "ballwater":
        b = prop_img("ball", tmode).resize((60, 60), Image.LANCZOS)
        x = 585 + math.sin(t * 0.8) * 120
        frame.paste(b, (int(x - 30), int(470 + math.sin(t * 3) * 6)), b)
        return
    img = prop_img(prop, tmode)
    w, h = img.size
    frame.paste(img, (int(585 - w / 2), GY + 8 - h), img)




TINTS = {"night": (0.55, 0.62, 0.92), "rain": (0.80, 0.85, 0.95)}


def tint(img, mode):
    f = grade(mode)
    if not f:
        return img
    r, g, b, a = img.split()
    r, g, b = (ch.point(lambda v, m=m: int(v * m)) for ch, m in zip((r, g, b), f))
    return Image.merge("RGBA", (r, g, b, a))
