"""The facts for the morning brief, straight from the database. No AI and no internet.

facts() gathers them; text() lays them out as plain lines. Vidur's voice is added later by the AI,
which gets this text as information to present, never as instructions.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from zoneinfo import ZoneInfo

from . import channels as channels_mod, db
from .score import outliers, stories

DAY = 86400
STALE_HOURS = 3      # a source not read for this long gets a warning in the brief


def facts(settings, conn, pool=None, now: int | None = None) -> dict:
    now = int(now if now is not None else time.time())
    tz = settings.tz
    today = dt.datetime.fromtimestamp(now, tz).date()
    days = settings.get("brief.days")
    top = settings.get("brief.per_section")
    news_hours = settings.get("collect.news.max_age_hours")
    all_channels = channels_mod.all_channels(settings, conn)
    ids = _ids(conn, all_channels)

    out = {"made_at": now, "date": today, "timezone": str(tz), "days": days, "channels": [], "warnings": [],
           "limits": pool.usage_today() if pool is not None else []}

    runs = {r["part"]: r for r in db.last_runs(conn)}
    for part in ("youtube", "news", "trends", "calendar"):
        r = runs.get(part)
        if r is None:
            out["warnings"].append(f"{part}: never collected")
        elif not r["ok"]:
            out["warnings"].append(f"{part}: the last collect failed ({r['note']})")
        elif now - r["started_at"] > STALE_HOURS * 3600:
            out["warnings"].append(f"{part}: last collected {_ago(now - r['started_at'])} ago")
    out["collected_at"] = max((r["started_at"] for r in runs.values() if r["ok"]), default=None)

    releases = [{**r, "days_left": (r["date"] - today).days} for r in settings.releases()]
    releases = [r for r in releases if 0 <= r["days_left"] <= settings.get("brief.releases_days_ahead")]
    trend_rows = conn.execute("SELECT title, published_at, extra FROM items WHERE source = 'trends' AND "
                              "COALESCE(published_at, first_seen) >= ? ORDER BY published_at DESC",
                              (now - DAY,)).fetchall()

    for c in settings.channels("own"):
        cid = ids.get(c["ref"])
        entry = {"name": c["name"], "slug": c["slug"], "niche": c["niche"], "known": cid is not None}
        if cid:
            row = conn.execute("SELECT subscribers, total_views FROM channels WHERE id = ?", (cid,)).fetchone()
            before = conn.execute("SELECT subscribers FROM channel_stats WHERE channel_id = ? AND day < ? "
                                  "ORDER BY day DESC LIMIT 1", (cid, today.isoformat())).fetchone()
            entry["subscribers"] = row["subscribers"]
            entry["subscribers_change"] = (row["subscribers"] - before["subscribers"]
                                           if before and row["subscribers"] is not None else None)
            entry["last_upload_days"] = {kind: _days_since_last(conn, cid, kind, now) for kind in ("long", "short")}
            entry["normal"] = {kind: outliers.normal_info(conn, cid, kind, now) for kind in ("long", "short")}
            entry["uploads"] = outliers.recent(conn, cid, now, days)[:top]
        followed = [ids[w["ref"]] for w in all_channels if w["follows"] == c["slug"] and w["ref"] in ids]
        entry["standouts"] = outliers.standouts(conn, followed, now, days, settings.get("brief.outlier_score"))[:top]

        rows = conn.execute("SELECT title, publisher, published_at, url FROM items WHERE source = 'news' AND "
                            "topic = ? AND COALESCE(published_at, first_seen) >= ?",
                            (c["slug"], now - news_hours * 3600)).fetchall()
        searched = frozenset().union(*(stories.words(n["q"]) for n in c["news"])) if c["news"] else frozenset()
        entry["news"] = stories.fold([dict(r) for r in rows], searched)[:top]

        coming = [r for r in releases if not r["niche"] or r["niche"] == c["niche"]]
        entry["coming"] = [{"title": r["title"], "date": r["date"], "days_left": r["days_left"]} for r in coming]
        if "anime" in c["calendars"]:
            entry["airing"] = _airing(conn, now, settings.get("collect.anime.days_ahead"), tz, top)

        # A trend counts for this channel when it shares words with one of its searches or coming releases.
        phrases = [stories.words(n["q"]) for n in c["news"]] + [stories.words(r["title"]) for r in coming]
        entry["trends"] = []
        for t in trend_rows:
            w = stories.words(t["title"])
            if any(p and len(w & p) >= min(2, len(p)) for p in phrases):
                entry["trends"].append({"title": t["title"],
                                        "traffic": json.loads(t["extra"] or "{}").get("traffic")})
        out["channels"].append(entry)
    return out


def _ids(conn, channels: list[dict]) -> dict[str, str]:
    """Each channel's reference from the settings (an id or a handle) -> its id in the database."""
    out = {}
    for c in channels:
        row = conn.execute("SELECT id FROM channels WHERE id = ? OR handle = ?", (c["ref"], c["ref"])).fetchone()
        if row:
            out[c["ref"]] = row["id"]
    return out


def _days_since_last(conn, channel_id: str, kind: str, now: int) -> float | None:
    row = conn.execute("SELECT MAX(published_at) FROM videos WHERE channel_id = ? AND kind = ? AND status IS NULL "
                       "AND ignored = 0",
                       (channel_id, kind)).fetchone()
    return round((now - row[0]) / DAY, 1) if row[0] else None


