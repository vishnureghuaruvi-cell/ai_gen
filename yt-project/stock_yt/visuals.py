"""Slides, charts, verdict card and caption overlays (1920x1080 PNGs)."""
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mplfinance as mpf
from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
BG, PANEL, FG, MUTED = "#0f1420", "#1a2233", "#f2f4f8", "#9aa4b8"
GREEN, RED, AMBER, ACCENT = "#22c55e", "#ef4444", "#f59e0b", "#3b82f6"
VERDICT_COLOR = {"Bullish": GREEN, "Bearish": RED, "Neutral": AMBER}
CAPTION_TOP = 880  # keep the bottom strip free for captions

_REG = font_manager.findfont("DejaVu Sans")
_BOLD = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight="bold"))


def font(size, bold=False):
    return ImageFont.truetype(_BOLD if bold else _REG, size)


def _canvas(section, facts):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 110], fill=PANEL)
    d.rectangle([0, 0, 12, 110], fill=ACCENT)
    d.text((50, 28), section.upper(), font=font(48, True), fill=FG)
    right = f"{facts['ticker']}  ·  {facts['date']}"
    d.text((W - 50 - d.textlength(right, font=font(36)), 36), right, font=font(36), fill=MUTED)
    d.text((50, H - 40), "Not financial advice · AI-assisted analysis", font=font(22), fill=MUTED)
    return img, d


def _tile(d, x, y, w, h, label, value, color=FG):
    d.rounded_rectangle([x, y, x + w, y + h], radius=18, fill=PANEL)
    d.text((x + 28, y + 22), label, font=font(30), fill=MUTED)
    d.text((x + 28, y + 70), str(value), font=font(56, True), fill=color)


def _fmt(v, suffix=""):
    return "n/a" if v is None else f"{v}{suffix}"


def _signed(v):
    if v is None:
        return "n/a", MUTED
    return f"{v:+.1f}%", GREEN if v >= 0 else RED


def slide_snapshot(facts, path):
    img, d = _canvas("Snapshot", facts)
    p = facts["price"]
    d.text((80, 160), facts["company"], font=font(64, True), fill=FG)
    sub = " · ".join(x for x in [facts.get("sector"), facts.get("industry")] if x)
    d.text((80, 245), sub, font=font(34), fill=MUTED)
    d.text((80, 320), f"{p['last_close']:,.2f}", font=font(150, True), fill=FG)
    d.text((80, 500), facts["currency"], font=font(40), fill=MUTED)
    for i, (lbl, key) in enumerate([("1 Day", "change_1d_pct"), ("1 Month", "change_1m_pct"),
                                    ("6 Months", "change_6m_pct"), ("1 Year", "change_1y_pct")]):
        txt, col = _signed(p[key])
        _tile(d, 80 + i * 445, 600, 415, 170, lbl, txt, col)
    rng = f"52-week range  {_fmt(p['week52_low'])} – {_fmt(p['week52_high'])}"
    d.text((80, 800), rng, font=font(34), fill=MUTED)
    img.save(path)


