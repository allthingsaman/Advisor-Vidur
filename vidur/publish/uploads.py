"""His new uploads on his Telegram channel (his word, 6 Dec 2026: "post something from my channel or some updates kind
of thing" instead of other channels' videos). After each hourly collect, a new video or Short on an own channel named in
publish.channel_from goes to publish.telegram_channel by itself, within about an hour of the upload: one short post
with its title and link, signed like every post Vidur writes. No approval: his word of 5 Dec 2026, "apart from LinkedIn,
I don't think anywhere needs my approval". Code makes and posts it; the AI has no part in it.

The first run only notes the uploads already there (nothing old is posted); after that, each upload goes out once.

Hype (1.7.0): a long video's post also asks his followers to Hype it on YouTube in its first week. Hype gives channels
with 500 to 500,000 subscribers extra reach, so the line comes only in that range. Shorts don't get it (Hype is for
long videos). The Studio reminders (Test & Compare, auto-dubbing) go to his private chat instead: publish/nudges.py.
"""
from __future__ import annotations

import re
import time

from .. import channels as channels_mod, db
from ..settings import signature
from . import drafts

META = "channel_uploads"          # {"ids": [the uploads already posted or noted]}
WINDOW = 24 * 3600                # only an upload of the last day is posted
KEEP = 300                        # ids remembered
MAX_A_RUN = 3
HYPE_SUBS = (500, 500_000)        # the channels Hype helps
HYPE = "Enjoyed it? Hype it on YouTube this week (the Hype button under the video): it helps the channel get found."


def _title(title: str) -> str:
    return re.sub(r"\s*#\w+", "", title or "").strip() or (title or "")


def text_of(name: str, video: dict, subs: int = 0) -> str:
    if video["kind"] == "short":
        return f"New Short on {name}: {_title(video['title'])[:120]}\nhttps://youtube.com/shorts/{video['id']}"
    hype = f"\n\n{HYPE}" if HYPE_SUBS[0] <= (subs or 0) < HYPE_SUBS[1] else ""
    return f"New video on {name}: {_title(video['title'])[:120]}\nhttps://youtu.be/{video['id']}{hype}"


def run(settings, conn, now: int | None = None, send=None) -> list[str]:
    """Post the new uploads. Returns a line for each one that could not be posted (the job prints it), else []."""
    now = int(now or time.time())
    slugs = [str(x) for x in settings.get("publish.channel_from") or []]
    if not slugs or not settings.get("publish.telegram_channel"):
        return []
    own = [c for c in settings.channels("own") if c["slug"] in slugs]
    known = channels_mod.ids(conn, own)
    first = db.get_meta(conn, META) is None
    seen = list((db.get_meta(conn, META) or {}).get("ids") or [])
    out, posted = [], 0
    for c in own:
        cid = known.get(c["ref"])
        if not cid:
            continue
        subs = (conn.execute("SELECT subscribers FROM channels WHERE id = ?", (cid,)).fetchone() or [0])[0] or 0
        rows = conn.execute("SELECT id, kind, title, published_at FROM videos WHERE channel_id = ? AND status IS NULL "
                            "AND kind IN ('short', 'long') AND published_at > ? ORDER BY published_at",
                            (cid, now - WINDOW)).fetchall()
        for r in rows:
            if r["id"] in seen:
                continue
            seen.append(r["id"])
            if first or posted >= MAX_A_RUN:
                continue
            did = drafts.add(conn, text_of(c.get("name") or c["slug"], dict(r), subs), made_by="new upload", now=now,
                             signature=signature(settings))
            drafts.mark_shown(conn, did, now)
            try:
                drafts.post(conn, settings, did, send=send, now=now)
                posted += 1
            except drafts.DraftError as e:
                out.append(f"Vidur · your new upload could not go to your Telegram channel: {e}")
    db.set_meta(conn, META, {"ids": seen[-KEEP:]})
    conn.commit()
    return out
