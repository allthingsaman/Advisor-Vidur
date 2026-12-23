"""The template shelf (1.12.0): evergreen reaction stills and their famous lines, kept for years.

His word, 7 Dec 2026: "I really like that point, that we will keep some classic reaction, because there are some meme
material, some meme template which is evergreen. Like there are lot of from Phir Hera Pheri movie or from Akshay Kumar
movies … So you just have to find the right templates to keep."

The shelf starts from the research (cards/meme-templates.yaml: each template's film or show, who says it, the line word
for word, its short form, when it is used, its emotions, the scene, a search that finds the still, and a star-to-line
map: when a star is in the news, the star's own famous line). The Sunday note (radar.weekly) adds new lines many
people use. A template's still is found once, the first time it is wanted: a web search's pictures and the film's own
stills, each looked at by the AI that sees pictures (is it that scene, with no words already written on it?), and kept
in memes/templates/. Shelf stills are exempt from the "never the same picture" rule: a classic is meant to come back.
"""
from __future__ import annotations

import json
import random
import re
import time
from pathlib import Path

from .. import ai, db, websearch

SEED = "meme-templates.yaml"       # in cards/: the research's templates and the star-to-line map
FOLDER = "memes/templates"
RETRY = 7 * 86400                  # a template whose still wasn't found is tried again after a week
LOOKS_AT = 4                       # pictures the AI looks at per template
EMOTIONS = ("shock", "smug", "frustration", "joy", "confusion", "betrayal", "waiting", "broke", "flex", "denial")
CHECK = (
    "This picture should be the meme template from {source}: {scene} ({who}). Look at it. Answer only with JSON: "
    '{{"match": true if it shows that scene or clearly that character in that moment, "words": true if any caption, '
    'subtitle, meme text or watermark is written on the picture, "where": "where those words are: top, bottom, '
    'middle, all over or none", "why": "under 12 words"}}')
TRIM = 0.3                         # the share of a picture cut off the edge that holds a meme's caption


def _seed_path(home) -> Path | None:
    return Path(home) / "cards" / SEED if home else None


def _read(path: Path) -> dict:
    from ..settings import _read_yaml
    try:
        got = _read_yaml(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, Exception):     # a broken file never stops a meme: the shelf keeps what it had
        return {}
    if isinstance(got, list):
        return {"templates": got}
    return got if isinstance(got, dict) else {}


def _id(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:60]


def add(conn, t: dict, by: str, now: int, update: bool = False) -> bool:
    """One template on the shelf (a new id only, unless `update`: the seed's words win, its still and uses stay)."""
    if not isinstance(t, dict) or not str(t.get("line") or t.get("short") or "").strip():
        return False
    tid = _id(t.get("id") or t.get("short") or t.get("line"))
    if not tid:
        return False
    emotions = [str(e).lower() for e in t.get("emotions") or [] if str(e).lower() in EMOTIONS]
    vals = {k: str(t.get(k) or "").strip()[:400] for k in ("source", "who", "line", "short", "meaning", "scene",
                                                            "search", "tmdb", "lasting")}
    vals["line"] = vals["line"] or vals["short"]
    pages = str(t.get("pages") or "both").lower()
    vals["pages"] = pages if pages in ("both", "films", "gaming") else "both"
    vals["emotions"] = json.dumps(emotions)
    row = conn.execute("SELECT id FROM meme_templates WHERE id = ?", (tid,)).fetchone()
    if row and not update:
        return False
    card = _card(t)
    if row:
        conn.execute("UPDATE meme_templates SET source = ?, who = ?, line = ?, short = ?, meaning = ?, scene = ?, "
                     "search = ?, tmdb = ?, lasting = ?, pages = ?, emotions = ? WHERE id = ?",
                     (vals["source"], vals["who"], vals["line"], vals["short"], vals["meaning"], vals["scene"],
                      vals["search"], vals["tmdb"], vals["lasting"], vals["pages"], vals["emotions"], tid))
        _save_card(conn, tid, card)
        return True
    conn.execute("INSERT INTO meme_templates (id, source, who, line, short, meaning, emotions, scene, search, tmdb, "
                 "pages, lasting, added_at, added_by, state) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new')",
                 (tid, vals["source"], vals["who"], vals["line"], vals["short"], vals["meaning"], vals["emotions"],
                  vals["scene"], vals["search"], vals["tmdb"], vals["pages"], vals["lasting"], now, by))
    _save_card(conn, tid, card)
    return True


