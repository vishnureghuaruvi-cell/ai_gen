# -*- coding: utf-8 -*-
"""Cut-out puppet rigs (3/4 view, facing right): elephant, bird, turtle, squirrel, rabbit.

Colors and accessories come from the character (cast.CHARS), so one rig serves many characters.

Every character is a hierarchy of separately drawn parts that rotate around
pivots, so the animation engine can pose legs, heads, ears, trunks, wings,
arms and tails frame by frame. Heads are drawn per expression / mouth / blink.
"""
import math
from functools import lru_cache
from PIL import Image
from assets import P, OL, CS, tint
import cast

DARK = "#1b1b2a"
EXPRS = ("happy", "sad", "cry", "surprised", "laugh")


class Part:
    def __init__(s, img, pivot):
        s.img, s.pv = img, pivot
        s.cache = {}

    def placed(s, ang):
        """Return (rotated image, pivot position inside it)."""
        a = int(round(ang)) % 360
        hit = s.cache.get(a)
        if hit:
            return hit
        w, h = s.img.size
        if a == 0:
            res = (s.img, s.pv)
        else:
            im = s.img.rotate(a, resample=Image.BICUBIC, expand=True)
            r = math.radians(a)
            vx, vy = s.pv[0] - w / 2, s.pv[1] - h / 2
            nx = vx * math.cos(r) + vy * math.sin(r)
            ny = -vx * math.sin(r) + vy * math.cos(r)
            res = (im, (im.size[0] / 2 + nx, im.size[1] / 2 + ny))
        if len(s.cache) > 90:
            s.cache.clear()
        s.cache[a] = res
        return res


def mk(w, h, pivot, fn, tm):
    p = P(w, h, CS)
    fn(p)
    return Part(tint(p.done(), tm), (pivot[0] * CS, pivot[1] * CS))


# ---------------------------------------------------------------- faces
def eyes(p, near, far, expr, blink):
    for i, (x, y, rx, ry) in enumerate((near, far)):
        if expr == "laugh":
            p.arc(x, y + ry * 0.35, rx * 0.95, ry * 0.75, 200, 340, OL, 3)
            continue
        if blink:
            p.arc(x, y - ry * 0.4, rx, ry * 0.6, 25, 155, OL, 3)
            continue
        big = 1.2 if expr == "surprised" else 1.0
        p.e(x, y, rx * big, ry * big, "#ffffff", OL, 2)
        pr = 0.38 if expr == "surprised" else 0.56
        dy = ry * 0.28 if expr in ("sad", "cry") else 1.0
        dx = rx * 0.25
        p.e(x + dx, y + dy, rx * pr, ry * pr * 1.05, DARK, None)
        p.e(x + dx - rx * 0.18, y + dy - ry * 0.25, rx * 0.18, ry * 0.18, "#ffffff", None)
    if expr in ("sad", "cry", "surprised"):
        for i, (x, y, rx, ry) in enumerate((near, far)):
            by = y - ry * 1.6
            inner = 1 if i == 0 else -1
            if expr == "surprised":
                p.arc(x, by - ry * 0.1, rx * 0.9, ry * 0.4, 205, 335, OL, 2.5)
            else:
                p.line([(x - inner * rx * 0.9, by + ry * 0.25), (x + inner * rx * 0.8, by - ry * 0.3)], OL, 2.5)
    if expr == "cry":
        for (x, y, rx, ry) in (near, far):
            p.thick([(x, y + ry * 1.0), (x - 1, y + ry * 2.6)], "#b3e5fc", rx * 0.5, "#4fc3f7", 1.5)


