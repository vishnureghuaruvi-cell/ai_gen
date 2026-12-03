# -*- coding: utf-8 -*-
"""Make a NEW Malayalam cartoon series: new characters, new stories, rendered episodes.

    python3 make_series.py                                   # asks you everything
    python3 make_series.py --episodes 5 --characters 3 --weather rainy --time night --theme "sharing"
    python3 make_series.py "a lost baby elephant finds her way home, 4 episodes, monsoon"   # free prompt
    python3 make_series.py --episodes 3 --story-only         # write the stories, don't render yet
    python3 make_series.py --render series/<folder>          # render (or re-render) a series later
    python3 make_series.py --render series/<folder> 2        # only episode 2

Choices
  --episodes N        number of episodes (1-20, default 5)
  --characters N      number of main characters (2-6, default 4)
  --weather W         sunny | cloudy | windy | rainy | stormy | mixed (default: mixed = story decides)
  --time T            morning | day | evening | night | mixed (default: mixed)
  --place P           a drawable place (see below) or mixed (default)
  --theme TEXT        what the series is about, any language ("honesty", "ഓണം", "saving water" ...)
  --cast TEXT         describe the characters: "an old Kerala grandfather and his 6 year old granddaughter"
                      (people and animals; the number of characters then follows your description)
  --location TEXT     where it happens: "a village near Alappuzha backwaters", "Munnar tea estate" ...
  --context TEXT      anything else: era, family, customs, what to teach, things to avoid ...
  --context-file F    same, read from a text file (for long descriptions)
  --name TEXT         series title (otherwise Claude names it)
  --original-cast     use Appu, Minnu, Kunjan and Chinnu instead of new characters
  --model NAME        Claude model for writing (default: your Claude Code default)

Places that can be drawn: forest, river, home, festival, beach, paddy, backwaters, temple, school,
village, hills, indoor. Any location you describe is shown as the closest of these and named in the story.
Characters can be people (child / adult / elder, Kerala clothes) or animals (elephant, parrot/crow, turtle,
squirrel, rabbit).

Output: series/<name>/story.json (edit it and re-run --render to change anything),
        series/<name>/STORIES.md and series/<name>/Episode_NN_*.mp4
Stories are written by Claude through the Claude Code command line (no API key needed).
"""
import argparse, glob, json, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "source"))
import cast  # noqa: E402
from cast import SPECIES, PALETTES, ACCESSORIES, PLACES, TIMES, WEATHERS  # noqa: E402

SERIES_DIR = os.path.join(ROOT, "series")
ACTIONS = ("jump hop dance wave point think nod shake kick happy sad cry scared surprised laugh").split()
MOVES = ("walk", "run", "enter", "exit", "fly", "land", "swim", "look")
PROPS = ("mango", "ball", "pot", "flowerpot", "nest", "brokennest", "pookalam", "cake", "pumpkin", "trophy",
         "trash", "umbrella", "kite", "lantern", "flower", "gift", "book", "basket")
PROP_MOVES = ("roll", "arc", "carry", "place", "break", "hide")

SYSTEM = """You write gentle, original Malayalam cartoon scripts for small children (ages 3-7) in Kerala.
Stories are warm and funny, never violent or truly scary, with a clear simple moral. Dialogue is simple,
natural spoken Malayalam (Malayalam script), short sentences a child understands, at most ~20 words per line.
You reply with ONE JSON object only: no markdown fences, no commentary."""


# ---------------------------------------------------------------- Claude
def claude_bin():
    found = [shutil.which("claude"), os.environ.get("CLAUDE_CODE_EXECPATH"),
             os.path.expanduser("~/.claude/local/claude")]
    found += sorted(glob.glob(os.path.expanduser(
        "~/.vscode-server/extensions/anthropic.claude-code-*/resources/native-binary/claude")), reverse=True)
    for f in found:
        if f and os.path.isfile(f) and os.access(f, os.X_OK):
            return f
    sys.exit("Claude Code command line not found. Install it (npm i -g @anthropic-ai/claude-code) and sign in once.")


def ask_claude(prompt, model=None, tries=3):
    cmd = [claude_bin(), "-p", "--output-format", "json", "--tools", "", "--no-session-persistence",
           "--strict-mcp-config", "--system-prompt", SYSTEM]
    if model:
        cmd += ["--model", model]
    err = ""
    for attempt in range(tries):
        with tempfile.TemporaryDirectory() as tmp:   # empty folder: no project files leak into the prompt
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=tmp, timeout=900)
        try:
            out = json.loads(r.stdout)
            if out.get("is_error"):
                raise ValueError(out.get("result") or "error")
            text = out["result"]
            return json.loads(text[text.index("{"):text.rindex("}") + 1])
        except Exception as ex:
            err = f"{ex} {r.stderr[-400:]}"
            print(f"   (retrying: {str(ex)[:120]})", flush=True)
    raise RuntimeError("Claude did not return a usable story: " + err)


