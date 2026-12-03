"""Title, description, tags and trending hashtags tuned for YouTube search.

Trending signals (live, at run time):
  1. YouTube search autocomplete: what people are typing into YouTube right now (no key needed).
  2. Optional YOUTUBE_API_KEY: hashtags/tags used by the most-viewed videos on this stock
     in the last 7 days.
"""
import json
import os
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from .script import DISCLAIMER, check_numbers

MAX_TITLE = 70        # YouTube allows 100, but search results cut off around 60-70
MAX_TAG_CHARS = 480   # YouTube's limit is 500 for all tags together
MAX_HASHTAGS = 8
JUNK = {"app", "login", "calculator", "robinhood", "webull", "zerodha", "groww", "meme", "memes",
        "telugu", "tamil", "hindi", "kannada", "malayalam", "marathi", "bengali", "gujarati"}      # YouTube ignores ALL hashtags if there are more than 15


# ---------- trending signals ----------
def youtube_suggestions(query: str, india: bool) -> list[str]:
    url = ("https://suggestqueries.google.com/complete/search?client=firefox&ds=yt"
           f"&hl=en&gl={'IN' if india else 'US'}&q=" + urllib.parse.quote(query))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        return json.loads(urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore"))[1]
    except Exception as e:
        print(f"      ! suggestions failed for '{query}': {e}")
        return []


def trending_searches(symbol: str, company: str, india: bool) -> list[str]:
    word = "share" if india else "stock"
    seen, out = set(), []
    for q in [f"{symbol} {word}", f"{company} {word}", f"{symbol} {word} prediction"]:
        for s in youtube_suggestions(q, india):
            if s not in seen and not (set(s.lower().split()) & JUNK):
                seen.add(s)
                out.append(s)
    return out[:20]


def trending_hashtags_api(symbol: str, india: bool) -> list[str]:
    """Hashtags and tags from top videos on this stock in the last 7 days (needs YOUTUBE_API_KEY)."""
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        return []
    try:
        from googleapiclient.discovery import build
        yt = build("youtube", "v3", developerKey=key, cache_discovery=False)
        since = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
        res = yt.search().list(q=f"{symbol} {'share' if india else 'stock'}", type="video",
                               order="viewCount", publishedAfter=since, maxResults=25, part="id",
                               regionCode="IN" if india else "US", relevanceLanguage="en").execute()
        ids = [i["id"]["videoId"] for i in res.get("items", [])]
        if not ids:
            return []
        vids = yt.videos().list(id=",".join(ids), part="snippet").execute().get("items", [])
        c = Counter()
        for v in vids:
            sn = v["snippet"]
            for h in re.findall(r"#(\w+)", sn.get("title", "") + " " + sn.get("description", "")):
                c[h.lower()] += 1
            for t in sn.get("tags", []):
                if " " not in t and len(t) < 25:
                    c[t.lower()] += 1
        return [h for h, n in c.most_common(25) if n >= 2]
    except Exception as e:
        print(f"      ! YouTube API trending failed: {e}")
        return []


# ---------- helpers ----------
def hashtag(text: str) -> str:
    words = re.sub(r"[^A-Za-z0-9 ]", " ", text).split()
    return "#" + "".join(w if any(c.isupper() for c in w) else w.capitalize() for w in words)


def fit_tags(tags: list[str]) -> list[str]:
    out, total, seen = [], 0, set()
    for t in tags:
        t = re.sub(r"[<>,#\"]", "", t).strip()
        cost = len(t) + (2 if " " in t else 0) + 1
        if t and t.lower() not in seen and total + cost <= MAX_TAG_CHARS:
            out.append(t)
            seen.add(t.lower())
            total += cost
    return out


def chapter_lines(chapters: list[tuple[str, float]]) -> str:
    return "\n".join(f"{int(s // 60)}:{int(s % 60):02d} {name}" for name, s in chapters)


def best_publish_time(india: bool) -> str:
    """Roughly 45 minutes before the market opens, when people search for 'today' videos."""
    return "08:30 IST (before the 9:15 NSE open)" if india else \
        "08:45 ET (before the 9:30 NYSE open) or 16:15 ET (right after close)"


# ---------- writers ----------
SEO_SYSTEM = """You are a YouTube SEO expert for a stock analysis channel.
Write metadata that ranks in YouTube search and earns clicks, while staying accurate.

Rules:
- Titles: under 65 characters. Start with the exact search phrase people use (from trending_searches),
  e.g. "AAPL Stock Analysis Today". Add one concrete number from the facts and a curiosity hook.
  Use the verdict word honestly ("Bullish Signals", "Bearish Warning", "Mixed Signals"). No "buy now",
  no guaranteed targets, no fake urgency, no all-caps titles, at most 1 emoji.
- hook: the first 2 lines of the description (shown in search). Under 200 characters total.
  Put the main search phrase in the first sentence.
- keywords_paragraph: 2-3 natural sentences that weave in 5-8 trending_searches phrases. No lists.
- pinned_comment: a question that invites viewers to comment their view on the stock.
- hashtags: 5-8, most relevant first. Prefer the ticker, ticker+stock, and ones in trending_hashtags.
  No spaces inside a hashtag.
- tags: 15-25 search phrases, most important first; include trending_searches phrases verbatim.
- Only use numbers that appear in the facts."""

SEO_SCHEMA = {
    "type": "object",
    "properties": {
        "titles": {"type": "array", "items": {"type": "string"}, "description": "3 title options, best first"},
        "hook": {"type": "string"},
        "keywords_paragraph": {"type": "string"},
        "pinned_comment": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["titles", "hook", "keywords_paragraph", "pinned_comment", "hashtags", "tags"],
    "additionalProperties": False,
}


def _with_claude(ctx: dict) -> dict:
    import anthropic

    resp = anthropic.Anthropic().beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SEO_SCHEMA}},
        system=SEO_SYSTEM,
        messages=[{"role": "user", "content": json.dumps(ctx, indent=1)}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("refused")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


def _template(ctx: dict) -> dict:
    f, sym, word = ctx["facts"], ctx["symbol"], ctx["word"]
    co, v, p = ctx["company_short"], f["signal"]["verdict"], f["price"]
    cur = "₹" if f["currency"] == "INR" else "$" if f["currency"] == "USD" else ""
    mood = {"Bullish": "Bullish Signals", "Bearish": "Bearish Warning", "Neutral": "Mixed Signals"}[v]
    d = date.today().strftime("%b %d").replace(" 0", " ")
    titles = [
        f"{sym} {word.title()} Analysis Today: {mood} at {cur}{p['last_close']:,.0f}? ({d})",
        f"{co} {word.title()} Prediction: {mood} | {sym} Technical Analysis",
        f"Is {co} {word.title()} {v}? {sym} Analysis & News ({d})",
    ]
    searches = ctx["trending_searches"]
    kw = ", ".join(searches[:6]) if searches else f"{sym} {word} analysis"
    return {
        "titles": titles,
        "hook": f"{sym} {word} analysis today: our indicators look {v.lower()}. "
                f"We cover {co}{chr(39) if co.endswith('s') else chr(39) + 's'} fundamentals, chart levels and the latest news in under 2 minutes.",
        "keywords_paragraph": f"This video covers what people are searching for right now: {kw}. "
                              f"We look at the trend, RSI, MACD, support and resistance, valuation and growth.",
        "pinned_comment": f"Are you bullish or bearish on {sym} this week? Tell us your view below 👇",
        "hashtags": [sym, f"{sym} {word}", f"{co} {word}"] + ctx["trending_hashtags"][:3],
        "tags": searches + [sym, co, f"{co} {word}", f"{sym} {word} analysis",
                            f"{sym} {word} prediction", f"{sym} {word} news today"],
    }


def build(facts: dict, chapters: list[tuple[str, float]], short: bool, use_ai: bool, india: bool) -> dict:
    symbol = facts["ticker"].split(".")[0]
    company_short = re.sub(r"\b(Inc|Corp|Corporation|Ltd|Limited|plc|Co)\b\.?,?", "", facts["company"]).strip(" ,.")
    word = "share" if india else "stock"
    searches = trending_searches(symbol, company_short, india)
    tags_api = trending_hashtags_api(symbol, india)
    market_tags = (["#StockMarketIndia", "#Nifty50", "#ShareMarket", "#Sensex"] if india
                   else ["#StockMarket", "#Stocks", "#Investing", "#WallStreet"])
    ctx = {
        "facts": {k: facts[k] for k in ["ticker", "company", "date", "currency", "price", "fundamentals",
                                        "technicals", "signal"]} | {"news_headlines": [n["title"] for n in facts["news"]]},
        "symbol": symbol, "company_short": company_short, "word": word,
        "format": "YouTube Short (vertical, under 3 minutes)" if short else "regular video",
        "trending_searches": searches,
        "trending_hashtags": tags_api,
        "market_hashtags": market_tags,
    }

    seo = None
    if use_ai:
        try:
            seo = _with_claude(ctx)
            bad = check_numbers({"title": " ".join(seo["titles"]), "hook": seo["hook"]}, facts)
            if bad:
                print(f"      ! SEO text used numbers not in data {bad}; using template")
                seo = None
        except Exception as e:
            print(f"      ! Claude SEO failed ({e}); using template")
    if seo is None:
        seo = _template(ctx)

    # Title: first option that fits
    title = next((t for t in seo["titles"] if len(t) <= MAX_TITLE), seo["titles"][0][:MAX_TITLE])
    if short and "#shorts" not in title.lower() and len(title) <= MAX_TITLE - 8:
        title += " #shorts"

    # Hashtags: AI/template picks + market tags + #shorts, cleaned, deduped, capped
    raw = seo["hashtags"] + market_tags + (["shorts"] if short else [])
    hashtags, seen = [], set()
    for h in raw:
        h = hashtag(h.lstrip("#"))
        if len(h) > 2 and h.lower() not in seen:
            seen.add(h.lower())
            hashtags.append(h)
    hashtags = hashtags[:MAX_HASHTAGS]

    tags = fit_tags(seo["tags"] + searches + [symbol, facts["company"]])

    p, fu, t, sig = facts["price"], facts["fundamentals"], facts["technicals"], facts["signal"]
    key_numbers = [
        f"📊 Price: {p['last_close']:,.2f} {facts['currency']} ({p['change_1d_pct']:+}% today)" if p["change_1d_pct"] is not None else None,
        f"📈 1 year: {p['change_1y_pct']:+}%" if p["change_1y_pct"] is not None else None,
        f"🧮 P/E: {fu['trailing_pe']}" if fu["trailing_pe"] else None,
        f"🎯 Analyst target (avg): {fu['analyst_target_mean']}" if fu["analyst_target_mean"] else None,
        f"⚡ RSI: {t['rsi14']} · Support {t['support_60d']} · Resistance {t['resistance_60d']}",
        f"🧭 Signal: {sig['verdict']} (score {sig['total_score']:+d})",
    ]
    news = "\n".join(f"• {n['title']} ({n['source']})" for n in facts["news"][:4])
    description = "\n".join(x for x in [
        seo["hook"], "",
        "\n".join(k for k in key_numbers if k), "",
        "⏱️ Chapters" if not short else None,
        chapter_lines(chapters) if not short else None,
        "" if not short else None,
        "📰 News covered:\n" + news + "\n" if news else None,
        seo["keywords_paragraph"], "",
        "🔔 Subscribe for daily stock analysis. Comment the next ticker you want us to cover!", "",
        f"⚠️ NOT FINANCIAL ADVICE. {DISCLAIMER}",
        "Data: Yahoo Finance and Google News (may be delayed or contain errors). "
        "Voice is AI-generated; script is AI-assisted and human-reviewed.", "",
        " ".join(hashtags),
    ] if x is not None)[:4900]

    return {
        "title": title,
        "alt_titles": [x for x in seo["titles"] if x != title.replace(" #shorts", "")],
        "description": description,
        "tags": tags,
        "hashtags": hashtags,
        "pinned_comment": seo["pinned_comment"],
        "best_publish_time": best_publish_time(india),
        "trending_searches": searches,
        "trending_hashtags_from_top_videos": tags_api,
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

HASHTAGS (already at the end of the description; the first 3 show above the title)
{" ".join(seo['hashtags'])}

PIN THIS COMMENT
{seo['pinned_comment']}

BEST TIME TO PUBLISH
{seo['best_publish_time']}

WHAT PEOPLE ARE SEARCHING ON YOUTUBE RIGHT NOW
""" + "\n".join(f"- {s}" for s in seo["trending_searches"]) + """

CHECKLIST
- Upload thumbnail.png as the custom thumbnail
- Upload captions.srt as English subtitles (done automatically with --upload)
- Add an end screen (subscribe + latest video) in YouTube Studio
- Add the video to a playlist, e.g. "Daily Stock Analysis"
- Reply to comments in the first hour
"""
    (out_dir / "upload_kit.txt").write_text(kit)
