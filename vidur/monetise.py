"""The monetisation tracker (/monetise): for each of his channels, where it stands against YouTube's two bars, the
date it gets there at the last 7 days' pace, and what the goal date (1 Feb 2027) needs a day.

The bars (BARS in collect/analytics.py): "ad money" needs 1,000 subscribers and either 4,000 watch hours from long
videos and streams in the last 365 days, or 1 crore Shorts engaged views in the last 90 days. The "first level"
(fan funding: memberships, Super Thanks) needs 500 subscribers and 3,000 hours or 30 lakh Shorts views.

The date at this pace is worked out day by day: each day ahead adds the last 7 days' daily pace, and the day that
leaves the bar's window (365 or 90 days back) takes its real number out with it. So a channel whose old hours leave
as fast as new ones come never gets there, and the tracker says so. Plain code, no AI.
"""
from __future__ import annotations

import datetime as dt
import math
import time

from . import channels as channels_mod
from .collect.analytics import BARS
from .daily import PACE_DAYS, _rate, _subs, pace
from .words import plain

AD, FIRST = BARS["ad money"], BARS["first level"]
HORIZON = 3 * 365          # dates further than this are "not at this pace"


def _series(conn, cid: str, sql_what: str, where: str) -> dict[dt.date, float]:
    return {dt.date.fromisoformat(r[0]): r[1] or 0 for r in conn.execute(
        f"SELECT day, SUM({sql_what}) FROM own_daily WHERE channel_id = ? AND {where} GROUP BY day", (cid,))}


def reach_day(series: dict[dt.date, float], newest: dt.date, rate: float, window: int, bar: float) -> dt.date | None:
    """The first day the bar's window holds `bar`, with the days after `newest` filled at `rate` a day.
    `newest` itself when it is already there; None when it isn't within three years."""
    known = sum(v for d, v in series.items() if newest - dt.timedelta(days=window) < d <= newest)
    if known >= bar:
        return newest
    for k in range(1, HORIZON + 1):
        known -= series.get(newest + dt.timedelta(days=k) - dt.timedelta(days=window), 0)
        if known + rate * min(k, window) >= bar:
            return newest + dt.timedelta(days=k)
    return None


def _when(d: dt.date | None, today: dt.date, goal: dt.date) -> str:
    if d is None:
        return "not within 3 years at this pace"
    mark = "before 1 Feb" if d < goal else "after 1 Feb"
    if d <= today:
        return "already there"
    return f"about {d:%b %Y} at this pace ({mark})" if d.year != today.year or d.month != today.month \
        else f"about {d.day} {d:%b} at this pace ({mark})"


def channel(settings, conn, own: dict, now: int) -> dict:
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    cid = channels_mod.ids(conn, [own]).get(own["ref"])
    row = conn.execute("SELECT subscribers FROM channels WHERE id = ?", (cid,)).fetchone() if cid else None
    subs = (row["subscribers"] if row else None) or 0
    p = pace(settings, conn, own, cid, today, subs) if cid else None
    out = {"own": own, "have": p is not None, "subs": subs}
    if p is None:
        return out
    hours = _series(conn, cid, "minutes / 60.0", "content IN ('long', 'live')")
    shorts = _series(conn, cid, "engaged_views", "content = 'shorts'")
    n = p["newest"]
    out.update({
        "p": p, "today": today,
        "hours_now": p["hours_now"], "shorts_now": sum(v for d, v in shorts.items() if d > n - dt.timedelta(days=90)),
        "hours_day": reach_day(hours, n, p["hours_rate"], 365, AD["hours"]),
        "shorts_day": reach_day(shorts, n, p["shorts_rate"], 90, AD["shorts_views"]),
        "first_hours_day": reach_day(hours, n, p["hours_rate"], 365, FIRST["hours"]),
        "first_shorts_day": reach_day(shorts, n, p["shorts_rate"], 90, FIRST["shorts_views"]),
        "subs_day": (today if subs >= AD["subscribers"] else
                     today + dt.timedelta(days=math.ceil((AD["subscribers"] - subs) / p["subs_rate"]))
                     if p["subs_rate"] > 0 and (AD["subscribers"] - subs) / p["subs_rate"] <= HORIZON else None)})
    return out


def _pct(x: float, bar: float) -> str:
    v = 100 * x / bar
    return "under 0.1%" if 0 < v < 0.05 else (f"{v:.1f}%" if v < 10 else f"{round(v)}%")


