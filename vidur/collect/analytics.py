"""The owner's own private numbers, read through the read-only YouTube connection.

Per connected channel, by day: views, watch time and how long people stay (split into long videos,
live streams and Shorts), subscribers gained and lost, and where viewers came from. Per video: watch
time and how much of it people watch, for the last 28 and 365 days.

Google's numbers arrive two to three days late and are corrected afterwards, so every run reads the
last ten days again. Thumbnail impressions and click rate come only through Google's bulk reports
(a daily file): the job for those is switched on here, and its files are read when they exist.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import time
import urllib.parse

from .. import channels as channels_mod, connections, db, net
from ..keys import scrub

REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"
REPORTING = "https://youtubereporting.googleapis.com/v1/"
FIRST_DAYS = 400          # the first read goes this far back, to cover "the last 365 days"
AGAIN_DAYS = 10           # every later read repeats this many days: Google corrects recent days
CHUNK_DAYS = 30           # days asked for in one call
DAILY = "views,engagedViews,estimatedMinutesWatched,averageViewDuration,likes,comments,shares"
CONTENT = {"shorts": "shorts", "videoondemand": "long", "livestream": "live", "story": "story"}

# YouTube's bars for earning (YouTube Help, read 2 Dec 2026, checked again 6 Dec 2026). Shown next to the numbers, never
# used to decide anything. Channels that apply from 1 Feb 2027 need the higher ad money bar; the first level (fan
# funding, Shopping) does not change. YouTube calls the hours and views "qualified" (until Aug 2026: "valid public").
NEW_BAR_FROM = dt.date(2027, 2, 1)
BARS = {"first level": {"subscribers": 500, "hours": 3000, "shorts_views": 3_000_000, "uploads": 3},
        "ad money": {"subscribers": 1000, "hours": 4000, "shorts_views": 10_000_000},
        "ad money from 1 Feb 2027": {"subscribers": 1000, "hours": 8000, "shorts_views": 20_000_000}}
BAR_NAMES = {"first level": "first level (fan funding)", "ad money": "ad money (apply by 31 Jan 2027)",
             "ad money from 1 Feb 2027": "ad money from 1 Feb 2027"}
# From 1 Feb 2027, for channels already in YPP: Shorts ad money needs 1 crore qualified Shorts views in 90 days (a
# channel short of it stays in YPP), and the "active channel" rule: 1,000 hours in 365 days, or 10 lakh Shorts views in
# 90 days, or 2 long videos or 5 Shorts uploaded in 90 days. The new terms must be accepted in Studio by 31 Jan 2027.
SHORTS_POOL = 10_000_000
ACTIVE = {"hours": 1000, "shorts_views": 1_000_000, "long": 2, "shorts": 5}


def ad_bar(day: dt.date) -> dict:
    """The ad money bar for a channel that applies on `day`."""
    return BARS["ad money from 1 Feb 2027" if day >= NEW_BAR_FROM else "ad money"]


class BadQuery(Exception):
    """Google refused this combination of numbers. The caller tries a simpler one."""


def _get(url: str, token: str, **params):
    r = net.get(url + ("?" + urllib.parse.urlencode(params) if params else ""), {"Authorization": f"Bearer {token}"})
    if r.status == 200:
        return r
    reason = connections._reason(r)
    if r.status == 401:
        raise connections.NotConnected("Google no longer accepts this sign-in. Connect again: "
                                       "python -m vidur connect youtube")
    if r.status == 400:
        raise BadQuery(reason)
    raise net.NetError(f"YouTube's numbers: {reason}")


def query(token: str, start: dt.date, end: dt.date, metrics: str, dimensions: str | None = None,
          sort: str | None = None, max_results: int | None = None, filters: str | None = None) -> list[dict]:
    """One report for the signed-in channel. Each row comes back as {column name: value}."""
    params = {"ids": "channel==MINE", "startDate": start.isoformat(), "endDate": end.isoformat(), "metrics": metrics}
    if dimensions:
        params["dimensions"] = dimensions
    if filters:
        params["filters"] = filters
    if sort:
        params["sort"] = sort
    if max_results:
        params["maxResults"] = max_results
    data = _get(REPORTS, token, **params).json()
    names = [h["name"] for h in data.get("columnHeaders") or []]
    return [dict(zip(names, row)) for row in data.get("rows") or []]


def _spans(start: dt.date, end: dt.date):
    while start <= end:
        stop = min(end, start + dt.timedelta(days=CHUNK_DAYS - 1))
        yield start, stop
        start = stop + dt.timedelta(days=1)


def read_channel(conn, token: str, channel_id: str, today: dt.date) -> dict:
    """Read one channel's numbers into the database. Returns {"days", "videos", "notes"}."""
    notes = []
    newest = conn.execute("SELECT MAX(day) FROM own_daily WHERE channel_id = ?", (channel_id,)).fetchone()[0]
    start = (dt.date.fromisoformat(newest) - dt.timedelta(days=AGAIN_DAYS) if newest
             else today - dt.timedelta(days=FIRST_DAYS))
    days = set()
    daily, by_source = DAILY, True
    for a, b in _spans(start, today):
        try:
            rows = query(token, a, b, daily, "day,creatorContentType")
        except BadQuery:
            daily = DAILY.replace("engagedViews,", "")          # an older report shape: without engaged views
            notes.append("engaged views were not given")
            rows = query(token, a, b, daily, "day,creatorContentType")
        for r in rows:
            content = CONTENT.get(str(r.get("creatorContentType", "")).lower().replace("_", ""), "other")
            conn.execute("INSERT OR REPLACE INTO own_daily VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (channel_id, r["day"], content, r.get("views"), r.get("engagedViews"),
                          r.get("estimatedMinutesWatched"), r.get("averageViewDuration"), r.get("likes"),
                          r.get("comments"), r.get("shares")))
            days.add(r["day"])
        for r in query(token, a, b, "subscribersGained,subscribersLost,views,estimatedMinutesWatched", "day"):
            conn.execute("INSERT OR REPLACE INTO own_subs VALUES (?, ?, ?, ?, ?, ?)",
                         (channel_id, r["day"], r.get("subscribersGained"), r.get("subscribersLost"), r.get("views"),
                          r.get("estimatedMinutesWatched")))
            days.add(r["day"])
        if by_source:
            try:
                for r in query(token, a, b, "views,estimatedMinutesWatched", "day,insightTrafficSourceType"):
                    conn.execute("INSERT OR REPLACE INTO own_traffic VALUES (?, ?, ?, ?, ?)",
                                 (channel_id, r["day"], str(r.get("insightTrafficSourceType", "")).lower(),
                                  r.get("views"), r.get("estimatedMinutesWatched")))
            except BadQuery:
                by_source = False
                notes.append("where viewers come from was not given by day")
        conn.commit()
    videos = 0
    for period, back in (("28d", 28), ("365d", 365)):
        try:
            rows = query(token, today - dt.timedelta(days=back), today,
                         "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
                         "video", "-estimatedMinutesWatched", 200)
        except BadQuery as e:
            notes.append(f"per-video numbers ({period}) were refused: {e}")
            continue
        conn.execute("DELETE FROM own_video_stats WHERE channel_id = ? AND period = ?", (channel_id, period))
        for r in rows:
            conn.execute("INSERT OR REPLACE INTO own_video_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (channel_id, r["video"], period, today.isoformat(), r.get("views"),
                          r.get("estimatedMinutesWatched"), r.get("averageViewDuration"),
                          r.get("averageViewPercentage"), r.get("subscribersGained")))
        videos = max(videos, len(rows))
    conn.commit()
    return {"days": len(days), "videos": videos, "notes": notes}