# ---------------------------------------------------------------- prompts
def species_text():
    return "\n".join(f'  - {k} ({v["ml"]}): {v["can"]}; colors: {", ".join(PALETTES[k])}'
                     for k, v in SPECIES.items() if k != "human")


def human_text():
    H = cast.HUMAN
    return f"""  - human: a person. Give "look": {{"age": one of {list(H["age"])}, "gender": male/female,
      "skin": one of {list(H["skin"])}, "hair": one of {list(H["hair"])}, "hair_color": one of {list(H["hair_color"])},
      "outfit": one of {list(H["outfit"])}, "top": color, "bottom": color (colors: {", ".join(cast.COLOR_WORDS)}),
      "extras": any of {list(H["extras"])}}}
      (mundu = bare-chested dhoti with towel, typical for an old man at home; mundu_shirt = dhoti + shirt;
       pavada = girl's long skirt and blouse; uniform_boy/uniform_girl = school uniform; stick = walking stick)"""


def places_text():
    return "\n".join(f"  - {k}: {v}" for k, v in cast.PLACE_INFO.items())


def setting_rule(o, key, values):
    v = o[key]
    return f"ALWAYS {v}" if v != "mixed" else f"choose per episode/scene from: {', '.join(values)}"


def context_text(o):
    parts = [f"Theme / request from the parent: {o['theme'] or 'your choice: friendship, kindness, nature, Kerala life'}"]
    if o.get("cast_desc"):
        parts.append(f"Characters wanted (follow this closely): {o['cast_desc']}")
    if o.get("location"):
        parts.append(f"Where it happens (follow this closely): {o['location']}")
    if o.get("context"):
        parts.append(f"More context from the parent (follow it):\n{o['context']}")
    return "\n".join(parts)


def bible_prompt(o):
    if o.get("fixed_chars"):
        cast_part = f"Use exactly these characters (already fixed, copy them):\n{json.dumps(o['fixed_chars'], ensure_ascii=False)}"
    else:
        count = (f"exactly {o['characters']}" if o["characters_fixed"] or not o.get("cast_desc")
                 else "exactly the characters the parent describes (no extra main characters unless the parent asks; others can be mentioned by the narrator)")
        cast_part = f"""Create {count} main characters. The animation can only draw these kinds:
{human_text()}
{species_text()}
  (animals may also have "accessory": one of {list(ACCESSORIES)})
Any bird (crow, myna, sparrow ...) is drawn as "parrot" with a fitting color (black = crow).
Animals that can't be drawn (lion, dog, cat ...) can be talked about or appear off screen, but not as main characters.
Give each a Malayalam name (as a Kerala family would call them, e.g. അപ്പൂപ്പൻ, മുത്തശ്ശി, അമ്മു), an English
spelling, a clear personality and something they are good at."""
    return f"""Plan a new Malayalam kids cartoon series of {o['episodes']} episodes.
{context_text(o)}
{("Series title must be: " + o['name']) if o['name'] else "Give the series a catchy Malayalam title."}
{cast_part}
Places the animation can draw (pick the closest one for each scene; the real location name goes in "location"):
{places_text()}
Time of day: {setting_rule(o, "time", TIMES)}. Weather: {setting_rule(o, "weather", WEATHERS)}.
Place: {setting_rule(o, "place", PLACES)}.
Every episode is a different self-contained story with its own small problem, a funny or warm moment, and a moral.

Return JSON:
{{"name": "Malayalam series title", "name_en": "English title",
 "characters": [{{"name": "മലയാളം", "name_en": "English", "species": "human or an animal kind above",
   "look": {{...for humans...}}, "palette": "...for animals", "accessory": "...for animals",
   "personality": "...", "talent": "..."}}],
 "episodes": [{{"title": "Malayalam title", "en": "English title", "location": "specific place in English, e.g. Grandpa's veranda in Kuttanad",
   "place": "drawable place", "time": "...", "weather": "...",
   "outline": "4-6 sentence plot in English naming the characters", "moral_en": "..."}}]}}"""


def describe(c):
    if c["species"] == "human":
        lk = c["look"]
        return f'{lk["age"]} {lk["gender"]} person in {lk["outfit"].replace("_", " ")}' + (
            f' ({", ".join(lk["extras"])})' if lk["extras"] else "")
    return c["species"] + (" - CAN FLY" if cast.SPECIES[c["species"]]["rig"] == "bird" else "") + (
        " - CAN SWIM" if c["species"] == "turtle" else "")


