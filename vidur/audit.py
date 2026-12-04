"""The channel audit: one channel's last 28 days, checked against fixed rules in a fixed order, ending in ONE fix.

Plain code, no AI. The numbers come from the owner's private numbers (read-only) and the videos Vidur reads.
The rules are rules of thumb (the bars below), not tested on his channels: the reply says so. The first rule
that fires is the fix; the others are still shown, so nothing is hidden.

Order: are enough videos going up? Do people click? Do they stay (long videos, then Shorts)? Do they subscribe?
Is the channel losing subscribers? Upload comes first because nothing else can show while too little goes up.
"""
from __future__ import annotations

import datetime as dt
import time

from . import channels as channels_mod
from .score import outliers
from .settings import parse_range
from .words import plain

DAY = 86400
WINDOW = 28
CTR_BAR = 4.0             # % of thumbnail impressions clicked, long videos
CTR_MIN_SHOWN = 2000      # impressions needed before the click rate is judged
STAY_LONG_BAR = 35        # % of a long video the usual viewer watches
STAY_SHORT_BAR = 70       # % of a Short (a looped Short can pass 100%)
SUBS_BAR = 2.0            # subscribers gained per 1,000 views
SOURCE_NAMES = {"yt_search": "YouTube search", "shorts": "Shorts feed", "subscriber": "subscribers",
                "related_video": "suggested videos", "yt_other_page": "other YouTube pages", "ext_url": "outside links",
                "yt_channel": "your channel page", "playlist": "playlists", "no_link_other": "direct or unknown",
                "notification": "notifications", "hashtags": "hashtags", "end_screen": "end screens",
                "sound_page": "sound pages", "annotation": "cards"}


def _sum(conn, sql, args) -> float:
    return conn.execute(sql, args).fetchone()[0] or 0


def facts(settings, conn, own: dict, now: int | None = None) -> dict:
    """Everything the rules look at, for one of his channels."""
    now = int(now if now is not None else time.time())
    cid = channels_mod.ids(conn, [own]).get(own["ref"])
    f = {"own": own, "id": cid, "have": False}
    if not cid:
        return f
    shorts_hi = (parse_range(settings.get("content.ideas_per_week.shorts")) or (0, 0))[1]
    long_lo = (parse_range(settings.get("content.ideas_per_week.long")) or (0, 0))[0]
    weeks = WINDOW / 7
    up = {k: _sum(conn, "SELECT COUNT(*) FROM videos WHERE channel_id = ? AND kind = ? AND status IS NULL AND "
                        "ignored = 0 AND published_at > ? AND published_at <= ?", (cid, k, now - WINDOW * DAY, now))
          for k in ("long", "short", "live")}
    f.update({"uploads": up, "plan": {"long": round(long_lo * weeks), "short": round(shorts_hi * weeks)}})
    recent = [v for v in outliers.recent(conn, cid, now, WINDOW) if v["score"] is not None and v["kind"] != "live"]
    f["best"] = max(recent, key=lambda v: v["score"]) if recent else None
    f["worst"] = min(recent, key=lambda v: v["score"]) if len(recent) > 1 else None
    newest = conn.execute("SELECT MAX(day) FROM own_daily WHERE channel_id = ?", (cid,)).fetchone()[0]
    if not newest:
        return f
    end = dt.date.fromisoformat(newest)
    start, before = (end - dt.timedelta(days=WINDOW - 1)).isoformat(), (end - dt.timedelta(days=2 * WINDOW - 1)).isoformat()
    views = _sum(conn, "SELECT SUM(views) FROM own_daily WHERE channel_id = ? AND day >= ?", (cid, start))
    views_before = _sum(conn, "SELECT SUM(views) FROM own_daily WHERE channel_id = ? AND day >= ? AND day < ?",
                        (cid, before, start))
    minutes = _sum(conn, "SELECT SUM(minutes) FROM own_daily WHERE channel_id = ? AND day >= ? AND content IN "
                         "('long', 'live')", (cid, start))
    gained = _sum(conn, "SELECT SUM(gained) FROM own_subs WHERE channel_id = ? AND day >= ?", (cid, start))
    lost = _sum(conn, "SELECT SUM(lost) FROM own_subs WHERE channel_id = ? AND day >= ?", (cid, start))
    sources = conn.execute("SELECT source, SUM(views) AS views FROM own_traffic WHERE channel_id = ? AND day >= ? "
                           "GROUP BY source ORDER BY views DESC LIMIT 4", (cid, start)).fetchall()
    total_src = _sum(conn, "SELECT SUM(views) FROM own_traffic WHERE channel_id = ? AND day >= ?", (cid, start))
    reach_end = conn.execute("SELECT MAX(day) FROM own_reach WHERE channel_id = ?", (cid,)).fetchone()[0]
    shown = clicks = 0
    if reach_end:
        r_start = (dt.date.fromisoformat(reach_end) - dt.timedelta(days=WINDOW - 1)).isoformat()
        row = conn.execute("SELECT SUM(r.impressions), SUM(r.clicks) FROM own_reach r JOIN videos v ON v.id = r.video_id "
                           "WHERE r.channel_id = ? AND r.day >= ? AND v.kind = 'long'", (cid, r_start)).fetchone()
        shown, clicks = row[0] or 0, row[1] or 0
    stay = {}
    for kind in ("long", "short"):
        row = conn.execute("SELECT SUM(s.avg_view_pct * s.views), SUM(s.views), COUNT(*) FROM own_video_stats s "
                           "JOIN videos v ON v.id = s.video_id WHERE s.channel_id = ? AND s.period = '28d' AND "
                           "v.kind = ? AND s.views > 0", (cid, kind)).fetchone()
        stay[kind] = {"pct": round(row[0] / row[1]) if row[1] else None, "videos": row[2] or 0}
    f.update({
        "have": True, "newest": newest, "views": int(views), "views_before": int(views_before),
        "hours": round(minutes / 60, 1), "gained": int(gained), "lost": int(lost),
        "subs_per_1000": round(1000 * gained / views, 1) if views else None,
        "sources": [{"name": SOURCE_NAMES.get(r["source"], r["source"]), "share": round(100 * r["views"] / total_src)}
                    for r in sources if total_src],
        "shown": int(shown), "ctr": round(100 * clicks / shown, 1) if shown else None, "stay": stay})
    return f


