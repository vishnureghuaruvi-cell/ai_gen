"""Build the facts JSON, have Claude write the narration, and verify every number."""
import json
import re
from datetime import date

SECTIONS = ["Snapshot", "Fundamentals", "Technicals", "News", "Outlook", "Risks"]
DISCLAIMER = ("This video is for education only and is not financial advice. "
              "Do your own research or talk to a licensed advisor before investing.")


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def _big(x):
    if not x:
        return None
    for div, word in [(1e12, "trillion"), (1e9, "billion"), (1e6, "million")]:
        if abs(x) >= div:
            return f"{x / div:.2f} {word}"
    return f"{x:,.0f}"


def _pct(x):
    return None if x is None else round(x * 100, 1)


def build_facts(ticker, fund, tech, news, signal) -> dict:
    """Every number the script may use, already rounded the way it should be spoken."""
    return {
        "ticker": ticker,
        "company": fund.get("longName") or fund.get("shortName") or ticker,
        "date": date.today().isoformat(),
        "currency": fund.get("currency") or "USD",
        "sector": fund.get("sector"),
        "industry": fund.get("industry"),
        "price": {
            "last_close": _r(tech["price"]),
            "change_1d_pct": _r(tech["change_1d_pct"], 1),
            "change_1m_pct": _r(tech["change_1m_pct"], 1),
            "change_6m_pct": _r(tech["change_6m_pct"], 1),
            "change_1y_pct": _r(tech["change_1y_pct"], 1),
            "week52_high": _r(fund.get("fiftyTwoWeekHigh")),
            "week52_low": _r(fund.get("fiftyTwoWeekLow")),
        },
        "fundamentals": {
            "market_cap": _big(fund.get("marketCap")),
            "trailing_pe": _r(fund.get("trailingPE"), 1),
            "forward_pe": _r(fund.get("forwardPE"), 1),
            "price_to_book": _r(fund.get("priceToBook"), 1),
            "revenue_growth_pct": _pct(fund.get("revenueGrowth")),
            "earnings_growth_pct": _pct(fund.get("earningsGrowth")),
            "profit_margin_pct": _pct(fund.get("profitMargins")),
            "operating_margin_pct": _pct(fund.get("operatingMargins")),
            "return_on_equity_pct": _pct(fund.get("returnOnEquity")),
            "debt_to_equity": _r(fund.get("debtToEquity"), 1),
            "analyst_target_mean": _r(fund.get("targetMeanPrice")),
            "analyst_target_high": _r(fund.get("targetHighPrice")),
            "analyst_target_low": _r(fund.get("targetLowPrice")),
            "analyst_count": fund.get("numberOfAnalystOpinions"),
            "analyst_consensus": fund.get("recommendationKey"),
        },
        "technicals": {
            "sma50": _r(tech["sma50"]),
            "sma200": _r(tech["sma200"]),
            "rsi14": _r(tech["rsi14"], 1),
            "macd_above_signal": bool(tech["macd"] > tech["macd_signal"]),
            "support_60d": _r(tech["support_60d"]),
            "resistance_60d": _r(tech["resistance_60d"]),
            "volume_20d_vs_60d_pct": _r(tech["volume_20d_vs_60d_pct"], 1),
        },
        "news": news,
        "signal": {
            "verdict": signal["verdict"],
            "total_score": signal["total"],
            "category_scores": {k: v["score"] for k, v in signal["categories"].items()},
            "reasons": [r for v in signal["categories"].values() for r in v["reasons"]],
        },
    }


# ---------- number check ----------
NUM_RE = re.compile(r"(?<![A-Za-z])-?\d[\d,]*(?:\.\d+)?")
ALWAYS_OK = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 20, 26, 30, 50, 52, 60, 70, 200}


def _numbers(text: str) -> list[float]:
    out = []
    for m in NUM_RE.findall(text):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def check_numbers(sections: dict, facts: dict) -> list[str]:
    """Return numbers in the script that do not exist in the data (rounding allowed)."""
    allowed = set(ALWAYS_OK) | {date.today().year}
    for v in _numbers(json.dumps(facts)):
        allowed.add(v)
        allowed.add(abs(v))
    bad = []
    for name, text in sections.items():
        for x in _numbers(text):
            ok = any(x == a or abs(x - a) < 1e-9 or any(abs(round(a, k) - x) < 1e-9 for k in (0, 1, 2))
                     for a in allowed)
            if not ok:
                bad.append(f"{name}: {x:g}")
    return bad