def episode_prompt(o, bible, chars, i):
    ep = bible["episodes"][i]
    roster = "\n".join(f'  {c["code"]} = {c["name"]} ({c["name_en"]}), {describe(c)}: '
                       f'{c.get("personality", "")}; good at: {c.get("talent", "")}' for c in chars)
    others = "\n".join(f'  {k + 1}. {e["en"]}' for k, e in enumerate(bible["episodes"]))
    return f"""Write episode {i + 1} of {len(bible["episodes"])} of the Malayalam kids cartoon "{bible["name"]}".
{context_text(o)}
Characters (use the one-letter codes):
{roster}
All episodes: \n{others}
THIS episode: "{ep["title"]}" ({ep["en"]}). Outline: {ep["outline"]}
Location: {ep.get("location", "")}. Drawn as place: {ep["place"]}, time: {ep["time"]}, weather: {ep["weather"]}.
{"Mention the real location naturally in the narration." if o["narrator"] else "Let the characters mention where they are naturally (there is NO narrator)."} Places that can be drawn:
{places_text()}
Times: {", ".join(TIMES)}. Weather: {", ".join(WEATHERS)}.
{"Time must stay " + o["time"] + " in every scene." if o["time"] != "mixed" else ""}
{"Weather must stay " + o["weather"] + " in every scene." if o["weather"] != "mixed" else ""}
Let the weather and time of day matter in the story (rain, wind, darkness, sunset ...).

Write 12-16 lines. Line fields:
  "who": {'a character code, "N" (narrator) or "X" (everyone together)' if o["narrator"] else 'a character code or "X" (everyone together). There is NO narrator: never use "N"'}
  "text": the Malayalam line (spoken by TTS, so no emoji, no stage notes in it)
  optional "on": codes of characters on screen from this line on, e.g. "AB" (default: all; keep it the same unless someone arrives/leaves)
  optional "place"/"time"/"weather": change of scene from this line on
  optional "prop": one object shown in the middle of the scene from this line on, or "-" to remove it.
     Props that can be drawn: {", ".join(PROPS)}
  optional "act": stage directions, {{"<code or *>": "cmd, cmd@seconds"}}. Commands:
     moves: walk X | run X | enter [X] [L|R] | exit [L|R] | look L|R|<code>   (X = 0.05..0.95 of screen width)
     fly X [ALT] | land  (flying characters only, ALT 0-300 px)   swim X  (swimmers only, place river/backwaters)
     gestures/feelings: {" ".join(ACTIONS)}  (kick: elephants and people only; old people move slowly)
     "@2" delays a command by 2 seconds inside the line. Use 1-2 commands per character, only when it helps.
  optional "propmove": roll X | arc X [ALT] | carry <code> | place X | break (pot only) | hide
  optional "fish": true  (fish jumping in the river/backwaters)
Characters stand at their own spots ({", ".join(f'{c["code"]}={x:.2f}' for c, x in zip(chars, homes([c["code"] for c in chars]).values()))});
keep them apart when walking (the elephant and turtle are big), and don't send two characters to the same spot.
{'The narrator "N" can describe things that can\'t be drawn (other animals, people far away, memories).' if o["narrator"] else
'Tell the whole story through what the characters say to each other: they react to what happens, say what they see and feel, and describe things that cannot be drawn (other animals, people far away, memories).'}
Every line should have an "act" for the speaker that matches the feeling (happy, sad, surprised, wave, point ...).
The story ends happily. {"Do not repeat the moral as a long speech." if o["narrator"] or o.get("moral", True) else
"The LAST line: one character (usually the eldest or wisest) turns to the children watching and sums up in 1-2 short, warm sentences what we learned today."}
{"A narrator reads the moral on a card after the story, so the characters must NOT sum up the lesson or speak to the children watching; end on a happy story moment." if o.get("moral", True) and not o["narrator"] else ""}

Return JSON:
{{"title": "{ep["title"]}", "en": "{ep["en"]}", "location": "...", "moral": "Malayalam moral, one short sentence", "moral_en": "...",
 "summary": "one English sentence", "lines": [{{"who": "N", "text": "...", "act": {{"*": "hop"}}}}, ...]}}"""


# ---------------------------------------------------------------- cleaning Claude's answer
def assign_codes(chars):
    used = set("NX")
    for c in chars:
        first = (c.get("name_en") or "Z")[0].upper()
        code = first if first.isalpha() and first not in used else next(ch for ch in "ABCDEFGHIJKLMOPQRSTUVWYZ" if ch not in used)
        c["code"] = code
        used.add(code)
    return chars


BIRDS = ("crow", "myna", "sparrow", "bird", "kingfisher", "peacock", "hen", "parrot")


