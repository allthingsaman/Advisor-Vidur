"""The meme bank: memes that are doing much better than usual on other pages right now, read by the AI that sees
pictures, so Vidur's meme writer can remake proven ideas for his own pages (8 Dec 2026).

His words that day, on Vidur's first two memes (both "0 out of any number"): "I feel hard to understand them … anyone
outside that field, the meme feels like a jargon"; "You could just copy someone meme, add your logo, like the same idea
with our own touch." Instagram cuts the reach of plain reposts (its originality rule of 30 Apr 2026), so a meme here is
never reposted: the writer keeps the idea, the reason people laugh, and makes it again in his page's own words and
picture, inside his page's niche ("for all things, it can be about pop culture, movies … On gaming things, it should
be around tech, technology, software development, like tech and gaming").

Where the memes come from:
- the watched Instagram pages (radar.watched already reads them through Business Discovery): a picture post of the
  last four days whose likes beat its page's usual by half again, for its age;
- open Lemmy communities (coding humour, gaming memes: Instagram has few tech meme pages it lets us read): the week's
  top picture posts, every six hours.
Each is read once by the AI that sees pictures: is it a joke, its words, its picture, its format, the joke in one plain
sentence, its niche, what a viewer must know, how clear it is. Only the ones that are jokes in a niche reach the writer.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import statistics
import time
from pathlib import Path

from .. import ai, db, net

BANK_DAYS = 4                     # Instagram posts this young are looked at
KEEP_DAYS = 10                    # rows older than this go
IDEA_DAYS = 7                     # ideas this young reach the writer
BEATS = 1.5                       # likes this many times the page's usual (for the post's age) make a proven meme
LEMMY_EVERY = 6 * 3600
LEMMY_DEFAULT = ("programmer_humor@programming.dev", "programmerhumor@lemmy.ml", "linuxmemes@lemmy.world",
                 "gaming@lemmy.world")     # checked 8 Dec 2026: active, mostly pictures (memes@lemmy.ml left out:
#                                            its week's top was mostly politics)
LANGUAGES = ("english", "hindi", "hinglish", "none")   # his followers read these (Hindi, Hinglish and English only)
LEMMY_TOP = 8                     # the week's top picture posts kept per community
READ_TRIES = 3
FOLDER = "out/memes/bank"
IMAGE = re.compile(r"\.(jpe?g|png|webp)(\?|$)|/pictrs/image/", re.I)
NICHES = {"films": ("films",), "gaming": ("gaming", "tech")}
FORMATS = ("top", "two", "labels", "screenshot", "comic", "other")

READ_PROMPT = (
    'This is a popular post from "{page}". Look at it the way a 20-year-old in India would. Answer only with JSON:\n'
    '{{"meme": true if it is a joke meant to make people laugh (false for plain news, a quote, an advert, a greeting '
    'or just a photo), "words": "the words written on the picture, copied (at most 40 words; \'\' if none)", '
    '"picture": "what the picture shows, in one short line", "format": "top (words above or on one reaction picture), '
    'two (two pictures or panels compared), labels (labels on parts of one picture), screenshot (a tweet or chat), '
    'comic (several panels) or other", "joke": "why people laugh, in one plain sentence", "niche": "films (films, '
    'series, stars, songs), gaming (games, gamers), tech (phones, gadgets, apps, AI, coding, IT jobs), general '
    '(everyday life) or none", "needs": "what a viewer must know to get it, or nothing", "clear": a number from 1 to '
    '10, how fast a random 20-year-old Indian gets it, "off": true if it is about politics, a party, a government, '
    'a war, religion, caste, a community or identity (region, gender, sexuality), a disability or illness, crime, a '
    'tragedy or sex, "language": "the language of its words: english, hindi, hinglish (Hindi words in Roman '
    'letters), another (name it: Tamil, Telugu or any other language counts as another, also in Roman letters) or '
    'none"}}')


# --- collecting ---------------------------------------------------------------------------------------------------

def _at(stamp) -> int | None:
    try:
        return int(dt.datetime.fromisoformat(str(stamp).replace("+0000", "+00:00")).timestamp())
    except ValueError:
        return None


def save(conn, key: str, source: str, page: str, posted_at: int | None, likes: int, ratio: float, image_url: str,
         caption: str, now: int) -> bool:
    """Keep one proven meme (a newer reading of the same post only updates its numbers). True when it is new."""
    had = conn.execute("SELECT 1 FROM meme_bank WHERE key = ?", (key,)).fetchone()
    if had:
        conn.execute("UPDATE meme_bank SET likes = ?, ratio = MAX(ratio, ?), image_url = ?, seen_at = ? WHERE key = ?",
                     (likes, ratio, image_url, now, key))
        return False
    conn.execute("INSERT INTO meme_bank (key, source, page, posted_at, seen_at, likes, ratio, image_url, caption) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (key, source, page, posted_at, now, likes, ratio, image_url, (caption or "")[:400]))
    return True


def from_page(conn, handle: str, found: dict, now: int) -> int:
    """The picture posts of one watched page (its Business Discovery answer) that beat the page's usual: likes plus
    three per comment, against the median of its posts older than a day, for the share of a day the post has had."""
    media = ((found.get("media") or {}).get("data")) or []
    rows = []
    for m in media:
        at = _at(m.get("timestamp"))
        if at is None:
            continue
        rows.append((m, at, int(m.get("like_count") or 0) + 3 * int(m.get("comments_count") or 0)))
    old = [x[2] for x in rows if now - x[1] > 86400]
    if len(old) < 3:
        return 0
    usual = statistics.median(old) or 1
    n = 0
    for m, at, likes in rows:
        if now - at > BANK_DAYS * 86400 or m.get("media_type") not in ("IMAGE", "CAROUSEL_ALBUM"):
            continue
        url = m.get("media_url") or ""
        if not url:
            continue
        ratio = round(likes / usual / min(1.0, max(1 / 24, (now - at) / 86400)), 2)
        if ratio >= BEATS:
            n += save(conn, m.get("permalink") or url, f"instagram:@{handle}", f"@{handle}", at, likes, ratio, url,
                      m.get("caption") or "", now)
    return n


def lemmy(settings, conn, now: int | None = None, get=net.get) -> int:
    """The week's top picture posts of the open Lemmy communities, every six hours. A post's ratio is its score
    against the median score of its community's top posts."""
    now = int(now or time.time())
    if now - int(db.get_meta(conn, "bank_lemmy_at") or 0) < LEMMY_EVERY:
        return 0
    db.set_meta(conn, "bank_lemmy_at", now)
    conn.commit()
    names = [str(x) for x in (settings.get("instagram.memes.lemmy") or LEMMY_DEFAULT) if "@" in str(x)]
    n = 0
    for full in names:
        name, _, site = full.partition("@")
        try:
            r = get(f"https://{site}/api/v3/post/list?community_name={name}&sort=TopWeek&limit=40", timeout=25)
            posts = (r.json() or {}).get("posts") or [] if r.status == 200 else []
        except (net.NetError, ValueError):
            continue
        pics = [p for p in posts if IMAGE.search(str((p.get("post") or {}).get("url") or ""))
                and not (p.get("post") or {}).get("nsfw")]
        scores = [int((p.get("counts") or {}).get("score") or 0) for p in pics]
        if len(pics) < 3:
            continue
        usual = statistics.median(scores) or 1
        for p in sorted(pics, key=lambda p: -int((p.get("counts") or {}).get("score") or 0))[:LEMMY_TOP]:
            post, score = p["post"], int((p.get("counts") or {}).get("score") or 0)
            n += save(conn, post.get("ap_id") or post["url"], f"lemmy:{full}", full, _at(post.get("published")),
                      score, round(score / usual, 2), post["url"], post.get("name") or "", now)
    conn.commit()
    return n


