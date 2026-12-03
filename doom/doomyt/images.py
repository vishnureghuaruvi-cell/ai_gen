"""Find real images for what the narration is talking about.

Sources:
- TMDB (official movie / show stills, actor photos). Needs TMDB_API_KEY (v3 key) or TMDB_READ_TOKEN.
  Backdrops without a language tag are used first, because those have no title text on them.
- Wikimedia Commons (freely licensed real photos, e.g. actors at Comic-Con). No key needed.
- Your own files in episodes/<ep>/images/ (facts.md line: "image: file | name.jpg").

Downloads are cached in episodes/<ep>/images/auto/ and every image keeps its credit for the description.
"""
import hashlib
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

UA = "RoadToDoomsdayVideoTool/1.0 (personal fan-video project)"
TMDB_API, TMDB_IMG = "https://api.themoviedb.org/3", "https://image.tmdb.org/t/p/w1280"
TMDB_NOTICE = "Movie and TV images via TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB."
FREE_LICENSES = ("cc by", "cc-by", "cc0", "public domain", "pd", "cc zero")
MAX_BYTES = 25 * 1024 * 1024


def _get(url: str, headers: dict | None = None, raw=False):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    for attempt in range(4):  # Wikimedia / TMDB rate-limit bursts with 429
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read(MAX_BYTES + 1)
            break
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After") or 0) or 3 * (attempt + 1)
            if e.code not in (429, 503) or attempt == 3 or wait > 15:
                raise  # a long Retry-After means "blocked for a while": give up instead of hanging
            time.sleep(wait)
    if len(data) > MAX_BYTES:
        raise ValueError("file too large")
    return data if raw else json.loads(data.decode("utf-8", "ignore"))


# ---------- TMDB ----------
def tmdb_enabled() -> bool:
    return bool(os.environ.get("TMDB_API_KEY") or os.environ.get("TMDB_READ_TOKEN"))


def _tmdb(path: str, **params):
    headers = {}
    if os.environ.get("TMDB_READ_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["TMDB_READ_TOKEN"]
    else:
        params["api_key"] = os.environ["TMDB_API_KEY"]
    return _get(f"{TMDB_API}{path}?{urllib.parse.urlencode(params)}", headers)


def tmdb_candidates(kind: str, query: str, vertical: bool) -> list[dict]:
    """Image URLs for a movie / tv show / person, best first."""
    kind = kind if kind in ("movie", "tv", "person") else "multi"
    res = _tmdb(f"/search/{kind}", query=query, include_adult="false").get("results", [])
    if not res:
        return []
    top = res[0]
    kind = top.get("media_type", kind) if kind == "multi" else kind
    name = top.get("title") or top.get("name") or query
    out = []
    if kind == "person":
        tagged = _tmdb(f"/person/{top['id']}/tagged_images").get("results", [])
        out += [x for x in tagged if x.get("image_type") == "backdrop"]   # stills they appear in
        out += _tmdb(f"/person/{top['id']}/images").get("profiles", [])   # portraits
    elif kind in ("movie", "tv"):
        imgs = _tmdb(f"/{kind}/{top['id']}/images", include_image_language="en,null")
        backdrops = sorted(imgs.get("backdrops", []), key=lambda x: (x.get("iso_639_1") is not None,
                                                                     -x.get("vote_average", 0)))
        textless_posters = [p for p in imgs.get("posters", []) if p.get("iso_639_1") is None]
        out += (textless_posters + backdrops) if vertical else (backdrops + textless_posters)
    return [{"url": TMDB_IMG + x["file_path"], "credit": f"{name} (TMDB)", "source": "tmdb"}
            for x in out if x.get("file_path")]


# ---------- Wikimedia Commons ----------
def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def commons_candidates(query: str, limit: int = 12) -> list[dict]:
    params = {"action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {query}",
              "gsrnamespace": 6, "gsrlimit": limit, "prop": "imageinfo",
              "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 1280, "format": "json"}
    pages = _get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)) \
        .get("query", {}).get("pages", {})
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = _plain(meta.get("LicenseShortName", {}).get("value", ""))
        if ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < 900:
            continue
        if not lic.lower().startswith(FREE_LICENSES):
            continue
        artist = _plain(meta.get("Artist", {}).get("value", "")) or "unknown"
        out.append({"url": ii.get("thumburl") or ii["url"], "source": "commons",
                    "credit": f"{p['title'].removeprefix('File:')} by {artist}, {lic}, "
                              f"via Wikimedia Commons ({ii.get('descriptionurl', '')})"})
    return out


