"""The owner's goals: a few weekly targets ("Riya Cooks: 2 long videos a week", "linkedin: 3 posts a week") that Vidur
counts himself, and any other goal kept as words.

A goal week runs Sunday to Saturday, the same week the Saturday plan lays out, so the Sunday review checks the week
the plan was for. Goals live in the database (meta "goals"), so they can be set from Telegram. Until he sets any,
every channel of his has the plan's own targets: 7 Shorts and 2 long videos a week. Plain code, no AI.
"""
from __future__ import annotations

import datetime as dt
import re
import time

from . import cards, db
from . import channels as channels_mod

DAY = 86400
# The word in a goal -> what is counted. "video" alone means a long video (a Short is always called a Short).
KIND_WORDS = (("short", "short"), ("reel", "short"), ("live", "live"), ("stream", "live"), ("long", "long"),
              ("video", "long"), ("post", "post"))
KIND_NAME = {"short": ("Short", "Shorts"), "long": ("long video", "long videos"), "live": ("stream", "streams"),
             "post": ("post", "posts")}
PLACES = {"linkedin": "LinkedIn", "telegram": "Telegram channel"}
DEFAULTS = (("short", 7), ("long", 2))


def week(now: int, tz) -> tuple[dt.date, dt.date]:
    """The goal week (Sunday to Saturday) that `now` falls in."""
    day = dt.datetime.fromtimestamp(now, tz).date()
    start = day - dt.timedelta(days=(day.weekday() + 1) % 7)
    return start, start + dt.timedelta(days=6)


def _midnight(day: dt.date, tz) -> int:
    return int(dt.datetime.combine(day, dt.time(0), tz).timestamp())


def saved(settings, conn) -> list[dict]:
    """The goals, set ones or the defaults when he never set any."""
    got = db.get_meta(conn, "goals")
    if isinstance(got, list):
        return got
    out = []
    for c in settings.channels("own"):
        for kind, n in DEFAULTS:
            out.append({"n": len(out) + 1, "place": c["slug"], "kind": kind, "count": n, "text": None,
                        "default": True})
    return out


def _store(conn, goals: list[dict]) -> None:
    db.set_meta(conn, "goals", goals)
    conn.commit()


def parse(settings, conn, text: str) -> dict:
    """ "gaming: 7 shorts a week" -> {"place": slug, "kind": "short", "count": 7}. Anything else stays as words."""
    words = " ".join(text.split())
    place, _, rest = words.partition(":") if ":" in words else ("", "", words)
    goal = {"text": words, "place": None, "kind": None, "count": None}
    low = rest.lower()
    m = re.search(r"\d+", low)
    kind = next((k for w, k in KIND_WORDS if w in low), None)
    where = place.strip().lower().replace(" ", "")
    if where in PLACES:
        target = where
    else:
        c = cards.which_channel(settings, conn, place) if place.strip() else None
        target = c["slug"] if c else None
    if m and kind and target and (kind == "post") == (target in PLACES):
        goal.update({"place": target, "kind": kind, "count": int(m.group()), "text": None})
    return goal


def add(settings, conn, text: str, now: int | None = None) -> dict:
    """Add a goal. The defaults stay until he changes or drops them, so nothing silently disappears. A new counted
    goal for the same thing replaces the old one ("gaming: 5 shorts a week" after "gaming: 7 shorts a week")."""
    goals = saved(settings, conn)
    g = parse(settings, conn, text)
    g["n"] = max([x["n"] for x in goals] + [0]) + 1
    g["made_at"] = int(now or time.time())
    if g["kind"]:
        goals = [x for x in goals if not (x.get("place") == g["place"] and x.get("kind") == g["kind"])]
    _store(conn, goals + [g])
    return g


def drop(settings, conn, n: int) -> dict | None:
    goals = saved(settings, conn)
    gone = next((g for g in goals if g["n"] == n), None)
    if gone:
        _store(conn, [g for g in goals if g["n"] != n])
    return gone