def _card(t: dict) -> dict:
    """The map's fields of a shelf template (1.14.0): its structure, the feeling on the face, the situations it fits,
    when it fits and must not be used, its text spots, whether it needs its own line, whose face, harm. Held to the
    library's fixed lists; an Indian classic is known to everyone (India 5) unless the seed says less."""
    from . import library
    sits = [s for s in (library._pick(x, library.SITUATIONS) for x in (t.get("situations") or [])) if s][:3] \
        if isinstance(t.get("situations"), list) else []
    slots = [str(x).strip()[:80] for x in (t.get("slots") or []) if str(x).strip()][:6] \
        if isinstance(t.get("slots"), list) else []
    try:
        india = max(0, min(5, int(t.get("india", 5))))
    except (TypeError, ValueError):
        india = 5
    return {"structure": library._pick(t.get("structure"), library.STRUCTURES, "reaction"),
            "feeling": library._pick(t.get("feeling"), library.FEELINGS, ""), "situations": sits,
            "fits": str(t.get("fits") or "").strip()[:240], "not_fits": str(t.get("not_fits") or "").strip()[:200],
            "slots": slots, "needs_line": t.get("needs_line") is True, "frame": str(t.get("frame") or "").strip()[:160],
            "harm": t.get("harm") is True, "india": india, "origin": "shelf", "kind": "still"}


def _save_card(conn, tid: str, c: dict) -> None:
    conn.execute("UPDATE meme_templates SET structure = ?, feeling = ?, situations = ?, fits = ?, not_fits = ?, "
                 "slots = ?, needs_line = ?, frame = ?, harm = ?, india = ?, origin = COALESCE(origin, ?), "
                 "kind = COALESCE(kind, ?), vector = CASE WHEN fits IS ? THEN vector ELSE NULL END WHERE id = ?",
                 (c["structure"], c["feeling"], json.dumps(c["situations"]), c["fits"], c["not_fits"],
                  json.dumps(c["slots"], ensure_ascii=False), int(c["needs_line"]), c["frame"], int(c["harm"]),
                  c["india"], c["origin"], c["kind"], c["fits"], tid))


def sync(conn, home, now: int | None = None) -> int:
    """Bring the seed file onto the shelf when it changed. Returns how many templates it holds."""
    path = _seed_path(home)
    if not path or not path.is_file():
        return 0
    stamp = int(path.stat().st_mtime)
    if db.get_meta(conn, "shelf_seed_at") == stamp:
        return 0
    got = _read(path)
    n = 0
    for t in got.get("templates") or []:
        n += add(conn, t, "research", int(now or time.time()), update=True)
    stars = got.get("stars")
    if isinstance(stars, dict):
        db.set_meta(conn, "shelf_stars", {str(k): [str(x) for x in (v if isinstance(v, list) else [v])][:4]
                                          for k, v in stars.items()})
    db.set_meta(conn, "shelf_seed_at", stamp)
    conn.commit()
    return n


def get(conn, tid: str) -> dict | None:
    row = conn.execute("SELECT * FROM meme_templates WHERE id = ?", (_id(tid),)).fetchone()
    return dict(row) if row else None


