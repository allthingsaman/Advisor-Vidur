"""The monetisation tracker (/monetise): for each of his channels, where it stands against YouTube's three bars and
the date it gets to each at the last 7 days' pace.

The bars (BARS in collect/analytics.py; YouTube Help, checked again 6 Dec 2026). Hours are qualified watch hours from
long videos and streams in the last 365 days; Shorts views are qualified Shorts views in the last 90 days.
- A, ad money, for a channel that applies by 31 Jan 2027: 1,000 subscribers and 4,000 hours or 1 crore Shorts views.
- B, ad money, for a channel that applies from 1 Feb 2027: 1,000 subscribers and 8,000 hours or 2 crore Shorts views.
- C, the first level (fan funding, Shopping), no change in 2027: 500 subscribers, 3 uploads in the last 90 days, and
  3,000 hours or 30 lakh Shorts views.
When bar A's date at this pace falls after 31 Jan, the tracker says so plainly and the date it shows is bar B's.
YouTube has not said how an application still waiting on 1 Feb is judged, so an A date is "not guaranteed", never safe.
A channel already in YPP (`ypp: true` in its settings) gets the rules that apply to it instead: accept the new terms by
31 Jan 2027, and the "active channel" rule from 1 Feb. Shorts ad money from 1 Feb needs 1 crore Shorts views in 90
days, even inside YPP; a Shorts channel is shown how far it is.

The date at this pace is worked out day by day: each day ahead adds the last 7 days' daily pace, and the day that
leaves the bar's window (365 or 90 days back) takes its real number out with it. So a channel whose old hours leave
as fast as new ones come never gets there, and the tracker says so. Plain code, no AI.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import time

from . import channels as channels_mod, db
from .collect.analytics import ACTIVE, BARS, NEW_BAR_FROM, SHORTS_POOL
from .daily import PACE_DAYS, _rate, _subs, pace
from .words import plain

A, B, C = BARS["ad money"], BARS["ad money from 1 Feb 2027"], BARS["first level"]
LAST_A = NEW_BAR_FROM - dt.timedelta(days=1)      # 31 Jan 2027: the last day to apply under bar A
HORIZON = 3 * 365          # dates further than this are "not at this pace"
DAY = 86400
NOT_SURE = "not guaranteed: YouTube hasn't said how an application still waiting on 1 Feb is judged"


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


def _subs_day(subs: int, rate: float, bar: int, today: dt.date) -> dt.date | None:
    if subs >= bar:
        return today
    if rate > 0 and (bar - subs) / rate <= HORIZON:
        return today + dt.timedelta(days=math.ceil((bar - subs) / rate))
    return None


def _later(*days):
    """The day every part is met: the latest of them; None when any part never is."""
    return None if any(d is None for d in days) else max(days)


def _sooner(*days):
    """Either road will do: the earlier one; None when neither comes."""
    got = [d for d in days if d is not None]
    return min(got) if got else None


def _uploads(conn, cid: str, now: int) -> dict[str, int]:
    """His public uploads in the last 90 days, by kind (long, short, live)."""
    return {r[0]: r[1] for r in conn.execute(
        "SELECT kind, COUNT(*) FROM videos WHERE channel_id = ? AND ignored = 0 AND published_at >= ? GROUP BY kind",
        (cid, now - 90 * DAY))}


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

    def road(bar: dict) -> dict:
        r = {"hours": reach_day(hours, n, p["hours_rate"], 365, bar["hours"]),
             "shorts": reach_day(shorts, n, p["shorts_rate"], 90, bar["shorts_views"]),
             "subs": _subs_day(subs, p["subs_rate"], bar["subscribers"], today)}
        r["day"] = _later(r["subs"], _sooner(r["hours"], r["shorts"]))
        return r

    ups = _uploads(conn, cid, now)
    out.update({"p": p, "today": today, "hours_now": p["hours_now"], "uploads": ups,
                "shorts_now": sum(v for d, v in shorts.items() if d > n - dt.timedelta(days=90)),
                "a": road(A), "b": road(B), "c": road(C)})
    return out


def _pct(x: float, bar: float) -> str:
    v = 100 * x / bar
    return "under 0.1%" if 0 < v < 0.05 else (f"{v:.1f}%" if v < 10 else f"{round(v)}%")


def _about(d: dt.date | None, today: dt.date, pace_words: bool = True) -> str:
    """A date at this pace: the day when it is near (within 90 days), else the month."""
    tail = " at this pace" if pace_words else ""
    if d is None:
        return "not within 3 years" + tail
    if d <= today:
        return "already there"
    return (f"about {d.day} {d:%b}" if (d - today).days <= 90 else f"about {d:%b %Y}") + tail


def _parts(c: dict, bar: dict, r: dict) -> list[str]:
    """What a bar still needs: subscribers when short of them, then the nearer of the two roads (when neither comes,
    the one further along; on a tie, the channel's own road), with how far along it is."""
    today, own = c["today"], c["own"]
    out = []
    if c["subs"] >= bar["subscribers"]:
        out.append(f"{bar['subscribers']:,} subscribers ✓")
    else:
        out.append(f"subscribers {_subs(c['subs'])} of {bar['subscribers']:,} → {_about(r['subs'], today, False)}")
    hours = (r["hours"], c["hours_now"] / bar["hours"], f"watch hours {plain(c['hours_now'])} of {plain(bar['hours'])} "
                         f"({_pct(c['hours_now'], bar['hours'])})")
    shorts = (r["shorts"], c["shorts_now"] / bar["shorts_views"], f"Shorts views {plain(c['shorts_now'])} of {plain(bar['shorts_views'])} "
                           f"({_pct(c['shorts_now'], bar['shorts_views'])})")
    roads = [hours, shorts] if own["lean"] == "long" else [shorts, hours]
    day, _, what = min(roads, key=lambda x: (x[0] is None, x[0] or dt.date.max, -x[1]))   # min() keeps the first
    out.append(f"{what} ✓" if day is not None and day <= today else f"{what} → {_about(day, today, False)}")
    return out


def _needed(c: dict) -> str:
    """What the goal date (1 Feb unless he changed it) needs a day: the nearer road, and subscribers."""
    p, own = c["p"], c["own"]
    roads = []
    if p["hours_need"]:
        roads.append(("watch hours", p["hours_need"] / p["hours_rate"] if p["hours_rate"] else math.inf,
                      own["lean"] != "long", f"{_rate(p['hours_need'])} hours a day"))
    if p["shorts_need"]:
        roads.append(("Shorts views", p["shorts_need"] / p["shorts_rate"] if p["shorts_rate"] else math.inf,
                      own["lean"] == "long", f"{plain(p['shorts_need'])} Shorts views a day"))
    need = []
    if not (p["hours_ok"] or p["shorts_ok"]) and roads:
        name, times, _, text = min(roads, key=lambda r: (r[1], r[2]))
        need.append(f"{text} (the {name} path is closer; "
                    + ("nothing is coming in now" if times == math.inf else f"{times:,.0f} times today's pace") + ")")
    if not p["subs_ok"] and p["subs_need"]:
        need.append(f"{_rate(p['subs_need'])} subscribers a day")
    return " and ".join(need)


def verdict(c: dict) -> str:
    """One line for the Sunday review: bar A by 31 Jan while it is still open, then bar B."""
    if not c["have"]:
        return "no private numbers."
    p, today = c["p"], c["today"]
    goal = f"{p['goal'].day} {p['goal']:%b}"
    if today <= LAST_A:
        a = c["a"]["day"]
        if a is not None and a <= LAST_A:
            return f"By {goal}: on track for bar A ({_about(a, today)}; not guaranteed)."
        need = _needed(c) if p["bar"] is A else ""
        return (f"By {goal} ({p['days_left']} days): not at this pace" + (f". Needed: {need}" if need else "")
                + f". After 31 Jan the bar is B: {_about(c['b']['day'], today)}.")
    return f"Bar B (8,000 hours or 2 crore Shorts views): {_about(c['b']['day'], today)}."


def _ypp_lines(c: dict) -> list[str]:
    """A channel already in YPP: the new terms by 31 Jan, and the "active channel" rule from 1 Feb."""
    today, ups = c["today"], c["uploads"]
    out = []
    if today <= LAST_A:
        out.append("• Terms: accept YouTube's updated YPP terms in Studio by 31 Jan 2027. If not, the earning they "
                   "cover stops on 1 Feb (your place in YPP stays).")
    long_n, shorts_n = ups.get("long", 0) + ups.get("live", 0), ups.get("short", 0)
    ok = (c["hours_now"] >= ACTIVE["hours"] or c["shorts_now"] >= ACTIVE["shorts_views"]
          or long_n >= ACTIVE["long"] or shorts_n >= ACTIVE["shorts"])
    out.append(f"• Active channel rule (from 1 Feb 2027): 1,000 hours (365 days), or 10 lakh Shorts views (90 days), "
               f"or 2 long videos or 5 Shorts uploaded in 90 days. You: {plain(c['hours_now'])} hours, "
               f"{plain(c['shorts_now'])} Shorts views, {long_n} long and {shorts_n} Shorts in 90 days → "
               + ("active ✓" if ok else "not active yet ✗"))
    return out


def channel_text(settings, c: dict) -> list[str]:
    own = c["own"]
    lean = "long-video focus" if own["lean"] == "long" else "Shorts focus"
    lines = [f"{own['name'].upper()} · {lean}" + (" · in YPP" if own.get("ypp") else "")]
    if not c["have"]:
        return lines + ["No private numbers for this channel yet (python -m vidur connect youtube)."]
    p, today = c["p"], c["today"]
    r = p["subs_rate"]
    sign = "" if round(r, 1) == 0 else ("+" if r > 0 else "-")
    lines.append(f"Subscribers {_subs(c['subs'])} ({sign}{_rate(abs(r))} a day) · watch hours "
                 f"{plain(c['hours_now'])} ({_rate(p['hours_rate'])} a day) · Shorts views {plain(c['shorts_now'])} "
                 f"({plain(p['shorts_rate'])} a day)")
    if own.get("ypp"):
        lines += _ypp_lines(c)
    else:
        if today <= LAST_A:
            a = c["a"]["day"]
            if a is not None and a <= today:
                lines.append("• A, ad money by 31 Jan: already there. Apply in Studio's Earn page today, and finish "
                             f"every step before 31 Jan ({NOT_SURE}).")
            elif a is not None and a <= LAST_A:
                lines.append(f"• A, ad money by 31 Jan: on track, {_about(a, today)} ({NOT_SURE}). Apply the same "
                             "day: " + ", ".join(_parts(c, A, c["a"])) + ".")
            else:
                need = _needed(c) if p["bar"] is A else ""
                goal = f"{p['goal'].day} {p['goal']:%b}"
                lines.append("• A, ad money by 31 Jan: not at this pace, so after 31 Jan the bar is B"
                             + (f". Needed by {goal} ({p['days_left']} days): {need}" if need else "") + ".")
        b = c["b"]["day"]
        when = ("already over it; it starts 1 Feb" if b is not None and b <= today
                else _about(None if b is None else max(b, NEW_BAR_FROM), today))
        lines.append(f"• B, ad money from 1 Feb: {when}: " + ", ".join(_parts(c, B, c["b"])) + ".")
        n_up = sum(c["uploads"].values())
        up = (f"{n_up} uploads in 90 days ✓" if n_up >= C["uploads"]
              else f"uploads {n_up} of 3 in 90 days: post {C['uploads'] - n_up} more")
        cday = c["c"]["day"]
        there = cday is not None and cday <= today
        when = (("already there: apply in Studio's Earn page" if n_up >= C["uploads"] else "the numbers are there")
                if there else _about(cday, today))
        lines.append("• C, fan funding: " + when + ": " + ", ".join(_parts(c, C, c["c"]) + [up]) + ".")
        lines.append(_nearest(c))
    if c.get("studio"):
        lines += studio_lines(c, c["studio"])
    if own["lean"] != "long":
        lines.append(f"Shorts ad money from 1 Feb needs 1 crore Shorts views in 90 days, even inside YPP: you have "
                     f"{plain(c['shorts_now'])} ({_pct(c['shorts_now'], SHORTS_POOL)}).")
    return lines


def _nearest(c: dict) -> str:
    today = c["today"]
    n_up = sum(c["uploads"].values())
    days = []
    if today <= LAST_A and c["a"]["day"] is not None and c["a"]["day"] <= LAST_A:
        days.append((c["a"]["day"], "A"))
    if c["b"]["day"] is not None:
        days.append((max(c["b"]["day"], NEW_BAR_FROM), "B"))
    if c["c"]["day"] is not None:
        days.append((c["c"]["day"], "C" + ("" if n_up >= C["uploads"] else " (with the uploads)")))
    if not days:
        return "Nearest: no bar within 3 years at this pace."
    d, name = min(days)
    return f"Nearest: {name}, {_about(d, today)}."


# --- Studio's own figure (/studio), once a week -------------------------------------------------------------------
# Studio's Earn page is the judge of the bars. Vidur's count comes from the Analytics API and can differ a little, so
# once a week he types what the Earn page shows; the tracker then shows the gap and, when Vidur reads high, the number
# to aim for on Vidur's count.

STUDIO_KEEP = 12                  # entries kept per channel
STUDIO_STALE_DAYS = 7
_MULT = {"k": 1e3, "thousand": 1e3, "hazaar": 1e3, "lakh": 1e5, "lac": 1e5, "l": 1e5, "m": 1e6, "million": 1e6,
         "crore": 1e7, "cr": 1e7}
_NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?)(?:\s*(thousand|hazaar|lakh|lac|crore|cr|million|k|l|m)\b)?"
                  r"(?:\s*(hours?|hrs?|h|ghante|shorts?|views?)\b)?", re.I)