# ---------- writers ----------
SYSTEM = f"""You write narration for a short YouTube stock-analysis video.

Rules:
- Use ONLY the facts in the JSON. Never invent numbers, events or price targets.
- Write numbers as digits exactly as they appear in the JSON (you may round them to fewer decimals).
  Say percentages as "12.5 percent". Say the currency once, e.g. "dollars" or "rupees".
- The verdict is already decided in signal.verdict. Explain it; never change it.
- Say "indicators look bullish/bearish/neutral", never "buy", "sell" or "guaranteed".
- Outlook: explain the verdict and "what could change this view" (use support/resistance levels).
- Risks: 2-3 concrete risks from the data.
- Plain spoken English, short sentences, no markdown, no emojis, no lists.
- Total length about 170-220 words (60-90 seconds spoken) across these sections: {", ".join(SECTIONS)}.
- Do not add a disclaimer; one is added automatically."""

SCHEMA = {
    "type": "object",
    "properties": {
        **{s.lower(): {"type": "string"} for s in SECTIONS},
    },
    "required": [s.lower() for s in SECTIONS],
    "additionalProperties": False,
}


def write_with_claude(facts: dict, feedback: str = "") -> dict:
    import anthropic

    client = anthropic.Anthropic()
    prompt = "Facts JSON:\n" + json.dumps(facts, indent=1)
    if feedback:
        prompt += "\n\n" + feedback
    resp = client.beta.messages.create(
        model="claude-opus-5-5",
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise SystemExit("Claude declined to write this script. Try --no-ai.")
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text)


def write_template(facts: dict) -> dict:
    """No-AI fallback: fill fixed sentences from the facts (free, always works)."""
    f, p, fu, t, s = facts, facts["price"], facts["fundamentals"], facts["technicals"], facts["signal"]
    cur = "rupees" if f["currency"] == "INR" else f["currency"].lower() if f["currency"] != "USD" else "dollars"
    co = f["company"]

    def opt(val, txt):
        return txt if val is not None else ""

    snap = (f"{co} closed at {p['last_close']} {cur}. "
            + opt(p["change_1m_pct"], f"That is {p['change_1m_pct']} percent over the past month ")
            + opt(p["change_1y_pct"], f"and {p['change_1y_pct']} percent over the past year. "))
    fund = (opt(fu["market_cap"], f"The market value is about {fu['market_cap']}. ")
            + opt(fu["trailing_pe"], f"It trades at {fu['trailing_pe']} times earnings. ")
            + opt(fu["revenue_growth_pct"], f"Revenue grew {fu['revenue_growth_pct']} percent, ")
            + opt(fu["profit_margin_pct"], f"with a profit margin of {fu['profit_margin_pct']} percent. ")
            + opt(fu["analyst_target_mean"], f"The average analyst target is {fu['analyst_target_mean']} {cur}."))
    tech = (f"The 14-day RSI is {t['rsi14']}. "
            + opt(t["sma50"], f"The 50-day average is {t['sma50']} ")
            + opt(t["sma200"], f"and the 200-day average is {t['sma200']}. ")
            + f"MACD is {'above' if t['macd_above_signal'] else 'below'} its signal line. "
            + f"Support sits near {t['support_60d']} and resistance near {t['resistance_60d']}.")
    news = ("In the news: " + " ".join(n["title"].rstrip(".!? ") + "." for n in f["news"][:3])) if f["news"] \
        else "There were no major headlines this week."
    outlook = (f"Overall the indicators look {s['verdict'].lower()}. "
               + ". ".join(s["reasons"][:3]) + ". "
               + f"A close below {t['support_60d']} or above {t['resistance_60d']} could change this view.")
    neg = [r for k, v in s["category_scores"].items() if v < 0 for r in [k]]
    risks = ("Key risks: " + ", ".join(neg).lower() + " scores are weak. " if neg else "Key risks: ") \
        + "Markets can move on surprise news, and past trends do not guarantee future moves."
    return {
        "snapshot": snap, "fundamentals": fund, "technicals": tech,
        "news": news, "outlook": outlook, "risks": risks,
    }


def make_script(facts: dict, use_ai: bool, force: bool = False) -> dict:
    if not use_ai:
        script = write_template(facts)
    else:
        script = write_with_claude(facts)
        bad = check_numbers({s: script[s.lower()] for s in SECTIONS}, facts)
        if bad:
            print(f"  ! numbers not in data: {bad} -> asking Claude to fix")
            script = write_with_claude(facts, "Your previous draft used numbers that are not in the "
                                              f"facts: {bad}. Use only numbers from the JSON.")
    bad = check_numbers({s: script[s.lower()] for s in SECTIONS}, facts)
    script["number_check"] = bad or "passed"
    if bad and not force:
        raise SystemExit(f"Number check failed: {bad}. Fix the data or rerun with --force.")
    return script
