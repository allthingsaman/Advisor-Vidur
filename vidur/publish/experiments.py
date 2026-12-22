"""Experiments: one meme a day per page in a style the page has not used, learned from what works out there.

His words, 12 Dec 2026: "Our memes is currently good to go, but you have to keep improvising … So parallelly when we
post our memes, we do experiment with our improvisation and post them too. For improvisation memes, I want you to
specifically alert me or notified me on Vidur Telegram bot so I could review those experiments … develop a logic in
which you see what's trending, what's working out there and do your experiment. That's way we could found more style
of making meme or post."

How it works:
1. The designer (the strong writer model) reads the memes working out there this week (the meme bank: posts that beat
   their page's usual on the watched Indian pages), the page's own last memes, and every earlier experiment with his
   rating and its numbers. It names ONE style to try (how the joke is built and worded, never a topic), the memes it
   learned it from, and how it differs from the page's usual memes. Code checks the answer: a style he dropped never
   comes back, a style tried lately rests, and it must name real memes it learned from.
2. The meme engine writes, checks, judges and draws that day's experiment like any meme (memes.make with
   `experiment`): the same floor, the same truth check, the same last look. No style is worth a bad meme.
3. It goes out at its own time (19:00, the next page 30 minutes later), beside the usual memes, with the usual
   preview card (marked 🧪). When it is posted he gets an alert with its link and three buttons: 🔥 Keep this style,
   😐 Okay, 👎 Drop it.
4. His rating decides: a kept style joins every meme's writer as a style it may use; a dropped one never comes back;
   the designer sees every rating and the numbers (reach, shares, saves against the page's usual meme).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time

from .. import db
from ..words import cut
from . import igpost, memebank

PER_DAY = 1                       # experiments a day per page (instagram.memes.experiments.per_day; 0 turns them off)
TIME = "19:00"                    # the first page's time (instagram.memes.experiments.time); each next page 30 min on
# The designer's room to answer (VD-001, 22 Dec 2026): 2,500 until then. A thinking model's thinking counts against
# it, and every experiment from 12 to 22 Dec came back with "no answer".
DESIGN_OUT = 8000
TRIES = 2                         # tries for one slot (each a whole Gemini run) before the day's experiment is
#                                   given up; the slot's 20 minutes hold two runs of the 10-minute job
OUT_THERE = 14                    # memes working out there shown to the designer
OWN = 15                          # the page's own last memes shown to the designer
REST_DAYS = 10                    # a style tried rests this long before it may be tried again (a kept one: any time)
KEPT_SHOWN = 6                    # kept styles the usual meme writer is shown
RATINGS = {"1": "keep", "2": "okay", "3": "drop"}
SAY = {"keep": "🔥 Kept", "okay": "😐 Okay", "drop": "👎 Dropped"}
FORMS = ("band", "labels", "two", "dialogue")

DESIGN_SYSTEM = (
    "You run the experiments of {page}, an Indian Instagram meme page about {niche}, for Indians aged 16 to 30. Its "
    "usual memes work, but it needs new styles to grow. Once a day it posts one experiment: a meme in ONE style it has "
    "not used, learned from memes that are working right now on other Indian pages. The owner rates each experiment; "
    "a style he keeps joins the page's usual memes.\n\n"
    "Pick today's style:\n"
    "- It comes from the MEMES WORKING OUT THERE: a way of building the joke that several of them share, or one that "
    "beat its page's usual by far. Name which ones (their W numbers). A meme marked HIS PICK is one the owner sent "
    "as a great meme: when one fits this page and its style is new here, learn today's style from it first.\n"
    "- It is a STYLE: how the joke is built and worded, never a topic. Kinds of style (find your own in the memes "
    "out there): a top line in the voice of a tweet or a group-chat message; \"X core\"; a real fact, then one dry "
    "line; \"POV:\"; \"Nobody: / Me:\"; a question answered with a twist (\"Where do you see yourself in 5 years? Me: "
    "Yes\"); every face in a picture given the same label; a pun on a brand, a film or a song name; a parent's or a "
    "teacher's voice; a fake notice, rule or menu; a confession (\"Not me ...\").\n"
    "- It differs from THE PAGE'S OWN MEMES below: not the shape it always uses.\n"
    "- The page can draw it: a band of words above one picture (a meme template or a real still of a famous person, "
    "film, show or game), labels on the parts of a template, two pictures side by side, or a line said ON the "
    "picture like a film subtitle. No video, no words without a picture, no screenshot of a real app, account or "
    "person.\n"
    # The page's code checks (memes.problems; VD-001, 22 Dec 2026: a "tally" style of made-up counts had all 12 of its
    # memes turned down before the judge saw them). The numbers are memes.SETUP_MAX, PUNCH_MAX, SMALL_NUMBERS and
    # STILL_WORDS; tests/test_experiments.py keeps them in step.
    "- It fits the page's checks, which turn down every meme that breaks them: a top line of at most 16 words and a "
    "bottom line of at most 9 words; no number above 12 that is not in the day's news (a made-up count, price, score "
    "or percentage is turned down, so no tallies, counters, stats or lists of numbers); a real still shows a named "
    "person, film, show or game, never a described scene (a scene is a meme template or an AI picture of made-up "
    "people).\n"
    "- Never a style he DROPPED. A style he kept or found okay comes back only in a clearly new form, with a new name.\n"
    "- Never politics, religion, caste, a community or a tragedy. Words in Roman Hinglish or simple English.\n"
    'Answer only with JSON: {{"style": "the style\'s name, 2 to 5 words", "recipe": "how to write a meme in this '
    'style, in 2 or 3 plain sentences a writer can follow", "form": "band, labels, two or dialogue", "example": "one '
    'meme in this style for this page: the words, and in brackets the picture in plain words (who or what it shows, '
    'never a template id: the writer picks the real picture from the page\'s own templates and stills)", '
    '"learned_from": [the W numbers], '
    '"why": "what out there shows it works, in one line", "differs": "how it differs from the page\'s usual memes, in '
    'one line"}}')

EXPERIMENT_EXTRA = (
    "\n\nTODAY'S MEMES ARE AN EXPERIMENT IN A NEW STYLE (the owner wants the page to try new styles; he rates it): "
    "{style}. How to write it: {recipe} An example of the style (never copy it): {example}\n"
    "Learned from these memes working on other Indian pages:\n{learned}\n"
    "Every meme you write is in this style, on the MATERIAL, and still follows every rule above: a turn, the laugh "
    "word last, names everyone knows, true facts. Its picture is still a template from the list above (its exact id) "
    "or a real still of a named person, film, show or game: a picture the style or its example names is only a hint "
    "of the mood, never an id to copy.")   # VD-001 trial, 22 Dec 2026: all 12 of an experiment's memes named
#   reaction templates the shelf doesn't have (from the designer's example) and were turned down


class NoExperiment(Exception):
    """No style could be found for today's experiment: the message says why."""


