"""ClipKaro's transcripts of his own videos, packed for the server (Vidur 1.8.0), so the comment replies know what each
video says (his word, 6 Dec 2026: "make me a way that the new videos, my own video which I would make in future, and
use clip karo to make the clips of them, I would also can send their data as well to the server").

ClipKaro keeps one folder per video in its output folder, named "<title words>-<YouTube id>", with
transcript/transcript.txt (a few "# ..." lines on top: the title, the channel, the length, the language; then one
"[start-end] text" line per sentence) and clips.json (each clip's title, its YouTube title, its Instagram caption,
its hook and its place in the video).
Only the folders of his own channels' videos are packed (the "# channel:" line names one of them), one small JSON file
per video, written only when it changed, so the server takes in only what is new. scripts/transcripts.sh sends them.
Files only: Vidur never runs ClipKaro's code, and ClipKaro never knows Vidur is there.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

FOLDER = re.compile(r"^.+-([A-Za-z0-9_-]{11})$")
MAX = 60_000


def pack(project: Path) -> dict | None:
    """One ClipKaro project folder as {"video_id", "title", "channel", "duration", "language", "transcript", "clips"},
    or None when it isn't a YouTube video with a transcript."""
    project = Path(project)
    m = FOLDER.match(project.name)
    path = project / "transcript" / "transcript.txt"
    if not m or not path.is_file():
        return None
    head, lines = {}, []
    for i, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines()):
        if line.startswith("#"):
            text = line.lstrip("#").strip()
            key, sep, value = text.partition(":")
            if i == 0:
                head["title"] = text
            elif sep and key.strip() in ("channel", "duration", "language"):
                head[key.strip()] = value.strip().split("  ")[0]
        elif line.strip():
            lines.append(line.rstrip())
    if not lines:
        return None
    clips = []
    try:
        raw = json.loads((project / "clips.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = []
    for c in (raw.get("clips") if isinstance(raw, dict) else raw) or []:
        if not isinstance(c, dict):
            continue
        post = c.get("post") if isinstance(c.get("post"), dict) else {}
        yt = post.get("youtube") if isinstance(post.get("youtube"), dict) else {}
        ig = post.get("instagram") if isinstance(post.get("instagram"), dict) else {}
        # The Instagram caption (1.19.0): a reel on his Instagram is matched to its clip by it, so a reply knows
        # the clip's own words.
        clips.append({"title": str(c.get("title") or ""), "youtube_title": str(yt.get("title") or ""),
                      "instagram_caption": str(ig.get("caption") or ""), "hook": str(c.get("hook") or ""),
                      "ranges": [r for r in c.get("ranges") or [] if isinstance(r, list) and len(r) == 2]})
    return {"video_id": m.group(1), "title": head.get("title", ""), "channel": head.get("channel", ""),
            "duration": head.get("duration", ""), "language": head.get("language", ""),
            "transcript": "\n".join(lines)[:MAX], "clips": clips}


def scan(output: Path, out: Path, channels: list[str] | None = None) -> tuple[list[str], int]:
    """Pack every project of his channels from ClipKaro's output folder into `out`. Returns (the video ids written
    because they are new or changed, how many there are in all)."""
    output, out = Path(output).expanduser(), Path(out)
    want = {c.strip().lower() for c in channels or [] if c.strip()}
    written, total = [], 0
    if not output.is_dir():
        return written, total
    out.mkdir(parents=True, exist_ok=True)
    for project in sorted(p for p in output.iterdir() if p.is_dir()):
        data = pack(project)
        if not data or (want and data["channel"].lower() not in want):
            continue
        total += 1
        target = out / f"{data['video_id']}.json"
        text = json.dumps(data, ensure_ascii=False, indent=1)
        try:
            if target.read_text(encoding="utf-8") == text:
                continue
        except OSError:
            pass
        target.write_text(text, encoding="utf-8")
        written.append(data["video_id"])
    return written, total
