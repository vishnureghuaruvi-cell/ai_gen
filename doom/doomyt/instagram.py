"""Instagram Reels upload for Road to Doomsday (Instagram API with Instagram Login).

Every Short folder (output/*_short, *_short_pN, fact_*_short) is a Reel. They are posted in series order:
episode 01 part 1, part 2, part 3, then 02 ..., with the fact Reels last.

Posting a Reel: create a REELS container with upload_type=resumable, send video.mp4 to rupload.facebook.com,
wait until Instagram has processed it, then publish. The cover is the frame at 2.5 s (the same as cover.jpg).
Posted Reels are recorded in episodes/<ep>/instagram.json so nothing is posted twice.
"""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent          # /root/doom
OUT_DIR, EP_DIR = ROOT / "output", ROOT / "episodes"
API = "v23.0"
IG_GRAPH = f"https://graph.instagram.com/{API}"      # Instagram-login tokens (IGAA...)
FB_GRAPH = f"https://graph.facebook.com/{API}"       # Facebook / system-user tokens (EAA...)
RUPLOAD = f"https://rupload.facebook.com/ig-api-upload/{API}"
TOKEN_FILE = ROOT / "instagram_token.json"
COVER_MS = 2500                                        # cover frame, matches cover.jpg

NAME = re.compile(r"^(?:(?P<id>\d\d)-(?P<slug>[a-z0-9-]+)|fact_(?P<fact>\d\d))_(?P<date>\d{4}-\d{2}-\d{2})_short(?:_p(?P<part>\d+))?$")

SETUP = """Instagram is not connected yet. One-time setup (about 10 minutes):
  1. In the Instagram app: Settings -> Account type and tools -> switch to a Professional account (Creator).
  2. Go to https://developers.facebook.com/apps -> Create app -> use case
     "Manage messaging & content on Instagram".
  3. In the app: Instagram -> "API setup with Instagram login" -> Add account (log in with the channel's
     Instagram) -> Generate token. Allow content publishing.
  4. Put the token in /root/doom/.env as:   INSTAGRAM_ACCESS_TOKEN=IGAA...
  5. Check it:   python instagram.py check"""


class Stop(Exception):
    pass


# ---------------------------------------------------------------- token
def _load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _saved() -> dict:
    return json.loads(TOKEN_FILE.read_text()) if TOKEN_FILE.exists() else {}


def token() -> str:
    """The newest token: the refreshed one in instagram_token.json, else INSTAGRAM_ACCESS_TOKEN from .env."""
    _load_env()
    env_tok = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    saved = _saved()
    if env_tok and saved.get("from_env") != env_tok[-12:]:   # a new token was pasted into .env
        return env_tok
    return saved.get("token") or env_tok


def _save_token(tok: str, expires_in: int | None):
    _load_env()
    TOKEN_FILE.write_text(json.dumps({
        "token": tok, "refreshed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "expires_in_days": round((expires_in or 0) / 86400, 1),
        "from_env": os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()[-12:]}, indent=2))
    TOKEN_FILE.chmod(0o600)


def is_fb_token() -> bool:
    return token().startswith("EAA")


def graph() -> str:
    return FB_GRAPH if is_fb_token() else IG_GRAPH


def refresh(force=False):
    """Instagram-login tokens last 60 days: refresh at most once a week. System-user (EAA) tokens don't expire."""
    if is_fb_token():
        return
    saved = _saved()
    if not force and saved.get("refreshed_at"):
        age = datetime.now(timezone.utc) - datetime.fromisoformat(saved["refreshed_at"])
        if age.days < 7 and saved.get("from_env") == os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()[-12:]:
            return
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": token()}, timeout=30)
    if r.ok:
        d = r.json()
        _save_token(d["access_token"], d.get("expires_in"))
        print(f"      token refreshed (valid {round(d.get('expires_in', 0) / 86400)} more days)")
    elif force:
        print(f"      ! token refresh failed: {_err(r)}")