# --- settings and times --------------------------------------------------------------------------------------------

def _cfg(settings) -> dict:
    got = settings.get("instagram.memes.experiments")
    return got if isinstance(got, dict) else {}


def per_day(settings) -> int:
    n = _cfg(settings).get("per_day", PER_DAY)
    return int(n) if isinstance(n, int) and not isinstance(n, bool) else PER_DAY


def on(settings) -> bool:
    return _cfg(settings).get("on", True) is not False and per_day(settings) > 0


def time_of(settings, slug: str) -> str:
    """The page's experiment time: the setting's for the first page, each next one 30 minutes on."""
    from . import memes
    base = igpost._hhmm(str(_cfg(settings).get("time") or TIME)) or igpost._hhmm(TIME)
    pages = list(igpost.accounts_set(settings))
    order = pages.index(slug) if slug in pages else 0
    mins = min(23 * 60 + 55, base[0] * 60 + base[1] + order * memes.STAGGER // 60)
    return f"{mins // 60:02d}:{mins % 60:02d}"


def due(settings, conn, now: int) -> list[tuple[str, int]]:
    """(page, slot) for each experiment whose preview time has come, not made yet and not given up."""
    from . import memes
    if not memes.on(settings) or not on(settings):
        return []
    lead = int(settings.get("instagram.memes.preview_minutes") or 30) * 60
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    tried = db.get_meta(conn, "experiments_tried") or {}
    out = []
    for slug in memes.accounts(settings):
        for at in igpost.slots(settings, {"times": [time_of(settings, slug)]}, today)[:per_day(settings)]:
            at = memes.moved_later(conn, "experiments_later", slug, at)    # a busy retry's later time (15 Dec 2026)
            if not at - lead <= now < at - 10 * 60:
                continue
            if conn.execute("SELECT 1 FROM ig_posts WHERE account = ? AND slot_at = ?", (slug, at)).fetchone():
                continue
            if int(tried.get(f"{slug}@{at}", 0)) >= TRIES:
                continue
            out.append((slug, at))
    return out


def give_up(conn, slug: str, at: int, now: int) -> None:
    """No more tries for this slot today (the models were busy after the half-hour retry, or the free limits are used
    up): the next `tried` counts it as the last."""
    seen = db.get_meta(conn, "experiments_tried") or {}
    seen[f"{slug}@{at}"] = TRIES - 1
    db.set_meta(conn, "experiments_tried", {k: v for k, v in seen.items() if int(k.split("@")[1]) > now - 86400})
    conn.commit()


def tried(conn, slug: str, at: int, now: int) -> int:
    """Count one failed try of a slot; returns the tries so far (TRIES when no later run can try it again)."""
    seen = db.get_meta(conn, "experiments_tried") or {}
    key = f"{slug}@{at}"
    seen[key] = int(seen.get(key, 0)) + 1
    db.set_meta(conn, "experiments_tried", {k: v for k, v in seen.items() if int(k.split("@")[1]) > now - 86400})
    conn.commit()
    return TRIES if now + 10 * 60 >= at - 10 * 60 else seen[key]


# --- what the designer reads ---------------------------------------------------------------------------------------

def out_there(conn, slug: str, side: str, now: int, most: int = OUT_THERE) -> list[dict]:
    """The memes working out there this week for this page's world, best first (the meme bank's proven ideas, used or
    not: here they teach a style, not a joke)."""
    mine = memebank.NICHES.get(side, ())
    other = memebank.foreign_pages(conn)
    out = []
    for r in conn.execute("SELECT * FROM meme_bank WHERE state = 'read' AND seen_at >= ?",
                          (now - memebank.IDEA_DAYS * 86400,)):
        r = dict(r)
        if (r["page"] or r["source"]) in other:
            continue
        try:
            x = json.loads(r["reading"] or "{}")
        except (TypeError, ValueError):
            continue
        if not memebank.usable(x) or x.get("niche") not in (*mine, "general") or \
                (x.get("for") and slug not in x["for"]):
            continue
        fit = 1.5 if x.get("niche") in mine else 1
        out.append({**r, **x, "rank": fit * min(float(r["ratio"] or 0), 50) * x.get("clear", 1)})
    out.sort(key=lambda r: -r["rank"])
    return out[:most]


def _where(i: dict) -> str:
    if i.get("source") == "his":                          # a meme he sent as great (picks.py)
        return "HIS PICK: the owner sent it as a great meme" + (f"; its style: {i['style']}" if i.get("style") else "")
    return f"{i.get('page') or i.get('source')}, {float(i.get('ratio') or 0):g}x its usual likes"


def out_there_text(items: list[dict]) -> str:
    return "\n".join(f"W{n}. [{_where(i)}, format {i.get('format')}, {i.get('niche')}] Words: "
                     f"\"{cut(i.get('words') or '', 220)}\" Picture: {cut(i.get('picture') or '', 140)} "
                     f"Joke: {cut(i.get('joke') or '', 160)}" for n, i in enumerate(items, 1))


def own_memes(conn, slug: str, now: int, most: int = OWN) -> list[str]:
    """The page's last memes as the designer sees them: the words, and the template or still."""
    out = []
    for r in conn.execute("SELECT made FROM ig_posts WHERE account = ? AND kind = 'meme' AND slot_at <= ? "
                          "ORDER BY slot_at DESC LIMIT ?", (slug, now + 86400, most)):
        try:
            m = (json.loads(r["made"] or "{}") or {}).get("meme") or {}
        except (TypeError, ValueError):
            continue
        words = " / ".join(x for x in (m.get("setup"), m.get("punch"), m.get("dialogue")) if x)
        pic = m.get("template") or m.get("subject") or m.get("picture") or "?"
        if words:
            out.append(f"- {cut(words, 160)} [{pic}]")
    return out


def rows(conn, slug: str | None = None, most: int = 30) -> list[dict]:
    q = "SELECT * FROM experiments" + (" WHERE account = ?" if slug else "") + " ORDER BY id DESC LIMIT ?"
    return [dict(r) for r in conn.execute(q, ((slug, most) if slug else (most,)))]


def numbers(conn, e: dict) -> str:
    """An experiment's reach, shares and saves against the page's usual meme of the two weeks before it ('' before
    Instagram's numbers came)."""
    if not e.get("draft_id"):
        return ""
    got = conn.execute("SELECT m.reach, m.shares, m.saved, m.likes FROM ig_posts p JOIN ig_media m ON m.id = "
                       "p.media_id WHERE p.draft_id = ?", (e["draft_id"],)).fetchone()
    if not got or not got["reach"]:
        return ""
    usual = [r["reach"] for r in conn.execute(
        "SELECT m.reach FROM ig_posts p JOIN ig_media m ON m.id = p.media_id WHERE p.account = ? AND p.kind = 'meme' "
        "AND p.draft_id != ? AND m.reach > 0 AND p.slot_at BETWEEN ? AND ?",
        (e["account"], e["draft_id"], e["slot_at"] - 14 * 86400, e["slot_at"]))]
    mid = sorted(usual)[len(usual) // 2] if usual else 0
    return (f"reached {got['reach']:,}" + (f" (the page's usual meme: {mid:,})" if mid else "") +
            f", {got['shares'] or 0} sends, {got['saved'] or 0} saves, {got['likes'] or 0} likes")


def history_text(conn, slug: str, tz) -> str:
    lines = []
    for e in rows(conn, slug):
        if e["state"] not in ("made", "posted"):
            continue
        day = dt.datetime.fromtimestamp(e["slot_at"], tz).strftime("%d %b")
        rated = {"keep": "he KEPT it", "okay": "he found it okay", "drop": "he DROPPED it"}.get(e["rating"] or "",
                                                                                              "not rated yet")
        n = numbers(conn, e)
        lines.append(f"- {day}, \"{e['style']}\": {rated}" + (f"; {n}" if n else ""))
    return "\n".join(lines)


def kept(conn, slug: str | None = None, most: int = KEPT_SHOWN) -> list[dict]:
    """The styles he kept on this page (every page with none), newest first, one per name."""
    out, seen = [], set()
    q = "SELECT * FROM experiments WHERE rating = 'keep'" + (" AND account = ?" if slug else "") + " ORDER BY id DESC"
    for e in (dict(r) for r in conn.execute(q, (slug,) if slug else ())):
        if _norm(e["style"]) not in seen:
            seen.add(_norm(e["style"]))
            out.append(e)
    return out[:most]


def kept_text(conn, slug: str) -> str:
    """For the usual meme writer: the styles he kept from experiments, to use when one fits the material."""
    return "\n".join(f"- {e['style']}: {cut(e['recipe'], 260)}" for e in kept(conn, slug))


# --- the designer ------------------------------------------------------------------------------------------------

def _norm(style: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(style or "").lower()))


def _same(a: str, b: str) -> bool:
    x, y = set(_norm(a).split()) - {"the", "a", "of", "style", "meme", "memes"}, \
        set(_norm(b).split()) - {"the", "a", "of", "style", "meme", "memes"}
    if not x or not y:                     # a name of only common words: the whole name decides
        return bool(_norm(a)) and _norm(a) == _norm(b)
    return x == y or len(x & y) / min(len(x), len(y)) >= 0.75


def history_for(conn, slug: str) -> list[dict]:
    """What the designer's answer is checked against: this page's experiments, and every style he dropped on any page
    (his "never again" holds everywhere, however long ago)."""
    mine = rows(conn, slug, most=200)
    ids = {e["id"] for e in mine}
    return mine + [dict(r) for r in conn.execute("SELECT * FROM experiments WHERE rating = 'drop'")
                   if r["id"] not in ids]


def faults(answer, items: list[dict], history: list[dict], now: int, tz=dt.timezone.utc) -> list[str]:
    """What is wrong with the designer's answer ([] when it can be used)."""
    if not isinstance(answer, dict):
        return ["no answer"]
    out = []
    style, recipe = str(answer.get("style") or "").strip(), str(answer.get("recipe") or "").strip()
    if not 2 <= len(style) <= 60:
        out.append("the style needs a short name")
    if len(recipe) < 30:
        out.append("the recipe is missing")
    if not _learned(answer, items):
        out.append("it must name the memes out there it learned from (their W numbers)")
    for e in history:
        if not _same(style, e["style"]):
            continue
        if e["rating"] == "drop":
            out.append(f"he dropped \"{e['style']}\"")
        elif e["rating"] != "keep" and now - e["slot_at"] < REST_DAYS * 86400:
            out.append(f"\"{e['style']}\" was tried on "
                       f"{dt.datetime.fromtimestamp(e['slot_at'], tz).strftime('%d %b')}")
    return out


def _learned(answer: dict, items: list[dict]) -> list[dict]:
    got = answer.get("learned_from")
    out, seen = [], set()
    for x in got if isinstance(got, list) else [got]:      # [1, 2], ["W1"], "W1, W2", 2.0
        x = int(x) if isinstance(x, float) and x == int(x) else x
        for s in re.findall(r"\d+", str(x if x is not None else "")):
            if not 1 <= int(s) <= len(items) or int(s) in seen:
                continue
            seen.add(int(s))
            i = items[int(s) - 1]
            out.append({"key": i["key"], "page": i.get("page") or i.get("source"), "ratio": i.get("ratio"),
                        "words": cut(i.get("words") or "", 200), "picture": cut(i.get("picture") or "", 120),
                        "joke": cut(i.get("joke") or "", 160)})
    return out


def design(settings, conn, home, pool, slug: str, now: int, ask=None, first: list[dict] | None = None) -> dict:
    """Today's style for this page: {style, recipe, form, example, why, differs, learned}. `first`: memes he sent as
    great tonight whose style the night chose for this page (picks.py): shown first, and the style comes from one of
    them unless he dropped it. Raises NoExperiment."""
    from . import memes, memewriter
    kind = memes.side(igpost.accounts_set(settings).get(slug) or {})
    first = list(first or [])
    keys = {i["key"] for i in first}
    items = first + [i for i in out_there(conn, slug, kind, now) if i["key"] not in keys][:OUT_THERE - len(first)]
    if len(items) < 3 and not first:
        raise NoExperiment("the meme bank has too few memes working out there this week to learn a style from")
    page = igpost.account_name(settings, conn, slug)
    niche = memes.niche_of(settings, slug, kind)
    history = history_for(conn, slug)
    his = history_text(conn, slug, settings.tz)
    prompt = (f"MEMES WORKING OUT THERE (this week, on Indian pages):\n{out_there_text(items)}\n\n"
              f"THE PAGE'S OWN MEMES (its last {OWN}):\n" + ("\n".join(own_memes(conn, slug, now)) or "(none yet)") +
              f"\n\nEXPERIMENTS SO FAR (with his rating):\n{his or '(none yet: this is the first)'}\n\n"
              f"TODAY: {memes.today_words(settings, now)}. Which one style should today's experiment try?" +
              (f"\n\nHE SENT {', '.join(f'W{n}' for n in range(1, len(first) + 1))} AS A GREAT MEME: learn today's "
               "style from it (name it in learned_from), unless it is a style he dropped." if first else ""))
    system = DESIGN_SYSTEM.format(page=page, niche=niche)
    said: list[str] = []          # what the models said when no answer came (VD-001: "no answer" alone hid why)
    say = ask or (lambda p: memewriter._ask(settings, pool, "meme_writer", system, p, 0.9, DESIGN_OUT,
                                            errors=said)[0])
    why: list[str] = []
    for _ in range(2):
        answer = say(prompt + (f"\n\nYOUR LAST ANSWER COULD NOT BE USED: {'; '.join(why)}. Pick another style."
                               if why else ""))
        why = faults(answer, items, history, now, settings.tz)
        if why == ["no answer"] and said:
            why = [f"no answer: {said[-1][:160]}"]
        if not why:
            form = str(answer.get("form") or "band").strip().lower()
            return {"style": cut(str(answer["style"]).strip(), 60), "recipe": cut(str(answer["recipe"]).strip(), 600),
                    "form": form if form in FORMS else "band", "example": cut(str(answer.get("example") or ""), 300),
                    "why": cut(str(answer.get("why") or ""), 240), "differs": cut(str(answer.get("differs") or ""), 240),
                    "learned": _learned(answer, items)}
    raise NoExperiment("the designer gave no usable style (" + "; ".join(why)[:200] + ")")


def extra_for(exp: dict) -> str:
    """The experiment's words for the meme writer."""
    learned = "\n".join(f"- [{x['page']}, {float(x.get('ratio') or 0):g}x its usual] \"{x['words']}\" ({x['picture']})"
                        for x in exp.get("learned") or []) or "-"
    return EXPERIMENT_EXTRA.format(style=exp["style"], recipe=exp["recipe"], example=exp.get("example") or "-",
                                   learned=learned)


# --- making one --------------------------------------------------------------------------------------------------

PLAN_META = "experiment_plan"     # {page: {"day": "YYYY-MM-DD", "exp": the style}}: designed at night (night.py)


def plan(conn, slug: str, day: str, exp: dict) -> None:
    """Keep the style the night designed for this page's experiment on `day` (India's date)."""
    got = db.get_meta(conn, PLAN_META) or {}
    got[slug] = {"day": day, "exp": exp}
    db.set_meta(conn, PLAN_META, got)


def planned(conn, slug: str, day: str, tz=dt.timezone.utc) -> dict | None:
    """The style the night designed for this page's experiment on `day`, if it still may be tried: not dropped since,
    and not made already that day (a second experiment that day gets a style of its own)."""
    got = (db.get_meta(conn, PLAN_META) or {}).get(slug) or {}
    exp = got.get("exp") if got.get("day") == day else None
    if not isinstance(exp, dict) or not exp.get("style") or not exp.get("recipe"):
        return None
    for e in history_for(conn, slug):
        if not _same(exp["style"], e["style"]):
            continue
        if e["rating"] == "drop":
            return None                                  # he dropped it since the night
        if e["account"] == slug and dt.datetime.fromtimestamp(e["slot_at"], tz).date().isoformat() == day:
            return None                                  # made already today
    return exp


def make(settings, conn, home, pool, slug: str, at: int, now: int, put=None, design_ask=None, trial: dict | None = None):
    """Make the page's experiment for the slot `at`: a style (the one the night designed, else designed now), then the
    meme in it. Returns the draft's id (or, with `trial`, the trial's dict with the experiment in it). Raises
    igpost.SkipSlot."""
    from . import media, memes
    day = dt.datetime.fromtimestamp(at, settings.tz).date().isoformat()
    exp = planned(conn, slug, day, settings.tz) if trial is None else None
    try:
        exp = exp or design(settings, conn, home, pool, slug, now, ask=design_ask)
    except NoExperiment as e:
        raise igpost.SkipSlot(str(e)) from None
    if trial is not None:
        trial["experiment"] = exp          # kept for the trial's review, also when no meme passes
    got = memes.make(settings, conn, home, pool, slug, at, now, put=put or media.put, trial=trial, experiment=exp)
    if trial is not None:
        got["experiment"] = exp
        return got
    cur = conn.execute("INSERT INTO experiments (account, slot_at, draft_id, style, recipe, why, learned, state, "
                       "made_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'made', ?)",
                       (slug, at, got, exp["style"], exp["recipe"], exp["why"],
                        json.dumps({k: exp.get(k) for k in ("form", "example", "differs", "learned")},
                                   ensure_ascii=False), now))
    p = conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (got,)).fetchone()
    made = json.loads((p["made"] if p else None) or "{}") or {}
    made["experiment"] = {"id": cur.lastrowid, "style": exp["style"], "why": exp["why"], "differs": exp["differs"]}
    conn.execute("UPDATE ig_posts SET made = ? WHERE draft_id = ?", (json.dumps(made, ensure_ascii=False), got))
    conn.commit()
    return got