# --- impressions and click rate: Google's bulk reports ----------------------------------------------------------

def ensure_reach_job(conn, token: str, channel_id: str) -> str | None:
    """Switch on the daily "reach" file for this channel (once). Returns a note for the owner, or None."""
    key = f"reach_job:{channel_id}"
    if db.get_meta(conn, key):
        return None
    jobs = _get(REPORTING + "jobs", token).json().get("jobs") or []
    job = next((j for j in jobs if "reach" in j.get("reportTypeId", "")), None)
    if job is None:
        types = _get(REPORTING + "reportTypes", token).json().get("reportTypes") or []
        reach = sorted(t["id"] for t in types if "reach" in t.get("id", ""))
        if not reach:
            return "Google offers no reach report (impressions, click rate) for this channel yet"
        r = net.post_json(REPORTING + "jobs", {"reportTypeId": reach[0], "name": "vidur reach"},
                          {"Authorization": f"Bearer {token}"})
        if r.status != 200:
            return f"the reach report could not be switched on: {connections._reason(r)}"
        job = r.json()
    db.set_meta(conn, key, {"id": job["id"], "type": job.get("reportTypeId")})
    conn.commit()
    return "impressions and click rate: the daily file was switched on; Google makes the first one within two days"


def read_reach(conn, token: str, channel_id: str) -> int:
    """Read the reach files Google has made since the last read. Returns the rows saved."""
    job = db.get_meta(conn, f"reach_job:{channel_id}")
    if not job:
        return 0
    seen = set(db.get_meta(conn, f"reach_seen:{channel_id}", []) or [])
    reports = _get(REPORTING + f"jobs/{job['id']}/reports", token).json().get("reports") or []
    saved = 0
    for rep in sorted(reports, key=lambda r: r.get("createTime", "")):
        if rep["id"] in seen or not rep.get("downloadUrl"):
            continue
        saved += save_reach(conn, channel_id, _get(rep["downloadUrl"], token).text)
        seen.add(rep["id"])
    db.set_meta(conn, f"reach_seen:{channel_id}", sorted(seen)[-400:])
    conn.commit()
    return saved