def slide_fundamentals(facts, path):
    img, d = _canvas("Fundamentals", facts)
    f = facts["fundamentals"]
    tiles = [
        ("Market cap", _fmt(f["market_cap"])), ("P/E (trailing)", _fmt(f["trailing_pe"])),
        ("P/E (forward)", _fmt(f["forward_pe"])), ("Price / Book", _fmt(f["price_to_book"])),
        ("Revenue growth", _fmt(f["revenue_growth_pct"], "%")),
        ("Profit margin", _fmt(f["profit_margin_pct"], "%")),
        ("Debt / Equity", _fmt(f["debt_to_equity"])),
        ("Analyst target", _fmt(f["analyst_target_mean"])),
    ]
    for i, (lbl, val) in enumerate(tiles):
        _tile(d, 80 + (i % 4) * 445, 170 + (i // 4) * 220, 415, 190, lbl, val)
    cons = f.get("analyst_consensus")
    if cons:
        d.text((80, 640), f"Analyst consensus: {cons.replace('_', ' ').title()}"
               f"  ({_fmt(f['analyst_count'])} analysts)", font=font(40), fill=FG)
        d.text((80, 700), f"Target range: {_fmt(f['analyst_target_low'])} – {_fmt(f['analyst_target_high'])}",
               font=font(34), fill=MUTED)
    img.save(path)


def slide_technicals(facts, df, path, tmpdir):
    chart = Path(tmpdir) / "chart.png"
    data = df.tail(130)
    style = mpf.make_mpf_style(base_mpf_style="nightclouds", facecolor=BG, figcolor=BG,
                               edgecolor=MUTED, gridcolor="#263048", rc={"font.size": 14})
    t = facts["technicals"]
    lines = [mpf.make_addplot(data["SMA50"], color=ACCENT, width=2),
             mpf.make_addplot(data["SMA200"], color=AMBER, width=2),
             mpf.make_addplot(data["RSI"], panel=2, color="#a78bfa", ylabel="RSI", ylim=(0, 100))]
    hlines = dict(hlines=[t["support_60d"], t["resistance_60d"]], colors=[GREEN, RED],
                  linestyle="--", linewidths=1.2)
    mpf.plot(data, type="candle", style=style, volume=True, addplot=lines, hlines=hlines,
             figsize=(18.2, 7.4), panel_ratios=(5, 1.2, 1.5), tight_layout=True,
             savefig=dict(fname=chart, dpi=100, facecolor=BG))
    img, d = _canvas("Technicals", facts)
    img.paste(Image.open(chart).convert("RGB").resize((1820, 690)), (50, 185))
    legend = [("50-day avg", ACCENT), ("200-day avg", AMBER), ("Support", GREEN), ("Resistance", RED)]
    x = 70
    for lbl, col in legend:
        d.rectangle([x, 140, x + 26, 160], fill=col)
        d.text((x + 36, 133), lbl, font=font(26), fill=FG)
        x += 70 + d.textlength(lbl, font=font(26))
    d.text((W - 560, 133), f"RSI {t['rsi14']}  ·  MACD {'▲' if t['macd_above_signal'] else '▼'}",
           font=font(30, True), fill=FG)
    img.save(path)


def slide_news(facts, path):
    img, d = _canvas("Latest News", facts)
    news = facts["news"][:5]
    if not news:
        d.text((80, 400), "No major headlines in the last 7 days.", font=font(48), fill=MUTED)
    y = 160
    for n in news:
        lines = textwrap.wrap(n["title"], 62)[:2]
        d.rounded_rectangle([80, y, W - 80, y + 40 + 52 * len(lines) + 40], radius=16, fill=PANEL)
        for j, ln in enumerate(lines):
            d.text((110, y + 20 + j * 52), ln, font=font(40, True), fill=FG)
        d.text((110, y + 26 + 52 * len(lines)), f"{n['source']} · {n['date']}", font=font(26), fill=MUTED)
        y += 40 + 52 * len(lines) + 60
        if y > CAPTION_TOP - 120:
            break
    img.save(path)


def slide_outlook(facts, path, tmpdir):
    s = facts["signal"]["category_scores"]
    fig, ax = plt.subplots(figsize=(10, 6.6), dpi=100)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    names, vals = list(s.keys()), list(s.values())
    ax.barh(names, vals, color=[GREEN if v > 0 else RED if v < 0 else MUTED for v in vals], height=0.6)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_xlim(-2.5, 2.5)
    ax.invert_yaxis()
    ax.tick_params(colors=FG, labelsize=20)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title("Signal scorecard", color=FG, fontsize=26, loc="left", pad=16)
    bar = Path(tmpdir) / "scorecard.png"
    fig.savefig(bar, facecolor=BG, bbox_inches="tight")
    plt.close(fig)
    img, d = _canvas("Outlook", facts)
    img.paste(Image.open(bar).convert("RGB"), (60, 150))
    img.save(path)


def verdict_card(facts, path):
    """Transparent card that animates in over the Outlook slide."""
    v = facts["signal"]["verdict"]
    col = VERDICT_COLOR[v]
    img = Image.new("RGBA", (760, 520), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, 759, 519], radius=36, fill=PANEL, outline=col, width=8)
    d.text((60, 50), "INDICATORS LOOK", font=font(40), fill=MUTED)
    d.text((60, 120), v.upper(), font=font(140, True), fill=col)
    d.text((60, 310), f"Total score: {facts['signal']['total_score']:+d}", font=font(46, True), fill=FG)
    t = facts["technicals"]
    d.text((60, 390), f"Support {t['support_60d']} · Resistance {t['resistance_60d']}", font=font(30), fill=MUTED)
    img.save(path)


def slide_risks(facts, path):
    img, d = _canvas("Risks & What Could Change", facts)
    reasons = facts["signal"]["reasons"]
    y = 170
    for r in reasons[:9]:
        neg = any(w in r.lower() for w in ["below", "sellers", "expensive", "shrinking", "losing",
                                            "high", "negative", "overbought"])
        d.ellipse([90, y + 14, 112, y + 36], fill=RED if neg else GREEN)
        d.text((140, y), r, font=font(36), fill=FG)
        y += 74
    img.save(path)


def slide_disclaimer(facts, path, text):
    img, d = _canvas("Disclaimer", facts)
    d.text((80, 260), "NOT FINANCIAL ADVICE", font=font(96, True), fill=AMBER)
    for i, ln in enumerate(textwrap.wrap(text, 58)):
        d.text((80, 420 + i * 64), ln, font=font(44), fill=FG)
    d.text((80, 720), "Data: Yahoo Finance, Google News · may be delayed or inaccurate.",
           font=font(32), fill=MUTED)
    d.text((80, 770), "Voice and script are AI-generated and reviewed by a human.", font=font(32), fill=MUTED)
    img.save(path)


def thumbnail(facts, path):
    v = facts["signal"]["verdict"]
    img = Image.new("RGB", (1280, 720), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 24, 720], fill=VERDICT_COLOR[v])
    d.text((70, 70), facts["ticker"].split(".")[0], font=font(190, True), fill=FG)
    d.text((76, 300), facts["company"][:30], font=font(52), fill=MUTED)
    d.rounded_rectangle([70, 420, 760, 600], radius=30, fill=VERDICT_COLOR[v])
    d.text((110, 445), v.upper() + "?", font=font(120, True), fill=BG)
    d.text((820, 470), facts["date"], font=font(44), fill=MUTED)
    img.save(path)