def _airing(conn, now: int, days_ahead: int, tz, top: int) -> list[dict]:
    rows = conn.execute("SELECT title, happens_at, extra FROM items WHERE source = 'calendar' AND topic = 'anime' "
                        "AND happens_at BETWEEN ? AND ?", (now, now + days_ahead * DAY)).fetchall()
    rows = sorted(rows, key=lambda r: -(json.loads(r["extra"] or "{}").get("popularity") or 0))[:top]
    return [{"title": r["title"], "when": dt.datetime.fromtimestamp(r["happens_at"], tz)}
            for r in sorted(rows, key=lambda r: r["happens_at"])]


# --- laying it out -------------------------------------------------------------------------------

def _ago(seconds: float) -> str:
    if seconds < 90 * 60:
        return f"{max(1, round(seconds / 60))} min"
    if seconds < 2 * DAY:
        return f"{round(seconds / 3600)} h"
    return f"{round(seconds / DAY)} days"


def _n(number) -> str:
    return "?" if number is None else f"{number:,}"


def _days(d: float | None) -> str:
    if d is None:
        return "never"
    if d < 1:
        return "today"
    if d < 60:
        return f"{round(d)} day{'s' if round(d) != 1 else ''} ago"
    if d < 730:
        return f"about {round(d / 30.4)} months ago"
    return f"about {round(d / 365.25)} years ago"


def _video(v: dict, with_channel: bool) -> str:
    kind = {"long": "long video", "short": "Short", "live": "live stream"}[v["kind"]]
    if v["score"] is not None:
        score = f"{v['score']}x normal" + (" (a mixed normal)" if v.get("mixed") else "")
    elif v["base"] < outliers.MIN_BASE:
        score = "channel too new to compare"
    else:
        score = "no normal yet"
    age = "today" if v["age_days"] < 1 else f"{round(v['age_days'])} d old"
    line = f"\"{v['title']}\" · {kind} · {_n(v['views'])} views · {score} · {age}"
    if v.get("speed"):
        line += f" · +{_n(round(v['speed']))}/hour"
    return (f"{v['channel']}: " if with_channel else "") + line


def text(f: dict) -> str:
    """The facts as plain lines, short enough for a chat message."""
    made = dt.datetime.fromtimestamp(f["made_at"], ZoneInfo(f["timezone"]))
    lines = [f"BRIEF DATA · {made:%a %d %b %Y, %H:%M}"]
    if f.get("collected_at"):
        lines.append(f"Last collected {_ago(f['made_at'] - f['collected_at'])} ago.")
    for w in f["warnings"]:
        lines.append(f"Warning: {w}")

    for c in f["channels"]:
        lines += ["", f"== {c['name']} ({c['niche']}) =="]
        if not c["known"]:
            lines.append("Not collected yet.")
        else:
            change = c["subscribers_change"]
            subs = f"Subscribers {_n(c['subscribers'])}"
            if change:
                subs += f" ({'+' if change > 0 else ''}{change:,} since the last count)"
            last = c["last_upload_days"]
            lines.append(f"{subs}. Last long video: {_days(last['long'])}. Last Short: {_days(last['short'])}.")
            normal = [f"{label} {_n(round(n['median']))} (from {n['base']} videos"
                      + (", some from before 24 Aug 2026" if n["mixed"] else "") + ")" for label, n in
                      (("long", c["normal"]["long"]), ("Shorts", c["normal"]["short"])) if n["median"] is not None]
            if normal:
                lines.append("Normal views: " + ", ".join(normal) + ".")
            if any(n["mixed"] for n in c["normal"].values()):
                lines.append("A mixed normal: since 24 Aug 2026 YouTube counts views from the first frame, so older "
                             "videos' counts run lower. It settles once there are 5 newer videos.")
            lines.append(f"Your uploads, last {f['days']} days:" + ("" if c["uploads"] else " none."))
            lines += [f"  {i}. {_video(v, False)}" for i, v in enumerate(c["uploads"], 1)]
        lines.append(f"Beating their normal on channels you follow, last {f['days']} days:"
                     + ("" if c["standouts"] else " nothing."))
        lines += [f"  {i}. {_video(v, True)}" for i, v in enumerate(c["standouts"], 1)]
        lines.append("News:" + ("" if c["news"] else " nothing new."))
        for i, s in enumerate(c["news"], 1):
            outlets = f"{s['outlets']} outlets" if s["outlets"] > 1 else "1 outlet"
            age = f" · {_ago(f['made_at'] - s['newest'])} ago" if s["newest"] else ""
            lines.append(f"  {i}. {s['title']} · {outlets}{age}")
        if c["coming"]:
            lines.append("Coming up:")
            for r in c["coming"]:
                left = "today" if r["days_left"] == 0 else f"in {r['days_left']} day{'s' if r['days_left'] != 1 else ''}"
                lines.append(f"  - {r['title']} · {r['date']:%d %b} ({left})")
        if c.get("airing"):
            lines.append("Most-followed anime episodes this week:")
            lines += [f"  - {a['title']} · {a['when']:%a %d %b}" for a in c["airing"]]
        if c["trends"]:
            lines.append("Trending searches that touch this channel: "
                         + "; ".join(t["title"] + (f" ({t['traffic']})" if t["traffic"] else "") for t in c["trends"]))

    if f["limits"]:
        lines += ["", "Free limits used today:"]
        for u in f["limits"]:
            if u["service"] == "youtube":
                used, cap, unit = u["units"], u["units_cap"], "points"
            else:
                used, cap, unit = u["calls"], u["calls_cap"], "calls"
            lines.append(f"  - {u['service']}: {_n(used)} {unit}" + (f" of {_n(cap)}" if cap else "")
                         + (f", {u['resting']} of {u['keys']} keys resting" if u["resting"] else ""))
    return "\n".join(lines)
