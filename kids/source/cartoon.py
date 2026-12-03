# -*- coding: utf-8 -*-
"""പച്ചക്കാട്ടിലെ കൂട്ടുകാർ — animated Malayalam cartoon generator (rigged puppets).

Usage:  python3 cartoon.py                          -> renders all 10 original episodes into /root/kids
        python3 cartoon.py 3 5                      -> renders only episodes 3 and 5
        python3 cartoon.py --series ../series/NAME  -> renders a generated series (see make_series.py)
        python3 cartoon.py --series ../series/NAME 2

Stage directions in episodes.py ("a" per character, "pm" for props):
  walk X | run X | enter [X] [L|R] | exit [L|R] | fly X [ALT] | land | swim X [ALT]
  look L|R|<character code> | ride <code> [XOFF] [ALT]     (fly: birds only, swim: turtles only)
  jump hop dance wave point think nod shake kick happy sad cry scared surprised laugh
  props: roll X | arc X [ALT] | carry A | place X | break | hide
  Append @SECONDS to delay any command within the line, e.g. "exit L@2".
"""
import os, sys, math, subprocess
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw

from assets import (W, H, FPS, GY, PHASE, CS, CACHE, P, grade, flashes,
                    background, overlay_fx, prop_img, trash_layer, subtitle, logo, panel_title, panel_end,
                    build_timeline, mix_audio, shadow)
import cast
from cast import XPOS as HOME, ALT0, SPEED, STRIDE, HEIGHT, SHADOW_W, CARRY, RIG, flies, swims
import rigs

SWIM = 170
TIMED = {"jump": 0.75, "nod": 1.4, "shake": 1.2, "kick": 0.7}
EXPR_OF = {"sad": "sad", "cry": "cry", "scared": "surprised", "surprised": "surprised", "laugh": "laugh",
           "happy": "happy", "dance": "happy", "hop": "happy"}


