"""Full-screen image frames (no text), presenter mask, and the thumbnail (the only place with text)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BG, FG, GREEN, GOLD = "#0a0f0b", "#f1f5f1", "#3ddc68", "#e8b923"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
W, H = 1920, 1080  # set_size() switches to vertical


def set_size(short: bool):
    global W, H
    W, H = (1080, 1920) if short else (1920, 1080)


def _font_path(bold: bool) -> str:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    if (FONT_DIR / name).exists():
        return str(FONT_DIR / name)
    from matplotlib import font_manager
    return font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans",
                                                             weight="bold" if bold else "normal"))


def font(size: int, bold: bool = False):
    return ImageFont.truetype(_font_path(bold), size)


def wrap(d, text: str, f, max_w: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if d.textlength(t, font=f) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def _cover(img: Image.Image, w: int, h: int) -> Image.Image:
    s = max(w / img.width, h / img.height)
    img = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - max(h, 1)) // 2
    if img.height > img.width:  # portraits: keep faces, which are usually in the upper part
        y = int((img.height - h) * 0.25)
    return img.crop((x, y, x + w, y + h))


def _gradient(w, h) -> Image.Image:
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(14 * (1 - t) + 6), int(40 * (1 - t) + 10), int(22 * (1 - t) + 8)))
    return img


def still(src: Path | None, out: Path, scale: float = 1.5):
    """One image filling the frame at `scale` x size (room for the slow zoom), no text."""
    w, h = int(W * scale), int(H * scale)
    if src is None:
        _gradient(w, h).save(out)
        return
    img = Image.open(src).convert("RGB")
    ratio_frame, ratio_img = w / h, img.width / img.height
    if abs(ratio_img - ratio_frame) / ratio_frame > 0.45:
        # very different shape (e.g. a portrait in a 16:9 frame): blurred fill behind the whole image
        bg = _cover(img, w, h).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", (w, h), BG), 0.35)
        s = min(w / img.width, h / img.height)
        fg = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
        bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
        bg.save(out, quality=92)
    else:
        _cover(img, w, h).save(out, quality=92)


def presenter_masks(size: int, out_mask: Path, out_ring: Path, border: int = 8):
    """Circle mask for the presenter video and a green ring drawn behind it."""
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).ellipse([0, 0, size * 4 - 1, size * 4 - 1], fill=255)
    m.resize((size, size), Image.LANCZOS).save(out_mask)
    r = size + 2 * border
    ring = Image.new("RGBA", (r * 4, r * 4), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([0, 0, r * 4 - 1, r * 4 - 1], fill=GREEN)
    ring.resize((r, r), Image.LANCZOS).save(out_ring)


def thumbnail(ctx, text: str, src: Path | None, path, host: Path | None = None):
    """1280x720 YouTube thumbnail: image + big text (+ the presenter's face if available)."""
    tw, th = 1280, 720
    img = _cover(Image.open(src).convert("RGB"), tw, th) if src else _gradient(tw, th)
    shade = Image.new("L", (tw, th), 0)
    sd = ImageDraw.Draw(shade)
    for x in range(tw):  # darken the left side where the text goes
        sd.line([(x, 0), (x, th)], fill=int(170 * max(0, 1 - x / (tw * 0.75))))
    img = Image.composite(Image.new("RGB", (tw, th), "black"), img, shade)
    d = ImageDraw.Draw(img)
    if host and host.exists():
        face = _cover(Image.open(host).convert("RGB"), 380, 380)
        mask = Image.new("L", (380, 380), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, 379, 379], fill=255)
        d.ellipse([tw - 430, th - 430, tw - 30, th - 30], fill=GREEN)
        img.paste(face, (tw - 420, th - 420), mask)
    size = 150
    while size > 60:
        f = font(size, True)
        lines = wrap(d, text.upper(), f, 760)
        if len(lines) <= 3:
            break
        size -= 6
    lh = int(f.size * 1.08)
    y = th - 60 - lh * len(lines)
    for ln in lines:
        for dx, dy in [(-4, 0), (4, 0), (0, -4), (0, 4), (5, 5)]:
            d.text((50 + dx, y + dy), ln, font=f, fill="black")
        d.text((50, y), ln, font=f, fill=GREEN if ln == lines[-1] else FG)
        y += lh
    if ctx["ep"].get("spoilers"):
        d.rounded_rectangle([40, 40, 380, 120], radius=16, fill="#d12b2b")
        d.text((62, 52), "SPOILERS", font=font(54, True), fill="white")
    img.save(path)