def clean_chars(raw, n):
    chars = []
    for i, c in enumerate(raw[:n]):
        sp = str(c.get("species") or "").strip().lower()
        if sp in ("person", "man", "woman", "boy", "girl", "child", "grandfather", "grandmother"):
            sp = "human"
        if sp in BIRDS:
            sp = "parrot"
        if sp not in SPECIES:
            sp = "human" if c.get("look") else list(SPECIES)[i % 5]
        ch = dict(name=str(c.get("name") or f"കൂട്ടുകാരൻ {i + 1}").strip(),
                  name_en=str(c.get("name_en") or f"Friend{i + 1}").strip(), species=sp,
                  personality=c.get("personality", ""), talent=c.get("talent", ""))
        if sp == "human":
            ch["look"] = c.get("look") or {}
        else:
            ch["palette"] = c.get("palette") if c.get("palette") in PALETTES[sp] else None
            ch["accessory"] = c.get("accessory") if c.get("accessory") in ACCESSORIES else "none"
        chars.append(ch)
    # different colors for same-species animals
    for sp in PALETTES:
        same = [c for c in chars if c["species"] == sp]
        free = [p for p in PALETTES[sp] if p not in {c["palette"] for c in same}]
        seen = set()
        for c in same:
            if not c["palette"] or c["palette"] in seen:
                c["palette"] = free.pop(0) if free else list(PALETTES[sp])[len(seen) % len(PALETTES[sp])]
            seen.add(c["palette"])
    used = []
    chars = [cast.finish_char(c, i, used) for i, c in enumerate(chars)]   # normalize looks, voices
    return assign_codes(chars)


def pick(v, allowed, default):
    v = str(v or "").strip().lower()
    return v if v in allowed else default


def num(s, lo, hi):
    return min(hi, max(lo, float(s)))


def clean_cmds(code, cmds, codes, here, pl):
    """Keep only stage directions the animator understands; fix or drop the rest."""
    out = []
    for tok in str(cmds).split(","):
        tok = tok.strip()
        if not tok:
            continue
        delay = ""
        if "@" in tok:
            tok, d = tok.split("@", 1)
            try:
                delay = "@" + str(round(num(d, 0, 6), 2))
            except ValueError:
                pass
        parts = tok.split()
        if not parts:
            continue
        cmd, args = parts[0].lower(), parts[1:]
        try:
            who = [code] if code != "*" else list(here)
            if code == "*" and cmd in ("walk", "run", "enter", "fly", "swim"):
                continue   # everyone to the same x would pile them up
            if cmd in ACTIONS:
                if cmd == "kick" and any(CH[w]["species"] not in ("elephant", "human") for w in who):
                    cmd = "jump"
                out.append(cmd + delay)
            elif cmd in ("walk", "run"):
                out.append(f"{cmd} {num(args[0], 0.1, 0.9):.3g}{delay}")
            elif cmd == "enter":
                a = [f"{num(args[0], 0.1, 0.9):.3g}"] if args and args[0][0].isdigit() else []
                side = [x.upper() for x in args if x.upper() in ("L", "R")][:1]
                out.append(" ".join(["enter"] + a + side) + delay)
            elif cmd == "exit":
                side = [x.upper() for x in args if x.upper() in ("L", "R")][:1]
                out.append(" ".join(["exit"] + side) + delay)
            elif cmd == "look":
                t = args[0].upper() if args else ""
                if t in ("L", "R") or t in codes:
                    out.append(f"look {t}{delay}")
            elif cmd == "fly":
                alt = f" {num(args[1], 0, 300):.0f}" if len(args) > 1 else ""
                if all(cast.SPECIES[CH[w]["species"]]["rig"] == "bird" for w in who):
                    out.append(f"fly {num(args[0], 0.1, 0.9):.3g}{alt}{delay}")
                else:
                    out.append(f"walk {num(args[0], 0.1, 0.9):.3g}{delay}")
            elif cmd == "land":
                if all(cast.SPECIES[CH[w]["species"]]["rig"] == "bird" for w in who):
                    out.append("land" + delay)
            elif cmd == "swim":
                if pl in cast.WATER and all(CH[w]["species"] == "turtle" for w in who):
                    out.append(f"swim {num(args[0], 0.1, 0.9):.3g}{delay}")
        except (ValueError, IndexError):
            continue
    return ", ".join(out)