def channel_text(settings, c: dict) -> list[str]:
    own = c["own"]
    lean = "long-video focus" if own["lean"] == "long" else "Shorts focus"
    lines = [f"{own['name'].upper()} · {lean}"]
    if not c["have"]:
        return lines + ["No private numbers for this channel yet (python -m vidur connect youtube)."]
    p, today, goal = c["p"], c["today"], c["p"]["goal"]
    s = c["subs"]
    if s >= AD["subscribers"]:
        lines.append(f"Subscribers {_subs(s)}: past 1,000.")
    else:
        r = p["subs_rate"]
        sign = "" if round(r, 1) == 0 else ("+" if r > 0 else "-")
        lines.append(f"Subscribers {_subs(s)} of 1,000 · {sign}{_rate(abs(r))} a day → "
                     f"{_when(c['subs_day'], today, goal)}.")
    lines.append(f"Watch hours (365 days, long + live) {plain(c['hours_now'])} of 4,000 "
                 f"({_pct(c['hours_now'], AD['hours'])}) · {_rate(p['hours_rate'])} hours a day → "
                 f"{_when(c['hours_day'], today, goal)}.")
    lines.append(f"Shorts views (90 days) {plain(c['shorts_now'])} of 1 crore "
                 f"({_pct(c['shorts_now'], AD['shorts_views'])}) · {plain(p['shorts_rate'])} a day → "
                 f"{_when(c['shorts_day'], today, goal)}.")
    # The goal date: which of the two roads is nearer, by how many times today's pace it needs.
    # A tie (both at nothing a day) goes to the road the channel leans to.
    roads = []
    if p["hours_need"]:
        roads.append(("watch hours", p["hours_need"] / p["hours_rate"] if p["hours_rate"] else math.inf,
                      own["lean"] != "long", f"{_rate(p['hours_need'])} hours a day"))
    if p["shorts_need"]:
        roads.append(("Shorts views", p["shorts_need"] / p["shorts_rate"] if p["shorts_rate"] else math.inf,
                      own["lean"] == "long", f"{plain(p['shorts_need'])} Shorts views a day"))
    subs_ok = p["subs_ok"]
    road_ok = p["hours_ok"] or p["shorts_ok"]
    g = f"{goal.day} {goal:%b}"
    if subs_ok and road_ok:
        lines.append(f"By {g}: on track at this pace.")
    else:
        need = []
        if not road_ok and roads:
            name, times, _, text = min(roads, key=lambda r: (r[1], r[2]))
            need.append(f"{text} (the {name} path is closer; "
                        + ("nothing is coming in now" if times == math.inf else f"{times:,.0f} times today's pace")
                        + ")")
        if not subs_ok and p["subs_need"]:
            need.append(f"{_rate(p['subs_need'])} subscribers a day")
        lines.append(f"By {g} ({p['days_left']} days): not at this pace. Needed: " + " and ".join(need) + "."
                     if need else f"By {g}: not at this pace.")
    first = []
    first.append("500 subscribers ✓" if s >= FIRST["subscribers"] else f"subscribers {_subs(s)} of 500")
    if c["first_hours_day"] and c["first_hours_day"] <= today or (c["first_shorts_day"] and c["first_shorts_day"] <= today):
        first.append("hours or Shorts ✓")
    else:
        first.append(f"hours {_pct(c['hours_now'], FIRST['hours'])}, "
                     f"Shorts {_pct(c['shorts_now'], FIRST['shorts_views'])}")
    lines.append("First level (fan funding: 500 subscribers + 3,000 hours or 30 lakh Shorts views): " + ", ".join(first)
                 + ".")
    return lines


def text(settings, conn, now: int | None = None, channel_only: dict | None = None) -> str:
    now = int(now or time.time())
    chans = [c for c in settings.channels("own") if channel_only is None or c["slug"] == channel_only["slug"]]
    rows = [channel(settings, conn, c, now) for c in chans]
    newest = max((r["p"]["newest"] for r in rows if r["have"]), default=None)
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    head = f"Vidur · monetise tracker · {today:%a} {today.day} {today:%b}"
    if newest:
        head += f" (Google data up to {newest:%a} {newest.day} {newest:%b})"
    lines = [head, "",
             "The ad money bar: 1,000 subscribers + 4,000 watch hours (365 days, long + live) or 1 crore Shorts views "
             f"(90 days). Pace = the daily average of the last {PACE_DAYS} days; old hours keep leaving the window."]
    for n, r in enumerate(rows, 1):
        lines += [""] + [f"{n}. {x}" if i == 0 else x for i, x in enumerate(channel_text(settings, r))]
    return "\n".join(lines)
