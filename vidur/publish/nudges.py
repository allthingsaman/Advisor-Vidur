"""Studio nudges after his uploads (Vidur 1.7.0): YouTube's own free tools, at the moment they help. In his private
chat only; the Hype ask is the one nudge that goes in the public channel post (uploads.py).

- Test & Compare: for a new long video (on any of his own channels), a reminder to test up to 3 titles or thumbnails
  in Studio. YouTube picks the winner by share of watch time; it runs in Studio on a computer and not for Shorts.
  14 days later, a reminder to read the winner and note what won.
- Auto-dubbing: for a new long video on an anime or gaming channel, a reminder to check that automatic dubbing is on, so
  English viewers can hear it in English (Hindi is one of the languages it handles).

Run after the hourly collect (6 AM to 9 PM): the lines it returns are printed, and Hermes sends them to his chat. The
first run only notes the uploads already there. Each video gets each nudge once. Code only, no AI.
"""
from __future__ import annotations

import re
import time

from .. import channels as channels_mod, db

META = "upload_nudges"            # {"seen": [video ids], "remind": [[video id, due at, title, channel name]]}
WINDOW = 24 * 3600                # only an upload of the last day
WINNER_DAYS = 14
DUB_NICHES = ("anime", "gaming")
KEEP = 300


def _title(title: str) -> str:
    return re.sub(r"\s*#\w+", "", title or "").strip()[:100] or (title or "")[:100]


def run(settings, conn, now: int | None = None) -> list[str]:
    """The nudges due now, one message each."""
    now = int(now or time.time())
    state = db.get_meta(conn, META)
    first = state is None
    seen, remind = list((state or {}).get("seen") or []), list((state or {}).get("remind") or [])
    own = settings.channels("own")
    known = channels_mod.ids(conn, own)
    out = []
    for c in own:
        cid = known.get(c["ref"])
        if not cid:
            continue
        rows = conn.execute("SELECT id, title FROM videos WHERE channel_id = ? AND status IS NULL AND kind = 'long' "
                            "AND published_at > ? ORDER BY published_at", (cid, now - WINDOW)).fetchall()
        for r in rows:
            if r["id"] in seen:
                continue
            seen.append(r["id"])
            if first:
                continue
            name, title = c.get("name") or c["slug"], _title(r["title"])
            lines = [f"Vidur · Your new video is up: {title} ({name})", "",
                     "• Test & Compare: in YouTube Studio on a computer, open the video's details and choose Test & "
                     "compare. Add up to 3 titles or thumbnails; YouTube picks the winner by watch time (it needs "
                     f"views to decide). I'll remind you in {WINNER_DAYS} days to check the winner."]
            if any(n in (c.get("niche") or "").lower() for n in DUB_NICHES):
                lines.append("• Auto-dubbing: check in Studio that automatic dubbing is on for it, so English viewers "
                             "can hear it in English (Hindi is one of the languages it handles).")
            out.append("\n".join(lines))
            remind.append([r["id"], now + WINNER_DAYS * 86400, title, name])
    for vid, due, title, name in [x for x in remind if x[1] <= now]:
        out.append(f"Vidur · Test & Compare: {WINNER_DAYS} days on \"{title}\" ({name}). Open it in Studio, see which "
                   "title or thumbnail won, and keep it. What won tells you what to try on the next one.\n"
                   f"https://studio.youtube.com/video/{vid}/edit")
    db.set_meta(conn, META, {"seen": seen[-KEEP:], "remind": [x for x in remind if x[1] > now]})
    conn.commit()
    return out
