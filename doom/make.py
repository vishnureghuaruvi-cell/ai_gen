#!/usr/bin/env python3
"""Road to Doomsday: an AI presenter explains while images of what they're talking about play full screen
(real Commons photos, your own screenshots, and AI-painted scenes).

  python make.py list                       # episodes, facts status, days left
  python make.py research 02                # Claude + web search drafts episodes/02-*/facts.md (you review it)
  python make.py 02                         # make episode 02 (16:9). Presenter is made on Kaggle if set up
  python make.py 02 --short                 # vertical Short / Reel
  python make.py 02 --presenter             # add the talking AI presenter (Kaggle GPU, slow)
  python make.py 02 --no-text               # no animated titles / captions
  python make.py 02 --no-gpu                # quick local preview: no Kaggle at all
  python make.py countdown                  # countdown Short from episodes/countdown/facts.md
  python make.py resume output/<folder>     # retry the Kaggle step (AI scenes / presenter) and re-render
  python make.py finish output/<folder>     # re-render without Kaggle (e.g. after adding presenter.mp4 yourself)
"""
import argparse
import json
import math
import re
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from doomyt import images as IMG  # noqa: E402
from doomyt import media as M  # noqa: E402
from doomyt import presenter as P  # noqa: E402
from doomyt import replicate_img as R  # noqa: E402
from doomyt import script as S  # noqa: E402
from doomyt import seo as SEO  # noqa: E402
from doomyt import text_fx as TX  # noqa: E402
from doomyt import visuals as V  # noqa: E402
from doomyt.research import UNREVIEWED, draft_facts  # noqa: E402

EP_DIR, OUT_DIR = ROOT / "episodes", ROOT / "output"
HOST = ROOT / "assets" / "host.png"
R.load_env(ROOT / ".env")
GPU = True  # --no-gpu turns the Kaggle step off
TEXT = True  # --no-text: no animated titles / captions


def load_series() -> dict:
    return json.loads((ROOT / "series.json").read_text())


def days_left(series) -> int:
    return (date.fromisoformat(series["release_date"]) - date.today()).days


def ep_folder(ep) -> Path:
    return EP_DIR / f"{ep['id']}-{ep['slug']}"


def find_ep(series, key: str) -> dict:
    for ep in series["episodes"]:
        if key in (ep["id"], ep["slug"], ep["id"].lstrip("0")):
            return ep
    raise SystemExit(f"No episode '{key}'. Run: python make.py list")


def facts_status(folder: Path) -> str:
    f = folder / "facts.md"
    if not f.exists():
        return "missing"
    text = f.read_text()
    if UNREVIEWED in text:
        return "UNREVIEWED"
    return "ready" if S.parse_facts(text) else "empty"


def music_file() -> Path | None:
    found = sorted((ROOT / "assets" / "music").glob("*.mp3"))
    return found[0] if found else None


# ---------- commands ----------
def cmd_list(series):
    dl = days_left(series)
    print(f"{series['series']}: {series['movie']} releases {series['release_date']} ({dl} days left)\n"
          if dl > 0 else f"{series['movie']} is out ({series['release_date']}).\n")
    print("  images: Wikimedia Commons photos + your files in episodes/<ep>/images/ + AI scenes (Kaggle)"
          + ("  [TMDB ON: not for commercial use]" if IMG.tmdb_enabled() else ""))
    print(f"  Kaggle GPU: {'on' if P.configured() else 'OFF (see README: Kaggle setup)'}, "
          f"host face {'assets/host.png' if HOST.exists() else 'not made yet (first Kaggle run makes one)'}\n")
    for ep in series["episodes"]:
        made = sorted(p.parent.name for p in OUT_DIR.glob(f"{ep['id']}-*/video.mp4"))
        tag = " [Short only]" if ep.get("short_only") else ""
        tag += " [after release]" if ep.get("after_release") else ""
        print(f"  {ep['id']}  {ep['title']}{tag}")
        print(f"      facts: {facts_status(ep_folder(ep)):10s}  made: {', '.join(made) or '-'}")
    cd = EP_DIR / "countdown" / "facts.md"
    if cd.exists():
        print(f"\n  countdown facts: {facts_status(cd.parent)}, "
              f"{len(S.parse_facts(cd.read_text()))} entries, used: {len(_used_countdown())}")


