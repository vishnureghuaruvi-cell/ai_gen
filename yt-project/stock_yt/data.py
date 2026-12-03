"""Fetch price history, fundamentals and news for one ticker."""
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import yfinance as yf


def is_india(ticker: str) -> bool:
    return ticker.upper().endswith((".NS", ".BO"))


def fetch_prices(ticker: str):
    df = yf.Ticker(ticker).history(period="2y", interval="1d", auto_adjust=False)
    if df.empty:
        raise SystemExit(f"No price data for '{ticker}'. Check the symbol (India: RELIANCE.NS).")
    df.index = df.index.tz_localize(None)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def fetch_fundamentals(ticker: str) -> dict:
    info = yf.Ticker(ticker).info or {}
    keys = [
        "shortName", "longName", "sector", "industry", "currency", "marketCap",
        "trailingPE", "forwardPE", "priceToBook", "revenueGrowth", "earningsGrowth",
        "profitMargins", "operatingMargins", "debtToEquity", "returnOnEquity",
        "dividendYield", "targetMeanPrice", "targetHighPrice", "targetLowPrice",
        "recommendationKey", "numberOfAnalystOpinions", "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
    ]
    return {k: info.get(k) for k in keys}


def fetch_news(ticker: str, company: str, limit: int = 8) -> list[dict]:
    """Latest headlines from Google News RSS (last 7 days)."""
    region = ("en-IN", "IN", "IN:en") if is_india(ticker) else ("en-US", "US", "US:en")
    symbol = ticker.split(".")[0]
    query = f'"{company}" OR {symbol} stock when:7d'
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(query)
           + f"&hl={region[0]}&gl={region[1]}&ceid={region[2]}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        root = ET.fromstring(urllib.request.urlopen(req, timeout=15).read())
    except Exception as e:  # news is optional; the video still works without it
        print(f"  ! news fetch failed: {e}")
        return []
    # Keep only headlines that name THIS company (avoids "Reliance Worldwide" for Reliance Industries)
    core = re.sub(r"\b(inc|corp|corporation|ltd|limited|plc|co|company|holdings)\b\.?,?", "", company,
                  flags=re.I).strip(" ,.").lower()
    def relevant(title):
        t = title.lower()
        return core in t or re.search(rf"\b{re.escape(symbol)}\b", title) is not None
    items = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        source = (it.findtext("source") or "").strip()
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3]
        try:
            published = parsedate_to_datetime(it.findtext("pubDate"))
        except Exception:
            published = datetime.now(timezone.utc)
        if published < cutoff or not relevant(title):
            continue
        items.append({"title": title, "source": source, "date": published.strftime("%Y-%m-%d")})
        if len(items) >= limit:
            break
    return items
