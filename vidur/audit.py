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
            f"28 din mein {up['long']:.0f} long aur {up['short']:.0f} Shorts aaye"
            + (f" (aur {up['live']:.0f} live)" if up["live"] else "") + f"; plan {plan['long']} long aur "
            f"{plan['short']} Shorts ka hai",
            "Sabse pehle upload: is hafte ke plan ke saare videos daalo. Itne kam upload pe baaki koi sudhaar dikhega "
            "hi nahi, aur YouTube ko tumhara naya video dikhane ka mauka hi nahi milta.")
    if not f.get("have"):
        add("numbers", "Tumhare numbers", "no data", "is channel ke private numbers abhi nahi aaye", "")
        return out
    if f["shown"] >= CTR_MIN_SHOWN and f["ctr"] is not None:
        add("ctr", "Thumbnail click", "fix" if f["ctr"] < CTR_BAR else "ok",
            f"long videos ke thumbnail {plain(f['shown'])} baar dikhe, {f['ctr']}% ne click kiya (bar {CTR_BAR}%)",
            "Thumbnail aur title pe kaam: har title /titlecheck se guzaaro; thumbnail pe 3 ya kam bade shabd, ek saaf "
            "chehra ya cheez, title ka dohraav nahi.")
    else:
        add("ctr", "Thumbnail click", "no data",
            f"long videos ke thumbnail sirf {plain(f['shown'])} baar dikhe: judge karne ko kam", "")
    for kind, bar, name, fix in (
            ("long", STAY_LONG_BAR, "Long video mein rukna",
             "Shuru ke 30 second: seedha hook, koi intro ya subscribe pitch nahi; title ka wada jaldi dikhao, "
             "phir har 1-2 minute mein ek naya sawaal ya reveal."),
            ("short", STAY_SHORT_BAR, "Short mein rukna",
             "Shorts ki pehli 2 second: pehle frame mein hi sabse badi baat, aur end aisa jo wapas shuru se jud jaaye.")):
        s = f["stay"][kind]
        need = 3 if kind == "long" else 5
        if s["pct"] is None or s["videos"] < need:
            add(f"stay_{kind}", name, "no data", f"28 din mein sirf {s['videos']} {kind} video ke numbers", "")
        else:
            add(f"stay_{kind}", name, "fix" if s["pct"] < bar else "ok",
                f"aam viewer {s['pct']}% dekhta hai ({s['videos']} videos; bar {bar}%)", fix)
    if f["views"] >= 1000 and f["subs_per_1000"] is not None:
        add("subs", "Subscribe", "fix" if f["subs_per_1000"] < SUBS_BAR else "ok",
            f"har 1,000 views pe {f['subs_per_1000']} naye subscribers (bar {SUBS_BAR})",
            "Log dekhte hain par subscribe nahi karte: series banao (part 2 ka wada), end mein agla video dikhao, "
            "aur ek hi tarah ke topic pe tikke raho taaki channel ka matlab saaf ho.")
    else:
        add("subs", "Subscribe", "no data", f"28 din mein {plain(f['views'])} views: judge karne ko kam", "")
    add("losing", "Subscribers", "fix" if f["lost"] > f["gained"] else "ok",
        f"28 din mein +{plain(f['gained'])} aur -{plain(f['lost'])}",
        "Subscribers ghat rahe hain: jis content pe log jude the, woh wapas lao, aur upload ka gap kam karo.")
    return out


def one_fix(f: dict, rows: list[dict]) -> dict:
    """The first rule that fires; when none does, keep doing what worked best."""
    fired = next((r for r in rows if r["state"] == "fix"), None)
    if fired:
        return fired
    best = f.get("best")
    keep = (f"Sab bars ke upar hai. Jo sabse achha chala (\"{best['title'][:70]}\", apne normal se {best['score']}x), "
            "usi topic ya format pe ek aur banao." if best else "Sab bars ke upar hai: isi raftaar se chalte raho.")
    return {"key": "keep", "name": "Jo chala, wahi aur", "state": "fix", "seen": "", "fix": keep}


def audit(settings, conn, own: dict, now: int | None = None) -> dict:
    f = facts(settings, conn, own, now)
    rows = checks(f)
    return {"facts": f, "checks": rows, "fix": one_fix(f, rows)}


def text(settings, conn, now: int | None = None, channel: dict | None = None) -> str:
    """The /audit reply: each channel's numbers, its ONE fix, then every check."""
    out = ["Vidur · channel audit (28 din)"]
    for own in [channel] if channel else settings.channels("own"):
        a = audit(settings, conn, own, now)
        f = a["facts"]
        out += ["", own["name"].upper()]
        if f.get("have"):
            change = (f" (pichhle 28 din: {plain(f['views_before'])})" if f["views_before"] else "")
            out.append(f"Google ke numbers {dt.date.fromisoformat(f['newest']):%d %b} tak: {plain(f['views'])} views"
                       f"{change}, {f['hours']} watch hours (long + live), subscribers +{plain(f['gained'])} "
                       f"-{plain(f['lost'])}.")
            if f["sources"]:
                out.append("Views kahan se: " + ", ".join(f"{s['name']} {s['share']}%" for s in f["sources"]) + ".")
        if f.get("best"):
            b = f["best"]
            out.append(f"Sabse achha: {b['title'][:70]} · apne normal se {b['score']}x")
        if f.get("worst"):
            w = f["worst"]
            out.append(f"Sabse kamzor: {w['title'][:70]} · apne normal se {w['score']}x")
        out += [f"EK FIX: {a['fix']['name']}. {a['fix']['fix']}"]
        out += [f"{'✗' if r['state'] == 'fix' else '✓' if r['state'] == 'ok' else '·'} {r['name']}: {r['seen']}"
                for r in a["checks"]]
    out += ["", "Ye bars rules of thumb hain, tumhare channels pe test nahi hue. Pehla ✗ hi fix hai; baaki baad mein."]
    return "\n".join(out)