def cmd_research(series, key):
    ep = find_ep(series, key)
    folder = ep_folder(ep)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "facts.md"
    if out.exists() and UNREVIEWED not in out.read_text():
        backup = out.with_name("facts.reviewed.bak.md")
        shutil.copy(out, backup)
        print(f"  your reviewed facts were saved to {backup.relative_to(ROOT)}")
    print(f"Researching '{ep['title']}' with Claude + web search (about 1-3 minutes)...")
    out.write_text(draft_facts(series["movie"], series["release_date"], ep))
    print(f"\nDraft written: {out.relative_to(ROOT)}\n"
          "Next: open it, check every bullet against its source, delete anything wrong,\n"
          f"then delete the '{UNREVIEWED}' line and run: python make.py {ep['id']}")


def make_video(series, ep, folder: Path, facts_md: str, short: bool, use_ai: bool, force: bool,
               out_name: str, next_title: str | None, presenter: bool, script_file: Path | None = None, part=None):
    """Stage 1: script, voice and the image plan (saved to state.json). Then stage 2."""
    dl = days_left(series)
    searches = SEO.trending(ep, series["movie"])
    files = sorted(p.name for p in (folder / "images").glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    ctx = {"series": series["series"], "movie": series["movie"], "release_date": series["release_date"],
           "tagline": series["channel_tagline"], "ep": ep, "days_left": dl, "files": files,
           "next_title": next_title, "part": part, "search_phrase": SEO.search_phrase(ep, searches)}
    out = OUT_DIR / out_name
    out.mkdir(parents=True, exist_ok=True)
    V.set_size(short)

    print(f"[1/6] Writing script ({'Claude' if use_ai else 'template, no AI'} unless script.md is there)...")
    script = S.make_script(ctx, facts_md, short, use_ai, force, folder, script_file)
    print(f"      number check: {script['number_check']}")
    segs = ([("Intro", script["hook"], script["hook_images"])]
            + [(s["heading"], s["narration"], s["images"]) for s in script["sections"]]
            + [("Outro", script["outro"], script["outro_images"])])

    print(f"[2/6] Voice for {len(segs)} parts...")
    tmp = Path(tempfile.mkdtemp(prefix="doom_"))
    try:
        wavs = []
        for i, (name, text, _) in enumerate(segs):
            wavs.append(tmp / f"v{i}.wav")
            print(f"      {name} ({M.speak(text, series['voice'], wavs[-1]):.0f}s)")
        lengths = M.join_wavs(wavs, out / "voice.wav")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("[3/6] Choosing images...")
    picker = IMG.Picker(folder, short)
    every = 3.5 if short else 5.0           # seconds per image
    fallback = [{"type": "ai", "query": "an iron fortress on a mountain under a stormy green sky, cinematic wide shot"}]
    slots, chapters, srt, t = [], [], [], 0.0
    for i, ((name, text, queries), length) in enumerate(zip(segs, lengths)):
        n = max(1, math.ceil(length / every))
        imgs = picker.pick(queries, n) or picker.pick(fallback, n)
        kinds = ["ai" if isinstance(x, IMG.AiImage) else "photo" for x in imgs]
        print(f"      {name}: {kinds.count('photo')} photo(s) + {kinds.count('ai')} AI scene(s) for {length:.0f}s")
        per = length / max(len(imgs), 1)
        for j, img in enumerate(imgs or [None]):
            slots.append({"part": name, "start": round(t + per * j, 2), "seconds": round(per, 3), **_slot(img)})
        chapters.append(("Intro" if i == 0 else name, t))
        srt += M.timed_chunks(text, t, length - M.GAP)
        t += length
    thumb = (picker.pick([script["thumbnail_image"]], 1) or [None])[0]
    (out / "captions.srt").write_text("".join(
        f"{n}\n{M.srt_time(a)} --> {M.srt_time(b)}\n{c}\n\n" for n, (c, a, b) in enumerate(srt, 1)))
    (out / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    state = {"short": short, "presenter": presenter, "ctx": ctx, "script": script, "searches": searches,
             "chapters": chapters, "credits": picker.credit_lines(), "slots": slots, "thumbnail": _slot(thumb),
             "seconds": t}
    (out / "state.json").write_text(json.dumps(state, indent=1, ensure_ascii=False))
    render(series, out, use_kaggle=GPU)


def _slot(img) -> dict:
    if isinstance(img, IMG.AiImage):
        return {"path": str(img.path.relative_to(ROOT)), "ai": {"prompt": img.prompt, "seed": img.seed}}
    return {"path": str(img.relative_to(ROOT)) if img else None, "ai": None}


def render(series, out: Path, use_kaggle: bool):
    """Stage 2: Kaggle (AI scenes + presenter), image video, thumbnail, SEO kit, final composite."""
    st = json.loads((out / "state.json").read_text())
    V.set_size(st["short"])
    ctx = st["ctx"]
    ai_all = {}
    for s in st["slots"] + [st["thumbnail"]]:
        if s.get("ai"):
            p = ROOT / s["path"]
            a = IMG.AiImage(s["ai"]["prompt"], s["ai"]["seed"], p.parent)
            ai_all[a.id] = a
    pending = [a for a in ai_all.values() if not a.ready]
    if pending and R.configured():
        print(f"[4/6] Painting {len(pending)} AI scene(s) with FLUX on Replicate (~${0.003 * len(pending):.2f})...")
        R.paint(pending, series["scene_style"], st["short"])
        pending = [a for a in pending if not a.ready]
    want_presenter = st["presenter"] and not (out / "presenter.mp4").exists()

    print(f"[4/6] GPU work: {len(pending)} AI scene(s) to paint, presenter: {'yes' if want_presenter else 'no'}")
    if use_kaggle and (pending or want_presenter):
        if P.configured():
            print("      Kaggle T4 job (roughly 1 min per 2 scenes + 10-40 min for the presenter)...")
            w, h = (768, 1344) if st["short"] else (1344, 768)
            job = {"presenter": want_presenter, "host_prompt": series["host_prompt"],
                   "scene_style": series["scene_style"], "scene_negative": series["scene_negative"],
                   "scene_w": w, "scene_h": h}
            P.run(out, HOST, job, pending)
        else:
            print("      ! Kaggle is not set up (see README), so AI scenes and the presenter are skipped.")
    missing = [a for a in ai_all.values() if not a.ready]
    if missing:
        print(f"      ! {len(missing)} AI scene(s) not painted: those moments use a plain background.\n"
              f"        Retry later: python make.py resume {out.relative_to(ROOT)}")

    print("[5/6] Building the image video...")
    tmp = Path(tempfile.mkdtemp(prefix="doom_"))
    try:
        clips = []
        for k, s in enumerate(st["slots"]):
            src = ROOT / s["path"] if s["path"] and (ROOT / s["path"]).exists() else None
            png, clip = tmp / f"i{k}.png", tmp / f"c{k}.mp4"
            V.still(src, png)
            M.image_clip(png, s["seconds"], clip, k)
            clips.append(clip)
        M.broll(clips, out / "voice.wav", out / "broll.mp4")
        thumb = st["thumbnail"]["path"]
        thumb = ROOT / thumb if thumb and (ROOT / thumb).exists() else None
        V.thumbnail(ctx, st["script"]["thumbnail_text"], thumb, out / "thumbnail.png", HOST)
        seo = SEO.build(ctx, st["script"], st["chapters"], st["short"], st["searches"], st["credits"])
        SEO.write_files(seo, out)

        print("[6/6] Final video...")
        pres = out / "presenter.mp4"
        overlays = TX.build(st, out, tmp) if TEXT else []
        use_pres = pres if pres.exists() and st["presenter"] else None
        M.finish(out / "broll.mp4", out / "video.mp4", use_pres, tmp, music_file(), overlays)
        if st["short"]:   # Instagram Reel extras: cover frame (with the title card) + caption to paste
            SEO.write_instagram(seo, st["script"], ctx, st["credits"], out)
            M.run([M.ffmpeg_bin(), "-y", "-loglevel", "error", "-ss", "2.5", "-i", str(out / "video.mp4"),
                   "-frames:v", "1", "-q:v", "2", str(out / "cover.jpg")])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nDone: {out.relative_to(ROOT)}/  ({st['seconds']:.0f}s, "
          f"{'with' if st['presenter'] and (out / 'presenter.mp4').exists() else 'no'} presenter)\n  title: {seo['title']}")


def short_parts(folder: Path) -> list[Path]:
    """script_short_1.md, script_short_2.md, ... (one ~1 minute Short each), in order."""
    parts = [p for p in folder.glob("script_short_*.md") if re.fullmatch(r"script_short_\d+\.md", p.name)]
    return sorted(parts, key=lambda p: int(re.search(r"\d+", p.name).group()))


PART_TAG = re.compile(r"\s*(\|\s*)?Part \d+ of \d+\.?", re.I)


def merge_parts(parts: list[Path]) -> str:
    """One script from script_short_1..N.md: part 1's header and hook, every part's sections, the last part's outro.
    The in-between 'Part 2 of ...' hooks and 'follow for part 2' outros are dropped."""
    def blocks(md):
        head, out, cur = [], [], None
        for line in md.splitlines():
            if line.strip().startswith("## "):
                cur = [line]
                out.append(cur)
            elif cur is None:
                head.append(line)
            else:
                cur.append(line)
        return head, out
    first_head, _ = blocks(parts[0].read_text())
    head = [PART_TAG.sub("", l).rstrip() for l in first_head]
    hook = outro = None
    secs = []
    for i, p in enumerate(parts):
        for b in blocks(p.read_text())[1]:
            name = b[0].strip()[3:].strip().lower()
            if name == "hook":
                hook = hook or b
            elif name == "outro":
                if i == len(parts) - 1:
                    outro = b
            else:
                secs.append(b)
    return "\n".join(head + [l for b in [hook] + secs + [outro] for l in b]) + "\n"


def cmd_make(series, key, short, use_ai, force, presenter, part=None, full=False):
    ep = find_ep(series, key)
    folder = ep_folder(ep)
    status = facts_status(folder)
    if status != "ready" and not (force and status == "UNREVIEWED"):
        hint = {"missing": f"Run: python make.py research {ep['id']}  (or write {folder.relative_to(ROOT)}/facts.md yourself)",
                "UNREVIEWED": f"Review {folder.relative_to(ROOT)}/facts.md, then delete the '{UNREVIEWED}' line.",
                "empty": "facts.md needs '## Heading' lines followed by '- fact (source URL)' bullets."}[status]
        raise SystemExit(f"Facts for episode {ep['id']} are {status}. {hint}")
    if ep.get("after_release") and days_left(series) > 0 and not force:
        raise SystemExit(f"Episode {ep['id']} is for after release ({series['release_date']}). Use --force to make it anyway.")
    short = short or ep.get("short_only", False)
    eps = series["episodes"]
    nxt = next((e["title"] for e in eps[eps.index(ep) + 1:] if not e.get("after_release")), None)
    name = f"{ep['id']}-{ep['slug']}_{date.today().isoformat()}" + ("_short" if short else "")
    facts_md = (folder / "facts.md").read_text()
    parts = short_parts(folder) if short else []
    if parts and full:          # one Short of up to 3 minutes instead of ~1 minute parts
        merged = folder / "script_short_full.md"
        merged.write_text(merge_parts(parts))
        make_video(series, ep, folder, facts_md, True, use_ai, force, name, nxt, presenter, merged)
        return
    if not parts:
        make_video(series, ep, folder, facts_md, short, use_ai, force, name, nxt, presenter)
        return
    for n, f in enumerate(parts, 1):
        if part and n != part:
            continue
        print(f"\n----- Short part {n} of {len(parts)} -----")
        make_video(series, ep, folder, facts_md, True, use_ai, force, f"{name}_p{n}", nxt, presenter, f, [n, len(parts)])


def _used_countdown() -> list[str]:
    p = EP_DIR / "countdown" / "used.json"
    return json.loads(p.read_text()) if p.exists() else []


def cmd_countdown(series, use_ai, force, pick, presenter):
    folder = EP_DIR / "countdown"
    status = facts_status(folder)
    if status != "ready" and not (force and status == "UNREVIEWED"):
        raise SystemExit(f"episodes/countdown/facts.md is {status}. Review it and delete the '{UNREVIEWED}' line.")
    groups = S.parse_facts((folder / "facts.md").read_text())
    used = _used_countdown()
    g = groups[pick - 1] if pick else next((x for x in groups if x["heading"] not in used), None)
    if not g:
        raise SystemExit("Every countdown fact has been used. Add more to episodes/countdown/facts.md.")
    ep = {"id": "00", "slug": "countdown", "title": f"Avengers: Doomsday Fact: {g['heading']}",
          "angle": "One surprising, verified fact as a quick Short.",
          "keywords": ["avengers doomsday", "avengers doomsday countdown", "doctor doom"]}
    one = (f"## {g['heading']}\n" + "\n".join(f"- {b['text']} ({b['source'] or 'no source'})" for b in g["bullets"])
           + "".join(f"\nimage: {q['type']} | {q['query']}" for q in g["images"]))
    make_video(series, ep, folder, one, True, use_ai, force,
               f"fact_{len(used) + 1:02d}_{date.today().isoformat()}_short", None, presenter)
    if g["heading"] not in used:
        (folder / "used.json").write_text(json.dumps(used + [g["heading"]], indent=2))


def _out_folder(arg: str | None) -> Path:
    if not arg:
        raise SystemExit("Give the output folder, e.g. output/02-mcu-recap_2026-12-03")
    p = (ROOT / arg) if not Path(arg).is_absolute() else Path(arg)
    if not (p / "state.json").exists():
        raise SystemExit(f"{arg} has no state.json. Make the video first.")
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", help="list | research | countdown | resume | finish | all | <episode>")
    ap.add_argument("target", nargs="?", help="episode for 'research'; output folder for 'presenter'/'finish'")
    ap.add_argument("--short", action="store_true", help="vertical 1080x1920 for YouTube Shorts / Reels")
    ap.add_argument("--no-ai", action="store_true", help="template script from the facts, no Claude call")
    ap.add_argument("--presenter", action="store_true", help="add the talking AI presenter (Kaggle GPU, slow)")
    ap.add_argument("--no-text", action="store_true", help="no animated titles / captions")
    ap.add_argument("--no-gpu", action="store_true", help="quick preview: skip Kaggle (no AI scenes / presenter)")
    ap.add_argument("--force", action="store_true", help="skip the number check / review / release-date guards")
    ap.add_argument("--part", type=int, help="with --short: make only part N of a multi-part Short")
    ap.add_argument("--full", action="store_true", help="with --short: join all parts into one Short (max 3 minutes)")
    ap.add_argument("--pick", type=int, help="countdown: use entry N from countdown/facts.md")
    a = ap.parse_args()
    global GPU, TEXT
    GPU = not a.no_gpu
    TEXT = not a.no_text
    series = load_series()
    use_ai, pres = not a.no_ai, a.presenter
    if a.what == "list":
        cmd_list(series)
    elif a.what == "research":
        if not a.target:
            raise SystemExit("Usage: python make.py research <episode>")
        cmd_research(series, a.target)
    elif a.what == "countdown":
        cmd_countdown(series, use_ai, a.force, a.pick, pres)
    elif a.what in ("resume", "presenter"):
        render(series, _out_folder(a.target), use_kaggle=True)
    elif a.what == "finish":
        render(series, _out_folder(a.target), use_kaggle=False)
    elif a.what == "all":
        ready = [e for e in series["episodes"] if facts_status(ep_folder(e)) == "ready"
                 and not (e.get("after_release") and days_left(series) > 0)]
        if not ready:
            raise SystemExit("No episodes have reviewed facts yet. Run: python make.py list")
        for e in ready:
            print(f"\n===== Episode {e['id']}: {e['title']} =====")
            cmd_make(series, e["id"], a.short, use_ai, a.force, pres, full=a.full)
    else:
        cmd_make(series, a.what, a.short, use_ai, a.force, pres, a.part, a.full)


if __name__ == "__main__":
    main()
