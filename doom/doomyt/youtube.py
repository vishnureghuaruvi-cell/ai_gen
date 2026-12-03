"""YouTube upload for the Road to Doomsday long videos (same flow as /root/kids).

Each long video is the newest output/<id>-<slug>_<date>/ folder (not the _short ones). It already holds
video.mp4, seo.json (title, description with chapters, tags), thumbnail.png and captions.srt.

upload  -> uploads PRIVATE or scheduled, sets thumbnail, English captions, playlist; saves upload.json
publish -> makes the video public
Videos are declared NOT made for kids, and as containing synthetic media (AI voice and illustrations).
Upload state lives in episodes/<ep>/upload.json, so rebuilding a video never causes a double upload.
"""
import json
import os
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent          # /root/doom
OUT_DIR, EP_DIR = ROOT / "output", ROOT / "episodes"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]  # captions + playlists
SECRET, TOKEN = ROOT / "client_secret.json", ROOT / "token.json"
FALLBACK_SECRET = Path("/root/yt-project/client_secret.json")    # same Google app works for any channel
PENDING, URL_FILE = ROOT / ".auth_pending.json", ROOT / "auth_url.txt"
REDIRECT = "http://localhost:8080/"
CATEGORY = "24"           # Entertainment
TZ = ZoneInfo("Asia/Kolkata")
SLOT = (18, 0)            # daily release time, IST
PLAYLIST = "Road to Doomsday | Avengers: Doomsday Explained"

FRIENDLY = {
    "quotaExceeded": "Daily YouTube API quota used up (about 4 uploads/day). It resets at midnight Pacific time; "
                     "run the same command tomorrow and it continues where it stopped.",
    "uploadLimitExceeded": "Your channel hit YouTube's daily upload limit. Try again tomorrow.",
    "youtubeSignupRequired": "This Google account has no YouTube channel yet. Create one first.",
    "forbidden": "Not allowed. Check that you signed in with the account that owns the channel.",
    "insufficientPermissions": "Login is missing a permission. Run: python upload.py auth",
    "invalidPublishAt": "Schedule time must be in the future.",
}


class QuotaStop(Exception):
    pass


# ---------------------------------------------------------------- episodes
def series() -> dict:
    return json.loads((ROOT / "series.json").read_text())


def episodes() -> list[dict]:
    """Episodes that have a long video, in series order."""
    return [e for e in series()["episodes"] if not e.get("short_only")]


def find(key: str) -> dict:
    for e in episodes():
        if key in (e["id"], e["slug"]) or (key.isdigit() and int(key) == int(e["id"])):
            return e
    raise SystemExit(f"No long-video episode '{key}'. See: python upload.py list")


def folder(ep: dict) -> Path | None:
    """Newest finished long-video output folder for this episode."""
    pat = re.compile(rf"{re.escape(ep['id'])}-{re.escape(ep['slug'])}_(\d{{4}}-\d{{2}}-\d{{2}})$")
    found = [p for p in OUT_DIR.glob(f"{ep['id']}-{ep['slug']}_*") if pat.match(p.name) and (p / "video.mp4").exists()]
    return max(found, key=lambda p: p.name) if found else None


def state_file(ep: dict) -> Path:
    return EP_DIR / f"{ep['id']}-{ep['slug']}" / "upload.json"


def get_state(ep: dict):
    p = state_file(ep)
    return json.loads(p.read_text()) if p.exists() else None


def save_state(ep: dict, state: dict):
    state_file(ep).write_text(json.dumps(state, indent=2))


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
            raise SystemExit("Run `python upload.py auth --manual` first.")
        verifier = json.loads(PENDING.read_text())["code_verifier"]
        flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES, redirect_uri=REDIRECT,
                                                         code_verifier=verifier, autogenerate_code_verifier=False)
        code = _code_from(url if url else URL_FILE.read_text() if URL_FILE.exists() else "")
        try:
            flow.fetch_token(code=code)
        except Exception as e:
            raise SystemExit(f"Sign-in failed: {e}\nThe code works once and expires in a few minutes. "
                             "Run `python upload.py auth --manual` again and finish quickly.")
        creds = flow.credentials
        PENDING.unlink(missing_ok=True)
        URL_FILE.unlink(missing_ok=True)
    elif manual:
        flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES, redirect_uri=REDIRECT)
        link, _ = flow.authorization_url(access_type="offline", prompt="consent")
        PENDING.write_text(json.dumps({"code_verifier": flow.code_verifier}))
        URL_FILE.write_text("")
        print("STEP 1. Open this link in your browser and approve.\n"
              "        If Google asks which channel, pick the Road to Doomsday channel:\n\n" + link)
        print("\nSTEP 2. The browser ends on a localhost page that does not load. That is expected.")
        print(f"        Copy the WHOLE URL from the address bar (it contains 'code=') and paste it into:\n"
              f"        {URL_FILE}   (open it in VS Code, paste, Ctrl+S)")
        print("\nSTEP 3. Run within a few minutes:   python upload.py auth --finish")
        return None
    else:
        print("Waiting on port 8080 (VS Code forwards it; if not: PORTS tab -> Forward a Port -> 8080).\n"
              "If Google asks which channel, pick the Road to Doomsday channel.\n")
        flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES)
        creds = flow.run_local_server(
            port=8080, open_browser=False, access_type="offline", prompt="consent",
            authorization_prompt_message="Open this link and approve:\n\n{url}\n",
            success_message="Signed in! You can close this tab and go back to VS Code.")
    TOKEN.write_text(creds.to_json())
    TOKEN.chmod(0o600)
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
        raise SystemExit("Not signed in to YouTube. Run once: python upload.py auth   (or: auth --manual)")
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


