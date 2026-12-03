"""YouTube upload: auth, upload (private or scheduled), playlist, captions, thumbnail, publish.

Everything a video needs is read from its output folder (video.mp4, seo.json, thumbnail.png,
captions.srt, data.json). The result is saved to upload.json in the same folder.
"""
import json
import os
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl"]  # captions, playlists, comments
ROOT = Path(__file__).resolve().parent.parent
SECRET, TOKEN = ROOT / "client_secret.json", ROOT / "token.json"
CATEGORY = "25"  # News & Politics. Use "27" for Education.

FRIENDLY = {
    "quotaExceeded": "Daily YouTube API quota used up. It resets at midnight Pacific time.",
    "uploadLimitExceeded": "Your channel hit YouTube's daily upload limit. Try again tomorrow.",
    "youtubeSignupRequired": "This Google account has no YouTube channel yet. Create one first.",
    "forbidden": "Not allowed. Check that you signed in with the account that owns the channel.",
    "insufficientPermissions": "Login is missing a permission. Run: python upload.py auth",
    "invalidPublishAt": "Schedule time must be in the future.",
}


# ---------- auth ----------
PENDING, URL_FILE = ROOT / ".auth_pending.json", ROOT / "auth_url.txt"
REDIRECT = "http://localhost:8080/"


def _code_from(text: str) -> str:
    text = text.strip().strip("'\"")
    if not text:
        raise SystemExit(f"{URL_FILE.name} is empty. Paste the localhost URL into it, save (Ctrl+S), and run again.")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(text).query)
    if "error" in q:
        raise SystemExit(f"Google returned an error: {q['error'][0]}. If it says access_denied, add your "
                         "Google account under Google Auth Platform -> Audience -> Test users.")
    if text.startswith("http") and not text.startswith("http://localhost"):
        raise SystemExit("That is a Google page URL, not the final one. Finish every approval screen "
                         "(Continue, tick 'Select all', Continue) until the browser lands on a "
                         "http://localhost:8080/?...code=... page that does not load, then copy THAT URL.")
    code = q.get("code", [None])[0] if "code=" in text else text
    if not code or " " in code or "/" not in code:
        raise SystemExit("That doesn't look like the localhost URL (it should contain 'code=').")
    return code


def login(manual: bool = False, finish: bool = False, url: str | None = None):
    """One-time Google sign-in. Saves token.json.

    Headless servers use two steps:
      python upload.py auth --manual      -> prints a link; approve it in any browser
      (paste the localhost URL the browser ends on into auth_url.txt and save)
      python upload.py auth --finish      -> completes sign-in
    """
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not SECRET.exists():
        raise SystemExit(f"Missing {SECRET}. See Readme.md -> YouTube upload setup.")
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"  # localhost redirect is plain http

    if finish:
        if not PENDING.exists():
            raise SystemExit("Run `python upload.py auth --manual` first.")
        verifier = json.loads(PENDING.read_text())["code_verifier"]
        flow = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES, redirect_uri=REDIRECT,
                                                         code_verifier=verifier,
                                                         autogenerate_code_verifier=False)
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
        flow = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES, redirect_uri=REDIRECT)
        link, _ = flow.authorization_url(access_type="offline", prompt="consent")
        PENDING.write_text(json.dumps({"code_verifier": flow.code_verifier}))
        URL_FILE.write_text("")
        print("STEP 1. Open this link in your browser and approve:\n\n" + link)
        print("\nSTEP 2. The browser ends on a localhost page that does not load. That is expected.")
        print(f"        Copy the WHOLE URL from the address bar (it contains 'code=') and paste it into:\n"
              f"        {URL_FILE}   (now open it in VS Code, paste, Ctrl+S)")
        print("\nSTEP 3. Run within a few minutes:   python upload.py auth --finish")
        return None
    else:
        print("Waiting on port 8080. In VS Code Remote, this port is forwarded to your computer, so the\n"
              "final localhost page reaches this script and sign-in finishes by itself.\n"
              "(If VS Code doesn't forward it: open the PORTS tab -> Forward a Port -> 8080.)\n")
        flow = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES)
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
        creds = None  # older token without captions/playlist permission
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


def _explain(e) -> str:
    try:
        reason = json.loads(e.content)["error"]["errors"][0]["reason"]
        return FRIENDLY.get(reason, reason)
    except Exception:
        return str(e)


