# Road to Doomsday

A countdown explainer series for **Avengers: Doomsday** (release date in `series.json`: 2026-12-18).
An **AI presenter** in the corner explains, while **real images of what they're talking about** play full
screen with slow zooms and pans. There is no text in the video. Captions go to `captions.srt` only.

```bash
source .venv/bin/activate
export ANTHROPIC_API_KEY=sk-ant-...   # research + scripts (--no-ai works without it)

python make.py list                       # what's set up, facts status, days left
python make.py research 02                # Claude + web search drafts episodes/02-mcu-recap/facts.md
#                                           -> review it, delete the "STATUS: UNREVIEWED" line
python make.py 02                         # 16:9 video: images + narration + animated titles/captions
python make.py 02 --short                 # vertical Shorts / Reels: one per script_short_N.md (~1 min each)
python make.py 02 --short --part 2        # just part 2
python make.py countdown                  # daily countdown Short
python make.py 02 --presenter             # add the talking AI presenter (Kaggle GPU, slow)
python make.py 02 --no-text               # no animated text
python make.py 02 --no-gpu                # never use Kaggle (scenes come from Replicate only)
python make.py resume output/<folder>     # re-run only the Kaggle part (missing scenes / presenter)
python make.py finish output/<folder>     # composite after you add presenter.mp4 by hand
```

Long scripts live in `episodes/<ep>/script.md`; Shorts in `script_short_1.md`, `script_short_2.md`, ... (together they cover the whole long video). The voice speed is `RATE` in `doomyt/media.py`.

Each output folder `output/<episode>_<date>[_short_pN]/` contains `video.mp4`, `thumbnail.png`, `captions.srt`,
`upload_kit.txt` and `description.txt` (chapters, sources, **image credits**). It also has `broll.mp4`
(images + voice), `voice.wav`, `presenter.mp4` and `script.json` (including `image_plan`, which shows which
image plays when).

## Pipeline

1. **Facts:** `episodes/<ep>/facts.md`, one sourced fact per line, plus `image:` lines saying what to show:
   ```
   ## Doom in the MCU
   - Marvel announced Robert Downey Jr. as Doctor Doom at SDCC in July 2024. (https://...)
   image: commons | Robert Downey Jr. Comic-Con
   image: ai | a masked ruler in iron armor on a throne lit by green fire, wide shot
   image: file | my_own_image.jpg          # from episodes/<ep>/images/
   ```
2. **Script:** Claude writes the narration **only from the facts** and picks 2-3 image searches for every
   part. **Number check:** a spoken number that isn't in the facts gets one retry, then the run stops.
3. **Voice:** edge-tts (free). **Images:** one every ~5 s (3.5 s in Shorts), never repeated within a video.
4. **Kaggle GPU:** paints the `ai` scenes (SDXL) and makes the presenter (below). It's composited as a circle, bottom-right (bottom-left for Shorts).

## Images

| Source | What | Setup |
|---|---|---|
| Your files | Official stills, trailer screenshots, comic panels: the strongest visuals | Put them in `episodes/<ep>/images/`. Claude sees the file names and uses them first (`image: file \| name.jpg`) |
| Wikimedia Commons | Freely licensed real photos (actors at Comic-Con, creators, events). Credits go in the description | Nothing needed |
| AI scenes (`ai`) | Original cinematic art for ideas with no real photo, painted by FLUX schnell on Replicate (~$0.003 each, seconds) if `REPLICATE_API_TOKEN` is in `.env`, otherwise SDXL on Kaggle (free, slow). Never real people or named Marvel characters/costumes | Nothing needed. Cached in `episodes/<ep>/images/ai/` |

TMDB is **not used**: its free API is non-commercial, and a monetized YouTube channel is commercial. (The code
only touches it if you set `TMDB_API_KEY` yourself.) Commons rate-limits heavy use; if it does, the run skips
Commons and fills those slots with other images.

## Presenter (Kaggle, free GPU)

Setup, once:
1. Phone-verify your Kaggle account (needed for GPU + Internet).
2. kaggle.com → Settings → API → **Create New Token**, then move the file into place:
   `mkdir -p ~/.kaggle && mv kaggle.json ~/.kaggle/ && chmod 600 ~/.kaggle/kaggle.json`

Then `python make.py 02` does it all. It uploads `voice.wav` to a private dataset, runs
`kaggle/presenter_kernel.py` on a T4 (SDXL scenes, then SadTalker lip-sync + GFPGAN), waits, downloads the
scenes and `presenter.mp4` and composites the final video. The job itself takes ~5 min + ~1 min per 2 scenes,
but Kaggle's free GPU queue can add an hour or more before it starts.
- SadTalker runs in its own Python 3.10 env (made with `uv` inside the job) because Kaggle's Python is too new
  for it. Painted scenes are kept even if the presenter step fails; `make.py resume` retries just what's missing.