def of_draft(conn, did: int) -> dict | None:
    r = conn.execute("SELECT * FROM experiments WHERE draft_id = ?", (did,)).fetchone()
    return dict(r) if r else None


def card_line(conn, did: int) -> str:
    """The preview card's first line for an experiment ('' for any other post)."""
    e = of_draft(conn, did)
    if not e:
        return ""
    return (f"🧪 EXPERIMENT #{e['id']}: a new style, \"{e['style']}\". {e['why']}".rstrip() +
            "\nYou get an alert with its link when it is posted, to rate the style.\n\n")


# --- after it is posted: his alert and his rating ------------------------------------------------------------------

def keys_for(eid: int) -> list:
    return [[("🔥 Keep this style", f"vd:xr:{eid}:1"), ("😐 Okay", f"vd:xr:{eid}:2"),
             ("👎 Drop it", f"vd:xr:{eid}:3")]]


def alert(settings, conn, home, d: dict, link: str, now: int | None = None, environ: dict | None = None) -> bool:
    """Right after an experiment went out: tell him, with its link and the three buttons. True when sent. Never stops
    the post itself."""
    from .. import buttons
    from . import telegram
    now = int(now if now is not None else time.time())
    e = of_draft(conn, d["id"])
    if not e or e["message_id"]:                         # sent already: one alert
        return False
    conn.execute("UPDATE experiments SET state = 'posted', posted_at = COALESCE(posted_at, ?) WHERE id = ?",
                 (now, e["id"]))
    conn.commit()
    try:
        extra = json.loads(e["learned"] or "{}") or {}
    except (TypeError, ValueError):
        extra = {}
    learned = ", ".join(sorted({str(x.get("page") or "") for x in extra.get("learned") or [] if x.get("page")}))
    text = (f"🧪 Experiment #{e['id']} is live on {igpost.account_name(settings, conn, e['account'])}: "
            f"\"{e['style']}\".\n"
            f"What I tried: {e['recipe']}\n"
            + (f"Why: {e['why']}" + (f" (learned from {learned})" if learned else "") + "\n" if e["why"] else "")
            + (f"How it differs from our usual memes: {extra['differs']}\n" if extra.get("differs") else "")
            + (f"See it: {link}\n" if link else "")
            + "\nRate the style: 🔥 Keep it (I use it in our usual memes too), 😐 Okay (I may try it again in "
              "another form), 👎 Drop it (never again). Its numbers come in the Sunday review.")
    try:
        chat = buttons.home_chat(settings, environ)
        if not chat:
            return False
        ids = buttons.send(telegram.token(settings, environ), chat, buttons.Card(text, keys_for(e["id"])))
        if ids and ids[-1]:
            conn.execute("UPDATE experiments SET message_id = ? WHERE id = ?", (int(ids[-1]), e["id"]))
            conn.commit()
        return True
    except (buttons.Unsent, telegram.SendError, OSError, ValueError):
        return False


