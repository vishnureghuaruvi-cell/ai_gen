# Stock Analysis Video Maker

Type a ticker and get a narrated 1080p video with fundamentals, technicals, news and a Bullish / Neutral / Bearish signal.

```bash
python make.py AAPL                 # US stock, 16:9 video
python make.py RELIANCE.NS          # India (NSE). Use .BO for BSE
python make.py TSLA --short         # vertical 1080x1920 for YouTube Shorts
python make.py MSFT --upload        # also upload to YouTube as PRIVATE (see "YouTube upload")
python make.py NVDA --no-ai         # free template script, no Claude call
```

Output goes to `output/<TICKER>_<date>/`:

| File | Use |
|---|---|
| `video.mp4`, `thumbnail.png`, `captions.srt` | Upload these |
| `upload_kit.txt` | **Copy-paste sheet:** title, 2 alternative titles for A/B testing, tags, hashtags, a comment to pin, best time to publish |
| `description.txt` | Ready-to-paste description: search hook, key numbers, chapters, news, keywords, disclaimer, hashtags |
| `seo.json`, `script.json`, `data.json` | Raw data for review (the number check result is in `script.json`) |

## SEO and trending hashtags (`stock_yt/seo.py`)

- **Trending searches:** at run time, YouTube's search autocomplete is read for "<ticker> stock", "<company> stock"
  and "<ticker> stock prediction". India uses "share" and Indian results. These are the exact phrases people are typing
  now, so they go into the title, the first line of the description and the tags.
- **Trending hashtags (optional):** `export YOUTUBE_API_KEY=...` (Google Cloud → API key, YouTube Data API v3).
  The script looks at the 25 most-viewed videos on the stock from the last 7 days and uses the hashtags that repeat.
  Each run uses about 101 of the API's 10,000 free daily quota units.
- **Title:** under 70 characters and starts with the top search phrase. It includes one real number and the verdict
  as a hook, for example `AAPL Stock Analysis Today: Bullish Signals at $354? (Nov 30)`. Claude writes it when an API
  key is set, and the number check also applies to the title.
- **Description:** the first 2 lines are written for search results. Chapters with real timestamps appear as
  YouTube key moments. Hashtags are limited to 8, because YouTube ignores all of them if there are more than 15.
  The first 3 hashtags show above the title. `#Shorts` is added in `--short` mode.
- **Tags:** filled up to YouTube's 500-character limit, most important first.
- `--upload` also uploads `captions.srt` (YouTube indexes captions for search) and sets the language to English.

## Setup (once)

```bash
sudo apt install python3-venv          # if needed
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...    # optional; without it the template script is used
```

FFmpeg is bundled via `imageio-ffmpeg`. A system `ffmpeg` is used instead if one is installed.

## How it works

| Step | File | What it does |
|---|---|---|
| Data | `stock_yt/data.py` | yfinance prices + fundamentals; Google News RSS headlines (last 7 days) |
| Technicals + signal | `stock_yt/analysis.py` | RSI, MACD, 50/200-day averages, 60-day support/resistance, volume trend. Fixed rules score Trend, Momentum, Valuation, Growth, Health and News. A total of +3 or more is Bullish, -3 or less is Bearish, anything else is Neutral |
| Script | `stock_yt/script.py` | Claude (`claude-opus-5-5`) explains the facts JSON in 6 sections. It cannot change the verdict. **Number check:** every number in the script must exist in the data (rounding allowed). If one doesn't, Claude gets one retry; if it still fails, the run stops |
| Visuals | `stock_yt/visuals.py` | Slides, candlestick chart, scorecard, animated verdict card, captions, thumbnail |
| Voice + video | `stock_yt/media.py` | edge-tts voice (free). FFmpeg adds a slow zoom, burned-in captions and the verdict card slide-in, then joins the sections |
| Upload | `stock_yt/upload.py` | YouTube Data API, **private** only, flagged as AI-generated (synthetic) media |