def mouth(p, x, y, expr, lv, sz):
    if expr in ("sad", "cry"):
        if lv == 0:
            p.arc(x, y + sz * 0.55, sz * 0.6, sz * 0.45, 205, 335, OL, 3)
        else:
            p.e(x, y + 1, sz * 0.45, sz * (0.25 + 0.18 * lv), "#7a1f2b", OL, 2.5)
    elif expr == "surprised":
        p.e(x, y, sz * (0.32 + 0.1 * lv), sz * (0.42 + 0.14 * lv), "#7a1f2b", OL, 2.5)
    elif expr == "laugh":
        p.pie(x, y - sz * 0.25, sz * 0.8, sz * (0.75 + 0.15 * lv), 0, 180, "#7a1f2b", OL, 2.5)
        p.e(x, y + sz * 0.32, sz * 0.4, sz * 0.2, "#ff8a9a", None)
    else:
        if lv == 0:
            p.arc(x, y - sz * 0.5, sz * 0.7, sz * 0.6, 30, 150, OL, 3)
        elif lv == 1:
            p.e(x, y, sz * 0.55, sz * 0.4, "#7a1f2b", OL, 2.5)
        else:
            p.e(x, y + 1, sz * 0.7, sz * 0.65, "#7a1f2b", OL, 2.5)
            p.e(x, y + sz * 0.33, sz * 0.42, sz * 0.25, "#ff8a9a", None)


# ---------------------------------------------------------------- colors & accessories
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, f=0.5):
    x, y = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(int(round(p * (1 - f) + q * f)) for p, q in zip(x, y))


def shade(h, f):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in _rgb(h))


def accessory(p, ch, kind, top=None, eyes_=None):
    """Draw the character's accessory if it is `kind`. top = (x, y, size); eyes_ = (near, far) eye boxes."""
    if ch.get("accessory") != kind:
        return
    col = ch.get("acc_color", "#e53935")
    if kind == "cap" and top:
        x, y, r = top
        p.pie(x, y, r, r * 0.9, 180, 360, col)
        p.line([(x - r, y), (x + r, y)], OL, 4)
        p.e(x, y - r * 0.95, r * 0.2, r * 0.2, "#ffd54f")
    elif kind == "glasses" and eyes_:
        (nx, ny, nrx, nry), (fx, fy, frx, fry) = eyes_
        p.arc(nx, ny, nrx * 1.5, nry + 3, 0, 360, col, 2.5)
        p.arc(fx, fy, frx * 1.5, fry + 3, 0, 360, col, 2.5)
        p.line([(nx + nrx * 1.5, fy), (fx - frx * 1.5 + 1, fy)], col, 2.5)
    elif kind == "bow" and top:
        x, y, s = top
        h, c = round(s * 0.72), round(s * 0.36)
        p.poly([(x, y), (x - s, y - h), (x - s, y + h)], col)
        p.poly([(x, y), (x + s, y - h), (x + s, y + h)], col)
        p.e(x, y, c, c, ch.get("acc_color2", mix(col, "#ffffff", 0.25)))
    elif kind == "flower" and top:
        x, y, s = top
        for a in range(0, 360, 60):
            p.e(x + s * 0.55 * math.cos(math.radians(a)), y + s * 0.55 * math.sin(math.radians(a)), s * 0.38, s * 0.38, col, OL, 1.5)
        p.e(x, y, s * 0.32, s * 0.32, "#ffeb3b", OL, 1.5)


# ---------------------------------------------------------------- elephant
def elephant_parts(ch, tm):
    c = ch["colors"]
    AB, AF, AH = c["main"], c["shade"], c["accent"]
    d = {}

    def body(p):
        p.e(90, 67, 85, 62, AB)
        p.e(98, 86, 50, 26, c["light"], None)
    d["body"] = mk(180, 135, (90, 67), body, tm)

    def leg(col):
        def f(p):
            p.rect(5, 2, 39, 66, 15, col)
            p.e(22, 62, 12, 5, "#eef2fa", None)
        return f
    d["legn"] = mk(44, 70, (22, 10), leg(AB), tm)
    d["legf"] = mk(44, 70, (22, 10), leg(AF), tm)

    def tail(p):
        p.line([(6, 6), (20, 32)], OL, 4)
        p.e(21, 35, 5, 6, OL, None)
    d["tail"] = mk(30, 44, (6, 6), tail, tm)

    def ear(p):
        p.e(55, 55, 50, 52, c.get("ear", mix(AB, AF)))
        p.e(50, 56, 32, 36, "#f6b8c6", None)
    d["ear"] = mk(110, 110, (95, 45), ear, tm)

    def earf(p):
        p.e(25, 32, 22, 30, AF)
    d["earf"] = mk(50, 64, (10, 40), earf, tm)
    for i, wd in enumerate((27, 22, 17)):
        d[f"tr{i}"] = mk(44, 54, (22, 10), lambda p, wd=wd: p.thick([(22, 10), (22, 40)], AH, wd), tm)
    return d