def _err(r) -> str:
    try:
        e = r.json().get("error", {})
        msg = e.get("error_user_msg") or e.get("message") or r.text
        code = e.get("code")
    except Exception:
        return f"HTTP {r.status_code}: {r.text[:300]}"
    if code == 190:
        return f"{msg}\nThe token is invalid or expired. Generate a new one (see: python instagram.py check)."
    if code in (4, 9, 17, 32, 613) or "limit" in str(msg).lower():
        return f"{msg}\nInstagram's rate or posting limit was reached. Try again later."
    return f"{msg} (code {code})"


def api(method: str, path: str, **params) -> dict:
    tok = token()
    if not tok:
        raise SystemExit(SETUP)
    r = requests.request(method, f"{graph()}/{path}", params={**params, "access_token": tok}, timeout=60)
    if not r.ok:
        raise Stop(_err(r))
    return r.json()


def me() -> dict:
    if is_fb_token():                       # system-user token: the Instagram account ID comes from .env
        uid = os.environ.get("INSTAGRAM_USER_ID", "").strip()
        if not uid:
            raise SystemExit("Add INSTAGRAM_USER_ID=<Instagram account ID> to .env "
                             "(Business settings -> Instagram accounts shows the ID).")
        d = api("GET", uid, fields="id,username,media_count")
        return {"user_id": d["id"], "username": d.get("username"), "account_type": "business",
                "media_count": d.get("media_count", 0)}
    return api("GET", "me", fields="user_id,username,account_type,media_count")


# ---------------------------------------------------------------- the Reel queue
def series() -> dict:
    return json.loads((ROOT / "series.json").read_text())


def reels() -> list[dict]:
    """Newest folder for each Reel, in posting order."""
    order = {e["id"]: i for i, e in enumerate(series()["episodes"])}
    best = {}
    for p in OUT_DIR.iterdir():
        m = NAME.match(p.name)
        if not m or not (p / "video.mp4").exists() or not (p / "state.json").exists():
            continue
        if m["fact"]:
            key, ep_dir, sort = f"fact_{m['fact']}", EP_DIR / "countdown", (999, int(m["fact"]))
        else:
            key = f"{m['id']}" + (f"-p{m['part']}" if m["part"] else "")
            ep_dir = EP_DIR / f"{m['id']}-{m['slug']}"
            sort = (order.get(m["id"], 500), int(m["part"] or 0))
        if key not in best or p.name > best[key]["folder"].name:
            best[key] = {"key": key, "folder": p, "ep_dir": ep_dir, "sort": sort, "ep_id": m["id"]}
    return sorted(best.values(), key=lambda r: r["sort"])


def find(arg: str) -> list[dict]:
    """'01' -> every part of episode 01; '01-p2', 'fact_01' or an output folder name -> that Reel."""
    arg = Path(arg).name.strip("/")
    all_ = reels()
    hit = [r for r in all_ if arg in (r["key"], r["folder"].name)]
    if not hit and re.fullmatch(r"\d{1,2}", arg):
        hit = [r for r in all_ if r["ep_id"] == f"{int(arg):02d}"]
    if not hit:
        raise SystemExit(f"No Reel '{arg}'. See: python instagram.py list")
    return hit


def _states(r) -> dict:
    p = r["ep_dir"] / "instagram.json"
    return json.loads(p.read_text()) if p.exists() else {}


def get_state(r):
    return _states(r).get(r["key"])


def save_state(r, st: dict):
    all_ = _states(r)
    all_[r["key"]] = st
    r["ep_dir"].mkdir(parents=True, exist_ok=True)
    (r["ep_dir"] / "instagram.json").write_text(json.dumps(all_, indent=2))


def caption(r) -> str:
    """Build the caption fresh from the saved script (so caption fixes apply without re-rendering)."""
    from doomyt import seo as SEO
    st = json.loads((r["folder"] / "state.json").read_text())
    ctx = st["ctx"]
    ep = next((e for e in series()["episodes"] if e["id"] == ctx["ep"]["id"]), None)
    if ep:
        ctx["ep"] = {**ctx["ep"], "ig_tags": ep.get("ig_tags", [])}
    meta = json.loads((r["folder"] / "seo.json").read_text())
    text, _ = SEO.instagram_caption(meta, st["script"], ctx, st.get("credits", []))
    SEO.write_instagram(meta, st["script"], ctx, st.get("credits", []), r["folder"])  # keep instagram.txt in step
    return text


