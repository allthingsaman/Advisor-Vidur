"""Step 6: what Vidur learns about you. The AI doesn't get smarter; what grows is what Vidur knows about you, kept
plain and in his database, so you can read all of it with /learned and change it.

1. Your rules. A correction you give ("ye AI jaisa laga: 'journey' mat likho") becomes a rule for one place:
   linkedin, script (the packs for Claude Code), news (the "why it matters" lines), clips (Clip Scout's judge), or
   all (every place where Vidur writes for you: LinkedIn, scripts, news lines). The prompts of that place carry it
   from then on. `/rule <words>` saves one at once (that is your yes); one the chat AI saves waits for your yes.
2. Your picks. The ideas you take ("G12 liya") and the clips you pick (`/clip 3`). Clip Scout puts videos from
   channels you picked first and shows its judge your last picks as examples of your taste.
3. Your results. The hit rate of the ideas you took (hitrate.py) and your LinkedIn numbers (`/result`): once 3 posts
   have numbers, the writer is told which kind of post did best for you.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time

from . import hitrate, ideas

PLACES = {"linkedin": "LinkedIn", "script": "scripts", "news": "news lines", "clips": "Clip Scout", "all": "everywhere"}
SAY = {"linkedin": "linkedin", "li": "linkedin", "script": "script", "scripts": "script", "pack": "script",
       "packs": "script", "news": "news", "khabar": "news", "clips": "clips", "clip": "clips", "all": "all",
       "sab": "all", "everywhere": "all"}
WRITING = ("linkedin", "script", "news")       # where an "all" rule applies
MAX_RULES = 40
ENOUGH_TAKEN = 5                               # ideas taken before a taste line is said
ENOUGH_POSTS = 3                               # LinkedIn posts with numbers before the writer is told what worked


# --- 1. rules -------------------------------------------------------------------------------------------------------

def parse(text: str) -> tuple[str, str]:
    """ "linkedin: 'journey' mat likho" -> ("linkedin", "'journey' mat likho"); no place named -> "all"."""
    text = " ".join(str(text or "").split())
    m = re.match(r"(\w+)\s*:\s*(.+)", text)
    if m and m.group(1).lower() in SAY:
        return SAY[m.group(1).lower()], m.group(2).strip()
    return "all", text


def add_rule(conn, text: str, place: str | None = None, via: str = "command", waiting: bool = False,
             now: int | None = None) -> dict:
    said_place, words = parse(text)
    place = SAY.get(str(place or "").lower(), said_place)
    words = words.strip().strip('"')[:300]
    if len(words) < 3:
        raise ValueError("Rule kya hai? Aise likho: /rule linkedin: 'journey' word kabhi mat likho")
    if conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] >= MAX_RULES:
        raise ValueError(f"Pehle se {MAX_RULES} rules hain. Koi purana hatao: /rule drop N")
    cur = conn.execute("INSERT INTO rules (place, text, state, via, made_at) VALUES (?, ?, ?, ?, ?)",
                       (place, words, "waiting" if waiting else "on", via, int(now or time.time())))
    conn.commit()
    return {"id": cur.lastrowid, "place": place, "text": words, "state": "waiting" if waiting else "on"}


def confirm(conn, rule_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
    if row is None:
        return None
    conn.execute("UPDATE rules SET state = 'on' WHERE id = ?", (rule_id,))
    conn.commit()
    return {**dict(row), "state": "on"}


def drop(conn, rule_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
    if row is not None:
        conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
        conn.commit()
    return dict(row) if row else None


def rules(conn, place: str | None = None, waiting: bool = False) -> list[dict]:
    rows = [dict(r) for r in conn.execute("SELECT * FROM rules ORDER BY id")]
    if not waiting:
        rows = [r for r in rows if r["state"] == "on"]
    if place:
        rows = [r for r in rows if r["place"] == place or (r["place"] == "all" and place in WRITING)]
    return rows


def block(conn, place: str) -> str:
    """His rules for one place, ready to go into a prompt ("" when there are none)."""
    found = rules(conn, place)
    if not found:
        return ""
    return ("HIS OWN RULES (he wrote these after reading earlier work; follow every one, they win over the voice card "
            "and the examples):\n" + "\n".join(f"- {r['text']}" for r in found))


def rules_text(conn) -> str:
    found = rules(conn, waiting=True)
    if not found:
        return ("Abhi koi rule nahi. Jab kuch galat lage, bolo: /rule linkedin: 'journey' word kabhi mat likho "
                "(jagah: linkedin, script, news, clips; na likho to sab jagah jahan Vidur likhta hai).")
    out = [f"Vidur · tumhare rules ({len(found)})"]
    for r in found:
        tail = f" · pakka karo: /rule on {r['id']}" if r["state"] == "waiting" else ""
        out.append(f"{r['id']}. [{PLACES.get(r['place'], r['place'])}] {r['text']}{tail}")
    out.append("\nNaya: /rule <jagah>: <baat> · hatao: /rule drop N")
    return "\n".join(out)


def command(conn, arg: str, now: int | None = None) -> str:
    """/rule, /rule <words>, /rule on N, /rule drop N"""
    arg = " ".join((arg or "").split())
    if not arg:
        return rules_text(conn)
    m = re.fullmatch(r"(drop|hatao|remove|on|pakka|haan)\s+(\d+)", arg, re.I)
    if m:
        n = int(m.group(2))
        got = drop(conn, n) if m.group(1).lower() in ("drop", "hatao", "remove") else confirm(conn, n)
        if got is None:
            return f"Rule {n} nahi mila.\n\n" + rules_text(conn)
        done = "Hata diya" if m.group(1).lower() in ("drop", "hatao", "remove") else "Pakka"
        return f"{done}: {got['text']}\n\n" + rules_text(conn)
    try:
        r = add_rule(conn, arg, now=now)
    except ValueError as e:
        return str(e)
    return (f"Rule {r['id']} rakh liya [{PLACES[r['place']]}]: {r['text']}\nAgle kaam se lagu.\n\n" + rules_text(conn))


# --- 2. picks -------------------------------------------------------------------------------------------------------

def pick(conn, watch: str, item: dict, now: int | None = None) -> bool:
    """Remember a pick (a clip he hands to ClipKaro). False when it was picked before."""
    if conn.execute("SELECT 1 FROM picks WHERE watch = ? AND key = ?", (watch, item["id"])).fetchone():
        return False
    conn.execute("INSERT INTO picks (watch, key, title, channel_id, channel, category, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (watch, item["id"], item.get("title"), item.get("channel_id"), item.get("channel"), item.get("cat"),
                  int(now or time.time())))
    conn.commit()
    return True


def picked_channels(conn, watch: str = "clips") -> set[str]:
    return {r[0] for r in conn.execute("SELECT DISTINCT channel_id FROM picks WHERE watch = ? AND channel_id IS NOT NULL",
                                       (watch,))}


def last_picks(conn, watch: str = "clips", n: int = 8) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM picks WHERE watch = ? ORDER BY at DESC LIMIT ?", (watch, n))]


def _top(counter: dict, n: int = 3) -> str:
    return ", ".join(f"{k} ({v})" for k, v in sorted(counter.items(), key=lambda kv: -kv[1])[:n])


# --- 3. what was learned ------------------------------------------------------------------------------------------

def taste(settings, conn) -> dict:
    """The kinds of ideas he takes, per channel: {"taken": N, "by_kind": {"news Short": 4, …}, "line": "…"}."""
    own = {c["slug"]: c["name"] for c in settings.channels("own")}
    rows = conn.execute("SELECT DISTINCT idea_id FROM marks WHERE mark = 'taken'").fetchall()
    by_kind: dict[str, int] = {}
    by_channel: dict[str, int] = {}
    for r in rows:
        i = ideas.get(conn, r["idea_id"])
        if i is None:
            continue
        k = f"{i.get('angle') or 'other'} {'Short' if i['kind'] == 'short' else 'long'}"
        by_kind[k] = by_kind.get(k, 0) + 1
        name = own.get(i["channel"], i["channel"])
        by_channel[name] = by_channel.get(name, 0) + 1
    n = sum(by_kind.values())
    if not n:
        line = "Ideas: abhi koi idea liya nahi gaya. \"G12 liya\" ya /pack G12 se seekhna shuru hota hai."
    elif n < ENOUGH_TAKEN:
        line = f"Ideas: {n} liye ({_top(by_kind)}). Pasand batane ke liye kam se kam {ENOUGH_TAKEN} chahiye."
    else:
        line = f"Ideas: {n} liye. Tum zyada ye lete ho: {_top(by_kind)}. Channel: {_top(by_channel)}."
    return {"taken": n, "by_kind": by_kind, "by_channel": by_channel, "line": line}


def _kind_of(source: str) -> str:
    s = (source or "").lower()
    return ("his own words" if s.startswith("his own words") else "work log" if s.startswith("work log")
            else "GitHub release" if s.startswith("github") else "YouTube result" if s.startswith("youtube")
            else "other")


def linkedin_results(conn) -> list[dict]:
    out = []
    for r in conn.execute("SELECT id, text, source, results, posted_at FROM drafts WHERE target = 'linkedin' AND "
                          "state = 'posted' AND results IS NOT NULL ORDER BY posted_at"):
        try:
            res = json.loads(r["results"])
        except ValueError:
            continue
        out.append({"id": r["id"], "first": (r["text"] or "").strip().split("\n")[0][:80], "kind": _kind_of(r["source"]),
                    "chars": len(r["text"] or ""), "views": res.get("views"), "likes": res.get("likes"),
                    "comments": res.get("comments"), "posted_at": r["posted_at"]})
    return out


def linkedin_line(conn) -> str:
    got = [r for r in linkedin_results(conn) if r["views"] is not None]
    if not got:
        return "LinkedIn: abhi kisi post ke numbers nahi (/result N 1200 views 35 likes)."
    best = max(got, key=lambda r: r["views"])
    if len(got) < ENOUGH_POSTS:
        return (f"LinkedIn: {len(got)} post ke numbers. Sabse achha #{best['id']} ({best['views']:,} views). "
                f"Pattern ke liye {ENOUGH_POSTS} chahiye.")
    by: dict[str, list] = {}
    for r in got:
        by.setdefault(r["kind"], []).append(r["views"])
    avg = {k: round(sum(v) / len(v)) for k, v in by.items()}
    top = max(avg, key=avg.get)
    return (f"LinkedIn: {len(got)} posts. Sabse achha #{best['id']} ({best['views']:,} views, {best['kind']} se, "
            f"{best['chars']:,} letters). Kis cheez se likhe posts chale (average views): "
            + ", ".join(f"{k} {v:,}" for k, v in sorted(avg.items(), key=lambda kv: -kv[1])) + f". Sabse achha: {top}.")


def linkedin_hint(conn) -> str:
    """For the writer's prompt, once 3 posts have numbers ("" before)."""
    got = [r for r in linkedin_results(conn) if r["views"] is not None]
    if len(got) < ENOUGH_POSTS:
        return ""
    got.sort(key=lambda r: -r["views"])
    best, worst = got[0], got[-1]
    return ("WHAT DID BEST FOR HIM ON LINKEDIN (for your choices only; never mention these numbers in the post):\n"
            f"- best: \"{best['first']}\" ({best['kind']}, {best['chars']} characters, {best['views']} views)\n"
            f"- weakest: \"{worst['first']}\" ({worst['kind']}, {worst['chars']} characters, {worst['views']} views)")