- **Host face:** on the first run, SDXL generates a fictional presenter from `host_prompt` in `series.json`.
  It's saved to `assets/host.png` and reused for every episode. To change the host, replace that file with any
  front-facing portrait you have rights to (never a real person's photo without permission), or delete it to
  generate a new one.
- **Manual way:** paste `kaggle/presenter_kernel.py` into a Kaggle notebook (GPU + Internet on) and attach a
  dataset with `voice.wav`, `job.json` (copy it from the output folder) and `host.png`. Run it, download
  `presenter.mp4` into the output folder, then run `python make.py finish output/<folder>`.
- Kaggle gives about 30 GPU hours a week. A 5-minute episode uses roughly 0.5 hours.

## Staying safe on YouTube

- Official stills/screenshots you add are copyrighted. Use them **with commentary** (that's what this format is), keep each one on
  screen for a few seconds, and never upload footage. Disney uses Content ID heavily.
- The presenter is a **fictional** AI person. Never make it look like a real actor. Tick "Altered or synthetic
  content" in YouTube Studio.
- No leaks. Episode 10 (spoilers) stays locked until release day.
- Starter facts in `episodes/01-who-is-doom/` and `episodes/countdown/` were written from general knowledge.
  **Check them before you publish.**

## YouTube upload (long videos)

```bash
python upload.py auth --manual          # once: sign in (step 1), then: python upload.py auth --finish
python upload.py list                   # every long video and its upload state
python upload.py 01 --dry-run           # show exactly what would be sent
python upload.py 01                     # upload as PRIVATE, check it in Studio
python upload.py publish 01             # make it public
python upload.py all --schedule auto    # upload everything left, one video per day at 18:00 IST
python upload.py all --publish          # upload everything left and make each public right away
python upload.py publish all            # make every uploaded (private/scheduled) video public
python upload.py status 01              # privacy, processing, views
```

Also: `--schedule "2026-12-05 18:00"` (IST), `--playlist NAME`, `--force` (upload again).
Shorts and Reels are not uploaded by this tool; post them from the phone (YouTube and Instagram apps).

What an upload does:
- Takes the newest `output/<ep>_<date>/` folder (not `_short`) and its `seo.json` (title, description with
  chapters, sources and image credits, tags). Edit `seo.json` or replace `thumbnail.png` there before uploading.
- Uploads **private** (or scheduled) with a resumable upload; marks it *not made for kids* and *contains
  synthetic media* (AI voice and illustrations); category Entertainment, English.
- Sets the custom thumbnail, uploads English captions, and adds it to the playlist
  "Road to Doomsday | Avengers: Doomsday Explained" (created if missing), in series order.
- Saves `episodes/<ep>/upload.json`, so a video can't be uploaded twice by mistake, even after a rebuild.
- Prints the pinned comment to post: the API can't pin comments, so post and pin it in Studio.

Sign-in uses the Google app from `/root/yt-project/client_secret.json`. Put a `client_secret.json` here to use
a different one. The token is saved as `token.json`. Pick the Road to Doomsday channel when Google asks.

Limits:
- **Quota:** each upload uses about 2,100 of the 10,000 daily API units, so about 4 videos a day.
  `upload.py all` stops cleanly when the quota runs out; run it again the next day.
- **Audit lock:** videos uploaded through an API project that Google hasn't audited are locked to private.
  If that happens, `publish` fails with 'forbidden'; switch them to Public in YouTube Studio instead.
- **Test-mode sign-ins** expire after 7 days. Run `python upload.py auth` again when asked.

## Instagram upload (Reels)

```bash
python instagram.py check               # connected? (prints the one-time setup steps if not)
python instagram.py test 01-p1          # send a video to Instagram without publishing (safe test)
python instagram.py list                # every Reel in posting order: 01-p1, 01-p2, ... fact_01
python instagram.py next --dry-run      # the next Reel and its exact caption
python instagram.py next                # post the next pending Reel
python instagram.py next --count 3      # post the next 3
python instagram.py post 01             # every unposted part of episode 01
python instagram.py post 01-p2          # one part (also fact_01, or an output folder name)
python instagram.py prepare             # rewrite every instagram.txt caption, post nothing
```

One-time setup: switch the Instagram account to Professional (Creator), create an app at
developers.facebook.com with the use case "Manage messaging & content on Instagram", then under
"API setup with Instagram login" add the account and generate a token. Put it in `.env` as
`INSTAGRAM_ACCESS_TOKEN=...`. The token lasts 60 days; the uploader refreshes it weekly into
`instagram_token.json` (private, in `.gitignore`). If it ever expires, generate a new one and paste it into `.env`.

Each caption: title with part number, the summary, "Part 1 is on our profile / Part 2 is next" links,
the comment question, release date, a follow line, 5 hashtags (Instagram's limit: 3 series tags + 2 per
episode, set as `ig_tags` in `series.json`), the fan-made / AI disclosure, and short photo credits.
The cover is the frame at 2.5 s, the same as `cover.jpg`. Posted Reels are saved in
`episodes/<ep>/instagram.json`, so nothing is posted twice.

Token types: an Instagram-login token (`IGAA...`) uploads the video directly. A system-user token
(`EAA...`, from Business settings) also needs `INSTAGRAM_USER_ID=<Instagram account ID>` in `.env`; with it,
the uploader opens a temporary Cloudflare quick tunnel (`.bin/cloudflared`) that serves only that one video
at a random link, Instagram downloads it, and the tunnel closes. `python instagram.py test 01-p1` runs all of
that without publishing.

Instagram's API can't schedule posts, so run `python instagram.py next` once a day (or twice, for a part
and the next part). Instagram allows 50 API posts per 24 hours. The API also can't set the "AI info" label:
the caption discloses it, and you can add the label in the app (Edit).