# ---------------------------------------------------------------- getting the video to Instagram
class _Tunnel:
    """Serve ONE file at a random path through a temporary Cloudflare quick tunnel (trycloudflare.com).

    Used with system-user (EAA) tokens, whose direct upload Instagram rejects: Instagram downloads the
    video from the link instead. Only that file is reachable, and the tunnel closes as soon as we're done.
    """

    def __init__(self, path: Path):
        self.path, self.name = path, f"{os.urandom(12).hex()}.mp4"

    def __enter__(self):
        import http.server
        import subprocess
        import threading
        size, path, name = self.path.stat().st_size, self.path, self.name

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, body: bool):
                if self.path.split("?")[0] != f"/{name}":
                    self.send_error(404)
                    return
                start, end = 0, size - 1
                m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                if m and (m[1] or m[2]):
                    start, end = (int(m[1]), int(m[2] or size - 1)) if m[1] else (size - int(m[2]), size - 1)
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                else:
                    self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()
                if body:
                    with open(path, "rb") as f:
                        f.seek(start)
                        left = end - start + 1
                        while left > 0:
                            chunk = f.read(min(1 << 20, left))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            left -= len(chunk)

            def do_GET(self):
                self._send(True)

            def do_HEAD(self):
                self._send(False)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        port = self.server.server_address[1]
        exe = ROOT / ".bin" / "cloudflared"
        if not exe.exists():
            raise Stop(f"Missing {exe}. Download it: curl -sSL -o {exe} "
                       "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 "
                       f"&& chmod +x {exe}")
        self.proc = subprocess.Popen([str(exe), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        base, ready, t0 = None, False, time.time()
        while time.time() - t0 < 90 and not (base and ready):   # wait for the URL AND a live connection
            line = self.proc.stderr.readline()
            if not line and self.proc.poll() is not None:
                break
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line or "")
            if m and not base:
                base = m.group(0)
            ready = ready or "Registered tunnel connection" in (line or "")
        if not (base and ready):
            self.__exit__()
            raise Stop("Could not open a temporary Cloudflare tunnel. Try again in a minute.")
        threading.Thread(target=lambda: [None for _ in self.proc.stderr], daemon=True).start()  # keep pipe drained
        self.url = f"{base}/{self.name}"
        time.sleep(5)                                     # let the new hostname go live before the first lookup
        for _ in range(20):                               # check via Cloudflare DNS: this server's resolver may
            if self._live():                              # have cached a "not found" for the brand-new name
                return self
            time.sleep(3)
        print(" (couldn't confirm the link from here; letting Instagram try)", end="", flush=True)
        return self

    def _live(self) -> bool:
        import subprocess
        try:
            out = subprocess.run(["curl", "-s", "-I", "-o", "/dev/null", "-w", "%{http_code}", "-m", "10",
                                  "--doh-url", "https://1.1.1.1/dns-query", self.url],
                                 capture_output=True, text=True, timeout=15).stdout
            return out.strip() == "200"
        except Exception:
            return False

    def __exit__(self, *exc):
        if getattr(self, "proc", None):
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except Exception:
                self.proc.kill()
        if getattr(self, "server", None):
            self.server.shutdown()


def _wait(cid: str):
    print(" Instagram is processing it", end="", flush=True)
    for _ in range(90):                                   # up to 15 minutes
        s = api("GET", cid, fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            print(" ready.")
            return
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise Stop(f"Instagram could not process the video: {s.get('status')}")
        print(".", end="", flush=True)
        time.sleep(10)
    raise Stop("Instagram is still processing after 15 minutes. Run the same command again later.")


def make_container(uid: str, video: Path, text: str) -> str:
    """Create a Reel container holding the video, ready to publish. Returns its id."""
    common = dict(media_type="REELS", caption=text, share_to_feed="true", thumb_offset=str(COVER_MS))
    if is_fb_token():                                     # system-user token: Instagram fetches a temporary link
        print("      opening a temporary link for Instagram to download the video...", end="", flush=True)
        with _Tunnel(video) as tun:
            cid = api("POST", f"{uid}/media", video_url=tun.url, **common)["id"]
            _wait(cid)                                    # keep the link open until Instagram has the video
        return cid
    size = video.stat().st_size                           # Instagram-login token: direct resumable upload
    c = api("POST", f"{uid}/media", upload_type="resumable", **common)
    print("      uploading video...", end="", flush=True)
    data = video.read_bytes()
    up = requests.post(c.get("uri") or f"{RUPLOAD}/{c['id']}", data=data, timeout=600, headers={
        "Authorization": f"OAuth {token()}", "offset": "0", "file_size": str(size)})
    if not up.ok:
        raise Stop(f"video upload failed: {_err(up)}")
    _wait(c["id"])
    return c["id"]


def test_upload(r):
    """Everything except publishing: proves the video gets to Instagram. Nothing appears on the account."""
    uid = me()["user_id"]
    print(f"Test (not posted): {r['key']}  {r['folder'].name}")
    cid = make_container(uid, r["folder"] / "video.mp4", "test")
    print(f"OK: Instagram has the video and it is ready to publish (container {cid}, never published; "
          "it expires on its own in 24 h).")



# ---------------------------------------------------------------- posting
def post(r, dry_run=False, force=False) -> dict | None:
    old = get_state(r)
    if old and not force:
        print(f"{r['key']}: already posted {old['permalink']}  (use --force to post again)")
        return old
    text = caption(r)
    video = r["folder"] / "video.mp4"
    size = video.stat().st_size
    print(f"\n{r['key']}  ({r['folder'].name}, {size / 1e6:.1f} MB)")
    print("  " + text.split("\n")[0])
    if dry_run:
        print("Dry run, nothing posted. Caption:\n" + "-" * 40 + f"\n{text}\n" + "-" * 40 + f"\n({len(text)} characters)")
        return None
    refresh()
    uid = me()["user_id"]
    cid = make_container(uid, video, text)
    mid = api("POST", f"{uid}/media_publish", creation_id=cid)["id"]
    link = api("GET", mid, fields="permalink").get("permalink", "")
    print(f"\n      posted: {link}")
    st = {"media_id": mid, "permalink": link, "folder": r["folder"].name,
          "posted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save_state(r, st)
    print("      In the app, open the Reel -> ... -> Edit -> add the 'AI info' label if Instagram didn't add it.")
    return st


def post_many(items: list[dict], dry_run=False, force=False):
    done = 0
    for r in items:
        try:
            if post(r, dry_run, force) is not None or dry_run:
                done += 1
        except Stop as e:
            print(f"\n! {r['key']} not posted: {e}")
            break
    return done


def pending() -> list[dict]:
    return [r for r in reels() if not get_state(r)]


def check():
    tok = token()
    if not tok:
        raise SystemExit(SETUP)
    try:
        info = me()
    except Stop as e:
        raise SystemExit(f"Instagram said: {e}")
    print(f"Connected: @{info.get('username')}  ({info.get('account_type')}, {info.get('media_count', 0)} posts)")
    try:
        q = api("GET", f"{info['user_id']}/content_publishing_limit", fields="quota_usage,config")
        d = (q.get("data") or [{}])[0]
        print(f"Posts used in the last 24 h: {d.get('quota_usage', 0)} of {d.get('config', {}).get('quota_total', 50)}")
    except Stop:
        pass
    refresh(force=not _saved())


def list_all():
    for r in reels():
        st = get_state(r) or {}
        print(f"{r['key']:9} {'posted' if st else 'pending':8} {st.get('permalink') or r['folder'].name}")
    print(f"\n{len(pending())} Reel(s) waiting.")