def shortlist(conn, kind: str, n: int = 30, now: int | None = None, rnd=None) -> list[dict]:
    """Templates for an account's side (films or gaming), the least used lately first, with some chance in it so the
    writer doesn't see the same thirty every time."""
    rnd = rnd or random.Random(int(now or time.time()) // 3600)
    rows = [dict(r) for r in conn.execute("SELECT * FROM meme_templates WHERE state NOT IN ('bad', 'no-still', 'listed') AND "
                                          "harm = 0 AND pages IN ('both', ?)", (kind,))]   # one with no still would fail (8 Dec)
    rows.sort(key=lambda r: (r["uses"] or 0) + rnd.random() * 1.5)
    return rows[:n]


def stars(conn) -> dict:
    return db.get_meta(conn, "shelf_stars") or {}


def star_lines(conn, text: str) -> list[str]:
    """The famous lines of the stars named in the text ("Salman Khan: Ek baar jo maine commitment kar di …")."""
    low = str(text or "").lower()
    out = []
    for star, lines in stars(conn).items():
        names = [star.lower()] + [p for p in star.lower().split() if len(p) > 4]
        if any(re.search(rf"\b{re.escape(x)}\b", low) for x in names[:1]) or \
                (len(names) > 1 and re.search(rf"\b{re.escape(star.lower())}\b", low)):
            out.append(f"{star}: " + " | ".join(lines))
    return out[:6]


def match(conn, text: str) -> str | None:
    """The template the writer meant: its exact id, else the one whose id or line shares most of the words (half at
    least), e.g. "Utha le re Baba" or "baburao-utha-le" for utha-le-re-baba, or the film ("hera_pheri": its least used
    template) (8 Dec 2026: "no such template" turned down good options). None when nothing is close."""
    want = _id(text)
    if not want:
        return None
    words = set(want.split("-"))
    best, score = None, 0.0
    for tid, short, line, source in conn.execute("SELECT id, short, line, source FROM meme_templates WHERE state NOT "
                                                 "IN ('bad', 'no-still', 'listed') AND harm = 0 ORDER BY uses, id"):
        if tid == want:
            return tid
        for name in (tid, _id(short or ""), _id(line or "")[:60], _id(re.sub(r"\(.*?\)", "", source or ""))):
            have = set(name.split("-")) - {""}
            if have:
                got = len(words & have) / len(words | have)
                if got > score:
                    best, score = tid, got
    return best if score >= 0.5 else None


def line_of(t: dict) -> str:
    emo = ", ".join(json.loads(t.get("emotions") or "[]"))
    return (f"{t['id']}: \"{(t.get('short') or t['line'])[:60]}\" ({(t.get('source') or '?')[:40]}; "
            f"{(t.get('meaning') or '')[:80]}{'; ' + emo if emo else ''})"
            f"{' [line only: no still yet, use a still or ai picture]' if t.get('state') == 'no-still' else ''}")


def used(conn, tid: str, now: int) -> None:
    conn.execute("UPDATE meme_templates SET uses = uses + 1, last_used = ? WHERE id = ?", (now, _id(tid)))


YT_THUMB = re.compile(r"^https?://i\.ytimg\.com/vi(?:_webp)?/([\w-]{6,})/(?:hq|mq|sd|maxres)?default\.(?:jpg|webp)", re.I)
NEVER = re.compile(r"lookaside\.(?:instagram|fbsbx)\.com|/crawler/", re.I)


def _choices(url: str) -> list[str]:
    """The ways to fetch one search picture, best first: a YouTube thumbnail at its full size (the small one a search
    gives is 480 px, too small to fill a meme), never the Instagram crawler links (they don't download)."""
    m = YT_THUMB.match(url)
    if m:
        return [f"https://i.ytimg.com/vi/{m.group(1)}/maxresdefault.jpg", f"https://i.ytimg.com/vi/{m.group(1)}/sddefault.jpg"]
    return [] if NEVER.search(url) else [url]


def _candidates(settings, conn, t: dict, now: int, search=None) -> list[list[str]]:
    """The template's pictures from the web, each a list of ways to fetch it. A second search (the scene by name) when
    the first gives too few."""
    search = search or websearch.search_full
    q = t.get("search") or f"{t.get('source') or ''} {t.get('who') or ''} {t.get('short') or ''}"
    out: list[list[str]] = []
    for query in (f"{q} meme template", f"{t.get('source') or ''} {t.get('who') or ''} {t.get('short') or t.get('line') or ''} scene"):
        _, images, _ = search(settings, conn, " ".join(query.split()), None, now, counter="websearch_day:memes", images=True)
        for url in images or []:
            ways = _choices(url)
            if ways and ways not in out:
                out.append(ways)
        if len(out) >= LOOKS_AT * 2:
            break
    return out


def still(settings, conn, home, pool, tid: str, now: int | None = None, search=None, fetch=None, see=None) -> str | None:
    """The template's still: kept, else found now (a web search's pictures, each looked at by the AI). None when none
    fits (tried again after a week)."""
    from . import picture
    now = int(now or time.time())
    t = get(conn, tid)
    if not t:
        return None
    if t.get("image") and Path(t["image"]).is_file():
        return t["image"]
    if t.get("tried_at") and now - int(t["tried_at"]) < RETRY:
        return None
    conn.execute("UPDATE meme_templates SET tried_at = ? WHERE id = ?", (now, t["id"]))
    conn.commit()
    fetch = fetch or picture.download
    see = see or ai.see
    folder = Path(home) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    looked = 0
    found = _candidates(settings, conn, t, now, search=search)
    conn.commit()
    for ways in found:
        if looked >= LOOKS_AT:
            break
        got = url = None
        for url in ways:
            got = fetch(url)
            if got:
                break
        if not got:
            continue
        data, _ = got
        looked += 1
        try:
            verdict = _verdict(settings, pool, see, t, data)
        except ai.NoEyes:                # nobody can look now: the template isn't "without a still", the next want tries
            conn.execute("UPDATE meme_templates SET tried_at = ? WHERE id = ?", (t.get("tried_at"), t["id"]))
            conn.commit()
            return None
        if verdict.get("match") is True and verdict.get("words") is True and verdict.get("where") in ("top", "bottom"):
            cut = _trim(settings, folder, data, verdict["where"])   # the right scene with a caption: cut that band
            try:
                again = _verdict(settings, pool, see, t, cut) if cut else {}
            except ai.NoEyes:
                again = {}
            if again.get("match") is True and again.get("words") is not True:
                data, verdict = cut, again
        if verdict.get("match") is True and verdict.get("words") is not True:
            path = folder / f"{t['id']}{picture._ext(data)}"
            path.write_bytes(data)
            conn.execute("UPDATE meme_templates SET image = ?, image_from = ?, state = 'ready' WHERE id = ?",
                         (str(path), url[:300], t["id"]))
            conn.commit()
            return str(path)
    conn.execute("UPDATE meme_templates SET state = 'no-still' WHERE id = ?", (t["id"],))
    conn.commit()
    return None


def _verdict(settings, pool, see, t: dict, data: bytes) -> dict:
    """The AI's answer on one picture of the template ({} when none; ai.NoEyes when nobody could look). 600 tokens:
    the AI that sees pictures thinks first, and at 120 it answered nothing (42 of 62 templates had no still until 8
    Dec 2026)."""
    try:
        reply = see(CHECK.format(source=t.get("source") or "an Indian film", scene=t.get("scene") or t["line"],
                                 who=t.get("who") or ""), _small(data) or data, settings=settings, pool=pool,
                    max_out=600)
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.text.strip())
        got = json.loads(text[text.find("{"):text.rfind("}") + 1])
    except ai.NoEyes:
        raise
    except (ai.AIError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _trim(settings, folder: Path, data: bytes, where: str) -> bytes | None:
    """The picture without its top or bottom TRIM, where a meme's caption sits (8 Dec 2026: most of the web's copies
    of a classic scene carry someone's caption). Cut where Pillow is (card.cut_band); None when it can't be."""
    from . import card
    src, out = folder / "_trim-in.img", folder / "_trim-out.jpg"
    try:
        src.write_bytes(data)
        got = card.cut_band(settings, str(src), str(out), where, TRIM)
        return Path(got).read_bytes() if got else None
    except OSError:
        return None
    finally:
        src.unlink(missing_ok=True)
        out.unlink(missing_ok=True)


def _small(data: bytes) -> bytes | None:
    """A 768 px JPEG of the picture for the AI that sees (Pillow where it is; else the picture as it is)."""
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            im = im.convert("RGB")
            im.thumbnail((768, 768))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=85)
            return buf.getvalue()
    except Exception:                               # no Pillow here (Hermes' own Python), or a picture it can't open
        return None