def checks(f: dict) -> list[dict]:
    """Each rule, in order: {"key", "name", "state": "fix" | "ok" | "no data", "seen", "fix"}."""
    out = []

    def add(key, name, state, seen, fix):
        out.append({"key": key, "name": name, "state": state, "seen": seen, "fix": fix})
    up, plan = f.get("uploads"), f.get("plan")
    if up is not None:
        low = up["long"] < plan["long"] / 2 or up["short"] < plan["short"] / 2
        add("uploads", "Upload", "fix" if low else "ok",
            f"in 28 days: {up['long']:.0f} long and {up['short']:.0f} Shorts"
            + (f" (and {up['live']:.0f} live)" if up["live"] else "") + f"; the plan is {plan['long']} long and "
            f"{plan['short']} Shorts",
            "Upload first: post every video in this week's plan. With this few uploads no other fix can show, and "
            "YouTube gets no chance to show your new videos.")
    if not f.get("have"):
        add("numbers", "Your numbers", "no data", "this channel's private numbers have not come in yet", "")
        return out
    if f["shown"] >= CTR_MIN_SHOWN and f["ctr"] is not None:
        add("ctr", "Thumbnail click", "fix" if f["ctr"] < CTR_BAR else "ok",
            f"long-video thumbnails were shown {plain(f['shown'])} times, {f['ctr']}% clicked (bar {CTR_BAR}%)",
            "Work on thumbnails and titles: run every title through /titlecheck; 3 or fewer big words on the "
            "thumbnail, one clear face or object, and don't repeat the title.")
    else:
        add("ctr", "Thumbnail click", "no data",
            f"long-video thumbnails were shown only {plain(f['shown'])} times: too few to judge", "")
    for kind, bar, name, fix in (
            ("long", STAY_LONG_BAR, "Viewers staying on long videos",
             "The first 30 seconds: go straight to the hook, no intro or subscribe pitch; deliver the title's promise "
             "early, then a new question or reveal every 1-2 minutes."),
            ("short", STAY_SHORT_BAR, "Viewers staying on Shorts",
             "The first 2 seconds of a Short: the biggest point in the very first frame, and an ending that loops "
             "back to the start.")):
        s = f["stay"][kind]
        need = 3 if kind == "long" else 5
        if s["pct"] is None or s["videos"] < need:
            add(f"stay_{kind}", name, "no data",
                f"numbers for only {s['videos']} {kind} video{'' if s['videos'] == 1 else 's'} in 28 days", "")
        else:
            add(f"stay_{kind}", name, "fix" if s["pct"] < bar else "ok",
                f"the typical viewer watches {s['pct']}% ({s['videos']} videos; bar {bar}%)", fix)
    if f["views"] >= 1000 and f["subs_per_1000"] is not None:
        add("subs", "Subscribe", "fix" if f["subs_per_1000"] < SUBS_BAR else "ok",
            f"{f['subs_per_1000']} new subscribers per 1,000 views (bar {SUBS_BAR})",
            "People watch but don't subscribe: make series (promise a part 2), show the next video at the end, "
            "and stick to one kind of topic so it is clear what the channel is about.")
    else:
        add("subs", "Subscribe", "no data", f"{plain(f['views'])} views in 28 days: too few to judge", "")
    add("losing", "Subscribers", "fix" if f["lost"] > f["gained"] else "ok",
        f"+{plain(f['gained'])} and -{plain(f['lost'])} in 28 days",
        "You are losing subscribers: bring back the content people subscribed for, and shorten the gaps between "
        "uploads.")
    return out


