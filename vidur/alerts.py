"""Hot alerts: something in the owner's niche is taking off, there is a Hindi gap, and there is a deadline.

Two kinds, both found by code from the data the hourly collect already read (no extra YouTube points):
  rising  A watched channel's video under 48 hours old is already at 3 times that channel's usual (and still
          climbing), on a topic that few of the active watched channels covered this week.
  news    A story in the niche's news searches came from 5 or more outlets in the last 24 hours, and no watched
          channel has made a video on its topic this week. A free AI names the story's topic (it only labels).

When: inside the 7 AM brief, and at 2 PM and 8 PM (Hermes' timed jobs). A slot with nothing hot sends nothing.
At most `alerts.max_items` items per message; the same topic never twice in `alerts.repeat_days` days.
Each item becomes an idea with an id (state "hot"), so /pack works on it. Every alert sent is saved.
"""
from __future__ import annotations

import datetime as dt
import json
import time

from . import ai, channels as channels_mod, db, ideas, label
from .report import _clean_title, _on_niche, link
from .score import stories
from .words import plain

DAY = 86400
# The replay's pass mark, fixed in the code before the first replay ran (3 Dec 2026): a kind of alert is switched on
# only if, over the days replayed, it would have sent on average no more than this many items a day.
REPLAY_MAX_PER_DAY = 3.0
SLOTS = ((7, "subah"), (14, "dopahar"), (20, "shaam"))      # the times the alerts go out (Hermes' timed jobs)
# Headline words that say nothing about what happened, left out when a story is matched with videos.
NEWS_WORDS = frozenset("""news update updates latest official report reports reportedly confirms confirmed confirm
reveals revealed reveal unveils unveiled announces announced announce first look watch video gets set sets coming
here everything know things details big major finally""".split())


# --- on and off ------------------------------------------------------------------------------------------------

def is_off(conn) -> bool:
    return bool(db.get_meta(conn, "alerts_off", False))


def switch(conn, on: bool) -> None:
    db.set_meta(conn, "alerts_off", not on)
    conn.commit()


# --- finding ---------------------------------------------------------------------------------------------------

def _kinds(settings) -> dict:
    k = settings.get("alerts.kinds") or {}
    return {"rising": bool(k.get("rising", True)), "news": bool(k.get("news", True))}


def _own_covered(conn, own_id: str | None, key: str, now: int) -> bool:
    """Did the owner himself post on this topic in the last 7 days?"""
    if not own_id:
        return False
    return conn.execute("SELECT 1 FROM videos WHERE channel_id = ? AND topic = ? AND published_at > ? "
                        "AND published_at <= ?", (own_id, key, now - 7 * DAY, now)).fetchone() is not None


def _kind_for(fmt: str, video_kind: str | None, own: dict) -> str:
    if fmt in ("long", "short"):
        return fmt
    if video_kind in ("long", "short"):
        return video_kind
    return "long" if own["lean"] == "long" else "short"


def rising(settings, conn, own: dict, now: int, topics: list[dict]) -> list[dict]:
    """Topics whose best video of the last `rising_hours` is already at `rising_times` its channel's usual,
    with room left (Gap at least `gap_min`)."""
    hours = settings.get("alerts.rising_hours")
    times = settings.get("alerts.rising_times")
    gap_min = settings.get("alerts.gap_min")
    own_id = channels_mod.ids(conn, [own]).get(own["ref"])
    out = []
    for t in topics:
        b = t.get("best_video")
        if not b or t.get("best") is None or b["age_days"] * 24 > hours or t["best"] < times:
            continue
        if ideas.gap(t) < gap_min or not _on_niche(conn, own["niche"], b["id"], b["title"]):
            continue
        if _own_covered(conn, own_id, ideas.base_of(t["topic"]), now):
            continue
        out.append({"kind": "rising", "own": own, "key": ideas.base_of(t["topic"]), "topic": t,
                    "strength": float(t["best"]), "video": b})
    return out


