"""Memes Vidur runs himself (1.12.0): two a day on each Instagram account, on top of the news posts, posted by
themselves.

His words, 7 Dec 2026: "I want myself to be completely out from this. I am leaving the whole thing up to you. You have
to decide what's trending and what's working for content creator, and then you have to fit our content in that
category or in that trending fit"; "You can post memes by yourself. You don't have to take my permission for that";
"2 for a day … excluding the 3 other posts … you could decide the timing yourself"; "post memes on policy days as well,
every day"; "keep the popular dates like festivals and all in your mind … post a greeting to our followers, and you
have to be creative on that as well"; "You don't have to be so harsh, so restricted on your plan … if you are think too
much, then maybe you could drop a idea which can go viral." The research: private/reports/Indian meme marketing for
Instagram.md and private/research_notes/Meme templates and India calendar/.

For each meme slot (instagram.memes.times, each next account 30 minutes later), the timed job "vidur-memes":
1. Gathers the material: the moments the trend radar (radar.py) found rising in India that fit the page, the page's
   news of the day (posted as news or not: a meme is another post), today's festival or fan day (cards/
   india-calendar.yaml: a greeting in the page's own style, in the day's first meme), and relatable fan life (no news
   needed). A moment rising right now may bring the day's next meme forward (instagram.memes.hot).
2. Meme engine v2 (1.16.0, memewriter.py): Gemini writes about 24 memes on the material (a template from the
   library, a real still of the subject, or two pictures), code checks the lengths, that every number comes from the
   material and that the template is real, and Gemini's judge shortlists 8 and compares every pair in both orders,
   with his own rated memes and reasons in its prompt.
3. The best one that gets its picture is drawn as a meme card (design.meme: a white band with the setup, the picture,
   the punchline last), with a short caption, the credit, hashtags and the signature. Its preview card comes
   preview_minutes before (just to see it, with Post now and Skip, like the news posts) and "vidur-publish" posts it
   at its time with no tap.
The lines that don't move are law and truth, not taste: no AI-made face of a real person, no words a real person never
said (a famous film dialogue is fine), no joke that mocks a religion, caste or community as such. With
pause_on_tragedy, a meme about a subject that is in a death or disaster story today waits a day; every other meme
goes on.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import uuid
import zlib
from pathlib import Path

from .. import ai, db, instagram, keys, net, settings as settings_mod
from . import (aiimage, card, critic, drafts, experiments, igpost, jokes, library, media, memebank, memecard, songs,
               memewriter, night, picks, picture, radar, reel, reels, shelf)

CALENDAR = "india-calendar.yaml"   # in cards/: the dated festivals, fan days, birthdays, releases and seasons
MEME_CARD = "instagram-memes.md"   # in cards/: what the research says about memes in India
STAGGER = 30 * 60                  # each next account's memes come this much later
HOT_FROM_HOUR, HOT_TO_HOUR = 9, 23
HOT_LEAD = 150 * 60                # a hot moment brings the next meme forward only when it is this far away
GAP = 50 * 60                      # never this close to another post on the same account
LATER = 30 * 60                    # a meme whose AI models were busy gets one more try this much later (15 Dec 2026)
INLINE_SOURCE = re.compile(r"\s*\((?:sources?|via|credit)\s*:[^)]*\)", re.I)
SETUP_MAX, PUNCH_MAX = (16, 110), (9, 64)       # words, characters: the top line, and the bottom line when there is one
SMALL_NUMBERS = 12                 # numbers up to this (and years) may be the joke's own ("5 minute aur")
TRAGEDY = re.compile(r"\b(died|dies|dead|death|killed|passes away|passed away|stampede|tragedy|crash(ed)?|accident|"
                     r"disaster|blast|attack|murder\w*|suicide|collapsed?|fire kills|injured)\b", re.I)
REAL_WORDS = re.compile(r"\b(actor|actress|celebrity|cricketer|politician|real person|photo ?realistic|portrait of)\b",
                        re.I)
EXAMPLES_CARD = "meme-examples.md"  # in cards/: real top memes, Vidur's 0/10 ones and the everyday life of each page
LIFE_EACH = 8                      # everyday-life lines shown to the writer per meme
# 8 Dec 2026, his word: "for all things, it can be about pop culture, movies … On gaming things, it should be around
# tech, technology, software development, like tech and gaming kind of thing." instagram.memes.accounts.<slug>.niche
# overrides these.
NICHE = {"films": "Indian pop culture: Bollywood and South films, OTT series, film stars, songs, box office, award shows "
                  "and the life of film fans",
         "gaming": "gaming and tech that every gamer and phone user gets: games and gamers' life, PC and consoles, "
                   "phones and gadgets, apps, Wi-Fi and AI tools as people use them, and coders' life in words every "
                   "coder gets at once"}
SHORT = {"films": "films and pop culture", "gaming": "gaming and tech"}
SIDES = {"films": "Indian film and OTT fans", "gaming": "Indian gamers, tech fans and coders"}

LOOK_PROMPT = (
    'This is a meme made for an Indian Instagram page about {short}. Answer only with JSON: {{"joke": "the joke in one '
    'plain sentence", "shows": "what the picture shows, in a few words", "fits": true if the picture shows the '
    'feeling or the thing the words are about, false if '
    'picture and words have nothing to do with each other, "readable": true if every word can be read easily}}')

PICTURE_PROMPT = (
    'A meme page found this picture. It should be {want}. Your knowledge may be older than today: never say it '
    'is wrong only because you don\'t know this film, game or phone, or its new pictures. But a game\'s picture is never '
    'right for a phone, nor a film star\'s for a gadget, nor another film\'s for a film. Answer only with JSON: '
    '{{"shows": "what the picture shows, in a few words", "right": false if it plainly shows something else (a '
    'screenshot of an app or a website, a chart, a logo, a different thing or person), else true (when you cannot tell who a person is, a photo of a '
    'person is right for a person), "words": true if letters or words are written anywhere in the picture, "mark": '
    'true if a stock-photo watermark or another page\'s logo or handle is on it, "ui": true if a screenshot\'s '
    'buttons are on it (a close ×, a play button, a progress or scroll bar, a phone\'s status bar)}}')
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55]")
QUOTED = re.compile(r'["\u201c\u201d][^"\u201c\u201d]{1,60}["\u201c\u201d]')
MULTI_FRAME = ("choice", "compare", "levels", "then-now", "comic")   # template structures with two or more frames
STILL_WORDS = 5                   # a still's subject is a name: longer is a scene, which is an AI picture's
CHECKS_EACH = 3                   # pictures the check looks at for one still before the option is given up

# --- the settings ---------------------------------------------------------------------------------------------

def on(settings) -> bool:
    return settings.get("instagram.memes.on") is True and int(settings.get("instagram.memes.per_day") or 0) > 0


def accounts(settings) -> dict:
    """slug -> the account's posting settings, for each account of instagram.posts that takes memes."""
    if not on(settings):
        return {}
    own = settings.get("instagram.memes.accounts") or {}
    return {slug: cfg for slug, cfg in igpost.accounts_set(settings).items()
            if (own.get(slug) or {}).get("on", True) is not False}


def side(cfg: dict) -> str:
    return "gaming" if re.search(r"\bgam(e|es|ing|er)\b", str(cfg.get("topic") or ""), re.I) else "films"


def niche_of(settings, slug: str, kind: str) -> str:
    """The page's meme niche: his setting, else the default of its side (8 Dec 2026: memes stay inside the page's
    world)."""
    own = ((settings.get("instagram.memes.accounts") or {}).get(slug) or {}).get("niche")
    return " ".join(str(own).split()) if own else NICHE[kind]