# ---------- scheduling ----------
def next_slot(india: bool, now: datetime | None = None) -> datetime:
    """Next weekday pre-market slot: 08:30 IST or 08:45 New York, at least 30 min from now."""
    tz, hh, mm = (ZoneInfo("Asia/Kolkata"), 8, 30) if india else (ZoneInfo("America/New_York"), 8, 45)
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    slot = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    while slot < now + timedelta(minutes=30) or slot.weekday() >= 5:
        slot = (slot + timedelta(days=1)).replace(hour=hh, minute=mm)
    return slot


def parse_schedule(value: str | None, india: bool) -> datetime | None:
    if not value:
        return None
    if value == "auto":
        return next_slot(india)
    tz = ZoneInfo("Asia/Kolkata") if india else ZoneInfo("America/New_York")
    when = datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    if when < datetime.now(timezone.utc) + timedelta(minutes=15):
        raise SystemExit("Schedule time must be at least 15 minutes in the future.")
    return when


# ---------- helpers ----------
def load_job(folder: Path) -> dict:
    folder = Path(folder)
    need = ["video.mp4", "seo.json", "data.json"]
    missing = [f for f in need if not (folder / f).exists()]
    if missing:
        raise SystemExit(f"{folder} is missing {missing}. Run make.py first.")
    seo = json.loads((folder / "seo.json").read_text())
    facts = json.loads((folder / "data.json").read_text())
    return {"folder": folder, "seo": seo, "facts": facts,
            "india": facts["ticker"].upper().endswith((".NS", ".BO")),
            "short": folder.name.endswith("_short")}


def save_state(folder: Path, state: dict):
    (Path(folder) / "upload.json").write_text(json.dumps(state, indent=2))


def get_state(folder: Path) -> dict | None:
    p = Path(folder) / "upload.json"
    return json.loads(p.read_text()) if p.exists() else None


def video_body(job: dict, publish_at: datetime | None) -> dict:
    seo = job["seo"]
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": True,  # discloses the AI voice
              "embeddable": True, "publicStatsViewable": True}
    if publish_at:
        status["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {
        "snippet": {"title": seo["title"][:100], "description": seo["description"][:5000],
                    "tags": seo["tags"], "categoryId": CATEGORY,
                    "defaultLanguage": "en", "defaultAudioLanguage": "en"},
        "status": status,
    }


def playlist_id(yt, title: str) -> str:
    req = yt.playlists().list(part="snippet", mine=True, maxResults=50)
    while req:
        res = req.execute()
        for p in res.get("items", []):
            if p["snippet"]["title"].lower() == title.lower():
                return p["id"]
        req = yt.playlists().list_next(req, res)
    created = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": title, "description": "Daily stock analysis: fundamentals, technicals and news. "
                                                   "Not financial advice."},
        "status": {"privacyStatus": "public"}}).execute()
    print(f"      created playlist '{title}'")
    return created["id"]