def _story_label(settings, conn, pool, niche: str, title: str, known: list[str]):
    """(topic key, shown name, angle) for one headline, asked once and kept. None when it can't be asked."""
    cache = db.get_meta(conn, "story_labels", {}) or {}
    if title in cache:
        return tuple(cache[title]) if cache[title] else None
    if pool is None or not pool.has("groq"):
        return None
    try:
        got = label.label_batch(settings, pool, niche, known, [title])[0]
    except ai.AIError:
        return None
    cache[title] = list(got) if got else []
    if len(cache) > 500:                                     # keep the saved labels small
        cache = dict(list(cache.items())[-400:])
    db.set_meta(conn, "story_labels", cache)
    if got:
        names = db.get_meta(conn, "topic_names", {}) or {}
        names.setdefault(got[0], got[1])
        db.set_meta(conn, "topic_names", names)
    conn.commit()
    return got


def news(settings, conn, pool, own: dict, now: int, topics: list[dict], problems: list[str]) -> list[dict]:
    """Big fresh stories in the niche's news that no watched channel has made a video on this week."""
    hours = settings.get("alerts.news_hours")
    need = settings.get("alerts.news_outlets")
    rows = conn.execute("SELECT title, publisher, url, published_at FROM items WHERE source = 'news' AND topic = ? "
                        "AND published_at > ? AND published_at <= ? AND first_seen <= ?",
                        (own["slug"], now - hours * 3600, now, now)).fetchall()
    if not rows:
        return []
    ignore = frozenset().union(*(stories.words(q["q"]) for q in own["news"])) if own["news"] else frozenset()
    big = [s for s in stories.fold([dict(r) for r in rows], ignore) if s["outlets"] >= need][:3]
    if not big:
        return []
    group = channels_mod.group(settings, conn, own["slug"])
    own_id = channels_mod.ids(conn, [own]).get(own["ref"])
    known = label._known(conn, group) if group else []
    marks = ",".join("?" * len(group)) or "''"
    # "Since the news broke": a watched video on the topic in the story's window (and a day before it) covers it.
    # A channel that posted on the same film last week has not covered today's news about it.
    since = now - (hours + 24) * 3600
    lately = conn.execute(f"SELECT title, topic FROM videos WHERE channel_id IN ({marks}) AND published_at > ? "
                          f"AND published_at <= ?", (*group, since, now)).fetchall()
    by_key = {ideas.base_of(t["topic"]): t for t in topics}
    out = []
    for s in big:
        got = _story_label(settings, conn, pool, own["niche"], s["title"], known)
        if got is None:
            if pool is None or not pool.has("groq"):
                problems.append("news alerts need the free AI to name a story's topic, and it can't be asked")
            continue
        key, name, angle = got
        if key == label.GENERAL:
            continue
        words = set(key.split())
        # What the story says beyond its topic's name ("remake", "netflix" ...). A recent video on the same topic
        # covers it only if it shares one of those words; with none left, the topic alone decides.
        special = stories.words(s["title"]) - words - stories.words(name) - ignore - NEWS_WORDS
        on_topic = [r for r in lately if r["topic"] == key or words <= set(label.topic_key(r["title"]).split())]
        if any(not special or special & stories.words(r["title"] or "") for r in on_topic):
            continue                                       # a watched channel already made a video on it since
        if own_id and conn.execute("SELECT 1 FROM videos WHERE channel_id = ? AND topic = ? AND published_at > ? "
                                   "AND published_at <= ?", (own_id, key, since, now)).fetchone():
            continue
        out.append({"kind": "news", "own": own, "key": key, "name": name, "angle": angle, "story": s,
                    "strength": float(s["outlets"]), "topic": by_key.get(key)})
    return out


def find(settings, conn, pool, now: int, sent: list[tuple] | None = None) -> tuple[list[dict], list[str]]:
    """What is hot right now, strongest first, at most `max_items`, without saving anything.
    `sent` = (channel slug, topic key, when) of alerts already sent; the database's are used when None."""
    kinds = _kinds(settings)
    repeat = settings.get("alerts.repeat_days") * DAY
    if sent is None:
        sent = [(r["channel"], r["topic"], r["sent_at"]) for r in
                conn.execute("SELECT channel, topic, sent_at FROM alerts WHERE sent_at > ?", (now - repeat,))]
    recent = {(c, k) for c, k, at in sent if now - repeat < at <= now}
    found, problems = [], []
    for own in settings.channels("own"):
        if not channels_mod.group(settings, conn, own["slug"]):
            continue
        topics, _ = ideas.rate(settings, conn, own, now, ask_news=False)
        if kinds["rising"]:
            found += rising(settings, conn, own, now, topics)
        if kinds["news"]:
            found += news(settings, conn, pool, own, now, topics, problems)
    # Rising videos first (the strongest sign), then news; one item per channel and topic.
    found.sort(key=lambda c: (c["kind"] != "rising", -c["strength"]))
    # A topic whose idea he skipped this week ("Chhodo") isn't alerted again that week.
    week = ideas.week_of(now, settings.tz)
    skipped = {(r["channel"], ideas.base_of(r["topic"])) for r in
               conn.execute("SELECT channel, topic FROM ideas WHERE week = ? AND state = 'skipped'", (week,))}
    out, seen = [], set()
    for c in found:
        mark = (c["own"]["slug"], c["key"])
        if mark in recent or mark in seen or (mark[0], ideas.base_of(c["key"])) in skipped:
            continue
        seen.add(mark)
        out.append(c)
    return out[: settings.get("alerts.max_items")], sorted(set(problems))


