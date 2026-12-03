"""Technical indicators and the rule-based Bullish / Neutral / Bearish signal.

The verdict is decided HERE, by fixed rules. The AI only explains it.
"""
import pandas as pd

POSITIVE = ["beat", "beats", "surge", "soar", "jump", "rally", "record", "upgrade", "raises",
            "growth", "strong", "profit", "gain", "buyback", "outperform", "approval", "wins",
            "expands", "bullish", "higher", "rises", "climbs", "partnership", "dividend"]
NEGATIVE = ["miss", "misses", "plunge", "slump", "drop", "falls", "fall", "downgrade", "cuts",
            "lawsuit", "probe", "investigation", "weak", "loss", "decline", "layoffs", "recall",
            "bearish", "lower", "sinks", "tumbles", "fine", "warning", "fraud", "selloff"]


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["SMA50"] = df["Close"].rolling(50).mean()
    df["SMA200"] = df["Close"].rolling(200).mean()
    df["RSI"] = rsi(df["Close"])
    ema12 = df["Close"].ewm(span=12, adjust=False).mean()
    ema26 = df["Close"].ewm(span=26, adjust=False).mean()
    df["MACD"] = ema12 - ema26
    df["MACDsig"] = df["MACD"].ewm(span=9, adjust=False).mean()
    return df


def technical_summary(df: pd.DataFrame) -> dict:
    last = df.iloc[-1]
    recent = df.tail(60)
    vol_ratio = df["Volume"].tail(20).mean() / df["Volume"].tail(60).mean()

    def pct_change(days):
        return (last.Close / df["Close"].iloc[-days - 1] - 1) * 100 if len(df) > days else None

    return {
        "price": last.Close,
        "change_1d_pct": pct_change(1),
        "change_1m_pct": pct_change(21),
        "change_6m_pct": pct_change(126),
        "change_1y_pct": pct_change(252),
        "sma50": last.SMA50,
        "sma200": last.SMA200,
        "rsi14": last.RSI,
        "macd": last.MACD,
        "macd_signal": last.MACDsig,
        "support_60d": recent["Low"].min(),
        "resistance_60d": recent["High"].max(),
        "volume_20d_vs_60d_pct": (vol_ratio - 1) * 100,
    }


def news_tone(headlines: list[dict]) -> int:
    score = 0
    for h in headlines:
        words = h["title"].lower().replace(",", " ").split()
        score += sum(w in POSITIVE for w in words) - sum(w in NEGATIVE for w in words)
    return score


def score(tech: dict, fund: dict, news: list[dict]) -> dict:
    """Score each factor from -2..+2, add them up, and give reasons."""
    cats = {}

    def add(cat, pts, reason):
        c = cats.setdefault(cat, {"score": 0, "reasons": []})
        c["score"] += pts
        c["reasons"].append(reason)

    p, s50, s200 = tech["price"], tech["sma50"], tech["sma200"]
    # Trend
    if pd.notna(s200):
        if p > s50 > s200:
            add("Trend", 2, "Price is above both the 50-day and 200-day averages (uptrend)")
        elif p < s50 < s200:
            add("Trend", -2, "Price is below both the 50-day and 200-day averages (downtrend)")
        elif p > s200:
            add("Trend", 1, "Price is above the 200-day average")
        else:
            add("Trend", -1, "Price is below the 200-day average")
    else:
        add("Trend", 0, "Not enough history for a 200-day average")

    # Momentum
    r = tech["rsi14"]
    if r > 70:
        add("Momentum", 0, "RSI is above 70: overbought, a pullback is possible")
    elif r < 30:
        add("Momentum", 0, "RSI is below 30: oversold, a bounce is possible")
    elif r >= 50:
        add("Momentum", 1, "RSI is above 50: buyers have the edge")
    else:
        add("Momentum", -1, "RSI is below 50: sellers have the edge")
    if tech["macd"] > tech["macd_signal"]:
        add("Momentum", 1, "MACD is above its signal line")
    else:
        add("Momentum", -1, "MACD is below its signal line")

    # Valuation
    pe = fund.get("forwardPE") or fund.get("trailingPE")
    if pe:
        if pe < 0:
            add("Valuation", -1, "Earnings are negative")
        elif pe < 15:
            add("Valuation", 1, "P/E below 15 looks inexpensive")
        elif pe > 40:
            add("Valuation", -1, "P/E above 40 looks expensive")
        else:
            add("Valuation", 0, "P/E is in a normal range")
    tgt = fund.get("targetMeanPrice")
    if tgt:
        upside = (tgt / p - 1) * 100
        if upside > 15:
            add("Valuation", 1, "Analyst average target is more than 15% above the price")
        elif upside < -5:
            add("Valuation", -1, "Analyst average target is below the price")

    # Growth
    rg = fund.get("revenueGrowth")
    if rg is not None:
        if rg > 0.10:
            add("Growth", 1, "Revenue growing faster than 10%")
        elif rg < 0:
            add("Growth", -1, "Revenue is shrinking")
        else:
            add("Growth", 0, "Revenue growth is modest")
    pm = fund.get("profitMargins")
    if pm is not None:
        if pm > 0.15:
            add("Growth", 1, "Profit margin above 15%")
        elif pm < 0:
            add("Growth", -1, "Company is losing money")

    # Financial health
    de = fund.get("debtToEquity")
    if de is not None:
        if de > 200:
            add("Health", -1, "Debt is high compared with equity")
        elif de < 50:
            add("Health", 1, "Debt is low compared with equity")
        else:
            add("Health", 0, "Debt level is moderate")

    # News
    tone = news_tone(news)
    if tone >= 2:
        add("News", 1, "Recent headlines lean positive")
    elif tone <= -2:
        add("News", -1, "Recent headlines lean negative")
    else:
        add("News", 0, "Recent headlines are mixed or neutral")

    total = sum(c["score"] for c in cats.values())
    verdict = "Bullish" if total >= 3 else "Bearish" if total <= -3 else "Neutral"
    return {"verdict": verdict, "total": total, "categories": cats}
