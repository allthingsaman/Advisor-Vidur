"""The night: Vidur learns while the server rests (1.18.0).

His words, 12 Dec 2026: "the learning thing, and see how our things did today, making the report. Or if I send you a
meme, then analyzing that, seeing the template context for the experiment, then choosing if we keep that template or
the style or what we learn from that meme. I want these kind of learning kind of thing you should do at night time,
like around 12 to 4 AM, because at that time the server will be idle, there is no workload".

`vidur-night` runs at 1 AM and 8 AM, India's time. At 1 AM (`learn`) nothing is sent to him:
1. Instagram's numbers are read again for every page (not only once a day), so the report is fresh.
2. His picks of the day (picks.py) are read by the AI that sees pictures.
3. Each page's report of the day that ended: its posts with their numbers, the best and the weakest, the experiment
   against the usual meme. While a page's usual reach is under SMALL_REACH, numbers this small can't tell a good meme
   from a weak one: the report says so, and no lesson comes from them.
4. One thinking call per page (the meme writer's strong model): from his picks, his ratings and (when big enough) the
   numbers, what to keep from each pick (its idea, its template, its style) and at most LESSONS_A_NIGHT lessons. A
   lesson with a number that was not in what the call was shown is dropped. With nothing new to learn from (no pick,
   no new rating, numbers too small), there is no call.
5. Today's experiment for each page is designed now (experiments.design; a pick whose style was kept first), so the
   evening's slot only makes the meme.
At 8 AM (`send_report`) the night's report goes to his chat once, with a button to forget the night's lessons. The
meme writer reads the newest lessons of its page ("WHAT VIDUR LEARNED LATELY").
"""
from __future__ import annotations

import datetime as dt
import json
import re
import statistics
import time

from .. import db
from ..words import cut
from . import experiments, igpost, picks

LEARN_UNTIL = 5                   # the learning runs from midnight until this hour (India); later runs only report
REPORT_HOUR = 8
THINK_OUT = 6000                 # the night's thinking call's room (2,000 until VD-001: a thinking model's thinking
#                                  counts against it)
SMALL_REACH = 50                  # a page whose usual post reaches fewer people teaches nothing by its numbers yet
USUAL_DAYS = 14
LESSONS_A_NIGHT = 3
LESSONS_KEPT = 6                  # the newest lessons of a page the writer sees
REPORT_MAX = 3900                 # Telegram's limit is 4096
LESSONS_META = "night_lessons"    # {page: [{"day", "text"}]}, newest last
REPORT_META = "night_report"      # {"day", "text", "made_at", "sent_at"}
DONE_META = "night_learned"       # the day (India) the learning last ran

THINK_SYSTEM = (
    "You are the meme lead of {page}, an Indian Instagram meme page about {niche}, for Indians aged 16 to 30. Each "
    "night you look back at the day and decide what the page learns. You get the memes the owner sent tonight as "
    "GREAT (his picks), his ratings of the page's experiments, the page's numbers and the lessons it already has.\n\n"
    "1. For each of his picks, choose what the page keeps from it (any of them, or none):\n"
    "- idea: the meme writer may remake its idea in the page's own words and picture (never for news that will be "
    "old in a week, or a joke outside the page's world);\n"
    "- template: its meme template goes first in the writer's list (only when it uses a known template);\n"
    "- style: the page's next experiment learns its way of building the joke (at most ONE pick a night; never a "
    "style he dropped).\n"
    "2. Write at most {most} LESSONS for the meme writer, each one plain instruction it can follow tomorrow (\"When X, "
    "do Y\"), at most 25 words. A lesson comes from his picks and his ratings first. Numbers teach only when the "
    "page's usual reach is {small} or more; under that, never draw a lesson from numbers. Never repeat a lesson in "
    "LESSONS SO FAR. A lesson is about how memes are made (a style, a template, a kind of joke, wording, timing), "
    "never a topic to post about. Never politics, religion, caste, a community or a tragedy. No lesson is a fine "
    "answer when there is nothing new.\n"
    'Answer only with JSON: {{"picks": [{{"pick": the K number, "keep": ["idea", "template", "style"], "why": "one '
    'line"}}], "lessons": ["..."]}}')


