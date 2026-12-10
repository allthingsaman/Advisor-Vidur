"""The meme template library and its map (1.14.0).

His words, 8 Dec 2026: "download all of them, the GIF and the images … you have to categorize them, you have to map
them as their description, like what was the description of this template, how famous this template in India, how
frequently the memes on that template will be made, and then you make the category. Then you have to find one of them
to use in that situation category wise" … "to save our tokens, that our token don't get waste on some irrelevant meme".

Where templates come from: imgflip's ranked lists of meme templates and GIF templates (their order is how much people
use them), the Indian shelf (cards/meme-templates.yaml, shelf.py), his own, and rising ones the bank finds. Each is a row
of meme_templates. A row with a card (what it means, the scene, its structure, the feeling, the situations it fits, its
famous line, how well India knows it, the pages it suits, whether it lasts, harm) and a meaning fingerprint (an
embedding of what it fits) is on the map: finding the best few for a joke is code and arithmetic, and no AI reads the
shelf.

The cards are written once on the laptop with the server's own models and checked by Claude before they ship (his rule,
8 Dec 2026), kept in cards/meme-library.jsonl, and brought onto each machine's shelf by sync(). Each machine fetches
the files itself from imgflip, slowly (2 seconds between requests; imgflip's robots rules allow the lists).
"""
from __future__ import annotations

import base64
import html as htmllib
import json
import math
import re
import struct
import time
from pathlib import Path

from .. import ai, db, net

LISTS = {"imgflip": "https://imgflip.com/memetemplates?page={n}",
         "imgflip-gif": "https://imgflip.com/gif-templates?page={n}"}
PAGE_OF = {"imgflip": "https://imgflip.com/memetemplate/{slug}",
           "imgflip-gif": "https://imgflip.com/memetemplate/{slug}"}
FILE_URL = "https://i.imgflip.com/{code}.{ext}"
EXAMPLES_URL = "https://imgflip.com/meme/{slug}"          # the memes made on a template; ?sort=top-365d = this year's best
SPOTS_URL = "https://imgflip.com/memegenerator/{slug}"    # its maker's text boxes (in the page's `memes` data)
MOST_EXAMPLES = 10
API = "https://api.imgflip.com/get_memes"          # the top 100, with how many memes were made on each
FOLDER = "memes/library"
CARDS = "meme-library.jsonl"                       # in cards/: the written cards, shipped to the server
PAUSE = 2.0                                        # seconds between requests to imgflip
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"}
MOST_PAGES = 150                                   # 40 a page: 6,000 at most per list

STRUCTURES = {
    "reaction": "one face or moment reacts to the line",
    "choice": "picking one thing over another (reject and approve, two buttons)",
    "compare": "two things side by side (expectation and reality, this and that)",
    "levels": "rising levels, each panel bigger or smarter than the last",
    "labels": "names written on people or objects in one picture",
    "then-now": "before and after, the same thing years apart",
    "swap": "an object in the picture (a book, a screen, a poster, a sign) shows another picture",
    "comic": "three or four panels telling a small story with a twist",
    "text": "mostly words, the picture only sets the mood",
}
FEELINGS = ("shock", "smug", "angry", "holding-anger", "sad", "disappointed", "joy", "excited", "confused", "proud",
            "scared", "plotting", "laughing", "tired", "awkward", "betrayed", "deadpan", "nervous")
SITUATIONS = (
    "choosing-between-two", "rejecting-and-approving", "expectation-vs-reality", "then-vs-now",
    "small-mistake-big-disaster", "caught-red-handed", "ignoring-advice", "waiting-or-delay", "price-shock",
    "broke-no-money", "showing-off", "denial", "betrayal", "overconfidence", "plan-goes-wrong", "pretending-to-work",
    "boss-or-authority", "parents", "friends-group", "exams-or-study", "meetings-and-office", "tech-or-bug-failure",
    "fan-war", "hype-then-letdown", "unexpected-twist", "awkward-moment", "revenge", "nostalgia", "escalation",
    "sarcastic-praise", "everyone-vs-me", "secret-plan", "late-realisation", "rising-chaos", "underdog-wins",
    "ignored-or-left-out", "copying-or-remake", "spoilers")
PAGES = ("films", "gaming", "both", "none")
LASTING = ("evergreen", "fresh", "dated")
INDIA_FLOOR = 3            # a global template must be this well known in India (0-5) to be offered
KNOWN_FLOOR = 0.6          # the card writer must be this sure it knows the template

LOOK_PROMPT = (
    "This is a meme template ({name}). Describe the picture for someone who will write a meme on it. Answer only with "
    'JSON: {{"panels": how many separate pictures or panels, "layout": "how they sit: one picture, two side by side, '
    'two stacked, a grid…", "faces": [{{"where": "left, right, top, bottom, middle, panel 1…", "who": "a man, a woman, '
    'a cartoon cat…", "feeling": "the feeling on the face in 1-3 words"}}], "words": true if words are already written on '
    'it, "empty": "where there is empty space for words", "swap": "an object that could show another picture (a book, '
    'screen, poster, sign, card) and where it is, or none"}}')