# --- reading -------------------------------------------------------------------------------------------------------

def _clean(reading: dict) -> dict:
    out = {k: " ".join(str(reading.get(k) or "").split())[:300] for k in ("words", "picture", "joke", "needs")}
    out["meme"] = reading.get("meme") is True
    niche = str(reading.get("niche") or "none").lower().split()[0] if reading.get("niche") else "none"
    out["niche"] = niche if niche in ("films", "gaming", "tech", "general", "none") else "none"
    fmt = str(reading.get("format") or "other").lower().split()[0] if reading.get("format") else "other"
    out["format"] = fmt if fmt in FORMATS else "other"
    try:
        out["clear"] = max(1, min(10, int(float(reading.get("clear") or 0))))
    except (TypeError, ValueError):
        out["clear"] = 1
    out["off"] = reading.get("off") is not False          # no answer counts as off: never a guess
    lang = str(reading.get("language") or "").lower().split()
    out["language"] = lang[0] if lang else "unknown"
    return out


def usable(x: dict) -> bool:
    """A reading the writer may take: a joke in a niche, not about politics, religion, crime or the like (Vidur's
    posts keep those out), in a language his followers read."""
    return bool(x.get("meme") and x.get("niche") not in (None, "none") and x.get("joke") and x.get("off") is False
                and x.get("language") in LANGUAGES)