def counted(settings, conn, g: dict, start: dt.date, end: dt.date) -> int | None:
    """How many of the goal's thing were done from `start` to `end` (both days in). None when it can't be counted."""
    if not g.get("kind"):
        return None
    a, b = _midnight(start, settings.tz), _midnight(end + dt.timedelta(days=1), settings.tz)
    if g["kind"] == "post":
        return conn.execute("SELECT COUNT(*) FROM drafts WHERE target = ? AND state = 'posted' AND posted_at >= ? "
                            "AND posted_at < ?", (g["place"], a, b)).fetchone()[0]
    own = next((c for c in settings.channels("own") if c["slug"] == g["place"]), None)
    if own is None:
        return None
    cid = channels_mod.ids(conn, [own]).get(own["ref"])
    if not cid:
        return None
    return conn.execute("SELECT COUNT(*) FROM videos WHERE channel_id = ? AND kind = ? AND ignored = 0 AND "
                        "published_at >= ? AND published_at < ?", (cid, g["kind"], a, b)).fetchone()[0]


def name(settings, g: dict) -> str:
    """ "Riya Cooks: 2 long videos a week", or his own words."""
    if not g.get("kind"):
        return g.get("text") or "?"
    place = PLACES.get(g["place"]) or next((c["name"] for c in settings.channels("own") if c["slug"] == g["place"]),
                                           g["place"])
    one, many = KIND_NAME[g["kind"]]
    return f"{place}: {g['count']} {one if g['count'] == 1 else many} a week"


def check(settings, conn, start: dt.date, end: dt.date) -> list[dict]:
    """Each goal with what was done in that week: {"goal", "name", "done", "met"}."""
    out = []
    for g in saved(settings, conn):
        done = counted(settings, conn, g, start, end)
        out.append({"goal": g, "name": name(settings, g), "done": done,
                    "met": None if done is None else done >= g["count"]})
    return out


def _day(d: dt.date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def text(settings, conn, now: int | None = None) -> str:
    now = int(now or time.time())
    start, end = week(now, settings.tz)
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    left = (end - today).days
    rows = check(settings, conn, start, end)
    lines = [f"Vidur · goals · this week ({_day(start)} – {_day(end)}), "
             + ("last day today" if left == 0 else f"{left} day{'' if left == 1 else 's'} left")]
    if not rows:
        lines += ["", "No goals. Set one like this: /target gaming: 7 shorts a week"]
    for r in rows:
        g = r["goal"]
        if r["done"] is None:
            state = "Vidur can't count this; report it yourself in the Sunday review"
        elif r["met"]:
            state = f"{r['done']} of {g['count']} · done"
        else:
            state = f"{r['done']} of {g['count']} · {g['count'] - r['done']} left"
        lines.append(f"{g['n']}. {r['name']} — {state}")
    if any(g.get("default") for g in (r["goal"] for r in rows)):
        lines += ["", "Vidur set these goals from your plan (7 Shorts + 2 long per channel). To change one: "
                      "/target gaming: 5 shorts a week · to remove one: /target drop 3"]
    else:
        lines += ["", "New goal: /target gaming: 7 shorts a week · remove one: /target drop N"]
    return "\n".join(lines)


def command(settings, conn, arg: str, now: int | None = None) -> str:
    """/target <words> adds one, /target drop N removes one, /target alone shows them."""
    arg = " ".join((arg or "").split())
    if not arg:
        return text(settings, conn, now)
    m = re.fullmatch(r"(?:drop|hatao|remove)\s+(\d+)", arg, re.I)
    if m:
        gone = drop(settings, conn, int(m.group(1)))
        if not gone:
            return f"Goal {m.group(1)} not found. List: /goals"
        return f"Removed: {name(settings, gone)}.\n\n" + text(settings, conn, now)
    g = add(settings, conn, arg, now)
    if g["kind"]:
        head = f"Saved: {name(settings, g)}. Vidur will count it every week (Sun–Sat) and tell you."
    else:
        head = (f"Saved as words: \"{g['text']}\". Vidur can't count this one. For a goal he can count, write: "
                "gaming: 7 shorts a week (or: linkedin: 3 posts a week).")
    return head + "\n\n" + text(settings, conn, now)
