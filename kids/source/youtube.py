# -*- coding: utf-8 -*-
"""YouTube upload for പച്ചക്കാട്ടിലെ കൂട്ടുകാർ (same flow as /root/yt-project).

prepare  -> builds youtube/Episode_NN/ : seo.json, description.txt, thumbnail.png, captions.srt
upload   -> uploads PRIVATE or scheduled, sets thumbnail, Malayalam captions, playlist; saves upload.json
publish  -> makes the video public
Videos are declared "made for kids" (required by YouTube/COPPA for children's content) and as
containing synthetic media (AI voices).
"""
import json
import os
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent          # /root/kids
KITS = ROOT / "youtube"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]  # captions + playlists
SECRET, TOKEN = ROOT / "client_secret.json", ROOT / "token.json"
FALLBACK_SECRET = Path("/root/yt-project/client_secret.json")    # same Google app works for any channel
PENDING, URL_FILE = ROOT / ".auth_pending.json", ROOT / "auth_url.txt"
REDIRECT = "http://localhost:8080/"
CATEGORY = "1"            # Film & Animation
TZ = ZoneInfo("Asia/Kolkata")
SLOT = (18, 0)            # daily release time, IST (after school)
PLAYLIST = "പച്ചക്കാട്ടിലെ കൂട്ടുകാർ | Malayalam Cartoon for Kids"

FRIENDLY = {
    "quotaExceeded": "Daily YouTube API quota used up (about 4 uploads/day). It resets at midnight Pacific time; "
                     "run the same command tomorrow and it continues where it stopped.",
    "uploadLimitExceeded": "Your channel hit YouTube's daily upload limit. Try again tomorrow.",
    "youtubeSignupRequired": "This Google account has no YouTube channel yet. Create one first.",
    "forbidden": "Not allowed. Check that you signed in with the account that owns the channel.",
    "insufficientPermissions": "Login is missing a permission. Run: python3 upload.py auth",
    "invalidPublishAt": "Schedule time must be in the future.",
}


class QuotaStop(Exception):
    pass


# ---------------------------------------------------------------- episode kits
def episodes():
    from episodes import EPISODES
    return EPISODES


def video_path(n: int) -> Path:
    ep = episodes()[n - 1]
    slug = ep["en"].replace("'", "").replace("!", "").replace(" ", "_")
    return ROOT / f"Episode_{n:02d}_{slug}.mp4"


def kit_dir(n: int) -> Path:
    return KITS / f"Episode_{n:02d}"


EP_TAGS = {
    1: ["friendship story", "new friend"], 2: ["mango story", "honesty"], 3: ["rain story", "helping friends"],
    4: ["tortoise story", "talent"], 5: ["truth story", "honesty"], 6: ["Onam", "ഓണം", "Onam cartoon", "pookalam"],
    7: ["night story", "fear of dark", "fireflies"], 8: ["save river", "clean environment", "nature"],
    9: ["birthday story", "surprise party"], 10: ["unity is strength", "teamwork"],
}
BASE_TAGS = ["Malayalam cartoon", "Malayalam kids stories", "Malayalam moral stories", "kids cartoon Malayalam",
             "കുട്ടികളുടെ കഥകൾ", "മലയാളം കാർട്ടൂൺ", "ഗുണപാഠ കഥകൾ", "Malayalam animation", "bedtime stories Malayalam",
             "elephant cartoon", "Pachakkattile Koottukar"]


