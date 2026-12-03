# -*- coding: utf-8 -*-
"""More natural audio: voice engines, scene ambience (rain, wind, birds, crickets, water ...), room echo.

Voices
  edge  Microsoft neural Malayalam voices (ml-IN-MidhunNeural male, ml-IN-SobhanaNeural female) through the
        free `edge-tts` package (pip install edge-tts). Pitch and speed are set inside the voice, so they
        stay natural. Needs internet, like gTTS.
  gtts  Google Translate voice (one female voice), pitch-shifted per character with rubberband.
  auto  edge if edge-tts is installed, otherwise gtts.
Ambience is synthesized here (no sound files needed), chosen from the scene's place, time and weather.
"""
import asyncio, hashlib, math, os, random, subprocess, time
import numpy as np

import cast

SR = 24000
EDGE_MALE, EDGE_FEMALE = "ml-IN-MidhunNeural", "ml-IN-SobhanaNeural"
_warned = []


def settings():
    """Audio settings of the active series: original series keeps its old sound unless asked."""
    a = dict(cast.CUR.get("audio") or {})
    legacy = cast.CUR.get("legacy")
    a.setdefault("voices", "gtts")        # the original voices; "edge" = Microsoft voices, only on request
    if a["voices"] == "auto":             # older series saved "auto": treat as the original voices
        a["voices"] = "gtts"
    a.setdefault("ambience", not legacy)
    return a


def edge_available():
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        return False


def engine():
    v = settings()["voices"]
    if v in ("auto", "edge"):
        if edge_available():
            return "edge"
        if not _warned:
            _warned.append(1)
            print("  (natural voices: run  pip install edge-tts  - using the Google voice for now)", flush=True)
    return "gtts"


# ---------------------------------------------------------------- voices
def edge_voice(spk):
    """(voice name, rate, pitch) for a speaker."""
    if spk == "N" or spk not in cast.CHARS:
        return EDGE_FEMALE, "-6%", "+0Hz"
    ch = cast.CHARS[spk]
    pitch, speed = cast.VOICES[spk]
    if ch["species"] == "human":
        lk = ch["look"]
        male = lk["gender"] == "male" and lk["age"] != "child"
        ref = 0.82 if male else 1.02
    else:
        male = pitch < 0.95
        ref = 0.85 if male else 1.05
    hz = max(-70, min(70, round((pitch / ref - 1) * (120 if male else 210))))
    rate = max(-35, min(35, round((speed - 1) * 100)))
    return (EDGE_MALE if male else EDGE_FEMALE), f"{rate:+d}%", f"{hz:+d}Hz"


def edge_mp3(text, voice, rate, pitch, cache):
    path = os.path.join(cache, "edge_" + hashlib.md5(f"{voice}|{rate}|{pitch}|{text}".encode()).hexdigest() + ".mp3")
    if os.path.exists(path):
        return path
    import edge_tts
    for attempt in range(6):
        try:
            asyncio.run(edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(path + ".tmp"))
            os.replace(path + ".tmp", path)
            return path
        except Exception as ex:
            print("  tts retry", attempt, ex, flush=True)
            time.sleep(3 + attempt * 4)
    raise RuntimeError("edge-tts failed: " + text)


CLEAN = ("silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
         "silenceremove=start_periods=1:start_threshold=-45dB,areverse,highpass=f=80,"
         "equalizer=f=3200:t=q:w=1.2:g=2,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120,"
         "loudnorm=I=-18:TP=-2")