def save_reach(conn, channel_id: str, text: str) -> int:
    """One reach file (a table of rows per day and video, maybe split further) -> impressions and clicks
    per day and video. The click rate of several rows is joined by their impressions.

    Google's docs don't say whether the click rate comes as a share (0 to 1) or a percent. Vidur reads a share; a file
    with any rate above 1 is read as percents, and so is every file after it, with a notice for the health card."""
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        try:
            day = row["date"]
            day = f"{day[:4]}-{day[4:6]}-{day[6:8]}" if len(day) == 8 and day.isdigit() else day
            dt.date.fromisoformat(day)                                   # a broken row is skipped
            shown = int(float(row["video_thumbnail_impressions"]))
            rate = float(row.get("video_thumbnail_impressions_ctr") or 0)
        except (KeyError, ValueError, TypeError):
            continue
        rows.append((day, row.get("video_id") or "", shown, rate))
    percent = db.get_meta(conn, "reach_ctr_unit") == "percent"
    if not percent and any(r[3] > 1 for r in rows):
        percent = True
        db.set_meta(conn, "reach_ctr_unit", "percent")
        db.add_notice(conn, "reach_ctr_percent",
                      f"Google's reach file gives the click rate as a percent (up to {max(r[3] for r in rows):g}), not "
                      "a share. Vidur reads it as a percent from now on; check one video's click rate against Studio.")
    totals: dict[tuple, list] = {}
    for day, video, shown, rate in rows:
        t = totals.setdefault((day, video), [0, 0.0])
        t[0] += shown
        t[1] += shown * (rate / 100 if percent else rate)
    for (day, video), (shown, clicks) in totals.items():
        conn.execute("INSERT OR REPLACE INTO own_reach VALUES (?, ?, ?, ?, ?)", (channel_id, day, video, shown, clicks))
    return len(totals)


