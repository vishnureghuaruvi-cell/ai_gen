"""Voice (edge-tts), image b-roll with slow zoom/pan, and the final composite with the presenter."""
import asyncio
import re
import shutil
import subprocess
import time
import wave
from pathlib import Path

import edge_tts

from . import visuals as V

FPS = 30
GAP = 0.5  # seconds of silence between segments
RATE = "-10%"  # edge-tts speaking speed (slower = easier to follow)


def ffmpeg_bin() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + r.stderr[-3000:])


def duration(path) -> float:
    r = subprocess.run([ffmpeg_bin(), "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


# ---------- voice ----------
def speak(text: str, voice: str, wav_path: Path) -> float:
    """Text -> 44.1 kHz stereo WAV. Returns duration in seconds."""
    mp3 = wav_path.with_suffix(".mp3")
    voices = [voice, voice, "en-US-GuyNeural", "en-US-ChristopherNeural"]
    for attempt, v in enumerate(voices):  # the free voice service sometimes drops connections
        try:
            asyncio.run(edge_tts.Communicate(text.replace("*", ""), v, rate=RATE).save(str(mp3)))
            break
        except Exception as e:
            if attempt == len(voices) - 1:
                raise
            print(f"      ! voice service error ({type(e).__name__}), retrying...")
            time.sleep(3 * (attempt + 1))
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "44100", "-ac", "2", str(wav_path)])
    mp3.unlink(missing_ok=True)
    with wave.open(str(wav_path)) as w:
        return w.getnframes() / w.getframerate()


def join_wavs(wavs: list[Path], out: Path) -> list[float]:
    """One voice track with a short pause after each segment. Returns each segment's length incl. pause."""
    lengths = []
    with wave.open(str(wavs[0])) as w0:
        params = w0.getparams()
    gap = b"\x00" * int(GAP * params.framerate) * params.sampwidth * params.nchannels
    with wave.open(str(out), "wb") as o:
        o.setparams(params)
        for p in wavs:
            with wave.open(str(p)) as w:
                frames = w.readframes(w.getnframes())
                o.writeframes(frames + gap)
                lengths.append(w.getnframes() / w.getframerate() + GAP)
    return lengths


# ---------- captions (file only, never burned into the video) ----------
def chunk_text(text: str, max_chars: int = 70) -> list[str]:
    chunks = []
    for sent in re.split(r"(?<=[.!?])\s+", text.strip()):
        cur = ""
        for w in sent.split():
            if len(cur) + len(w) + 1 > max_chars and cur:
                chunks.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        if cur:
            chunks.append(cur)
    return chunks


def timed_chunks(text: str, start: float, dur: float):
    chunks = chunk_text(text)
    total = sum(len(c) for c in chunks) or 1
    t, out = start, []
    for c in chunks:
        d = dur * len(c) / total
        out.append((c, t, t + d))
        t += d
    return out


def srt_time(s: float) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


# ---------- b-roll ----------
_MOVES = [  # (zoom, x, y) for zoompan; `p` = progress 0..1
    ("1+0.10*p", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),          # slow zoom in
    ("1.10-0.10*p", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),       # slow zoom out
    ("1.12", "(iw-iw/zoom)*p", "ih/2-(ih/zoom/2)"),                # pan left -> right
    ("1.12", "(iw-iw/zoom)*(1-p)", "ih/2-(ih/zoom/2)"),            # pan right -> left
]


def image_clip(png: Path, dur: float, out: Path, move: int):
    frames = max(int(dur * FPS), 1)
    z, x, y = (e.replace("p", f"(on/{frames})") for e in _MOVES[move % len(_MOVES)])
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS),
         "-t", f"{dur:.3f}", "-i", str(png),
         "-vf", f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={V.W}x{V.H}:fps={FPS},format=yuv420p",
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-r", str(FPS),
         str(out)])


def broll(clips: list[Path], voice: Path, out: Path):
    """Join the image clips and lay the voice track under them."""
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-i", str(voice), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
         "-shortest", "-movflags", "+faststart", str(out)])
    lst.unlink()


# ---------- final ----------
def finish(broll_mp4: Path, out: Path, presenter: Path | None, tmp: Path, music: Path | None = None,
           overlays: list[dict] | None = None):
    """Presenter in a circle in the corner (bottom-right; bottom-centre-left for Shorts) + optional music."""
    total = duration(broll_mp4)
    ff = [ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(broll_mp4)]
    filt, vlabel, n = [], "0:v", 1
    if presenter:
        short = V.H > V.W
        size = 560 if short else 400
        b = 8
        x, y = ((70, V.H - size - 520) if short else (V.W - size - 50, V.H - size - 50))
        mask, ring = tmp / "mask.png", tmp / "ring.png"
        V.presenter_masks(size, mask, ring, b)
        ff += ["-i", str(presenter), "-loop", "1", "-i", str(mask), "-loop", "1", "-i", str(ring)]
        filt += [f"[1:v]crop='min(iw,ih)':'min(iw,ih)',scale={size}:{size},fps={FPS},format=rgba[pf]",
                 f"[2:v]format=gray,scale={size}:{size}[m]",
                 "[pf][m]alphamerge[pc]",
                 f"[0:v][3:v]overlay={x - b}:{y - b}:shortest=1[v1]",
                 f"[v1][pc]overlay={x}:{y}:eof_action=pass[v]"]
        vlabel, n = "[v]", 4
    for i, o in enumerate(overlays or []):   # animated text: fade + slide in, fade out
        a, b = o["start"], o["end"]
        fd = 0.15 if o["slide"] == "pop" else 0.35
        ff += ["-loop", "1", "-framerate", str(FPS), "-t", f"{b + 0.1:.3f}", "-i", str(o["png"])]
        k = f"((t-{a:.3f})/{fd * 1.4:.3f})"
        ease = f"pow(max(0,1-{k}),2)"
        x, y = str(o["x"]), str(o["y"])
        if o["slide"] == "left":
            x = f"{o['x']}-220*{ease}"
        elif o["slide"] == "up":
            y = f"{o['y']}+70*{ease}"
        else:
            y = f"{o['y']}+24*{ease}"
        src = vlabel if vlabel.startswith("[") else f"[{vlabel}]"
        filt += [f"[{n}:v]format=rgba,fade=in:st={a:.3f}:d={fd}:alpha=1,"
                 f"fade=out:st={max(a, b - fd):.3f}:d={fd}:alpha=1[o{i}]",
                 f"{src}[o{i}]overlay=x='{x}':y='{y}':enable='between(t,{a:.3f},{b:.3f})':eof_action=pass[t{i}]"]
        vlabel, n = f"[t{i}]", n + 1
    if music:
        ff += ["-stream_loop", "-1", "-i", str(music)]
        filt.append(f"[{n}:a]volume=0.10[mu];[0:a][mu]amix=inputs=2:duration=first:dropout_transition=0[a]")
        alabel = "[a]"
    else:
        alabel = "0:a"
    if filt:
        ff += ["-filter_complex", ";".join(filt)]
    ff += ["-map", vlabel, "-map", alabel, "-t", f"{total:.3f}"]
    ff += (["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p"]
           if presenter or overlays else ["-c:v", "copy"])
    ff += ["-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    run(ff)