CARD_SYSTEM = (
    "You write reference cards for meme templates, for a meme writer who works for Indian Instagram pages (ages 16 to "
    "30). Be exact and plain. If you don't know this exact template, say so with a low 'known' value. Name a film, "
    "show, comic, person or year only when the template's name, its other names or the captions name it; otherwise "
    "describe only what is in the picture. For what is in the picture (who stands where, who shows which feeling, how "
    "many panels), trust the model that looked at it over your memory. For how people use it, trust the real "
    "captions over your memory. Read them as a set: which spot holds the setup and which the twist; when two spots "
    "hold the same words in most memes, the template repeats them (a second read with a new face), so say that in "
    "the slots; when a panel has no words in most memes, it is a silent reaction, so say that too. Write the card "
    "from that pattern, and write an example that follows it exactly.")
CARD_PROMPT = (
    "Template: {name}\nAlso called: {aliases}\nImgflip rank: {rank} of its list{uses}\nKind: {kind}\n"
    "What the picture shows (from a model that looked at it): {looks}\n"
    "Real memes people made on it (their captions; ';' separates the text spots, the part before '—' is the post's "
    "title):\n{examples}\n\n"
    "Write its card. Answer only with JSON:\n"
    '{{"known": 0 to 1, how sure you are that you know this exact template and how people use it (if the real '
    "captions share a clear pattern, you know how it is used even if you never saw it before; if they disagree or "
    "there are none, rely on what you truly know),\n"
    '"meaning": "what the template means when people use it, one sentence",\n'
    '"scene": "where the picture comes from and what is happening in it, one sentence",\n'
    '"structure": one of {structures},\n'
    '"feeling": the feeling the reader sees, one of {feelings},\n'
    '"situations": up to 3 of {situations},\n'
    '"fits": "one sentence: the kind of joke it fits",\n'
    '"not_fits": "one sentence: when it must not be used",\n'
    '"line": "the template\'s own famous words if it has any, else \'\'",\n'
    '"needs_line": true if the template only works with those famous words (or a one-word change of them) on it,\n'
    '"slots": ["what goes in each text spot, in order, e.g. the thing rejected", "the thing approved"; a repeated '
    'spot says \'the same words as spot N\', a silent panel says \'no words: the reaction\'],\n'
    '"india": 0 to 5, how well Indian Instagram users aged 16 to 30 know this template (5 = everyone, 0 = nobody),\n'
    '"pages": "films" (Indian pop culture, films, OTT), "gaming" (games and tech), "both" or "none",\n'
    '"lasting": "evergreen" (used for years), "fresh" (a recent trend) or "dated" (people moved on),\n'
    '"harm": true only if the scene comes from sexual harassment or a real death, tragedy or grief (a name or captions '
    'pointing to a real attack, disaster or death, like 9/11, count), the template mocks a religion, caste, community, '
    'gender or disability, or it is about Indian party politics (a famous politician\'s meme face from abroad is not '
    'harm by itself),\n'
    '"example": "one new example meme for an Indian page in English or Hinglish (Roman letters), written into the '
    'slots in the same pattern as the real captions, never a copy of one"}}')


# --- reading imgflip -------------------------------------------------------------------------------------------

def parse_list(page: str, origin: str) -> list[dict]:
    """The templates on one page of an imgflip list, in its order: name, slug, the file's code."""
    out = []
    for box in re.findall(r'<div class="mt-box">(.*?)(?=<div class="mt-box">|$)', page, re.S):
        a = re.search(r'class="mt-title">\s*<a[^>]*href="/(?:meme|memetemplate)/((?:\d+/)?[^"]+)"[^>]*>([^<]+)</a>', box)
        img = re.search(r'src="(?:https?:)?//i\.imgflip\.com/\d+/([A-Za-z0-9]+)\.(?:jpg|png|gif)"', box)
        if not a or not img:
            continue
        out.append({"origin": origin, "slug": a.group(1), "name": htmllib.unescape(a.group(2)).strip(),
                    "code": img.group(1), "kind": "gif" if origin.endswith("gif") or "mt-animated-label" in box
                    else "still"})
    return out


def fetch_list(origin: str, most_pages: int = MOST_PAGES, get=None, sleep=time.sleep) -> list[dict]:
    """A whole imgflip list, page by page until a page comes back empty, each with its rank (1 = most used)."""
    get = get or (lambda url: net.get(url, HEADERS, timeout=30))
    seen, out = set(), []
    for n in range(1, most_pages + 1):
        try:
            r = get(LISTS[origin].format(n=n))
        except net.NetError:
            sleep(PAUSE * 5)
            continue
        found = parse_list(r.text if r.status == 200 else "", origin)
        if not found:
            break
        for t in found:
            if t["code"] not in seen:
                seen.add(t["code"])
                out.append({**t, "rank": len(out) + 1})
        sleep(PAUSE)
    return out


