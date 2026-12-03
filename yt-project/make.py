"""Make a stock analysis video from just a ticker.

    python make.py AAPL                 # US stock, 16:9 video
    python make.py RELIANCE.NS --short  # India (NSE), 9:16 YouTube Short
    python make.py TSLA --upload        # also upload to YouTube as PRIVATE
    python make.py MSFT --no-ai         # free template script, no Claude call
"""
import argparse
import json
import os
import tempfile
from datetime import date
from pathlib import Path

from stock_yt import analysis, data, media, script, seo, visuals as V


def main():
    ap = argparse.ArgumentParser(description="Stock analysis video maker")
    ap.add_argument("ticker", help="e.g. AAPL, MSFT, RELIANCE.NS, TCS.NS")
    ap.add_argument("--short", action="store_true", help="vertical 1080x1920 for YouTube Shorts")
    ap.add_argument("--upload", action="store_true", help="upload to YouTube as private")
    ap.add_argument("--schedule", help='with --upload: "auto" or "YYYY-MM-DD HH:MM" (market local time)')
    ap.add_argument("--no-ai", action="store_true", help="use the template script instead of Claude")
    ap.add_argument("--force", action="store_true", help="continue even if the number check fails")
    ap.add_argument("--voice", help="edge-tts voice (default depends on market)")
    a = ap.parse_args()

    ticker = a.ticker.upper()
    use_ai = not a.no_ai
    if use_ai and not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        print("! ANTHROPIC_API_KEY not set -> using the template script (--no-ai)")
        use_ai = False
    voice = a.voice or ("en-IN-PrabhatNeural" if data.is_india(ticker) else "en-US-AndrewNeural")

    out = Path("output") / f"{ticker}_{date.today().isoformat()}{'_short' if a.short else ''}"
    out.mkdir(parents=True, exist_ok=True)

    print(f"[1/7] Fetching data for {ticker}")
    df = analysis.add_indicators(data.fetch_prices(ticker))
    fund = data.fetch_fundamentals(ticker)
    company = fund.get("shortName") or fund.get("longName") or ticker
    news = data.fetch_news(ticker, company)

    print("[2/7] Technicals + rule-based signal")
    tech = analysis.technical_summary(df)
    signal = analysis.score(tech, fund, news)
    facts = script.build_facts(ticker, fund, tech, news, signal)
    (out / "data.json").write_text(json.dumps(facts, indent=2))
    print(f"      verdict: {signal['verdict']} (score {signal['total']:+d})")

    print(f"[3/7] Writing script ({'Claude' if use_ai else 'template'}) + number check")
    sc = script.make_script(facts, use_ai, a.force)
    (out / "script.json").write_text(json.dumps(sc, indent=2))
    print(f"      number check: {sc['number_check']}")

    print("[4/7] Drawing slides and charts")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        slides = {
            "Snapshot": lambda p: V.slide_snapshot(facts, p),
            "Fundamentals": lambda p: V.slide_fundamentals(facts, p),
            "Technicals": lambda p: V.slide_technicals(facts, df, p, tmp),
            "News": lambda p: V.slide_news(facts, p),
            "Outlook": lambda p: V.slide_outlook(facts, p, tmp),
            "Risks": lambda p: V.slide_risks(facts, p),
            "Disclaimer": lambda p: V.slide_disclaimer(facts, p, script.DISCLAIMER),
        }
        texts = {s: sc[s.lower()] for s in script.SECTIONS} | {"Disclaimer": script.DISCLAIMER}
        card = tmp / "verdict.png"
        V.verdict_card(facts, card)
        header = tmp / "header.png"
        V.short_header(facts, header)
        V.thumbnail(facts, out / "thumbnail.png")

        print("[5/7] Voice + video segments")
        segs, srt, chapters, t0 = [], [], [], 0.0
        for i, (name, draw) in enumerate(slides.items()):
            png, wav, mp4 = tmp / f"s{i}.png", tmp / f"s{i}.wav", tmp / f"s{i}.mp4"
            draw(png)
            dur_audio = media.speak(texts[name], voice, wav)
            dur, caps = media.build_segment(png, wav, dur_audio, texts[name], mp4, tmp, i,
                                            short=a.short, card=card if name == "Outlook" else None,
                                            header=header)
            for c, s, e in caps:
                srt.append(f"{len(srt) + 1}\n{media.srt_time(t0 + s)} --> {media.srt_time(t0 + e)}\n{c}\n")
            segs.append(mp4)
            chapters.append((name, t0))
            t0 += dur
            print(f"      {name}: {dur:.1f}s")

        print("[6/7] Joining video")
        video = out / "video.mp4"
        media.concat(segs, video)
    (out / "captions.srt").write_text("\n".join(srt))

    print("[7/7] SEO: title, description, tags, trending hashtags")
    meta = seo.build(facts, chapters, a.short, use_ai, data.is_india(ticker))
    seo.write_files(meta, out)
    print(f"      title: {meta['title']}")
    print(f"      hashtags: {' '.join(meta['hashtags'])}")
    print(f"\nDone: {video}  ({t0:.0f}s)\nReview: {out}/upload_kit.txt, description.txt, thumbnail.png")

    if a.upload:
        from stock_yt.upload import upload_folder
        print("\nUploading...")
        upload_folder(out, schedule=a.schedule)
    else:
        print(f"\nWhen it looks right: python upload.py {out}")


if __name__ == "__main__":
    main()