def seo(n: int) -> dict:
    from assets import SERIES
    ep = episodes()[n - 1]
    title = f"{ep['title']} | {SERIES} - ഭാഗം {n} | Malayalam Cartoon for Kids"
    if len(title) > 100:
        title = f"{ep['title']} | ഭാഗം {n} | Malayalam Cartoon for Kids"
    desc = "\n".join([
        f"{SERIES} - ഭാഗം {n}: {ep['title']} ({ep['en']})",
        "",
        ep["summary"],
        "",
        f"ഇന്നത്തെ ഗുണപാഠം: {ep['moral']}",
        f"Moral of the story: {ep['moral_en']}",
        "",
        "കഥാപാത്രങ്ങൾ / Characters:",
        "🐘 അപ്പു (Appu) - കുഞ്ഞ് ആനക്കുട്ടി, a kind baby elephant",
        "🦜 മിന്നു (Minnu) - പാട്ടു പാടുന്ന തത്ത, a parrot who loves singing",
        "🐢 കുഞ്ഞൻ (Kunjan) - ബുദ്ധിയുള്ള ആമ, a slow but wise tortoise",
        "🐿️ ചിന്നു (Chinnu) - കുസൃതിയായ അണ്ണാൻ, a playful little squirrel",
        "",
        "പച്ചക്കാട്ടിലെ കൂട്ടുകാരുടെ 10 കഥകൾ - കുട്ടികൾക്കുള്ള മലയാളം ഗുണപാഠ കാർട്ടൂൺ.",
        "10 original Malayalam moral stories for children, with Malayalam subtitles.",
        "",
        "Voices and animation are computer-generated.",
        "",
        "#MalayalamCartoon #MalayalamKidsStories #MoralStories",
    ])
    tags, total = [], 0
    for t in EP_TAGS.get(n, []) + BASE_TAGS + [ep["title"], ep["en"]]:
        if t not in tags and total + len(t) + 3 < 480:
            tags.append(t)
            total += len(t) + 3
    return {"title": title, "description": desc, "tags": tags}


def _ts(s: float) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def captions(n: int) -> str:
    from assets import build_timeline, NAMES, SR, SERIES
    ep = episodes()[n - 1]
    segs, _ = build_timeline(n, ep)
    out = []
    for s in segs:
        a, b = s["sp"], s["sp"] + len(s["audio"]) / SR
        if s["kind"] == "title":
            text = f"{SERIES}\nഭാഗം {n}: {ep['title']}"
        elif s["kind"] == "end":
            text = f"ഇന്നത്തെ ഗുണപാഠം:\n{ep['moral']}"
        else:
            text = (NAMES[s["spk"]] + ": " if s["spk"] in NAMES else "") + s["text"]
        out.append(f"{len(out) + 1}\n{_ts(a)} --> {_ts(b)}\n{text}\n")
    return "\n".join(out)