# --- days and numbers --------------------------------------------------------------------------------------------

def _day(settings, now: int) -> dt.date:
    return dt.datetime.fromtimestamp(now, settings.tz).date()


def _bounds(settings, day: dt.date) -> tuple[int, int]:
    a = dt.datetime.combine(day, dt.time(0), settings.tz)
    return int(a.timestamp()), int((a + dt.timedelta(days=1)).timestamp())


def _label(r: dict) -> str:
    try:
        made = json.loads(r.get("made") or "{}") or {}
    except (TypeError, ValueError):
        made = {}
    m = made.get("meme") or {}
    words = " / ".join(x for x in (m.get("setup"), m.get("punch"), m.get("dialogue")) if x)
    a = made.get("answer") if isinstance(made.get("answer"), dict) else {}
    return cut(words or a.get("headline") or r.get("story") or "", 90)     # "hook" is the hook's kind, not words


def posts_of(settings, conn, slug: str, day: dt.date) -> list[dict]:
    """The page's posts of one day (India), each with its numbers (None before Instagram had them)."""
    a, b = _bounds(settings, day)
    rows = conn.execute("SELECT p.draft_id, p.kind, p.posted_at, p.hook, p.story, p.made, m.reach, m.likes, m.shares, "
                        "m.saved FROM ig_posts p LEFT JOIN ig_media m ON m.id = p.media_id WHERE p.account = ? AND "
                        "p.posted_at >= ? AND p.posted_at < ? ORDER BY p.posted_at", (slug, a, b)).fetchall()
    out = []
    for r in (dict(x) for x in rows):
        e = experiments.of_draft(conn, r["draft_id"])
        out.append({**r, "label": _label(r), "experiment": e})
    return out


def usual_reach(settings, conn, slug: str, day: dt.date) -> int:
    """The middle reach of the page's posts in the USUAL_DAYS before `day` (0 without numbers)."""
    a, _ = _bounds(settings, day)
    got = [r[0] for r in conn.execute("SELECT m.reach FROM ig_posts p JOIN ig_media m ON m.id = p.media_id WHERE "
                                      "p.account = ? AND p.posted_at >= ? AND p.posted_at < ? AND m.reach IS NOT NULL",
                                      (slug, a - USUAL_DAYS * 86400, a))]
    return int(statistics.median(got)) if got else 0


