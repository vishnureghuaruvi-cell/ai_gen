"""Title, description, tags and hashtags, using live YouTube autocomplete for search phrases."""
import json
import re
import urllib.parse
import urllib.request

MAX_HASHTAGS = 8  # YouTube ignores all hashtags if there are more than 15
JUNK = {"leak", "leaked", "leaks", "download", "full", "free", "hindi", "tamil", "telugu"}  # piracy / off-target


def suggestions(query: str) -> list[str]:
    url = ("https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&hl=en&gl=US&q="
           + urllib.parse.quote(query))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        return json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore"))[1]
    except Exception as e:
        print(f"      ! autocomplete failed for '{query}': {e}")
        return []


def trending(ep: dict, movie: str) -> list[str]:
    """What people are typing now for this movie + this episode's topic."""
    seen, out = set(), []
    base = movie.lower().replace(":", "")
    for q in [base, *ep["keywords"][:3]]:
        for s in suggestions(q):
            if s not in seen and not JUNK & set(s.split()):
                seen.add(s)
                out.append(s)
    return out[:20]


def search_phrase(ep: dict, searches: list[str]) -> str:
    """Prefer a live autocomplete phrase that matches the episode's own keywords."""
    for kw in ep["keywords"]:
        for s in searches:
            if kw in s or s in kw:
                return s
    return ep["keywords"][0]


def hashtag(text: str) -> str:
    return "#" + re.sub(r"[^A-Za-z0-9]", "", text.title())


def fit_tags(tags: list[str], limit: int = 500) -> list[str]:
    out, used, seen = [], 0, set()
    for t in tags:
        t = t.strip()
        if not t or t.lower() in seen:
            continue
        cost = len(t) + (2 if " " in t else 0) + 1
        if used + cost > limit:
            continue
        out.append(t)
        used += cost
        seen.add(t.lower())
    return out


def chapter_lines(chapters) -> str:
    return "\n".join(f"{int(t // 60)}:{int(t % 60):02d} {name}" for name, t in chapters)


def build(ctx: dict, script: dict, chapters, short: bool, searches: list[str], credits: list[str]) -> dict:
    ep, movie = ctx["ep"], ctx["movie"]
    title = script["titles"][0]
    if ep.get("spoilers") and "spoiler" not in title.lower():
        title = f"{title} (SPOILERS)"
    title = title[:100]
    tags_list = ["Avengers Doomsday", "Doctor Doom", "Marvel", "MCU", ep["slug"].replace("-", " ")]
    hashtags = [hashtag(t) for t in tags_list[:4]]
    if short:
        hashtags.insert(0, "#Shorts")
    hashtags = list(dict.fromkeys(hashtags))[:MAX_HASHTAGS]
    tags = fit_tags([movie, ctx["search_phrase"], *ep["keywords"], *searches, "doctor doom", "marvel",
                     "mcu", "avengers", "robert downey jr doctor doom", ctx["series"]])
    parts = [script["summary"], ""]
    parts += [f"🎬 {movie} is in theaters {ctx['release_date']}.", ""]
    if not short and len(chapters) > 2:
        parts += ["Chapters", chapter_lines(chapters), ""]
    parts += [f"📺 {ctx['series']}: a countdown series, one episode at a time. Subscribe so you don't miss the next one.", ""]
    if script.get("sources"):
        parts += ["Sources", *script["sources"][:15], ""]
    if credits:
        parts += ["Image credits", *credits[:25], ""]
    parts += [ctx["tagline"],
              "Photos are from Wikimedia Commons, credited above. "
              "The narration voice and some illustrations are AI-generated.", "", " ".join(hashtags)]
    return {
        "title": title,
        "alt_titles": script["titles"][1:],
        "description": "\n".join(parts)[:5000],
        "tags": tags,
        "hashtags": hashtags,
        "pinned_comment": script["pinned_comment"],
        "trending_searches": searches,
        "search_phrase": ctx["search_phrase"],
    }


