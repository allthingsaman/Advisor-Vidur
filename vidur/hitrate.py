"""Vidur's hit rate: did the ideas he took become videos, and did those videos do well?

When he takes an idea ("G12 liya") and then uploads a video on that channel, of that kind, on that topic, within
21 days, the two are linked. Seven days after it went up, the video's views are set against his channel's normal
(the same "times normal" used everywhere); 1.5 times or more is a hit. His other uploads of the same time are
measured the same way, because the real test is whether videos from Vidur's ideas hit more often than the rest.
Plain code, no AI. It starts at zero and means something after a few weeks.
"""
from __future__ import annotations

import datetime as dt
import time

from . import channels as channels_mod, ideas, label
from .score import outliers

DAY = 86400
WINDOW_DAYS = 21          # an upload counts for a taken idea within this many days of taking it
SCORE_DAYS = 7            # a video is judged on its views this many days after it went up
BASE_DAYS = 90            # with no idea taken yet, his other videos of this many days are the comparison
ENOUGH = 5                # judged videos needed before the hit rate says anything


def _on_topic(conn, idea: dict, video) -> bool:
    base = ideas.base_of(idea["topic"])
    if video["topic"] and label.topic_key(video["topic"]) == base:
        return True
    title = f" {label.topic_key(video['title'])} "
    return f" {base} " in title or f" {label.topic_key(label.name_of(conn, base))} " in title


def judge(settings, conn, video, now: int) -> dict:
    """A video's result 7 days after it went up: {"state": "waiting" | "judged" | "no normal", "views", "times",
    "hit", "exact"}. "exact" is False when no view count was kept near day 7 and today's count stood in."""
    due = video["published_at"] + SCORE_DAYS * DAY
    if now < due:
        return {"state": "waiting", "due": due}
    views, exact = ideas.views_at(conn, video["id"], video["views"] or 0, video["updated_at"], due)
    normal, base = outliers.normal(conn, video["channel_id"], video["kind"], video["published_at"])
    if not normal or base < outliers.MIN_BASE:
        return {"state": "no normal", "views": views}
    times = round(views / normal, 1)
    return {"state": "judged", "views": views, "normal": normal, "times": times,
            "hit": times >= settings.get("ideas.hit_score"), "exact": exact}


def _videos(conn, channel_ids: list[str], since: int, until: int):
    if not channel_ids:
        return []
    marks = ",".join("?" * len(channel_ids))
    return conn.execute(
        f"""SELECT id, channel_id, kind, title, topic, published_at, views, updated_at FROM videos
            WHERE channel_id IN ({marks}) AND kind IN ('long', 'short') AND status IS NULL AND ignored = 0
            AND published_at >= ? AND published_at <= ? ORDER BY published_at""",
        (*channel_ids, since, until)).fetchall()


def matches(settings, conn, now: int | None = None) -> list[dict]:
    """Every idea he took, oldest first, with the video made from it (or None) and that video's result."""
    now = int(now if now is not None else time.time())
    own = {c["slug"]: c for c in settings.channels("own")}
    found = channels_mod.ids(conn, list(own.values()))
    used: set[str] = set()
    out = []
    for m in conn.execute("SELECT idea_id, MIN(at) AS at FROM marks WHERE mark = 'taken' GROUP BY idea_id "
                          "ORDER BY MIN(at)").fetchall():
        idea = ideas.get(conn, m["idea_id"])
        if idea is None or idea["channel"] not in own:
            continue
        cid = found.get(own[idea["channel"]]["ref"])
        video = next((v for v in _videos(conn, [cid] if cid else [], m["at"], m["at"] + WINDOW_DAYS * DAY)
                      if v["kind"] == idea["kind"] and v["id"] not in used and _on_topic(conn, idea, v)), None)
        row = {"idea": idea, "taken_at": m["at"], "video": video, "result": None}
        if video is not None:
            used.add(video["id"])
            row["result"] = judge(settings, conn, video, now)
            row["state"] = "made"
        else:
            row["state"] = "missed" if now > m["at"] + WINDOW_DAYS * DAY else "not yet"
        out.append(row)
    return out


