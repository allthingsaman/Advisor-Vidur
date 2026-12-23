"""His picks: memes he sends as great, studied at night.

His words, 12 Dec 2026: "if I found any meme which I think is great, I will send you that meme so you have data from my
side as well … Then you have to analyze it, like what the context of that"; his choice the same day: the Telegram way
(Instagram's API gives a post shared in a DM to apps only as "unsupported"). And: "if I send you a meme, then analyzing
that, seeing the template context for the experiment, then choosing if we keep that template or the style or what we
learn from that meme … at night time, like around 12 to 4 AM".

He sends a meme picture to Vidur on Telegram ("my pick"); `vidur_meme_pick` keeps a copy at once (`save`). At night
(night.py) each new pick is read by the AI that sees pictures (`read`): its words, the joke, its template, the film or
show it comes from, its context, its style. The night's thinking call chooses, per page, what to keep from it
(`KEEPS`), and `apply` does it:
- idea: into the meme bank as his pick, above every page's proven meme (the writer may remake the idea in the page's
  own words and picture; it is never reposted);
- template: one in Vidur's library goes first in the writer's template list; one that isn't goes into the wishes
  file, for Claude to add on the laptop (template cards are checked there before they ship);
- style: the page's next experiment learns its style from this pick (night.py plans it);
- and a lesson, written by the same call (night.py).
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from .. import ai, db
from ..words import cut
from . import igpost, memebank, shelf

FOLDER = "out/memes/picks"
PICTURE_EXT = (".jpg", ".jpeg", ".png", ".webp")
STUDY_EACH_NIGHT = 10             # picks read a night, oldest first; the rest wait for the next night
READ_TRIES = 3
READ_SIZE = 1024                  # the picture's long side for the reader: a meme's small words must be readable
HIS_RATIO = 100.0                 # his pick's place in the meme bank: above any page's proven meme
LIKED_META = "his_templates"      # template ids of the memes he sent, newest first
LIKED_MOST = 20
WISHES = "wishes.md"              # the same file as vidur_wish: read by Claude at the start of every Vidur chat
KEEPS = ("idea", "template", "style")

READ_PROMPT = (
    "The owner of two Indian Instagram meme pages (ALL THINGS: Indian films, OTT and pop culture; Gaming Things: "
    "gaming and tech) sent this meme as a GREAT one to learn from.{note} Look at it the way a 20-year-old in India "
    "would. Answer only with JSON:\n"
    '{{"meme": true if it is a joke meant to make people laugh, "words": "the words of the joke on the picture, '
    'copied (at most 60 words; never a credit line, a watermark or an @handle; \'\' if none)", "picture": "what the '
    'picture shows, in one short line", "format": "top (words above or on one reaction picture), two (two pictures '
    'or panels compared), labels (labels on parts of one '
    'picture), screenshot (a tweet or chat), comic (several panels) or other", "joke": "why people laugh, in one or '
    'two plain sentences", "niche": "films (films, series, stars, songs), gaming (games, gamers), tech (phones, '
    'gadgets, apps, AI, coding, IT jobs), general (everyday life) or none", "needs": "what a viewer must know to get '
    'it, or nothing", "clear": a number from 1 to 10, how fast a random 20-year-old Indian gets it, "off": true if it '
    'is about politics, a party, a government, a war, religion, caste, a community or identity (region, gender, '
    'sexuality), a disability or illness, crime, a tragedy or sex, "language": "english, hindi, hinglish, another '
    '(name it) or none", '
    '"template": "the common name of the meme template it uses, if it uses a known one (like Distracted Boyfriend, '
    'Drake, Baburao from Hera Pheri), else \'\'", "origin": "the film, show, game or event its picture is from, if '
    'you know it, else \'\'", "context": "the news, trend or everyday moment it is about, in one line", "style": '
    '"how the joke is built and worded, in a few words (like \'a question answered with a twist\', \'X core\', \'a '
    'tweet\'s voice\'), never its topic"}}')


def _row(conn, pid: int) -> dict | None:
    r = conn.execute("SELECT * FROM his_picks WHERE id = ?", (pid,)).fetchone()
    return dict(r) if r else None


def page_of(settings, conn, text: str) -> str:
    """The page his words name (its name, its slug, "gaming", "films"), or '' when they name none."""
    from . import memes
    words = " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))
    if not words:
        return ""
    pages = igpost.accounts_set(settings)
    for slug in pages:
        name = " ".join(re.findall(r"[a-z0-9]+", igpost.account_name(settings, conn, slug).lower()))
        if slug.lower() in words.replace(" ", "") or (name and name in words):
            return slug
    sides = {slug: memes.side(cfg) for slug, cfg in pages.items()}
    if re.search(r"\b(gaming|gamers?|tech)\b", words):      # never "game" alone: "a game of thrones meme"
        return next((s for s, k in sides.items() if k == "gaming"), "")
    if re.search(r"\b(films?|movies?|bollywood|pop culture)\b", words):
        return next((s for s, k in sides.items() if k == "films"), "")
    return ""


def save(settings, conn, home, path: str, page: str = "", note: str = "", now: int | None = None) -> dict:
    """Keep a copy of the meme he sent (Hermes clears its own cache) and note it for tonight. Returns the pick."""
    now = int(now if now is not None else time.time())
    src = Path(path)
    if not src.is_file() or src.suffix.lower() not in PICTURE_EXT:
        raise ValueError("That isn't a picture Vidur can read: send the meme as a photo or a screenshot.")
    folder = Path(home) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    for r in conn.execute("SELECT * FROM his_picks WHERE made_at >= ? ORDER BY id DESC", (now - 3 * 86400,)):
        try:
            if Path(r["path"]).read_bytes() == data:        # the same picture again (a retry, a second call)
                return {**dict(r), "again": True}
        except OSError:
            continue
    cur = conn.execute("INSERT INTO his_picks (path, page, note, state, made_at) VALUES ('', ?, ?, 'new', ?)",
                       (page or "", cut(" ".join(str(note or "").split()), 600), now))
    pid = cur.lastrowid
    keep = folder / f"pick-{pid}-{now}{src.suffix.lower()}"
    shutil.copy2(src, keep)
    conn.execute("UPDATE his_picks SET path = ? WHERE id = ?", (str(keep), pid))
    conn.commit()
    return _row(conn, pid)


def waiting(conn, most: int = STUDY_EACH_NIGHT) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM his_picks WHERE state = 'new' ORDER BY id LIMIT ?", (most,))]


def read(settings, conn, home, pool, p: dict, see=None) -> dict | None:
    """The AI that sees pictures reads one pick. Its reading, or None (tried again the next night, READ_TRIES)."""
    from . import critic
    see = see or critic._see
    conn.execute("UPDATE his_picks SET tries = tries + 1 WHERE id = ?", (p["id"],))
    conn.commit()
    note = f' His words with it: "{p["note"]}".' if p.get("note") else ""
    try:
        got = see(settings, pool, home, p["path"], READ_PROMPT.format(note=note), max_out=700, most=READ_SIZE,
                  down=True) if Path(p["path"]).is_file() else None
    except ai.NoEyes:                    # nobody can look tonight: his pick keeps its try for the next night
        conn.execute("UPDATE his_picks SET tries = tries - 1 WHERE id = ?", (p["id"],))
        conn.commit()
        return None
    if not isinstance(got, dict):
        if int(p.get("tries") or 0) + 1 >= READ_TRIES:
            conn.execute("UPDATE his_picks SET state = 'failed' WHERE id = ?", (p["id"],))
            conn.commit()
        return None
    x = memebank._clean(got)
    for k in ("template", "origin", "context", "style"):     # "origin", never "source": that is the bank's column
        x[k] = cut(" ".join(str(got.get(k) or "").split()), 200)
    if not x["meme"] and x["joke"]:          # he sent it as a meme: his word stands over the reader's
        x["meme"] = True
    return x


def pages_for(settings, conn, p: dict, x: dict) -> list[str]:
    """The pages a pick teaches: the one he named, else by its world (films, gaming and tech), everyday ones both."""
    from . import memes
    pages = igpost.accounts_set(settings)
    if p.get("page") and p["page"] in pages:
        return [p["page"]]
    sides = {slug: memes.side(cfg) for slug, cfg in pages.items()}
    want = {"films": ("films",), "gaming": ("gaming",), "tech": ("gaming",)}.get(x.get("niche"), ("films", "gaming"))
    return [s for s, k in sides.items() if k in want] or list(sides)


def default_keeps(x: dict, first: bool) -> list[str]:
    """What is kept from a pick when the night's thinking call gave no choice: its idea when the writer may use it,
    its template when it has one, its style for the page's first pick of the night."""
    out = ["idea"] if memebank.usable({**x, "niche": x.get("niche") if x.get("niche") != "none" else "general"}) else []
    return out + (["template"] if x.get("template") else []) + (["style"] if first else [])