def read(settings, conn, pool, home, now: int | None = None, most: int = 4, fetch=None, see=None) -> int:
    """Read the best new memes with the AI that sees pictures (a few a run). A joke in a niche becomes an idea; the
    rest are skipped. Returns how many were read."""
    from . import critic, picture
    now = int(now or time.time())
    fetch, see = fetch or picture.download, see or critic._see
    folder = Path(home) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    rows = [dict(r) for r in conn.execute("SELECT * FROM meme_bank WHERE state = 'new' AND seen_at >= ? "
                                          "ORDER BY ratio DESC LIMIT ?", (now - KEEP_DAYS * 86400, most))]
    done = 0
    for r in rows:
        conn.execute("UPDATE meme_bank SET tries = tries + 1 WHERE key = ?", (r["key"],))
        conn.commit()
        got = fetch(r["image_url"])
        reading = None
        if got:
            path = folder / f"{hashlib.sha1(r['key'].encode()).hexdigest()[:16]}.jpg"
            path.write_bytes(got[0])
            try:
                reading = see(settings, pool, home, str(path), READ_PROMPT.format(page=r["page"]), max_out=400, down=True)
            except ai.NoEyes:                    # nobody can look now: the meme keeps its try, the next run goes on
                conn.execute("UPDATE meme_bank SET tries = tries - 1 WHERE key = ?", (r["key"],))
                conn.commit()
                break
        if not isinstance(reading, dict):
            if int(r["tries"]) + 1 >= READ_TRIES:
                conn.execute("UPDATE meme_bank SET state = 'skip' WHERE key = ?", (r["key"],))
            conn.commit()
            continue
        x = _clean(reading)
        state = "read" if usable(x) else "skip"
        conn.execute("UPDATE meme_bank SET reading = ?, read_at = ?, state = ? WHERE key = ?",
                     (json.dumps(x, ensure_ascii=False), now, state, r["key"]))
        conn.commit()
        done += 1
    return done


# --- for the writer ------------------------------------------------------------------------------------------------

FOREIGN_SHARE = 1 / 3              # a page with this share of its memes in another language gives no ideas


