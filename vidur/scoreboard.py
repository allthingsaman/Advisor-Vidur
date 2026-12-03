"""The scoreboard (/score): the last 7 full days on each of his channels, his Instagram accounts when connected, and
his GitHub projects. Plain code from his own numbers, no AI.

Per channel: what went up, the views his videos gained (Vidur's own notes of each video, the way the 9 AM report
counts), the subscriber change, Google's 7 days against the 7 before (Google's numbers run 2 to 3 days late), and the
best and the weakest video of the last 10 days against the channel's normal (a video needs 3 days before it is
judged).
"""
from __future__ import annotations

import datetime as dt
import time

from . import channels as channels_mod, db
from .daily import KIND, _subs, _uploads, views_between
from .score import outliers
from .words import cut, plain

DAYS = 7
JUDGE_DAYS = 10            # best and weakest video: from the last this-many days ...
MIN_AGE = 3                # ... once a video is this many days old


def _midnight(day: dt.date, tz) -> int:
    return int(dt.datetime.combine(day, dt.time(0), tz).timestamp())


def _sum(conn, sql: str, args: tuple) -> float:
    return conn.execute(sql, args).fetchone()[0] or 0


def google_week(conn, cid: str) -> dict | None:
    """Google's newest 7 days and the 7 before: views, watch hours (long + live), Shorts engaged views, subscribers."""
    newest = conn.execute("SELECT MAX(day) FROM own_daily WHERE channel_id = ?", (cid,)).fetchone()[0]
    if not newest:
        return None
    end = dt.date.fromisoformat(newest)

    def span(a: int, b: int) -> dict:
        lo, hi = (end - dt.timedelta(days=a)).isoformat(), (end - dt.timedelta(days=b)).isoformat()
        q = "SELECT SUM({}) FROM {} WHERE channel_id = ? AND day >= ? AND day <= ?{}"
        return {"views": int(_sum(conn, q.format("views", "own_daily", ""), (cid, lo, hi))),
                "hours": _sum(conn, q.format("minutes", "own_daily", " AND content IN ('long', 'live')"),
                              (cid, lo, hi)) / 60,
                "shorts": int(_sum(conn, q.format("engaged_views", "own_daily", " AND content = 'shorts'"),
                                   (cid, lo, hi))),
                "gained": int(_sum(conn, q.format("gained", "own_subs", ""), (cid, lo, hi))),
                "lost": int(_sum(conn, q.format("lost", "own_subs", ""), (cid, lo, hi)))}
    return {"from": end - dt.timedelta(days=DAYS - 1), "to": end, "now": span(DAYS - 1, 0),
            "before": span(2 * DAYS - 1, DAYS)}


def channel(settings, conn, own: dict, now: int) -> dict:
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    first = today - dt.timedelta(days=DAYS)
    start, end = _midnight(first, settings.tz), _midnight(today, settings.tz)
    cid = channels_mod.ids(conn, [own]).get(own["ref"])
    out = {"own": own, "id": cid, "from": first, "to": today - dt.timedelta(days=1)}
    if not cid:
        return out
    v = views_between(conn, cid, start, end)
    ran_days = conn.execute("SELECT COUNT(DISTINCT (started_at - ?) / 86400) FROM runs WHERE part = 'youtube' AND "
                            "ok = 1 AND started_at >= ? AND started_at < ?", (start, start, end)).fetchone()[0]
    out["views"] = v["views"] if v["counted"] and v["counted"] * 2 >= v["seen"] and ran_days >= DAYS - 1 else None
    out["uploads"] = _uploads(conn, cid, start, end)
    stats = conn.execute("SELECT day, subscribers FROM channel_stats WHERE channel_id = ? AND day >= ? AND day <= ? "
                         "ORDER BY day", (cid, (first - dt.timedelta(days=1)).isoformat(),
                                          out["to"].isoformat())).fetchall()
    subs = conn.execute("SELECT subscribers FROM channels WHERE id = ?", (cid,)).fetchone()
    out["subs"] = subs["subscribers"] if subs else None
    out["subs_change"] = (stats[-1]["subscribers"] - stats[0]["subscribers"]
                          if len(stats) >= 2 and stats[0]["day"] <= first.isoformat() else None)
    out["google"] = google_week(conn, cid)
    judged = [x for x in outliers.recent(conn, cid, now, JUDGE_DAYS) if x["score"] is not None and
              x["age_days"] >= MIN_AGE]
    if judged:
        out["best"] = max(judged, key=lambda x: x["score"])
        out["worst"] = min(judged, key=lambda x: x["score"]) if len(judged) >= 2 else None
    return out


def _change(a: float, b: float) -> str:
    if not b:
        return ""
    pct = round(100 * (a / b - 1))
    return f" ({'+' if pct >= 0 else ''}{pct}%)"


