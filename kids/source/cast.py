# -*- coding: utf-8 -*-
"""Characters, species and the active series.

A character = species (which puppet rig) + palette + accessory + name + voice.
The original series uses the fixed four (A, M, K, C). A generated series (series/<slug>/story.json)
brings its own characters; `activate()` switches every table below to that cast, in place, so
modules that imported these dicts keep seeing the current values.
"""
import json, os, random

W = 1280

# rig kind, ground altitude, (walk, run) speed, stride, height, shadow width, carry offset (x, alt, in front)
SPECIES = {
    "elephant": dict(rig="elephant", alt0=0, speed=(170, 300), stride=75, height=300, shadow=210, carry=(-45, 160, True),
                     ml="ആനക്കുട്ടി", can="big and strong, trunk can lift and spray water, big ears"),
    "parrot": dict(rig="bird", alt0=175, speed=(260, 340), stride=80, height=150, shadow=70, carry=(30, -10, True),
                   ml="പക്ഷി", can="flies, sees far from the sky, sings"),
    "turtle": dict(rig="turtle", alt0=0, speed=(90, 150), stride=45, height=150, shadow=200, carry=(190, 30, True),
                   ml="ആമ", can="slow on land, swims fast, patient and wise"),
    "squirrel": dict(rig="squirrel", alt0=0, speed=(240, 380), stride=95, height=240, shadow=120, carry=(40, 60, True),
                     ml="അണ്ണാൻ", can="quick, climbs trees, finds things"),
    "rabbit": dict(rig="rabbit", alt0=0, speed=(250, 400), stride=100, height=250, shadow=120, carry=(40, 60, True),
                   ml="മുയൽ", can="hops fast, long ears hear far away sounds"),
    "human": dict(rig="human", alt0=0, speed=(150, 260), stride=55, height=330, shadow=100, carry=(42, 130, True),
                  ml="മനുഷ്യൻ", can="a person: child, adult or elder"),
}

# ---- people: what a human character can look like (Claude picks; anything else falls back to a default)
HUMAN = dict(
    age=("child", "adult", "elder"),
    gender=("male", "female"),
    skin={"light": "#f2c9a0", "wheat": "#e3ad7c", "brown": "#c68a5a", "dark": "#8d5a3b"},
    hair=("short", "bald", "long", "bun", "plait", "curly"),
    hair_color={"black": "#211c1a", "brown": "#5d4037", "grey": "#9e9e9e", "white": "#eeeeee"},
    outfit=("mundu", "mundu_shirt", "shirt_pants", "saree", "pavada", "frock", "uniform_boy", "uniform_girl", "kurta"),
    extras=("glasses", "stick", "mustache", "beard", "bindi", "jasmine", "cap", "towel", "wrinkles"),
)
COLOR_WORDS = {"white": "#fafafa", "cream": "#f5ecd7", "red": "#d84343", "maroon": "#8e2a3a", "blue": "#3f7fd6",
               "navy": "#283e74", "green": "#3f9a52", "yellow": "#f4c542", "orange": "#f08a3c", "pink": "#ef7fae",
               "purple": "#8b5bc4", "brown": "#8d6e63", "grey": "#9aa0a6", "black": "#33363d", "gold": "#d4a63a",
               "sky": "#8fd0f3", "beige": "#e6d3b3"}
# size of each age: leg, torso, torso width, arm (unscaled px), lean, (walk, run) speed, stride
AGE = {"child": dict(leg=66, torso=62, tw=44, arm=56, lean=0, speed=(190, 320), stride=42, half=0.04),
       "adult": dict(leg=112, torso=98, tw=56, arm=90, lean=0, speed=(150, 270), stride=58, half=0.05),
       "elder": dict(leg=106, torso=94, tw=58, arm=86, lean=-5, speed=(105, 170), stride=50, half=0.05)}

# palettes per species: main, shade (far limbs), light (belly / shell), accent (head / beak / tail) + optional extras
def pal(main, shade, light, accent, **extra):
    return dict(main=main, shade=shade, light=light, accent=accent, **extra)


