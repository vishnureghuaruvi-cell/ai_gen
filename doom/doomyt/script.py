"""Turn a reviewed facts.md into narration + image choices. Claude may only use what is in the facts file."""
import json
import re
from datetime import date

URL_RE = re.compile(r"\s*\(?https?://\S+\)?")
NUM_RE = re.compile(r"(?<![A-Za-z])\d[\d,]*(?:\.\d+)?")
IMAGE_RE = re.compile(r"^image:\s*(movie|tv|person|commons|file|ai)\s*\|\s*(.+)$", re.I)
IMAGE_TYPES = ["commons", "ai", "file"]


# ---------- facts.md ----------
def parse_facts(md: str) -> list[dict]:
    """[{heading, bullets:[{text, source}], images:[{type, query}]}].

    '## heading' starts a group, '- fact (url)' is a fact, 'image: movie | Thor' picks an image for the group."""
    groups, cur = [], None
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("## "):
            cur = {"heading": s[3:].strip(), "bullets": [], "images": []}
            groups.append(cur)
        elif cur is None:
            continue
        elif m := IMAGE_RE.match(s.lstrip("-* ")):
            cur["images"].append({"type": m.group(1).lower(), "query": m.group(2).strip()})
        elif s.startswith(("- ", "* ")):
            urls = re.findall(r"https?://(?:[^\s()]|\([^\s()]*\))+", s)
            cur["bullets"].append({"text": URL_RE.sub("", s[2:]).strip(), "source": urls[0] if urls else None})
    return [g for g in groups if g["bullets"]]


def sources(groups: list[dict]) -> list[str]:
    seen = []
    for g in groups:
        for b in g["bullets"]:
            if b["source"] and b["source"] not in seen:
                seen.append(b["source"])
    return seen


# ---------- number check ----------
def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in NUM_RE.findall(text)}


def check_numbers(script: dict, facts_text: str, extra: set[str]) -> list[str]:
    """Numbers spoken that are not in the facts (stops made-up dates, ages, box office)."""
    allowed = _numbers(facts_text) | extra | {str(i) for i in range(0, 11)}
    spoken = " ".join([script["hook"], script["outro"]] + [s["narration"] for s in script["sections"]])
    return sorted(_numbers(spoken) - allowed)


# ---------- Claude ----------
def _system(short: bool) -> str:
    length = ("110-140 words in total (about 45-55 seconds), in 2-3 sections" if short
              else "650-900 words in total (about 4-6 minutes), in 4-7 sections")
    return f"""You write narration for a fan-made YouTube explainer series about a Marvel movie.
An AI presenter reads it on camera while real images play full screen. There is no on-screen text.

Rules:
- Use ONLY the facts provided. Never add names, dates, numbers, plot details or quotes that are not in them.
- Bullets marked RUMOR: or THEORY: must be spoken as rumors or theories ("fans think", "it's rumored"),
  never as fact. Do not invent new rumors.
- Write numbers as digits exactly as they appear in the facts.
- Spoken style: like a friendly host talking to camera. Energetic but clear, short sentences, "you",
  no markdown, no emojis. Never refer to on-screen text.
- hook: 1-2 sentences that make people keep watching, using a real fact. Do not say "welcome back".
- sections: {length}. heading is 2-5 words (used for chapters).
- outro: 1-2 sentences. Ask one question for the comments and mention the next episode if one is given.
- Images: for the hook, each section and the outro, give 2-4 image choices that show exactly what is being
  said, most important first. Mix the types. type is one of:
    file    = one of the user's own images (official stills/screenshots), by exact file name from the list
              given. Use these first whenever one fits what is being said.
    commons = a search for a real, freely licensed photo on Wikimedia Commons: real people (actors,
              directors, comic creators), real events (San Diego Comic-Con, D23), places. e.g.
              "Robert Downey Jr. Comic-Con", "Jack Kirby", "Hall H San Diego Comic-Con".
    ai      = a scene to be painted by an image AI, for ideas and moods with no real photo: one vivid sentence
              describing subject, setting, lighting and camera, e.g. "a lone armored figure in a green cloak
              standing on a cliff above a burning medieval city at dusk, wide shot".
              Strict rules for ai: never a real person or a name of anyone; never a named Marvel character,
              logo or costume (no "Doctor Doom", "Iron Man", "Avengers"); describe generic, original
              designs instead ("a masked ruler in iron armor"); no text, letters or signs.
  If the facts file has "image:" lines for a group, use those first.
- titles: 3 YouTube titles under 70 characters, each starting with the main search phrase given.
  No clickbait the video does not deliver; no ALL CAPS sentences.
- thumbnail_text: 2-4 punchy words. thumbnail_image: one image choice (same types) for the thumbnail;
  prefer a dramatic "ai" scene or a striking "file" image.
- pinned_comment: a question to spark replies.
- summary: 2 sentences for the top of the YouTube description, containing the main search phrase."""