def elephant_head(ch, expr, lv, blink, tm):
    def f(p):
        p.e(85, 90, 66, 62, ch["colors"]["accent"])
        accessory(p, ch, "cap", top=(80, 50, 40))
        accessory(p, ch, "bow", top=(72, 36, 16))
        accessory(p, ch, "flower", top=(70, 38, 20))
        p.e(100, 110, 9, 6, "#f7a1b5", None)
        eyes(p, (92, 82, 11, 13), (124, 80, 9, 12), expr, blink)
        accessory(p, ch, "glasses", eyes_=((92, 82, 11, 13), (124, 80, 9, 12)))
        mouth(p, 116, 124, expr, lv, 13)
    return mk(170, 165, (55, 140), f, tm)


ELEPHANT_BONES = [("body", "body", None, (0, -95)),
                  ("lfb", "legf", "body", (-40, 34)), ("lff", "legf", "body", (44, 34)),
                  ("tail", "tail", "body", (-84, -10)),
                  ("lnb", "legn", "body", (-52, 39)), ("lnf", "legn", "body", (32, 39)),
                  ("head", "HEAD", "body", (50, -38)),
                  ("earf", "earf", "head", (83, -82)),
                  ("tr0", "tr0", "head", (87, -40)), ("tr1", "tr1", "tr0", (0, 28)), ("tr2", "tr2", "tr1", (0, 27)),
                  ("ear", "ear", "head", (15, -50))]
ELEPHANT_Z = ["lfb", "lff", "tail", "body", "lnb", "lnf", "earf", "head", "tr2", "tr1", "tr0", "ear"]


# ---------------------------------------------------------------- bird (parrot, crow, myna ...)
def bird_parts(ch, tm):
    c = ch["colors"]
    MG, MDG = c["main"], c["shade"]
    d = {}

    def body(p):
        p.e(40, 55, 32, 45, MG)
        p.e(48, 66, 18, 30, c["light"], None)
    d["body"] = mk(80, 110, (40, 55), body, tm)

    def leg(p):
        p.line([(12, 4), (12, 24)], "#ff9800", 4)
        p.line([(4, 30), (12, 24), (22, 30)], "#ff9800", 3)
    d["leg"] = mk(26, 34, (12, 4), leg, tm)

    def tail(p):
        p.poly([(14, 4), (6, 80), (18, 82), (26, 6)], c.get("tail1", MDG))
        p.poly([(20, 4), (24, 80), (36, 77), (28, 6)], c.get("tail2", MG))
    d["tail"] = mk(42, 86, (20, 6), tail, tm)

    def wing(col):
        def f(p):
            p.poly([(20, 4), (36, 22), (31, 68), (20, 88), (9, 68), (4, 22)], col)
            p.line([(20, 30), (20, 80)], c.get("wingline", shade(MDG, 0.6)), 2)
        return f
    d["wing"] = mk(40, 92, (20, 12), wing(MDG), tm)
    d["wingf"] = mk(40, 92, (20, 12), wing(c.get("wingf", shade(MDG, 0.8))), tm)
    return d


def bird_head(ch, expr, lv, blink, tm):
    c = ch["colors"]

    def f(p):
        p.e(40, 44, 31, 30, c["main"])
        if c.get("collar"):
            p.arc(40, 52, 27, 22, 30, 150, c["collar"], 4)
        accessory(p, ch, "cap", top=(36, 22, 22))
        accessory(p, ch, "bow", top=(26, 18, 12))
        accessory(p, ch, "flower", top=(26, 20, 14))
        eyes(p, (44, 36, 8, 9), (62, 34, 6, 8), expr, blink)
        accessory(p, ch, "glasses", eyes_=((44, 36, 8, 9), (62, 34, 6, 8)))
        gap = [0, 6, 11][lv] + (4 if expr in ("surprised", "laugh") else 0)
        if gap:
            p.poly([(64, 46), (82, 50), (68, 56 + gap)], "#5d1020", None)
        p.poly([(64, 48), (78, 52 + gap), (66, 60 + gap)], c.get("beak2", shade(c["accent"], 0.85)))
        p.poly([(62, 30), (88, 40), (83, 51), (68, 55), (62, 47)], c["accent"])
    return mk(95, 86, (36, 74), f, tm)