def make_voice(text, spk, cache, gtts_mp3):
    """Return path of a cleaned mono wav for this line (cached)."""
    if engine() == "edge":
        v, rate, pitch = edge_voice(spk)
        out = os.path.join(cache, "v2e_" + hashlib.md5(f"{v}|{rate}|{pitch}|{text}".encode()).hexdigest() + ".wav")
        if not os.path.exists(out):
            mp3 = edge_mp3(text, v, rate, pitch, cache)
            subprocess.run(["ffmpeg", "-y", "-i", mp3, "-af", CLEAN, "-ac", "1", "-ar", str(SR), out],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return out
    pitch, speed = cast.VOICES[spk]
    out = os.path.join(cache, "v2g_" + hashlib.md5(f"{pitch:.3f}/{speed:.3f}/{text}".encode()).hexdigest() + ".wav")
    if not os.path.exists(out):
        mp3 = gtts_mp3(text)
        af = f"aresample={SR},rubberband=pitch={pitch:.4f}:tempo={speed:.4f}:transients=smooth," + CLEAN
        subprocess.run(["ffmpeg", "-y", "-i", mp3, "-af", af, "-ac", "1", "-ar", str(SR), out],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out


# ---------------------------------------------------------------- dsp helpers
def band(x, lo=None, hi=None):
    """Smooth FFT band-pass."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    m = np.ones_like(f)
    if lo:
        m *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)
    if hi:
        m *= 1 / (1 + (f / hi) ** 4)
    return np.fft.irfft(X * m, len(x)).astype(np.float32)


def rms_to(x, level):
    r = np.sqrt(np.mean(x ** 2)) + 1e-9
    return (x * (level / r)).astype(np.float32)


def lfo(n, freqs, rnd, lo=0.3, hi=1.0):
    t = np.arange(n) / SR
    v = sum(np.sin(2 * np.pi * f * t + rnd.uniform(0, 6.3)) for f in freqs) / len(freqs)
    return (lo + (hi - lo) * (v + 1) / 2).astype(np.float32)


def add(dst, src, at):
    at = int(at)
    if at >= len(dst) or at + len(src) <= 0:
        return
    s0 = max(0, -at)
    e = min(len(src), len(dst) - at)
    dst[at + s0:at + e] += src[s0:e]


# ---------------------------------------------------------------- sound makers
def rain(n, rnd, heavy=False, muffled=False):
    x = band(np.random.default_rng(rnd.randrange(1 << 30)).standard_normal(n).astype(np.float32), 900, 9000)
    x *= lfo(n, [0.05, 0.11], rnd, 0.8, 1.0)
    drops = np.zeros(n, np.float32)
    g = np.random.default_rng(rnd.randrange(1 << 30))
    for at in g.integers(0, n, int(n / SR * (60 if heavy else 30))):
        L = int(SR * 0.012)
        drops[at:at + L] += (g.standard_normal(min(L, n - at)) * np.exp(-np.arange(min(L, n - at)) / (L / 4))).astype(np.float32)
    x = rms_to(x, 1.0) + rms_to(band(drops, 1500, 7000), 0.35)
    if muffled:
        x = band(x, 60, 900)
    return rms_to(x, 0.062 if heavy else 0.045)


def wind(n, rnd, strong=False):
    w = np.random.default_rng(rnd.randrange(1 << 30)).standard_normal(n).astype(np.float32)
    w = band(np.cumsum(w) * 0.02, 120, 1000)
    w *= lfo(n, [0.06, 0.13, 0.21], rnd, 0.25, 1.0)
    return rms_to(w, 0.045 if strong else 0.025)


def thunder(rnd):
    L = int(SR * 3.2)
    t = np.arange(L) / SR
    g = np.random.default_rng(rnd.randrange(1 << 30))
    rumble = band(np.cumsum(g.standard_normal(L)).astype(np.float32) * 0.02, 25, 220)
    env = (1 - np.exp(-t / 0.05)) * np.exp(-t / 0.9) * (1 + 0.5 * np.sin(2 * np.pi * 1.7 * t) ** 2)
    crack = band(g.standard_normal(L).astype(np.float32), 400, 3500) * np.exp(-t / 0.12)
    return rms_to(rumble * env, 0.07) + rms_to(crack, 0.012)   # distant and soft: this is for small children


def chirp_group(rnd):
    f0 = rnd.uniform(2600, 4800)
    out = []
    for _ in range(rnd.randint(2, 6)):
        d = rnd.uniform(0.05, 0.14)
        t = np.arange(int(SR * d)) / SR
        f = f0 * (1 + rnd.uniform(-0.25, 0.35) * t / d) + 180 * np.sin(2 * np.pi * 38 * t)
        ph = 2 * np.pi * np.cumsum(f) / SR
        out.append((np.sin(ph) * np.sin(np.pi * t / d) ** 2).astype(np.float32))
        out.append(np.zeros(int(SR * rnd.uniform(0.04, 0.12)), np.float32))
    return np.concatenate(out) * rnd.uniform(0.3, 1.0)


def birds(n, rnd, busy=1.0):
    out = np.zeros(n, np.float32)
    t = rnd.uniform(0.2, 1.5)
    while t < n / SR:
        add(out, chirp_group(rnd), t * SR)
        t += rnd.uniform(1.2, 4.5) / busy
    return out * 0.05


def crickets(n, rnd, muffled=False):
    t = np.arange(n) / SR
    out = np.zeros(n, np.float32)
    for k in range(2):
        f, rate = rnd.uniform(4000, 5200), rnd.uniform(24, 34)
        pulse = (np.sin(2 * np.pi * rate * t) > 0.3).astype(np.float32)
        gate = (np.sin(2 * np.pi * rnd.uniform(0.6, 1.1) * t + rnd.uniform(0, 6)) > -0.2).astype(np.float32)
        out += np.sin(2 * np.pi * f * t).astype(np.float32) * band(pulse * gate, None, 400)
    if muffled:
        out = band(out, None, 1500)
    return rms_to(out, 0.012)


def frogs(n, rnd):
    out = np.zeros(n, np.float32)
    g = np.random.default_rng(rnd.randrange(1 << 30))
    t = rnd.uniform(0.3, 1.5)
    while t < n / SR:
        L = int(SR * rnd.uniform(0.12, 0.2))
        tt = np.arange(L) / SR
        c = (np.sign(np.sin(2 * np.pi * rnd.uniform(70, 110) * tt)) + 0.3 * g.standard_normal(L)) * np.sin(np.pi * tt / tt[-1])
        c = band(c.astype(np.float32), 250, 1100)
        for k in range(rnd.randint(1, 3)):
            add(out, c, (t + k * 0.28) * SR)
        t += rnd.uniform(1.0, 3.5)
    return rms_to(out, 0.02) if out.any() else out


def water(n, rnd):
    x = band(np.random.default_rng(rnd.randrange(1 << 30)).standard_normal(n).astype(np.float32), 300, 2600)
    x *= lfo(n, [0.17, 0.31, 0.53], rnd, 0.6, 1.0)
    return rms_to(x, 0.022)


def waves(n, rnd):
    g = np.random.default_rng(rnd.randrange(1 << 30))
    x = band(g.standard_normal(n).astype(np.float32), 80, 2500)
    t = np.arange(n) / SR
    per = 7.5
    u = (t % per) / per
    env = np.where(u < 0.4, (u / 0.4) ** 2, np.exp(-(u - 0.4) * 5))
    hiss = band(g.standard_normal(n).astype(np.float32), 2000, 8000) * np.where((u > 0.38) & (u < 0.6), 1.0, 0.15)
    return rms_to(x * (0.25 + env), 0.06) + rms_to(hiss, 0.012)


def drum_hit(rnd, low=True):
    L = int(SR * 0.35)
    t = np.arange(L) / SR
    g = np.random.default_rng(rnd.randrange(1 << 30))
    f = 170 if low else 320
    tone = np.sin(2 * np.pi * f * t * (1 - 0.3 * t)) * np.exp(-t / 0.09)
    slap = band(g.standard_normal(L).astype(np.float32), 400, 4000) * np.exp(-t / 0.02)
    return (tone + 0.6 * slap).astype(np.float32)


def chenda(n, rnd):
    out = np.zeros(n, np.float32)
    beat = 60 / 150 / 2
    pattern = [1, 0, 1, 1, 0, 1, 1, 1, 1, 0, 1, 1, 0, 1, 0, 1]
    i = 0
    while i * beat < n / SR:
        if pattern[i % 16]:
            add(out, drum_hit(rnd, i % 4 == 0) * (1.0 if i % 4 == 0 else 0.6), i * beat * SR)
        i += 1
    return rms_to(band(out, 60, 3000), 0.03)


def murmur(n, rnd, level=0.015):
    x = band(np.random.default_rng(rnd.randrange(1 << 30)).standard_normal(n).astype(np.float32), 250, 1400)
    x *= lfo(n, [1.3, 2.1, 3.7, 0.4], rnd, 0.4, 1.0)
    return rms_to(x, level)


def bell(rnd, f0=620):
    L = int(SR * 3.5)
    t = np.arange(L) / SR
    x = sum(a * np.sin(2 * np.pi * f0 * m * t) * np.exp(-t / d)
            for m, a, d in ((1, 1, 1.6), (2.0, 0.5, 1.0), (2.76, 0.35, 0.7), (5.4, 0.2, 0.3)))
    return (x * 0.06).astype(np.float32)


def bells(n, rnd, every=(8, 14), f0=620):
    out = np.zeros(n, np.float32)
    t = rnd.uniform(1, 4)
    while t < n / SR:
        add(out, bell(rnd, f0 * rnd.uniform(0.97, 1.03)), t * SR)
        t += rnd.uniform(*every)
    return out


def cycle_bells(n, rnd):
    out = np.zeros(n, np.float32)
    t = rnd.uniform(4, 9)
    while t < n / SR:
        for k in range(2):
            add(out, bell(rnd, 2100)[:int(SR * 0.6)] * 0.5, (t + k * 0.18) * SR)
        t += rnd.uniform(12, 22)
    return out


def ambience(scene, dur, seed, flash_times=()):
    """Background sound for one continuous scene of `dur` seconds."""
    pl, tm, wx = cast.scene_parts(scene)
    n = int(dur * SR)
    rnd = random.Random(seed)
    out = np.zeros(n, np.float32)
    wet, indoor, night = wx in ("rainy", "stormy"), pl == "indoor", tm == "night"
    if wet:
        out += rain(n, rnd, wx == "stormy", indoor)
    if wx in ("windy", "stormy") or (pl == "hills" and not indoor):
        out += wind(n, rnd, wx in ("windy", "stormy")) * (0.3 if indoor else 1)
    if not indoor and not wet and not night and pl not in ("beach",):
        busy = {"morning": 1.6, "day": 1.0, "evening": 0.5}.get(tm, 1.0) * (0.5 if pl in ("village", "school", "festival") else 1)
        out += birds(n, rnd, busy)
    if night and not wet:
        out += crickets(n, rnd, indoor)
    if (night or wet) and pl in ("paddy", "river", "backwaters", "forest") or (wet and indoor):
        out += frogs(n, rnd) * (0.4 if indoor else 1)
    if pl in ("river", "backwaters"):
        out += water(n, rnd)
    if pl == "beach":
        out += waves(n, rnd)
    if pl == "festival":
        out += chenda(n, rnd) + murmur(n, rnd, 0.015)
    if pl == "temple":
        out += bells(n, rnd) + murmur(n, rnd, 0.006)
    if pl == "school" and not night:
        out += murmur(n, rnd, 0.012)
    if pl == "village" and not night:
        out += cycle_bells(n, rnd) + murmur(n, rnd, 0.005)
    if indoor and not wet and not night:
        out += band(np.random.default_rng(seed).standard_normal(n).astype(np.float32), 60, 400) * 0.004
    for ft in flash_times:
        add(out, thunder(rnd) * (0.5 if indoor else 1), (ft + rnd.uniform(0.25, 0.9)) * SR)
    return (np.tanh(out * 2.5) / 2.5).astype(np.float32)   # gentle limiter: background never gets loud


def ambience_track(segs, total, flashes):
    """Whole-episode ambience: one bed per run of the same scene, cross-faded, ducked under speech."""
    n = int(total * SR) + SR
    track = np.zeros(n, np.float32)
    runs, i = [], 0
    while i < len(segs):
        j = i
        while j + 1 < len(segs) and segs[j + 1]["scene"] == segs[i]["scene"]:
            j += 1
        runs.append((segs[i]["scene"], segs[i]["start"], segs[j]["start"] + segs[j]["dur"]))
        i = j + 1
    fade = int(0.5 * SR)
    for k, (scene, t0, t1) in enumerate(runs):
        ft = [t for t in np.arange(t0, t1, 0.02) if flashes(scene, t) and not flashes(scene, t - 0.02)]
        bed = ambience(scene, t1 - t0 + 1.0, hash((scene, k, round(t0, 1))) & 0xffffffff, [t - t0 for t in ft])
        env = np.ones(len(bed), np.float32)
        env[:fade] = np.linspace(0, 1, fade)
        env[-fade:] = np.linspace(1, 0, fade)
        add(track, bed * env, (t0 - 0.25) * SR)
    # duck a little while someone speaks
    g = np.ones(int(total * 100) + 2, np.float32)
    for s in segs:
        a, b = int(s["sp"] * 100), int((s["sp"] + len(s["audio"]) / SR) * 100)
        g[a:b] = 0.6
    g = np.convolve(g, np.ones(30) / 30, mode="same")
    track[:n] *= np.interp(np.arange(n) / SR * 100, np.arange(len(g)), g).astype(np.float32)
    return track


# ---------------------------------------------------------------- room
_ir = {}


def room(audio, scene):
    """Add a little room echo indoors and a touch of open-air reflection outside."""
    pl = cast.scene_parts(scene)[0]
    key = "in" if pl == "indoor" else "out"
    if key not in _ir:
        g = np.random.default_rng(7)
        L = int(SR * (0.35 if key == "in" else 0.18))
        t = np.arange(L) / SR
        ir = g.standard_normal(L).astype(np.float32) * np.exp(-t / (0.07 if key == "in" else 0.035))
        ir[: int(SR * 0.008)] = 0
        _ir[key] = band(ir, 200, 5000) * (0.10 if key == "in" else 0.04)
    ir = _ir[key]
    m = len(audio) + len(ir) - 1
    N = 1 << (m - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(audio, N) * np.fft.rfft(ir, N), N)[:len(audio)]
    return (audio + wet).astype(np.float32)
