"""Every channel Vidur reads: the owner's, the ones pinned in the settings, and the ones Vidur watches by himself.

The settings file is the owner's own list. The watch list in the database is what Vidur found
(`python -m vidur watch find`). This module joins the two, and keeps two small marks on videos
up to date: the title's language, and "ignored" for videos the owner wants left out of everything.
"""
from __future__ import annotations

import calendar

from . import lang
from .settings import slug


def all_channels(settings, conn) -> list[dict]:
    """Settings channels first, then the watched ones Vidur found. Found channels are read through the free feeds."""
    out = settings.channels()
    known = set()
    for c in out:
        row = conn.execute("SELECT id FROM channels WHERE id = ? OR handle = ?", (c["ref"], c["ref"])).fetchone()
        known.add(row["id"] if row else c["ref"])
    own = {c["slug"] for c in out if c["role"] == "own"}
    rows = conn.execute("SELECT channel_id, name, follows, niche FROM watchlist WHERE state = 'watching' "
                        "ORDER BY follows, subscribers DESC").fetchall()
    for r in rows:
        if r["channel_id"] in known or r["follows"] not in own:
            continue
        known.add(r["channel_id"])
        out.append({"slug": slug(r["name"] or r["channel_id"]), "name": r["name"] or r["channel_id"], "role": "watch",
                    "niche": r["niche"] or "", "follows": r["follows"], "ref": r["channel_id"],
                    "youtube_id": r["channel_id"], "handle": None, "news": [], "calendars": [], "note": "",
                    "lean": "shorts", "find": [], "ignore_before": None, "ignore_words": [],
                    "fit_confidence": "normal", "fit_why": "", "via": "feed", "pinned": False})
    return out


def ids(conn, channels: list[dict]) -> dict[str, str]:
    """Each channel's reference (an id or a handle) -> its id in the database, for the ones already read."""
    out = {}
    for c in channels:
        row = conn.execute("SELECT id FROM channels WHERE id = ? OR handle = ?", (c["ref"], c["ref"])).fetchone()
        if row:
            out[c["ref"]] = row["id"]
    return out


def group(settings, conn, own_slug: str) -> list[str]:
    """The ids of the channels watched for one of the owner's channels (not the owner's channel itself)."""
    chans = all_channels(settings, conn)
    found = ids(conn, chans)
    return [found[c["ref"]] for c in chans if c["follows"] == own_slug and c["ref"] in found]


def tidy(settings, conn) -> dict:
    """Mark each title's language, and mark the owner's videos that the settings say to ignore."""
    n_lang = 0
    for r in conn.execute("SELECT id, title FROM videos WHERE lang IS NULL").fetchall():
        conn.execute("UPDATE videos SET lang = ? WHERE id = ?", (lang.title_lang(r["title"]), r["id"]))
        n_lang += 1
    ignored = 0
    chans = settings.channels("own")
    found = ids(conn, chans)
    for c in chans:
        cid = found.get(c["ref"])
        if not cid:
            continue
        before = (calendar.timegm(c["ignore_before"].timetuple()) if c["ignore_before"] else None)
        for r in conn.execute("SELECT id, title, published_at, ignored FROM videos WHERE channel_id = ?",
                              (cid,)).fetchall():
            title = (r["title"] or "").lower()
            want = int(bool((before and r["published_at"] and r["published_at"] < before)
                            or any(w and w in title for w in c["ignore_words"])))
            if want != r["ignored"]:
                conn.execute("UPDATE videos SET ignored = ? WHERE id = ?", (want, r["id"]))
            ignored += want
    conn.commit()
    return {"languages_marked": n_lang, "ignored": ignored}
