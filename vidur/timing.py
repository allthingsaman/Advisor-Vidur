"""When to post: read from the times videos went up and how they did, and from the days his viewers watch most.

YouTube's API has no "when your viewers are on YouTube" chart (that is only in YouTube Studio, under Audience), so
the hours here come from what worked, not from when people are online:
  - his own uploads of the last year, when there are enough of them (his own audience is the better guide);
  - otherwise the watched channels of his niche, last 90 days: at what hour and on what day each video went up,
    and how often those became hits (1.5 times their channel's normal or more).
His own daily views by weekday (from his private numbers) show which days his viewers watch most.

Every answer says how many videos it stands on, and a slot with too few videos is never picked. These are
patterns, not tests: a time can look good because of what was posted at it.
"""
from __future__ import annotations

import datetime as dt
import statistics
import time

from . import channels as channels_mod
from .score import outliers

DAY = 86400
DAYS = 90                 # the niche's videos of this many days
OWN_DAYS = 365            # his own uploads of this many days
MIN_GROUP = 30            # a slot or weekday needs this many niche videos before it is compared
MIN_OWN = 15              # ... or this many of his own
OWN_ENOUGH = 60           # his own uploads of one kind needed before they are used instead of the niche's
SLOTS = ((0, 6), (6, 9), (9, 12), (12, 15), (15, 18), (18, 21), (21, 24))
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
KIND_NAME = {"long": "long videos", "short": "Shorts"}


def _clock(hour: int) -> str:
    h = hour % 24
    return f"{12 if h % 12 == 0 else h % 12} {'AM' if h < 12 else 'PM'}"


SLOT_LABELS = {(0, 6): "12–6 AM (night)", (6, 9): "6–9 AM", (9, 12): "9 AM–12 PM", (12, 15): "12–3 PM",
               (15, 18): "3–6 PM", (18, 21): "6–9 PM", (21, 24): "9 PM–12 AM"}


def slot_label(slot: tuple[int, int]) -> str:
    return SLOT_LABELS[slot]


def time_label(hhmm: str) -> str:
    """"19:00" -> "7 PM"; "13:30" -> "1:30 PM"."""
    h, m = (int(x) for x in hhmm.split(":"))
    clock = _clock(h)
    return clock if m == 0 else clock.replace(" ", f":{m:02d} ")


def _slot_of(hour: int) -> tuple[int, int]:
    return next(s for s in SLOTS if s[0] <= hour < s[1])


def table(settings, conn, channel_ids: list[str], kind: str, now: int, days: int) -> dict:
    """Videos of these channels and this kind from the last `days` days (settled ones only), grouped by the hour
    and the weekday they went up, in his time zone. Each group: how many, how many hits, the hit share and the
    usual "times its channel's normal". Returns {"n", "hits", "hit_pct", "slots", "days"}."""
    tz, hit = settings.tz, settings.get("ideas.hit_score")
    if not channel_ids:
        return {"n": 0, "hits": 0, "hit_pct": None, "slots": [], "days": []}
    marks = ",".join("?" * len(channel_ids))
    rows = conn.execute(
        f"""SELECT channel_id, published_at, views FROM videos WHERE channel_id IN ({marks}) AND kind = ?
            AND views IS NOT NULL AND status IS NULL AND ignored = 0 AND published_at >= ? AND published_at <= ?""",
        (*channel_ids, kind, now - days * DAY, now - outliers.SETTLE_DAYS * DAY)).fetchall()
    normals: dict[str, float | None] = {}
    groups = {"slots": {}, "days": {}}
    n = hits = 0
    for r in rows:
        if r["channel_id"] not in normals:
            median, base = outliers.normal(conn, r["channel_id"], kind, now)
            normals[r["channel_id"]] = median if median and base >= outliers.MIN_BASE else None
        normal = normals[r["channel_id"]]
        if not normal:
            continue
        times = r["views"] / normal
        local = dt.datetime.fromtimestamp(r["published_at"], tz)
        n += 1
        hits += times >= hit
        for name, key in (("slots", _slot_of(local.hour)), ("days", local.weekday())):
            g = groups[name].setdefault(key, {"n": 0, "hits": 0, "times": [], "minutes": []})
            g["n"] += 1
            g["hits"] += times >= hit
            g["times"].append(times)
            g["minutes"].append(local.hour * 60 + local.minute)

    def finish(key, g, label):
        return {"key": key, "label": label, "n": g["n"], "hits": g["hits"],
                "hit_pct": round(100 * g["hits"] / g["n"]), "median_x": round(statistics.median(g["times"]), 2),
                "minutes": g["minutes"]}
    return {"n": n, "hits": hits, "hit_pct": round(100 * hits / n) if n else None,
            "slots": [finish(s, groups["slots"][s], slot_label(s)) for s in SLOTS if s in groups["slots"]],
            "days": [finish(d, groups["days"][d], WEEKDAYS[d]) for d in range(7) if d in groups["days"]]}