Cost: about $0.02–0.10 per video for the Claude call. Everything else is free.

## YouTube upload

### Daily workflow

```bash
python make.py AAPL                                  # 1. make the video
#                                                      2. watch output/AAPL_<date>/video.mp4, read upload_kit.txt
python upload.py output/AAPL_2026-11-30              # 3. upload as PRIVATE, then check it in Studio
python upload.py publish output/AAPL_2026-11-30      # 4. make public + post the comment, then pin it in Studio
```

Or upload with a schedule, so the video goes public by itself at the next pre-market slot (08:45 New York or
08:30 IST, weekdays):

```bash
python upload.py output/AAPL_2026-11-30 --schedule auto
python upload.py output/AAPL_2026-11-30 --schedule "2026-12-01 08:45"   # market's local time
python make.py AAPL --upload --schedule auto                            # make + upload in one go
```

Other commands: `python upload.py list` (every video and its state), `python upload.py status <folder>`
(privacy, processing, views), and `--dry-run` (shows exactly what would be sent, uploads nothing).

What an upload does:
- Uploads the video **private**, using a resumable upload that retries network errors
- Sets the title, description and tags from `seo.json`, the English language and category, and marks the
  video as containing AI-generated (synthetic) media because of the AI voice
- Sets the custom thumbnail, uploads `captions.srt` as English subtitles, and adds the video to a playlist
  ("Daily Stock Analysis", or "Stock Analysis Shorts" for `--short`; created if missing; change it with `--playlist`)
- Saves `upload.json` in the folder, so the same video can't be uploaded twice by mistake (`--force` overrides)

`publish` sets the video to public and posts the pinned comment from `upload_kit.txt`. The API can't pin
comments, so pin it in Studio with one click; the command prints the link.

### Setup (once, about 10 minutes)

1. Go to <https://console.cloud.google.com/>, create a project, then go to **APIs & Services → Library**
   and enable **YouTube Data API v3**.
2. Go to **OAuth consent screen**: choose External, fill in the app name and your email,
   and under **Test users** add the Google account that owns your channel.
3. Go to **Credentials → Create credentials → OAuth client ID → Desktop app**. Download the JSON and save it
   in this folder as `client_secret.json`.
4. Sign in: `python upload.py auth`
   - On a server with no browser (like this VS Code remote), use `python upload.py auth --manual`.
     It prints a link. Open it on any computer and approve. The browser then shows a localhost page that won't
     load; copy that whole URL and paste it back into the terminal. This saves `token.json`.
5. YouTube: verify your channel by phone at <https://www.youtube.com/verify>. This is required for custom
   thumbnails and for videos longer than 15 minutes.

Keep `client_secret.json` and `token.json` private. Both are in `.gitignore`.

### Limits to know

- **Audit lock:** videos uploaded through an API project that Google hasn't audited are **locked to private**.
  To publish through the API, submit the free
  [YouTube API audit form](https://support.google.com/youtube/contact/yt_api_form). Until it's approved,
  upload with this tool and switch the video to Public in YouTube Studio yourself.
- **Daily quota:** the API has a daily quota (10,000 units by default), and each upload with captions,
  thumbnail and playlist uses a large part of it. If you hit the limit, the tool says so; it resets at
  midnight Pacific time.
- **Test-user tokens:** while the consent screen is in "Testing" mode, Google expires sign-ins after 7 days.
  Run `python upload.py auth` again when asked, or set the consent screen to "In production". It will then show an
  "unverified app" warning when you sign in, which is fine for your own account.

## Important

- This is analysis, not advice. "Not financial advice" appears in the audio, on screen and in the description.
- India: SEBI regulates investment advice and research. Other countries have similar rules. Check yours before publishing.
- yfinance is unofficial and can break or return delayed or wrong data. Check the data terms before commercial use.
- Check every video yourself before you publish it.