_IMGS = {"type": "array", "items": {
    "type": "object",
    "properties": {"type": {"type": "string", "enum": IMAGE_TYPES}, "query": {"type": "string"}},
    "required": ["type", "query"], "additionalProperties": False}}

SCHEMA = {
    "type": "object",
    "properties": {
        "titles": {"type": "array", "items": {"type": "string"}},
        "thumbnail_text": {"type": "string"},
        "thumbnail_image": _IMGS["items"],
        "hook": {"type": "string"},
        "hook_images": _IMGS,
        "sections": {"type": "array", "items": {
            "type": "object",
            "properties": {"heading": {"type": "string"}, "narration": {"type": "string"}, "images": _IMGS},
            "required": ["heading", "narration", "images"], "additionalProperties": False}},
        "outro": {"type": "string"},
        "outro_images": _IMGS,
        "pinned_comment": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["titles", "thumbnail_text", "thumbnail_image", "hook", "hook_images", "sections",
                 "outro", "outro_images", "pinned_comment", "summary"],
    "additionalProperties": False,
}


def write_with_claude(ctx: dict, facts_md: str, short: bool, feedback: str = "") -> dict:
    import anthropic

    client = anthropic.Anthropic()
    prompt = (f"Series: {ctx['series']}, episode {ctx['ep']['id']}: {ctx['ep']['title']}\n"
              f"Movie: {ctx['movie']}\nAngle: {ctx['ep']['angle']}\n"
              f"Main search phrase: {ctx['search_phrase']}\n"
              f"Release date: {ctx['release_date']} (never mention how many days are left)\n"
              f"Next episode: {ctx['next_title'] or 'none'}\n"
              f"User's image files: {', '.join(ctx['files']) or 'none'}\n\n"
              f"FACTS (the only allowed source):\n{URL_RE.sub('', facts_md)}")
    if feedback:
        prompt += "\n\n" + feedback
    resp = client.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=_system(short),
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise SystemExit("Claude declined to write this script. Try --no-ai.")
    if resp.stop_reason == "max_tokens":
        raise SystemExit("Script was cut off (max_tokens). Try again.")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


# ---------- no-AI fallback ----------
HEDGES = ("theory", "theories", "fans ", "rumor", "reportedly", "predict", "some outlets", "some think", "others think")


def _spoken(text: str) -> str:
    m = re.match(r"^(RUMOR|THEORY):\s*(.*)$", text)
    if m:  # already hedged ("fans think...", "we predict...") -> say it as written; otherwise add a lead-in
        kind, body = m.groups()
        text = body if any(h in body.lower() for h in HEDGES) else \
            ("Here's a rumor: " if kind == "RUMOR" else "Here's a fan theory: ") + body
    return text if text.endswith((".", "!", "?")) else text + "."


def write_template(ctx: dict, groups: list[dict], short: bool) -> dict:
    ep = ctx["ep"]
    movie = {"type": "ai", "query": "a dark throne room of an iron fortress lit by green fire, cinematic wide shot"}
    if short:
        groups = [{**g, "bullets": g["bullets"][:2]} for g in groups[:3]]
    sections = [{"heading": g["heading"][:40],
                 "narration": " ".join(_spoken(b["text"]) for b in g["bullets"]),
                 "images": g["images"] or [{"type": "ai", "query": f"cinematic scene, {g['heading']}, dramatic lighting"}]}
                for g in groups]
    first = groups[0]["bullets"][0]["text"] if groups else ep["title"]
    nxt = f" Next up: {ctx['next_title']}." if ctx["next_title"] else ""
    return {
        "titles": [ep["title"], f"{ep['title']} (Explained)", f"{ctx['search_phrase'].title()}: {ep['title']}"],
        "thumbnail_text": " ".join(ep["title"].split(":")[-1].split()[:5]),
        "thumbnail_image": (groups[0]["images"] or [movie])[0],
        "hook": f"{ep['title']}. Here's what you need to know. {_spoken(first)}",
        "hook_images": (groups[0]["images"] if groups else []) + [movie],
        "sections": sections,
        "outro": f"What do you think? Tell me in the comments.{nxt}",
        "outro_images": [movie],
        "pinned_comment": "What are you most excited to see in Doomsday?",
        "summary": (f"{ep['title']}: {ctx['search_phrase']} explained in plain English. "
                    f"Part {int(ep['id'])} of the {ctx['series']} series.") if int(ep["id"]) else
                   f"One verified fact before {ctx['movie']}.",
    }


# ---------- hand-written script (script.md / script_short.md) ----------
def parse_script(md: str) -> dict:
    """Header lines (title:, thumbnail:, thumbnail_image:, pinned:, summary:), then '## Hook', '## <section>'..., '## Outro'.
    Each block: narration paragraphs + 'image: type | query' lines."""
    head, blocks, cur = {"titles": []}, [], None
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("<!--") or not s and cur is None:
            continue
        if s.startswith("## "):
            cur = {"heading": s[3:].strip(), "text": [], "images": []}
            blocks.append(cur)
        elif cur is None:
            k, _, v = s.partition(":")
            k, v = k.strip().lower(), v.strip()
            if k == "title":
                head["titles"].append(v)
            elif k == "thumbnail_image":
                t, _, q = v.partition("|")
                head["thumbnail_image"] = {"type": t.strip().lower(), "query": q.strip()}
            elif k in ("thumbnail", "pinned", "summary"):
                head[{"thumbnail": "thumbnail_text", "pinned": "pinned_comment"}.get(k, k)] = v
        elif m := IMAGE_RE.match(s):
            cur["images"].append({"type": m.group(1).lower(), "query": m.group(2).strip()})
        elif s:
            cur["text"].append(s)
    text = {b["heading"].lower(): b for b in blocks}
    if "hook" not in text or "outro" not in text:
        raise SystemExit("script.md needs a '## Hook' and an '## Outro' block.")
    body = lambda b: " ".join(b["text"])  # noqa: E731
    secs = [b for b in blocks if b["heading"].lower() not in ("hook", "outro")]
    return {**{"thumbnail_text": "", "pinned_comment": "", "summary": ""}, **head,
            "thumbnail_image": head.get("thumbnail_image") or (text["hook"]["images"] or [{"type": "ai", "query": "an iron mask on a throne lit by green fire"}])[0],
            "hook": body(text["hook"]), "hook_images": text["hook"]["images"],
            "sections": [{"heading": b["heading"], "narration": body(b), "images": b["images"]} for b in secs],
            "outro": body(text["outro"]), "outro_images": text["outro"]["images"]}


def make_script(ctx: dict, facts_md: str, short: bool, use_ai: bool, force: bool, folder=None, hand_file=None) -> dict:
    groups = parse_facts(facts_md)
    if not groups:
        raise SystemExit("No facts found. facts.md needs '## Heading' lines followed by '- fact (source URL)' bullets.")
    extra = {str(int(ctx["ep"]["id"])), str(date.today().year), "60"} | {str(n) for n in range(1, 10)}
    hand = hand_file or (folder / ("script_short.md" if short else "script.md") if folder else None)
    if hand and hand.exists():
        print(f"      using the hand-written {hand.name}")
        script = parse_script(hand.read_text())
    elif not use_ai:
        script = write_template(ctx, groups, short)
    else:
        script = write_with_claude(ctx, facts_md, short)
        bad = check_numbers(script, facts_md, extra)
        if bad:
            print(f"  ! numbers not in facts: {bad} -> asking Claude to fix")
            script = write_with_claude(ctx, facts_md, short,
                                       f"Your previous draft used numbers not in the facts: {bad}. "
                                       "Use only numbers that appear in the facts.")
    bad = check_numbers(script, facts_md, extra)
    script["number_check"] = bad or "passed"
    if bad and not force:
        raise SystemExit(f"Number check failed: {bad}. Fix facts.md or rerun with --force.")
    script["titles"] = [t for t in script["titles"] if t.strip()][:3]
    script["sources"] = sources(groups)
    return script