# --- the collect's part, and the numbers as text ----------------------------------------------------------------

def collect(settings, conn, home, now: int) -> dict:
    """Every connected channel. Returns {"channels", "days", "problems"}; a channel that isn't connected is skipped."""
    out = {"channels": 0, "days": 0, "problems": []}
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    connected = [s for s in connections.status(settings, conn, home) if s["connected"]]
    if not connected:
        out["note"] = "no channel connected"
    for s in connected:
        try:
            token = connections.access_token(settings, conn, home, s["id"])
            got = read_channel(conn, token, s["id"], today)
            out["channels"] += 1
            out["days"] += got["days"]
            note = ensure_reach_job(conn, token, s["id"])
            read_reach(conn, token, s["id"])
            db.set_meta(conn, f"analytics_notes:{s['id']}", got["notes"] + ([note] if note else []))
        except connections.NotConnected as e:
            out["problems"].append(f"{s['name']}: {e}")
        except (net.NetError, BadQuery, connections.ConnectError) as e:
            out["problems"].append(scrub(f"{s['name']}: {e}"))
        conn.commit()
    return out


def _sum(conn, sql: str, args: tuple) -> float:
    return conn.execute(sql, args).fetchone()[0] or 0


def numbers(settings, conn, home, now: int | None = None) -> list[dict]:
    """Per channel of the owner's: what the connection has read, set against YouTube's bars."""
    now = int(now if now is not None else time.time())
    today = dt.datetime.fromtimestamp(now, settings.tz).date()

    def since(days):
        return (today - dt.timedelta(days=days)).isoformat()
    out = []
    for s in connections.status(settings, conn, home):
        row = {**s, "have": False}
        cid = s["id"]
        if cid and s["newest_day"]:
            subs = conn.execute("SELECT subscribers FROM channels WHERE id = ?", (cid,)).fetchone()
            hours = {c: round(_sum(conn, "SELECT SUM(minutes) FROM own_daily WHERE channel_id = ? AND content = ? "
                                         "AND day > ?", (cid, c, since(365))) / 60, 1) for c in ("long", "live", "shorts")}
            top = conn.execute(
                "SELECT s.video_id, v.title, s.minutes, s.views, s.avg_view_pct FROM own_video_stats s "
                "LEFT JOIN videos v ON v.id = s.video_id WHERE s.channel_id = ? AND s.period = '28d' "
                "ORDER BY s.minutes DESC LIMIT 5", (cid,)).fetchall()
            shown = _sum(conn, "SELECT SUM(impressions) FROM own_reach WHERE channel_id = ? AND day > ?", (cid, since(28)))
            clicks = _sum(conn, "SELECT SUM(clicks) FROM own_reach WHERE channel_id = ? AND day > ?", (cid, since(28)))
            row.update({
                "have": True, "subscribers": subs["subscribers"] if subs else None,
                "first_day": conn.execute("SELECT MIN(day) FROM own_daily WHERE channel_id = ?", (cid,)).fetchone()[0],
                "hours_365": hours, "hours_that_count": round(hours["long"] + hours["live"], 1),
                "shorts_views_90": int(_sum(conn, "SELECT SUM(views) FROM own_daily WHERE channel_id = ? AND "
                                                  "content = 'shorts' AND day > ?", (cid, since(90)))),
                "shorts_engaged_90": int(_sum(conn, "SELECT SUM(engaged_views) FROM own_daily WHERE channel_id = ? "
                                                    "AND content = 'shorts' AND day > ?", (cid, since(90)))),
                "views_28": int(_sum(conn, "SELECT SUM(views) FROM own_daily WHERE channel_id = ? AND day > ?",
                                     (cid, since(28)))),
                "hours_28": round(_sum(conn, "SELECT SUM(minutes) FROM own_daily WHERE channel_id = ? AND day > ?",
                                       (cid, since(28))) / 60, 1),
                "gained_28": int(_sum(conn, "SELECT SUM(gained) FROM own_subs WHERE channel_id = ? AND day > ?",
                                      (cid, since(28)))),
                "lost_28": int(_sum(conn, "SELECT SUM(lost) FROM own_subs WHERE channel_id = ? AND day > ?",
                                    (cid, since(28)))),
                "sources_28": [dict(r) for r in conn.execute(
                    "SELECT source, SUM(views) AS views FROM own_traffic WHERE channel_id = ? AND day > ? "
                    "GROUP BY source ORDER BY views DESC, source LIMIT 5", (cid, since(28)))],
                "top_28": [dict(r) for r in top],
                "impressions_28": int(shown), "click_rate_28": round(100 * clicks / shown, 1) if shown else None,
                "notes": db.get_meta(conn, f"analytics_notes:{cid}", []) or []})
        out.append(row)
    return out


