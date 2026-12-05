"""Ideas on Telegram, laid out by code: the week's list, one channel's list, one idea's full card, and the
reply when a pack is made. Same look as the morning brief: numbered items, a blank line between them,
a link on every video, numbers said plainly. No AI writes any of it.
"""
from __future__ import annotations

import datetime as dt
import json
import time

from . import ideas, keys, label, marks, pack
from .report import _clean_title, link
from .words import plain

STATE_NOTE = {"taken": "you accepted", "packed": "pack made", "hot": "HOT", "skipped": "you rejected"}
# What he may type after /ideas to pick one channel: its niche, its slug, its letter or a word of its name.
NICHE_WORDS = {"movies": ("movie", "movies", "film", "films"), "gaming": ("game", "games", "gaming"),
               "anime": ("anime",)}


def which_channel(settings, conn, word: str) -> dict | None:
    """The owner's channel that a word means: "gaming", "anime", "movies", "gamingthings", "G" ... None if unclear."""
    w = "".join(word.lower().split())
    if not w:
        return None
    letters = ideas.letters(conn)
    found = []
    for c in settings.channels("own"):
        names = {c["slug"], c["niche"].lower(), *NICHE_WORDS.get(c["niche"].lower(), ())}
        if w in names or w == letters.get(c["slug"], "").lower() or w in c["name"].lower().split():
            found.append(c)
    return found[0] if len(found) == 1 else None


def _title(r) -> tuple[str, str]:
    """A saved title "Hook line! // Topic" -> ("Hook line!", "Topic")."""
    hook, _, topic = (r["title"] or "").partition(" // ")
    return hook.strip() or r["title"] or "", topic.strip()


def _by(ts: int, tz) -> str:
    return f"by {dt.datetime.fromtimestamp(ts, tz):%a %d %b}"


def _short_why(facts: dict) -> str:
    """The reason in one short line, from the numbers."""
    bits = [f"{facts.get('channels', 0)} channel, {facts.get('videos', 0)} video"]
    if facts.get("median") is not None:
        bits.append(f"typical video {facts['median']}x")
    best = facts.get("best_video")
    if facts.get("best") is not None and best:
        bits.append(f"best of 7 days {facts['best']}x ({best['channel']})")
    if facts.get("news_level") is not None:
        bits.append(f"news {facts['news_level']}x its usual")
    if facts.get("active"):
        bits.append(f"{facts.get('covered_7d', 0)} of {facts['active']} channels made it this week")
    return " · ".join(bits)


def _check_short(conn) -> str:
    line = ideas.check_line(conn)
    if line.startswith("Ratings: UNTESTED"):
        return "Ratings are not tested yet (the check runs in January on December's data): treat them as a rough order."
    if line.startswith("Ratings: FAILED"):
        return "Ratings failed their test: treat them as a rough order."
    return line


def week_list(settings, conn, now: int | None = None, channel: dict | None = None, ids: list | None = None) -> str:
    """This week's ideas. All channels: two lines each. One channel: with the reason and the four parts.
    `ids`, when given, gets the ids listed, in order (for the buttons that open them)."""
    now = int(now if now is not None else time.time())
    tz = settings.tz
    week = ideas.week_of(now, tz)
    owns = [channel] if channel else settings.channels("own")
    head = f"Vidur · this week's ideas · week of {dt.date.fromisoformat(week):%d %b}"
    if channel:
        head += f" · {channel['name']}"
    out = [head, _check_short(conn)]
    n_all, example = 0, None
    for own in owns:
        rows = conn.execute("SELECT * FROM ideas WHERE channel = ? AND week = ? AND state != 'off' "
                            "ORDER BY kind, rating DESC", (own["slug"], week)).fetchall()
        lean = "mostly long videos" if own["lean"] == "long" else "mostly Shorts"
        out += ["", f"{own['name'].upper()} ({own['niche']} · {lean})"]
        if not rows:
            out.append("No ideas yet this week. They come with tomorrow morning's brief.")
        for kind, heading in (("long", "Long videos"), ("short", "Shorts")):
            mine = [r for r in rows if r["kind"] == kind]
            if not mine:
                continue
            out += ["", f"{heading} ({len(mine)}: {sum(r['role'] == 'core' for r in mine)} core, "
                        f"{sum(r['role'] == 'explore' for r in mine)} explore)"]
            for r in mine:
                n_all += 1
                example = example or r["id"]
                if ids is not None:
                    ids.append(r["id"])
                hook, topic = _title(r)
                note = f" · {STATE_NOTE[r['state']]}" if r["state"] in STATE_NOTE else ""
                line = [f"{r['id']} · {ideas.rating_text(r)} · {r['role']} · {_by(r['deadline'], tz)}{note}",
                        f"{hook}" + (f" ({topic})" if topic else "")]
                if channel and r["role"] == "viewers":
                    line.append(f"Why: {r['why']}")
                elif channel:
                    parts, facts = json.loads(r["parts"]), json.loads(r["facts"])
                    low = " (low confidence)" if facts["fit"]["confidence"] == "low" else ""
                    line += [f"Demand {parts['demand']:.0f} · Timing {parts['timing']:.0f} · Gap {parts['gap']:.0f} · "
                             f"Fit {facts['fit']['points']:.0f}{low} · best as {facts['format']}",
                             f"Why: {_short_why(facts)}"]
                out += [""] + line
    e = example or "G12"
    out += ["", f"One idea in full: /idea {e} · To accept one: /pack {e}"]
    if not channel:
        out.append("One channel, with the reasons: /ideas gaming (or movies, anime)")
    return "\n".join(out)