def parse_studio(text: str, lean: str) -> dict:
    """"812" / "812 hours" / "12 lakh shorts" / "812h 1.2m shorts" -> {"hours": 812.0, "shorts": 1200000.0}.
    A bare number is the channel's own road (hours for a long-video channel, Shorts views for a Shorts channel), and
    Shorts views when it is 1 lakh or more."""
    got = {}
    for num, mult, word in _NUM.findall(text or ""):
        value = float(num.replace(",", "")) * _MULT.get(mult.lower(), 1)
        kind = ("hours" if word.lower().startswith(("h", "g")) else "shorts" if word or value >= 100_000 else
                "hours" if lean == "long" else "shorts")
        got[kind] = value
    return got


def save_studio(settings, conn, own: dict, text: str, now: int | None = None) -> str:
    """/studio <channel> <number>: keeps Studio's figure next to Vidur's own count for that day."""
    now = int(now or time.time())
    got = parse_studio(text, own["lean"])
    if not got:
        return (f"Send what Studio's Earn page shows, like this: /studio {own['niche']} 812 hours, or "
                f"/studio {own['niche']} 12 lakh shorts.")
    c = channel(settings, conn, own, now)
    if not c["have"]:
        return f"Vidur has no private numbers for {own['name']} yet, so there is nothing to compare."
    entry = {"day": c["today"].isoformat(), "at": now, "vidur_hours": round(c["hours_now"], 1),
             "vidur_shorts": int(c["shorts_now"]), **{k: v for k, v in got.items()}}
    saved = db.get_meta(conn, "studio", {}) or {}
    saved[own["slug"]] = (saved.get(own["slug"], []) + [entry])[-STUDIO_KEEP:]
    db.set_meta(conn, "studio", saved)
    conn.commit()
    return f"Saved for {own['name']}.\n" + "\n".join(studio_lines(c, entry))


