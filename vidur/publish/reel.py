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