def parse_details(page: str) -> dict:
    """What a template's own page says: its other names, the file's format and size."""
    got = {}
    m = re.search(r"also called:\s*([^<]+)", page)
    if m:
        got["aliases"] = [a.strip() for a in htmllib.unescape(m.group(1)).split(",") if a.strip()][:12]
    m = re.search(r"Format:\s*</?[^>]*>?\s*([a-z0-9]+)", page) or re.search(r"Format:\s*([a-z0-9]+)", page)
    if m:
        got["format"] = m.group(1).lower()
    m = re.search(r"Dimensions:\s*(?:</?[^>]*>\s*)?(\d+)x(\d+)", page)
    if m:
        got["width"], got["height"] = int(m.group(1)), int(m.group(2))
    return got


def parse_examples(page: str, name: str = "", most: int = MOST_EXAMPLES) -> list[str]:
    """The captions of the memes on a template's page, from each picture's alt text ('Title | box 1; box 2 | image
    tagged in … | made w/ Imgflip …'), as 'title — box 1; box 2' (no title when it is only the template's name).
    Each meme once; pictures with no words are left out."""
    out, seen = [], set()
    plain = {"", "blank", "meme", "memes", "untitled", re.sub(r"\W+", " ", name.lower()).strip()}
    for code, a, b in re.findall(r"""src=['"](?:https?:)?//i\.imgflip\.com/([A-Za-z0-9]+)\.\w+['"]\s+"""
                                 r"""alt=(?:'([^']*)'|"([^"]*)")""", page):
        alt = a or b
        if not alt or code in seen:
            continue
        seen.add(code)
        parts = [p.strip() for p in re.split(r"\s+\|\s+", htmllib.unescape(alt))]
        parts = [p for p in parts if not p.startswith("image tagged in") and not p.startswith("made w/")]
        if len(parts) < 2 or not parts[1]:
            continue
        title, words = re.sub(r"\s+", " ", parts[0]), re.sub(r"\s+", " ", " ".join(parts[1:]))
        text = words if re.sub(r"\W+", " ", title.lower()).strip() in plain else f"{title} — {words}"
        if len(text) > 320:
            text = text[:317].rstrip() + "…"
        if text.lower() not in (o.lower() for o in out):
            out.append(text)
        if len(out) >= most:
            break
    return out


def fetch_examples(t: dict, get=None, sleep=time.sleep) -> list[str]:
    """This year's top memes made on the template, else its newest ones ([] when the page has none)."""
    get = get or (lambda url: net.get(url, HEADERS, timeout=30))
    url = EXAMPLES_URL.format(slug=_page_slug(t))
    got: list[str] = []
    for suffix in ("?sort=top-365d", ""):
        try:
            r = get(url + suffix)
            page = r.text if r.status == 200 else ""
        except net.NetError:
            page = ""
        got += [e for e in parse_examples(page, t.get("short") or t.get("name") or "") if e not in got]
        sleep(PAUSE)
        if len(got) >= 5:
            break
    return got[:MOST_EXAMPLES]


def parse_spots(page: str, slug: str) -> list[dict]:
    """The template's text boxes from its generator page (the page's `memes` data: the template is the entry with the
    page's id, else the one named like the slug), in order, as parts of the picture (x, y, w, h from 0 to 1) with the
    words' colour, outline, alignment and whether they are in capitals. [] when the page has none."""
    m = re.search(r"usermemeID=(\d+);\s*memes=", page)
    if not m:
        return []
    try:
        data, _ = json.JSONDecoder().raw_decode(page[m.end():])
    except ValueError:
        return []
    entries = list(data.values()) if isinstance(data, dict) else list(data)
    name = slug.rsplit("/", 1)[-1].lower()
    t = next((e for e in entries if str(e.get("id")) == m.group(1) and m.group(1) != "0"), None) or \
        next((e for e in entries if str(e.get("url_name") or "").lower() == name), None)
    if not t or not t.get("w") or not t.get("h"):
        return []
    try:
        boxes = json.loads(t.get("default_settings") or "[]")
    except ValueError:
        return []
    w, h = float(t["w"]), float(t["h"])
    out = []
    for b in boxes:
        if not isinstance(b, dict) or b.get("type", "text") != "text" or not b.get("w") or not b.get("h"):
            continue
        out.append({"x": round(max(0.0, float(b.get("x") or 0)) / w, 4), "y": round(max(0.0, float(b.get("y") or 0)) / h, 4),
                    "w": round(float(b["w"]) / w, 4), "h": round(float(b["h"]) / h, 4),
                    "color": str(b.get("font_color") or "#ffffff"), "outline": str(b.get("outline_color") or "#000000"),
                    "align": str(b.get("text_align") or "center"), "valign": str(b.get("vertical_align") or "top"),
                    "caps": bool(b.get("force_caps")), "turn": round(float(b.get("rotation") or 0), 1)})
    return out