def _studio_last(conn, own: dict) -> dict | None:
    got = (db.get_meta(conn, "studio", {}) or {}).get(own["slug"]) or []
    return got[-1] if got else None


def studio_lines(c: dict, e: dict) -> list[str]:
    """The gap between Studio and Vidur on the day he gave Studio's figure, and what that means for the bar."""
    today = c["today"]
    bar = A if today <= LAST_A else B
    day = dt.date.fromisoformat(e["day"])
    out = []
    for kind, mine, word, field in (("hours", "vidur_hours", "hours", "hours"),
                                    ("shorts", "vidur_shorts", "Shorts views", "shorts_views")):
        studio = e.get(kind)
        if studio is None:
            continue
        line = f"Studio check ({day:%a} {day.day} {day:%b}): Studio {round(studio):,} {word}, Vidur {round(e[mine]):,}"
        if not studio:
            out.append(line + ".")
            continue
        gap = 100 * (e[mine] - studio) / studio
        if abs(gap) < 0.5:
            line += " → they match."
        elif gap > 0:
            aim = math.ceil(bar[field] * e[mine] / studio / 10) * 10
            line += (f" → Vidur reads {gap:.1f}% high. Safety margin: aim for {aim:,} on Vidur's count "
                     f"({bar[field]:,} on Studio's).")
        else:
            line += f" → Vidur reads {-gap:.1f}% low, so its dates are on the careful side."
        out.append(line)
    if out and (today - day).days >= STUDIO_STALE_DAYS:
        out.append(f"That check is {(today - day).days} days old: send this week's with /studio.")
    return out