def times_of(settings, slug: str) -> list[str]:
    own = ((settings.get("instagram.memes.accounts") or {}).get(slug) or {}).get("times")
    if own:
        return [str(t) for t in own]
    base = [str(t) for t in settings.get("instagram.memes.times") or ["13:00", "22:00"]]
    order = list(igpost.accounts_set(settings)).index(slug) if slug in igpost.accounts_set(settings) else 0
    out = []
    for t in base:
        hm = igpost._hhmm(t)
        if hm:
            mins = min(23 * 60 + 55, hm[0] * 60 + hm[1] + order * STAGGER // 60)
            out.append(f"{mins // 60:02d}:{mins % 60:02d}")
    return out


class Busy(igpost.SkipSlot):
    """No meme: the AI models were busy (overloaded or too slow). The slot gets one more try half an hour later."""


def limit_words(settings, now: int) -> str:
    """Why no meme, when the free limits stopped it, in words he gets at once (17 Dec 2026, his words: "I didn't get
    much by reading the message"): what ran out, when it comes back, and that he has nothing to do."""
    back = igpost._clock(settings, now + keys.seconds_to_reset("gemini", now))
    return ("the meme writers' free Gemini calls for today are used up on every key, so no AI could write it. They "
            f"come back at {back}, and the next memes are made as usual. Nothing for you to do")


class OutOfLimit(igpost.SkipSlot):
    """No meme: the free AI limits are used up. No more tries for this slot (his word, 15 Dec 2026: "if it's about
    limit reach, then we can skip")."""


def later(conn, meta: str, slug: str, at: int, now: int) -> bool:
    """Move a slot whose models were busy half an hour later, once (his word, 15 Dec 2026: "if this also not work,
    then I think we should retry half an hour later"). False when this slot was already moved (its one retry is
    used). `meta`: memes_later or experiments_later, {"slug@old": new}."""
    moves = db.get_meta(conn, meta) or {}
    if any(k.startswith(f"{slug}@") and int(v) == at for k, v in moves.items()):
        return False
    new_at = at + LATER
    moves = {k: v for k, v in moves.items() if int(k.split("@")[1]) > now - 2 * 86400}
    moves[f"{slug}@{at}"] = new_at
    db.set_meta(conn, meta, moves)
    conn.commit()
    return True


def moved_later(conn, meta: str, slug: str, at: int) -> int:
    """The slot's time after a busy retry moved it (else the slot's own time)."""
    return int((db.get_meta(conn, meta) or {}).get(f"{slug}@{at}", at))


def slots(settings, conn, slug: str, day: dt.date) -> list[int]:
    """The account's meme times that day (the per_day first), with a hot moment's earlier time in place of the slot
    it moved, and a busy retry's later time in place of the slot it moved."""
    per = int(settings.get("instagram.memes.per_day") or 2)
    base = igpost.slots(settings, {"times": times_of(settings, slug)}, day)[:per]
    moved = db.get_meta(conn, "memes_moved") or {}
    # A set: two slots on one minute are one slot, never two memes (14-15 Dec 2026: a hot moment moved the 17:30
    # meme onto 12:30, and 12:30 got two memes with one picture).
    return sorted({moved_later(conn, "memes_later", slug, int(moved.get(f"{slug}@{at}", at))) for at in base})


def planned(settings, conn, slug: str, day: dt.date) -> list[int]:
    """Every time the account has planned that day, made or not: its meme slots (as moved), the day's experiment and
    its news posts' slots. A hot moment keeps GAP from all of them, not only from posts already made (16 Dec 2026)."""
    out = set(slots(settings, conn, slug, day))
    try:
        if experiments.on(settings):
            for at in igpost.slots(settings, {"times": [experiments.time_of(settings, slug)]}, day)[
                    :experiments.per_day(settings)]:
                out.add(moved_later(conn, "experiments_later", slug, at))
    except Exception:                  # noqa: BLE001 - the experiments' settings never stop the memes
        pass
    cfg = igpost.accounts_set(settings).get(slug) or {}
    out.update(igpost.slots(settings, cfg, day))
    return sorted(out)


def _taken(conn, slug: str, at: int, gap: int = GAP) -> bool:
    """Another post of this account near `at`, at its real time: when it went out, else the time it was moved to
    (`/post N 5:30pm`), else its slot. Skipped and failed posts don't count. (7 Dec: #27, moved from 10 AM to 5:30 PM,
    was missed by its slot alone and a meme was moved onto its minute.)"""
    return conn.execute("SELECT 1 FROM ig_posts p LEFT JOIN drafts d ON d.id = p.draft_id WHERE p.account = ? AND "
                        "COALESCE(d.state, '') NOT IN ('skipped', 'failed') AND "
                        "COALESCE(d.posted_at, d.scheduled_at, p.slot_at) BETWEEN ? AND ?",
                        (slug, at - gap, at + gap)).fetchone() is not None


def _move_for_hot(settings, conn, slug: str, now: int) -> str | None:
    """A moment rising right now brings the day's next meme forward (once a day per account). Returns its key."""
    if settings.get("instagram.memes.hot") is False:
        return None
    local = dt.datetime.fromtimestamp(now, settings.tz)
    if not HOT_FROM_HOUR <= local.hour < HOT_TO_HOUR:
        return None
    moved = db.get_meta(conn, "memes_moved") or {}
    day = local.date()
    if any(k.startswith(f"{slug}@") and dt.datetime.fromtimestamp(int(k.split("@")[1]), settings.tz).date() == day
           for k in moved):
        return None
    m = radar.hot(conn, slug, now)
    if not m:
        return None
    lead = int(settings.get("instagram.memes.preview_minutes") or 30) * 60
    new_at = (now + lead + 5 * 60 + 299) // 300 * 300
    per = int(settings.get("instagram.memes.per_day") or 2)
    base = igpost.slots(settings, {"times": times_of(settings, slug)}, day)[:per]
    made = lambda at: conn.execute("SELECT 1 FROM ig_posts WHERE account = ? AND slot_at = ?", (slug, at)).fetchone()
    # A meme slot of its own is already near the hot time: that meme takes the moment and nothing moves, so the day
    # keeps all its memes (14-15 Dec 2026: the 17:30 meme was moved onto 12:30; two memes went out at 12:30 and none
    # at 17:30). Marked as this day's move (onto itself), so it happens once a day like a move.
    near = [at for at in base if abs(at - new_at) < GAP and at > now + 10 * 60 and not made(at)]
    moved = {k: v for k, v in moved.items() if int(k.split("@")[1]) > now - 2 * 86400}
    hot = db.get_meta(conn, "memes_hot") or {}
    hot = {k: v for k, v in hot.items() if int(k.split("@")[1]) > now - 86400}
    if near:
        at = int(moved.get(f"{slug}@{near[0]}", near[0]))
        db.set_meta(conn, "memes_moved", {**moved, f"{slug}@{near[0]}": at})
        db.set_meta(conn, "memes_hot", {**hot, f"{slug}@{at}": m["key"]})
        conn.commit()
        return m["key"]
    nxt = [at for at in base if at > new_at and not made(at)]
    if not nxt or nxt[0] - new_at < HOT_LEAD or _taken(conn, slug, new_at):
        return None
    if any(abs(at - new_at) < GAP for at in planned(settings, conn, slug, day) if at != nxt[0]):
        return None                    # never near another planned meme, experiment or post, made or not
    moved[f"{slug}@{nxt[0]}"] = new_at
    db.set_meta(conn, "memes_moved", moved)
    db.set_meta(conn, "memes_hot", {**hot, f"{slug}@{new_at}": m["key"]})
    conn.commit()
    return m["key"]


def due(settings, conn, now: int) -> list[tuple[str, int]]:
    """(account, slot) for each meme slot whose preview time has come and that has no post yet."""
    lead = int(settings.get("instagram.memes.preview_minutes") or 30) * 60
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    tried = db.get_meta(conn, "memes_tried") or {}
    out = []
    for slug in accounts(settings):
        _move_for_hot(settings, conn, slug, now)
        for at in slots(settings, conn, slug, today):
            if not at - lead <= now < at - 10 * 60:
                continue
            if conn.execute("SELECT 1 FROM ig_posts WHERE account = ? AND slot_at = ?", (slug, at)).fetchone():
                continue
            if int(tried.get(f"{slug}@{at}", 0)) >= 3:
                continue
            if (slug, at) not in out:              # one slot, one meme
                out.append((slug, at))
    return out


NIGHT_HOUR = 1                      # the night job's learning run (vidur-night, "0 1,8 * * *")
NIGHT_CALLS = 3                     # a page's night: one thinking call and up to two designer calls
TEST_CALLS = 2                      # an experiment's own calls before its meme is written: its design when the
#                                   night's failed, and one more for the second try (experiments.TRIES)
NEED_MARGIN = 1.5                   # busy spells and a second drawing cost more calls than the plan


def writer_need(settings, conn, now: int) -> int:
    """About how many calls the meme writer's model still needs before Gemini's day turns (VD-001, 22 Dec 2026): the
    meme slots and experiments not made yet, and each page's night when 1 AM comes first, with half again for busy
    spells. The judge borrows the writer's model only while more is left than this (ai.kept)."""
    pages = accounts(settings)
    if not pages:
        return 0
    end = now + keys.seconds_to_reset("gemini", now)
    lead = int(settings.get("instagram.memes.preview_minutes") or 30) * 60
    tz = settings.tz
    days = sorted({dt.datetime.fromtimestamp(t, tz).date() for t in (now, end)})
    tests_on = experiments.on(settings)
    n = 0

    def open_slot(slug: str, at: int) -> bool:
        return now - lead <= at <= end and not conn.execute(
            "SELECT 1 FROM ig_posts WHERE account = ? AND slot_at = ?", (slug, at)).fetchone()

    for slug in pages:
        for day in days:
            n += memewriter.WRITE_CALLS * sum(open_slot(slug, at) for at in slots(settings, conn, slug, day))
            if tests_on:
                for at in igpost.slots(settings, {"times": [experiments.time_of(settings, slug)]}, day)[
                        :experiments.per_day(settings)]:
                    if open_slot(slug, moved_later(conn, "experiments_later", slug, at)):
                        n += TEST_CALLS + memewriter.WRITE_CALLS
    if tests_on:
        for day in days:
            t = int(dt.datetime.combine(day, dt.time(NIGHT_HOUR), tz).timestamp())
            if now < t <= end:
                n += NIGHT_CALLS * len(pages)
    return int(n * NEED_MARGIN + 0.999)


# --- the material ---------------------------------------------------------------------------------------------

def _date(x) -> dt.date | None:
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    try:
        return dt.date.fromisoformat(str(x).strip()[:10])
    except ValueError:
        return None


def days_today(home, day: dt.date, kind: str | None = None) -> list[dict]:
    """Today's entries of the calendar (cards/india-calendar.yaml) for this side (films, gaming or both)."""
    if not home:
        return []
    path = Path(home) / "cards" / CALENDAR
    if not path.is_file():
        return []
    from ..settings import _read_yaml
    try:
        got = _read_yaml(path.read_text(encoding="utf-8"))
    except Exception:                               # a broken calendar never stops a meme
        return []
    rows = got if isinstance(got, list) else (got or {}).get("days") or [] if isinstance(got, dict) else []
    out = []
    for r in rows:
        if not isinstance(r, dict) or r.get("unconfirmed"):
            continue
        start, until = _date(r.get("date")), _date(r.get("until"))
        if not start or not (start == day or (until and start <= day <= until)):
            continue
        pages = str(r.get("pages") or "both").lower()
        if kind and pages not in ("both", kind):
            continue
        out.append(r)
    return out


def paused(conn, now: int) -> list[str]:
    """Today's death and disaster stories (their words): a meme about the same subject waits a day."""
    rows = conn.execute("SELECT title FROM items WHERE source IN ('news', 'trends') AND COALESCE(published_at, "
                        "first_seen) >= ?", (now - 86400,)).fetchall()
    return [r["title"] for r in rows if TRAGEDY.search(r["title"] or "")]


def _touches(text: str, sad: list[str]) -> bool:
    from ..scout import news as scout_news
    words = scout_news._key_words(text)
    return any(len(words & scout_news._key_words(t)) >= 2 for t in sad)


def news_of(settings, conn, slug: str, cfg: dict, now: int) -> list[dict]:
    """The page's stories of the day, many sites first (posted as news or not: a meme is another post)."""
    from ..scout import news as scout_news
    topics = [str(x) for x in (cfg.get("news_from") or [slug])]
    marks = ",".join("?" * len(topics))
    items = [{"title": r["title"], "url": r["url"] or "", "source": r["publisher"] or "Google News",
              "at": r["published_at"] or r["first_seen"] or 0, "points": 0}
             for r in conn.execute(f"SELECT title, url, publisher, published_at, first_seen FROM items WHERE "
                                   f"source = 'news' AND topic IN ({marks}) AND COALESCE(published_at, first_seen) >= ?",
                                   (*topics, now - 86400))]
    return scout_news.rank(scout_news.group(items), now, [str(cfg.get("topic") or "")])


def recent(conn, slug: str, now: int, days: int = 14) -> list[str]:
    out = []
    for (made,) in conn.execute("SELECT made FROM ig_posts WHERE account = ? AND kind = 'meme' AND slot_at >= ? "
                                "ORDER BY slot_at DESC LIMIT 20", (slug, now - days * 86400)):
        try:
            m = (json.loads(made or "{}").get("meme")) or {}
        except ValueError:
            continue
        if m.get("setup"):
            out.append(f"{m.get('setup')} / {m.get('punch')}")
    return out


def life(home, kind: str, now: int, avoid=()) -> list[str]:
    """A few lines of the page's everyday life (the examples card's "Life" section), a different few each hour."""
    head = "life: films" if kind == "films" else "life: gaming"
    text = _sections(_card(home, EXAMPLES_CARD, 20000), (head,))
    lines = [ln[2:].strip() for ln in text.splitlines() if ln.startswith("- ") and ln[2:].strip() not in avoid]
    if not lines:
        return []
    start = (now // 3600) * LIFE_EACH % len(lines)
    return (lines[start:] + lines[:start])[:LIFE_EACH]


def material(settings, conn, home, slug: str, cfg: dict, now: int, hot_key: str | None = None, avoid=(),
             seen=()) -> dict:
    """What the writer gets: proven ideas from the meme bank, everyday life, moments, news, today's day, the templates,
    the star lines and the context. `avoid`: material keys a trial already used; `seen`: its memes so far."""
    kind = side(cfg)
    day = dt.datetime.fromtimestamp(now, settings.tz).date()
    sad = paused(conn, now) if settings.get("instagram.memes.pause_on_tragedy") is not False else []
    moments = [m for m in radar.open_moments(conn, now, slug, hours=24) if not _touches(
        f"{m['title']} {m.get('subject') or ''}", sad)]
    if hot_key:
        moments.sort(key=lambda m: m["key"] != hot_key)
    stories = [s for s in news_of(settings, conn, slug, cfg, now) if not _touches(s["title"], sad)][:6]
    greeted = (db.get_meta(conn, "memes_greeted") or {}).get(slug) == day.isoformat()
    days = days_today(home, day, kind)
    greet = [d for d in days if d.get("greet")] if not greeted else []
    return {"kind": kind, "niche": niche_of(settings, slug, kind), "moments": moments[:5], "news": stories[:4],
            "days": days, "greet": greet, "ideas": memebank.ideas(conn, slug, kind, now, 8, avoid),
            "life": life(home, kind, now, avoid), "templates": shelf.shortlist(conn, kind, 16, now),
            "hot": hot_key or "", "recent": recent(conn, slug, now) + list(seen or [])}


ASK_SKIP = set("the and for with from this that about meme memes post news make him her his its par pe ka ki ke "
               "aaj new trending".split())
PROFILE_PAGES = re.compile(r"(?i)^https?://([\w-]+\.)*(linkedin\.com/(in|pub)/|crunchbase\.com/person|zoominfo\.com|"
                           r"rocketreach\.co|contactout\.com)")


def _ask_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if (len(w) >= 3 or w.isdigit()) and w not in ASK_SKIP}


def about(topic: str, text: str) -> bool:
    """Whether a search result is about the topic: at least half of the topic's words are in it (9 Dec 2026: a search
    for a gaming streamer in Bigg Boss, with his real name, brought three LinkedIn pages of other men of that name, and the
    meme made from them had nothing of Scout in it)."""
    want = _ask_words(topic)
    return not want or 2 * len(want & _ask_words(text)) >= len(want)


def only_asked(mat: dict, found: dict) -> dict:
    """A meme he asked for is made from what the web says about his topic, with the templates and the proven ideas
    (their shapes, remade on his topic: the one good meme on his topic of 9 Dec 2026 was one); the day's other material
    stays out (that day, with fan life, moments and news still in, 12 of 13 options on his topic were about mom and the
    Wi-Fi, GPU prices or Salman)."""
    return {**mat, "asked": found, "life": [], "moments": [], "news": [], "greet": [], "days": [], "hot": ""}


def asked(settings, conn, topic: str, now: int) -> dict:
    """The material for a meme he asked for in the chat on a topic (9 Dec 2026, his word: "I asked him to make memes on
    … It says I don't have necessary tool"): the news headlines about it (Google News, the last week, else the
    last month) and what a web search says, only what is about the topic and never a person's profile page. Raises
    igpost.SkipSlot when nothing could be found."""
    from .. import websearch
    from ..scout import news as scout_news
    topic = " ".join(str(topic or "").split())[:200]
    facts, url, why = [], "", ""
    for hours in (24 * 7, 24 * 30):
        try:
            heads = [x for x in scout_news.google_news(topic, "en", hours) if about(topic, x["title"])]
        except (net.NetError, ValueError):
            heads = []
        if heads:
            heads.sort(key=lambda x: -(x.get("at") or 0))
            facts += [f"{x['title']} ({x['source']})" for x in heads[:4]]
            url = heads[0]["url"]
            break
    results, _, why = websearch.search_full(settings, conn, topic, None, now, counter="websearch_day:memes")
    for r in results:
        if PROFILE_PAGES.search(r.get("url") or "") or not about(topic, f"{r['title']} {r['content']}"):
            continue
        facts.append(f"{r['title']}: {r['content']}")
        url = url or r.get("url") or ""
    if not facts:
        raise igpost.SkipSlot(f"nothing about '{topic}' could be found on the web ({why or 'no results'})")
    return {"topic": topic, "facts": facts[:6], "url": url}


def with_facts(settings, conn, pool, topic: str, now: int) -> dict:
    """asked(), plus the fact sheet the writer and the truth check read (10 Dec 2026: "have the idea and context about
    the meme")."""
    found = asked(settings, conn, topic, now)
    conn.commit()
    found["sheet"] = memewriter.fact_sheet(settings, pool, found["topic"], found["facts"])
    return found


LISTING = 7000                     # characters of material the writer gets, the most useful parts first


def _listing(mat: dict, conn, most: int = LISTING, templates: bool = True) -> str:
    """The material for the writer. When it is too long, the least useful parts lose their last lines first: proven
    ideas, the templates, everyday life and the recent memes come before the day, the moments and the news (8 Dec 2026:
    the old order and a plain cut at 5,600 characters left the templates out entirely, so the writer made up template
    names)."""
    parts: dict[str, tuple[str, list[str]]] = {}
    if mat.get("asked"):              # the fact sheet first: the only truth about the people (10 Dec 2026)
        sheet = memewriter.sheet_lines(mat["asked"].get("sheet") or {})
        parts["asked"] = (f"ASKED (he asked for a meme on this: {mat['asked']['topic']})." +
                          (" FACTS (the only truth about these people; never say or imply more):" if sheet else
                           " What the web says now:"),
                          sheet + (["What the web says now:"] if sheet else []) +
                          [f"A{n}. {x}" for n, x in enumerate(mat["asked"]["facts"], 1)])
    if mat.get("ideas"):
        parts["proven"] = ("PROVEN (memes doing much better than usual on other pages right now; remake the idea for "
                           "this page with its shape and punchline):",
                           [memebank.line_of(n, i) for n, i in enumerate(mat["ideas"], 1)])
    if mat["templates"] and templates:
        parts["templates"] = ("TEMPLATES (classic reaction stills; write the id exactly as it is here):",
                              [shelf.line_of(t) for t in mat["templates"]])
    if mat.get("life"):
        parts["life"] = ("LIFE (everyday life of the page's fans):",
                         [f"L{n}. {x}" for n, x in enumerate(mat["life"], 1)])
    if mat["recent"]:
        parts["recent"] = ("RECENT MEMES on this page (never repeat these jokes):",
                           [f"- {x}" for x in mat["recent"][:12]])
    if mat["greet"]:
        parts["day"] = ("DAY (today, greet the followers in the first option, in the page's own style):",
                        [f"- {d.get('name')}: {d.get('angle') or ''}" for d in mat["greet"]])
    other = [d for d in mat["days"] if not d.get("greet")]
    if other:
        parts["also"] = ("ALSO TODAY:", [f"- {d.get('name')}: {d.get('angle') or ''}" for d in other])
    if mat["moments"]:
        parts["moments"] = ("MOMENTS (trending in India now; only for a joke everyone gets):", [
            f"M{n}. {m['title']}{' [HOT]' if m['key'] == mat['hot'] else ''} ({m['state']}): {m.get('about') or ''}"
            f"{' Line everyone repeats: ' + m['line'] if m.get('line') else ''}" for n, m in enumerate(mat["moments"], 1)])
    text = " ".join([m["title"] + " " + (m.get("subject") or "") for m in mat["moments"]] +
                    [s["title"] for s in mat["news"]])
    lines = shelf.star_lines(conn, text)
    if lines:
        parts["stars"] = ("STAR LINES (the stars in the material, their own famous lines):", lines)
    if mat["news"]:
        parts["news"] = ("NEWS (the page's stories today):", [
            f"N{n}. {s['title']} ({', '.join(sorted(s['sources']))[:60]})" for n, s in enumerate(mat["news"], 1)])
    out, left = [], most
    for key in ("asked", "proven", "templates", "life", "recent", "day", "also", "moments", "stars", "news"):
        if key not in parts:
            continue
        head, rows = parts[key]
        size, keep = len(head) + 2, []
        for row in rows:
            if size + len(row) + 1 > left:
                break
            keep.append(row)
            size += len(row) + 1
        if keep:
            out.append(head + "\n" + "\n".join(keep))
            left -= size
    return "\n\n".join(out)


def real_facts(mat: dict) -> str:
    """What is true about the real people in the material, for the truth check: the fact sheet and the sources of a
    meme he asked for, the moments and the news of the day."""
    a = mat.get("asked") or {}
    rows = memewriter.sheet_lines(a.get("sheet") or {}) + [f"- {x}" for x in a.get("facts") or []]
    if a:
        rows.insert(0, f"His request: {a.get('topic')}")
    rows += [f"- {m['title']}: {m.get('about') or ''}{' Line everyone repeats: ' + m['line'] if m.get('line') else ''}"
             for m in mat.get("moments") or []]
    rows += [f"- {s['title']}" for s in mat.get("news") or []]
    return "\n".join(rows)


def _facts(mat: dict) -> str:
    return " ".join(list((mat.get("asked") or {}).get("facts") or []) + [(mat.get("asked") or {}).get("topic") or ""] +
                    memewriter.sheet_lines((mat.get("asked") or {}).get("sheet") or {}) +
                    [f"{i.get('words') or ''} {i.get('joke') or ''}" for i in mat.get("ideas") or []] +
                    list(mat.get("life") or []) +
                    [f"{m['title']} {m.get('about') or ''} {m.get('line') or ''}" for m in mat["moments"]] +
                    [s["title"] for s in mat["news"]] + [f"{d.get('name')} {d.get('angle') or ''}" for d in mat["days"]] +
                    [f"{t.get('line')} {t.get('short')} {t.get('source')}" for t in mat["templates"]])


# --- writing and judging --------------------------------------------------------------------------------------

def _card(home, name: str, most: int) -> str:
    p = Path(home) / "cards" / name if home else None
    try:
        return p.read_text(encoding="utf-8").strip()[:most] if p and p.is_file() else ""
    except OSError:
        return ""


def _sections(text: str, heads: tuple) -> str:
    """The card's sections whose heading starts with one of `heads` (the writer gets only what it needs: AI calls
    stay under ai.max_tokens_per_call, which keeps them inside the free plans' limits)."""
    out = []
    for part in re.split(r"(?m)^(?=## )", text):
        if part.startswith("## ") and part[3:].lower().startswith(heads):
            out.append(part.strip())
    return "\n\n".join(out)


MEME_PARTS = ("what a meme post", "the three kinds", "the recipe", "the lines that don't move")


def rules_for_memes(home, conn) -> str:
    """His words on memes (the meme card's "His words" section; it left the style card on 8 Dec so the news writer's
    call fits under the size cap again) and his Instagram rules (/rule and the lessons of his changes)."""
    from .. import learn
    parts = [_sections(_card(home, MEME_CARD, 12000), ("his words",)),
             learn.block(conn, "instagram") if conn is not None else ""]
    return "\n\n".join(x for x in parts if x)


def examples(home, most: int = 2600) -> str:
    """The examples card for the writers: his own ratings first (his taste is the scarcest input), then the good and
    the bad memes."""
    card = _card(home, EXAMPLES_CARD, 24000)
    text = "\n\n".join(x for x in (_sections(card, (h,)) for h in ("aman's ratings", "good memes", "bad memes")) if x)
    return f"EXAMPLES:\n{text[:most]}\n" if text else ""


def _seen_as(conn, o: dict) -> str:
    """The meme as a viewer sees it: its words and what its picture shows (no notes, no material)."""
    def pic(how: str) -> str:
        what, _, arg = how.partition(":")
        if what == "template":
            t = shelf.get(conn, arg) or {}
            if (t.get("origin") or "shelf") != "shelf":
                about = (t.get("scene") or t.get("meaning") or "")[:140]
                return f"the well-known meme template '{t.get('short') or arg}' ({about})"
            return f"a well-known reaction still: {t.get('scene') or t.get('when') or arg}"
        if what == "still":
            return f"a picture of {arg.split('|')[0]}"
        return f"a drawn picture: {arg}"
    kind = str(o.get("picture") or "").lower()
    if kind == "two":
        panels = [p for p in o.get("panels") or [] if isinstance(p, dict)][:2]
        shown = "two pictures side by side: " + " and ".join(
            f"\"{p.get('label')}\" ({pic(str(p.get('picture') or ''))})" for p in panels)
    elif kind == "template":
        shown = pic(f"template:{o.get('template')}")
    elif kind == "still":
        shown = pic(f"still:{o.get('subject')}")
    else:
        shown = pic(f"ai:{o.get('ai_picture')}")
    words = f"Words on top: \"{o.get('setup')}\""
    if o.get("punch"):
        words += f" / at the bottom: \"{o.get('punch')}\""
    labels = [str(x) for x in o.get("labels") or [] if str(x).strip()] if isinstance(o.get("labels"), list) else []
    if labels:
        words += " / labels on the picture: " + ", ".join(f'"{x}"' for x in labels[:6])
    return f"{words}. Picture: {shown}."


def think(settings, conn, home, pool, slug: str, mat: dict, now: int, change: str = "",
          media: str = "still", experiment: dict | None = None) -> tuple[list, list]:
    """Meme engine v2 (1.16.0, memewriter.py; his yes, 9 Dec 2026 night): the strong writer writes many memes on the
    material, code checks each, the judge shortlists and then compares every pair in both orders, with his own rated
    memes and reasons in its prompt. Returns (the memes that passed, best first; every meme written, with its faults)."""
    name = igpost.account_name(settings, conn, slug)
    kind = mat["kind"]
    niche = mat.get("niche") or NICHE[kind]
    extra = ""
    week, rules = radar.week_note(home)[:900], rules_for_memes(home, conn)[:2400]
    if week:
        extra += f"\n\nTHIS WEEK IN INDIAN MEMES:\n{week}"
    if rules:
        extra += f"\n\nHIS WORDS AND RULES (follow them first):\n{rules}"
    if change:
        extra += f"\n\nHIS CHANGE FOR THIS MEME (do what he says): {change}"
    if experiment:                   # today's experiment (12 Dec 2026): every meme in the one new style
        extra += experiments.extra_for(experiment)
    else:
        styles = experiments.kept_text(conn, slug)
        if styles:                   # styles he kept from experiments: the writer may use one when it fits
            extra += ("\n\nSTYLES HE KEPT FROM EARLIER EXPERIMENTS (use one when it fits the material best; never "
                      f"force it):\n{styles}")
    learned = night.lessons_text(conn, slug)
    if learned:                      # the night's lessons (1.18.0): from his picks, his ratings and the numbers
        extra += ("\n\nWHAT VIDUR LEARNED LATELY (his own notes from the last nights, from the memes the owner sent "
                  f"as great and his ratings; follow them when they fit, his words and rules above come first):\n"
                  f"{learned}")
    if mat.get("asked"):
        extra += (f"\n\nHE ASKED FOR A MEME ON THIS: {mat['asked']['topic']}. Every meme is about it (material "
                  "ASKED), built on the FACTS listed under ASKED and on what fans of the page feel about it, from "
                  "the page's own angle: on a page about something else, its fans' side of the news (his word, 10 Dec "
                  "2026: Scout OP in Bigg Boss, the gaming angle for the gaming page, the Bigg Boss angle for the "
                  "pop-culture page). Never a meme on anything else, and never a cause, motive or relationship the "
                  "FACTS do not state.")
    if media == "gif":
        extra += ("\n\nTHESE MEMES ARE REELS: every one uses one of the TEMPLATES above (they are short moving "
                  "GIFs); no still, no two pictures.")
    listing = _listing(mat, conn, templates=False)
    templates, shown = memewriter.templates_for(conn, media, now=None if change else now,   # a change keeps its own
                                                skip=mat.get("used_templates") or (), liked=picks.liked(conn, slug))
    his = his_ratings(home)
    try:
        options = memewriter.write(settings, pool, name, niche, listing, templates,
                                   memewriter.donors(conn, kind, now), his, extra, today=today_words(settings, now))
    except memewriter.NoMemes as e:
        if e.why == "busy":
            raise Busy("no AI could write memes: the AI models were busy") from None
        if e.why == "limit":
            raise OutOfLimit(limit_words(settings, now)) from None
        raise igpost.SkipSlot("no AI could write memes") from None
    conn.commit()
    facts, names = _facts(mat), _real_names(conn, mat)
    ids = {r[0] for r in conn.execute("SELECT id FROM meme_templates WHERE state != 'bad' AND harm = 0")}
    options = memewriter.unique([memewriter.normal(conn, o) for o in options])
    for o in options:
        o["faults"] = problems(o, facts, names, ids) + jokes.faults(conn, o)
        if o["picture"] == "template" and shelf._id(o.get("template") or "") in ids and \
                shelf._id(o.get("template") or "") not in shown:
            o["faults"].append("a template the writer was not shown (no kept picture)")
        if mat.get("asked") and not on_topic(o, mat["asked"]["topic"]):
            o["off_topic"] = True    # by its words alone; the truth check's AI decides (10 Dec 2026: "Rockstar's
            #                          release cycle: Hum amar hain" was thrown out on GTA 6 Online's delay)
        if media == "gif" and (o["picture"] != "template" or
                               ((shelf.get(conn, o.get("template") or "") or {}).get("kind") or "still") != "gif"):
            o["faults"].append("a Reel needs one of the GIF templates")
    topic = (mat.get("asked") or {}).get("topic") or ""
    pending, short = [o for o in options if not o["faults"]], []
    for _ in range(TRUTH_ROUNDS):    # the judge's shortlist first, then the truth check on it alone (12 Dec 2026:
        if not pending or len(short) >= SHORT_ENOUGH:          # Gemini's free keys take 20 calls a day each)
            break
        batch = memewriter.shortlist(settings, pool, his, pending, keep=memewriter.SHORTLIST)
        pending = [o for o in pending if all(o is not b for b in batch)]
        real = [o for o in batch if mat.get("asked") or o["material"][:1] in ("M", "N")]
        if real:                     # memes on real people: true to the facts (10 Dec 2026, his ratings of #55, #56)
            memewriter.true_to_facts(settings, pool, real_facts(mat), real, topic=topic)
        for o in batch:              # about his request: the checker's word, else the words' (with no answer)
            if topic and (o.get("about") is False or (o.get("about") is None and o.get("off_topic"))):
                o["faults"].append(f"not about what he asked for ({topic[:60]})")
        short += [o for o in batch if not o["faults"]]
    for o in options:                # the rest, unchecked: off his topic by their words (for why_none's line)
        if o.pop("off_topic", False) and topic and o.get("about") is None and \
                not any(f.startswith("not about what he asked") for f in o["faults"]):
            o["faults"].append(f"not about what he asked for ({topic[:60]})")
    conn.commit()
    if not short:
        return [], options
    ranked = memewriter.rank(settings, pool, his, short, kind)
    for o in ranked:
        o["score"] = (o.get("beats_bar") or []).count(True)
    return ranked, options


TRUTH_ROUNDS = 2                  # shortlists checked for truth at most, the second only when the first left too few
SHORT_ENOUGH = 3                  # memes left after the truth check that are enough to compare


def today_words(settings, now: int) -> str:
    """The day as words for a prompt: "Saturday 12 December 2026" (his time zone)."""
    d = dt.datetime.fromtimestamp(now, settings.tz)
    return f"{d:%A} {d.day} {d:%B %Y}"


def his_ratings(home, most: int = 9000) -> str:
    """His ratings of earlier memes with his reasons (the examples card's "Aman's ratings" sections, newest first):
    the writer learns his taste from them and the judge judges as he would."""
    return _sections(_card(home, EXAMPLES_CARD, 24000), ("aman's ratings",))[:most]


def why_none(options: list[dict]) -> str:
    """Why none of the memes written on his topic could go, in a line for him: the commonest faults first."""
    from collections import Counter
    got = Counter()
    for o in options:
        for f in o.get("faults") or []:
            got[re.sub(r" \(.*", "", f)] += 1
    top = "; ".join(f"{k} ({v} of {len(options)})" for k, v in got.most_common(3))
    return f"none of the {len(options)} memes written was good enough" + (f": {top}" if top else "")


def look(settings, pool, home, image: str, kind: str) -> dict | None:
    """The last look (8 Dec 2026): the drawn meme shown to the AI that sees pictures, with no notes. None when no
    such AI answers (the meme then goes as the jury chose)."""
    got = critic._see(settings, pool, home, image, LOOK_PROMPT.format(short=SHORT[kind]), max_out=250)
    return got if isinstance(got, dict) else None


# The last look (10 Dec 2026, his ratings of the third Gemini trial: 4 of 7 he would not post). The strong model sees
# the finished picture as a follower scrolling past sees it, with no notes, and scores it as he would. "Hum amar hain"
# under "GTA 5 Online (launched 2 weeks after game)" (the joke "doesn't land"), Sara's "I wish you peace and distance"
# ("I didn't get it … is that Sara said that to someone or posted that"), "Scout OP driving" on the car ("you don't
# have to explicitly say driving") and Scout's words on Bhushan ("this template only suits … dekh raha hai Binod") are
# the kinds it must stop. NVIDIA's look (above) only says whether the picture fits the words.
LAST_LOOK_SYSTEM = (
    "You are the last look before a meme goes out on {page}, an Indian Instagram page about {niche}, for Indians aged "
    "16 to 30 who read Hinglish. You see only the finished picture, as a follower scrolling past sees it, with no notes. "
    "You know Indian meme templates, films, shows, games and their famous lines.\n"
    "Today is {today}.{news} Your own knowledge may be older than today: never judge whether the news is true or has "
    "happened yet (a game you think is unreleased may be out now); judge only whether the meme is clear and funny.\n"
    "Answer as that follower, honestly:\n"
    "- joke: the joke in one plain sentence, as you got it.\n"
    "- who: when a line is said on the picture, who says it to whom in the meme's story; '' when none.\n"
    "- about: the news, show, game or everyday thing it is about.\n"
    "- unclear: what a follower would not get or would trip on, or ''. For example: news or a quote the meme does not "
    "explain (whose words, said to whom); a top line that does not lead to the turn; a template's own famous line "
    "changed into words its speaker would never say, or someone else's words put in his mouth; a label that says what "
    "the picture already shows (\"driving\" on a car that is swerving) or repeats another label; a motive or a word "
    "about real people a follower knows is wrong; wording nobody really says; a wrong date or number.\n"
    "- clear: true only when a follower gets the joke within two seconds from the picture alone, knowing only what most "
    "fans of the page know.\n"
    "- score: 1 to 10, as the owner would rate it, judged from his ratings and reasons below; 7 or more only for a "
    "meme people would send to a friend at once.\n\n"
    "THE OWNER'S RATINGS, WITH HIS REASONS:\n{his}\n\n"
    'Answer only with JSON: {{"joke": "...", "who": "...", "about": "...", "unclear": "...", "clear": true, '
    '"score": 5}}')
LAST_LOOK_PASS = 6               # the score the last look must give (with "clear") for the meme to go. 5 until 12 Dec
#                                  2026: in the fourth trial it gave 5 to the two memes he called weak (#1 Baburao, 2-3
#                                  for #10 Evil Kermit: "I need to read it twice, thrice") and 6-7 to those he rated 6-8


def last_look(settings, pool, home, image: str, page: str, niche: str, his: str, today: str = "",
              news: str = "") -> dict | None:
    """The last look: Gemini sees the drawn meme cold and says what a follower gets and how he would rate it. Returns
    its answer with "by" and "ok" (clear and scored LAST_LOOK_PASS or more), or None when no Gemini model answered (the
    meme then goes on NVIDIA's look alone, as before)."""
    if pool is None:
        return None
    small = card.small_copy(settings, image, str(Path(home) / "out" / "instagram" / "photos" /
                                                 f"{Path(image).stem}-last.jpg"), most=1080)
    if not small:
        return None
    try:
        data = Path(small).read_bytes()
    finally:
        Path(small).unlink(missing_ok=True)
    try:
        reply = ai.ask("Look at this meme and answer.", settings=settings, pool=pool, role="meme_judge",
                       system=LAST_LOOK_SYSTEM.format(
                           page=page, niche=niche, his=his or "(none yet)", today=today or "not known",
                           news=(f" What this week's fans of the page already know (take it as true): {news}"
                                 if news else "")),
                       want_json=True, max_out=3000, temperature=0.1, cap=memewriter.CAP, image=data)
    except ai.AIError:
        return None
    got = memewriter._json(reply.text)
    if not isinstance(got, dict):
        return None
    try:
        score = max(1, min(10, int(round(float(got.get("score"))))))
    except (TypeError, ValueError):
        score = 0
    clear = got.get("clear") is True or str(got.get("clear")).lower() == "true"
    return {**{k: " ".join(str(got.get(k) or "").split())[:300] for k in ("joke", "who", "about", "unclear")},
            "clear": clear, "score": score, "ok": clear and score >= LAST_LOOK_PASS,
            "by": f"{reply.service} {reply.model}"}


def seen_cold(settings, conn, home, pool, slug: str, mat: dict, o: dict, image: str) -> str:
    """The last look and whether the joke landed, on a drawn meme (sets o["last_look"] and o["landed"]). Returns why
    it may not go, or "" when it may (also when no Gemini model answered: then NVIDIA's look alone, as before)."""
    top = str(o.get("setup") or o.get("dialogue") or "")[:40]
    _, item = _item(mat, o)
    news = str((item or {}).get("title") or "") if item and _item(mat, o)[0] in ("moment", "news", "asked") else ""
    o["last_look"] = last_look(settings, pool, home, image, igpost.account_name(settings, conn, slug),
                               mat.get("niche") or NICHE[mat["kind"]], his_ratings(home),
                               today=today_words(settings, int(time.time())), news=news[:300])
    seen = o["last_look"]
    if not seen:
        return ""
    if not seen["ok"]:
        return (f"the last look gave it {seen['score']}/10" + ("" if seen["clear"] else ", not clear") +
                (f": {seen['unclear'][:90]}" if seen.get("unclear") else "") + f" ('{top}')")
    o["landed"] = memewriter.landed(settings, pool, o, seen, (mat.get("asked") or {}).get("topic") or "")
    if o["landed"] and not o["landed"]["landed"]:
        return f"the joke did not land: the follower missed {o['landed']['missed'][:90] or 'its turn'} ('{top}')"
    return ""


def _real_names(conn, mat: dict) -> set[str]:
    names = {s.lower() for s in shelf.stars(conn)}
    for t in mat["templates"]:
        names |= {x.strip().lower() for x in re.findall(r"\(([^)]+)\)", t.get("who") or "")}
    for m in mat["moments"]:
        if m.get("subject"):
            names.add(m["subject"].lower())
    return {n for n in names if len(n) > 3}


def problems(o: dict, facts: str, names: set[str], shelf_ids: set[str]) -> list[str]:
    """What code finds wrong with one option ([] when it may go)."""
    out = []
    setup, punch = str(o.get("setup") or "").strip(), str(o.get("punch") or "").strip()
    said = str(o.get("dialogue") or "").strip()
    if not setup:
        out.append("no top line")
    if DEVANAGARI.search(f"{setup} {punch} {said}"):
        out.append("words in Devanagari: his followers type Hinglish in Roman letters")   # 8 Dec 2026, third trial
    if len(setup.split()) > SETUP_MAX[0] or len(setup) > SETUP_MAX[1]:
        out.append("top line too long")
    if punch and (len(punch.split()) > PUNCH_MAX[0] or len(punch) > PUNCH_MAX[1]):
        out.append("bottom line too long")
    if said and (len(said.split()) > PUNCH_MAX[0] + 4 or len(said) > PUNCH_MAX[1] + 24):
        out.append("the dialogue is too long for a subtitle")
    have = set(igpost.NUMBER.findall(facts.replace(",", "")))
    year = time.gmtime().tm_year
    for n in igpost.NUMBER.findall(f"{setup} {punch} {said}".replace(",", "")):
        if n not in have and not (float(n) <= SMALL_NUMBERS or year - 60 <= float(n) <= year + 2):
            out.append(f"the number {n} is not in the material")
    for y in sorted(set(re.findall(r"\b(20\d\d)\b", f"{setup} {punch} {said} {o.get('caption') or ''}"))):
        if year - 3 <= int(y) < year and y not in have:                       # 12 Dec 2026: "Coding in 2025:"
            out.append(f"the year {y} is past: it is {year} now")
    kind = str(o.get("picture") or "").lower()
    if kind == "template" and shelf._id(o.get("template") or "") not in shelf_ids:
        out.append("no such template")
    if kind == "still" and not str(o.get("subject") or "").strip():
        out.append("a still with no subject")
    elif kind == "still" and len(str(o.get("subject")).split()) > STILL_WORDS:
        out.append("a still of a scene, not of a named person, film, show or game")   # a web search for a scene
        #   brings stock photos with watermarks (8 Dec 2026): a scene is an AI picture
    if kind == "ai":
        prompt = str(o.get("ai_picture") or "").lower()
        if not prompt.strip():
            out.append("an AI picture with no scene")
        elif REAL_WORDS.search(prompt) or any(re.search(rf"\b{re.escape(n)}\b", prompt) for n in names):
            out.append("an AI picture of a real person")
    panels = [p for p in o.get("panels") or [] if isinstance(p, dict)]
    if kind == "two" and len(panels) < 2:
        out.append("two pictures with less than two")
    for p in panels[:2] if kind == "two" else []:
        how, _, arg = str(p.get("picture") or "").partition(":")
        if how.strip() == "still" and len(arg.split()) > STILL_WORDS:
            out.append("a still of a scene, not of a named person, film, show or game")
        elif how.strip() == "ai" and (REAL_WORDS.search(arg.lower()) or
                                      any(re.search(rf"\b{re.escape(n)}\b", arg.lower()) for n in names)):
            out.append("an AI picture of a real person")
    if kind not in ("template", "still", "ai", "two"):
        out.append("no picture chosen")
    return out


# --- the picture ----------------------------------------------------------------------------------------------

def _want(subject: str, kind: str) -> str:
    if kind == "person":
        return f"a photo of {subject}, a real person"
    if kind in ("movie", "tv", "game"):
        return f"a still, poster or picture from {subject} (a {'film' if kind == 'movie' else kind})"
    return f"a picture of {subject}"


def checked(settings, pool, home, path: str, want: str, ai_made: bool = False) -> tuple[bool, dict | None]:
    """The picture check before drawing (8 Dec 2026: a real person's "still" was a video editor's screenshot, and an
    AI picture had a misspelt word in it, a third carried a stock site's watermark): the AI that sees pictures says
    what it shows. A wrong picture is never used, nor one with a watermark or another page's mark, nor an AI picture
    with anything written in it. With no answer the picture goes, as before."""
    got = critic._see(settings, pool, home, path, PICTURE_PROMPT.format(want=want), max_out=600)
    if not isinstance(got, dict):
        return True, None
    if got.get("right") is False or got.get("mark") is True or got.get("ui") is True or \
            (ai_made and got.get("words") is True):          # "ui": A3's stray close × of the 9 Dec trial
        return False, got
    return True, got


def _still_of(settings, conn, home, pool, subject: str, kind: str, stem: str, now: int) -> dict | None:
    """A real picture of the subject never used before, that the picture check passed: TMDB's or Steam's (not for a
    person), else the web's pictures of it."""
    answer = {"subject": subject, "subject_kind": kind}
    avoid = igpost.used_pictures(conn, now)
    want, looked = _want(subject, kind), 0
    for where in (("tmdb", "steam"), ()):
        if where and kind == "person":
            continue
        extra = () if where else igpost.subject_images(settings, conn, answer, now)
        found = picture.gather(settings, home, answer, {}, [], [], stem, order=list(where), avoid=avoid,
                               extra=extra, most=4)
        fresh = igpost.fresh(settings, conn, home, found, subject, now)
        fresh = sorted(fresh, key=lambda p: -_area(p.get("path")))      # the sharpest first (his word, 9 Dec 2026:
        fresh = [p for p in fresh if _area(p.get("path")) >= SMALLEST ** 2] or fresh[:1]   # "higher picture quality")
        for p in fresh:
            if looked >= CHECKS_EACH:
                return None
            looked += 1
            ok, got = checked(settings, pool, home, p["path"], want)
            if ok:
                return {**p, "subject": subject, "check": got}
    return None


SMALLEST = 480                    # a still under this many pixels on its short side is soft on a 1080 card


def pixels(path) -> tuple[int, int]:
    """A JPEG's, PNG's, GIF's or WebP's width and height, read from its first bytes (Hermes' Python has no Pillow);
    (0, 0) when unknown."""
    import struct
    try:
        with open(path, "rb") as f:
            head = f.read(64 * 1024)
    except (OSError, TypeError):
        return 0, 0
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
        return struct.unpack(">II", head[16:24])
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", head[6:10])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        kind = head[12:16]
        if kind == b"VP8 " and len(head) >= 30:
            w, h = struct.unpack("<HH", head[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if kind == b"VP8L" and len(head) >= 25:
            b = head[21:25]
            return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
        if kind == b"VP8X" and len(head) >= 30:
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
    if head[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            i += 2 + struct.unpack(">H", head[i + 2:i + 4])[0]
    return 0, 0


def _area(path) -> int:
    """How big the picture is (its short side squared, so a thin strip never wins)."""
    w, h = pixels(path)
    return min(w, h) ** 2


def _one(settings, conn, home, pool, how: str, stem: str, now: int) -> dict | None:
    """One picture from "template:<id>", "still:<name>" or "ai:<scene>"."""
    what, _, arg = how.partition(":")
    arg = arg.strip()
    if what == "template":
        path = shelf.still(settings, conn, home, pool, arg, now)
        t = shelf.get(conn, arg)
        credit = (t or {}).get("source") or "" if ((t or {}).get("origin") or "shelf") == "shelf" else ""
        return {"path": path, "credit": credit, "by": "", "template": shelf._id(arg),
                "spots": jokes.spots_of(t or {})} if path else None
    if what == "still":
        name, _, kind = arg.partition("|")
        return _still_of(settings, conn, home, pool, name, kind or "other", stem, now)
    if what == "ai":
        scene = " ".join(QUOTED.sub("", arg).split())      # words the scene quotes would be drawn, misspelt
        for k in range(2):                                 # once more when the first has something written in it
            out = str(Path(home) / "out" / "memes" / f"{stem}-ai{'-2' if k else ''}.jpg")
            path = aiimage.make(settings, conn, scene + (" Nothing written anywhere." if k else ""), out, now=now)
            if not path:
                return None
            ok, got = checked(settings, pool, home, path, f"an illustration of this scene: {scene}", ai_made=True)
            if ok:
                return {"path": path, "credit": "", "by": "AI picture", "ai": True, "check": got}
        return None
    return None


def pictures(settings, conn, home, pool, o: dict, stem: str, now: int) -> list[dict]:
    """The option's picture(s), or [] when it can't be had (the next option is tried)."""
    kind = str(o.get("picture") or "").lower()
    if kind == "template":
        got = _one(settings, conn, home, pool, f"template:{o.get('template')}", stem, now)
    elif kind == "still":
        got = _one(settings, conn, home, pool, f"still:{o.get('subject')}|{o.get('subject_kind') or 'other'}", stem, now)
    elif kind == "ai":
        got = _one(settings, conn, home, pool, f"ai:{o.get('ai_picture')}", stem, now)
    elif kind == "two":
        two = []
        for k, p in enumerate([p for p in o.get("panels") or [] if isinstance(p, dict)][:2]):
            how = str(p.get("picture") or "")
            if how.startswith("still:"):
                how += "|" + str(o.get("subject_kind") or "other")
            one = _one(settings, conn, home, pool, how, f"{stem}-{k}", now)
            if not one:
                return []
            two.append({**one, "label": str(p.get("label") or "")[:24]})
        return two
    else:
        got = None
    return [got] if got else []


# --- making one meme ------------------------------------------------------------------------------------------

def _caption(o: dict, credit: str, cfg: dict, signature: str) -> str:
    text = INLINE_SOURCE.sub("", str(o.get("caption") or "").replace("\\n", "\n"))   # the Source line says it once;
    #   a "\n" the AI wrote as two letters is a new line (8 Dec: "instead of actual new line we can see \n there")
    body = "\n".join(ln.rstrip() for ln in text.strip().splitlines()
                     if ln.strip() and not igpost.CREDIT_LINE.search(ln.strip()) and not igpost.BAIT.search(ln))
    if not body:
        body = igpost.ASK_LINE
    tags = igpost.tags({"hashtags": o.get("hashtags") or []}, cfg)
    parts = [body, credit, " ".join(tags)]
    return drafts.signed("\n\n".join(p for p in parts if p), signature)


def _credit(o: dict, pics: list[dict], mat_item: dict | None) -> str:
    lines = []
    if mat_item and mat_item.get("sources"):
        lines.append("Source: " + ", ".join(sorted(mat_item["sources"])[:2]))
    films = [p["credit"] for p in pics if p.get("template") and p.get("credit")]
    if films:
        lines.append("Template: " + ", ".join(dict.fromkeys(films)))
    bys = [p.get("by") for p in pics if p.get("by") and not p.get("template") and not p.get("ai")]
    if bys:
        lines.append("Picture: " + ", ".join(dict.fromkeys(bys)))
    return "\n".join(lines)


def _item(mat: dict, o: dict) -> tuple[str, dict | None]:
    """(what kind of material, the moment or story it used)."""
    tag = str(o.get("material") or "").upper().strip()
    m = re.fullmatch(r"([MNPL])(\d+)", tag)
    if m:
        pool = {"M": mat["moments"], "N": mat["news"], "P": mat.get("ideas") or [], "L": mat.get("life") or []}[m.group(1)]
        k = int(m.group(2)) - 1
        if 0 <= k < len(pool):
            kind = {"M": "moment", "N": "news", "P": "proven", "L": "life"}[m.group(1)]
            return kind, (pool[k] if isinstance(pool[k], dict) else {"title": pool[k]})
    if tag == "DAY":
        return "greeting", (mat["greet"] or mat["days"] or [None])[0]
    if mat.get("asked"):
        return "asked", {"title": mat["asked"]["topic"], "url": mat["asked"].get("url") or ""}
    return "relatable", None


def page_name(settings, conn, slug: str) -> str:
    """The name on the meme's tag (his word, 8 Dec 2026: "ALL THINGS at the bottom left"): his setting
    instagram.memes.accounts.<page>.name, else the page's handle."""
    own = ((settings.get("instagram.memes.accounts") or {}).get(slug) or {}).get("name")
    return " ".join(str(own).split()) if own else igpost.account_name(settings, conn, slug)


def layout_of(o: dict, pics: list[dict]) -> str:
    """The layout the writer chose, when the meme can carry it: two pictures go side by side (or stacked when the
    writer said so); labels need words for the spots; a one-liner needs no picture."""
    want = str(o.get("layout") or "").strip().lower().replace("_", "-").replace(" ", "-")
    if len(pics) >= 2:
        return "stacked" if want == "stacked" else "side-by-side"
    if pics and pics[0].get("spots") and [x for x in o.get("labels") or [] if str(x).strip()]:
        return "spots"                                   # the template's own text boxes carry the words
    if pics and str(o.get("dialogue") or "").strip():
        return "subtitle"          # his rule, 9 Dec 2026: "for dialogue, always put the dialogue on the photo"
    if want == "spots":
        return "band-top"
    if want == "labels" and not [x for x in o.get("labels") or [] if str(x).strip()]:
        return "band-top"
    if want == "one-liner" and _named_picture(o):
        return "band-top"          # 9 Dec 2026: a still of the streamer the writer asked for was dropped for words alone
    if want in memecard.LAYOUTS and want not in ("side-by-side", "stacked"):
        return want
    return "band-top"


def _named_picture(o: dict) -> bool:
    """A still of a named person, film or game, a template or two pictures: the picture is the meme's point. An AI
    scene is not: a one-liner with one stays words alone."""
    kind = str(o.get("picture") or "").strip().lower().partition(":")[0]
    return (kind == "still" and bool(str(o.get("subject") or "").strip())) or \
        (kind == "template" and bool(str(o.get("template") or "").strip())) or \
        (kind == "two" and len([x for x in o.get("panels") or [] if isinstance(x, dict)]) >= 2)


def on_topic(o: dict, topic: str) -> bool:
    """Whether a viewer sees his topic in the meme: one of its words in the meme's words or its picture's subject
    (9 Dec 2026: of the memes on a streamer he asked for, one was about mom and the Wi-Fi)."""
    want = [w[:max(5, len(w) - 2)] for w in _ask_words(topic) if not w.isdigit()]   # "century" finds "centuries"
    seen = " ".join([str(o.get(k) or "") for k in ("setup", "punch", "subject")] +
                    [str(x) for x in o.get("labels") or []] +
                    [str(x.get("picture") or "") for x in o.get("panels") or [] if isinstance(x, dict)])
    return not want or any(w in re.sub(r"[^a-z0-9]", "", seen.lower()) for w in want)


def band_of(kind: str, o: dict, stem: str) -> str:
    """The band's style, turned from meme to meme so the page never looks the same twice: paper first for films,
    the still's dark tone first for gaming, the accent for a "POV" meme."""
    if str(o.get("setup") or "").strip().upper().startswith("POV"):
        return "colour"
    order = ("dark", "colour", "white") if kind == "gaming" else ("white", "colour", "dark")
    return order[zlib.crc32(stem.encode()) % 3]


def draw(settings, conn, home, pool, slug: str, o: dict, pics: list[dict], stem: str) -> tuple[str | None, dict]:
    """The meme card (memecard.py, 1.14.0): the writer's layout, the band's colour from the still, colour emoji and
    the page's name at the bottom left. Words that would cover a face on the picture go up into a band instead."""
    cfg = igpost.accounts_set(settings).get(slug) or {}
    cols = cfg.get("colours") or {}
    cache: dict = {}
    layout = layout_of(o, pics)
    first = pics[0] if pics else None
    found = igpost._faces_of(settings, pool, home, cache, first) if first and layout not in ("one-liner", "spots") \
        else None
    labels = [p.get("label") or "" for p in pics] if len(pics) >= 2 else [str(x) for x in o.get("labels") or []]
    setup, punch = o.get("setup"), o.get("punch")
    if layout == "subtitle" and str(o.get("dialogue") or "").strip():   # the band says what nobody says, the picture
        setup, punch = " ".join(x for x in (setup, punch) if x), o["dialogue"]     # carries the line that is said
    spec = {"kit": 2, "slide": "meme", "layout": layout, "band": band_of(side(cfg), o, stem),
            "setup": setup, "punch": punch, "hi": o.get("highlight") or [], "labels": labels,
            "photo": first["path"] if first and layout != "one-liner" else None,
            "spots": (first or {}).get("spots") if layout == "spots" else None,
            "frames": 2 if ((shelf.get(conn, (first or {}).get("template") or "") or {}).get("structure") in
                            MULTI_FRAME) else 1,
            "faces": (found or {}).get("faces") or [], "subject": (found or {}).get("subject"),
            "name": page_name(settings, conn, slug), "mark": card.mark_of(settings, home),
            "palette": {"accent": cols.get("accent") or "#FFB020", "base": cols.get("bg") or "#0E1018"},
            "out": str(Path(home) / "out" / "memes" / f"{stem}.jpg")}
    if len(pics) >= 2:
        second = igpost._faces_of(settings, pool, home, cache, pics[1])
        spec.update(photo2=pics[1]["path"], faces2=(second or {}).get("faces") or [])
    image = card.helper(settings, spec)
    measure = _measure(image)
    if image and layout == "on-picture" and measure.get("faces_covered"):  # a line said (subtitle) stays on the
        again = card.helper(settings, {**spec, "layout": "band-top"})       # picture: memecard moves it (10 Dec 2026)
        if again:
            image, measure = again, _measure(again)
    return image, measure


def _measure(image) -> dict:
    if image and Path(image).with_suffix(".json").is_file():
        try:
            return json.loads(Path(image).with_suffix(".json").read_text())
        except (OSError, ValueError):
            pass
    return {}


def make(settings, conn, home, pool, slug: str, slot_at: int, now: int, put=media.put, hot_key: str | None = None,
         change: str = "", did: int | None = None, trial: dict | None = None, topic: str = "", wait: bool = False,
         experiment: dict | None = None):
    """Make the slot's meme: a draft timed for the slot, its picture online. Returns the draft's id. Raises
    igpost.SkipSlot. With `did` (a change he asked for in the chat) that draft is made again. With `trial` ({"avoid":
    set, "seen": list}, the trial for his rating, 8 Dec 2026) nothing is saved, put online or posted: the meme and
    how it was chosen come back as a dict. `topic`: he asked for a meme on it in the chat (9 Dec 2026)."""
    cfg = igpost.accounts_set(settings)[slug]
    shelf.sync(conn, home, now)
    library.sync(conn, home, now)
    avoid, seen = (trial or {}).get("avoid", set()), (trial or {}).get("seen", [])
    mat = material(settings, conn, home, slug, cfg, now, hot_key, avoid=avoid, seen=seen)
    mat["used_templates"] = set((trial or {}).get("templates") or ())    # live: each template's last_used
    if topic:
        mat = only_asked(mat, with_facts(settings, conn, pool, topic, now))
    conn.commit()        # before each long AI or picture step: other jobs must not wait on this one (8 Dec: locked)
    ranked, options = think(settings, conn, home, pool, slug, mat, now, change, experiment=experiment)
    if trial is not None:           # what was turned down and why, for the review of a trial
        trial["last"] = [{"top": x.get("setup"), "bottom": x.get("punch"), "dialogue": x.get("dialogue"),
                          "labels": x.get("labels"), "beats_bar": x.get("beats_bar"), "wins": x.get("wins"),
                          "picture": x.get("picture"), "template": x.get("template"), "subject": x.get("subject"),
                          "ai": x.get("ai_picture"), "flip": x.get("flip"), "premise": (x.get("premise") or {}).get(
                              "situation"), "offered": x.get("offered"), "faults": x.get("faults"),
                          "seen": x.get("seen"), "jury": x.get("jury"), "material": x.get("material"),
                          "by": x.get("by")} for x in options]
    if not ranked:
        raise igpost.SkipSlot(why_none(options) if topic else
                              "no meme beat the bar (his best-rated trial meme) for most of the jury")
    facts = _facts(mat)
    names = _real_names(conn, mat)
    ids = {r[0] for r in conn.execute("SELECT id FROM meme_templates WHERE state != 'bad'")}
    stem = f"meme-{slug}-{slot_at}-{now % 100000}-{uuid.uuid4().hex[:6]}"   # never another meme's file (15 Dec)
    why = []
    for o in ranked[:6]:
        for k in ("setup", "punch"):
            o[k] = " ".join(str(o.get(k) or "").replace("\\n", " ").split())
        if str(o.get("picture") or "").lower() == "template":
            o["template"] = shelf.match(conn, o.get("template") or "") or o.get("template")
        wrong = problems(o, facts, names, ids)
        if wrong:
            why.append("; ".join(wrong))
            continue
        conn.commit()
        one_liner = layout_of(o, []) == "one-liner"           # the words alone: no picture to find
        pics = [] if one_liner else pictures(settings, conn, home, pool, o, stem, now)
        conn.commit()
        if not pics and not one_liner:
            why.append(f"no picture for '{str(o.get('setup'))[:40]}'")
            continue
        image, measure = draw(settings, conn, home, pool, slug, o, pics, stem)
        conn.commit()
        if not image:
            raise igpost.SkipSlot("the meme card could not be drawn (no Python with Pillow here)")
        if measure.get("faces_covered"):        # words on a face (10 Dec 2026, #55): the next meme instead
            why.append(f"its words would cover a face ('{str(o.get('setup'))[:40]}')")
            continue
        o["look"] = look(settings, pool, home, image, mat["kind"])
        if o["look"] and o["look"].get("fits") is False:
            why.append(f"its picture does not fit '{str(o.get('setup'))[:40]}'")
            continue
        no = seen_cold(settings, conn, home, pool, slug, mat, o, image)
        if no:
            why.append(no)
            if trial is not None:      # a drawn meme turned down, kept for the trial's review
                keep = str(Path(image).with_name(f"{Path(image).stem}-no{len(trial.get('turned') or [])}.jpg"))
                Path(image).replace(keep)
                trial.setdefault("turned", []).append({"image": keep, "top": o.get("setup"), "why": no,
                                                       "last_look": o.get("last_look"), "landed": o.get("landed")})
            continue
        break
    else:
        raise igpost.SkipSlot("no meme option passed: " + " | ".join(why[:4]))
    what, item = _item(mat, o)
    if trial is not None:
        key = (item or {}).get("key") or (item or {}).get("title") or ""
        if key:
            avoid.add(key)
        seen.append(f"{o.get('setup')} / {o.get('punch')}")
        trial.setdefault("templates", set()).update(p["template"] for p in pics if p.get("template"))
        return {"image": image, "account": slug, "material": what, "from": (item or {}).get("page") or "",
                "beats_bar": o.get("beats_bar"), "wins": o.get("wins"), "layout": measure.get("look"),
                "idea": {k: (item or {}).get(k) for k in ("joke", "words", "picture", "likes", "ratio", "key")}
                if what == "proven" else (item or {}).get("title"),
                "meme": {**{k: o.get(k) for k in ("setup", "punch", "dialogue", "said_by", "fits", "template_fits",
                                                  "labels", "flip", "joke", "needs", "picture",
                                                  "template", "subject", "subject_kind", "ai_picture", "panels",
                                                  "caption", "jury", "seen", "look", "offered", "by", "below_bar",
                                                  "last_look", "landed")},
                         "premise": (o.get("premise") or {}).get("situation")},
                "checks": [p.get("check") for p in pics], "facts": (mat.get("asked") or {}).get("sheet"),
                "truth": o.get("truth"), "measure": measure,
                "others": [{"top": x.get("setup"), "bottom": x.get("punch"), "flip": x.get("flip"),
                            "faults": x.get("faults"), "seen": x.get("seen"), "jury": x.get("jury"),
                            "material": x.get("material"), "by": x.get("by"), "dialogue": x.get("dialogue"),
                            "template": x.get("template"), "labels": x.get("labels"), "wins": x.get("wins"),
                            "beats_bar": x.get("beats_bar"), "fits": x.get("fits"), "truth": x.get("truth"),
                            "about": x.get("about")}
                           for x in options if x is not o]}
    signature = settings_mod.signature(settings)
    text = _caption(o, _credit(o, pics, item if what == "news" else None), cfg, signature)
    try:
        url = put(settings, home, image, now)
    except media.MediaError as e:
        raise igpost.SkipSlot(f"the meme could not be put online: {e}") from None
    story = {"moment": lambda: f"{item['title']}", "news": lambda: item["title"],
             "greeting": lambda: str((item or {}).get("name") or "today"),
             "proven": lambda: f"an idea that worked on {(item or {}).get('page') or 'another page'}",
             "life": lambda: str((item or {}).get("title") or "fan life"),
             "asked": lambda: str((item or {}).get("title") or "his topic"),
             "relatable": lambda: "fan life"}[what]()
    credit = ", ".join(p.get("credit") or p.get("by") or "" for p in pics if p.get("credit") or p.get("by"))
    still = next((p for p in pics if not p.get("template") and not p.get("ai")), None)
    copies, prints = igpost._keep_copies(settings, home, stem, still, None) if still else ([], [])
    made = {"meme": {k: o.get(k) for k in ("setup", "punch", "dialogue", "highlight", "picture", "template", "subject",
                                           "subject_kind", "ai_picture", "panels", "caption", "hashtags", "material",
                                           "flip", "jury", "by", "below_bar", "beats_bar", "wins")},
            "material": {"kind": what, "title": story, "key": (item or {}).get("key") if what == "moment" else None},
            "options": [f"{x.get('setup')} / {x.get('punch')}" for x in ranked[:5]],
            "answer": {"subject": (still or {}).get("subject") or ""},
            "copies": copies, "prints": prints, "measure": measure, "photo_url": (still or {}).get("url")}
    layout = str(measure.get("look") or "meme-band-top")
    kept = None
    if did is not None:                                   # made again: its half of the song test and its song stay
        old = conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
        try:
            kept = json.loads(old["made"] or "{}") if old else None
        except (TypeError, ValueError):
            kept = None
    if did is None:
        did = drafts.add(conn, text, made_by="vidur", target="instagram", now=now, image=image,
                         source=f"Meme: {story[:160]}")
        conn.execute("UPDATE drafts SET account = ? WHERE id = ?", (slug, did))
        conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, story, story_url, image_url, picture, "
                     "layout, hook, made) VALUES (?, ?, ?, 'meme', ?, ?, ?, ?, ?, 'meme', ?)",
                     (did, slug, slot_at, f"Meme · {story}"[:300], (item or {}).get("url") if what == "news" else None,
                      url, credit[:120] or None, layout, json.dumps(made, ensure_ascii=False)))
    else:
        conn.execute("UPDATE drafts SET text = ?, image = ?, error = NULL WHERE id = ?", (text, image, did))
        conn.execute("UPDATE ig_posts SET story = ?, image_url = ?, picture = ?, layout = ?, made = ? WHERE draft_id = ?",
                     (f"Meme · {story}"[:300], url, credit[:120] or None, layout, json.dumps(made, ensure_ascii=False),
                      did))
    for p in pics:
        if p.get("template"):
            shelf.used(conn, p["template"], now)
    if what == "moment" and item:
        radar.use(conn, item["key"], slug, now)
    if what == "proven" and item:
        memebank.use(conn, item["key"], slug, now)
    if what == "greeting":
        greeted = db.get_meta(conn, "memes_greeted") or {}
        db.set_meta(conn, "memes_greeted", {**greeted, slug: dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()})
    conn.commit()
    songs.attach(settings, conn, home, pool, did, now, keep=kept)   # the song test (1.21.0)
    drafts.mark_shown(conn, did, now)
    if not wait:                                          # one he asked for in the chat waits for his tap
        conn.execute("UPDATE drafts SET state = 'scheduled', scheduled_at = ? WHERE id = ?", (slot_at, did))
    conn.commit()
    drafts.show(conn, did, now)
    return did


def ready(settings, conn, home, items: list, now: int, put=media.put, send=None) -> list[str]:
    """Memes already made and rated by him, put out like any meme at their times (10 Dec 2026, his word: "the meme we
    already have made it, and I rated them good. So let's just post them too"). Each item: account, image (a path on
    this computer), at ("YYYY-MM-DD HH:MM", local time), caption, and the meme's setup, punch, dialogue, template and
    his rating. Its card goes to his chat now with Post now and Skip; with no tap it goes out at its time. Its template
    rests as if the engine had used it. Returns a line per item."""
    send = send or igpost.send_preview
    accs, out = igpost.accounts_set(settings), []
    for x in items:
        slug, image = str(x.get("account") or ""), str(x.get("image") or "")
        try:
            at = int(dt.datetime.strptime(str(x.get("at") or ""), "%Y-%m-%d %H:%M").replace(
                tzinfo=settings.tz).timestamp())
        except ValueError:
            out.append(f"✗ {image}: '{x.get('at')}' is not a time like 2026-12-10 17:30")
            continue
        if slug not in accs or not Path(image).is_file():
            out.append(f"✗ {image}: no such account or picture")
            continue
        if at < now + 15 * 60 or conn.execute("SELECT 1 FROM ig_posts WHERE account = ? AND slot_at = ?",
                                              (slug, at)).fetchone():
            out.append(f"✗ {image}: {x['at']} is too soon or already has a post")
            continue
        tid = shelf._id(x.get("template") or "") if x.get("template") else ""
        t = shelf.get(conn, tid) if tid else None
        credit = f"Template: {t['source']}" if t and t.get("source") and (t.get("origin") or "shelf") == "shelf" else ""
        o = {k: x.get(k) for k in ("setup", "punch", "dialogue", "template", "caption", "hashtags")}
        o["picture"] = "template" if tid else "still"
        text = _caption(o, credit, accs[slug], settings_mod.signature(settings))
        try:
            url = put(settings, home, image, now)
        except media.MediaError as e:
            out.append(f"✗ {image}: could not be put online: {e}")
            continue
        story = str(x.get("setup") or x.get("dialogue") or "a meme he rated")[:160]
        did = drafts.add(conn, text, made_by="vidur", target="instagram", now=now, image=image,
                         source=f"Meme: {story}")
        conn.execute("UPDATE drafts SET account = ? WHERE id = ?", (slug, did))
        made = {"meme": {**o, "rated": x.get("rated")}, "material": {"kind": "rated", "title": story}}
        conn.execute("INSERT INTO ig_posts (draft_id, account, slot_at, kind, story, image_url, picture, layout, hook, "
                     "made) VALUES (?, ?, ?, 'meme', ?, ?, ?, ?, 'meme', ?)",
                     (did, slug, at, f"Meme · {story}"[:300], url, credit[9:120] or None,
                      str(x.get("layout") or "meme-band-top"), json.dumps(made, ensure_ascii=False)))
        if tid:
            shelf.used(conn, tid, now)
        drafts.mark_shown(conn, did, now)
        conn.execute("UPDATE drafts SET state = 'scheduled', scheduled_at = ? WHERE id = ?", (at, did))
        conn.commit()
        drafts.show(conn, did, now)
        left = send(settings, conn, home, did)
        out.append(f"✓ #{did} {igpost.account_name(settings, conn, slug)} at {igpost._clock(settings, at)}: {story}"
                   + (" (its card could not go with buttons)" if left else ""))
    return out


# --- GIF memes as Reels (1.14.0) -----------------------------------------------------------------------------------
# His words, 8 Dec 2026: "GIF meme … treat as short"; "So yes, you can post reels on Instagram". Its card goes to his
# chat and, since 1.21.0, it goes out by itself an hour later unless he taps ✖ Skip (reels.py).
REELS_A_DAY = 1                   # per account (instagram.memes.reels_per_day; 0 turns them off)
REEL_TIME = "18:00"               # the first account's time (instagram.memes.reel_time); each next one 30 minutes on
REEL_TRIES = 2                    # tries a day before the day's Reel is given up
GIFS_NEEDED = 10                  # GIF templates on the map before Reels start


def reel_time(settings, slug: str) -> str:
    base = str(settings.get("instagram.memes.reel_time") or REEL_TIME)
    k = list(igpost.accounts_set(settings)).index(slug) if slug in igpost.accounts_set(settings) else 0
    h, m = (int(x) for x in base.split(":"))
    m += 30 * k
    return f"{(h + m // 60) % 24:02d}:{m % 60:02d}"


def reels_due(settings, conn, now: int) -> list[str]:
    """The accounts whose GIF meme Reel of the day is due: its time has come (before 11 PM), none was offered today,
    fewer than REEL_TRIES failed tries, and the map holds enough GIF templates."""
    per = settings.get("instagram.memes.reels_per_day")
    per = REELS_A_DAY if per in (None, "") else int(per)
    if per <= 0:
        return []
    gifs = conn.execute("SELECT COUNT(*) FROM meme_templates WHERE kind = 'gif' AND vector IS NOT NULL AND "
                        "vector != '' AND harm = 0").fetchone()[0]
    if gifs < GIFS_NEEDED:
        return []
    local = dt.datetime.fromtimestamp(now, settings.tz)
    tried = db.get_meta(conn, "meme_reels_tried") or {}
    out = []
    for slug in accounts(settings):
        if not reel_time(settings, slug) <= local.strftime("%H:%M") < "23:00":
            continue
        if reels.today(settings, conn, slug, "meme", now) >= per:
            continue
        if int(tried.get(f"{slug}@{local.date().isoformat()}", 0)) >= REEL_TRIES:
            continue
        out.append(slug)
    return out


def make_reel(settings, conn, home, pool, slug: str, now: int, offer=None, topic: str = "",
              post_at: int | None = None) -> int:
    """The account's GIF meme of the day, as a Reel waiting for his tap. Returns the Reel's id. Raises
    igpost.SkipSlot."""
    offer = offer or reels.offer
    cfg = igpost.accounts_set(settings)[slug]
    shelf.sync(conn, home, now)
    library.sync(conn, home, now)
    mat = material(settings, conn, home, slug, cfg, now)
    if topic:
        mat = only_asked(mat, with_facts(settings, conn, pool, topic, now))
    conn.commit()
    ranked, options = think(settings, conn, home, pool, slug, mat, now, media="gif")
    if not ranked:
        raise igpost.SkipSlot(why_none(options) if topic else
                              "no GIF meme beat the bar (his best-rated trial meme) for most of the jury")
    exe = reel.ffmpeg(settings)
    if not exe:
        raise igpost.SkipSlot("no ffmpeg to make the Reel")
    stem = f"reel-{slug}-{now}"
    for o in ranked[:3]:
        t = shelf.get(conn, o.get("template") or "") or {}
        if (t.get("kind") or "still") != "gif" or not t.get("image") or not Path(t["image"]).is_file():
            continue
        info = reel.probe(exe, t["image"])
        cols = cfg.get("colours") or {}
        spec = {"kit": 2, "slide": "reel-frame", "setup": o.get("setup"), "punch": o.get("punch"),
                "hi": o.get("highlight") or [], "clip_size": list(info.get("size") or (480, 270)),
                "band": band_of(mat["kind"], o, stem), "name": page_name(settings, conn, slug),
                "mark": card.mark_of(settings, home),
                "palette": {"accent": cols.get("accent") or "#FFB020", "base": cols.get("bg") or "#0E1018"},
                "out": str(Path(home) / "out" / "memes" / f"{stem}.png")}
        frame = card.helper(settings, spec)
        if not frame:
            raise igpost.SkipSlot("the Reel's frame could not be drawn (no Python with Pillow here)")
        hole = _measure(frame).get("hole") or [0, 600, 1080, 720]
        got = reel.meme_video(settings, frame, t["image"], hole, str(Path(home) / "out" / "memes" / f"{stem}.mp4"))
        Path(frame).unlink(missing_ok=True)
        if not got:
            continue
        what, item = _item(mat, o)
        caption = _caption(o, _credit(o, [], item if what == "news" else None), cfg, settings_mod.signature(settings))
        rid = offer(settings, conn, home, slug, got["path"], caption, "meme", got["sound"],
                    f"\"{o.get('setup')}\"" + (f" / \"{o.get('punch')}\"" if o.get("punch") else ""),
                    made={"meme": {k: o.get(k) for k in ("setup", "punch", "flip", "template", "caption", "jury", "by",
                                                         "below_bar")},
                          "seconds": got["seconds"],
                          "mood": "; ".join(x for x in (o.get("flip"), f"template: {t.get('name') or t['id']}"
                                                        + (f" ({t['meaning']})" if t.get("meaning") else ""))
                                            if x)}, now=now, **({"post_at": post_at} if post_at else {}))
        if rid is None:
            Path(got["path"]).unlink(missing_ok=True)
            raise igpost.SkipSlot("there is no chat to send the Reel to")
        shelf.used(conn, t["id"], now)
        if what == "moment" and item:
            radar.use(conn, item["key"], slug, now)
        if what == "proven" and item:
            memebank.use(conn, item["key"], slug, now)
        conn.commit()
        return rid
    raise igpost.SkipSlot("no GIF meme could be made into a video")


@instagram.metered
def run(settings, conn, home, pool, now: int | None = None, put=media.put, send=None) -> list[str]:
    """What the timed job does every 10 minutes after the radar: make and preview each meme slot that is due."""
    now = int(now or time.time())
    send = send or igpost.send_preview
    reels.tidy(conn, now)
    library.sync(conn, home, now)                        # the laptop's checked cards, when the file changed
    library.fetch_missing(conn, home)                    # and the files of mapped templates, a few a run
    todo = due(settings, conn, now)
    gif_reels = reels_due(settings, conn, now)
    try:                               # the experiments never stop the usual memes (12 Dec 2026)
        experiments.alert_missed(settings, conn, home, now)
        tests = experiments.due(settings, conn, now)
    except Exception as e:             # noqa: BLE001
        print(f"vidur: the experiments' step failed: {type(e).__name__}: {e}"[:300])
        tests = []
    if not todo and not gif_reels and not tests:
        return []
    day = dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()
    problem = "" if db.get_meta(conn, "igpost_media_ok") == day else media.can_push(settings)
    if problem:
        return []                                        # the news posts' job tells him once a day
    db.set_meta(conn, "igpost_media_ok", day)
    out = []
    tried = db.get_meta(conn, "memes_tried") or {}
    hot = db.get_meta(conn, "memes_hot") or {}
    for slug, at in todo:
        key = f"{slug}@{at}"
        if conn.execute("SELECT 1 FROM ig_posts WHERE account = ? AND slot_at = ?", (slug, at)).fetchone():
            continue                   # made since the list was read: one slot, one meme (14-15 Dec 2026)
        try:
            did = make(settings, conn, home, pool, slug, at, now, put=put, hot_key=hot.get(key))
        except igpost.SkipSlot as e:
            if isinstance(e, Busy) and later(conn, "memes_later", slug, at, now):
                continue               # the models were busy: one more try half an hour later (15 Dec 2026)
            done = isinstance(e, (Busy, OutOfLimit))      # the retry was used, or the limits: no more tries
            tried[key] = 3 if done else int(tried.get(key, 0)) + 1
            db.set_meta(conn, "memes_tried", {k: v for k, v in tried.items() if int(k.split("@")[1]) > now - 86400})
            conn.commit()
            if tried[key] >= 3:
                out.append(f"Vidur · no meme on {igpost.account_name(settings, conn, slug)} at "
                           f"{igpost._clock(settings, at)}: {e}."[:400])
            continue
        line = send(settings, conn, home, did)
        if line:
            out.append(line)
    for slug, at in tests:             # the day's experiment (12 Dec 2026): a new style, beside the usual memes
        try:
            did = experiments.make(settings, conn, home, pool, slug, at, now, put=put)
        except Exception as e:         # noqa: BLE001 - a SkipSlot, or anything else: the reels still run
            why = str(e) if isinstance(e, igpost.SkipSlot) else f"{type(e).__name__}: {e}"
            if isinstance(e, Busy) and later(conn, "experiments_later", slug, at, now):
                continue               # the models were busy: one more try half an hour later (15 Dec 2026)
            if isinstance(e, (Busy, OutOfLimit)):
                experiments.give_up(conn, slug, at, now)
            if experiments.tried(conn, slug, at, now) >= experiments.TRIES:
                out.append(f"Vidur · no experiment on {igpost.account_name(settings, conn, slug)} today: {why}."[:400])
            continue
        line = send(settings, conn, home, did)
        if line:
            out.append(line)
    for slug in gif_reels:
        try:
            make_reel(settings, conn, home, pool, slug, now)
        except igpost.SkipSlot:
            tried = db.get_meta(conn, "meme_reels_tried") or {}
            day = dt.datetime.fromtimestamp(now, settings.tz).date()
            key = f"{slug}@{day.isoformat()}"
            tried[key] = int(tried.get(key, 0)) + 1
            cutoff = (day - dt.timedelta(days=2)).isoformat()
            db.set_meta(conn, "meme_reels_tried", {k: v for k, v in tried.items() if k.rsplit("@", 1)[-1] >= cutoff})
            conn.commit()
    return out


def edit(settings, conn, home, pool, did: int, change: str, now: int | None = None, put=media.put) -> dict:
    """Make a meme again the way he asked in the chat (`change`, his words): the same draft and slot (an hour from now
    when its time has passed), its lesson kept for every meme after. Returns what igpost.edit returns."""
    now = int(now if now is not None else time.time())
    p = dict(conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (did,)).fetchone())
    slug = p["account"]
    lead = int(settings.get("instagram.memes.preview_minutes") or 30) * 60
    at = p["slot_at"] if p["slot_at"] and p["slot_at"] > now + 15 * 60 else (now + lead + 299) // 300 * 300
    waiting = drafts.get(conn, did)["state"] in ("new", "shown")
    try:
        make(settings, conn, home, pool, slug, at, now, put=put, change=change, did=did, wait=waiting)
    except igpost.SkipSlot as e:
        raise drafts.DraftError(f"Meme #{did} could not be made again: {e}.") from None
    conn.execute("UPDATE ig_posts SET slot_at = ? WHERE draft_id = ?", (at, did))
    if not waiting:
        conn.execute("UPDATE drafts SET scheduled_at = ? WHERE id = ?", (at, did))
    conn.commit()
    drafts.show(conn, did, now)
    q = conn.execute("SELECT layout, picture FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
    return {"id": did, "look": q["layout"], "picture": q["picture"] or "no photo", "at": at, "kept": [],
            "critic": None, "lesson": "", "slides": 1}


# --- the command line: python -m vidur memes [status|radar|moments|warm N] ------------------------------------

def command(settings, conn, home, pool, words: str = "", now: int | None = None) -> str:
    now = int(now or time.time())
    parts = words.split()
    what = parts[0] if parts else "status"
    shelf.sync(conn, home, now)
    library.sync(conn, home, now)
    if what == "library":                               # memes library list|files|card|embed|export|find|status
        return library.command(settings, conn, home, pool, parts[1:], now)
    if what == "radar":
        problems = radar.collect(settings, conn, home, pool, now)
        kept = radar.sort(settings, conn, pool, now, force=True)
        return (f"Radar: {kept} moments from the signals." + ("\nProblems: " + "; ".join(problems) if problems else "")
                + "\n" + command(settings, conn, home, pool, "moments", now))
    if what == "moments":
        rows = radar.open_moments(conn, now, hours=24)
        return "\n".join(f"- [{m['pages']}, {m['state']}, heat {m['heat']:g}, seen {m['seen']}] {m['title']}: "
                         f"{(m.get('about') or '')[:140]}{' Line: ' + m['line'] if m.get('line') else ''}"
                         for m in rows) or "No moments in the last 24 hours."
    if what == "bank":                                  # memes bank [fill]: what the bank holds; fill reads every page now
        if len(parts) > 1 and parts[1] == "fill":
            got = radar.watched(settings, conn, home, now, per_run=len(settings.get("instagram.memes.watch") or []))
            db.set_meta(conn, "bank_lemmy_at", 0)
            memebank.lemmy(settings, conn, now)
            read = memebank.read(settings, conn, pool, home, now, most=int(parts[2]) if len(parts) > 2 and
                                 parts[2].isdigit() else 40)
            return f"Read {read} memes ({got} fast posts seen).\n" + memebank.status(conn, now)
        return memebank.status(conn, now)
    if what == "experiments":                           # memes experiments: each experiment, his rating, numbers
        return experiments.listing(settings, conn)
    if what == "picks":                                 # memes picks: the memes he sent as great, what was kept (1.18.0)
        return picks.listing(settings, conn)
    if what == "lessons":                               # memes lessons: what the night taught the writer
        return night.lessons_listing(settings, conn)
    if what == "night":                                 # memes night: the last night's report; night learn: run it now
        if len(parts) > 1 and parts[1] == "learn":      # (heavy: Claude Code on the laptop, never from the chat)
            return night.learn(settings, conn, home, pool, now)
        return night.last_report(conn)
    if what == "experiment":                            # memes experiment [account]: one per page, nothing posted
        only = parts[1] if len(parts) > 1 else None
        folder = Path(home) / "out" / "memes" / "trial" / dt.datetime.fromtimestamp(now, settings.tz).strftime(
            "experiment-%Y-%m-%d-%H%M")
        folder.mkdir(parents=True, exist_ok=True)
        made, lines = [], []
        for slug in igpost.accounts_set(settings):
            if only and slug != only:
                continue
            state = {"avoid": set(), "seen": []}
            try:
                r = experiments.make(settings, conn, home, pool, slug, now + 3600, now, trial=state)
            except igpost.SkipSlot as e:
                lines.append(f"✗ {slug}: {e}")
                made.append({"account": slug, "why": str(e), "experiment": state.get("experiment"),
                             "options": state.pop("last", []), "turned": state.pop("turned", [])})
            else:
                dest = folder / f"{slug}-experiment.jpg"
                Path(r["image"]).replace(dest)
                r["image"] = str(dest)
                r["turned"] = state.pop("turned", [])
                made.append(r)
                lines.append(f"✓ {slug}: \"{r['experiment']['style']}\": {r['meme']['setup']} / "
                             f"{r['meme']['punch'] or '-'}" + (f" | said: {r['meme']['dialogue']}"
                                                               if r["meme"].get("dialogue") else ""))
            print(lines[-1], flush=True)
            (folder / "experiment.json").write_text(json.dumps(made, ensure_ascii=False, indent=1, default=list))
        return f"Experiment trial in {folder}:\n" + "\n".join(lines)
    if what == "ready":                                 # memes ready FILE.json: memes he rated, each at its time
        return "\n".join(ready(settings, conn, home, json.loads(Path(parts[1]).read_text(encoding="utf-8")), now)
                         if len(parts) > 1 and Path(parts[1]).is_file() else ["No such file: memes ready FILE.json"])
    if what == "trial":                                 # memes trial N [account]: N memes per page, nothing posted
        n = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 5
        only = parts[2] if len(parts) > 2 else None
        topic = " ".join(parts[3:])          # memes trial N account topic…: memes on his topic, nothing posted
        folder = Path(home) / "out" / "memes" / "trial" / dt.datetime.fromtimestamp(now, settings.tz).strftime(
            "%Y-%m-%d-%H%M")
        folder.mkdir(parents=True, exist_ok=True)
        made, lines, failed = [], [], []
        for slug in igpost.accounts_set(settings):
            if only and slug != only:
                continue
            state = {"avoid": set(), "seen": []}
            for k in range(n):
                def turned_down():         # the drawn memes the last look turned down, moved into the folder
                    out = state.pop("turned", [])
                    for j, x in enumerate(out):
                        dest_no = folder / f"{slug}-{k + 1:02d}-no{j + 1}.jpg"
                        if Path(x["image"]).is_file():
                            Path(x["image"]).replace(dest_no)
                            x["image"] = str(dest_no)
                    return out
                try:
                    r = make(settings, conn, home, pool, slug, now + 3600, now + k, trial=state, topic=topic)
                except igpost.SkipSlot as e:
                    lines.append(f"✗ {slug} {k + 1}: {e}")
                    print(lines[-1], flush=True)               # as it goes, for whoever watches the log
                    failed.append({"account": slug, "try": k + 1, "why": str(e), "options": state.pop("last", []),
                                   "turned": turned_down()})
                    (folder / "failed.json").write_text(json.dumps(failed, ensure_ascii=False, indent=1, default=list))
                    continue
                dest = folder / f"{slug}-{k + 1:02d}.jpg"
                Path(r["image"]).replace(dest)
                r["image"] = str(dest)
                r["turned"] = turned_down()
                made.append(r)
                said = f" | said: {r['meme']['dialogue']}" if r["meme"].get("dialogue") else ""
                cold = r["meme"].get("last_look") or {}
                lines.append(f"✓ {slug} {k + 1}: {r['meme']['setup']} / {r['meme']['punch'] or '-'}{said} "
                             f"(above his rated meme {r.get('beats_bar')}, wins {r.get('wins')}, last look "
                             f"{cold.get('score', '-')}/10, {len(r['turned'])} turned down, from {r['material']})")
                print(lines[-1], flush=True)
                (folder / "trial.json").write_text(json.dumps(made, ensure_ascii=False, indent=1, default=list))
        return f"Trial in {folder}:\n" + "\n".join(lines)
    if what == "warm":
        most = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 999
        rows = [dict(r) for r in conn.execute("SELECT id FROM meme_templates WHERE (image IS NULL OR image = '') AND "
                                              "state != 'bad' ORDER BY id")][:most]
        out = []
        for r in rows:
            conn.execute("UPDATE meme_templates SET tried_at = NULL WHERE id = ?", (r["id"],))
            got = shelf.still(settings, conn, home, pool, r["id"], now)
            out.append(f"{'✓' if got else '✗'} {r['id']}")
        return "\n".join(out) or "Every template on the shelf has its still."
    acc = accounts(settings)
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    n_t, n_ready = conn.execute("SELECT COUNT(*), SUM(CASE WHEN image IS NOT NULL AND image != '' THEN 1 ELSE 0 END) "
                                "FROM meme_templates").fetchone()
    lines = [memebank.status(conn, now),
             f"Memes: {'on' if acc else 'off'} · {len(radar.open_moments(conn, now, hours=24))} moments today · "
             f"{n_t or 0} templates ({n_ready or 0} with their still) · AI pictures "
             f"{'ready' if aiimage.ready(settings) else 'not set up (CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN)'}"]
    for slug in acc:
        times = ", ".join(igpost._clock(settings, at) for at in slots(settings, conn, slug, today))
        lines.append(f"  {igpost.account_name(settings, conn, slug)}: today at {times}")
    for d in days_today(home, today):
        lines.append(f"  Today: {d.get('name')} ({d.get('pages')}{', greeting' if d.get('greet') else ''})")
    return "\n".join(lines)