def _video(x: dict) -> str:
    return (f"\"{cut(x['title'], 60)}\" · {KIND.get(x['kind'], x['kind'])} · {x['score']}x normal · "
            f"https://youtu.be/{x['id']}")


def channel_text(c: dict) -> list[str]:
    own = c["own"]
    lines = [own["name"].upper()]
    if not c.get("id"):
        return lines + ["Is channel ka data abhi nahi hai."]
    ups = c["uploads"]
    kinds = {k: sum(1 for u in ups if u["kind"] == k) for k in ("short", "long", "live")}
    made = ", ".join(f"{n} {'Short' if k == 'short' else k}{'s' if n != 1 and k == 'short' else ''}"
                     for k, n in kinds.items() if n) or "kuch nahi"
    lines.append(f"Upload: {made}.")
    views = (f"{plain(c['views'])} views" if c["views"] is not None
             else "views gine nahi ja sake (Vidur ke paas poore 7 din ki ginti nahi)")
    if c["subs"] is None:
        subs = ""
    elif c["subs"] >= 1000:
        subs = f" · subscribers {_subs(c['subs'])} (bada count YouTube gol karke dikhata hai)"
    else:
        ch = c["subs_change"]
        subs = f" · subscribers {c['subs']:,}" + ("" if ch is None else f" ({'+' if ch >= 0 else ''}{ch} in 7 din)")
    lines.append(f"Vidur ki ginti: {views}{subs}.")
    g = c.get("google")
    if g:
        n, b = g["now"], g["before"]
        lines.append(f"Google ({g['from'].day} {g['from']:%b}–{g['to'].day} {g['to']:%b}): {plain(n['views'])} views"
                     f"{_change(n['views'], b['views'])}, {n['hours']:.1f} watch hours (long + live)"
                     f"{_change(n['hours'], b['hours'])}, {plain(n['shorts'])} Shorts views{_change(n['shorts'], b['shorts'])}"
                     f"; subscribers +{n['gained']} -{n['lost']}. Bracket mein: pichhle 7 din se badlav.")
    if c.get("best"):
        lines.append("Sabse achha: " + _video(c["best"]))
    if c.get("worst"):
        lines.append("Sabse kamzor: " + _video(c["worst"]))
    return lines


def github_text(settings, conn, today: dt.date) -> list[str]:
    user = settings.get("business.github_user") or ""
    if not user:
        return []
    newest = conn.execute("SELECT MAX(day) FROM github_repos").fetchone()[0]
    if not newest:
        return ["GITHUB", "Abhi padha nahi gaya (agla collect padhega)."]
    week_ago = (dt.date.fromisoformat(newest) - dt.timedelta(days=DAYS)).isoformat()
    rows = conn.execute("SELECT repo, stars, forks, release FROM github_repos WHERE day = ? ORDER BY stars DESC, repo",
                        (newest,)).fetchall()
    old = {r["repo"]: r["stars"] for r in conn.execute(
        "SELECT repo, stars FROM github_repos WHERE day = (SELECT MAX(day) FROM github_repos WHERE day <= ?)",
        (week_ago,))}
    stars = sum(r["stars"] or 0 for r in rows)
    then = sum(old.values()) if old else None
    lines = ["GITHUB", f"{len(rows)} public repos, {stars} star{'' if stars == 1 else 's'}"
             + (f" ({'+' if stars - then >= 0 else ''}{stars - then} in 7 din)." if then is not None else ".")]
    for r in rows[:5]:
        rel = f" · newest release {r['release']}" if r["release"] else ""
        lines.append(f"- {r['repo']}: {r['stars']} star{'' if r['stars'] == 1 else 's'}, "
                     f"{r['forks']} fork{'' if r['forks'] == 1 else 's'}{rel}")
    return lines


def text(settings, conn, now: int | None = None, channel_only: dict | None = None) -> str:
    now = int(now or time.time())
    rows = [channel(settings, conn, c, now) for c in settings.channels("own")
            if channel_only is None or c["slug"] == channel_only["slug"]]
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    a, b = today - dt.timedelta(days=DAYS), today - dt.timedelta(days=1)
    lines = [f"Vidur · scoreboard · pichhle {DAYS} din ({a:%a} {a.day} {a:%b} – {b:%a} {b.day} {b:%b})"]
    for n, r in enumerate(rows, 1):
        lines += [""] + [f"{n}. {x}" if i == 0 else x for i, x in enumerate(channel_text(r))]
    if channel_only is None:
        from . import instagram
        ig = instagram.board_lines(settings, conn, now)
        if ig:
            lines += [""] + ig
        gh = github_text(settings, conn, today)
        if gh:
            lines += [""] + gh
    lines += ["", "Goals: /goals · monetise: /monetise"]
    return "\n".join(lines)