def clean_propmove(s, codes, prop):
    out = []
    for tok in str(s).split(","):
        tok = tok.strip()
        delay = ""
        if "@" in tok:
            tok, d = tok.split("@", 1)
            try:
                delay = "@" + str(round(num(d, 0, 6), 2))
            except ValueError:
                pass
        parts = tok.split()
        if not parts or parts[0] not in PROP_MOVES:
            continue
        c, a = parts[0], parts[1:]
        try:
            if c in ("roll", "place"):
                out.append(f"{c} {num(a[0], 0.1, 0.9):.3g}{delay}")
            elif c == "arc":
                out.append(f"arc {num(a[0], 0.1, 0.9):.3g}" + (f" {num(a[1], 0, 300):.0f}" if len(a) > 1 else "") + delay)
            elif c == "carry" and a and a[0].upper() in codes:
                out.append(f"carry {a[0].upper()}{delay}")
            elif c == "break" and prop == "pot":
                out.append("break" + delay)
            elif c == "hide":
                out.append("hide" + delay)
        except (ValueError, IndexError):
            continue
    return ", ".join(out)


CH = {}
def homes(codes):
    return dict(zip(codes, cast.layout([CH[c] for c in codes])))


def space_out(ep, codes):
    """Move walking targets so ground characters never end up standing inside each other."""
    home = homes(codes)
    pos, here, swimming = dict(home), ep["cast"], set()

    def ground(c):
        return True

    def free_spot(c, x):
        others = [(pos[o], cast.half(CH[o])) for o in here if o != c and ground(o)]
        me = cast.half(CH[c])
        ok = lambda v: all(abs(v - ox) >= me + oh + 0.01 for ox, oh in others)
        for k in range(0, 40):
            for v in ((x + 0.02 * k, x - 0.02 * k) if k else (x,)):
                if 0.1 <= v <= 0.9 and ok(v):
                    return v
        return None

    for ln in ep["lines"]:
        opt = ln[2] if len(ln) > 2 else {}
        if "s" in opt:
            pos, swimming = dict(home), set()
        new = opt.get("c", here)
        for c in new:
            if c not in here:
                pos[c] = home[c]
        here = new
        acts = opt.get("a", {})
        for c in [c for c in codes if c in acts]:
            toks = []
            for tok in acts[c].split(", "):
                body, _, delay = tok.partition("@")
                parts = body.split()
                if parts[0] == "swim":
                    v = free_spot(c, float(parts[1]))
                    if v is None:
                        continue
                    parts[1] = f"{v:.3g}"
                    pos[c] = v
                elif parts[0] in ("walk", "run") or (parts[0] == "enter" and len(parts) > 1 and parts[1][0].isdigit()):
                    swimming.discard(c)
                    if ground(c):
                        v = free_spot(c, float(parts[1]))
                        if v is None:
                            continue
                        parts[1] = f"{v:.3g}"
                    pos[c] = float(parts[1])
                elif parts[0] == "fly":
                    v = free_spot(c, float(parts[1]))
                    if v is None:
                        continue
                    parts[1] = f"{v:.3g}"
                    pos[c] = v
                toks.append(" ".join(parts) + (("@" + delay) if delay else ""))
            if toks:
                acts[c] = ", ".join(toks)
            else:
                del acts[c]
        if "a" in opt and not acts:
            del opt["a"]
    return ep