# ---------------------------------------------------------------- schedule
def taken_slots() -> set:
    out = set()
    for ep in episodes():
        st = get_state(ep)
        if st and st.get("publish_at"):
            out.add(datetime.fromisoformat(st["publish_at"]).astimezone(TZ).date())
    return out


def next_slot(taken=None) -> datetime:
    """Next free 18:00 IST, at least 30 minutes away, one video per day."""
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


def video_body(meta: dict, publish_at) -> dict:
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": True, "embeddable": True, "publicStatsViewable": True,
              "license": "youtube"}
    if publish_at:
        status["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    tags, total = [], 0
    for t in meta.get("tags", []):            # YouTube allows 500 characters of tags in total
        if t not in tags and total + len(t) + 3 < 480:
            tags.append(t)
            total += len(t) + 3
    return {"snippet": {"title": meta["title"][:100], "description": meta["description"][:5000],
                        "tags": tags, "categoryId": CATEGORY,
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status}


def playlist_id(yt, title: str) -> str:
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req:
        res = req.execute()
        for p in res.get("items", []):
            if p["snippet"]["title"].lower() == title.lower():
                return p["id"]
        req = yt.playlists().list_next(req, res)
    s = series()
    created = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": title, "defaultLanguage": "en",
                    "description": f"{s['series']}: everything you need to know before {s['movie']}, "
                                   f"in theaters {s['release_date']}. {s['channel_tagline']}"},
        "status": {"privacyStatus": "public"}}).execute()
    print(f"      created playlist '{title}'")
    return created["id"]