PALETTES = {
    "elephant": {"blue": pal("#9db2d8", "#8396bd", "#b4c6e6", "#a9bde0", ear="#8ea2c8"),
                 "grey": pal("#a7a9b4", "#8c8e99", "#c2c4cc", "#b3b5bf"),
                 "pink": pal("#e6a8bd", "#c98ba0", "#f3c6d4", "#eab5c7"),
                 "lilac": pal("#b9a6dc", "#9c88c2", "#d2c4ec", "#c4b3e3")},
    "parrot": {"green": pal("#43c35a", "#2e9e45", "#c5e86c", "#e53935", wingf="#23803a", wingline="#1b5e20",
                            collar="#e91e63", tail1="#1e88e5", tail2="#26a69a", beak2="#c62828"),
               "blue": pal("#42a5f5", "#1e74c8", "#bbdefb", "#ffb300", tail1="#1565c0", tail2="#fdd835"),
               "black": pal("#45474f", "#2c2d33", "#8a8c94", "#ffb300", tail1="#2c2d33", tail2="#45474f"),
               "yellow": pal("#fdd835", "#e0b400", "#fff59d", "#ef6c00", tail1="#43a047", tail2="#ef6c00"),
               "brown": pal("#8d6e63", "#6d4c41", "#d7ccc8", "#ffca28", tail1="#5d4037", tail2="#a1887f")},
    "turtle": {"green": pal("#9ccc65", "#86b552", "#558b2f", "#7cb342", scute_ol="#33691e"),
               "teal": pal("#80cbc4", "#5fb3aa", "#00796b", "#26a69a"),
               "brown": pal("#d7b98e", "#c3a275", "#795548", "#a1887f")},
    "squirrel": {"brown": pal("#a1887f", "#8d7067", "#f3e5d0", "#8d6e63"),
                 "orange": pal("#e59a5b", "#c97f42", "#fde3c8", "#d4793a"),
                 "grey": pal("#9ea7ad", "#81898f", "#eceff1", "#8a9399")},
    "rabbit": {"white": pal("#f4f4f4", "#d9d9df", "#ffffff", "#f8bbd0"),
               "brown": pal("#c8a27c", "#ad8763", "#f3e5d0", "#f8bbd0"),
               "grey": pal("#b0b6bd", "#949aa2", "#eceff1", "#f8bbd0")},
}
ACCESSORIES = ("none", "cap", "glasses", "bow", "flower")
ACC_COLORS = ["#e53935", "#1e88e5", "#43a047", "#ec407a", "#fb8c00", "#8e24aa", "#fdd835"]
NAME_COLS = ["#90caf9", "#a5d6a7", "#dce775", "#ffcc80", "#f48fb1", "#ce93d8", "#80deea", "#ffab91"]
VOICE_BY_SPECIES = {"elephant": [(0.80, 0.95), (0.84, 0.92)], "parrot": [(1.32, 1.05), (1.25, 1.08)],
                    "turtle": [(0.87, 0.86), (0.90, 0.88)], "squirrel": [(1.18, 1.10), (1.12, 1.06)],
                    "rabbit": [(1.22, 1.08), (1.08, 1.02)]}
HUMAN_VOICE = {("child", "male"): (1.18, 1.05), ("child", "female"): (1.28, 1.07),
               ("adult", "male"): (0.82, 0.96), ("adult", "female"): (1.02, 1.0),
               ("elder", "male"): (0.76, 0.86), ("elder", "female"): (0.93, 0.88)}

# every place the animation can draw (the story may name any real location; it is shown as the nearest of these)
PLACE_INFO = {
    "forest": "forest/jungle clearing with trees and coconut palms",
    "river": "riverbank (characters can stand on the bank; turtles swim)",
    "home": "outside a traditional Kerala house with tiled roof and courtyard",
    "festival": "open ground decorated with flags and balloons (festivals, Onam, parties, contests)",
    "beach": "sea shore with sand, waves and a fishing boat",
    "paddy": "green paddy fields with a mud bund path, palms in the distance",
    "backwaters": "Kerala backwaters (kayal) with a houseboat and palm-lined bank",
    "temple": "outside a Kerala temple with copper roof and tall brass lamp tower",
    "school": "village school building with tiled roof and a flag pole",
    "village": "village road with a small tea shop (chayakkada) and bench",
    "hills": "misty tea-estate hills like Munnar",
    "indoor": "inside a Kerala house: red-oxide floor, wooden window, easy chair, oil lamp",
}
PLACES = tuple(PLACE_INFO)
WATER = ("river", "backwaters")   # places where swimmers can swim
TIMES = ("morning", "day", "evening", "night")
WEATHERS = ("sunny", "cloudy", "windy", "rainy", "stormy")