def short_header(facts, path):
    """Top banner for vertical Shorts: ticker, company, verdict."""
    v = facts["signal"]["verdict"]
    img = Image.new("RGBA", (1080, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((70, 20), facts["ticker"].split(".")[0], font=font(130, True), fill=FG)
    d.text((76, 175), facts["company"][:32], font=font(44), fill=MUTED)
    d.rounded_rectangle([70, 260, 70 + 120 + d.textlength(v.upper(), font=font(80, True)), 390],
                        radius=24, fill=VERDICT_COLOR[v])
    d.text((130, 275), v.upper(), font=font(80, True), fill=BG)
    img.save(path)


def caption(text, path, width=W):
    """Transparent PNG with a caption box, overlaid at the bottom of the frame."""
    f = font(46, True) if width >= W else font(50, True)
    lines = textwrap.wrap(text, 62 if width >= W else 32)[:3]
    h = 40 + 60 * len(lines)
    img = Image.new("RGBA", (width, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    widest = max(d.textlength(ln, font=f) for ln in lines)
    x0 = (width - widest) / 2 - 30
    d.rounded_rectangle([x0, 0, x0 + widest + 60, h], radius=18, fill=(0, 0, 0, 190))
    for i, ln in enumerate(lines):
        d.text(((width - d.textlength(ln, font=f)) / 2, 18 + i * 60), ln, font=f, fill="white")
    img.save(path)
    return h