def _n(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _score(r: dict) -> float:
    return (r["reach"] or 0) + 5 * (r["shares"] or 0) + 3 * (r["saved"] or 0) + (r["likes"] or 0)


def _nums(r: dict) -> str:
    return (f"reach {r['reach']}, {_n(r['likes'] or 0, 'like')}, {_n(r['shares'] or 0, 'send')}, "
            f"{_n(r['saved'] or 0, 'save')}" if r.get("reach") is not None else "no numbers yet")


def _what(r: dict) -> str:
    return ("meme" if r["kind"] == "meme" else "post") + f" #{r['draft_id']}" + (
        f" \"{r['label']}\"" if r.get("label") else "")


def page_report(settings, conn, slug: str, day: dt.date) -> dict:
    """One page's day: {"lines": the report's lines, "facts": what the thinking call is shown, "small": bool}."""
    posts = posts_of(settings, conn, slug, day)
    usual = usual_reach(settings, conn, slug, day)
    known = [p for p in posts if p["reach"] is not None]
    reach = [p["reach"] for p in known]
    small = (statistics.median(reach) if reach else 0) < SMALL_REACH and usual < SMALL_REACH
    memes_n = sum(p["kind"] == "meme" for p in posts)
    lines, facts = [], []
    if not posts:
        lines.append("• Nothing went out.")
    else:
        lines.append(f"• {len(posts)} went out: {_n(memes_n, 'meme')}, {_n(len(posts) - memes_n, 'post')}." + (
            f" Reach so far: {min(reach)} to {max(reach)} a post (middle {int(statistics.median(reach))}; the usual "
            f"of the {USUAL_DAYS} days before: {usual})." if reach else " Instagram has no numbers for them yet."))
    if len(known) >= 2:
        best, worst = max(known, key=_score), min(known, key=_score)
        lines.append(f"• Best: {_what(best)} ({_nums(best)}).")
        if worst["draft_id"] != best["draft_id"]:
            lines.append(f"• Weakest: {_what(worst)} ({_nums(worst)}).")
    for p in posts:
        e = p["experiment"]
        tag = f" [EXPERIMENT \"{e['style']}\"]" if e else ""
        facts.append(f"- {_what(p)}{tag}: {_nums(p)}")
        if e:
            rated = experiments.SAY.get(e["rating"] or "", "not rated yet")
            lines.append(f"• Experiment #{e['id']} \"{e['style']}\": {_nums(p)}" +
                         (f" (the usual: reach {usual})" if usual and p["reach"] is not None else "") +
                         f" · your rating: {rated}.")
    if posts and small:
        lines.append(f"• Reach is still tiny (under {SMALL_REACH} a post), so these numbers can't tell a good meme "
                     "from a weak one yet: your picks and ratings teach me more for now.")
    return {"lines": lines, "facts": facts, "small": small, "usual": usual, "posts": len(posts)}


# --- lessons -----------------------------------------------------------------------------------------------------

def lessons(conn, slug: str) -> list[dict]:
    return [x for x in (db.get_meta(conn, LESSONS_META) or {}).get(slug) or [] if isinstance(x, dict)]


def lessons_text(conn, slug: str) -> str:
    """For the meme writer: the page's newest lessons."""
    return "\n".join(f"- {x['text']}" for x in lessons(conn, slug)[-LESSONS_KEPT:])


def _keep_lessons(conn, slug: str, day: str, new: list[str]) -> None:
    got = db.get_meta(conn, LESSONS_META) or {}
    had = [x for x in got.get(slug) or [] if isinstance(x, dict)]
    got[slug] = (had + [{"day": day, "text": t} for t in new])[-LESSONS_KEPT * 3:]
    db.set_meta(conn, LESSONS_META, got)


def forget(conn, day: str) -> int:
    """His tap: forget the lessons learned on that night. Returns how many went."""
    got = db.get_meta(conn, LESSONS_META) or {}
    gone = 0
    for slug, had in list(got.items()):
        keep = [x for x in had if not (isinstance(x, dict) and x.get("day") == day)]
        gone += len(had) - len(keep)
        got[slug] = keep
    db.set_meta(conn, LESSONS_META, got)
    return gone


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(text or "").lower())) - {"a", "an", "the", "to", "of", "in", "on", "and",
                                                                     "or", "is", "it", "its", "for", "with", "when"}


def clean_lessons(got, shown: str, had: list[dict]) -> list[str]:
    """The thinking call's lessons that may be kept: short plain text, no number that was not in what it was shown,
    not a lesson the page has already."""
    out: list[str] = []
    seen = [_words(x.get("text")) for x in had]
    for t in got if isinstance(got, list) else []:
        t = " ".join(str(t or "").split())
        if not 12 <= len(t) <= 220:
            continue
        if any(n not in shown for n in re.findall(r"\d+(?:\.\d+)?", t)):
            continue                                       # a number the call made up
        w = _words(t)
        if any(w and len(w & s) / max(1, len(w | s)) >= 0.7 for s in seen):
            continue
        seen.append(w)
        out.append(t)
    return out[:LESSONS_A_NIGHT]


def _pick_line(n: int, p: dict, x: dict, tid: str) -> str:
    tmpl = (f" Template: {x['template']} ({'in our library' if tid else 'not in our library'})."
            if x.get("template") else " Template: none known.")
    return (f"K{n}. [his pick #{p['id']}, format {x.get('format')}, {x.get('niche')}] Words: \"{cut(x.get('words') or '', 220)}\" "
            f"Picture: {cut(x.get('picture') or '', 140)}. Joke: {cut(x.get('joke') or '', 200)}.{tmpl}"
            + (f" From: {x['origin']}." if x.get("origin") else "") + (f" About: {x['context']}." if x.get("context") else "")
            + (f" Style: {x['style']}." if x.get("style") else "") + (f" His words with it: \"{p['note']}\"." if p.get("note") else ""))