LEGACY = [
    dict(code="A", name="അപ്പു", name_en="Appu", species="elephant", palette="blue", accessory="cap", acc_color="#e53935"),
    dict(code="M", name="മിന്നു", name_en="Minnu", species="parrot", palette="green", accessory="none"),
    dict(code="K", name="കുഞ്ഞൻ", name_en="Kunjan", species="turtle", palette="green", accessory="glasses", acc_color="#6d4c41"),
    dict(code="C", name="ചിന്നു", name_en="Chinnu", species="squirrel", palette="brown", accessory="bow", acc_color="#ec407a", acc_color2="#f06292"),
]
LEGACY_X = {"A": 0.14, "M": 0.40, "K": 0.655, "C": 0.87}
LEGACY_PHASE = {"A": 0.0, "M": 1.3, "K": 2.4, "C": 3.7}

# ---- live tables (mutated in place by activate)
CHARS = {}       # code -> character dict (with resolved colors)
CODES = []       # cast order
RIG = {}         # code -> rig kind
NAMES, NAME_COL, XPOS, PHASE, VOICES = {}, {}, {}, {}, {}
ALT0, SPEED, STRIDE, HEIGHT, SHADOW_W, CARRY = {}, {}, {}, {}, {}, {}
SCALE = {}       # drawing scale per character (animals shrink next to people)
CUR = {}         # active series: name, episodes, out dir, ...
ON_ACTIVATE = [] # callbacks (cache resets) run after the cast changes


def finish_char(ch, i, used_voices):
    """Fill defaults and resolve colors for one character dict (in place)."""
    sp = ch["species"] if ch.get("species") in SPECIES else "squirrel"
    ch["species"] = sp
    if sp == "human":
        return finish_human(ch, i, used_voices)
    pals = PALETTES[sp]
    if ch.get("palette") not in pals:
        ch["palette"] = list(pals)[i % len(pals)]
    ch["colors"] = pals[ch["palette"]]
    if ch.get("accessory") not in ACCESSORIES:
        ch["accessory"] = "none"
    ch.setdefault("acc_color", "#4e342e" if ch["accessory"] == "glasses" else ACC_COLORS[i % len(ACC_COLORS)])
    if not ch.get("voice"):
        opts = [v for v in VOICE_BY_SPECIES[sp] if v not in used_voices] or VOICE_BY_SPECIES[sp]
        ch["voice"] = list(opts[0])
    used_voices.append(tuple(ch["voice"]))
    ch.setdefault("name_col", NAME_COLS[i % len(NAME_COLS)])
    return ch


def pick(v, allowed, default):
    v = str(v or "").strip().lower().replace(" ", "_")
    return v if v in allowed else default


def color_of(v, default):
    v = str(v or "").strip().lower()
    if v.startswith("#") and len(v) == 7:
        return v
    return COLOR_WORDS.get(v, default)