def write_files(seo: dict, out_dir) -> None:
    (out_dir / "seo.json").write_text(json.dumps(seo, indent=2, ensure_ascii=False))
    (out_dir / "description.txt").write_text(seo["description"])
    kit = f"""TITLE (copy this)
{seo['title']}

OTHER TITLE OPTIONS (try one with YouTube Studio "Test & compare")
""" + "\n".join(f"- {t}" for t in seo["alt_titles"]) + f"""

TAGS (paste into the Tags box)
{", ".join(seo['tags'])}

HASHTAGS (already at the end of the description)
{" ".join(seo['hashtags'])}

PIN THIS COMMENT
{seo['pinned_comment']}

WHAT PEOPLE ARE SEARCHING ON YOUTUBE RIGHT NOW
""" + "\n".join(f"- {s}" for s in seo["trending_searches"]) + """

CHECKLIST
- Watch the whole video once. Check every name and claim against facts.md
- Upload thumbnail.png as the custom thumbnail and captions.srt as English subtitles
- In Studio, tick "Altered or synthetic content" (the presenter is a realistic AI-generated person)
- Add the video to the "Road to Doomsday" playlist and add an end screen pointing to the next episode
- Reply to comments in the first hour
"""
    (out_dir / "upload_kit.txt").write_text(kit)


IG_BASE = ["#AvengersDoomsday", "#Marvel", "#MCU"]


def _pretty_date(iso: str) -> str:
    from datetime import date as _d
    d = _d.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def _short_credits(credits: list[str]) -> str:
    """'X.jpg by Author, CC BY 2.0, via Wikimedia Commons (url)' -> 'Author (CC BY 2.0)', deduplicated."""
    seen = []
    for c in credits:
        m = re.match(r".+? by (.+?), ((?:CC[^,]*|Public domain)), via Wikimedia Commons", c)
        if m and f"{m.group(1)} ({m.group(2)})" not in seen:
            seen.append(f"{m.group(1)} ({m.group(2)})")
    return ", ".join(seen)


def instagram_caption(seo: dict, script: dict, ctx: dict, credits: list[str]) -> tuple[str, list[str]]:
    """A Reel caption: keyword-rich first line, summary, part navigation, question, 5 hashtags, credits."""
    ep = ctx["ep"]
    tags = list(dict.fromkeys(IG_BASE + ep.get("ig_tags", ["#DoctorDoom", "#MarvelFacts"])))[:5]  # Instagram allows 5
    part = ctx.get("part")
    summary = script["summary"]
    if ep.get("id") == "00":                                # daily fact Reel: the spoken fact says it best
        said = re.split(r"(?<=[.!?])\s+", " ".join(s["narration"] for s in script.get("sections", [])))
        summary = " ".join(dict.fromkeys(x for x in said if x)) or summary
    if part:
        summary = summary.replace(f" Part {part[0]} of {part[1]}.", "")
    head = ep["title"] + (f" (Part {part[0]} of {part[1]})" if part else "")
    body = [f"{head} 👀", "", summary, ""]
    if part and part[0] > 1:
        body.append("⬅️ Start with Part 1, it's on our profile.")
    if part and part[0] < part[1]:
        body.append(f"➡️ Part {part[0] + 1} is next. Follow so you don't miss it!")
    if part:
        body.append("")
    body += [f"💬 {script['pinned_comment']}", "",
             f"🎬 {ctx['movie']} is in theaters {_pretty_date(ctx['release_date'])}.",
             f"Follow for the whole {ctx['series']} series: everything you need to know before the movie.", "",
             " ".join(tags), "",
             "Fan-made. Not affiliated with Marvel Studios or Disney. "
             "The voice and some illustrations are AI-generated."]
    who = _short_credits(credits)
    if who:
        body.append(f"📸 Photos via Wikimedia Commons: {who}")
    text = "\n".join(body)
    if len(text) > 2200:                                    # Instagram's caption limit
        text = text[:2190].rsplit(", ", 1)[0] + " …"
    return text, tags


def write_instagram(seo: dict, script: dict, ctx: dict, credits: list[str], out_dir) -> None:
    """instagram.txt: the Reel caption, then posting notes after a '---' line."""
    text, _ = instagram_caption(seo, script, ctx, credits)
    (out_dir / "instagram.txt").write_text(
        text + "\n\n---\nPOSTING: upload video.mp4 as a Reel, choose cover.jpg as the cover, paste the text above.\n"
        "Turn on the 'AI info' label (Advanced settings) because the voice and some images are AI-generated.\n"
        f"Or post it automatically: python instagram.py post {out_dir.name}\n")