ALERT_HOURS = 6                   # an alert that could not be sent is tried again by the meme job this long


def alert_missed(settings, conn, home, now: int, environ: dict | None = None) -> int:
    """The alerts that did not go when their experiment was posted (Telegram down, or the step before it failed),
    sent now. Returns how many went."""
    sent = 0
    for r in conn.execute("SELECT e.draft_id, p.permalink FROM experiments e JOIN drafts d ON d.id = e.draft_id "
                          "LEFT JOIN ig_posts p ON p.draft_id = e.draft_id WHERE d.state = 'posted' AND "
                          "e.message_id IS NULL AND d.posted_at >= ?", (now - ALERT_HOURS * 3600,)).fetchall():
        d = conn.execute("SELECT * FROM drafts WHERE id = ?", (r["draft_id"],)).fetchone()
        if d and alert(settings, conn, home, dict(d), str(r["permalink"] or ""), now=now, environ=environ):
            sent += 1
    return sent


def rate(conn, value: str, choice: str, now: int):
    """His tap on an experiment's alert. Returns the buttons module's Reply."""
    from ..buttons import OK, Reply
    e = conn.execute("SELECT * FROM experiments WHERE id = ?", (int(value),)).fetchone() if value.isdigit() else None
    rating = RATINGS.get(choice)
    if e is None or rating is None:
        return Reply("This experiment is no longer on the list.", alert=True)
    conn.execute("UPDATE experiments SET rating = ?, rated_at = ? WHERE id = ?", (rating, now, e["id"]))
    conn.commit()
    said = {"keep": f"Kept: \"{e['style']}\" joins the usual memes' styles.",
            "okay": f"Noted: \"{e['style']}\" may come back in another form.",
            "drop": f"Dropped: \"{e['style']}\" won't be tried again."}[rating]
    return Reply(said, row=[(f"{SAY[rating]} · #{e['id']}", OK)])