def thumbnail(n: int, path: Path):
    import math
    from PIL import Image, ImageDraw, ImageFilter
    from assets import background, font, W, H, SERIES
    import rigs
    ep = episodes()[n - 1]
    scene = ep["scene"] if ep["scene"] != "rain" else "forest"
    img = background(scene).copy().filter(ImageFilter.GaussianBlur(2))
    poses = {"A": dict(expr="laugh", mouth=2, tr0=105, tr1=40, tr2=40),
             "M": dict(expr="happy", mouth=1, wing=-140, wingf=-120, l1=-65, l2=-65, tail=-30),
             "K": dict(expr="happy", mouth=1, neck=22, head=6),
             "C": dict(expr="laugh", mouth=2, armn=150, armf=130)}
    spots = {"A": (250, 715, 1, 1.15), "M": (560, 470, 1, 1.15), "K": (820, 715, -1, 1.1), "C": (1090, 715, -1, 1.2)}
    for c in "AKCM":
        can = rigs.render(c, poses[c], None)
        x, y, face, sc = spots[c]
        if face < 0:
            can = can.transpose(Image.FLIP_LEFT_RIGHT)
        can = can.resize((int(can.width * sc), int(can.height * sc)), Image.LANCZOS)
        img.paste(can, (int(x - rigs.OX * sc), int(y - rigs.OY * sc)), can)
    from assets import prop_img
    item = {2: "mango", 3: "nest", 4: "ball", 5: "flowerpot", 6: "pookalam", 8: "sign", 9: "cake", 10: "trophy"}.get(n)
    if item:
        pi = prop_img(item, None)
        sc = 1.0 if item in ("pookalam", "sign") else 1.5
        pi = pi.resize((int(pi.width * sc), int(pi.height * sc)), Image.LANCZOS)
        img.paste(pi, (int(560 - pi.width / 2), 712 - pi.height), pi)
    d = ImageDraw.Draw(img)

    def big(text, y, size, fill, stroke="#ffffff"):
        f = font(size)
        while f.getlength(text) > W - 80 and size > 40:
            size -= 4
            f = font(size)
        d.text((W / 2, y), text, font=f, fill=fill, anchor="mm", stroke_width=max(6, size // 9), stroke_fill=stroke)

    big(ep["title"], 120, 112, "#d32f2f")
    d.rounded_rectangle([30, 22, 230, 82], 30, fill="#ff9800", outline="#ffffff", width=4)
    d.text((130, 52), f"ഭാഗം {n}", font=font(36), fill="#ffffff", anchor="mm")
    big(SERIES, 222, 46, "#1b5e20")
    img.save(path)


def prepare(nums=None, force=False):
    nums = nums or list(range(1, len(episodes()) + 1))
    for n in nums:
        v = video_path(n)
        if not v.exists():
            raise SystemExit(f"Missing {v.name}. Render it first: cd source && python3 cartoon.py {n}")
        k = kit_dir(n)
        k.mkdir(parents=True, exist_ok=True)
        meta = seo(n)
        (k / "seo.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        (k / "description.txt").write_text(meta["title"] + "\n\n" + meta["description"] + "\n\nTags: " + ", ".join(meta["tags"]))
        if force or not (k / "captions.srt").exists():
            (k / "captions.srt").write_text(captions(n))
        if force or not (k / "thumbnail.png").exists():
            thumbnail(n, k / "thumbnail.png")
        print(f"  prepared {k.relative_to(ROOT)}  ({len(meta['title'])}-char title, {len(meta['tags'])} tags)")


# ---------------------------------------------------------------- auth
def _code_from(text: str) -> str:
    text = text.strip().strip("'\"")
    if not text:
        raise SystemExit(f"{URL_FILE.name} is empty. Paste the localhost URL into it, save (Ctrl+S), and run again.")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(text).query)
    if "error" in q:
        raise SystemExit(f"Google returned an error: {q['error'][0]}. If it says access_denied, add your "
                         "Google account under Google Auth Platform -> Audience -> Test users.")
    if text.startswith("http") and not text.startswith("http://localhost"):
        raise SystemExit("That is a Google page URL, not the final one. Finish every approval screen until the "
                         "browser lands on a http://localhost:8080/?...code=... page that does not load, then copy THAT URL.")
    code = q.get("code", [None])[0] if "code=" in text else text
    if not code or " " in code or "/" not in code:
        raise SystemExit("That doesn't look like the localhost URL (it should contain 'code=').")
    return code


def _secret() -> Path:
    if SECRET.exists():
        return SECRET
    if FALLBACK_SECRET.exists():
        return FALLBACK_SECRET
    raise SystemExit(f"Missing {SECRET}. See README.md -> YouTube upload (or copy it from /root/yt-project).")


def login(manual=False, finish=False, url=None):
    from google_auth_oauthlib.flow import InstalledAppFlow
    secret = str(_secret())
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
    if finish:
        if not PENDING.exists():
            raise SystemExit("Run `python3 upload.py auth --manual` first.")
        verifier = json.loads(PENDING.read_text())["code_verifier"]
        flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES, redirect_uri=REDIRECT,
                                                         code_verifier=verifier, autogenerate_code_verifier=False)
        code = _code_from(url if url else URL_FILE.read_text() if URL_FILE.exists() else "")
        try:
            flow.fetch_token(code=code)
        except Exception as e:
            raise SystemExit(f"Sign-in failed: {e}\nThe code works once and expires in a few minutes. "
                             "Run `python3 upload.py auth --manual` again and finish quickly.")
        creds = flow.credentials
        PENDING.unlink(missing_ok=True)
        URL_FILE.unlink(missing_ok=True)
    elif manual:
        flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES, redirect_uri=REDIRECT)
        link, _ = flow.authorization_url(access_type="offline", prompt="consent")
        PENDING.write_text(json.dumps({"code_verifier": flow.code_verifier}))
        URL_FILE.write_text("")
        print("STEP 1. Open this link in your browser and approve.\n"
              "        If Google asks which channel, pick the channel for the kids cartoon:\n\n" + link)
        print("\nSTEP 2. The browser ends on a localhost page that does not load. That is expected.")
        print(f"        Copy the WHOLE URL from the address bar (it contains 'code=') and paste it into:\n"
              f"        {URL_FILE}   (open it in VS Code, paste, Ctrl+S)")
        print("\nSTEP 3. Run within a few minutes:   python3 upload.py auth --finish")
        return None
    else:
        print("Waiting on port 8080 (VS Code forwards it; if not: PORTS tab -> Forward a Port -> 8080).\n"
              "If Google asks which channel, pick the channel for the kids cartoon.\n")
        flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES)
        creds = flow.run_local_server(
            port=8080, open_browser=False, access_type="offline", prompt="consent",
            authorization_prompt_message="Open this link and approve:\n\n{url}\n",
            success_message="Signed in! You can close this tab and go back to VS Code.")
    TOKEN.write_text(creds.to_json())
    print(f"Signed in. Saved {TOKEN.name}")
    return creds