BIRD_BONES = [("body", "body", None, (0, -70)),
              ("tail", "tail", "body", (-18, 30)),
              ("wingf", "wingf", "body", (8, -22)),
              ("l1", "leg", "body", (-6, 44)), ("l2", "leg", "body", (8, 44)),
              ("head", "HEAD", "body", (6, -40)),
              ("wing", "wing", "body", (-4, -20))]
BIRD_Z = ["tail", "wingf", "l1", "l2", "body", "head", "wing"]


# ---------------------------------------------------------------- turtle
def turtle_parts(ch, tm):
    c = ch["colors"]
    KS, KF = c["main"], c["shade"]
    d = {}

    def shell(p):
        p.pie(100, 95, 92, 80, 180, 360, c["light"])
        for x, y, rx, ry in ((100, 48, 24, 17), (57, 70, 18, 14), (143, 70, 18, 14), (78, 88, 14, 7), (122, 88, 14, 7)):
            p.e(x, y, rx, ry, c["accent"], c.get("scute_ol", shade(c["light"], 0.6)), 2)
        p.rect(6, 88, 194, 106, 8, "#8d6e63")
    d["body"] = mk(200, 110, (100, 95), shell, tm)
    d["legn"] = mk(40, 46, (20, 8), lambda p: p.e(20, 24, 14, 18, KS), tm)
    d["legf"] = mk(40, 46, (20, 8), lambda p: p.e(20, 24, 14, 18, KF), tm)
    d["tail"] = mk(34, 22, (30, 11), lambda p: p.poly([(30, 6), (4, 11), (30, 16)], KS), tm)
    d["neck"] = mk(58, 34, (6, 17), lambda p: p.e(29, 17, 26, 13, KS), tm)
    return d


def turtle_head(ch, expr, lv, blink, tm):
    def f(p):
        p.e(48, 44, 36, 33, ch["colors"]["main"])
        accessory(p, ch, "cap", top=(44, 22, 24))
        accessory(p, ch, "bow", top=(32, 16, 12))
        accessory(p, ch, "flower", top=(32, 18, 14))
        eyes(p, (48, 34, 8, 9), (70, 33, 6, 8), expr, blink)
        accessory(p, ch, "glasses", eyes_=((48, 34, 8, 9), (70, 33, 6, 8)))
        p.e(58, 52, 5, 3, "#f48fb1", None)
        mouth(p, 70, 58, expr, lv, 11)
    return mk(96, 90, (12, 58), f, tm)


TURTLE_BONES = [("body", "body", None, (0, -40)),
                ("lfb", "legf", "body", (-45, 8)), ("lff", "legf", "body", (55, 8)),
                ("tail", "tail", "body", (-90, 2)),
                ("neck", "neck", "body", (78, -2)),
                ("head", "HEAD", "neck", (46, 0)),
                ("lnb", "legn", "body", (-58, 13)), ("lnf", "legn", "body", (42, 13))]
TURTLE_Z = ["lfb", "lff", "tail", "neck", "body", "head", "lnb", "lnf"]