def fetch_spots(t: dict, get=None, sleep=time.sleep) -> list[dict]:
    get = get or (lambda url: net.get(url, HEADERS, timeout=30))
    try:
        r = get(SPOTS_URL.format(slug=_page_slug(t)))
        page = r.text if r.status == 200 else ""
    except net.NetError:
        page = ""
    sleep(PAUSE)
    return parse_spots(page, _page_slug(t))


def top_uses(get=None) -> dict:
    """imgflip's top 100 with how many memes were made on each, by file code ({'30b1gx': 1593000, …})."""
    get = get or (lambda url: net.get(url, HEADERS, timeout=30))
    try:
        data = json.loads(get(API).text)
    except (net.NetError, ValueError):
        return {}
    out = {}
    for m in (data.get("data") or {}).get("memes") or []:
        code = re.search(r"/([A-Za-z0-9]+)\.\w+$", str(m.get("url") or ""))
        if code and m.get("captions"):
            out[code.group(1)] = int(m["captions"])
    return out


# --- the shelf rows ----------------------------------------------------------------------------------------------

def _id(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:60]


def tid_of(t: dict) -> str:
    base = _id(t["name"]) or t["code"].lower()
    return ("gif-" + base) if t.get("kind") == "gif" else base


def file_of(home, t: dict) -> Path:
    ext = "mp4" if t.get("kind") == "gif" else (t.get("format") or "jpg")
    return Path(home) / FOLDER / t["origin"] / f"{t['code']}.{ext}"


def listed(conn, entries: list[dict], now: int) -> int:
    """Put a fetched list on the shelf: new rows as 'listed' (no card yet), known rows get their new rank."""
    n = 0
    for t in entries:
        tid = tid_of(t)
        row = conn.execute("SELECT id, origin, code FROM meme_templates WHERE id = ?", (tid,)).fetchone()
        if row and (row["origin"] or "shelf") != t["origin"]:
            tid = f"{tid}-{t['code'].lower()}"[:64]                   # another shelf's template has this name
            row = conn.execute("SELECT id, origin, code FROM meme_templates WHERE id = ?", (tid,)).fetchone()
        if row:
            conn.execute("UPDATE meme_templates SET rank = ?, code = ?, origin = ?, slug = ? WHERE id = ?",
                         (t["rank"], t["code"], t["origin"], t.get("slug"), tid))
            continue
        conn.execute("INSERT INTO meme_templates (id, source, line, short, origin, kind, code, slug, rank, added_at, "
                     "added_by, state, pages) VALUES (?, ?, '', ?, ?, ?, ?, ?, ?, ?, 'imgflip', 'listed', 'both')",
                     (tid, "imgflip", t["name"][:120], t["origin"], t["kind"], t["code"], t.get("slug"), t["rank"], now))
        n += 1
    conn.commit()
    return n


def download(home, t: dict, get=None, sleep=time.sleep) -> Path | None:
    """The template's file, fetched once (a picture, or a short MP4 for a GIF). None when imgflip has none."""
    get = get or (lambda url: net.get(url, HEADERS, timeout=60))
    path = file_of(home, t)
    if path.is_file() and path.stat().st_size > 0:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    exts = ["mp4"] if t.get("kind") == "gif" else [t.get("format") or "jpg"] + [e for e in ("jpg", "png")
                                                                                 if e != t.get("format")]
    for ext in exts:
        try:
            r = get(FILE_URL.format(code=t["code"], ext=ext))
        except net.NetError:
            sleep(PAUSE * 3)
            continue
        sleep(PAUSE / 2)
        if r.status == 200 and len(r.body) > 500:
            path = path.with_suffix("." + ext)
            path.write_bytes(r.body)
            return path
    return None


MISSING_EACH = 5          # files fetched per memes run on a machine that got the cards but not the files
MISSING_TRIES = 3


def fetch_missing(conn, home, most: int = MISSING_EACH, get=None, sleep=time.sleep) -> int:
    """Fetch the files of mapped templates this machine doesn't have yet, the best known first, a few a run (the
    server gets the cards from the laptop, not the files). A template whose file fails three runs is turned off."""
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM meme_templates WHERE origin IN ('imgflip', 'imgflip-gif') AND card_at IS NOT NULL AND "
        "(image IS NULL OR image = '') ORDER BY rank, origin")]
    failed = db.get_meta(conn, "library_missing") or {}
    got = 0
    for t in [r for r in rows if usable(r)][:most]:
        path = download(home, t, get=get, sleep=sleep)
        if path:
            conn.execute("UPDATE meme_templates SET image = ? WHERE id = ?", (str(path), t["id"]))
            failed.pop(t["id"], None)
            got += 1
            continue
        failed[t["id"]] = failed.get(t["id"], 0) + 1
        if failed[t["id"]] >= MISSING_TRIES:
            conn.execute("UPDATE meme_templates SET state = 'off' WHERE id = ?", (t["id"],))
            failed.pop(t["id"])
    db.set_meta(conn, "library_missing", failed)
    conn.commit()
    return got