def card(settings, conn, idea_id: str, now: int | None = None) -> str:
    """One idea in full. Raises ValueError for an unknown id."""
    now = int(now if now is not None else time.time())
    tz = settings.tz
    i = ideas.get(conn, idea_id)
    if i is None:
        raise ValueError(f"There is no idea called '{idea_id.strip()}'. List: /ideas")
    own = next((c for c in settings.channels("own") if c["slug"] == i["channel"]), {"name": i["channel"]})
    facts, parts = i["facts"], i["parts"]
    hook, topic = _title(i)
    fit = facts["fit"]
    kind = "long video" if i["kind"] == "long" else "Short"
    out = [f"{i['id']} · {own['name']} · {kind} · {ideas.rating_text(i)}",
           hook,
           f"Topic: {label.name_of(conn, ideas.base_of(i['topic']))} · kind of video: {i['angle']} · {i['role']} · "
           f"confidence: {i['sure']}",
           f"Deadline: {_by(i['deadline'], tz)} ({facts.get('deadline_why', '')})"]
    taken = marks.taken_at(conn, i["id"])
    if taken:
        out.append(f"You accepted it: {dt.datetime.fromtimestamp(taken, tz):%d %b, %I:%M %p}")
    skipped = marks.marked_at(conn, i["id"], marks.SKIPPED) if i["state"] == marks.SKIPPED else None
    if skipped:
        out.append(f"You rejected it: {dt.datetime.fromtimestamp(skipped, tz):%d %b, %I:%M %p} (to take it anyway: "
                   f"/pack {i['id']})")
    if i["state"] == "hot":
        out.append("This idea came from a hot alert.")
    if i["role"] == "viewers":
        out += ["", "FROM COMMENTS (no rating: the data didn't measure it, viewers asked for it)", i["why"],
                f"Format: {facts['format_why']}"]
    else:
        out += [_check_short(conn), "", "THE 4 PARTS OF THE RATING",
                f"Demand {parts['demand']:.0f} · Timing {parts['timing']:.0f} · Gap {parts['gap']:.0f} · "
                f"Fit {fit['points']:.0f}" + (" (low confidence)" if fit["confidence"] == "low" else ""),
                f"Why: {i['why']}", f"Fit: {fit['why']}.", f"Format: best as {facts['format']}. {facts['format_why']}"]
        if facts.get("viewers_asked"):
            out.append(f"Viewers asked for it in comments too ({facts['viewers_asked']}): "
                       + "; ".join((facts.get("viewer_notes") or [])[:3]))
    examples = facts.get("examples") or []
    best = facts.get("best_video")
    if best and all(e["id"] != best["id"] for e in examples):
        examples = examples + [{**best, "score": facts.get("best"), "best": True}]
    if examples:
        out += ["", "WHAT WORKED ON THIS TOPIC"]
        for n, e in enumerate(examples, 1):
            times = f" · {e['score']}x their normal" if e.get("score") is not None else " · still new"
            tag = " (best of the week)" if e.get("best") else ""
            out += ["", f"{n}. {_clean_title(e['title'])[:90]}{tag}",
                    f"{e['channel']} · {plain(e['views'], about=True)} views{times}", link(e["id"])]
    heads = (facts.get("headlines") or [])[:3]
    if heads:
        out += ["", "NEWS (last 2 days; these are the sites' claims, check them)"]
        for n, h in enumerate(heads, 1):
            out += ["", f"{n}. {h['title'][:120]}" + (f" · {h['publisher']}" if h.get("publisher") else ""),
                    f"[Read the story]({h['url']})" if h.get("url") else ""]
    out += ["", f"To accept it: /pack {i['id']}"]
    return "\n".join(x for x in out if x is not None)


def take(settings, conn, home, idea_id: str, via: str) -> str:
    """He takes an idea (/pack G12, "G12 liya", the Accept button): mark it taken, make its pack on the server,
    and return the reply for Telegram. Raises ValueError for an unknown id."""
    taken = marks.take(conn, idea_id, via)
    got = pack.make(settings, conn, keys.KeyPool.from_env(settings, conn), taken["id"], home)
    return pack_reply(settings, got, again=taken["again"])


def pack_reply(settings, got: dict, again: bool = False) -> str:
    """What he sees on Telegram when a pack is made. The pack itself stays on the server for Claude Code."""
    tz = settings.tz
    i = got["idea"]
    facts = i["facts"]
    hook, _ = _title(i)
    out = [f"Pack {i['id']} ready: {hook}",
           f"{got['own']['name']} · {got['length']}",
           f"Deadline: {_by(i['deadline'], tz)}"]
    if again:
        out.append("You accepted this idea before; the pack was made again with fresh numbers.")
    found = got.get("found")
    if found:
        out.append(f"On YouTube this week: {found['on_topic']} videos on this topic, {found['hindi']} of them in Hindi "
                   "or Hinglish.")
    n = got["headlines"]
    out.append(f"News: {n} headlines from the last 7 days; the newest {min(n, pack.NEWS_SHOWN)} are in the pack (with "
               "links)." if n > pack.NEWS_SHOWN else f"News: {n} headlines from the last 7 days are in the pack (with links).")
    if got.get("problems"):
        out.append("Note: " + "; ".join(got["problems"])[:200])
    examples = (facts.get("examples") or [])[:3]
    if examples:
        out += ["", "BEST ON THIS TOPIC"]
        for n, e in enumerate(examples, 1):
            times = f" · {e['score']}x their normal" if e.get("score") is not None else ""
            out += ["", f"{n}. {_clean_title(e['title'])[:90]}", f"{e['channel']} · {plain(e['views'], about=True)} "
                    f"views{times}", link(e["id"])]
    out += ["", "For the script, say this to Claude Code on the laptop:", f"Write the script for Vidur pack {i['id']}",
            "", "(The pack is on the server; Claude Code fetches it, checks the facts and writes the script.)"]
    return "\n".join(out)