# ---------------------------------------------------------------- squirrel & rabbit (same skeleton)
def small_parts(ch, tm, rabbit=False):
    c = ch["colors"]
    CB, CBF, CC, CT = c["main"], c["shade"], c["light"], c["accent"]
    d = {}

    def body(p):
        p.e(45, 55, 34, 46, CB)
        p.e(54, 63, 18, 32, CC, None)
        if not rabbit:
            p.line([(19, 30), (15, 82)], CC, 3)
            p.line([(25, 22), (21, 86)], "#6d4c41", 2)
    d["body"] = mk(90, 110, (45, 95), body, tm)

    def leg(col):
        def f(p):
            p.e(18, 14, 14, 13, col)
            p.e(26 + (3 if rabbit else 0), 32, 17 + (4 if rabbit else 0), 7, col)
        return f
    lw = 52 if rabbit else 46
    d["legn"] = mk(lw, 42, (16, 8), leg(CB), tm)
    d["legf"] = mk(lw, 42, (16, 8), leg(CBF), tm)

    if rabbit:
        def tail(p):
            p.e(22, 22, 16, 15, CC)
        d["tail"] = mk(44, 44, (30, 26), tail, tm)
    else:
        def tail(p):
            pts = [(90, 148), (58, 132), (36, 104), (30, 70), (40, 40), (62, 22), (84, 20)]
            rs = [14, 20, 24, 26, 24, 20, 14]
            for (x, y), r in zip(pts, rs):
                p.e(x, y, r + 3, r + 3, OL, None)
            for (x, y), r in zip(pts, rs):
                p.e(x, y, r, r, CT, None)
            p.e(84, 20, 9, 8, "#d7ccc8", None)
        d["tail"] = mk(112, 168, (88, 146), tail, tm)

    def arm(col):
        def f(p):
            p.thick([(12, 6), (12, 34)], col, 12)
            p.e(12, 40, 8, 7, col)
        return f
    d["armn"] = mk(24, 50, (12, 6), arm(CB), tm)
    d["armf"] = mk(24, 50, (12, 6), arm(CBF), tm)
    return d


def squirrel_parts(ch, tm):
    return small_parts(ch, tm)


def rabbit_parts(ch, tm):
    return small_parts(ch, tm, rabbit=True)


def squirrel_head(ch, expr, lv, blink, tm):
    c = ch["colors"]
    CB, CBF, CC = c["main"], c["shade"], c["light"]

    def f(p):
        p.e(62, 16, 9, 13, CBF)
        p.e(30, 22, 11, 15, CB)
        p.e(30, 24, 5, 8, "#f8bbd0", None)
        p.e(48, 52, 36, 32, CB)
        p.e(72, 64, 18, 13, CC, None)
        p.e(88, 58, 5, 4, "#3e2723", None)
        p.e(56, 68, 6, 4, "#f8bbd0", None)
        eyes(p, (50, 46, 9, 11), (74, 44, 7, 10), expr, blink)
        accessory(p, ch, "glasses", eyes_=((50, 46, 9, 11), (74, 44, 7, 10)))
        mouth(p, 77, 74, expr, lv, 8)
        accessory(p, ch, "bow", top=(40, 22, 14))
        accessory(p, ch, "cap", top=(46, 30, 26))
        accessory(p, ch, "flower", top=(44, 22, 15))
    return mk(100, 92, (40, 84), f, tm)


def rabbit_head(ch, expr, lv, blink, tm):
    c = ch["colors"]
    CB, CBF, CC = c["main"], c["shade"], c["light"]

    def f(p):
        p.e(60, 30, 9, 28, CBF)
        p.e(36, 32, 11, 31, CB)
        p.e(36, 35, 5, 21, c["accent"], None)
        p.e(48, 90, 36, 32, CB)
        p.e(72, 102, 18, 13, CC, None)
        p.e(88, 96, 5, 4, "#f06292", None)
        p.e(56, 106, 6, 4, "#f8bbd0", None)
        eyes(p, (50, 84, 9, 11), (74, 82, 7, 10), expr, blink)
        accessory(p, ch, "glasses", eyes_=((50, 84, 9, 11), (74, 82, 7, 10)))
        mouth(p, 77, 112, expr, lv, 8)
        accessory(p, ch, "bow", top=(48, 60, 13))
        accessory(p, ch, "cap", top=(52, 68, 24))
        accessory(p, ch, "flower", top=(48, 60, 14))
    return mk(100, 130, (40, 122), f, tm)


SMALL_BONES = [("body", "body", None, (0, -30)),
               ("armf", "armf", "body", (22, -58)),
               ("legf", "legf", "body", (-6, -8)),
               ("tail", "tail", "body", (-26, -8)),
               ("legn", "legn", "body", (8, -5)),
               ("head", "HEAD", "body", (8, -88)),
               ("armn", "armn", "body", (10, -55))]
SMALL_Z = ["armf", "legf", "tail", "body", "legn", "head", "armn"]

# ---------------------------------------------------------------- human (child / adult / elder)
SKIRTS = {"mundu": 1.0, "mundu_shirt": 1.0, "saree": 1.0, "pavada": 0.92, "frock": 0.55, "uniform_girl": 0.5, "kurta": 0.45}