def clips_line(conn) -> str:
    rows = [dict(r) for r in conn.execute("SELECT channel, category FROM picks WHERE watch = 'clips'")]
    if not rows:
        return "Clips: abhi koi clip nahi chuna. Clip Scout ki list se /clip 3 likho: ClipKaro ki line milegi."
    cats, chans = {}, {}
    for r in rows:
        cats[r["category"] or "?"] = cats.get(r["category"] or "?", 0) + 1
        chans[r["channel"] or "?"] = chans.get(r["channel"] or "?", 0) + 1
    return (f"Clips: {len(rows)} chune. Category: {_top(cats)}. Channel: {_top(chans)} (in channels ke naye videos "
            "Clip Scout mein upar aate hain).")


def text(settings, conn, now: int | None = None) -> str:
    """The /learned reply."""
    now = int(now or time.time())
    day = dt.datetime.fromtimestamp(now, settings.tz)
    found = rules(conn)
    out = [f"Vidur · maine kya seekha · {day:%a %d %b}", "",
           f"Rules: {len(found)} chalu" + (" (/rule se dekho)" if found else " (/rule se pehla rule do)"),
           taste(settings, conn)["line"], hitrate.line(hitrate.summary(settings, conn, now)), clips_line(conn),
           linkedin_line(conn), "",
           "AI khud smart nahi hota: jo badhta hai woh hai tumhare baare mein Vidur ki jaankari. Sab yahin dikhta hai, "
           "aur sab badla ja sakta hai."]
    return "\n".join(out)


def review_lines(settings, conn, now: int) -> list[str]:
    """Three short lines for the Sunday review."""
    found = rules(conn)
    return [f"Rules: {len(found)} chalu (/rule)", taste(settings, conn)["line"], clips_line(conn)]