def finish_human(ch, i, used_voices):
    lk = dict(ch.get("look") or {})
    age = pick(lk.get("age"), HUMAN["age"], "adult")
    g = pick(lk.get("gender"), HUMAN["gender"], "male")
    default_outfit = {("child", "male"): "uniform_boy", ("child", "female"): "pavada", ("adult", "male"): "mundu_shirt",
                      ("adult", "female"): "saree", ("elder", "male"): "mundu", ("elder", "female"): "saree"}[age, g]
    default_hair = {"male": "bald" if age == "elder" else "short", "female": "plait" if age == "child" else "bun"}[g]
    extras = [x for x in (str(e).strip().lower() for e in lk.get("extras") or []) if x in HUMAN["extras"]]
    lk = dict(age=age, gender=g,
              skin=pick(lk.get("skin"), HUMAN["skin"], ["wheat", "brown", "light", "dark"][i % 4]),
              hair=pick(lk.get("hair"), HUMAN["hair"], default_hair),
              hair_color=pick(lk.get("hair_color"), HUMAN["hair_color"], "white" if age == "elder" else "black"),
              outfit=pick(lk.get("outfit"), HUMAN["outfit"], default_outfit),
              top=lk.get("top") or ["blue", "green", "red", "yellow", "purple", "orange"][i % 6],
              bottom=lk.get("bottom") or ("white" if age == "elder" else ["navy", "maroon", "green", "brown"][i % 4]),
              extras=extras)
    ch["look"] = lk
    ch["accessory"] = "glasses" if "glasses" in extras else "none"
    ch["acc_color"] = "#4e342e"
    ch["colors"] = dict(skin=HUMAN["skin"][lk["skin"]], hair=HUMAN["hair_color"][lk["hair_color"]],
                        top=color_of(lk["top"], "#3f7fd6"), bottom=color_of(lk["bottom"], "#fafafa"))
    ch["palette"] = "-"
    if not ch.get("voice"):
        v = HUMAN_VOICE[age, g]
        while v in used_voices:
            v = (round(v[0] + 0.05, 2), v[1])
        ch["voice"] = list(v)
    used_voices.append(tuple(ch["voice"]))
    ch.setdefault("name_col", NAME_COLS[i % len(NAME_COLS)])
    return ch


ANIMAL_WITH_PEOPLE = 0.62


def half(ch, with_people=False):
    """Half the on-screen width of a character (fraction of the screen)."""
    if ch["species"] == "human":
        return AGE[(ch.get("look") or {}).get("age", "adult")]["half"]
    return HALF[ch["species"]] * (ANIMAL_WITH_PEOPLE if with_people else 1)


def activate(chars, series=None, legacy_layout=False):
    used = []
    chars = [finish_char(dict(c), i, used) for i, c in enumerate(chars)]
    for d in (CHARS, RIG, NAMES, NAME_COL, XPOS, PHASE, VOICES, ALT0, SPEED, STRIDE, HEIGHT, SHADOW_W, CARRY, SCALE):
        d.clear()
    CODES[:] = [c["code"] for c in chars]
    n = len(chars)
    for i, c in enumerate(chars):
        k, sp = c["code"], SPECIES[c["species"]]
        CHARS[k], RIG[k] = c, sp["rig"]
        NAMES[k], NAME_COL[k], VOICES[k] = c["name"], c["name_col"], tuple(c["voice"])
        if legacy_layout:
            XPOS[k], PHASE[k] = LEGACY_X[k] * W, LEGACY_PHASE[k]
        else:
            XPOS[k] = layout(chars)[i] * W
            PHASE[k] = 1.27 * i
        ALT0[k], SPEED[k], STRIDE[k] = sp["alt0"], sp["speed"], sp["stride"]
        HEIGHT[k], SHADOW_W[k], CARRY[k] = sp["height"], sp["shadow"], sp["carry"]
        if c["species"] == "human":
            a = AGE[c["look"]["age"]]
            SPEED[k], STRIDE[k] = a["speed"], a["stride"]
            HEIGHT[k] = int((a["leg"] + a["torso"] + 70) * 1.2)
            SHADOW_W[k] = 80 if c["look"]["age"] == "child" else 100
            CARRY[k] = (40, int((a["leg"] + a["torso"] - a["arm"]) * 1.2 + 10), True)
        SCALE[k] = 1.0
        if c["species"] != "human" and any(x["species"] == "human" for x in chars):
            f = ANIMAL_WITH_PEOPLE
            SCALE[k] = f
            ALT0[k] = 0
            HEIGHT[k], SHADOW_W[k] = int(HEIGHT[k] * f), int(SHADOW_W[k] * f)
            CARRY[k] = (int(CARRY[k][0] * f), int(CARRY[k][1] * f), CARRY[k][2])
    NAMES["X"], NAME_COL["X"], VOICES["N"] = "എല്ലാവരും", "#fff176", (1.0, 1.0)
    CUR.clear()
    CUR.update(series or {})
    for f in ON_ACTIVATE:
        f()