def week_lines(settings, conn, slug: str, now: int) -> list[str]:
    """For the Sunday review: the page's experiments of the week, each with his rating and its numbers."""
    out = []
    for e in reversed(rows(conn, slug)):
        if e["state"] != "posted" or not now - 7 * 86400 <= (e["posted_at"] or 0) <= now:
            continue
        n = numbers(conn, e)
        out.append(f"   🧪 #{e['id']} \"{e['style']}\": {SAY.get(e['rating'] or '', 'not rated yet')}" +
                   (f"; {n}" if n else "; its numbers come once Instagram has them"))
    return out


# --- the read command ------------------------------------------------------------------------------------------

def listing(settings, conn) -> str:
    """`memes experiments`: every experiment, newest first, with his rating and its numbers."""
    out = []
    for e in rows(conn, most=40):
        day = dt.datetime.fromtimestamp(e["slot_at"], settings.tz).strftime("%d %b %H:%M")
        n = numbers(conn, e)
        out.append(f"#{e['id']} {day} {igpost.account_name(settings, conn, e['account'])} · \"{e['style']}\" · "
                   f"{e['state']} · {SAY.get(e['rating'] or '', 'not rated')}" + (f" · {n}" if n else "") +
                   (f" · post #{e['draft_id']}" if e["draft_id"] else ""))
    head = (f"Experiments: {'on' if on(settings) else 'off'}, {per_day(settings)} a day per page at "
            f"{str(_cfg(settings).get('time') or TIME)} (the next page 30 minutes later).")
    return head + "\n" + ("\n".join(out) if out else "None made yet.")