# ---------------------------------------------------------------- actions
def upload_episode(ep, schedule=None, playlist=None, force=False, dry_run=False, yt=None, taken=None):
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    old = get_state(ep)
    if old and not force:
        print(f"Episode {ep['id']}: already uploaded {old['url']}  (use --force to upload again)")
        return old
    k = folder(ep)
    if not k:
        raise SystemExit(f"No video for episode {ep['id']} yet. Make it first: python make.py {ep['id']}")
    meta = json.loads((k / "seo.json").read_text())
    publish_at = parse_schedule(schedule, taken)
    body = video_body(meta, publish_at)
    playlist = playlist or PLAYLIST
    print(f"\nEpisode {ep['id']}  ({k.relative_to(ROOT)})")
    print(f"Title:     {body['snippet']['title']}")
    print(f"Privacy:   {'scheduled for ' + publish_at.strftime('%Y-%m-%d %H:%M IST') if publish_at else 'private (publish later)'}")
    print("Audience:  not made for kids · English · AI-generated media disclosed")
    print(f"Playlist:  {playlist}")
    if dry_run:
        print("Dry run, nothing uploaded. Request body:\n" + json.dumps(body, indent=2, ensure_ascii=False)[:3000])
        return {}

    yt = yt or service()
    media = MediaFileUpload(str(k / "video.mp4"), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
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
    state = {"episode": ep["id"], "video_id": vid, "url": f"https://youtu.be/{vid}",
             "studio": f"https://studio.youtube.com/video/{vid}/edit", "source": k.name,
             "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "publish_at": publish_at.isoformat() if publish_at else None,
             "status": "scheduled" if publish_at else "private", "warnings": []}
    save_state(ep, state)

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
    if (k / "captions.srt").exists():
        step("captions", lambda: yt.captions().insert(part="snippet", body={"snippet": {
            "videoId": vid, "language": "en", "name": "English", "isDraft": False}},
            media_body=MediaFileUpload(str(k / "captions.srt"), mimetype="application/octet-stream")).execute())
    pos = [e["id"] for e in episodes()].index(ep["id"])
    step("playlist", lambda: yt.playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": playlist_id(yt, playlist), "position": min(pos, playlist_count(yt, playlist)),
        "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute())
    save_state(ep, state)
    print(f"      review: {state['studio']}")
    if meta.get("pinned_comment"):
        print(f"      after it's public, post and pin this comment: {meta['pinned_comment']}")
    return state


def playlist_count(yt, title: str) -> int:
    pid = playlist_id(yt, title)
    res = yt.playlistItems().list(part="id", playlistId=pid, maxResults=1).execute()
    return res.get("pageInfo", {}).get("totalResults", 0)


def upload_all(schedule=None, playlist=None, dry_run=False, publish_now=False):
    if publish_now and schedule:
        raise SystemExit("Use either --publish (public right away) or --schedule (public later), not both.")
    pending = [e for e in episodes() if not get_state(e) and folder(e)]
    missing = [e["id"] for e in episodes() if not folder(e)]
    if missing:
        print(f"No video yet (skipped): episodes {missing}")
    if not pending:
        print("All made videos are already uploaded. See: python upload.py list")
        if publish_now and not dry_run:
            publish_all()
        return
    print(f"Uploading episodes {[e['id'] for e in pending]} in order"
          + (" (one per day at 18:00 IST)" if schedule == "auto" else ""))
    yt = None if dry_run else service()
    if yt:
        print(f"Channel:   {channel_name(yt)}")
    taken = taken_slots()
    for ep in pending:
        try:
            st = upload_episode(ep, schedule, playlist, dry_run=dry_run, yt=yt, taken=taken)
        except QuotaStop as e:
            print(f"\nStopped before episode {ep['id']}: {e}")
            if publish_now:
                publish_all()
            return
        if publish_now and not dry_run:
            try:
                publish(ep)
            except SystemExit as e:
                print(f"      ! not published: {e}")
        if schedule == "auto":
            when = datetime.fromisoformat(st["publish_at"]) if st and st.get("publish_at") else next_slot(taken)
            taken.add(when.astimezone(TZ).date())
    print("\nDone. Check them in YouTube Studio, or run: python upload.py list")


def publish(ep):
    from googleapiclient.errors import HttpError
    state = get_state(ep)
    if not state:
        raise SystemExit(f"Episode {ep['id']} is not uploaded yet. Run: python upload.py {ep['id']}")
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
        st["selfDeclaredMadeForKids"] = False
        try:
            yt.videos().update(part="status", body={"id": vid, "status": st}).execute()
        except HttpError as e:
            raise SystemExit(f"Publish failed: {_explain(e)}")
        print(f"Public: {state['url']}")
    else:
        print(f"Already public: {state['url']}")
    state["status"] = "public"
    state["published_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    save_state(ep, state)


def publish_all():
    """Make every uploaded video that is not public yet public. Keeps going if one fails."""
    todo = [e for e in episodes() if (get_state(e) or {}).get("status") in ("private", "scheduled")]
    if not todo:
        print("Nothing to publish: no uploaded video is private or scheduled. See: python upload.py list")
        return
    failed = []
    for ep in todo:
        print(f"Episode {ep['id']}: ", end="")
        try:
            publish(ep)
        except SystemExit as e:
            print(f"not published: {e}")
            failed.append(ep["id"])
    if failed:
        print(f"\nNot published: episodes {failed}. If it says 'forbidden', the API project isn't audited yet; "
              "switch them to Public in YouTube Studio instead.")
    else:
        print(f"\nPublished episodes {[e['id'] for e in todo]}.")


def status(ep):
    state = get_state(ep)
    if not state:
        raise SystemExit(f"Episode {ep['id']} is not uploaded yet.")
    yt = service()
    items = yt.videos().list(part="status,statistics,processingDetails", id=state["video_id"]).execute().get("items", [])
    if not items:
        raise SystemExit("Video not found on YouTube (deleted?).")
    v = items[0]
    s, c = v["status"], v.get("statistics", {})
    print(f"Episode {ep['id']}: {state['url']}\n  privacy: {s['privacyStatus']}  upload: {s.get('uploadStatus')}  "
          f"processing: {v.get('processingDetails', {}).get('processingStatus', '?')}")
    if s.get("publishAt"):
        print(f"  scheduled: {s['publishAt']}")
    print(f"  views {c.get('viewCount', 0)} · likes {c.get('likeCount', 0)} · comments {c.get('commentCount', 0)}")
    if s.get("rejectionReason") or s.get("failureReason"):
        print(f"  ! problem: {s.get('rejectionReason') or s.get('failureReason')}")


def list_all():
    for ep in episodes():
        st = get_state(ep) or {}
        when = ""
        if st.get("publish_at") and st.get("status") == "scheduled":
            when = datetime.fromisoformat(st["publish_at"]).astimezone(TZ).strftime("goes public %d %b %H:%M IST")
        k = folder(ep)
        ready = k.name if k else "VIDEO MISSING"
        print(f"{ep['id']}. {ep['slug']:24} {st.get('status', 'not uploaded'):12} {st.get('url', ready):36} {when}")