def _round_time(minutes: list[int]) -> str:
    m = int(30 * round(statistics.median(minutes) / 30)) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def advice(settings, conn, own: dict, kind: str, now: int | None = None) -> dict:
    """The posting time and the best weekdays for one of his channels and one kind ("long" or "short").

    Returns {"time": "19:00", "slot", "days": [weekdays best first], "source": "own" | "niche" | "default",
    "why", "own": table, "niche": table}. The time is the usual minute videos went up at, inside the best slot."""
    now = int(now if now is not None else time.time())
    own_id = channels_mod.ids(conn, [own]).get(own["ref"])
    mine = table(settings, conn, [own_id] if own_id else [], kind, now, OWN_DAYS)
    niche = table(settings, conn, channels_mod.group(settings, conn, own["slug"]), kind, now, DAYS)
    if mine["n"] >= OWN_ENOUGH:
        source, t, least = "own", mine, MIN_OWN
    else:
        source, t, least = "niche", niche, MIN_GROUP
    slots = [s for s in t["slots"] if s["n"] >= least]
    out = {"own": mine, "niche": niche, "kind": kind}
    if not slots:
        return {**out, "time": settings.get(f"plan.times.{kind}"), "slot": None, "days": [], "source": "default",
                "why": (f"Too little data ({mine['n']} of yours, {niche['n']} niche {KIND_NAME[kind]}): this time "
                        "is the settings default, not from the data.")}
    best = max(slots, key=lambda s: (s["hit_pct"], s["median_x"]))
    days = [d["key"] for d in sorted((d for d in t["days"] if d["n"] >= least),
                                     key=lambda d: (-d["hit_pct"], -d["median_x"]))]
    whose = "of your own" if source == "own" else "niche"
    gap = best["hit_pct"] - (t["hit_pct"] or 0)
    why = (f"{best['n']} {whose} {KIND_NAME[kind]} went up in the {best['label']} slot; {best['hit_pct']}% of them "
           f"became hits ({t['hit_pct']}% overall, {t['n']} videos).")
    if gap < 5:
        why += " The gap is small: the topic matters more than the time."
    return {**out, "time": _round_time(best["minutes"]), "slot": best["label"], "days": days, "source": source,
            "why": why}


def watch_days(settings, conn, own: dict, now: int | None = None, weeks: int = 8) -> dict[str, list[dict]]:
    """His own views by weekday, last `weeks` weeks of his private numbers, per content ("long", "shorts").
    Each day: the middle views that weekday and how far above or below his usual day it is (in %)."""
    now = int(now if now is not None else time.time())
    own_id = channels_mod.ids(conn, [own]).get(own["ref"])
    newest = conn.execute("SELECT MAX(day) FROM own_daily WHERE channel_id = ?", (own_id,)).fetchone()[0] if own_id \
        else None
    out: dict[str, list[dict]] = {}
    if not newest:
        return out
    since = (dt.date.fromisoformat(newest) - dt.timedelta(days=7 * weeks - 1)).isoformat()
    for content in ("long", "shorts"):
        by_day: dict[int, list[int]] = {}
        for r in conn.execute("SELECT day, views FROM own_daily WHERE channel_id = ? AND content = ? AND day >= ?",
                              (own_id, content, since)):
            by_day.setdefault(dt.date.fromisoformat(r["day"]).weekday(), []).append(r["views"] or 0)
        if len(by_day) < 7 or not any(sum(v) for v in by_day.values()):
            continue
        # The middle day of each weekday, not the average: one viral day must not make a weekday look good.
        middle = {d: statistics.median(v) for d, v in by_day.items()}
        usual = statistics.mean(middle.values())
        out[content] = [{"day": d, "label": WEEKDAYS[d], "views": round(middle[d]),
                         "vs": round(100 * (middle[d] / usual - 1)) if usual else 0} for d in range(7)]
    return out


def lines(settings, conn, own: dict, now: int | None = None) -> list[str]:
    """One channel's posting times as plain lines (for the command line and the chat)."""
    now = int(now if now is not None else time.time())
    out = [f"{own['name']}"]
    for kind in ("long", "short"):
        a = advice(settings, conn, own, kind, now)
        days = ", ".join(WEEKDAYS[d] for d in a["days"][:3])
        out.append(f"  {KIND_NAME[kind].capitalize()}: {time_label(a['time'])}"
                   + (f" · best days: {days}" if days else "") + f" ({a['source']}). {a['why']}")
    return out


def text(settings, conn, now: int | None = None, channel: dict | None = None) -> str:
    out = ["POSTING TIME (estimated from the data, not tested; the YouTube API has no 'when your viewers are online' "
           "chart)"]
    for own in [channel] if channel else settings.channels("own"):
        out += [""] + lines(settings, conn, own, now)
    return "\n".join(out)