# --- each hot item becomes an idea, so /pack works on it ---------------------------------------------------------

def _active(settings, conn, own: dict, now: int) -> int:
    group = channels_mod.group(settings, conn, own["slug"])
    if not group:
        return 1
    marks = ",".join("?" * len(group))
    return max(1, conn.execute(f"SELECT COUNT(DISTINCT channel_id) FROM videos WHERE channel_id IN ({marks}) "
                               f"AND published_at > ? AND published_at <= ?", (*group, now - 7 * DAY, now)).fetchone()[0])


def to_idea(settings, conn, pool, c: dict, now: int) -> str:
    """Save the hot item as an idea of this week (state "hot") and return its id. An idea that already exists
    for the same topic and format keeps its id."""
    own = c["own"]
    week = ideas.week_of(now, settings.tz)
    until = now + 2 * DAY
    if c["topic"] is not None:
        t = c["topic"]
        kind = _kind_for(ideas.format_advice(t, own)[0], (c.get("video") or {}).get("kind"), own)
        rec = ideas.record(conn, t, kind, own, now)
        rec["deadline"] = until
        rec["facts"]["deadline_why"] = ("a video on it is taking off right now" if c["kind"] == "rising"
                                        else "fresh news that no watched channel has covered yet")
    else:                                                   # news only: no watched video on it to measure
        s, key = c["story"], c["key"]
        own_id = channels_mod.ids(conn, [own]).get(own["ref"])
        f = ideas.fit(settings, conn, own, own_id, key, c["angle"], now)
        parts = {"demand": 40.0, "timing": round(ideas.timing(s["outlets"], None, None, False, True), 1),
                 "gap": 100.0, "fit": round(f["used"], 1)}
        hours = settings.get("alerts.news_hours")
        head = [{"title": s["title"], "publisher": None, "url": s["url"], "published_at": s["newest"]}]
        active = _active(settings, conn, own, now)
        kind = "short"
        rec = {"topic": key, "name": c["name"], "topic_name": c["name"], "kind": kind, "angle": c["angle"],
               "rating": ideas.combine(parts, ideas.weights(settings, conn)), "parts": parts, "sure": "low",
               "role": "explore", "deadline": until, "headlines": head, "examples": [],
               "why": (f"news: {s['outlets']} news outlet(s) wrote about it in the last {hours} hours; "
                       f"no watched channel (0 of {active} active) made a video on it since the news broke. "
                       "There is no watched video to measure Demand by, so it is set a little under neutral."),
               "facts": {"format": kind, "format_why": "News moves fast, so a Short first. No watched channel has "
                                                       "a video on it yet, so there is nothing to compare.",
                         "deadline_why": "fresh news that no watched channel has covered yet", "fit": f,
                         "outlets": s["outlets"], "news_level": None, "headlines": head, "release": None,
                         "release_days": None, "channels": 0, "videos": 0, "median": None, "hits": 0,
                         "covered_7d": 0, "best": None, "best_video": None, "demand_usual": 40.0,
                         "demand_best": 40.0, "active": active, "examples": []}}
    title = (ideas.working_titles(settings, pool, [rec]).get(1) if pool is not None else None)
    return ideas.save(conn, own, week, rec, title, now, state="hot")


# --- the message --------------------------------------------------------------------------------------------------

def _age(days: float) -> str:
    h = round(days * 24)
    return f"{h} ghante" if h < 48 else f"{round(days)} din"


