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


# --- a song mixed into a Reel (music on every Reel, 9 Dec 2026) --------------------------------------------------------
# His words, 9 Dec 2026: "give you a YouTube link, then from a library you download the YouTube audio, then put that
# part which I want in that reel"; "start the music from this second to that". The part of the song he named plays over
# the whole Reel: a longer part loops the video to its length, a shorter one cuts the video to it. The clip's own sound
# stays under the song when it has one; the song fades out over the last second.
SONG_MOST = 90.0                  # seconds of song at most
UNDER = 0.6                       # the clip's own sound, under the song
FADE_OUT = 1.0                    # seconds of fade at the end


def seconds_of(exe: str, path: str, run=subprocess.run) -> float:
    """A file's length in seconds, from ffmpeg's own report (0 when it can't be read)."""
    import re
    try:
        r = run([exe, "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def song_part(video_s: float, song_s: float, start=None, end=None) -> tuple[float, float]:
    """(start, length) of the song's part: from `start` to `end` seconds (no end: as long as the video), never past the
    song's own end, SONG_MOST at most."""
    start = max(0.0, float(start or 0))
    length = (float(end) - start) if end is not None else float(video_s or 0)
    if song_s:
        length = min(length, float(song_s) - start)
    return round(start, 2), round(max(0.0, min(length, SONG_MOST)), 2)


def music_command(exe: str, video: str, song: str, out: str, start: float, length: float, loop: bool,
                  own_sound: bool) -> list[str]:
    """The ffmpeg command that puts the song's part on the Reel: `length` seconds long, the video looped when the part
    is longer than it."""
    stereo = "aformat=sample_rates=44100:channel_layouts=stereo"
    fade = f"afade=t=out:st={max(0.0, length - FADE_OUT):.2f}:d={FADE_OUT}"
    graph = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,"
             f"setsar=1,fps={FPS},format=yuv420p[v]"]
    if own_sound:
        graph += [f"[1:a]{stereo}[m]", f"[0:a]{stereo},volume={UNDER}[c]",
                  f"[m][c]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,{fade}[a]"]
    else:
        graph += [f"[1:a]{stereo},{fade}[a]"]
    return ([exe, "-y", "-hide_banner", "-loglevel", "error"] + (["-stream_loop", "-1"] if loop else [])
            + ["-i", str(video), "-ss", f"{start:.2f}", "-t", f"{length:.2f}", "-i", str(song),
               "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-t", f"{length:.2f}", "-shortest",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
               "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", "-threads", "2", str(out)])


def music_video(settings, video: str, song: str, out: str, start=None, end=None, sound: bool = False,
                run=subprocess.run) -> dict | None:
    """Put the part of `song` from `start` to `end` seconds (no end: as long as the video; SONG_MOST at most) on the
    Reel's video, into `out`: the song at full volume, the clip's own sound under it (when `sound`), a fade at the end,
    1080 x 1920, H.264 and AAC like the other Reels. Returns {"path", "seconds", "start", "end"}, or None (no ffmpeg,
    a missing file, a part under a second, ffmpeg failed)."""
    exe = ffmpeg(settings)
    if not exe or not Path(video).is_file() or not Path(song).is_file():
        return None
    video_s = seconds_of(exe, video, run)
    if not video_s:
        return None
    start, length = song_part(video_s, seconds_of(exe, song, run), start, end)
    if length < 1.0:
        return None
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    from .. import db
    db.release()                          # ffmpeg takes a while: no database write is held meanwhile
    args = music_command(exe, video, song, out, start, length, length > video_s + 0.05, sound)
    try:
        r = run(args, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        Path(out).unlink(missing_ok=True)
        return None
    if r.returncode != 0 or not Path(out).is_file() or Path(out).stat().st_size < 10_000:
        Path(out).unlink(missing_ok=True)
        return None
    return {"path": str(out), "seconds": length, "start": start, "end": round(start + length, 2)}


# --- a post or a meme as a Reel with a song (1.21.0) ------------------------------------------------------------------
# His word, 16 Dec 2026: "I want to use songs, Instagram songs on post as well … every second post have the song".
# Instagram's API puts a song only on a Reel (a picture post with audio_configuration is refused: "Invalid parameter",
# tried 16 Dec 2026), so a post with a song goes out as its card, whole in the middle of a 9:16 frame over a blurred copy
# of itself, for STILL_SECONDS, silent: Instagram puts the song on.
STILL_SECONDS = {"meme": 8.0, "news": 10.0}


def still_command(exe: str, image: str, out: str, secs: float) -> list[str]:
    """The ffmpeg command that makes a silent 9:16 video of one card (any size), whole, over a blurred copy of it."""
    return [exe, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{secs:.2f}",
            "-i", str(image), "-f", "lavfi", "-t", f"{secs:.2f}", "-i", "anullsrc=r=44100:cl=stereo",
            "-filter_complex",
            f"[0:v]split=2[b][f];[b]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=90:4,"
            f"eq=brightness=-0.3:saturation=0.8[g];[f]scale={W}:{H}:force_original_aspect_ratio=decrease[c];"
            f"[g][c]overlay=(W-w)/2:(H-h)/2,fps={FPS},format=yuv420p,setsar=1[v]",
            "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "21",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags",
            "+faststart", "-threads", "2", str(out)]


def still(settings, image: str, out: str, secs: float, run=subprocess.run) -> str | None:
    """Make the card's video. Returns its path, or None when it couldn't be made (then the post goes as a picture)."""
    exe = ffmpeg(settings)
    if not exe or not Path(str(image)).is_file():
        return None
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    from .. import db
    db.release()
    try:
        r = run(still_command(exe, image, out, secs), capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        Path(out).unlink(missing_ok=True)
        return None
    if r.returncode != 0 or not Path(out).is_file() or Path(out).stat().st_size < 10_000:
        Path(out).unlink(missing_ok=True)
        return None
    return out