def summary(settings, conn, now: int | None = None) -> dict:
    now = int(now if now is not None else time.time())
    rows = matches(settings, conn, now)
    judged = [r for r in rows if r["result"] and r["result"]["state"] == "judged"]
    since = min((r["taken_at"] for r in rows), default=now - BASE_DAYS * DAY)
    linked = {r["video"]["id"] for r in rows if r["video"] is not None}
    own_ids = list(channels_mod.ids(conn, settings.channels("own")).values())
    others = [judge(settings, conn, v, now) for v in _videos(conn, own_ids, since, now - SCORE_DAYS * DAY)
              if v["id"] not in linked]
    others = [o for o in others if o["state"] == "judged"]
    return {"rows": rows, "taken": len(rows), "made": sum(r["state"] == "made" for r in rows),
            "missed": sum(r["state"] == "missed" for r in rows),
            "waiting": sum(bool(r["result"]) and r["result"]["state"] == "waiting" for r in rows),
            "judged": len(judged), "hits": sum(r["result"]["hit"] for r in judged),
            "others": len(others), "others_hits": sum(o["hit"] for o in others), "since": since,
            "first": bool(rows)}


def _pct(a: int, b: int) -> str:
    return f"{round(100 * a / b)}%" if b else "–"


def line(s: dict) -> str:
    """One line for the weekly plan."""
    base = (f"Your other videos: {s['others_hits']} of {s['others']} hit ({_pct(s['others_hits'], s['others'])})"
            if s["others"] else "No 7-day results for your other videos yet")
    if not s["taken"]:
        return (f"Vidur's hit rate: no idea accepted yet (counting starts when you accept one: /pack G12 "
                f"or the Accept button). {base} in the last {BASE_DAYS} days: that is the line Vidur's ideas have to beat.")
    out = (f"Vidur's hit rate: {s['taken']} idea{'' if s['taken'] == 1 else 's'} accepted, videos made for "
           f"{s['made']}, 7-day results for {s['judged']}, hits: {s['hits']} ({_pct(s['hits'], s['judged'])}). "
           f"{base} over the same time.")
    if s["judged"] < ENOUGH:
        out += f" Too little data so far: at least {ENOUGH} results are needed."
    return out


def text(settings, conn, now: int | None = None) -> str:
    """The /hitrate reply: the line, then each idea taken (newest ten)."""
    now = int(now if now is not None else time.time())
    s = summary(settings, conn, now)
    tz = settings.tz
    out = ["Vidur · hit rate", line(s)]
    if s["rows"]:
        out.append("")
    for r in s["rows"][-10:][::-1]:
        i, res = r["idea"], r["result"]
        when = dt.datetime.fromtimestamp(r["taken_at"], tz).strftime("%d %b")
        if r["state"] == "made":
            v = r["video"]
            if res["state"] == "waiting":
                verdict = f"7 days complete on {dt.datetime.fromtimestamp(res['due'], tz):%d %b}"
            elif res["state"] == "judged":
                verdict = (f"{res['times']}x normal · {'HIT' if res['hit'] else 'no hit'}"
                           + ("" if res["exact"] else " (from today's views)"))
            else:
                verdict = "no channel normal yet"
            out.append(f"- {i['id']} (accepted {when}) → \"{(v['title'] or '')[:60]}\" · {verdict}")
        elif r["state"] == "missed":
            out.append(f"- {i['id']} (accepted {when}) → no video within {WINDOW_DAYS} days")
        else:
            out.append(f"- {i['id']} (accepted {when}) → no video yet")
    out += ["", f"Hit = {settings.get('ideas.hit_score')}x the channel's normal or more after 7 days. A video is "
                f"linked when it goes up within {WINDOW_DAYS} days, on the same channel and the same topic."]
    return "\n".join(out)