# --- cards ---------------------------------------------------------------------------------------------------------

def _pick(value, allowed, default=None):
    v = str(value or "").strip().lower().replace(" ", "-").replace("_", "-")
    return v if v in allowed else default


def clean_card(raw: dict) -> dict:
    """A card written by an AI, held to the fixed lists (anything outside them is dropped, never guessed)."""
    raw = raw if isinstance(raw, dict) else {}

    def num(v, lo, hi, default):
        try:
            return max(lo, min(hi, float(v)))
        except (TypeError, ValueError):
            return default

    sits = [s for s in (_pick(x, SITUATIONS) for x in (raw.get("situations") or [])
                        if isinstance(raw.get("situations"), list)) if s][:3]
    slots = [str(s).strip()[:80] for s in (raw.get("slots") or []) if str(s).strip()][:6] \
        if isinstance(raw.get("slots"), list) else []
    return {
        "known": round(num(raw.get("known"), 0, 1, 0.0), 2),
        "meaning": str(raw.get("meaning") or "").strip()[:240],
        "scene": str(raw.get("scene") or "").strip()[:240],
        "structure": _pick(raw.get("structure"), STRUCTURES, "reaction"),
        "feeling": _pick(raw.get("feeling"), FEELINGS, ""),
        "situations": sits,
        "fits": str(raw.get("fits") or "").strip()[:240],
        "not_fits": str(raw.get("not_fits") or "").strip()[:200],
        "line": str(raw.get("line") or "").strip().strip('"')[:160],
        "needs_line": raw.get("needs_line") is True,
        "slots": slots,
        "india": int(round(num(raw.get("india"), 0, 5, 0))),
        "pages": _pick(raw.get("pages"), PAGES, "none"),
        "lasting": _pick(raw.get("lasting"), LASTING, "evergreen"),
        "harm": raw.get("harm") is True,
        "example": str(raw.get("example") or "").strip()[:200],
    }


def first_frame(settings, path: Path) -> bytes | None:
    """A JPEG of a GIF template's frame near its middle (ffmpeg), so the AI that sees pictures can look at it."""
    import subprocess
    import tempfile
    from . import reel
    exe = reel.ffmpeg(settings)
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "f.jpg"
        try:
            subprocess.run([exe, "-y", "-loglevel", "error", "-ss", "0.8", "-i", str(path), "-frames:v", "1", str(out)],
                           timeout=30, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return out.read_bytes() if out.is_file() else None


def small(data: bytes, side: int = 768) -> bytes:
    """The picture made small for the AI that sees pictures (any format in, JPEG out)."""
    try:
        from io import BytesIO
        from PIL import Image
        im = Image.open(BytesIO(data)).convert("RGB")
        im.thumbnail((side, side))
        buf = BytesIO()
        im.save(buf, "JPEG", quality=85)
        return buf.getvalue()
    except Exception:
        return data


def write_card(settings, pool, t: dict, picture: bytes | None, role: str = "writer", see=None, ask=None) -> dict:
    """Look at the template (unless an earlier look is kept), then write its card from the look and the real memes
    made on it (t['examples']). Returns the clean card with what the looker saw."""
    see = see or ai.see
    ask = ask or ai.ask_json
    try:
        looks = json.loads(t.get("looks") or "{}") if isinstance(t.get("looks"), str) else (t.get("looks") or {})
    except ValueError:
        looks = {}
    if picture and not looks:
        try:
            reply = see(LOOK_PROMPT.format(name=t.get("short") or t.get("name")), small(picture),
                        settings=settings, pool=pool, max_out=500)
            looks = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.text.strip()))
        except (ai.AIError, ValueError):
            looks = {}
    uses = f", {int(t['uses_global']):,} memes made on it" if t.get("uses_global") else ""
    prompt = CARD_PROMPT.format(
        name=t.get("short") or t.get("name"), aliases=", ".join(json.loads(t.get("aliases") or "[]")) or "none",
        rank=t.get("rank") or "?", uses=uses, kind="a short moving GIF" if t.get("kind") == "gif" else "a still picture",
        looks=json.dumps(looks, ensure_ascii=False)[:900] if looks else "not looked at",
        examples="\n".join(f"- {e}" for e in _examples(t)) or "none found",
        structures=", ".join(STRUCTURES), feelings=", ".join(FEELINGS), situations=", ".join(SITUATIONS))
    raw, reply = ask(prompt, settings=settings, pool=pool, role=role, system=CARD_SYSTEM, max_out=1600,
                     temperature=0.2)
    return {**clean_card(raw), "looks": looks, "by": f"{reply.service}/{reply.model}"}


def _examples(t: dict) -> list[str]:
    raw = t.get("examples")
    try:
        got = json.loads(raw) if isinstance(raw, str) else (raw or [])
    except ValueError:
        got = []
    return [str(e) for e in got if e][:MOST_EXAMPLES]