def text(rows: list[dict]) -> str:
    lines = ["YOUR CHANNELS' OWN NUMBERS (read-only, from YouTube; Google's numbers run 2 to 3 days behind)"]
    for r in rows:
        lines += ["", f"== {r['name']} =="]
        if not r["connected"]:
            lines.append("Not connected. Run: python -m vidur connect youtube")
            if not r["have"]:
                continue
        if not r["have"]:
            lines.append("Connected, nothing read yet. Run: python -m vidur collect --only analytics")
            continue
        h = r["hours_365"]
        lines.append(f"Numbers from {r['first_day']} to {r['newest_day']}. Subscribers: {r['subscribers'] or 0:,}.")
        lines.append(f"Watch hours, last 365 days: {r['hours_that_count']:,} from long videos ({h['long']:,}) and live "
                     f"streams ({h['live']:,}). Shorts added {h['shorts']:,} more, which don't count for the bar.")
        lines.append(f"Shorts views, last 90 days: {r['shorts_engaged_90']:,} engaged views, the kind the bar counts "
                     f"(all views: {r['shorts_views_90']:,}).")
        for name, bar in BARS.items():
            lines.append(f"  Bar for {BAR_NAMES[name]}: {bar['subscribers']:,} subscribers ({'reached' if (r['subscribers'] or 0) >= bar['subscribers'] else 'short by ' + format(bar['subscribers'] - (r['subscribers'] or 0), ',')})"
                         f" and {bar['hours']:,} hours (you: {round(100 * r['hours_that_count'] / bar['hours'], 1)}%)"
                         f" or {bar['shorts_views']:,} Shorts views (you: {round(100 * r['shorts_engaged_90'] / bar['shorts_views'], 2)}%).")
        lines.append(f"Last 28 days: {r['views_28']:,} views, {r['hours_28']:,} watch hours, subscribers "
                     f"+{r['gained_28']:,} and -{r['lost_28']:,}.")
        if r["sources_28"]:
            lines.append("Where viewers came from: " + ", ".join(f"{s['source']} {s['views']:,}" for s in r["sources_28"]) + ".")
        if r["impressions_28"]:
            lines.append(f"Thumbnails shown: {r['impressions_28']:,} times; clicked {r['click_rate_28']}% of the time.")
        else:
            lines.append("Thumbnail impressions and click rate: no file from Google yet.")
        if r["top_28"]:
            lines.append("Most watched, last 28 days:")
            lines += [f"  - {(t['title'] or t['video_id'])[:70]} · {round((t['minutes'] or 0) / 60, 1)} hours · "
                      f"{t['views'] or 0:,} views · people watch {round(t['avg_view_pct'] or 0)}% of it" for t in r["top_28"]]
        lines += [f"  Note: {n}" for n in r["notes"]]
    lines += ["", "The Earn page in YouTube Studio is the judge of the bars; it counts \"qualified watch hours\" "
                  "a little differently."]
    return "\n".join(lines)