def service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES) if TOKEN.exists() else None
    if creds and not set(SCOPES) <= set(creds.scopes or []):
        creds = None
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN.write_text(creds.to_json())
        except Exception:
            creds = None
    if not creds or not creds.valid:
        raise SystemExit("Not signed in to YouTube. Run once: python3 upload.py auth   (or: auth --manual)")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def channel_name(yt) -> str:
    items = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not items:
        raise SystemExit(FRIENDLY["youtubeSignupRequired"])
    return items[0]["snippet"]["title"]


def _reason(e) -> str:
    try:
        return json.loads(e.content)["error"]["errors"][0]["reason"]
    except Exception:
        return ""


def _explain(e) -> str:
    r = _reason(e)
    return FRIENDLY.get(r, r or str(e))


# ---------------------------------------------------------------- state & schedule
def get_state(n: int):
    p = kit_dir(n) / "upload.json"
    return json.loads(p.read_text()) if p.exists() else None


def save_state(n: int, state: dict):
    kit_dir(n).mkdir(parents=True, exist_ok=True)
    (kit_dir(n) / "upload.json").write_text(json.dumps(state, indent=2))


def taken_slots() -> set:
    out = set()
    for n in range(1, len(episodes()) + 1):
        st = get_state(n)
        if st and st.get("publish_at"):
            out.add(datetime.fromisoformat(st["publish_at"]).astimezone(TZ).date())
    return out


def next_slot(taken=None) -> datetime:
    """Next free 18:00 IST, at least 30 minutes away, one episode per day."""
    taken = taken_slots() if taken is None else taken
    now = datetime.now(timezone.utc).astimezone(TZ)
    slot = now.replace(hour=SLOT[0], minute=SLOT[1], second=0, microsecond=0)
    while slot < now + timedelta(minutes=30) or slot.date() in taken:
        slot = slot + timedelta(days=1)
    return slot


def parse_schedule(value, taken=None):
    if not value:
        return None
    if value == "auto":
        return next_slot(taken)
    when = datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    if when < datetime.now(timezone.utc) + timedelta(minutes=15):
        raise SystemExit("Schedule time must be at least 15 minutes in the future.")
    return when


def video_body(n: int, publish_at) -> dict:
    meta = json.loads((kit_dir(n) / "seo.json").read_text())
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": True,
              "containsSyntheticMedia": True, "embeddable": True, "publicStatsViewable": True,
              "license": "youtube"}
    if publish_at:
        status["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {"snippet": {"title": meta["title"][:100], "description": meta["description"][:5000],
                        "tags": meta["tags"], "categoryId": CATEGORY,
                        "defaultLanguage": "ml", "defaultAudioLanguage": "ml"},
            "status": status}