def human_dims(ch):
    return cast.AGE[ch["look"]["age"]]


def human_parts(ch, tm):
    lk, c, dm = ch["look"], ch["colors"], human_dims(ch)
    skin, top, bot = c["skin"], c["top"], c["bottom"]
    outfit, ex = lk["outfit"], lk["extras"]
    leg, tor, tw, arm = dm["leg"], dm["torso"], dm["tw"], dm["arm"]
    lw = 15 if lk["age"] != "child" else 12
    far = lambda col: shade(col, 0.85)
    bare = outfit == "mundu"                     # traditional: no shirt, towel on the shoulder
    sleeve = {"saree": 0.3, "kurta": 0.85, "shirt_pants": 0.4, "mundu_shirt": 0.4}.get(outfit, 0.35)
    if outfit == "uniform_boy" or outfit == "uniform_girl":
        top_col = "#f5f5f5" if outfit == "uniform_boy" else "#f5f5f5"
    else:
        top_col = top
    d = {}

    def body(p):
        w, h = tw + 24, tor + 24
        cx = w / 2
        col = skin if bare else top_col
        p.rect(cx - tw / 2, 12, cx + tw / 2, tor + 14, tw * 0.38, col)
        p.e(cx + 2, 10, 8, 8, skin, None)
        if bare:
            p.arc(cx + 4, 34, 10, 6, 20, 160, shade(skin, 0.8), 2)
        elif outfit == "saree":
            p.poly([(cx + tw / 2 - 4, 16), (cx + tw / 2 + 2, 30), (cx - tw / 2 + 2, tor + 12), (cx - tw / 2, tor - 8)], bot, OL, 2)
            p.line([(cx + tw / 2 - 2, 22), (cx - tw / 2 + 3, tor + 4)], "#d4a63a", 3)
        elif outfit.startswith("uniform"):
            p.poly([(cx - 8, 14), (cx + 2, 28), (cx + 12, 14)], top_col, OL, 2)
            p.rect(cx - 2, 26, cx + 6, tor * 0.75, 2, bot, None) if outfit == "uniform_boy" else None
        else:
            p.poly([(cx - 8, 14), (cx + 2, 26), (cx + 12, 14)], shade(col, 0.9), OL, 2)
            for k in range(3):
                p.e(cx + 2, 34 + k * (tor - 30) / 3, 2.2, 2.2, shade(col, 0.6), None)
        if "towel" in ex or bare and lk["age"] == "elder":
            p.thick([(cx - tw / 2 + 4, 14), (cx + 2, 20), (cx + tw / 2 - 2, 52)], "#f5ecd7", 9, OL, 2)
            p.line([(cx + tw / 2 - 6, 46), (cx + tw / 2 - 1, 56)], "#d4a63a", 2)
        d["_bw"] = (w, h)
    w, h = tw + 24, tor + 24
    d["body"] = mk(w, h, (w / 2, tor + 10), body, tm)

    def legimg(col_pants, near):
        def f(p):
            x = 16
            sk = skin if near else far(skin)
            if outfit == "shirt_pants":
                p.thick([(x, 6), (x, leg - 8)], col_pants if near else far(col_pants), lw + 2)
            elif outfit == "uniform_boy":
                p.thick([(x, 6), (x, leg - 8)], sk, lw - 2)
                p.rect(x - lw / 2 - 2, 2, x + lw / 2 + 2, leg * 0.45, 4, col_pants if near else far(col_pants))
            else:
                p.thick([(x, 6), (x, leg - 8)], sk, lw - 2)
            p.e(x + 6, leg - 4, lw * 0.75, 6, "#5d4037" if lk["age"] != "elder" else sk)
        return f
    d["legn"] = mk(40, leg + 12, (16, 6), legimg(bot, True), tm)
    d["legf"] = mk(40, leg + 12, (16, 6), legimg(bot, False), tm)

    if outfit in SKIRTS:
        ln = leg * SKIRTS[outfit]
        col = {"mundu": "#fafafa", "mundu_shirt": "#fafafa"}.get(outfit, bot)
        sw = tw + (14 if ln > leg * 0.8 else 26)

        def skirt(p):
            cx = sw / 2 + 4
            p.poly([(cx - tw / 2 + 2, 4), (cx + tw / 2 - 2, 4), (cx + sw / 2, ln), (cx - sw / 2, ln)], col)
            if outfit in ("mundu", "mundu_shirt", "saree"):
                p.line([(cx - sw / 2 + 3, ln - 7), (cx + sw / 2 - 3, ln - 7)], "#d4a63a", 4)
                p.line([(cx + 6, 8), (cx + 10, ln - 2)], shade(col, 0.85), 2)
            if outfit == "saree":
                for k in (-10, 0, 10):
                    p.line([(cx + k, ln * 0.45), (cx + k * 1.3, ln - 10)], shade(col, 0.8), 2)
            if outfit in ("pavada", "frock", "uniform_girl"):
                p.line([(cx - sw / 2 + 4, ln - 6), (cx + sw / 2 - 4, ln - 6)], "#d4a63a" if outfit == "pavada" else shade(col, 0.7), 3)
        d["skirt"] = mk(sw + 8, ln + 6, (sw / 2 + 4, 4), skirt, tm)
    else:
        d["skirt"] = mk(4, 4, (2, 2), lambda p: None, tm)

    def armimg(near, stick):
        def f(p):
            x = 14
            sk = skin if near else far(skin)
            p.thick([(x, 6), (x, arm - 10)], sk, lw - 3)
            if not bare:
                sc = top_col if near else far(top_col)
                p.rect(x - lw / 2 - 1, 0, x + lw / 2 + 1, arm * sleeve, 5, sc)
            p.e(x + 1, arm - 6, lw * 0.55, lw * 0.6, sk)
            if stick:
                ground = leg + tor - 12 - arm
                p.thick([(x + 5, arm - 18), (x + 5, arm + ground)], "#8d6e63", 6, OL, 2)
                p.arc(x - 2, arm - 18, 7, 7, 180, 360, "#8d6e63", 5)
        return f
    stick = "stick" in ex
    extra = int(leg + tor - arm) if stick else 0
    d["armn"] = mk(34, arm + 8 + extra, (14, 6), armimg(True, stick), tm)
    d["armf"] = mk(34, arm + 8, (14, 6), armimg(False, False), tm)
    d.pop("_bw", None)
    return d


