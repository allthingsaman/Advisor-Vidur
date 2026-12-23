"""Every watch: Vidur's own (clips, news, jobs, repos) and the keyword watches he asks for. What is due, running one, the
lists the commands show, and adding or changing a watch.

A watch goes once a day at its time. The timed job runs every 15 minutes from 6 AM to 11 PM and sends the first watch
that is due: its time has come today, it hasn't gone today, and it is less than 3 hours late (the server was off).
A list with nothing new in it isn't sent. A command shows the day's list again, or a new one with "new".

A watch he asks for by message (through the AI) stays off until he says yes; one he adds with /watches add is on.
"""
from __future__ import annotations

import datetime as dt
import re

from .. import db, learn
from ..settings import parse_hhmm
from ..words import cut
from . import clips, mark, news, seen_all

OWN = {"clips": "Clip Scout", "news": "Tech news", "jobs": "Jobs", "repos": "Repo watch"}
COMMAND = {"clips": "/clips", "news": "/news", "jobs": "/jobs", "repos": "/repos"}
LATE = 3 * 60                           # minutes: a watch still goes this late, after the server was off
EARLIEST, LATEST = 6 * 60, 22 * 60 + 45  # the timed job runs from 6:00 to 22:59
MAX_CUSTOM = 10


def parse_time(text) -> str | None:
    """ "9", "9am", "9:30 pm", "21:00" -> "HH:MM"; None when it isn't a time."""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje)?", str(text or "").strip().lower())
    if not m:
        return None
    h, mins, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if h > 23 or mins > 59:
        return None
    return f"{h:02d}:{mins:02d}"


def _day(settings, ts: int) -> str:
    return dt.datetime.fromtimestamp(ts, settings.tz).date().isoformat()


def _custom(conn) -> list[dict]:
    return [w for w in db.get_meta(conn, "watches", []) or [] if isinstance(w, dict)]


def all_watches(settings, conn) -> list[dict]:
    over = db.get_meta(conn, "watch_overrides", {}) or {}
    out = []
    for wid, name in OWN.items():
        cfg = settings.get(f"scout.{wid}") or {}
        w = {"id": wid, "name": name, "time": str(cfg.get("time") or "08:00"), "on": bool(cfg.get("on")), "own": True}
        w.update({k: v for k, v in (over.get(wid) or {}).items() if k in ("on", "time")})
        out.append(w)
    return out + [{**w, "own": False} for w in _custom(conn)]


def get(settings, conn, wid) -> dict | None:
    wid = str(wid or "").strip().lower()
    return next((w for w in all_watches(settings, conn) if w["id"].lower() == wid), None)


def due(settings, conn, now: int) -> list[dict]:
    local = dt.datetime.fromtimestamp(now, settings.tz)
    minute, today = local.hour * 60 + local.minute, local.date().isoformat()
    out = []
    for w in all_watches(settings, conn):
        at = parse_hhmm(w["time"])
        if w["on"] and at is not None and at <= minute < at + LATE and db.get_meta(conn, f"watch_sent:{w['id']}") != today:
            out.append((at, w))
    return [w for _, w in sorted(out, key=lambda x: x[0])]


def make(settings, conn, pool, home, w: dict, now: int, use_ai: bool = True) -> tuple[str, list[str], list[dict]]:
    """A new list for one watch: its text, the keys of what is in it, and (Clip Scout) its numbered videos.
    Nothing is remembered here."""
    already = seen_all(conn, w["id"])
    if w["id"] == "clips":
        return clips.run(settings, conn, pool, now, use_ai, first=not db.get_meta(conn, "clips_warned"))
    if w["id"] == "news":
        return (*news.run_tech(settings, conn, pool, home, now, already, use_ai), [])
    if w["id"] == "jobs":
        from . import apply                              # 1.5.0: applied to by e-mail, or ready to apply
        return apply.run(settings, conn, pool, home, now, already)
    if w["id"] == "repos":                               # 1.23.0: judged at night, only the finds come here
        from . import repo_watch
        return repo_watch.make(settings, conn, now)
    return (*news.run_watch(settings, conn, w, now, already), [])


def run(settings, conn, pool, home, w: dict, now: int, use_ai: bool = True) -> tuple[str, int]:
    """A new list; what it holds is remembered, so it never comes again. Returns the text and how many are new."""
    text, keys, numbered = make(settings, conn, pool, home, w, now, use_ai)
    mark(conn, w["id"], keys, now)
    db.set_meta(conn, f"watch_last:{w['id']}", {"at": now, "text": text, "new": len(keys), "items": numbered})
    counts = (db.get_meta(conn, f"watch_counts:{w['id']}", []) or []) + [[_day(settings, now), len(keys)]]
    db.set_meta(conn, f"watch_counts:{w['id']}", counts[-7:])          # the health card: nothing new 3 days running
    if w["id"] == "repos":
        from . import repo_watch
        repo_watch.sent(conn, numbered, now)
    if w["id"] == "clips" and keys:
        db.set_meta(conn, "clips_warned", now)
    conn.commit()
    return text, len(keys)


