# പച്ചക്കാട്ടിലെ കൂട്ടുകാർ (Friends of Pachakkadu)

10-episode Malayalam cartoon for kids. Scripts: `STORIES.md`. Videos: `Episode_NN_*.mp4`.

```bash
cd source && python3 cartoon.py        # render all episodes (or: python3 cartoon.py 3)
```

## Make a new series (new stories, new characters)

```bash
python3 make_series.py              # asks: episodes, characters, weather, day/night, place, theme
python3 make_series.py --episodes 5 --characters 3 --weather rainy --time night --theme "helping others"
python3 make_series.py "4 episodes about saving water in summer, with a rabbit and a crow"
python3 make_series.py --episodes 3 --original-cast --theme "ഓണം"     # new stories, Appu & friends
python3 make_series.py --episodes 4 \
  --cast "an old Kerala grandfather and his 6 year old grandson" \
  --location "their tharavad and paddy fields in Kuttanad" \
  --context "Grandfather teaches the boy about farming and nature; monsoon season"
python3 make_series.py --episodes 5 --context-file my_story_idea.txt     # long description in a file
```

`--cast` describes the characters, `--location` sets where the stories happen, and `--context` (or
`--context-file`) takes anything else: era, family, customs, what to teach. When you describe the cast,
the series uses exactly those characters.

| Option | Values |
| --- | --- |
| `--episodes` | 1-20 (default 5) |
| `--characters` | 2-6 new characters (default 4) |
| `--weather` | sunny, cloudy, windy, rainy, stormy, mixed |
| `--time` | morning, day, evening, night, mixed |
| `--place` | forest, river, home, festival, beach, paddy, backwaters, temple, school, village, hills, indoor, mixed |
| `--theme` | any text, English or Malayalam |
| `--name` | series title (otherwise Claude picks one) |
| `--story-only` | write the stories, render later |

`mixed` (the default) lets each story choose. Claude writes the stories through the Claude Code
command line, so it uses your Claude login and needs no API key. Each run makes `series/<name>/`, which holds:

- `story.json`: characters and scripts. Edit it, then run `python3 make_series.py --render series/<name>`
  (add an episode number to render only that episode)
- `STORIES.md`: the scripts, for reading
- `Episode_NN_*.mp4`: the videos

Characters can be:
- **People:** child, adult or elder, with skin tone, hair, Kerala clothes (mundu, saree, pavada, school
  uniform...) and extras such as glasses, walking stick, mustache, bindi or jasmine. Each gets a voice that
  matches their age and gender.
- **Animals:** elephant, parrot (any bird, such as a black crow), turtle, squirrel or rabbit. Animals are drawn
  smaller when people are in the story.

Any location you describe is drawn as the closest of the 12 places and named in the narration.
Any stage direction the animator can't do is fixed or dropped, so for example only birds fly and only
turtles swim.
### Dialogue only

New series have no subtitles and no narrator during the story; only the characters talk. At the end, as
in the original episodes, the narrator reads "ഇന്നത്തെ ഗുണപാഠം" (today's lesson) on the closing card.
The title card appears silently.

```bash
python3 make_series.py ... --narrator --subtitles           # narrator in the story too, and subtitles
python3 make_series.py ... --no-moral                       # no lesson card: a character sums it up instead
python3 make_series.py --render series/<name> --subtitles   # when re-rendering
```

### Sound

New series get background sound that matches each scene: rain, soft distant thunder in time with the
lightning, wind, birds (busier in the morning), crickets and frogs at night, river water, sea waves,
chenda drums at festivals and temple bells. It dips while someone speaks.

Voices are the original Google voice, pitch-shifted per character. To try Microsoft's Malayalam voices
instead (`pip install edge-tts` first):

```bash
python3 make_series.py --render series/<name> --voices edge          # re-render with Microsoft voices
python3 make_series.py --render series/<name> --no-ambience          # no background sounds
python3 source/cartoon.py --voices edge --ambience                   # the original 10, with new sound
```

The original 10 episodes keep their old sound unless you pass these options.

`upload.py` still uploads only the original 10 episodes.

## YouTube upload

Same flow as `/root/yt-project`.

```bash
python3 upload.py auth --manual            # once: sign in (step 1), then: python3 upload.py auth --finish
python3 upload.py prepare                  # thumbnails, Malayalam captions, titles -> youtube/Episode_NN/
python3 upload.py 1                        # upload episode 1 as PRIVATE, check it in Studio
python3 upload.py publish 1                # make it public
python3 upload.py all --schedule auto      # upload everything left, one episode per day at 18:00 IST
python3 upload.py all --publish            # upload everything left and make each public right away
python3 upload.py publish all              # make every uploaded (private/scheduled) episode public
python3 upload.py list                     # state of every episode
```

`--publish` also works for one episode: `python3 upload.py 3 --publish`. It can't be combined with `--schedule`.
If the daily quota runs out partway, `all --publish` still publishes the episodes it uploaded; run it again
the next day for the rest.

Also: `status N`, `--dry-run` (shows the request, uploads nothing), `--schedule "2026-12-05 18:00"` (IST),
`--playlist NAME`, `--force` (upload again).

What an upload does:
- Uploads the video **private** (or scheduled), with a resumable upload that retries network errors
- Marks it **made for kids**. YouTube requires this for children's content. Comments are then turned off
  and ads are not personalized; this is YouTube's rule, not a setting of this tool.
- Marks it as containing AI-generated (synthetic) media, because the voices and animation are generated
- Sets the title, description and tags from `youtube/Episode_NN/seo.json`, Malayalam as language,
  category Film & Animation
- Sets the custom thumbnail, uploads Malayalam captions, and adds it to the playlist
  "പച്ചക്കാട്ടിലെ കൂട്ടുകാർ | Malayalam Cartoon for Kids" in episode order (created if missing)
- Saves `youtube/Episode_NN/upload.json`, so an episode can't be uploaded twice by mistake

You can edit `seo.json` or replace `thumbnail.png` in an episode's folder before uploading.
`prepare` doesn't overwrite your thumbnail or captions unless you pass `--force`.

### Setup

Sign-in uses the Google app from `/root/yt-project/client_secret.json` (same app, any channel). To use a
different app, put its `client_secret.json` in this folder. The sign-in token is saved here as `token.json`,
separate from the stock channel. When Google asks which account or channel to use, pick the kids channel.
If the kids channel is a Brand Account, choose it on the account picker.

Keep `client_secret.json` and `token.json` private; both are in `.gitignore`.

### Limits

- **Quota:** each upload (with thumbnail, captions and playlist) uses about 2,100 of the 10,000 daily API
  units, so about 4 episodes a day. `upload.py all` stops cleanly when the quota runs out; run it again the
  next day and it continues with the next episode.
- **Audit lock:** videos uploaded through an API project that Google hasn't audited are locked to private,
  and scheduled ones won't go public by themselves. Either submit the
  [YouTube API audit form](https://support.google.com/youtube/contact/yt_api_form), or switch them to Public
  in YouTube Studio yourself.
- **Thumbnails** need a phone-verified channel: <https://www.youtube.com/verify>.
- **Test-mode sign-ins** expire after 7 days. Run `python3 upload.py auth` again when asked.