def clean_episode(raw, plan, o, codes):
    """Turn Claude's episode JSON into the engine's (speaker, text, options) lines."""
    def fixed(key, v, allowed, default):
        return o[key] if o[key] != "mixed" else pick(v, allowed, default)
    pl = fixed("place", plan.get("place"), PLACES, "forest")
    tm = fixed("time", plan.get("time"), TIMES, "day")
    wx = fixed("weather", plan.get("weather"), WEATHERS, "sunny")
    scene0 = cast.make_scene(pl, tm, wx)
    here = "".join(codes)
    lines, prop, start_cast, pending = [], None, None, {}
    for ln in raw.get("lines", []):
        who = str(ln.get("who", "N")).strip().upper()[:1]
        text = re.sub(r"\s+", " ", str(ln.get("text", ""))).strip()
        if not text or (who not in codes and who not in "NX"):
            continue
        if who == "N" and not o["narrator"]:
            who = None                       # no narrator: keep only this line's stage changes (folded below)
        opt = {}
        npl = fixed("place", ln.get("place"), PLACES, pl) if ln.get("place") else pl
        ntm = fixed("time", ln.get("time"), TIMES, tm) if ln.get("time") else tm
        nwx = fixed("weather", ln.get("weather"), WEATHERS, wx) if ln.get("weather") else wx
        if (npl, ntm, nwx) != (pl, tm, wx):
            if lines:
                opt["s"] = cast.make_scene(npl, ntm, nwx)
            else:
                scene0 = cast.make_scene(npl, ntm, nwx)
        pl, tm, wx = npl, ntm, nwx
        on = ln.get("on")
        if on:
            new = "".join(c for c in codes if c in str(on).upper())
            if who in codes and who not in new:
                new = "".join(c for c in codes if c in new + who)
            if new and new != here:
                opt["c"] = new
                here = new
        elif who in codes and who not in here:
            here = "".join(c for c in codes if c in here + who)
            opt["c"] = here
        if start_cast is None:
            start_cast = here
            opt.pop("c", None)
        p = ln.get("prop")
        if p == "-" and prop:
            opt["p"], prop = "-", None
        elif p in PROPS and p != prop:
            opt["p"], prop = p, p
        acts = {}
        for k, v in (ln.get("act") or {}).items():
            k = str(k).strip().upper() if k != "*" else "*"
            if k == "*" or k in here:
                c = clean_cmds(k, v, codes, here, pl)
                if c:
                    acts[k] = c
        if acts:
            opt["a"] = acts
        if ln.get("propmove") and prop:
            pm = clean_propmove(ln["propmove"], here, prop)
            if pm:
                opt["pm"] = pm
        if ln.get("fish") and pl in cast.WATER:
            opt["fx"] = "fish"
        if pending:                          # stage changes from a dropped narrator line come first
            acts = dict(pending.get("a") or {})
            for k, v in (opt.get("a") or {}).items():
                acts[k] = acts[k] + ", " + v if k in acts else v
            opt = dict(pending, **{k: v for k, v in opt.items() if k != "a"}, **({"a": acts} if acts else {}))
            pending = {}
        if who is None:
            pending = opt
            continue
        lines.append([who, text, opt] if opt else [who, text])
    if len(lines) < 4:
        raise ValueError("episode too short")
    return space_out(dict(title=str(raw.get("title") or plan["title"]), en=str(raw.get("en") or plan["en"]),
                location=str(raw.get("location") or plan.get("location") or ""),
                scene=scene0, cast=start_cast or "".join(codes),
                moral=str(raw.get("moral") or ""), moral_en=str(raw.get("moral_en") or plan.get("moral_en", "")),
                summary=str(raw.get("summary") or plan.get("outline", "")), lines=lines), codes)


# ---------------------------------------------------------------- series
def slugify(s):
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s[:40] or "series"


def describe_full(c):
    if c["species"] == "human":
        lk = c["look"]
        return (f'{lk["age"]} {lk["gender"]}, {lk["skin"]} skin, {lk["hair_color"]} {lk["hair"]} hair, '
                f'{lk["outfit"].replace("_", " ")} ({lk["top"]}/{lk["bottom"]})' + (f', {", ".join(lk["extras"])}' if lk["extras"] else ""))
    return f'{c["species"]}, {c["palette"]}, {c["accessory"]}'


