"""Animated on-screen text: an opening title card, a sliding heading for each section, and pop-in captions.

Each piece is a small transparent PNG; media.finish() fades/slides it in and out over the image video."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import visuals as V

FADE = 0.35


def _shadowed(w: int, h: int, draw_fn) -> Image.Image:
    """Draw on a transparent canvas, then put a soft dark shadow behind it for readability."""
    fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(fg))
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sh.putalpha(fg.getchannel("A").filter(ImageFilter.GaussianBlur(10)).point(lambda a: min(255, a * 2)))
    sh = Image.composite(Image.new("RGBA", (w, h), (0, 0, 0, 200)), sh, sh.getchannel("A"))
    return Image.alpha_composite(sh, fg)


def title_card(ctx: dict, title: str, path: Path) -> tuple[int, int]:
    """Big centred title with the series name above it."""
    w = int(V.W * 0.86)
    big, small = V.font(int(V.W * (0.075 if V.H > V.W else 0.052)), True), V.font(int(V.W * 0.022 if V.W > V.H else V.W * 0.034), True)
    d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = V.wrap(d0, title.upper(), big, w - 80)
    lh = int(big.size * 1.15)
    top = ctx["series"].upper()
    part = ctx.get("part")                        # [n, N] for a multi-part Short
    sub = f"PART {part[0]} OF {part[1]}" if part else ""
    mid = V.font(int(big.size * 0.55), True)
    h = 40 + small.size + 30 + lh * len(lines) + 40 + 14 + (int(mid.size * 1.4) + 10 if sub else 0)

    def draw(d):
        tw = d.textlength(top, font=small)
        d.text(((w - tw) / 2, 30), top, font=small, fill=V.GREEN)
        y = 40 + small.size + 30
        for ln in lines:
            d.text(((w - d.textlength(ln, font=big)) / 2, y), ln, font=big, fill=V.FG)
            y += lh
        d.rectangle([(w / 2 - 110, y + 20), (w / 2 + 110, y + 30)], fill=V.GREEN)
        if sub:
            d.text(((w - d.textlength(sub, font=mid)) / 2, y + 48), sub, font=mid, fill=V.GOLD)

    _shadowed(w, h, draw).save(path)
    return (V.W - w) // 2, (V.H - h) // 2 - int(V.H * 0.05)


def heading(text: str, num: int, path: Path, label: str = "PART") -> tuple[int, int]:
    """Lower-left chapter heading: green bar, small 'PART n', big heading."""
    f, fs = V.font(int(V.W * (0.032 if V.W > V.H else 0.052)), True), V.font(int(V.W * (0.016 if V.W > V.H else 0.03)), True)
    d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = V.wrap(d0, text.upper(), f, int(V.W * 0.7))
    w = int(max(d0.textlength(ln, font=f) for ln in lines)) + 90
    h = 40 + fs.size + 16 + int(f.size * 1.15) * len(lines) + 30

    def draw(d):
        d.rectangle([(20, 30), (34, h - 30)], fill=V.GREEN)
        d.text((60, 30), f"{label} {num}", font=fs, fill=V.GOLD)
        y = 30 + fs.size + 16
        for ln in lines:
            d.text((60, y), ln, font=f, fill=V.FG)
            y += int(f.size * 1.15)

    _shadowed(w, h, draw).save(path)
    return int(V.W * 0.04), int(V.H * (0.08 if V.W > V.H else 0.15))   # Reels: clear of the top bar


def caption(text: str, path: Path) -> tuple[int, int]:
    """Bottom-centre caption on a translucent dark pill."""
    f = V.font(int(V.W * (0.026 if V.W > V.H else 0.05)), True)
    d0 = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = V.wrap(d0, text, f, int(V.W * 0.78))
    lh = int(f.size * 1.25)
    w = int(max(d0.textlength(ln, font=f) for ln in lines)) + 70
    h = lh * len(lines) + 40
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([(0, 0), (w - 1, h - 1)], radius=22, fill=(8, 12, 9, 170))
    y = 20
    for ln in lines:
        d.text(((w - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=V.FG)
        y += lh
    img.save(path)
    return (V.W - w) // 2, int(V.H * (0.86 if V.W > V.H else 0.70)) - h // 2


def _srt(path: Path) -> list[tuple[str, float, float]]:
    def secs(t):
        hh, mm, rest = t.split(":")
        s, ms = rest.split(",")
        return int(hh) * 3600 + int(mm) * 60 + int(s) + int(ms) / 1000
    out = []
    for block in path.read_text().strip().split("\n\n"):
        ls = block.splitlines()
        if len(ls) >= 3:
            a, b = ls[1].split(" --> ")
            out.append((" ".join(ls[2:]), secs(a), secs(b)))
    return out


def build(st: dict, out: Path, tmp: Path, captions: bool = True) -> list[dict]:
    """All overlays for one video: [{png, x, y, start, end, slide}]."""
    ov = []
    chapters = st["chapters"]
    ends = [c[1] for c in chapters[1:]] + [st["seconds"]]
    # opening title over the first part
    x, y = title_card(st["ctx"], st["ctx"]["ep"]["title"], tmp / "t_title.png")
    ov.append({"png": tmp / "t_title.png", "x": x, "y": y, "start": 0.3, "end": min(ends[0], 4.5), "slide": "up"})
    # a heading at the start of each section
    n = 0
    for (name, start), end in zip(chapters, ends):
        if name in ("Intro", "Outro"):
            continue
        n += 1
        p = tmp / f"t_head{n}.png"
        x, y = heading(name, n, p, "CHAPTER" if st["ctx"].get("part") else "PART")
        ov.append({"png": p, "x": x, "y": y, "start": start + 0.2, "end": min(end, start + 3.8), "slide": "left"})
    # captions (skip during the title card)
    if captions and (out / "captions.srt").exists():
        for k, (text, a, b) in enumerate(_srt(out / "captions.srt")):
            if b <= ov[0]["end"]:
                continue
            p = tmp / f"t_cap{k}.png"
            x, y = caption(text, p)
            ov.append({"png": p, "x": x, "y": y, "start": max(a, ov[0]["end"]), "end": b, "slide": "pop"})
    return ov
