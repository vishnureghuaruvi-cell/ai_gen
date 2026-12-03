"""Channel profile picture for Story Street Malayalam (800x800, circle-safe)."""
import math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "source"))
from assets import font
import rigs

S = 800
OUT = Path(__file__).resolve().parent

# sunburst background
y, x = np.mgrid[0:S, 0:S] - S / 2
ang = (np.degrees(np.arctan2(y, x)) + 360) % 360
r = np.sqrt(x * x + y * y) / (S / 2)
ray = (ang // 15) % 2
base = np.array([255, 193, 7]) * (1 - r[..., None] * 0.35) + np.array([255, 112, 67]) * r[..., None] * 0.35
alt = base * 0.9 + np.array([255, 236, 179]) * 0.1
img = Image.fromarray(np.where(ray[..., None] == 1, alt, base).clip(0, 255).astype(np.uint8), "RGB")
d = ImageDraw.Draw(img)

# hill and winding street
d.ellipse([-200, 520, 1000, 1200], fill="#7cc35a")
road = [(400 + 120 * math.sin(t / 30), 540 + t) for t in range(0, 280, 4)]
for (x0, y0) in road:
    w = 20 + (y0 - 540) * 0.45
    d.ellipse([x0 - w, y0 - 8, x0 + w, y0 + 8], fill="#f5deb3")
for i, (x0, y0) in enumerate(road[::5]):
    if i % 2 == 0:
        d.ellipse([x0 - 5, y0 - 3, x0 + 5, y0 + 3], fill="#ffffff")

# characters
def put(c, pose, cx, cy, sc, flip=False):
    can = rigs.render(c, pose, None)
    if flip:
        can = can.transpose(Image.FLIP_LEFT_RIGHT)
    can = can.resize((int(can.width * sc), int(can.height * sc)), Image.LANCZOS)
    sh = Image.new("RGBA", can.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, 70), (0, 0), can)
    sh = sh.filter(ImageFilter.GaussianBlur(6))
    img.paste(sh, (int(cx - rigs.OX * sc) + 6, int(cy - rigs.OY * sc) + 8), sh)
    img.paste(can, (int(cx - rigs.OX * sc), int(cy - rigs.OY * sc)), can)

put("K", dict(expr="happy", mouth=1, neck=28, head=10), 545, 572, 0.95)
put("A", dict(expr="laugh", mouth=2, tr0=110, tr1=40, tr2=45, ear=-8), 345, 572, 1.22)
put("C", dict(expr="laugh", mouth=2, armn=150, armf=130), 175, 575, 0.9)
put("M", dict(expr="happy", mouth=1, wing=-145, wingf=-125, l1=-65, l2=-65, tail=-30), 590, 300, 1.05, flip=True)

# title ribbon
d = ImageDraw.Draw(img)
def ribbon(y0, y1, fill, edge):
    d.polygon([(70, y0), (730, y0), (700, (y0 + y1) / 2), (730, y1), (70, y1), (100, (y0 + y1) / 2)], fill=edge)
    d.rounded_rectangle([105, y0 - 6, 695, y1 + 6], 26, fill=fill, outline="#ffffff", width=6)
ribbon(560, 680, "#d32f2f", "#8e1b1b")
d.text((S / 2, 604), "Story Street", font=font(78), fill="#ffffff", anchor="mm",
       stroke_width=4, stroke_fill="#8e1b1b")
d.text((S / 2, 662), "മലയാളം കഥകൾ", font=font(40), fill="#fff59d", anchor="mm")

img.save(OUT / "profile.png")

# circular preview (how YouTube shows it)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).ellipse([0, 0, S, S], fill=255)
prev = Image.new("RGB", (S + 200, S // 2 + 40), "#0f0f0f")
big = img.copy(); big.putalpha(mask)
prev.paste(big.resize((400, 400), Image.LANCZOS), (20, 20), big.resize((400, 400), Image.LANCZOS))
small = img.copy(); small.putalpha(mask); small = small.resize((98, 98), Image.LANCZOS)
prev.paste(small, (470, 40), small)
tiny = img.copy(); tiny.putalpha(mask); tiny = tiny.resize((40, 40), Image.LANCZOS)
prev.paste(tiny, (600, 69), tiny)
prev.save(OUT / "profile_preview.png")
print("saved", OUT / "profile.png")