def card_text(c: dict) -> str:
    """What the meaning fingerprint is made from: what the template is for, in plain words."""
    return " ".join(x for x in (
        c.get("meaning") or "", ("Fits: " + c["fits"]) if c.get("fits") else "",
        ("Situations: " + ", ".join(c.get("situations") or [])) if c.get("situations") else "",
        ("Feeling: " + c["feeling"]) if c.get("feeling") else "",
        ("Famous line: " + c["line"]) if c.get("line") else "") if x)[:1200]


def pack(vec: list[float]) -> str:
    """A fingerprint stored small: half-size floats, base64."""
    return base64.b64encode(struct.pack(f"<{len(vec)}e", *vec)).decode()


def unpack(text: str | None) -> list[float]:
    if not text:
        return []
    raw = base64.b64decode(text)
    return list(struct.unpack(f"<{len(raw) // 2}e", raw))


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def save_card(conn, tid: str, c: dict, now: int) -> None:
    conn.execute(
        "UPDATE meme_templates SET meaning = ?, scene = ?, structure = ?, feeling = ?, emotions = ?, situations = ?, "
        "fits = ?, not_fits = ?, line = ?, slots = ?, india = ?, pages = ?, lasting = ?, harm = ?, example = ?, "
        "known = ?, looks = ?, card_by = ?, card_at = ?, needs_line = ?, state = CASE WHEN state = 'listed' THEN 'carded' ELSE state END "
        "WHERE id = ?",
        (c["meaning"], c["scene"], c["structure"], c["feeling"], json.dumps([c["feeling"]] if c["feeling"] else []),
         json.dumps(c["situations"]), c["fits"], c["not_fits"], c["line"], json.dumps(c["slots"], ensure_ascii=False),
         c["india"], c["pages"], c["lasting"], int(c["harm"]), c["example"], c["known"],
         json.dumps(c.get("looks") or {}, ensure_ascii=False), c.get("by") or "", now, int(c.get("needs_line") or 0),
         tid))


# --- the map ---------------------------------------------------------------------------------------------------------

def usable(t: dict) -> bool:
    """On the map: carded, not harmful, known to the card writer, (for a global template) known in India, and checked
    by Claude: the server's writer misses a template's shape and the order of its text spots often enough that no
    unchecked card is offered (8 Dec 2026)."""
    if t.get("state") in ("bad", "listed", "off") or t.get("harm"):
        return False
    if (t.get("origin") or "shelf") in ("imgflip", "imgflip-gif"):
        return (t.get("known") or 0) >= KNOWN_FLOOR and (t.get("india") or 0) >= INDIA_FLOOR and \
            (t.get("pages") or "none") != "none" and bool(t.get("checked"))
    return True


def find(conn, kind: str, vector: list[float], n: int = 5, structure: str | None = None, media: str | None = None,
         now: int | None = None, avoid: set | None = None) -> list[dict]:
    """The n templates that fit a joke best for one side (films or gaming): the closest meaning first, lifted by how
    well India knows it, how fresh it is and what the numbers taught, held back by recent use. Code and arithmetic
    only: no AI reads the shelf."""
    now = int(now or time.time())
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM meme_templates WHERE vector IS NOT NULL AND vector != '' AND pages IN ('both', ?)", (kind,))]
    scored = []
    for t in rows:
        if not usable(t) or (avoid and t["id"] in avoid):
            continue
        if structure and t.get("structure") != structure:
            continue
        if media and (t.get("kind") or "still") != media:
            continue
        if (t.get("origin") or "shelf") in ("imgflip", "imgflip-gif") and not t.get("image"):
            continue                                    # its file isn't on this machine yet (fetch_missing)
        if t.get("state") == "no-still":
            continue          # no picture was ever found for it (9 Dec 2026: "Apun hi bhagwan hai" was offered and lost)
        close = cosine(vector, unpack(t["vector"]))
        fame = (t.get("india") or (4 if (t.get("origin") or "shelf") == "shelf" else 0)) / 5
        recent = 0.08 if t.get("last_used") and now - int(t["last_used"]) < 3 * 86400 else 0.0
        fresh = 0.03 if t.get("lasting") == "fresh" else (-0.05 if t.get("lasting") == "dated" else 0.0)
        scored.append((close + 0.12 * fame + fresh + 0.05 * float(t.get("score") or 0) - recent, t))
    scored.sort(key=lambda x: -x[0])
    return [dict(t, fit=round(s, 3)) for s, t in scored[:n]]


def embed_rows(settings, conn, pool, rows: list[dict], batch: int = 16, embed=None) -> int:
    embed = embed or ai.embed
    done = 0
    for i in range(0, len(rows), batch):
        part = rows[i:i + batch]
        texts = [card_text(t) or (t.get("short") or t["id"]) for t in part]
        vecs = embed(texts, settings=settings, pool=pool, kind="passage")
        for t, v in zip(part, vecs):
            conn.execute("UPDATE meme_templates SET vector = ? WHERE id = ?", (pack(v), t["id"]))
            done += 1
        conn.commit()
    return done


