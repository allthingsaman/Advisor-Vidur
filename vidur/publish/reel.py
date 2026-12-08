"""A Reel made from a carousel's slides (1.11.0).

His yes, 7 Dec 2026: "a reel made from carousel slides, which music added by hand. Yeah, all three features is decent.
You can go ahead and build that." The research (private/reports/Viral Instagram content for news pages.md): Reels reach
the most people who don't follow a page, and a short Reel made from the day's best carousel is the cheapest way in;
Instagram's API can't add music to a post, so Vidur makes the video and sends it to his Telegram chat, and he posts it
by hand in the Instagram app with a trending song (Vidur never uploads videos himself: VISION.md section 6).

The video is 9:16 (1080 x 1920), each slide whole in the middle over a blurred copy of itself, with a slow push in and
a short fade between slides; a silent sound track, so the app treats it as a normal video. ffmpeg makes it: the
server's own, else the one that comes with imageio-ffmpeg in Vidur's own Python (installed 7 Dec 2026).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

FPS = 30
W, H = 1080, 1920                 # the Reel: 9:16
SLIDE_H = 1350                    # a slide (4:5) is 1080 x 1350, whole in the middle
FADE = 0.4                        # seconds of fade between two slides
ZOOM = 0.05                       # how far each slide pushes in over its time
COVER_S, FACTS_S, LAST_S = 3.5, 5.0, 3.5   # the cover, a slide with more to read, the last slide
TIMEOUT = 300


def ffmpeg(settings) -> str | None:
    """Where ffmpeg is: instagram.reels.ffmpeg, the system's, else imageio-ffmpeg's in Vidur's own Python."""
    named = str(settings.get("instagram.reels.ffmpeg") or "").strip()
    if named and Path(named).expanduser().is_file():
        return str(Path(named).expanduser())
    found = shutil.which("ffmpeg")
    if found:
        return found
    py = Path(str(settings.get("linkedin.card_python") or "~/.hermes/vidur/venv/bin/python")).expanduser()
    for f in sorted(py.parent.parent.glob("lib/python*/site-packages/imageio_ffmpeg/binaries/ffmpeg-*")):
        if f.is_file() and os.access(f, os.X_OK):
            return str(f)
    return None


def seconds(n: int) -> list[float]:
    """Each slide's time on screen: the cover short, the middle slides longer (facts to read), the last short."""
    if n <= 1:
        return [COVER_S]
    return [COVER_S] + [FACTS_S] * (n - 2) + [FACTS_S if n == 2 else LAST_S]


def length(n: int) -> float:
    return round(sum(seconds(n)) - FADE * max(0, n - 1), 2)


def command(exe: str, slides: list, out: str) -> list[str]:
    """The ffmpeg command that makes the Reel from the slides (JPEG paths), into `out` (.mp4)."""
    times = seconds(len(slides))
    args = [exe, "-y", "-hide_banner", "-loglevel", "error"]
    for path, t in zip(slides, times):
        args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{t:.2f}", "-i", str(path)]
    total = length(len(slides))
    args += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
    top = (H - SLIDE_H) // 2
    parts = []
    for k, t in enumerate(times):
        frames = max(1, round(t * FPS))
        parts += [f"[{k}:v]split=2[b{k}][f{k}]",
                  f"[b{k}]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:2,"
                  f"eq=brightness=-0.2[g{k}]",
                  f"[f{k}]scale={W * 2}:{SLIDE_H * 2},zoompan=z='1+{ZOOM}*in/{frames}':x='iw/2-(iw/zoom/2)':"
                  f"y='ih/2-(ih/zoom/2)':d=1:s={W}x{SLIDE_H}:fps={FPS}[z{k}]",
                  f"[g{k}][z{k}]overlay=0:{top},fps={FPS},format=yuv420p,setsar=1,settb=AVTB[v{k}]"]
    last, at = "v0", times[0]
    for k in range(1, len(times)):
        offset = at - FADE
        parts.append(f"[{last}][v{k}]xfade=transition=fade:duration={FADE}:offset={offset:.2f}[x{k}]")
        last, at = f"x{k}", offset + times[k]
    args += ["-filter_complex", ";".join(parts), "-map", f"[{last}]", "-map", f"{len(slides)}:a",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS),
             "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", "-threads", "2", str(out)]
    return args


