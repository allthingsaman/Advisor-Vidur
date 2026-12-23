"""The scout (step 5): watches that bring back what is new, once a day at their time.

Four of its own, set in the settings (`scout:`):
  clips.py   Clip Scout: the most-viewed clippable videos of the last day, by category (podcasts, mysteries, and the
             Open Feed: anything taking off), for his clipping channel.
  news.py    Tech news: the stories that matter to him, the same story from many sites as one item.
  jobs.py    Jobs: only new ones since the last list, matched to his roles and skills.
  repo_watch.py  Repo watch (1.23.0): new GitHub repos that would really improve one of his projects; repos.py finds and
             judges them.
And any watch he asks for in one message ("roz 9 baje GTA 6 ki khabar bhejo"): watches.py keeps those, decides what
is due, and lays every list out.

All of it is plain code with free sources; the free AI only judges clips and writes the "why it matters" lines, and a
list still comes when it can't. Nothing a watch sends comes twice (the table scout_seen).
"""
from __future__ import annotations

import html
import re

DAY = 86400
KEEP_DAYS = 30                  # what was sent is remembered this long


def seen(conn, watch: str, keys: list[str]) -> set[str]:
    if not keys:
        return set()
    marks = ",".join("?" * len(keys))
    return {r[0] for r in conn.execute(f"SELECT key FROM scout_seen WHERE watch = ? AND key IN ({marks})",
                                       (watch, *keys))}


def seen_all(conn, watch: str) -> set[str]:
    return {r[0] for r in conn.execute("SELECT key FROM scout_seen WHERE watch = ?", (watch,))}


def mark(conn, watch: str, keys: list[str], now: int) -> None:
    conn.executemany("INSERT OR IGNORE INTO scout_seen (watch, key, first_seen) VALUES (?, ?, ?)",
                     [(watch, k, now) for k in keys])
    conn.execute("DELETE FROM scout_seen WHERE first_seen < ?", (now - KEEP_DAYS * DAY,))
    conn.commit()


def ago(seconds: float) -> str:
    h = seconds / 3600
    return f"{max(1, round(seconds / 60))} min ago" if h < 1.5 else f"{round(h)} hours ago" if h < 48 \
        else f"{round(h / 24)} days ago"


def length(seconds: int | None) -> str:
    if not seconds:
        return "?"
    h, m = divmod(round(seconds / 60), 60)
    return f"{h} h {m} min" if h else f"{m} min"


def plain_text(text: str) -> str:
    """HTML (job descriptions, feed summaries) as plain words."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def words(text: str) -> set[str]:
    return {w.rstrip(".") for w in re.findall(r"[a-z0-9][a-z0-9+#.]*", (text or "").lower())}