def think(settings, conn, pool, slug: str, rep: dict, mine: list[tuple], rated: str, ask=None) -> dict:
    """The page's thinking call: {"keeps": {pick id: [...]}, "lessons": [...]} (empty when it gave nothing)."""
    from . import memes, memewriter
    kind = memes.side(igpost.accounts_set(settings).get(slug) or {})
    page = igpost.account_name(settings, conn, slug)
    had = lessons(conn, slug)
    prompt = ("HIS PICKS TONIGHT (memes he sent as great):\n" +
              ("\n".join(_pick_line(n, p, x, tid) for n, (p, x, tid) in enumerate(mine, 1)) or "(none)") +
              f"\n\nHIS RATINGS OF THE PAGE'S EXPERIMENTS:\n{rated or '(none yet)'}"
              f"\n\nYESTERDAY'S POSTS:\n" + ("\n".join(rep["facts"]) or "(none)") +
              f"\nThe page's usual reach: {rep['usual']} a post." +
              (" TOO SMALL TO LEARN FROM: take no lesson from these numbers." if rep["small"] else "") +
              "\n\nLESSONS SO FAR:\n" + ("\n".join(f"- {x['text']}" for x in had[-LESSONS_KEPT:]) or "(none)"))
    system = THINK_SYSTEM.format(page=page, niche=memes.niche_of(settings, slug, kind), most=LESSONS_A_NIGHT,
                                 small=SMALL_REACH)
    say = ask or (lambda p: memewriter._ask(settings, pool, "meme_writer", system, p, 0.6, THINK_OUT)[0])
    got = say(prompt)
    if not isinstance(got, dict):
        return {"keeps": {}, "lessons": [], "failed": True}
    keeps, styled = {}, False
    for c in got.get("picks") or []:
        try:
            n = int(re.findall(r"\d+", str(c.get("pick")))[0])
        except (AttributeError, IndexError, ValueError):
            continue
        if not 1 <= n <= len(mine):
            continue
        p, x, _ = mine[n - 1]
        want = [k for k in (c.get("keep") or []) if k in picks.KEEPS] if isinstance(c.get("keep"), list) else []
        if "template" in want and not x.get("template"):
            want.remove("template")
        if "style" in want:
            if styled:
                want.remove("style")
            styled = True
        keeps[p["id"]] = {"keep": want, "why": cut(str(c.get("why") or ""), 200)}
    return {"keeps": keeps, "lessons": clean_lessons(got.get("lessons"), prompt, had)}


# --- the night ---------------------------------------------------------------------------------------------------