def make(settings, slides: list, out: str, run=subprocess.run) -> str | None:
    """Make the Reel from a carousel's slides. Returns its path, or None when it couldn't be made (no ffmpeg, a
    missing slide, ffmpeg failed or took too long)."""
    slides = [str(x) for x in slides if x and Path(str(x)).is_file()]
    exe = ffmpeg(settings)
    if len(slides) < 2 or not exe:
        return None
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    from .. import db
    db.release()                          # ffmpeg takes a while: no database write is held meanwhile
    try:
        r = run(command(exe, slides, out), capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        Path(out).unlink(missing_ok=True)
        return None
    if r.returncode != 0 or not Path(out).is_file() or Path(out).stat().st_size < 10_000:
        Path(out).unlink(missing_ok=True)
        return None
    return out


# --- a GIF meme as a Reel (1.14.0) ------------------------------------------------------------------------------------
# His word, 8 Dec 2026: "GIF meme … treat as short"; "some meme doesn't need sound effect, they have inbuilt sound
# effects". The meme's frame (memecard.reel_frame: its words, its page's name) is drawn once; the GIF clip plays in its
# hole, looped a whole number of times to at least MEME_SECONDS, with its own sound when it has one (else silence).
MEME_SECONDS = 7.0
MEME_MOST = 15.0
SILENT_DB = -50.0                 # a clip whose loudest moment is quieter than this has no sound worth keeping


def probe(exe: str, path: str, run=subprocess.run) -> dict:
    """{"seconds", "audio" (a sound track that is not silent), "size": (w, h)} of a clip, read from ffmpeg's own
    report (no ffprobe needed)."""
    import re
    out = {"seconds": 0.0, "audio": False, "size": None}
    try:
        r = run([exe, "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return out
    text = r.stderr or ""
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    if m:
        out["seconds"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"Video: .*?(\d{2,5})x(\d{2,5})", text)
    if m:
        out["size"] = (int(m.group(1)), int(m.group(2)))
    if "Audio:" in text:
        try:
            v = run([exe, "-hide_banner", "-i", str(path), "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"],
                    capture_output=True, text=True, timeout=60)
            m = re.search(r"max_volume: (-?[\d.]+) dB", v.stderr or "")
            out["audio"] = bool(m) and float(m.group(1)) > SILENT_DB
        except (OSError, subprocess.TimeoutExpired):
            out["audio"] = False
    return out


def meme_command(exe: str, frame: str, clip: str, hole: list, info: dict, out: str) -> tuple[list[str], float]:
    """The ffmpeg command for a GIF meme Reel and its length in seconds."""
    import math
    one = max(0.5, float(info.get("seconds") or 2.0))
    loops = max(2, math.ceil(MEME_SECONDS / one))
    total = round(min(MEME_MOST, loops * one), 2)
    x, y, w, h = (int(v) for v in hole)
    args = [exe, "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-framerate", str(FPS), "-t", f"{total:.2f}", "-i", str(frame),
            "-stream_loop", str(loops - 1), "-i", str(clip)]
    if not info.get("audio"):
        args += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
    graph = (f"[1:v]scale={w}:{h}:flags=lanczos,setsar=1,fps={FPS}[g];"
             f"[0:v][g]overlay={x}:{y}:eof_action=repeat,format=yuv420p[v]")
    args += ["-filter_complex", graph, "-map", "[v]", "-map", "1:a:0" if info.get("audio") else "2:a",
             "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-r", str(FPS), "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-threads", "2", str(out)]
    return args, total


def meme_video(settings, frame: str, clip: str, hole: list, out: str, run=subprocess.run) -> dict | None:
    """Make the GIF meme's Reel. Returns {"path", "seconds", "sound"} or None (no ffmpeg, a missing file, a failure)."""
    exe = ffmpeg(settings)
    if not exe or not Path(frame).is_file() or not Path(clip).is_file():
        return None
    info = probe(exe, clip, run)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    from .. import db
    db.release()
    args, total = meme_command(exe, frame, clip, hole, info, out)
    try:
        r = run(args, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        Path(out).unlink(missing_ok=True)
        return None
    if r.returncode != 0 or not Path(out).is_file() or Path(out).stat().st_size < 10_000:
        Path(out).unlink(missing_ok=True)
        return None
    return {"path": out, "seconds": total, "sound": bool(info.get("audio"))}