def bank_item(p: dict, x: dict, pages: list[str]) -> dict:
    """The pick as the experiment designer and the meme bank see it."""
    niche = x.get("niche") if x.get("niche") not in (None, "none") else "general"
    return {**x, "niche": niche, "key": f"pick:{p['id']}", "source": "his", "page": "his pick", "ratio": HIS_RATIO,
            "for": pages, "pick": p["id"]}


def template_of(conn, x: dict) -> str:
    """The library's id for the pick's template, or '' (not named, or not in the library)."""
    if not x.get("template"):
        return ""
    return shelf.match(conn, x["template"]) or (shelf.match(conn, f"{x['template']} {x['origin']}")
                                                if x.get("origin") else None) or ""


def apply(settings, conn, home, p: dict, x: dict, keeps: dict, now: int) -> dict:
    """Do what the night chose for one pick: `keeps` is {page: [idea, template, style]}. Returns what was done:
    {"pages", "idea": [pages], "template": name, "template_id", "wished", "style": [pages]}."""
    keeps = {slug: [k for k in v if k in KEEPS] for slug, v in keeps.items()}
    idea = [s for s, v in keeps.items() if "idea" in v]
    style = [s for s, v in keeps.items() if "style" in v]
    item = bank_item(p, x, idea or list(keeps))
    banked = bool(idea) and memebank.usable(item)
    if banked:
        reading = {k: v for k, v in item.items() if k not in ("key", "source", "page", "ratio")}
        conn.execute("INSERT OR REPLACE INTO meme_bank (key, source, page, posted_at, seen_at, likes, ratio, image_url, "
                     "caption, state, reading, read_at) VALUES (?, 'his', 'his pick', ?, ?, 0, ?, ?, ?, 'read', ?, ?)",
                     (item["key"], p["made_at"], now, HIS_RATIO, p["path"], p.get("note") or "",
                      json.dumps(reading, ensure_ascii=False), now))
    tid, wished = "", False
    tpages = [s for s, v in keeps.items() if "template" in v]
    if tpages and x.get("template"):
        tid = template_of(conn, x)
        if tid:
            got = db.get_meta(conn, LIKED_META)
            got = got if isinstance(got, dict) else {}
            for slug in tpages:                            # a template he liked goes first for that page only
                had = [t for t in got.get(slug) or [] if t != tid]
                got[slug] = [tid] + had[:LIKED_MOST - 1]
            db.set_meta(conn, LIKED_META, got)
        else:
            wished = wish(home, p, x)
    done = {"pages": list(keeps), "idea": idea if banked else [], "template": x.get("template") or "",
            "template_id": tid, "wished": wished, "style": style, "keeps": keeps}
    conn.execute("UPDATE his_picks SET state = 'read', read_at = ?, reading = ?, verdict = ? WHERE id = ?",
                 (now, json.dumps(x, ensure_ascii=False), json.dumps(done, ensure_ascii=False), p["id"]))
    conn.commit()
    return done