def timed(settings, conn, pool, home, now: int, which: dict | None = None) -> str:
    """For the timed job: the list of the first watch that is due, or "" (nothing due, or nothing new in it).
    `which`, when given, gets the watch's id as "watch"."""
    for w in due(settings, conn, now):
        if which is not None:
            which["watch"] = w["id"]
        # marked first: a list that fails isn't tried again every 15 minutes (Clip Scout spends YouTube points)
        db.set_meta(conn, f"watch_sent:{w['id']}", _day(settings, now))
        conn.commit()
        text, new = run(settings, conn, pool, home, w, now)
        return text if new else ""
    return ""


def ran_today(settings, conn, wid: str, now: int) -> dict | None:
    """Today's last list of this watch ({"at", "text", "new"}), or None."""
    last = db.get_meta(conn, f"watch_last:{wid}") or {}
    return last if last.get("at") and _day(settings, last["at"]) == _day(settings, now) else None


def show(settings, conn, pool, home, wid: str, now: int, new: bool = False) -> str:
    """For a command: today's list again, or a new one (new=True, or when there is none today)."""
    w = get(settings, conn, wid)
    if w is None:
        return f"No watch named '{wid}'. All watches: /watches"
    if w["id"] == "repos":                               # a find goes out once, with its buttons: here only how it stands
        from . import repo_watch
        return repo_watch.overview(settings, conn, now).text
    again = COMMAND.get(w["id"], f"/watches {w['id']}")
    last = ran_today(settings, conn, w["id"], now)
    if not new and last:
        when = dt.datetime.fromtimestamp(last["at"], settings.tz).strftime("%H:%M")
        return f"{last['text']}\n\n(This is today's {when} list. For anything newer: {again} new)"
    return run(settings, conn, pool, home, w, now)[0]


# --- a clip for ClipKaro (step 6) ----------------------------------------------------------------------------------

def clip(settings, conn, arg: str, now: int) -> str:
    """/clip 3 [7 …]: the newest Clip Scout list's videos by number, as a message for ClipKaro, remembered as picks."""
    numbers = [int(x) for x in re.findall(r"\d+", arg or "")]
    last = db.get_meta(conn, "watch_last:clips") or {}
    listed = {i["n"]: i for i in last.get("items") or []}
    if not numbers:
        return "Which video? Write its number from the Clip Scout list: /clip 3 (or /clip 3 7). List: /clips"
    if not listed and last.get("text"):         # a list made before /clip existed (4 Dec 2026, numbered per section)
        return ("This list is from before /clip existed (each section had its own numbers). /clip will work from the "
                "next Clip Scout list.")
    if not listed:
        return "There is no Clip Scout list yet. Run /clips first."
    missing = [n for n in numbers if n not in listed]
    if missing:
        when = dt.datetime.fromtimestamp(last["at"], settings.tz).strftime("%d %b %H:%M")
        return (f"The last list ({when}) has no {', '.join(map(str, missing))}: it runs from 1 to {max(listed)}. "
                "List: /clips")
    brand = str(settings.get("scout.clips.clipkaro_brand") or "").strip()
    out = ["For ClipKaro: open a Claude Code chat in ~/Desktop/Vishwakarma/ClipKaro and send this"
           + (" (one video at a time):" if len(numbers) > 1 else ":")]
    for n in dict.fromkeys(numbers):
        i = listed[n]
        learn.pick(conn, "clips", i, now)
        out += ["", f"https://youtu.be/{i['id']}" + (f"\nBrand: {brand}" if brand else "")]
        out.append(f"({i['cat']} · {cut(i['title'], 70)} · {i['channel']})")
    out.append("\nNoted: from now on Clip Scout will rank videos like this, and this channel, higher.")
    return "\n".join(out)


# --- his own watches ---------------------------------------------------------------------------------------------

def add(conn, about: str, at: str = "09:00", on: bool = False, now: int = 0, name: str | None = None,
        top: int = 5) -> dict:
    about = " ".join(str(about or "").split())[:80]
    if not about:
        raise ValueError("A watch for what? For example: /watches add GTA 6 9am")
    items = _custom(conn)
    if len(items) >= MAX_CUSTOM:
        raise ValueError(f"You already have {MAX_CUSTOM} watches. Remove one: /watches drop W1")
    number = max([int(w["id"][1:]) for w in items if re.fullmatch(r"W\d+", w.get("id", ""))] or [0]) + 1
    w = {"id": f"W{number}", "name": cut(" ".join(str(name or about).split()), 40), "about": about, "time": at,
         "top": max(1, min(int(top or 5), 10)), "on": bool(on), "made_at": now}
    db.set_meta(conn, "watches", items + [w])
    conn.commit()
    return w


def check_time(at: str | None) -> str | None:
    """An error in plain words, or None when the time is fine."""
    if at is None:
        return "I couldn't read that time. Write it like this: 9am, 9:30pm or 21:00."
    if not EARLIEST <= parse_hhmm(at) <= LATEST:
        return "I can only send a watch between 6 AM and 10:45 PM."
    return None