def learn(settings, conn, home, pool, now: int | None = None, refresh: bool = True, see=None, ask=None,
          design_ask=None) -> str:
    """The night's learning (see the top of this file). Keeps the report for the morning and returns its text."""
    from .. import instagram
    now = int(now if now is not None else time.time())
    today = _day(settings, now)
    day = today - dt.timedelta(days=1)                     # the day that ended
    problems: list[str] = []
    if refresh:
        try:
            got = instagram.collect(settings, conn, home, now, force=True)
            problems += [f"Instagram: {p}" for p in got.get("problems") or []]
        except Exception as e:                             # the night goes on with the numbers it has
            problems.append(f"Instagram's numbers could not be read ({type(e).__name__}: {cut(str(e), 120)})")

    pages = list(igpost.accounts_set(settings))
    read: list[tuple] = []                                 # (pick, reading, template id, its pages)
    for p in picks.waiting(conn):
        try:
            x = picks.read(settings, conn, home, pool, p, see=see)
        except Exception as e:
            x = None
            problems.append(f"your pick #{p['id']} could not be read ({type(e).__name__})")
        if x is None:
            if not any(f"#{p['id']} " in q for q in problems):
                problems.append(f"your pick #{p['id']} could not be read: I'll try again tonight")
            continue
        read.append((p, x, picks.template_of(conn, x), picks.pages_for(settings, conn, p, x)))

    out = [f"🌙 What I learned last night ({today.strftime('%d %b')})"]
    keeps: dict[int, dict] = {}                            # pick id: {page: [kept]}
    whys: dict[int, list[str]] = {}
    new_lessons: dict[str, list[str]] = {}
    for slug in pages:
        name = igpost.account_name(settings, conn, slug)
        rep = page_report(settings, conn, slug, day)
        out += ["", f"{name} · {day.strftime('%d %b')}"] + rep["lines"]
        mine = [(p, x, tid) for p, x, tid, where in read if slug in where]
        a = now - 26 * 3600
        fresh = conn.execute("SELECT COUNT(*) FROM experiments WHERE account = ? AND rated_at >= ?",
                             (slug, a)).fetchone()[0]
        verdict = {"keeps": {}, "lessons": [], "failed": True}      # no call: each pick gets the usual choice
        if mine or fresh or (rep["posts"] and not rep["small"]):
            try:
                verdict = think(settings, conn, pool, slug, rep, mine,
                                experiments.history_text(conn, slug, settings.tz), ask=ask)
                if verdict.get("failed"):
                    problems.insert(0, f"{name}: no AI answered the thinking step, so its picks get the usual choice")
            except Exception as e:
                verdict = {"keeps": {}, "lessons": [], "failed": True}
                problems.insert(0, f"{name}: the thinking step failed ({type(e).__name__}), so its picks get the "
                                   "usual choice")
        styled = any("style" in w["keep"] for w in verdict["keeps"].values())
        for p, x, _ in mine:
            v = verdict["keeps"].get(p["id"])
            if v:
                kept = v["keep"]
            elif verdict.get("failed"):                    # no answer at all: the usual choice
                kept = picks.default_keeps(x, not styled)
            else:                                          # the call answered and left it out: nothing kept
                kept = []
            styled = styled or "style" in kept
            keeps.setdefault(p["id"], {})[slug] = kept
            if v and v.get("why"):
                whys.setdefault(p["id"], []).append(f"{name}: {v['why']}")
        if verdict["lessons"]:
            _keep_lessons(conn, slug, today.isoformat(), verdict["lessons"])
            new_lessons[slug] = verdict["lessons"]

    styles: dict[str, list[dict]] = {}                    # page: the picks whose style its experiment learns
    for pid, by in keeps.items():                          # a pick's style is one page's experiment a night, so the
        took = [s for s, v in by.items() if "style" in v]  # two pages try two styles (15 Dec trial: both took #2)
        for slug in took[1:]:
            by[slug] = [k for k in by[slug] if k != "style"]
    if read:
        out += ["", "Your picks"]
    for p, x, tid, where in read:
        done = picks.apply(settings, conn, home, p, x, keeps.get(p["id"]) or {s: [] for s in where}, now)
        for slug in done["style"]:
            styles.setdefault(slug, []).append(picks.bank_item(p, x, [slug]))
        bits = [f"• #{p['id']}: {cut(x.get('words') or x.get('picture') or 'a meme', 90)}"]
        if x.get("joke"):
            bits.append(f"  Why it's funny: {cut(x['joke'], 200)}")
        if x.get("template"):
            kept_t = any("template" in v for v in done["keeps"].values())
            bits.append(f"  Template: {x['template']}" + (f" ({x['origin']})" if x.get("origin") else "") + (
                ": in our library, now first in the writer's list" if done["template_id"] else
                ": not in our library yet, noted for Claude to add" if done["wished"] else
                ": not kept" if not kept_t else ""))
        if done["idea"]:
            bits.append("  Its idea: the meme writer may remake it on " +
                        ", ".join(igpost.account_name(settings, conn, s) for s in done["idea"]) + ".")
        if not any(done["keeps"].values()):
            bits.append("  Nothing kept from it this time.")
        for w in whys.get(p["id"], [])[:2]:
            bits.append(f"  {cut(w, 200)}")
        out += bits

    if new_lessons:
        out += ["", "Lessons (the meme writer uses these from today)"]
        for slug, ls in new_lessons.items():
            out.append(igpost.account_name(settings, conn, slug))
            out += [f"• {t}" for t in ls]

    if experiments.on(settings) and experiments.per_day(settings):
        out += ["", "Today's experiments"]
        for slug in pages:
            name = igpost.account_name(settings, conn, slug)
            try:
                exp = experiments.design(settings, conn, home, pool, slug, now, ask=design_ask,
                                         first=styles.get(slug))
            except experiments.NoExperiment as e:
                out.append(f"• {name}: none planned yet ({cut(str(e), 140)}); the evening tries again.")
                continue
            except Exception as e:
                out.append(f"• {name}: none planned yet ({type(e).__name__}); the evening tries again.")
                continue
            experiments.plan(conn, slug, today.isoformat(), exp)
            from_pick = [int(str(i["key"]).split(":")[1]) for i in exp.get("learned") or []
                         if str(i.get("key") or "").startswith("pick:")]
            for pid in from_pick:
                picks.styled(conn, pid, slug, exp["style"])
            where = (f"from your pick #{from_pick[0]}" if from_pick else
                     "learned from " + ", ".join(sorted({str(i.get('page')) for i in exp.get("learned") or []})))
            out.append(f"• {name} at {experiments.time_of(settings, slug)}: \"{exp['style']}\" ({cut(where, 120)}).")

    if problems:
        out += ["", "Problems"] + [f"• {cut(q, 200)}" for q in problems[:8]]
    text = "\n".join(out)
    if len(text) > REPORT_MAX:
        text = text[:REPORT_MAX - 1].rsplit("\n", 1)[0] + "\n…"
    db.set_meta(conn, REPORT_META, {"day": today.isoformat(), "text": text, "made_at": now, "sent_at": None,
                                    "lessons": bool(new_lessons)})
    db.set_meta(conn, DONE_META, today.isoformat())
    conn.commit()
    return text