def one_fix(f: dict, rows: list[dict]) -> dict:
    """The first rule that fires; when none does, keep doing what worked best."""
    fired = next((r for r in rows if r["state"] == "fix"), None)
    if fired:
        return fired
    best = f.get("best")
    keep = (f"Everything is above the bars. Make one more on the topic or format that did best "
            f"(\"{best['title'][:70]}\", {best['score']}x your normal)." if best
            else "Everything is above the bars: keep going at this pace.")
    return {"key": "keep", "name": "More of what worked", "state": "fix", "seen": "", "fix": keep}


def audit(settings, conn, own: dict, now: int | None = None) -> dict:
    f = facts(settings, conn, own, now)
    rows = checks(f)
    return {"facts": f, "checks": rows, "fix": one_fix(f, rows)}


def text(settings, conn, now: int | None = None, channel: dict | None = None) -> str:
    """The /audit reply: each channel's numbers, its ONE fix, then every check."""
    out = ["Vidur · channel audit (28 days)"]
    for own in [channel] if channel else settings.channels("own"):
        a = audit(settings, conn, own, now)
        f = a["facts"]
        out += ["", own["name"].upper()]
        if f.get("have"):
            change = (f" (previous 28 days: {plain(f['views_before'])})" if f["views_before"] else "")
            out.append(f"Google's numbers up to {dt.date.fromisoformat(f['newest']):%d %b}: {plain(f['views'])} views"
                       f"{change}, {f['hours']} watch hours (long + live), subscribers +{plain(f['gained'])} "
                       f"-{plain(f['lost'])}.")
            if f["sources"]:
                out.append("Where views come from: "
                           + ", ".join(f"{s['name']} {s['share']}%" for s in f["sources"]) + ".")
        if f.get("best"):
            b = f["best"]
            out.append(f"Best: {b['title'][:70]} · {b['score']}x your normal")
        if f.get("worst"):
            w = f["worst"]
            out.append(f"Weakest: {w['title'][:70]} · {w['score']}x your normal")
        out += [f"ONE FIX: {a['fix']['name']}. {a['fix']['fix']}"]
        out += [f"{'✗' if r['state'] == 'fix' else '✓' if r['state'] == 'ok' else '·'} {r['name']}: {r['seen']}"
                for r in a["checks"]]
    out += ["", "These bars are rules of thumb, not tested on your channels. The first ✗ is the fix; the rest can "
                "wait."]
    return "\n".join(out)