def change(settings, conn, wid: str, **values) -> dict | None:
    """Set "on" or "time" for one watch. Vidur's own keep the change in the database; the settings stay as they are."""
    w = get(settings, conn, wid)
    if w is None:
        return None
    if w["own"]:
        over = db.get_meta(conn, "watch_overrides", {}) or {}
        over[w["id"]] = {**(over.get(w["id"]) or {}), **values}
        db.set_meta(conn, "watch_overrides", over)
    else:
        db.set_meta(conn, "watches", [{**x, **values} if x["id"] == w["id"] else x for x in _custom(conn)])
    conn.commit()
    return {**w, **values}


def drop(settings, conn, wid: str) -> dict | None:
    w = get(settings, conn, wid)
    if w is None or w["own"]:
        return None
    db.set_meta(conn, "watches", [x for x in _custom(conn) if x["id"] != w["id"]])
    conn.execute("DELETE FROM scout_seen WHERE watch = ?", (w["id"],))
    conn.commit()
    return w


def list_text(settings, conn, now: int) -> str:
    out = ["Vidur · Watches (once a day, each at its own time)"]
    for w in all_watches(settings, conn):
        what = w["name"] if w["own"] else f"{w['name']} (search: {w['about']})"
        state = "on" if w["on"] else "off"
        if not w["on"] and not w["own"]:
            state += f", to turn it on: /watches on {w['id']}"
        if w["id"] == "jobs" and not (settings.get("scout.jobs.roles") or settings.get("scout.jobs.skills")):
            state += ", roles and skills are not in the settings"
        line = f"{w['id']} · {what} · daily at {w['time']} · {state}"
        last = db.get_meta(conn, f"watch_last:{w['id']}") or {}
        if last.get("at"):
            when = dt.datetime.fromtimestamp(last["at"], settings.tz)
            day = "today" if _day(settings, last["at"]) == _day(settings, now) else f"{when:%d %b}"
            line += f" · last list {day} {when:%H:%M} ({last.get('new', 0)} new)"
        out.append(line)
    out += ["", "See now: /clips, /news, /jobs, /repos, /watches W1 (add 'new' at the end for a fresh list)",
            "Change: /watches off clips · /watches time news 9:30am · /watches add GTA 6 9am · /watches drop W1",
            "Or just write: \"send me GTA 6 news every day at 9am\"."]
    return "\n".join(out)


def command(settings, conn, pool, home, arg: str, now: int) -> str:
    """/watches [W1 [new] | on X | off X | time X 9am | add <words> [9am] | drop W1]"""
    arg = " ".join((arg or "").split())
    if not arg:
        return list_text(settings, conn, now)
    m = re.fullmatch(r"(on|off|chalu|band)\s+(\w+)", arg, re.I)
    if m:
        on = m.group(1).lower() in ("on", "chalu")
        w = change(settings, conn, m.group(2), on=on)
        if w is None:
            return f"No watch named '{m.group(2)}'. All watches: /watches"
        return (f"{w['id']} ({w['name']}) is now {'on: it comes daily at ' + w['time'] if on else 'off'}.\n\n"
                + list_text(settings, conn, now))
    m = re.fullmatch(r"(?:time|samay)\s+(\w+)\s+(.+)", arg, re.I)
    if m:
        at = parse_time(m.group(2))
        problem = check_time(at)
        if problem:
            return problem
        w = change(settings, conn, m.group(1), time=at)
        if w is None:
            return f"No watch named '{m.group(1)}'. All watches: /watches"
        return f"{w['id']} ({w['name']}) now comes daily at {at}.\n\n" + list_text(settings, conn, now)
    m = re.fullmatch(r"(?:drop|hatao|remove)\s+(\w+)", arg, re.I)
    if m:
        w = drop(settings, conn, m.group(1))
        if w is None:
            return (f"Can't remove '{m.group(1)}': Vidur's own watches (clips, news, jobs, repos) can be turned off but not "
                    f"removed (/watches off {m.group(1)}); or there is no watch by that name.")
        return f"Removed: {w['id']} {w['name']}.\n\n" + list_text(settings, conn, now)
    # a time needs a colon or am/pm/baje, so "add GTA 6" is about GTA 6, not GTA at 6 AM
    m = re.fullmatch(r"add\s+(.+?)(?:\s+(?:at\s+)?(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm|baje)))?", arg, re.I)
    if m:
        at = parse_time(m.group(2)) if m.group(2) else "09:00"
        problem = check_time(at)
        if problem:
            return problem
        try:
            w = add(conn, m.group(1), at, on=True, now=now)
        except ValueError as e:
            return str(e)
        return (f"Watch {w['id']} created: \"{w['about']}\", daily at {at} (only what is new; when nothing is new, "
                f"nothing comes). See it now: /watches {w['id']}\n\n" + list_text(settings, conn, now))
    m = re.fullmatch(r"(\w+)(?:\s+(new|naya|nayi|fresh))?", arg, re.I)
    if m:
        return show(settings, conn, pool, home, m.group(1), now, new=bool(m.group(2)))
    return "I didn't understand that.\n\n" + list_text(settings, conn, now)