def write_stories_md(S, path):
    names = {c["code"]: c["name"] for c in S["characters"]}
    names.update(N="കഥാകാരൻ", X="എല്ലാവരും")
    rq = S["request"]
    out = [f"# {S['name']} ({S.get('name_en', '')})", ""]
    for k, label in (("theme", "Theme"), ("cast_desc", "Characters asked for"), ("location", "Location"), ("context", "Context")):
        if rq.get(k):
            out.append(f"**{label}:** {rq[k]}  ")
    out += ["", "## Characters", ""]
    for c in S["characters"]:
        out.append(f"- **{c['name']}** ({c['name_en']}, `{c['code']}`): {describe_full(c)}. "
                   f"{c.get('personality', '')} Good at: {c.get('talent', '')}")
    for i, ep in enumerate(S["episodes"], 1):
        pl, tm, wx = cast.scene_parts(ep["scene"])
        loc = f"{ep['location']} - " if ep.get("location") else ""
        out += ["", f"## {i}. {ep['title']} ({ep['en']})", "", f"*{loc}drawn as {pl}, {tm}, {wx}*  ", ep["summary"], "",
                f"**ഗുണപാഠം:** {ep['moral']} ({ep['moral_en']})", ""]
        for ln in ep["lines"]:
            out.append(f"- **{names.get(ln[0], ln[0])}:** {ln[1]}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def make_series(o):
    who = ("the original four" if o.get("fixed_chars") else
           f"{o['characters']}" if o["characters_fixed"] or not o.get("cast_desc") else "your")
    print(f"Planning {o['episodes']} episodes with {who} characters...", flush=True)
    bible = ask_claude(bible_prompt(o), o["model"])
    if o.get("fixed_chars"):
        chars = [dict(c) for c in cast.LEGACY]
        for c, src in zip(chars, o["fixed_chars"]):
            c.update(personality=src["personality"], talent=src["talent"])
    else:
        want = o["characters"] if o["characters_fixed"] or not o.get("cast_desc") else 1
        chars = clean_chars(bible.get("characters", []), o["characters"] if want > 1 else 6)
        if len(chars) < want:
            raise RuntimeError("Claude returned too few characters; try again.")
    bible["episodes"] = (bible.get("episodes") or [])[:o["episodes"]]
    if len(bible["episodes"]) < o["episodes"]:
        raise RuntimeError("Claude planned too few episodes; try again.")
    if o["name"]:
        bible["name"] = o["name"]
    CH.clear()
    CH.update({c["code"]: c for c in chars})
    codes = [c["code"] for c in chars]
    for c in chars:
        print(f"  {c['code']}  {c['name']} ({c['name_en']}) - {describe_full(c)}")
    print(f"Series: {bible.get('name')} ({bible.get('name_en', '')})", flush=True)

    def one(i):
        plan = bible["episodes"][i]
        for attempt in range(3):
            try:
                ep = clean_episode(ask_claude(episode_prompt(o, bible, chars, i), o["model"]), plan, o, codes)
                print(f"  written: episode {i + 1}  {ep['title']} ({ep['en']}), {len(ep['lines'])} lines", flush=True)
                return ep
            except (ValueError, KeyError) as ex:
                print(f"   (episode {i + 1} retry: {ex})", flush=True)
        raise RuntimeError(f"episode {i + 1} could not be written")

    print("Writing scripts...", flush=True)
    with ThreadPoolExecutor(4) as pool:
        eps = list(pool.map(one, range(len(bible["episodes"]))))
    folder = os.path.join(SERIES_DIR, slugify(bible.get("name_en") or o["theme"] or "series"))
    base, k = folder, 2
    while os.path.exists(folder):
        folder, k = f"{base}_{k}", k + 1
    os.makedirs(folder)
    S = dict(name=bible.get("name") or "പുതിയ കഥകൾ", name_en=bible.get("name_en", ""), created=date.today().isoformat(),
             request={k: v for k, v in o.items() if k in ("episodes", "characters", "weather", "time", "place", "theme",
                                                         "prompt", "cast_desc", "location", "context") and v},
             characters=[{k: v for k, v in c.items() if k not in ("colors",)} for c in chars], episodes=eps,
             audio=dict(dict(voices="gtts", ambience=True), **(o.get("audio") or {})),
             style=dict(subtitles=o.get("subtitles", False), narrator=o.get("narrator", False), moral=o.get("moral", True)))
    with open(os.path.join(folder, "story.json"), "w", encoding="utf-8") as f:
        json.dump(S, f, ensure_ascii=False, indent=1)
    write_stories_md(S, os.path.join(folder, "STORIES.md"))
    cast.load_series(folder)      # sanity check: the engine can load it
    print(f"\nStory saved: {os.path.relpath(folder, ROOT)}/story.json  (readable: STORIES.md)")
    return folder


def render(folder, nums=None, audio=None, style=None):
    import cartoon
    print(f"\nRendering {os.path.relpath(folder, ROOT)} (each episode takes a few minutes)...", flush=True)
    cartoon.render(nums, folder, audio=audio, style=style)


# ---------------------------------------------------------------- CLI
def ask(q, default, allowed=None, conv=str):
    while True:
        v = input(f"{q} [{default}]: ").strip() or str(default)
        try:
            v = conv(v)
        except ValueError:
            continue
        if allowed is None or v in allowed:
            return v
        print("   choose one of: " + ", ".join(map(str, allowed)))


def main():
    ap = argparse.ArgumentParser(description="Generate a new Malayalam cartoon series", epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", nargs="*", help="free-text request (optional)")
    ap.add_argument("--episodes", type=int)
    ap.add_argument("--characters", type=int)
    ap.add_argument("--weather", choices=WEATHERS + ("mixed",))
    ap.add_argument("--time", choices=TIMES + ("mixed",))
    ap.add_argument("--place", choices=PLACES + ("mixed",))
    ap.add_argument("--theme", default="")
    ap.add_argument("--cast", default="", help="describe the characters (people and/or animals)")
    ap.add_argument("--location", default="", help="where the stories happen")
    ap.add_argument("--context", default="", help="any other context for the stories")
    ap.add_argument("--context-file", help="read extra context from a text file")
    ap.add_argument("--name", default="")
    ap.add_argument("--original-cast", action="store_true")
    ap.add_argument("--model")
    ap.add_argument("--story-only", action="store_true", help="write story.json but don't render videos")
    ap.add_argument("--render", metavar="FOLDER", help="render an existing series folder")
    ap.add_argument("--voices", choices=("auto", "edge", "gtts"),
                    help="gtts (default) = the original Google voice; edge = Microsoft voices (pip install edge-tts)")
    ap.add_argument("--ambience", action=argparse.BooleanOptionalAction, default=None,
                    help="background sounds: rain, wind, birds, crickets, water ... (default on)")
    ap.add_argument("--subtitles", action=argparse.BooleanOptionalAction, default=None, help="show subtitles (default off)")
    ap.add_argument("--narrator", action=argparse.BooleanOptionalAction, default=None,
                    help="use a narrator in the story (default off: only the characters talk)")
    ap.add_argument("--moral", action=argparse.BooleanOptionalAction, default=None,
                    help="narrator reads today's lesson at the end (default on); --no-moral: a character sums it up instead")
    a = ap.parse_args()
    style = {k: v for k, v in (("subtitles", a.subtitles), ("narrator", a.narrator), ("moral", a.moral))
             if v is not None} or None
    audio = {k: v for k, v in (("voices", a.voices), ("ambience", a.ambience)) if v is not None} or None

    if a.render:
        render(a.render, [int(x) for x in a.prompt] or None, audio, style)
        return
    prompt = " ".join(a.prompt).strip()
    interactive = sys.stdin.isatty() and not any([prompt, a.episodes, a.characters, a.weather, a.time, a.theme,
                                                   a.cast, a.location, a.context, a.context_file])
    if interactive:
        print("New cartoon series - press Enter to accept the [default].\n")
        a.episodes = ask("How many episodes", 5, range(1, 21), int)
        a.original_cast = ask("New characters or the original four (new/original)", "new", ("new", "original")) == "original"
        if not a.original_cast:
            a.cast = input("Describe the characters, e.g. 'an old Kerala grandfather and a 6 year old girl'\n"
                           "  (Enter = Claude invents them): ").strip()
            if not a.cast:
                a.characters = ask("How many characters (2-6)", 4, range(2, 7), int)
        a.location = input("Where does it happen, e.g. 'a village near Alappuzha backwaters' (Enter = Claude decides): ").strip()
        a.weather = ask("Weather (" + " / ".join(WEATHERS) + " / mixed)", "mixed", WEATHERS + ("mixed",))
        a.time = ask("Day or night (" + " / ".join(TIMES) + " / mixed)", "mixed", TIMES + ("mixed",))
        a.place = ask("Place (" + " / ".join(PLACES) + " / mixed)", "mixed", PLACES + ("mixed",))
        a.theme = input("Theme or story idea (any language, Enter = Claude decides): ").strip()
        a.context = input("Anything else? era, customs, what to teach ... (Enter = nothing): ").strip()
        a.story_only = ask("Render videos now (y/n)", "y", ("y", "n")) == "n"

    if prompt:   # numbers written in the free prompt count when the flag wasn't given
        m = re.search(r"(\d+)\s*(episodes?|എപ്പിസോഡ്|ഭാഗ)", prompt)
        a.episodes = a.episodes or (int(m.group(1)) if m else None)
        m = re.search(r"(\d+)\s*(characters?|friends?|animals?|കഥാപാത്ര)", prompt)
        a.characters = a.characters or (int(m.group(1)) if m else None)
    context = a.context
    if a.context_file:
        with open(a.context_file, encoding="utf-8") as f:
            context = (context + "\n" + f.read()).strip()
    o = dict(episodes=max(1, min(20, a.episodes or 5)), characters=max(1, min(6, a.characters or 4)),
             characters_fixed=bool(a.characters), weather=a.weather or "mixed", time=a.time or "mixed",
             place=a.place or "mixed", theme=" | ".join(x for x in (a.theme, prompt) if x), prompt=prompt,
             name=a.name, model=a.model, cast_desc=a.cast, location=a.location, context=context, audio=audio,
             narrator=bool(a.narrator), subtitles=bool(a.subtitles), moral=a.moral is not False)
    if prompt and not a.cast and not a.characters:
        o["cast_desc"] = "as described in the request, if it names any characters"
    if a.original_cast:
        o["characters"] = 4
        o["fixed_chars"] = [dict(code=c["code"], name=c["name"], name_en=c["name_en"], species=c["species"],
                                 personality=p, talent=t) for c, (p, t) in zip(cast.LEGACY, [
            ("kind, gentle baby elephant with a red cap", "strong trunk, can lift and spray water"),
            ("chatty green parrot who loves singing", "flies and sees far"),
            ("slow but wise turtle with glasses", "swims fast, patient thinker"),
            ("quick, playful little squirrel", "climbs trees, finds things")])]
    folder = make_series(o)
    if a.story_only:
        print(f"Render later with:  python3 make_series.py --render {os.path.relpath(folder, ROOT)}")
    else:
        render(folder, audio=audio)
        print(f"\nDone. Videos are in {os.path.relpath(folder, ROOT)}/")


if __name__ == "__main__":
    main()