# ---------- AI scene art (rendered later on Kaggle) ----------
class AiImage:
    """A scene to be painted by an image AI (FLUX on Replicate, or SDXL on Kaggle). `path` is where the finished PNG will be (cached by prompt+seed)."""

    def __init__(self, prompt: str, seed: int, cache: Path):
        self.prompt, self.seed = prompt, seed
        self.id = hashlib.sha1(f"{prompt}|{seed}".encode()).hexdigest()[:12]
        self.path = cache / f"{self.id}.png"

    @property
    def ready(self) -> bool:
        return self.path.exists()


# ---------- picker ----------
class Picker:
    """Finds, downloads and de-duplicates images for one episode."""

    def __init__(self, folder: Path, vertical: bool):
        self.folder, self.vertical = folder, vertical
        self.cache = folder / "images" / "auto"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.used: set[str] = set()
        self.credits: list[str] = []
        self._search_cache: dict[str, list[dict]] = {}
        self.commons_blocked = False
        self.ai_cache = folder / "images" / ("ai_v" if vertical else "ai")
        self.ai_cache.mkdir(parents=True, exist_ok=True)
        self.ai: list[AiImage] = []
        self.max_ai = 40

    def _candidates(self, q: dict) -> list[dict]:
        key = json.dumps(q, sort_keys=True)
        if key in self._search_cache:
            return self._search_cache[key]
        kind, query = q.get("type", "commons"), q.get("query", "").strip()
        found = []
        try:
            if kind == "ai":
                found = [{"ai": query, "seed": s, "source": "ai"} for s in (1, 2)]  # up to 2 variations
            elif kind == "file":
                p = self.folder / "images" / query
                found = [{"path": p, "credit": None, "source": "file"}] if p.exists() else []
            elif kind in ("movie", "tv", "person") and tmdb_enabled():
                found = tmdb_candidates(kind, query, self.vertical)
            if not found and kind not in ("file", "ai") and not self.commons_blocked:
                found = commons_candidates(query)
        except Exception as e:
            print(f"      ! image search failed for {kind} '{query}': {type(e).__name__}")
        self._search_cache[key] = found
        return found

    def _download(self, c: dict):
        if c["source"] == "ai":
            if len(self.ai) >= self.max_ai:
                return None
            a = AiImage(c["ai"], c["seed"], self.ai_cache)
            self.ai.append(a)
            return a
        if c.get("path"):
            return c["path"]
        dest = self.cache / (hashlib.sha1(c["url"].encode()).hexdigest()[:16] + ".jpg")
        if not dest.exists():
            try:
                data = _get(c["url"], raw=True)
                Image.open(io.BytesIO(data)).verify()
                img = Image.open(io.BytesIO(data)).convert("RGB")
                img.save(dest, quality=92)
                time.sleep(1.5)  # be polite to the image servers
            except urllib.error.HTTPError as e:
                if e.code == 429 and c["source"] == "commons":
                    self.commons_blocked = True
                    print("      ! Wikimedia is rate-limiting this server: skipping Commons for this run")
                else:
                    print(f"      ! could not download image: HTTP {e.code}")
                return None
            except Exception as e:
                print(f"      ! could not download image: {type(e).__name__}")
                return None
        return dest

    def pick(self, queries: list[dict], n: int) -> list:
        """Up to n unused images (Path, or AiImage to be generated), taking turns between the queries."""
        lists = [self._candidates(q) for q in queries if q.get("query")]  # consumed as we go
        out = []
        while len(out) < n:
            progressed = False
            for lst in lists:
                if len(out) >= n:
                    break
                while lst:
                    c = lst.pop(0)
                    if c["source"] == "commons" and self.commons_blocked:
                        continue
                    ident = c.get("url") or str(c.get("path") or f"ai:{c.get('ai')}:{c.get('seed')}")
                    if ident in self.used:
                        continue
                    path = self._download(c)
                    if not path:
                        continue
                    self.used.add(ident)
                    out.append(path)
                    if c.get("credit") and c["credit"] not in self.credits:
                        self.credits.append(c["credit"])
                    progressed = True
                    break
            if not progressed:
                break
        return out

    def pending_ai(self) -> list[AiImage]:
        return [a for a in self.ai if not a.ready]

    def credit_lines(self) -> list[str]:
        lines = [c for c in self.credits if "(TMDB)" not in c]
        if self.ai:
            lines.append("Some scene illustrations are AI-generated.")
        if any("(TMDB)" in c for c in self.credits):
            names = sorted({c.removesuffix(" (TMDB)") for c in self.credits if "(TMDB)" in c})
            lines.insert(0, "Stills from: " + ", ".join(names) + ". " + TMDB_NOTICE)
        return lines