def item_lines(settings, conn, c: dict, idea_id: str | None) -> list[str]:
    own, tz = c["own"], settings.tz
    idea = ideas.get(conn, idea_id) if idea_id else None
    kind = idea["kind"] if idea else "short"
    by = dt.datetime.fromtimestamp(idea["deadline"], tz) if idea else None
    if c["kind"] == "rising":
        t, v = c["topic"], c["video"]
        out = [f"{own['name'].upper()} · {t['name']} · abhi chal raha hai",
               f"{v['channel']} ka video {_age(v['age_days'])} mein unke normal se {c['strength']:.1f}x "
               f"({plain(v['views'], about=True)} views), aur abhi badh raha hai",
               _clean_title(v["title"])[:100], link(v["id"]),
               f"Hindi gap: {t['active']} active watched channels mein se {t['covered_7d']} ne is hafte "
               + (f"is tarah ka ({ideas.angle_of(t['topic'])}) video banaya" if ideas.angle_of(t["topic"])
                  else "is pe video banaya")]
    else:
        s = c["story"]
        out = [f"{own['name'].upper()} · {c['name']} · nayi news, abhi tak kisi watched Hindi channel ka video nahi",
               f"{s['outlets']} news sites ne pichhle {settings.get('alerts.news_hours')} ghante mein likha:",
               f"\"{s['title'][:140]}\"", f"[Khabar padho]({s['url']})" if s.get("url") else ""]
    out.append(f"Banao: {'long video' if kind == 'long' else 'Short'}" + (f" · {by:%a %d %b} tak" if by else ""))
    if idea_id:
        out.append(f"Idea {idea_id} · poora dekhna: /idea {idea_id} · lena hai: /pack {idea_id}")
    return [x for x in out if x]


FOOTER = "Alerts naye hain, abhi test nahi hue: inhe ishaara samjho, faisla tumhara. Band karna: /alerts off"


def run(settings, conn, pool, now: int | None = None, slot: str = "", save: bool = True) -> tuple[list[str], list[dict]]:
    """Find what is hot, turn each item into an idea, save the alert, and return (the items' text blocks, the items).
    Each item gets its idea's id as "idea_id". Nothing when alerts are off or nothing is hot."""
    now = int(now if now is not None else time.time())
    if is_off(conn):
        return [], []
    found, _ = find(settings, conn, pool, now)
    blocks = []
    for c in found:
        idea_id = to_idea(settings, conn, pool, c, now) if save else None
        c["idea_id"] = idea_id
        blocks.append("\n".join(item_lines(settings, conn, c, idea_id)))
        if save:
            facts = {"strength": c["strength"]}
            if c["kind"] == "rising":
                facts.update(video=c["video"]["id"], views=c["video"]["views"], age_days=c["video"]["age_days"],
                             covered_7d=c["topic"]["covered_7d"], active=c["topic"]["active"])
            else:
                facts.update(outlets=c["story"]["outlets"], url=c["story"]["url"])
            conn.execute("INSERT INTO alerts (kind, channel, topic, idea_id, title, facts, slot, sent_at) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (c["kind"], c["own"]["slug"], c["key"], idea_id,
                          c["video"]["title"] if c["kind"] == "rising" else c["story"]["title"],
                          json.dumps(facts, ensure_ascii=False), slot, now))
    conn.commit()
    return blocks, found


def message(settings, conn, pool, now: int | None = None, slot: str = "", ids: list | None = None) -> str:
    """The 2 PM or 8 PM message. Empty when nothing is hot (an empty timed-job output sends nothing).
    `ids`, when given, gets the items' idea ids (for their buttons)."""
    now = int(now if now is not None else time.time())
    blocks, found = run(settings, conn, pool, now, slot)
    if ids is not None:
        ids.extend(c["idea_id"] for c in found if c.get("idea_id"))
    if not blocks:
        return ""
    when = dt.datetime.fromtimestamp(now, settings.tz)
    head = f"Vidur · HOT · {when:%a %d %b, %I %p}".replace(" 0", " ")
    return "\n\n".join([head] + [f"{n}. {b}" for n, b in enumerate(blocks, 1)] + [FOOTER])