def due(settings, conn, now: int) -> str:
    """What the night job should do now: 'learn' (once a night, before LEARN_UNTIL), 'report' (from REPORT_HOUR,
    once) or ''."""
    t = dt.datetime.fromtimestamp(now, settings.tz)
    today = t.date().isoformat()
    if t.hour < LEARN_UNTIL:
        return "" if db.get_meta(conn, DONE_META) == today else "learn"
    rep = db.get_meta(conn, REPORT_META) or {}
    if t.hour >= REPORT_HOUR and rep.get("day") == today and not rep.get("sent_at"):
        return "report"
    if t.hour >= REPORT_HOUR and db.get_meta(conn, DONE_META) != today:
        return "missed"
    return ""


def send_report(settings, conn, home, now: int, environ: dict | None = None) -> str:
    """The night's report to his chat, once, with the button to forget its lessons. Returns '' when sent, else the
    text for the job to print (Hermes then delivers it)."""
    from .. import buttons
    from . import telegram
    rep = db.get_meta(conn, REPORT_META) or {}
    if not rep.get("text") or rep.get("sent_at"):
        return ""
    rep["sent_at"] = now                                   # once, also when the send below fails and it is printed
    db.set_meta(conn, REPORT_META, rep)
    conn.commit()
    keys = [[("🗑 Forget last night's lessons", f"vd:nf:{rep['day']}")]] if rep.get("lessons") else []
    try:
        chat = buttons.home_chat(settings, environ)
        if chat:
            buttons.send(telegram.token(settings, environ), chat, buttons.Card(rep["text"], keys))
            return ""
    except buttons.Unsent as e:                            # a part went: only the rest is printed
        return e.rest
    except (telegram.SendError, OSError, ValueError):
        pass
    return rep["text"]


def tap(conn, value: str):
    """His 🗑 tap on the report. Returns the buttons module's Reply."""
    from ..buttons import OK, Reply
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value or ""):
        return Reply("That night is no longer on the list.", alert=True)
    n = forget(conn, value)
    return Reply(f"Forgotten: {n} lesson{'s' if n != 1 else ''} from that night." if n else
                 "Those lessons were already gone.", row=[("🗑 Forgotten", OK)])


# --- the read commands -------------------------------------------------------------------------------------------

def last_report(conn) -> str:
    rep = db.get_meta(conn, REPORT_META) or {}
    return rep.get("text") or "No night report yet: the first comes after the night job's first run (1 AM)."


def lessons_listing(settings, conn) -> str:
    out = []
    for slug in igpost.accounts_set(settings):
        ls = lessons(conn, slug)
        out.append(f"{igpost.account_name(settings, conn, slug)}: " + (
            "\n" + "\n".join(f"  {x['day']} · {x['text']}" for x in ls[-LESSONS_KEPT:]) if ls else "none yet"))
    return "Lessons the meme writer uses (newest last):\n" + "\n".join(out)