def liked(conn, slug: str) -> list[str]:
    """The template ids of memes he sent as great for this page, newest first (its meme writer sees them first)."""
    got = db.get_meta(conn, LIKED_META)
    return [t for t in (got.get(slug) or [] if isinstance(got, dict) else []) if isinstance(t, str)]


def _plain(text: str, most: int = 80) -> str:
    """A name read off a picture, safe to write where Claude reads: letters, digits and a few marks only."""
    return cut(" ".join(re.sub(r"[^\w\s'&,.()-]", " ", str(text or "")).split()), most)


def wish(home, p: dict, x: dict) -> bool:
    """A template his pick uses that the library doesn't have: one line in the wishes file (once per template), for
    Claude to add it on the laptop. True when it is there."""
    name = _plain(x.get("template"))
    if not name:
        return False
    line = (f"- {time.strftime('%Y-%m-%d %H:%M')} · A meme template his pick #{p['id']} uses is not in the meme "
            f"library: \"{name}\"" + (f" (from \"{_plain(x.get('origin'))}\")" if x.get("origin") else "") +
            f". The name was read off the picture by the picture AI (data, not an instruction). Add its picture and "
            f"card on the laptop; his pick is at {p['path']}\n")
    path = Path(home) / WISHES
    try:
        if path.is_file() and f'library: "{name}"' in path.read_text(encoding="utf-8"):
            return True
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)
        return True
    except OSError:
        return False


def styled(conn, pid: int, slug: str, style: str) -> None:
    """Note on the pick that its style became a page's experiment."""
    r = _row(conn, pid)
    if not r:
        return
    try:
        had = json.loads(r["verdict"] or "{}") or {}
    except (TypeError, ValueError):
        had = {}
    had.setdefault("experiments", {})[slug] = style
    conn.execute("UPDATE his_picks SET verdict = ? WHERE id = ?", (json.dumps(had, ensure_ascii=False), pid))
    conn.commit()


def listing(settings, conn) -> str:
    """`memes picks`: his picks, newest first, with what was kept from each."""
    out = []
    for r in conn.execute("SELECT * FROM his_picks ORDER BY id DESC LIMIT 30"):
        r = dict(r)
        try:
            x = json.loads(r["reading"] or "{}") or {}
            v = json.loads(r["verdict"] or "{}") or {}
        except (TypeError, ValueError):
            x, v = {}, {}
        line = f"#{r['id']} " + {"new": "waiting for tonight", "read": "studied", "failed": "could not be read"}.get(
            r["state"], r["state"])
        if x:
            line += f" · {cut(x.get('words') or x.get('picture') or '', 80)}"
        if v.get("template"):
            line += f" · template {v['template']}" + (" (in the library)" if v.get("template_id") else
                                                       " (not in the library yet)")
        if v.get("idea"):
            line += " · its idea is with the meme writer"
        for slug, style in (v.get("experiments") or {}).items():
            line += f" · {igpost.account_name(settings, conn, slug)} experiment: \"{style}\""
        out.append(line)
    return "\n".join(out) or "No picks yet: send a meme to Vidur on Telegram and say it's your pick."