def playlist_id(yt, title: str) -> str:
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req:
        res = req.execute()
        for p in res.get("items", []):
            if p["snippet"]["title"].lower() == title.lower():
                return p["id"]
        req = yt.playlists().list_next(req, res)
    created = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": title, "defaultLanguage": "ml",
                    "description": "പച്ചക്കാട്ടിലെ കൂട്ടുകാരുടെ കഥകൾ - കുട്ടികൾക്കുള്ള മലയാളം ഗുണപാഠ കാർട്ടൂൺ. "
                                   "Malayalam moral-story cartoon for kids."},
        "status": {"privacyStatus": "public"}}).execute()
    print(f"      created playlist '{title}'")
    return created["id"]


# ---------------------------------------------------------------- actions
def upload_episode(n, schedule=None, playlist=None, force=False, dry_run=False, yt=None, taken=None):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    old = get_state(n)
    if old and not force:
        print(f"Episode {n}: already uploaded {old['url']}  (use --force to upload again)")
        return old
    prepare([n])
    k = kit_dir(n)
    publish_at = parse_schedule(schedule, taken)
    body = video_body(n, publish_at)
    playlist = playlist or PLAYLIST
    print(f"\nEpisode {n}")
    print(f"Title:     {body['snippet']['title']}")
    print(f"Privacy:   {'scheduled for ' + publish_at.strftime('%Y-%m-%d %H:%M IST') if publish_at else 'private (publish later)'}")
    print(f"Audience:  made for kids · language Malayalam · AI-generated media disclosed")
    print(f"Playlist:  {playlist}")
    if dry_run:
        print("Dry run, nothing uploaded. Request body:\n" + json.dumps(body, indent=2, ensure_ascii=False)[:3000])
        return {}

    yt = yt or service()
    media = MediaFileUpload(str(video_path(n)), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=True)
    resp = None
    try:
        while resp is None:
            st, resp = req.next_chunk(num_retries=5)
            if st:
                print(f"\r      uploading {st.progress() * 100:5.1f}%", end="", flush=True)
    except HttpError as e:
        if _reason(e) in ("quotaExceeded", "uploadLimitExceeded"):
            raise QuotaStop(_explain(e))
        raise SystemExit(f"\nUpload failed: {_explain(e)}")
    vid = resp["id"]
    print(f"\r      uploaded: https://youtu.be/{vid}          ")
    state = {"episode": n, "video_id": vid, "url": f"https://youtu.be/{vid}",
             "studio": f"https://studio.youtube.com/video/{vid}/edit",
             "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "publish_at": publish_at.isoformat() if publish_at else None,
             "status": "scheduled" if publish_at else "private", "warnings": []}
    save_state(n, state)

    def step(name, fn):
        try:
            fn()
            print(f"      {name}: ok")
        except HttpError as e:
            msg = f"{name} failed: {_explain(e)}"
            print(f"      ! {msg}")
            state["warnings"].append(msg)

    step("thumbnail", lambda: yt.thumbnails().set(
        videoId=vid, media_body=MediaFileUpload(str(k / "thumbnail.png"), mimetype="image/png")).execute())
    step("captions", lambda: yt.captions().insert(part="snippet", body={"snippet": {
        "videoId": vid, "language": "ml", "name": "മലയാളം", "isDraft": False}},
        media_body=MediaFileUpload(str(k / "captions.srt"), mimetype="application/octet-stream")).execute())
    step("playlist", lambda: yt.playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": playlist_id(yt, playlist), "position": n - 1,
        "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute())
    save_state(n, state)
    print(f"      review: {state['studio']}")
    return state


def upload_all(schedule=None, playlist=None, dry_run=False, publish_now=False):
    if publish_now and schedule:
        raise SystemExit("Use either --publish (public right away) or --schedule (public later), not both.")
    pending = [n for n in range(1, len(episodes()) + 1) if not get_state(n)]
    if not pending:
        print("All episodes are already uploaded. See: python3 upload.py list")
        if publish_now and not dry_run:
            publish_all()
        return
    print(f"Uploading episodes {pending} in order" + (" (one per day at 18:00 IST)" if schedule == "auto" else ""))
    yt = None if dry_run else service()
    if yt:
        print(f"Channel:   {channel_name(yt)}")
    taken = taken_slots()
    for n in pending:
        try:
            st = upload_episode(n, schedule, playlist, dry_run=dry_run, yt=yt, taken=taken)
        except QuotaStop as e:
            print(f"\nStopped before episode {n}: {e}")
            if publish_now:
                publish_all()
            return
        if publish_now and not dry_run:
            try:
                publish(n)
            except SystemExit as e:
                print(f"      ! not published: {e}")
        if schedule == "auto":
            when = datetime.fromisoformat(st["publish_at"]) if st and st.get("publish_at") else next_slot(taken)
            taken.add(when.astimezone(TZ).date())
    print("\nDone. Check them in YouTube Studio, or run: python3 upload.py list")


def publish(n: int):
    from googleapiclient.errors import HttpError
    state = get_state(n)
    if not state:
        raise SystemExit(f"Episode {n} is not uploaded yet. Run: python3 upload.py {n}")
    yt = service()
    vid = state["video_id"]
    items = yt.videos().list(part="status", id=vid).execute().get("items", [])
    if not items:
        raise SystemExit("Video not found on YouTube (deleted?).")
    st = items[0]["status"]
    if st["privacyStatus"] != "public":
        st = {k: v for k, v in st.items() if k in ("privacyStatus", "embeddable", "license", "publicStatsViewable",
                                                   "selfDeclaredMadeForKids", "containsSyntheticMedia")}
        st["privacyStatus"] = "public"
        st["selfDeclaredMadeForKids"] = True
        try:
            yt.videos().update(part="status", body={"id": vid, "status": st}).execute()
        except HttpError as e:
            raise SystemExit(f"Publish failed: {_explain(e)}")
        print(f"Public: {state['url']}")
    else:
        print(f"Already public: {state['url']}")
    state["status"] = "public"
    state["published_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_state(n, state)


def publish_all():
    """Make every uploaded episode that is not public yet public. Keeps going if one fails."""
    todo = [n for n in range(1, len(episodes()) + 1)
            if (get_state(n) or {}).get("status") in ("private", "scheduled")]
    if not todo:
        print("Nothing to publish: no uploaded episode is private or scheduled. See: python3 upload.py list")
        return
    failed = []
    for n in todo:
        print(f"Episode {n}: ", end="")
        try:
            publish(n)
        except SystemExit as e:
            print(f"not published: {e}")
            failed.append(n)
    if failed:
        print(f"\nNot published: episodes {failed}. If it says 'forbidden', the API project isn't audited yet; "
              "switch them to Public in YouTube Studio instead.")
    else:
        print(f"\nPublished episodes {todo}.")


def status(n: int):
    state = get_state(n)
    if not state:
        raise SystemExit(f"Episode {n} is not uploaded yet.")
    yt = service()
    items = yt.videos().list(part="status,statistics,processingDetails", id=state["video_id"]).execute().get("items", [])
    if not items:
        raise SystemExit("Video not found on YouTube (deleted?).")
    v = items[0]
    s, c = v["status"], v.get("statistics", {})
    print(f"Episode {n}: {state['url']}\n  privacy: {s['privacyStatus']}  upload: {s.get('uploadStatus')}  "
          f"processing: {v.get('processingDetails', {}).get('processingStatus', '?')}  "
          f"made for kids: {s.get('madeForKids')}")
    if s.get("publishAt"):
        print(f"  scheduled: {s['publishAt']}")
    print(f"  views {c.get('viewCount', 0)} · likes {c.get('likeCount', 0)}")
    if s.get("rejectionReason") or s.get("failureReason"):
        print(f"  ! problem: {s.get('rejectionReason') or s.get('failureReason')}")


def list_all():
    for n, ep in enumerate(episodes(), 1):
        st = get_state(n) or {}
        when = ""
        if st.get("publish_at") and st.get("status") == "scheduled":
            when = datetime.fromisoformat(st["publish_at"]).astimezone(TZ).strftime("goes public %d %b %H:%M IST")
        ready = "video ok" if video_path(n).exists() else "VIDEO MISSING"
        print(f"{n:2}. {ep['en']:28} {st.get('status', 'not uploaded'):12} {st.get('url', ready):30} {when}")