def smooth(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


# ---------------------------------------------------------------- actors
class Actor:
    def __init__(s, c):
        s.c = c
        s.reset(False)

    def reset(s, present):
        s.x, s.alt = HOME[s.c], ALT0[s.c]
        s.face = 1 if s.x < W / 2 else -1
        s.present, s.loco, s.acts, s.look, s.ride = present, None, [], None, None
        s.phase, s.moving, s.kind = 0.0, False, "walk"

    def go(s, t, x1, a1, speed, kind, exit_=False):
        dur = max(0.4, math.hypot(x1 - s.x, a1 - s.alt) / speed)
        s.loco = dict(x0=s.x, x1=x1, a0=s.alt, a1=a1, t0=t, t1=t + dur, kind=kind, exit=exit_)

    def update(s, t):
        s.moving = False
        if s.loco:
            L = s.loco
            u = min(1.0, (t - L["t0"]) / (L["t1"] - L["t0"]))
            e = smooth(u) if L["kind"] != "walk" else (0.5 * u + 0.5 * smooth(u))
            nx = L["x0"] + (L["x1"] - L["x0"]) * e
            na = L["a0"] + (L["a1"] - L["a0"]) * e
            d = abs(nx - s.x) + abs(na - s.alt)
            s.phase += d / STRIDE[s.c] * math.pi
            if abs(L["x1"] - L["x0"]) > 2:
                s.face = 1 if L["x1"] > L["x0"] else -1
            s.x, s.alt, s.kind = nx, na, L["kind"]
            s.moving = d > 0.05 or u < 1
            if u >= 1:
                if L["exit"]:
                    s.present = False
                s.loco = None
        if s.ride:
            host, xo, alt, t0, x0, a0 = s.ride
            tx, ta = host.x + xo * host.face, host.alt + alt
            u = min(1.0, (t - t0) / 0.6)
            e = smooth(u)
            s.x = x0 + (tx - x0) * e
            s.alt = a0 + (ta - a0) * e + 120 * math.sin(math.pi * u)
            s.moving = u < 1
            if u >= 1:
                s.face = host.face
            elif abs(tx - x0) > 2:
                s.face = 1 if tx > x0 else -1

    def active(s, t):
        return [a for a in s.acts if a["t0"] <= t < a["t1"]]


def do_cmd(a, cmd, args, t, seg_end, actors):
    c = a.c
    fly = flies(c)
    if cmd == "fly" and not fly:
        cmd, args = "walk", args[:1]
    if cmd == "swim" and not swims(c):
        cmd, args = "walk", args[:1]
    if cmd == "land" and not fly:
        return
    if cmd in ("walk", "run"):
        a.go(t, float(args[0]) * W, a.alt if fly else 0, SPEED[c][cmd == "run"], "fly" if fly else "walk")
    elif cmd == "enter":
        nums_ = [x for x in args if x.upper() not in ("L", "R")]
        sides = [x.upper() for x in args if x.upper() in ("L", "R")]
        x = float(nums_[0]) * W if nums_ else HOME[c]
        side = sides[0] if sides else ("L" if x < W / 2 else "R")
        a.x, a.alt, a.present = (-240 if side == "L" else W + 240), ALT0[c], True
        a.go(t, x, a.alt, SPEED[c][1], "fly" if fly else "walk")
    elif cmd == "exit":
        side = args[0] if args else ("L" if a.x < W / 2 else "R")
        a.go(t, -280 if side == "L" else W + 280, a.alt, SPEED[c][1], "fly" if fly else "walk", exit_=True)
    elif cmd == "fly":
        a.go(t, float(args[0]) * W, float(args[1]) if len(args) > 1 else ALT0[c], SPEED[c][0], "fly")
    elif cmd == "land":
        a.go(t, a.x, 0, 140, "fly")
    elif cmd == "swim":
        a.go(t, float(args[0]) * W, float(args[1]) if len(args) > 1 else 110, SWIM, "swim")
    elif cmd == "look":
        a.look = args[0]
    elif cmd == "ride":
        a.loco = None
        a.ride = (actors[args[0]], float(args[1]) if len(args) > 1 else 0, float(args[2]) if len(args) > 2 else 300,
                  t, a.x, a.alt)
    elif cmd == "unride":
        a.ride = None
        a.alt = 0
    else:
        a.acts.append(dict(k=cmd, t0=t, t1=t + TIMED[cmd] if cmd in TIMED else seg_end))


def gesture(c, kind, t, p):
    s = math.sin
    r = RIG[c]
    if r == "elephant":
        if kind == "wave":
            p.update(tr0=100 + 20 * s(t * 6), tr1=35, tr2=40)
        elif kind == "point":
            p.update(tr0=80, tr1=10, tr2=5)
        elif kind == "think":
            p.update(tr0=60, tr1=60, tr2=55, head=6)
        elif kind == "happy":
            p.update(tr0=95 + 8 * s(t * 3), tr1=35, tr2=35)
    elif r == "bird":
        if kind == "wave":
            p.update(wing=-110 + 35 * s(t * 10))
        elif kind == "point":
            p.update(wing=-95)
        elif kind == "think":
            p.update(head=12)
    elif r == "turtle":
        if kind == "wave":
            p.update(lnf=70 + 20 * s(t * 7))
        elif kind == "point":
            p.update(lnf=75, neck=22)
        elif kind == "think":
            p.update(head=10, neck=22)
    else:
        if kind == "wave":
            p.update(armn=150 + 25 * s(t * 8))
        elif kind == "point":
            p.update(armn=95)
        elif kind == "think":
            p.update(armn=160, head=8)
        elif kind == "happy":
            p.update(armn=130, armf=120)


def pose_for(a, t, speaking, lv, auto_expr):
    """Return (pose dict, dx, dy, sx, sy) for actor a at time t."""
    c, ph, s = a.c, PHASE[a.c], math.sin
    r = RIG[c]
    acts = a.active(t)
    kinds = {x["k"]: x for x in acts}
    expr = auto_expr if speaking else "happy"
    for x in sorted(acts, key=lambda x: x["t0"]):
        if x["k"] in EXPR_OF and not (speaking and auto_expr != "happy" and x["k"] in ("happy", "dance", "hop")):
            expr = EXPR_OF[x["k"]]
    talk = speaking and lv > 0
    p = dict(expr=expr, mouth=lv if speaking else 0, blink=((t + ph * 1.7) % 3.4) < 0.13)
    dx = dy = 0.0
    sx = sy = 1.0
    walking = a.moving and a.kind == "walk"
    wp = s(a.phase)
    swimming = swims(c) and a.alt > 20

    if r == "elephant":
        p.update(body=0, head=2 * s(t * 1.3), ear=5 * s(t * 1.6), tr0=12 + 6 * s(t * 1.1),
                 tr1=14 + 6 * s(t * 1.1 + .6), tr2=18 + 8 * s(t * 1.1 + 1.2), tail=18 * s(t * 3))
        dy += 1.5 * s(t * 2)
        if walking:
            L = 24 * wp
            p.update(lnf=L, lfb=L, lnb=-L, lff=-L)
            dy += 4 * abs(wp)
            p["head"] += 3 * s(2 * a.phase)
            p["ear"] += 8 * wp
        if talk:
            p["head"] += 3 * lv * s(t * 8)
            p["tr0"] += 10 * s(t * 4)
    elif r == "bird":
        p.update(body=0, head=3 * s(t * 1.7), tail=-30 + 5 * s(t * 2), wing=-12, wingf=-10)
        if a.alt + 0.1 > 5:
            fq = 9 if a.moving else 5.5
            w = (s(2 * math.pi * fq * t) + 1) / 2
            p.update(wing=-35 - 115 * w, wingf=-30 - 105 * w, l1=-65, l2=-65, body=-12 if a.moving else -4)
            dy += 8 * s(t * 2.5)
        if talk:
            p["head"] += 4 * lv * s(t * 9)
    elif r == "turtle":
        p.update(body=0, neck=10 + 3 * s(t * 1.2), head=-5 + 2 * s(t * 1.5), tail=5 * s(t * 2))
        if walking or swimming:
            L = 28 * wp if walking else 35 * s(t * 7)
            p.update(lnf=L, lfb=L, lnb=-L, lff=-L)
            p["body"] = 2 * s(2 * a.phase)
            p["neck"] += 4 * wp
        if talk:
            p["head"] += 4 * lv * s(t * 8)
            p["neck"] += 3 * lv * s(t * 4)
    elif r == "human":
        lk = cast.CHARS[c]["look"]
        lean = cast.AGE[lk["age"]]["lean"]
        stick = "stick" in lk["extras"]
        p.update(body=lean + 1.2 * s(t * 1.4), head=2 * s(t * 1.2 + 1), armn=(2 if stick else 4) + 3 * s(t * 1.8),
                 armf=-3 + 3 * s(t * 1.8 + 1), legn=0, legf=0, skirt=0)
        if walking:
            L = (16 if lk["age"] == "elder" else 24) * wp
            p.update(legn=L, legf=-L, armf=16 * wp, skirt=2 * wp)
            if not stick:
                p["armn"] = -16 * wp
            dy += 3 * abs(s(a.phase))
        if talk:
            p["head"] += 3 * lv * s(t * 8)
            if not stick:
                p["armn"] = 25 + 20 * s(t * 3)
    else:
        p.update(body=2 * s(t * 1.5), head=3 * s(t * 1.3 + 1), tail=6 * s(t * 2.2), armn=10 + 5 * s(t * 2), armf=15)
        if walking:
            dy += 30 * abs(wp)
            p.update(legn=-25 * abs(wp), legf=25 * abs(wp), body=-8, tail=-12 * wp)
        if talk:
            p["head"] += 4 * lv * s(t * 9)
            p["armn"] = 40 + 30 * s(t * 3)
        if a.ride:
            p.update(legn=55, legf=50)

    dy0 = dy
    for k, x in kinds.items():
        tt = t - x["t0"]
        if k in ("wave", "point", "think", "happy"):
            gesture(c, k, t, p)
        elif k == "jump":
            u = tt / TIMED["jump"]
            if u < 0.18:
                sy = 1 - 0.16 * s(math.pi * u / 0.18)
            elif u < 0.85:
                v = (u - 0.18) / 0.67
                dy += 110 * s(math.pi * v)
                sy = 1 + 0.08 * s(math.pi * v)
            else:
                sy = 1 - 0.12 * s(math.pi * (u - 0.85) / 0.15)
        elif k in ("hop", "dance"):
            per = 0.55 if k == "hop" else 0.5
            v = (tt % per) / per
            dy += (40 if k == "hop" else 24) * s(math.pi * v)
            sy = 1 + 0.05 * s(math.pi * v)
            if k == "dance":
                p["body"] = p.get("body", 0) + 10 * s(2 * math.pi * tt / 1.0)
                gesture(c, "wave", t, p)
                if r == "bird" and a.alt > 5:
                    dx += 40 * s(tt * 3)
                    dy += 25 * math.cos(tt * 3)
        elif k in ("sad", "cry"):
            p["head"] = p.get("head", 0) - 14
            dy -= 2
            if r == "elephant":
                p.update(tr0=4, tr1=0, tr2=-4, ear=-12)
            elif r == "turtle":
                p["neck"] = -12
            elif r in ("squirrel", "rabbit", "human"):
                p.update(tail=14, armn=-5)
            if k == "cry":
                dy += 1.5 * s(t * 14)
        elif k == "scared":
            dx += 2.5 * s(t * 45)
            if r == "turtle":
                p["neck_dx"] = -32
            elif r == "elephant":
                p["ear"] = 15
            elif r in ("squirrel", "rabbit", "human"):
                p.update(tail=-10, armn=120, armf=110)
        elif k == "surprised":
            if tt < 0.45:
                dy += 30 * s(math.pi * tt / 0.45)
        elif k == "laugh":
            dy += abs(s(t * 10)) * 5
            p["head"] = p.get("head", 0) + 10
        elif k == "nod":
            p["head"] = p.get("head", 0) - 12 * abs(s(tt * 6))
        elif k == "shake":
            p["head"] = p.get("head", 0) + 9 * s(tt * 14)
        elif k == "kick" and r == "elephant":
            u = tt / TIMED["kick"]
            p["lnf"] = 60 * s(math.pi * u)
            p["body"] = -5 * s(math.pi * u)
        elif k == "kick" and r == "human":
            p["legn"] = 55 * s(math.pi * tt / TIMED["kick"])
    if r == "human":
        if "stick" in cast.CHARS[c]["look"]["extras"] and abs(p.get("armn", 0)) > 12:
            p["armf"], p["armn"] = p["armn"], 2      # the stick stays down: gesture with the other hand
        f = {"elder": 0.25, "adult": 0.5}.get(cast.CHARS[c]["look"]["age"], 0.8)
        dy = dy0 + (dy - dy0) * f
        sy = 1 + (sy - 1) * f
    return p, dx, dy, sx, sy


def auto_expr(text):
    if "ഹ ഹ" in text:
        return "laugh"
    if "അയ്യോ" in text or "അയ്യേ" in text:
        return "surprised"
    if "ക്ഷമിക്കണം" in text or "സങ്കട" in text:
        return "sad"
    return "happy"


# ---------------------------------------------------------------- props
class Prop:
    def __init__(s, name, t):
        s.name, s.x, s.alt, s.ang, s.t_pop = name, 585.0, 0.0, 0.0, t
        s.mot, s.carrier, s.visible = None, None, True

    def cmd(s, cmd, args, t, actors):
        if cmd == "roll":
            x1 = float(args[0]) * W
            s.mot = dict(k="roll", x0=s.x, x1=x1, t0=t, t1=t + max(1.0, abs(x1 - s.x) / 380))
        elif cmd == "arc":
            x1 = float(args[0]) * W
            s.carrier = None
            s.mot = dict(k="arc", x0=s.x, x1=x1, a0=s.alt, a1=float(args[1]) if len(args) > 1 else 0, t0=t, t1=t + 1.1)
        elif cmd == "carry":
            s.carrier = actors[args[0]]
            if s.name == "ballwater":
                s.name = "ball"
        elif cmd == "place":
            s.carrier, s.x, s.alt, s.ang = None, float(args[0]) * W, 0, 0
            if s.name == "ballwater":
                s.name = "ball"
        elif cmd == "break":
            s.mot = dict(k="break", t0=t, t1=t + 0.35)
        elif cmd == "hide":
            s.visible = False

    def update(s, t):
        if s.carrier:
            xo, alt, _ = CARRY[s.carrier.c]
            s.x, s.alt = s.carrier.x + xo * s.carrier.face, s.carrier.alt + alt
        m = s.mot
        if not m:
            return
        u = min(1.0, (t - m["t0"]) / (m["t1"] - m["t0"]))
        if m["k"] == "roll":
            s.x = m["x0"] + (m["x1"] - m["x0"]) * smooth(u)
            s.ang = -(s.x - m["x0"]) / 40 * 57.3
        elif m["k"] == "arc":
            s.x = m["x0"] + (m["x1"] - m["x0"]) * u
            s.alt = m["a0"] + (m["a1"] - m["a0"]) * u + 200 * math.sin(math.pi * u)
            s.ang = -500 * u
        elif m["k"] == "break":
            s.ang = -90 * u
            if u >= 1:
                s.name, s.ang = "brokenpot", 0
        if u >= 1:
            s.mot = None

    def draw(s, frame, t, tm):
        if not s.visible:
            return
        if s.name == "trash":
            lay = trash_layer(tm)
            frame.paste(lay, (0, 410 + int(math.sin(t * 1.5) * 3)), lay)
            return
        if s.name == "ballwater":
            b = prop_img("ball", tm).resize((60, 60), Image.LANCZOS)
            s.x = 585 + math.sin(t * 0.8) * 120
            frame.paste(b, (int(s.x - 30), int(470 + math.sin(t * 3) * 6)), b)
            return
        img = prop_img(s.name, tm)
        u = (t - s.t_pop) / 0.35
        sc = 1.0 if u >= 1 else max(0.05, 0.2 + 0.8 * u + 0.2 * math.sin(math.pi * u))
        if s.carrier and s.name == "ball":
            sc *= 0.75
        if abs(sc - 1) > 0.01:
            img = img.resize((max(1, int(img.width * sc)), max(1, int(img.height * sc))), Image.BILINEAR)
        w, h = img.size
        cx, cy = s.x, GY + 8 - s.alt - h / 2
        if abs(s.ang) > 0.5:
            img = img.rotate(s.ang, resample=Image.BICUBIC, expand=True)
        frame.paste(img, (int(cx - img.width / 2), int(cy - img.height / 2)), img)


# ---------------------------------------------------------------- effects
_cache = {}


def water_mask():
    if "w" not in _cache:
        x = np.linspace(-1, 1, 340)
        y = np.linspace(0, 1, 70)
        ax = np.clip((1 - np.abs(x)) * 4, 0, 1)
        ay = np.clip(y * 6, 0, 1)
        _cache["w"] = Image.fromarray((np.outer(ay, ax) * 235).astype(np.uint8), "L")
    return _cache["w"]


def fish_img():
    if "f" not in _cache:
        p = P(60, 34)
        p.e(26, 17, 20, 11, "#ff8f00")
        p.poly([(44, 17), (58, 6), (58, 28)], "#ff6f00")
        p.e(16, 14, 3, 3, "#1b1b2a", None)
        _cache["f"] = p.done()
    return _cache["f"]


def draw_fish(frame, t):
    f = fish_img()
    for i, (x0, per) in enumerate(((300, 2.3), (700, 2.9), (1000, 2.6))):
        u = ((t + i * 0.9) % per) / 0.9
        if u > 1:
            continue
        x = x0 + 110 * u
        y = 520 - 90 * math.sin(math.pi * u)
        im = f.rotate(-60 + 120 * u, expand=True)
        frame.paste(im, (int(x - im.width / 2), int(y - im.height / 2)), im)


def draw_actor(frame, a, pose, dx, dy, sx, sy, tm, scene, yoff=0):
    swimming = swims(a.c) and a.alt > 20
    if not swimming:
        f = max(0.35, 1 - (a.alt + max(dy, 0)) / 320)
        sd = shadow(int(SHADOW_W[a.c] * f))
        frame.paste(sd, (int(a.x + dx - sd.width / 2), GY - 14 + yoff), sd)
    can = rigs.render(a.c, pose, tm)
    if a.face < 0:
        can = can.transpose(Image.FLIP_LEFT_RIGHT)
    ox, oy = rigs.OX, rigs.OY
    k = cast.SCALE.get(a.c, 1.0)
    sx, sy = sx * k, sy * k
    if abs(sx - 1) > 0.01 or abs(sy - 1) > 0.01:
        can = can.resize((int(rigs.CW * sx), int(rigs.CH * sy)), Image.BILINEAR)
        ox, oy = ox * sx, oy * sy
    fy = GY - a.alt - dy + yoff
    frame.paste(can, (int(a.x + dx - ox), int(fy - oy)), can)
    if swimming and cast.place(scene) in cast.WATER:
        m = water_mask()
        x0, y0 = int(a.x + dx - 170), int(fy - 42)
        frame.paste(background(scene).crop((x0, y0, x0 + 340, y0 + 70)), (x0, y0), m)
        d = ImageDraw.Draw(frame)
        for k in range(3):
            w_ = 60 + 25 * math.sin(len(str(k)) + k + fy * 0.01 + a.x * 0.02)
            d.arc([a.x + dx - w_ - 30 + k * 30, y0 - 6, a.x + dx + w_ - 30 + k * 30, y0 + 8], 200, 340, fill=(225, 245, 255), width=2)


# ---------------------------------------------------------------- episode renderer
def parse(s):
    out = []
    for tok in [x.strip() for x in s.split(",") if x.strip()]:
        delay = 0.0
        if "@" in tok:
            tok, d = tok.split("@")
            delay = float(d)
        parts = tok.split()
        out.append((delay, parts[0], parts[1:]))
    return out


def video_name(n, ep):
    slug = "".join(ch for ch in ep["en"].replace(" ", "_") if ch.isalnum() or ch == "_")
    return f"Episode_{n:02d}_{slug}.mp4"


def render_episode(n):
    EPISODES = cast.CUR["episodes"]
    ep = EPISODES[n - 1]
    out = os.path.join(cast.CUR["out"], video_name(n, ep))
    segs, total = build_timeline(n, ep)
    tag = "" if cast.CUR.get("legacy") else os.path.basename(cast.CUR["out"]) + "_"
    wav = os.path.join(CACHE, f"{tag}ep{n:02d}.wav")
    mix_audio(segs, total, wav)
    lg = logo(n)
    show_subs = cast.style()["subtitles"]
    subs = [subtitle(s["spk"], s["text"]) if s["kind"] == "line" and show_subs else None for s in segs]
    p_title, p_end = panel_title(n, ep), panel_end(ep, n == len(EPISODES))
    # scene of every segment for fades
    for i, s in enumerate(segs):
        s["cut_in"] = i == 0 or s["kind"] != segs[i - 1]["kind"] or s["scene"] != segs[i - 1]["scene"]
    for i, s in enumerate(segs):
        nxt = segs[i + 1] if i + 1 < len(segs) else None
        s["cut_out"] = nxt is None or nxt["kind"] != s["kind"] or nxt["scene"] != s["scene"]

    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
         "-metadata", f"title={cast.CUR['name']} - ഭാഗം {n}: {ep['title']}", out],
        stdin=subprocess.PIPE)

    CODES = cast.CODES
    actors = {c: Actor(c) for c in CODES}
    card = {c: Actor(c) for c in CODES}
    sched, prop = [], None
    cam = dict(z=1.0, fx=W / 2, fy=H / 2)
    si = -1
    fx = None
    nfr = int(total * FPS)
    for f in range(nfr):
        t = f / FPS
        # ---------------- segment start
        while si + 1 < len(segs) and t >= segs[si + 1]["start"]:
            si += 1
            seg = segs[si]
            seg_end = seg["start"] + seg["dur"]
            if seg["kind"] != "line":
                for c, a in card.items():
                    a.reset(True)
                    a.alt = 30 if flies(c) else 0
                    a.face = 1 if a.x < W / 2 else -1
                    if seg["kind"] == "title":
                        k = "nod" if c == CODES[0] else "wave"
                        a.acts.append(dict(k=k, t0=seg["start"] + 0.8, t1=seg_end))
                    else:
                        a.acts.append(dict(k="dance", t0=seg["start"] + 0.5 + PHASE[c] * 0.1, t1=seg_end))
                continue
            opt = seg["opt"]
            cmds = {k: parse(v) for k, v in opt.get("a", {}).items()}
            if "*" in cmds:
                for c in seg["cast"]:
                    cmds.setdefault(c, [])
                    cmds[c] = cmds["*"] + cmds[c]
            has = lambda c, name: any(x[1] == name for x in cmds.get(c, []))
            for a in actors.values():
                a.look = None
            if seg["cut_in"]:
                for i_, c in enumerate(CODES):
                    a = actors[c]
                    a.reset(c in seg["cast"] and not has(c, "enter"))
                if segs[si - 1]["kind"] == "title":
                    for i_, c in enumerate([c for c in CODES if c in seg["cast"] and not flies(c)] +
                                           [c for c in CODES if c in seg["cast"] and flies(c)]):
                        if not has(c, "enter"):
                            actors[c].present = False
                            sched.append((seg["start"] + 0.2 + 0.45 * i_, c, "enter", [], seg_end))
            else:
                for c in CODES:
                    a = actors[c]
                    if c in seg["cast"] and not a.present and not has(c, "enter") and not (a.loco and not a.loco["exit"]):
                        sched.append((seg["start"], c, "enter", [], seg_end))
                    if c not in seg["cast"] and a.present and not has(c, "exit") and not (a.loco and a.loco["exit"]):
                        sched.append((seg["start"], c, "exit", [], seg_end))
            for c, lst in cmds.items():
                if c == "*":
                    continue
                for delay, cmd, args in lst:
                    sched.append((seg["start"] + delay, c, cmd, args, seg_end))
            if "p" in opt:
                prop = None if opt["p"] == "-" else Prop(opt["p"], seg["start"])
            for delay, cmd, args in parse(opt.get("pm", "")):
                sched.append((seg["start"] + delay, "PROP", cmd, args, seg_end))
            fx = opt.get("fx")
            sched.sort(key=lambda x: x[0])
        seg = segs[si]
        # ---------------- run due commands
        while sched and sched[0][0] <= t:
            _, c, cmd, args, seg_end = sched.pop(0)
            if c == "PROP":
                if prop:
                    prop.cmd(cmd, args, t, actors)
            else:
                do_cmd(actors[c], cmd, args, t, seg_end, actors)
        scene = seg["scene"]
        tm = scene if grade(scene) else None
        is_line = seg["kind"] == "line"
        troupe = actors if is_line else card
        for a in troupe.values():
            a.update(t)
        if prop and is_line:
            prop.update(t)
        spk = seg["spk"] if is_line else "N"
        speakers = [c for c in CODES if troupe[c].present] if spk == "X" else ([spk] if spk in troupe else [])
        # ---------------- facing
        if is_line:
            pres = [a for a in troupe.values() if a.present]
            for a in pres:
                if a.moving or a.ride:
                    continue
                tx = None
                if a.look in ("L", "R"):
                    a.face = -1 if a.look == "L" else 1
                    continue
                if a.look in troupe:
                    tx = troupe[a.look].x
                elif spk in troupe and troupe[spk].present:
                    if a.c != spk:
                        tx = troupe[spk].x
                    else:
                        others = [o.x for o in pres if o.c != a.c]
                        tx = sum(others) / len(others) if others else None
                if tx is not None and abs(tx - a.x) > 30:
                    a.face = 1 if tx > a.x else -1
        # ---------------- draw
        frame = background(scene).copy()
        overlay_fx(frame, scene, t)
        if flashes(scene, t):
            frame = Image.blend(frame, Image.new("RGB", (W, H), "white"), 0.35)
        if fx == "fish" and is_line:
            draw_fish(frame, t)
        li = int((t - seg["sp"]) * FPS)
        level = int(seg["env"][li]) if 0 <= li < len(seg["env"]) else 0
        ae = auto_expr(seg["text"]) if is_line else "happy"
        if prop and is_line and not prop.carrier:
            prop.draw(frame, t, tm)
        order = sorted([a for a in troupe.values() if a.present],
                       key=lambda a: (0 if (swims(a.c) and a.alt > 20) else 1 + (a.ride is not None) + 2 * flies(a.c)))
        for a in order:
            if prop and is_line and prop.carrier is a and not CARRY[a.c][2]:
                prop.draw(frame, t, tm)
            pose, dx, dy, sx, sy = pose_for(a, t, a.c in speakers, level, ae)
            draw_actor(frame, a, pose, dx, dy, sx, sy, tm, scene, 0 if is_line else 45)
            if prop and is_line and prop.carrier is a and CARRY[a.c][2]:
                prop.draw(frame, t, tm)
        if not is_line:
            panel = p_title if seg["kind"] == "title" else p_end
            frame.paste(panel, (0, 0), panel)
        # ---------------- camera
        tz, tfx, tfy = 1.0, W / 2, H / 2
        if is_line and spk in troupe and troupe[spk].present and -100 < troupe[spk].x < W + 100:
            a = troupe[spk]
            tz, tfx, tfy = 1.13, a.x, GY - a.alt - HEIGHT[a.c] * 0.5
        elif is_line and spk == "X":
            tz = 1.04
        if seg["cut_in"] and t - seg["start"] < 1 / FPS + 1e-6:
            cam.update(z=1.0, fx=W / 2, fy=H / 2)
        k = 1 - math.exp(-1 / FPS / 0.8)
        cam["z"] += (tz - cam["z"]) * k
        cam["fx"] += (tfx - cam["fx"]) * k
        cam["fy"] += (tfy - cam["fy"]) * k
        if cam["z"] > 1.003:
            cw, ch = W / cam["z"], H / cam["z"]
            left = min(max(cam["fx"] - cw / 2, 0), W - cw)
            top = min(max(cam["fy"] - ch / 2, 0), H - ch)
            frame = frame.resize((W, H), Image.BILINEAR, box=(left, top, left + cw, top + ch))
        # ---------------- overlays (after camera)
        if is_line:
            sub = subs[si]
            if sub is not None:
                frame.paste(sub, (0, H - sub.size[1] - 6), sub)
            frame.paste(lg, (18, 14), lg)
        fade = min(1.0, t / 0.6, (total - t) / 0.9)
        if seg["cut_in"] and si > 0:
            fade = min(fade, (t - seg["start"]) / 0.3)
        if seg["cut_out"]:
            fade = min(fade, (seg["start"] + seg["dur"] - t) / 0.25)
        if fade < 1:
            frame = Image.fromarray((np.asarray(frame, np.float32) * max(fade, 0.0)).astype(np.uint8))
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    return out, total


