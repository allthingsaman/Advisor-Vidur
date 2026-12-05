"""The collectors: plain code that reads public sources into the database. No AI is involved.

run() is what the hourly timed job calls. Each part runs by itself, so one source being down
never stops the others, and every part leaves a line in the collect log.
"""
from __future__ import annotations

import datetime as dt
import time

from .. import channels as channels_mod, db
from .. import instagram
from ..keys import scrub
from . import analytics, calendars, comments, github, news, trends, youtube

PARTS = ("youtube", "news", "trends", "calendar", "analytics", "comments", "github", "instagram")


def run(settings, conn, pool, only: list[str] | None = None, now: int | None = None, pause: float = 1.0,
        home=None) -> list[dict]:
    """Collect from every source (or only the named ones). Returns one result per part:
    {"part", "ok", "note", "problems"}; "note" is a short line that is safe to show."""
    now = int(now if now is not None else time.time())
    day = dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()
    jobs = {
        "youtube": lambda: _youtube(settings, conn, pool, now, day),
        "news": lambda: news.collect(settings, conn, now, pause),
        "trends": lambda: trends.collect(settings, conn, now),
        "calendar": lambda: calendars.collect(settings, conn, now, pause),
        "analytics": lambda: analytics.collect(settings, conn, home, now),      # the owner's own private numbers
        "comments": lambda: comments.collect(settings, conn, pool, now),        # once a day per channel
        "github": lambda: github.collect(settings, conn, now),                  # once a day, his own repositories
        "instagram": lambda: instagram.collect(settings, conn, home, now),      # once a day, read-only
    }
    results = []
    for part in PARTS:
        if only and part not in only:
            continue
        started = time.time()
        try:
            got = jobs[part]()
            problems = [scrub(p) for p in got.pop("problems", [])]
            aside = got.pop("note", None)
            counts = "; ".join(x for x in (aside, ", ".join(f"{v} {k}" if k != "source" else f"from {v}"
                                                           for k, v in got.items())) if x)
            ok = not problems or any(isinstance(v, int) and v for v in got.values())
            note = counts + (f"; {len(problems)} problem(s): " + " | ".join(problems) if problems else "")
        except Exception as e:      # a collector must never take the whole run down
            conn.rollback()
            problems, ok = [scrub(f"{type(e).__name__}: {e}")], False
            note = "failed: " + problems[0]
        db.log_run(conn, part, now, time.time() - started, ok, note)
        conn.commit()
        results.append({"part": part, "ok": ok, "note": note, "problems": problems})
    if not only:
        db.prune(conn, now, settings.get("collect.keep_days"))
        conn.commit()
    return results


def _youtube(settings, conn, pool, now, day) -> dict:
    """The owner's channels and the pinned ones through the key; the channels Vidur found through the free feeds."""
    got = youtube.collect(settings, conn, pool, now, day, channels_mod.all_channels(settings, conn))
    channels_mod.tidy(settings, conn)
    return got