# ---------- main actions ----------
def upload_folder(folder, schedule: str | None = None, playlist: str | None = None,
                  force: bool = False, dry_run: bool = False) -> dict:
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    job = load_job(folder)
    folder = job["folder"]
    old = get_state(folder)
    if old and not force:
        raise SystemExit(f"Already uploaded: {old['url']}  (use --force to upload again)")
    publish_at = parse_schedule(schedule, job["india"])
    body = video_body(job, publish_at)
    playlist = playlist or ("Stock Analysis Shorts" if job["short"] else "Daily Stock Analysis")

    print(f"Title:     {body['snippet']['title']}")
    print(f"Privacy:   {'scheduled for ' + publish_at.strftime('%Y-%m-%d %H:%M %Z') if publish_at else 'private (publish later)'}")
    print(f"Playlist:  {playlist}")
    print(f"Tags:      {len(body['snippet']['tags'])} · Description: {len(body['snippet']['description'])} chars")
    if dry_run:
        print("\nDry run, nothing uploaded. Request body:\n" + json.dumps(body, indent=2, ensure_ascii=False)[:3000])
        return {}

    yt = service()
    print(f"Channel:   {channel_name(yt)}")
    media = MediaFileUpload(str(folder / "video.mp4"), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=True)
    resp = None
    try:
        while resp is None:
            st, resp = req.next_chunk(num_retries=5)  # retries network errors and 5xx with backoff
            if st:
                print(f"\r      uploading {st.progress() * 100:5.1f}%", end="", flush=True)
    except HttpError as e:
        raise SystemExit(f"\nUpload failed: {_explain(e)}")
    vid = resp["id"]
    print(f"\r      uploaded: https://youtu.be/{vid}          ")

    state = {"video_id": vid, "url": f"https://youtu.be/{vid}",
             "studio": f"https://studio.youtube.com/video/{vid}/edit",
             "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "publish_at": publish_at.isoformat() if publish_at else None,
             "status": "scheduled" if publish_at else "private", "warnings": []}
    save_state(folder, state)  # save early so a later failure can't cause a double upload

    def step(name, fn):
        try:
            fn()
            print(f"      {name}: ok")
        except HttpError as e:
            msg = f"{name} failed: {_explain(e)}"
            print(f"      ! {msg}")
            state["warnings"].append(msg)

    thumb = folder / "thumbnail.png"
    if thumb.exists():  # custom thumbnails need a phone-verified channel
        step("thumbnail", lambda: yt.thumbnails().set(
            videoId=vid, media_body=MediaFileUpload(str(thumb), mimetype="image/png")).execute())
    srt = folder / "captions.srt"
    if srt.exists():
        step("captions", lambda: yt.captions().insert(part="snippet", body={"snippet": {
            "videoId": vid, "language": "en", "name": "English", "isDraft": False}},
            media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream")).execute())
    step("playlist", lambda: yt.playlistItems().insert(part="snippet", body={"snippet": {
        "playlistId": playlist_id(yt, playlist),
        "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute())
    save_state(folder, state)

    print(f"\nReview it here: {state['studio']}")
    if publish_at:
        print(f"It goes public automatically at {publish_at.strftime('%Y-%m-%d %H:%M %Z')}. "
              f"To cancel, set it to Private in Studio.\nAfter it is live, run: python upload.py publish {folder}"
              f"  (posts the comment to pin)")
    else:
        print(f"When it looks right, run: python upload.py publish {folder}")
    return state


def publish(folder, comment: bool = True) -> None:
    """Make an uploaded video public and post the engagement comment (pin it in Studio)."""
    from googleapiclient.errors import HttpError

    job = load_job(folder)
    state = get_state(job["folder"])
    if not state:
        raise SystemExit("Not uploaded yet. Run: python upload.py " + str(folder))
    yt = service()
    vid = state["video_id"]
    items = yt.videos().list(part="status", id=vid).execute().get("items", [])
    if not items:
        raise SystemExit("Video not found on YouTube (deleted?).")
    st = items[0]["status"]
    if st["privacyStatus"] != "public":
        st = {k: v for k, v in st.items() if k in ("privacyStatus", "embeddable", "license",
                                                   "publicStatsViewable", "selfDeclaredMadeForKids",
                                                   "containsSyntheticMedia")}
        st["privacyStatus"] = "public"
        try:
            yt.videos().update(part="status", body={"id": vid, "status": st}).execute()
        except HttpError as e:
            raise SystemExit(f"Publish failed: {_explain(e)}")
        print(f"Public: {state['url']}")
    else:
        print(f"Already public: {state['url']}")
    state["status"] = "public"
    state["published_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if comment and not state.get("comment_id"):
        text = job["seo"].get("pinned_comment")
        if text:
            try:
                c = yt.commentThreads().insert(part="snippet", body={"snippet": {
                    "videoId": vid, "topLevelComment": {"snippet": {"textOriginal": text}}}}).execute()
                state["comment_id"] = c["id"]
                print(f"Comment posted. Pin it (the API can't): {state['studio'].replace('/edit', '/comments')}")
            except HttpError as e:
                print(f"! comment not posted: {_explain(e)}")
    save_state(job["folder"], state)


def status(folder) -> None:
    state = get_state(folder)
    if not state:
        raise SystemExit("Not uploaded yet.")
    yt = service()
    items = yt.videos().list(part="status,statistics,processingDetails", id=state["video_id"]).execute().get("items", [])
    if not items:
        raise SystemExit("Video not found on YouTube (deleted?).")
    v = items[0]
    s, n = v["status"], v.get("statistics", {})
    print(f"{state['url']}\n  privacy: {s['privacyStatus']}  upload: {s.get('uploadStatus')}  "
          f"processing: {v.get('processingDetails', {}).get('processingStatus', '?')}")
    if s.get("publishAt"):
        print(f"  scheduled: {s['publishAt']}")
    print(f"  views {n.get('viewCount', 0)} · likes {n.get('likeCount', 0)} · comments {n.get('commentCount', 0)}")
    if s.get("rejectionReason") or s.get("failureReason"):
        print(f"  ! problem: {s.get('rejectionReason') or s.get('failureReason')}")