def human_head(ch, expr, lv, blink, tm):
    lk, c = ch["look"], ch["colors"]
    skin, hc, ex = c["skin"], c["hair"], lk["extras"]
    elder, child, fem = lk["age"] == "elder", lk["age"] == "child", lk["gender"] == "female"
    style = lk["hair"]

    def f(p):
        if style in ("long", "plait"):
            p.e(40, 80, 30, 40 if style == "long" else 30, hc)
        if style == "plait":
            p.thick([(30, 92), (26, 126)], hc, 12)
            p.e(26, 128, 6, 5, c["top"], None)
        p.rect(50, 92, 64, 112, 4, skin)
        p.e(56, 68, 33, 36, skin)
        # hair on top
        if style == "bald":
            p.e(32, 70, 9, 15, hc, None)
            p.e(62, 40, 9, 4, (255, 255, 255, 110), None)
        else:
            p.pie(55, 56, 35, 32, 180, 360, hc)
            p.e(34, 60, 13, 19, hc, None)
            if style == "curly":
                for k in range(7):
                    a = math.radians(190 + k * 25)
                    p.e(55 + 32 * math.cos(a), 54 + 30 * math.sin(a), 9, 9, hc, None)
            if style == "bun":
                p.e(26, 38, 14, 13, hc)
            if "jasmine" in ex:
                for k in range(6):
                    p.e(24 + k * 2, 50 + k * 7, 4, 4, "#ffffff", "#bdbdbd", 1)
        p.e(36, 74, 6, 9, skin)
        if "wrinkles" in ex or elder:
            for k in (0, 6):
                p.arc(70, 60 + k, 9, 4, 200, 340, shade(skin, 0.75), 1.5)
        if elder or "glasses" in ex:
            for (x, y) in ((64, 66), (82, 64)):
                p.line([(x - 6, y - 10), (x + 5, y - 11)], hc if elder else shade(hc, 1.0), 2.5)
        eyes(p, (64, 72, 6.5, 7.5), (82, 70, 5, 7), expr, blink)
        accessory(p, ch, "glasses", eyes_=((64, 72, 6.5, 7.5), (82, 70, 5, 7)))
        p.line([(85, 74), (89, 81), (85, 83)], shade(skin, 0.6), 2.5)
        p.e(70, 86, 5, 3, "#f3a3a3", None)
        if "beard" in ex:
            p.pie(58, 78, 31, 27, 10, 170, mix(hc, skin, 0.15), None)
        if "mustache" in ex:
            p.e(79, 88, 7, 3.6, hc, OL, 1)
            p.e(88, 87.5, 5, 3.2, hc, OL, 1)
        mouth(p, 82, 95 if "mustache" in ex else 92, expr, lv, 6 if child else 7)
        if "bindi" in ex:
            p.e(78, 60, 2.8, 2.8, "#c62828", None)
        if "cap" in ex:
            ch2 = dict(ch, accessory="cap", acc_color=c["top"])
            accessory(p, ch2, "cap", top=(54, 40, 30))
    return mk(120, 136, (56, 110), f, tm)