def prepare_audio(nums):
    for n in nums:
        print(f"voices for episode {n}...", flush=True)
        build_timeline(n, cast.CUR["episodes"][n - 1])


def render(nums=None, series=None, workers=4, audio=None, style=None):
    """Render episodes (all if nums is empty) of the original series, or of a generated series folder.
    audio: optional {"voices": "edge"|"gtts"|"auto", "ambience": bool} overriding the series settings."""
    cast.load(series, audio, style)
    nums = list(nums or range(1, len(cast.CUR["episodes"]) + 1))
    prepare_audio(nums)
    done = []
    with Pool(min(workers, len(nums)), initializer=cast.load, initargs=(series, audio, style)) as pool:
        for out, total in pool.imap_unordered(render_episode, nums):
            print(f"done: {out}  ({total / 60:.1f} min)", flush=True)
            done.append(out)
    return done


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episodes", nargs="*", type=int)
    ap.add_argument("--series", help="folder of a generated series (contains story.json)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--voices", choices=("auto", "edge", "gtts"),
                    help="edge = natural Microsoft voices (pip install edge-tts), gtts = Google voice")
    ap.add_argument("--ambience", action=argparse.BooleanOptionalAction, default=None,
                    help="background sounds (rain, birds, wind ...); default on for new series, off for the original")
    ap.add_argument("--subtitles", action=argparse.BooleanOptionalAction, default=None, help="show subtitles")
    ap.add_argument("--narrator", action=argparse.BooleanOptionalAction, default=None,
                    help="narrator voice (title, narrated lines, moral card)")
    ap.add_argument("--moral", action=argparse.BooleanOptionalAction, default=None,
                    help="narrator reads the lesson on the end card")
    a = ap.parse_args()
    audio = {k: v for k, v in (("voices", a.voices), ("ambience", a.ambience)) if v is not None}
    style = {k: v for k, v in (("subtitles", a.subtitles), ("narrator", a.narrator), ("moral", a.moral)) if v is not None}
    render(a.episodes, a.series, a.workers, audio or None, style or None)