def studio_missing(settings, conn, now: int) -> list[dict]:
    """His channels with no Studio figure in the last 7 days."""
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    out = []
    for own in settings.channels("own"):
        e = _studio_last(conn, own)
        if e is None or (today - dt.date.fromisoformat(e["day"])).days >= STUDIO_STALE_DAYS:
            out.append(own)
    return out


READY = ["Apply-ready (do these before a bar is met):",
         "• 2-Step Verification on for the Google account of the channels.",
         "• One AdSense for YouTube account, ready to link (one for all your channels).",
         "• Sign the YPP terms in Studio's Earn page the same day a bar is met: YouTube reviews a channel only after "
         "every signup step is done."]


def text(settings, conn, now: int | None = None, channel_only: dict | None = None) -> str:
    now = int(now or time.time())
    chans = [c for c in settings.channels("own") if channel_only is None or c["slug"] == channel_only["slug"]]
    rows = [channel(settings, conn, c, now) for c in chans]
    for r in rows:
        r["studio"] = _studio_last(conn, r["own"]) if r["have"] else None
    newest = max((r["p"]["newest"] for r in rows if r["have"]), default=None)
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    head = f"Vidur · monetise tracker · {today:%a} {today.day} {today:%b}"
    if newest:
        head += f" (Google data up to {newest:%a} {newest.day} {newest:%b})"
    lines = [head, "",
             "YouTube's bars. Watch hours: qualified hours from long videos and streams, last 365 days. Shorts views: "
             "qualified Shorts views, last 90 days."]
    if today <= LAST_A:
        lines.append("A. Ad money, apply by 31 Jan 2027: 1,000 subscribers + 4,000 hours or 1 crore Shorts views.")
    lines += ["B. Ad money from 1 Feb 2027: 1,000 subscribers + 8,000 hours or 2 crore Shorts views.",
              "C. Fan funding and Shopping (no change): 500 subscribers + 3 uploads in 90 days + 3,000 hours or "
              "30 lakh Shorts views.",
              f"Pace = the daily average of the last {PACE_DAYS} days; old hours keep leaving the window. Every date "
              "is a guess, not a promise: one viral video moves it."]
    for n, r in enumerate(rows, 1):
        lines += [""] + [f"{n}. {x}" if i == 0 else x for i, x in enumerate(channel_text(settings, r))]
    if any(r["have"] and not r["own"].get("ypp") for r in rows):
        lines += [""] + READY
    if any(r["have"] and not r["studio"] for r in rows):
        lines += ["", "Studio's Earn page is the judge. Once a week, send what it shows: /studio <channel> <hours or "
                      "Shorts views>, and Vidur shows how far its own count is from Studio's."]
    return "\n".join(lines)