def foreign_pages(conn) -> set[str]:
    """The pages that mostly post in a language his followers don't read (8 Dec 2026: a Tamil page's memes in Roman
    letters were read as Hinglish; its memes in Tamil letters were not). Every reading counts, skipped ones too."""
    count: dict[str, list[int]] = {}
    for page, reading in conn.execute("SELECT COALESCE(page, source), reading FROM meme_bank WHERE reading IS NOT NULL"):
        try:
            lang = json.loads(reading).get("language")
        except (TypeError, ValueError):
            continue
        if lang in (None, "none", "unknown"):
            continue
        n = count.setdefault(page, [0, 0])
        n[0] += lang not in LANGUAGES
        n[1] += 1
    return {p for p, (bad, all_) in count.items() if bad >= 2 and bad / all_ >= FOREIGN_SHARE}


def ideas(conn, slug: str, side: str, now: int, most: int = 8, avoid=()) -> list[dict]:
    """Proven ideas for one page, best first: its own niche first (films, or gaming and tech), then everyday ones the
    writer can bring into the niche. Never one this page used already."""
    mine = NICHES.get(side, ())
    other = foreign_pages(conn)
    out = []
    for r in conn.execute("SELECT * FROM meme_bank WHERE state = 'read' AND seen_at >= ?", (now - IDEA_DAYS * 86400,)):
        r = dict(r)
        used = json.loads(r["used"] or "{}")
        if slug in used or r["key"] in avoid or (r["page"] or r["source"]) in other:
            continue
        x = json.loads(r["reading"] or "{}")
        if x.get("niche") not in (*mine, "general") or not usable(x) or (x.get("for") and slug not in x["for"]):
            continue
        fit = 2 if x.get("niche") in mine else 1
        out.append({**r, **x, "fit": fit, "rank": fit * 10 + min(float(r["ratio"] or 0), 10) * x.get("clear", 1) / 10})
    out.sort(key=lambda r: -r["rank"])
    return out[:most]


def use(conn, key: str, slug: str, now: int) -> None:
    r = conn.execute("SELECT used FROM meme_bank WHERE key = ?", (key,)).fetchone()
    if r:
        used = json.loads(r["used"] or "{}")
        used[slug] = now
        conn.execute("UPDATE meme_bank SET used = ? WHERE key = ?", (json.dumps(used), key))


def prune(conn, home, now: int) -> None:
    conn.execute("DELETE FROM meme_bank WHERE seen_at < ?", (now - KEEP_DAYS * 86400,))
    folder = Path(home) / FOLDER if home else None
    if folder and folder.is_dir():
        for f in folder.iterdir():
            if f.is_file() and now - f.stat().st_mtime > KEEP_DAYS * 86400:
                f.unlink(missing_ok=True)


def line_of(n: int, i: dict) -> str:
    """One proven idea as the writer sees it."""
    likes = f"{int(i.get('likes') or 0):,}"
    words = f' Words on it: "{i["words"]}".' if i.get("words") else ""
    if i.get("source") == "his":                          # a meme he sent as great (picks.py, 12 Dec 2026)
        return (f"P{n}. [{i.get('niche')}, HIS PICK: the owner sent it as a great meme, format {i.get('format')}] "
                f"Joke: {i.get('joke')}{words} Picture: {i.get('picture')}. Needs: {i.get('needs') or 'nothing'}.")
    return (f"P{n}. [{i.get('niche')}, {likes} likes, {float(i.get('ratio') or 0):g}x its page's usual, "
            f"format {i.get('format')}] Joke: {i.get('joke')}{words} Picture: {i.get('picture')}. "
            f"Needs: {i.get('needs') or 'nothing'}.")


def status(conn, now: int) -> str:
    rows = conn.execute("SELECT state, COUNT(*) FROM meme_bank WHERE seen_at >= ? GROUP BY state",
                        (now - KEEP_DAYS * 86400,)).fetchall()
    have = {r[0]: r[1] for r in rows}
    return (f"Meme bank: {have.get('read', 0)} ideas ready, {have.get('new', 0)} to read, "
            f"{have.get('skip', 0)} skipped (not a joke, or outside the niches)")