def status(settings, conn, now: int | None = None) -> str:
    now = int(now if now is not None else time.time())
    tz = settings.tz
    day_start = int(dt.datetime.fromtimestamp(now, tz).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    rows = conn.execute("SELECT * FROM alerts WHERE sent_at >= ? ORDER BY sent_at", (day_start,)).fetchall()
    out = [f"Alerts: {'BAND' if is_off(conn) else 'chalu'} · subah 7 baje brief ke saath, dopahar 2 aur shaam 8 baje",
           f"Ek message mein zyada se zyada {settings.get('alerts.max_items')}; ek topic {settings.get('alerts.repeat_days')}"
           " din mein ek hi baar; kuch hot na ho to message nahi aata."]
    if rows:
        out += ["", f"Aaj ke alerts ({len(rows)}):"]
        for n, r in enumerate(rows, 1):
            at = dt.datetime.fromtimestamp(r["sent_at"], tz)
            out.append(f"{n}. {at:%I:%M %p} · {r['channel']} · {label.name_of(conn, r['topic'])} · {r['kind']}"
                       + (f" · idea {r['idea_id']}" if r["idea_id"] else ""))
    else:
        out += ["", "Aaj abhi tak koi alert nahi gaya."]
    out += ["", "Band: /alerts off · Chalu: /alerts on"]
    return "\n".join(out)


# --- the replay: how many alerts would the rules have sent on past days? ------------------------------------------

def replay(settings, conn, pool, now: int | None = None, days: int = 7) -> dict:
    """Run the rules at every past slot (7 AM, 2 PM, 8 PM) of the last `days` days, with only what was known then.
    Nothing is saved except story labels. Returns per kind: items, days counted, items a day, verdict, examples."""
    now = int(now if now is not None else time.time())
    tz = settings.tz
    today = dt.datetime.fromtimestamp(now, tz).date()
    first_views = conn.execute("SELECT MIN(at) FROM video_views").fetchone()[0] or now
    first_news = conn.execute("SELECT MIN(first_seen) FROM items WHERE source = 'news'").fetchone()[0] or now
    sent: list[tuple] = []
    per_kind: dict[str, dict] = {k: {"items": [], "slots": 0, "first": None} for k in ("rising", "news")}
    for back in range(days, -1, -1):
        day = today - dt.timedelta(days=back)
        for hour, name in SLOTS:
            at = int(dt.datetime.combine(day, dt.time(hour), tz).timestamp())
            if at > now:
                continue
            found, _ = find(settings, conn, pool, at, sent)
            for k, start in (("rising", first_views + 8 * 3600), ("news", first_news + 8 * 3600)):
                if at >= start:                              # a slot counts once some history was there to judge by
                    per_kind[k]["slots"] += 1
                    per_kind[k]["first"] = per_kind[k]["first"] or at
            for c in found:
                k = per_kind[c["kind"]]
                if k["first"] is None or at < k["first"]:
                    continue
                sent.append((c["own"]["slug"], c["key"], at))
                k["items"].append({"at": at, "slot": name, "channel": c["own"]["name"], "kind": c["kind"],
                                   "topic": c.get("name") or c["topic"]["name"], "strength": c["strength"],
                                   "what": (_clean_title(c["video"]["title"]) if c["kind"] == "rising"
                                            else c["story"]["title"])[:110],
                                   "link": link(c["video"]["id"]) if c["kind"] == "rising" else c["story"]["url"]})
    out = {}
    for k, v in per_kind.items():
        days_counted = v["slots"] / len(SLOTS)
        a_day = round(len(v["items"]) / days_counted, 1) if days_counted else None
        out[k] = {"items": v["items"], "days": round(days_counted, 1), "a_day": a_day,
                  "verdict": ("too little history" if not days_counted else
                              "pass" if a_day <= REPLAY_MAX_PER_DAY else "too many")}
    return out


def replay_text(result: dict) -> str:
    lines = [f"Replay of the alert rules (pass mark, fixed before the run: at most {REPLAY_MAX_PER_DAY:g} items a day "
             "per kind). Nothing was sent."]
    for k, v in result.items():
        lines += ["", f"== {k}: {len(v['items'])} item(s) over {v['days']} day(s) of history = {v['a_day']} a day "
                      f"-> {v['verdict'].upper()} =="]
        for i in v["items"]:
            when = dt.datetime.fromtimestamp(i["at"]).strftime("%a %d %b %H:%M")
            lines.append(f"  {when} · {i['channel']} · {i['topic']} · {i['strength']:g}"
                         f"{'x' if k == 'rising' else ' outlets'} · {i['what']} · {i['link']}")
    return "\n".join(lines)
