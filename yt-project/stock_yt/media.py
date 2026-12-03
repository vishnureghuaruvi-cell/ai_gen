"""Voice (edge-tts), captions and FFmpeg assembly."""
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


# ---------- voice ----------
def speak(text: str, voice: str, wav_path: Path) -> float:
    """Text -> WAV. Returns duration in seconds."""
    mp3 = wav_path.with_suffix(".mp3")
    voices = [voice, voice, "en-US-GuyNeural", "en-US-JennyNeural"]
    for attempt, v in enumerate(voices):  # the free service sometimes drops connections
        try:
            asyncio.run(edge_tts.Communicate(text, v, rate="+6%").save(str(mp3)))
            break
        except Exception as e:
            if attempt == len(voices) - 1:
                raise
            print(f"      ! voice service error ({type(e).__name__}), retrying...")
            time.sleep(3 * (attempt + 1))
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "44100", "-ac", "2", str(wav_path)])
    with wave.open(str(wav_path)) as w:
        return w.getnframes() / w.getframerate()


# ---------- captions ----------
def chunk_text(text: str, max_chars: int) -> list[str]:
    chunks = []
    for sent in re.split(r"(?<=[.!?])\s+", text.strip()):
        words, cur = sent.split(), ""
        for w in words:
            if len(cur) + len(w) + 1 > max_chars and cur:
                chunks.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        if cur:
            chunks.append(cur)
    return chunks


def timed_chunks(text: str, duration: float, max_chars: int):
    """Spread caption chunks over the audio by character length."""
    chunks = chunk_text(text, max_chars)
    total = sum(len(c) for c in chunks) or 1
    t, out = 0.0, []
    for c in chunks:
        d = duration * len(c) / total
        out.append((c, t, t + d))
        t += d
    return out


def srt_time(s: float) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


# ---------- assembly ----------
def build_segment(slide, wav, audio_dur, text, out, tmp, idx, short=False, card=None, header=None):
    """One section = slide with slow zoom + captions + voice (+ optional animated card)."""
    dur = audio_dur + 0.5
    frames = int(dur * FPS)
    cap_w = 1080 if short else V.W
    max_chars = 80 if short else 120
    ff = [ffmpeg_bin(), "-y", "-loglevel", "error",
          "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(slide),
          "-i", str(wav)]
    filt = [f"[0:v]scale=2880:1620,zoompan=z='1+0.05*on/{frames}':x='iw/2-(iw/zoom/2)':"
            f"y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps={FPS}[v0]"]
    cur, n = "v0", 2
    if card:
        ff += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(card)]
        filt.append(f"[{n}:v]format=rgba,fade=in:st=0.8:d=0.6:alpha=1[card]")
        filt.append(f"[{cur}][card]overlay=x='max(1080,W-(W-1080)*(t-0.8)/0.6)':y=230:"
                    f"enable='gte(t,0.8)'[vc]")
        cur, n = "vc", n + 1
    if short:
        filt.append(f"[{cur}]scale=1080:-2,pad=1080:1920:0:(oh-ih)/2:color={V.BG}[vs]")
        cur = "vs"
        if header:
            ff += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(header)]
            filt.append(f"[{cur}][{n}:v]overlay=x=0:y=150[vh]")
            cur, n = "vh", n + 1
    caps = timed_chunks(text, audio_dur, max_chars)
    for j, (c, a, b) in enumerate(caps):
        png = Path(tmp) / f"cap_{idx}_{j}.png"
        h = V.caption(c, png, width=cap_w)
        y = 1480 if short else 1080 - h - 70
        ff += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(png)]
        filt.append(f"[{cur}][{n}:v]overlay=x=0:y={y}:enable='between(t,{a:.2f},{b:.2f})'[c{j}]")
        cur, n = f"c{j}", n + 1
    ff += ["-filter_complex", ";".join(filt), "-map", f"[{cur}]", "-map", "1:a",
           "-af", "apad", "-t", f"{dur:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", str(out)]
    run(ff)
    return dur, caps


def concat(segments, out):
    lst = Path(out).with_suffix(".txt")
    lst.write_text("".join(f"file '{Path(s).resolve()}'\n" for s in segments))
    run([ffmpeg_bin(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c", "copy", "-movflags", "+faststart", str(out)])
    lst.unlink()