# --- shipping the cards ----------------------------------------------------------------------------------------------

FIELDS = ("id", "origin", "kind", "code", "slug", "rank", "uses_global", "aliases", "width", "height", "short", "source",
          "meaning", "scene", "structure", "feeling", "situations", "fits", "not_fits", "line", "slots", "india", "pages",
          "lasting", "harm", "example", "known", "looks", "card_by", "card_at", "checked", "vector", "state",
          "needs_line", "examples", "spots")


def export(conn, path: Path) -> int:
    """Write every imgflip row with a card to the shipped file (one JSON object a line)."""
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM meme_templates WHERE origin IN ('imgflip', 'imgflip-gif') AND card_at IS NOT NULL ORDER BY "
        "origin, rank")]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: r.get(k) for k in FIELDS}, ensure_ascii=False) + "\n")
    return len(rows)


def sync(conn, home, now: int | None = None) -> int:
    """Bring the shipped cards onto this machine's shelf when the file changed (the live fields stay: uses, score,
    the file's path)."""
    path = Path(home) / "cards" / CARDS
    if not path.is_file():
        return 0
    stamp = int(path.stat().st_mtime)
    if db.get_meta(conn, "library_cards_at") == stamp:
        return 0
    n = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            c = json.loads(line)
        except ValueError:
            continue
        if not c.get("id") or not c.get("code"):
            continue
        cols = [k for k in FIELDS if k != "id"]
        have = conn.execute("SELECT 1 FROM meme_templates WHERE id = ?", (c["id"],)).fetchone()
        vals = [c.get(k) if not isinstance(c.get(k), (list, dict)) else json.dumps(c.get(k), ensure_ascii=False)
                for k in cols]
        if have:
            conn.execute(f"UPDATE meme_templates SET {', '.join(k + ' = ?' for k in cols)} WHERE id = ?",
                         vals + [c["id"]])
        else:
            conn.execute(f"INSERT INTO meme_templates (id, line, added_at, added_by, {', '.join(cols)}) VALUES "
                         f"(?, ?, ?, 'library', {', '.join('?' for _ in cols)})",
                         [c["id"], c.get("line") or "", int(now or time.time())] + vals)
        f = file_of(home, {**c, "format": Path(c.get("image") or "").suffix.lstrip(".") or None})
        for cand in ([f] + [f.with_suffix(e) for e in (".jpg", ".png", ".mp4")]):
            if cand.is_file():
                conn.execute("UPDATE meme_templates SET image = ? WHERE id = ?", (str(cand), c["id"]))
                break
        n += 1
    db.set_meta(conn, "library_cards_at", stamp)
    conn.commit()
    return n


def status(conn) -> str:
    rows = [dict(r) for r in conn.execute("SELECT origin, kind, state, india, known, harm, pages, checked, vector IS "
                                          "NOT NULL AND vector != '' AS mapped, image FROM meme_templates")]
    by = {}
    for r in rows:
        o = r["origin"] or "shelf"
        b = by.setdefault(o, {"all": 0, "files": 0, "carded": 0, "mapped": 0, "usable": 0})
        b["all"] += 1
        b["files"] += bool(r["image"])
        b["carded"] += r["state"] not in ("listed",) and o != "shelf" or (o == "shelf")
        b["mapped"] += bool(r["mapped"])
        b["usable"] += usable(r) and bool(r["mapped"]) and (o == "shelf" or bool(r["image"]))   # as find() counts
    return "Library: " + "; ".join(f"{o}: {b['all']} ({b['files']} files, {b['carded']} carded, {b['mapped']} mapped, "
                                   f"{b['usable']} on the map)" for o, b in sorted(by.items()))


# --- the command line: python -m vidur memes library … ---------------------------------------------------------------