# half the on-screen width of each species, as a fraction of the screen (elephant/turtle are big)
HALF = {"elephant": 0.115, "turtle": 0.11, "parrot": 0.045, "squirrel": 0.055, "rabbit": 0.05}


def layout(chars):
    """Home x (0..1) for each character, spaced by size so nobody starts inside a neighbour."""
    n = len(chars)
    if n == 1:
        return [0.5]
    people = any(c["species"] == "human" for c in chars)
    widths = [2 * half(c, people) for c in chars]
    # few characters stand closer together, so they look like they are talking to each other
    span = min(0.86, max(0.18 + 0.18 * (n - 1), sum(widths) + 0.05 * (n - 1)))
    lo, hi = 0.5 - span / 2, 0.5 + span / 2
    gap = max(0.0, (hi - lo - sum(widths)) / (n - 1))
    if sum(widths) > hi - lo:          # too crowded to avoid all overlap: squeeze evenly
        scale = (hi - lo) / sum(widths)
        widths = [w * scale for w in widths]
    xs, x = [], lo
    for w in widths:
        xs.append(x + w / 2)
        x += w + gap
    return xs


def flies(c):
    return RIG.get(c) == "bird"


def swims(c):
    return RIG.get(c) == "turtle"


# ---------------------------------------------------------------- scenes
def scene_parts(scene):
    """'river|night|rainy' -> ('river', 'night', 'rainy'); legacy names map to their look."""
    if "|" in scene:
        pl, tm, wx = (scene.split("|") + ["day", "sunny"])[:3]
        return pl, tm, wx
    return {"rain": ("forest", "day", "rainy"), "night": ("forest", "night", "sunny")}.get(scene, (scene, "day", "sunny"))


def place(scene):
    return scene_parts(scene)[0]


def make_scene(pl, tm="day", wx="sunny"):
    return f"{pl}|{tm}|{wx}"


# ---------------------------------------------------------------- series loading
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_legacy():
    from episodes import EPISODES, SERIES
    activate(LEGACY, dict(name=SERIES, episodes=EPISODES, out=ROOT, legacy=True), legacy_layout=True)


def load_series(path):
    """Activate a generated series from a folder (or its story.json)."""
    if os.path.isdir(path):
        path = os.path.join(path, "story.json")
    with open(path, encoding="utf-8") as f:
        S = json.load(f)
    eps = []
    for ep in S["episodes"]:
        e = dict(ep)
        e["lines"] = [tuple(x) for x in ep["lines"]]
        eps.append(e)
    activate(S["characters"], dict(name=S["name"], name_en=S.get("name_en", ""), episodes=eps,
                                   out=os.path.dirname(os.path.abspath(path)), legacy=False, audio=S.get("audio") or {},
                                   style=S.get("style") or {}))


def load(path=None, audio=None, style=None):
    """Activate a series; `audio` / `style` override its settings,
    e.g. audio={"voices": "edge", "ambience": True}, style={"subtitles": False, "narrator": False}."""
    if path:
        load_series(path)
    else:
        load_legacy()
    if audio:
        CUR["audio"] = dict(CUR.get("audio") or {}, **audio)
    if style:
        CUR["style"] = dict(CUR.get("style") or {}, **style)


def style():
    """subtitles: show subtitles; narrator: narrator voice (title, narrated story lines);
    moral: the narrator reads the lesson on the end card (also without a narrator in the story).
    The original series keeps both; new series default to neither."""
    s = dict(CUR.get("style") or {})
    old = bool(CUR.get("legacy"))
    s.setdefault("subtitles", old)
    s.setdefault("narrator", old)
    s.setdefault("moral", True)           # narrator reads "today's lesson" on the end card
    return s


def random_palette(species, rnd=random):
    return rnd.choice(list(PALETTES[species]))


load_legacy()   # default: the original series, so existing scripts keep working