def human_bones(ch):
    dm = human_dims(ch)
    leg, tor = dm["leg"], dm["torso"]
    return [("body", "body", None, (0, -leg)),
            ("armf", "armf", "body", (9, -tor + 8)),
            ("legf", "legf", "body", (6, -6)),
            ("legn", "legn", "body", (-4, -4)),
            ("skirt", "skirt", "body", (0, -8)),
            ("head", "HEAD", "body", (2, -tor + 4)),
            ("armn", "armn", "body", (-5, -tor + 10))]


HUMAN_Z = ["armf", "legf", "legn", "skirt", "body", "head", "armn"]

RIGS = {
    "elephant": (elephant_parts, elephant_head, ELEPHANT_BONES, ELEPHANT_Z),
    "bird": (bird_parts, bird_head, BIRD_BONES, BIRD_Z),
    "turtle": (turtle_parts, turtle_head, TURTLE_BONES, TURTLE_Z),
    "squirrel": (squirrel_parts, squirrel_head, SMALL_BONES, SMALL_Z),
    "rabbit": (rabbit_parts, rabbit_head, SMALL_BONES, SMALL_Z),
    "human": (human_parts, human_head, human_bones, HUMAN_Z),
}

CW, CH, OX, OY = 600, 480, 300, 420   # local canvas; OX,OY = feet position


@lru_cache(None)
def parts(c, tm):
    return RIGS[cast.RIG[c]][0](cast.CHARS[c], tm)


@lru_cache(None)
def head(c, expr, lv, blink, tm):
    return RIGS[cast.RIG[c]][1](cast.CHARS[c], expr, lv, blink, tm)


cast.ON_ACTIVATE += [parts.cache_clear, head.cache_clear]


def render(c, pose, tm):
    """Compose a posed character onto a transparent canvas (facing right)."""
    _, _, bones, z = RIGS[cast.RIG[c]]
    if callable(bones):
        bones = bones(cast.CHARS[c])
    pp = parts(c, tm)
    hd = head(c, pose.get("expr", "happy"), pose.get("mouth", 0), pose.get("blink", False), tm)
    pos, ang = {}, {}
    for name, pk, parent, att in bones:
        ax = (att[0] + pose.get(name + "_dx", 0)) * CS
        ay = (att[1] + pose.get(name + "_dy", 0)) * CS
        if parent is None:
            pos[name] = (OX + ax, OY + ay)
            ang[name] = pose.get(name, 0)
        else:
            pa = ang[parent]
            r = math.radians(pa)
            px, py = pos[parent]
            pos[name] = (px + ax * math.cos(r) + ay * math.sin(r), py - ax * math.sin(r) + ay * math.cos(r))
            ang[name] = pa + pose.get(name, 0)
    canvas = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    lookup = {b[0]: b[1] for b in bones}
    for name in z:
        part = hd if lookup[name] == "HEAD" else pp[lookup[name]]
        im, (pvx, pvy) = part.placed(ang[name])
        x, y = pos[name]
        canvas.paste(im, (int(round(x - pvx)), int(round(y - pvy))), im)
    return canvas