def command(settings, conn, home, pool, parts: list[str], now: int | None = None) -> str:
    """library list | files [N] | card N [role] [origin] | recard N [role] [origin] | spots N | embed | export |
    find <words> | status"""
    now = int(now or time.time())
    what = parts[0] if parts else "status"
    if what == "list":                         # the whole ranked lists, with the top 100's use counts
        n = 0
        for origin in LISTS:
            got = fetch_list(origin)
            n += listed(conn, got, now)
            print(f"{origin}: {len(got)} listed", flush=True)
        for code, uses in top_uses().items():
            conn.execute("UPDATE meme_templates SET uses_global = ? WHERE code = ?", (uses, code))
        conn.commit()
        return f"{n} new templates listed.\n" + status(conn)
    if what == "files":                        # every listed template's file (and, for the top ones, its details)
        most = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 100000
        rows = [dict(r) for r in conn.execute("SELECT * FROM meme_templates WHERE origin IN ('imgflip', 'imgflip-gif') "
                                              "AND (image IS NULL OR image = '') ORDER BY rank, origin")][:most]
        got = 0
        for t in rows:
            t["name"] = t.get("short")
            if not t.get("aliases") and (t.get("rank") or 9999) <= 800:
                try:
                    r = net.get(PAGE_OF[t["origin"]].format(slug=_page_slug(t)), HEADERS, timeout=30)
                    d = parse_details(r.text if r.status == 200 else "")
                    conn.execute("UPDATE meme_templates SET aliases = ?, width = ?, height = ? WHERE id = ?",
                                 (json.dumps(d.get("aliases") or []), d.get("width"), d.get("height"), t["id"]))
                    t["format"] = d.get("format")
                except net.NetError:
                    pass
                time.sleep(PAUSE)
            path = download(home, t)
            if path:
                conn.execute("UPDATE meme_templates SET image = ? WHERE id = ?", (str(path), t["id"]))
                got += 1
            conn.commit()
            if got % 100 == 0 and got:
                print(f"{got} files", flush=True)
        return f"{got} files fetched.\n" + status(conn)
    if what in ("card", "recard"):   # card N [role] [origin]: the next N cards, the most used first; recard: write
        most = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 10       # a carded one again with its
        role = parts[2] if len(parts) > 2 else "writer"                             # real memes (its look is kept)
        only = parts[3] if len(parts) > 3 else None          # imgflip or imgflip-gif
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM meme_templates WHERE origin IN ('imgflip', 'imgflip-gif') AND "
            + ("card_at IS NULL" if what == "card" else
               "card_at IS NOT NULL AND examples IS NULL AND (checked IS NULL OR checked = '' OR checked = 0)")
            + " AND image IS NOT NULL AND image != '' ORDER BY rank, origin")]
        rows = [r for r in rows if not only or r["origin"] == only][:most]
        out = []
        for t in rows:
            if t.get("examples") is None:                    # a GIF's page shows almost no captions
                t["examples"] = json.dumps(fetch_examples(t) if t["origin"] == "imgflip" else [], ensure_ascii=False)
            if t.get("spots") is None and t["origin"] == "imgflip":       # a GIF becomes a Reel: no spots needed
                conn.execute("UPDATE meme_templates SET spots = ? WHERE id = ?",
                             (json.dumps(fetch_spots(t)), t["id"]))
                conn.commit()
            path = Path(t["image"])
            pic = first_frame(settings, path) if t.get("kind") == "gif" else (path.read_bytes() if path.is_file() else None)
            try:
                c = write_card(settings, pool, t, pic, role=role)
            except ai.AIError as e:
                out.append(f"✗ {t['id']}: {e}")
                print(out[-1], flush=True)
                continue
            save_card(conn, t["id"], c, now)
            conn.execute("UPDATE meme_templates SET examples = ? WHERE id = ?", (t["examples"], t["id"]))
            conn.commit()
            out.append(f"✓ {t['id']} [{c['structure']}, {c['feeling']}, India {c['india']}, known {c['known']}, "
                       f"{c['pages']}{', HARM' if c['harm'] else ''}] {c['meaning'][:90]}")
            print(out[-1], flush=True)
        return "\n".join(out) or "No template waits for a card."
    if what == "spots":                         # spots N: the text boxes of carded stills that have none yet
        most = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 100
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM meme_templates WHERE origin = 'imgflip' AND card_at IS NOT NULL AND spots IS NULL "
            "ORDER BY rank")][:most]
        n = 0
        for t in rows:
            got = fetch_spots(t)
            conn.execute("UPDATE meme_templates SET spots = ? WHERE id = ?", (json.dumps(got), t["id"]))
            conn.commit()
            n += bool(got)
            print(f"{t['id']}: {len(got)} spots", flush=True)
        return f"{n} of {len(rows)} templates have their text spots."
    if what == "embed":                         # meaning fingerprints for every carded row (the shelf's too)
        rows = [dict(r) for r in conn.execute("SELECT * FROM meme_templates WHERE (vector IS NULL OR vector = '') AND "
                                              "(card_at IS NOT NULL OR origin IS NULL OR origin = 'shelf')")]
        return f"{embed_rows(settings, conn, pool, rows)} fingerprints made.\n" + status(conn)
    if what == "export":
        path = Path(home) / "cards" / CARDS
        return f"{export(conn, path)} cards written to {path}."
    if what == "find":                          # find films|gaming <a joke idea>: what the map offers
        side = parts[1] if len(parts) > 1 and parts[1] in ("films", "gaming") else "films"
        text = " ".join(parts[2:] if len(parts) > 1 and parts[1] in ("films", "gaming") else parts[1:])
        vec = ai.embed([text], settings=settings, pool=pool, kind="query")[0]
        return "\n".join(f"{t['fit']:.3f} {t['id']} [{t.get('structure')}, {t.get('feeling')}, India "
                         f"{t.get('india')}] {(t.get('meaning') or '')[:100]}"
                         for t in find(conn, side, vec, n=8, now=now)) or "Nothing on the map yet."
    return status(conn)


def _page_slug(t: dict) -> str:
    """The slug of the template's own page (a GIF's has its number in front)."""
    return t.get("slug") or re.sub(r"\s+", "-", str(t.get("short") or "").strip())
