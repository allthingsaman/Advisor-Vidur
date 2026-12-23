"""The photo under an Instagram post (Vidur 1.2.0, his word, 5 Dec 2026: "you can use anything on internet, image, a
image from TMDB, from Google search. Just don't paste it plainly ... make it 1:1, add our layers to it like text, our
logo"). The photo is never posted as it was found: card.py crops it to a square and draws the account's name, the
headline, the source and Vidur's round mark over it, in one of several looks.

Where it comes from, in the order of instagram.posts.picture_from:
- tmdb: the film's or series' backdrop or poster, or a person's photo, from The Movie Database (needs TMDB_API_KEY);
- steam: the game's hero art and screenshots from the Steam store (no key);
- article: the lead picture (og:image) of the story's own page and of the pages the web search found;
- search: the pictures the web search found with the story (Tavily), leaving out other people's social media posts;
- repo (LinkedIn posts about his own projects): the biggest picture in the project's README on GitHub.
The first picture that downloads and is big enough is used. None found: the post gets the plain text card.
Each picture comes with its credit for the caption ("by"): TMDB, the game's publisher, the news site's own name.

Only plain Python here (the server's Hermes Python has no Pillow): the size is read from the file's header.
"""
from __future__ import annotations

import difflib
import html
import os
import re
import struct
import time
import unicodedata
import urllib.parse
from pathlib import Path

from .. import keys, net

SOURCES = ("tmdb", "steam", "article", "search")      # the Instagram posts' sources (instagram.posts.picture_from)
ALL_SOURCES = SOURCES + ("repo",)
GITHUB_API = "https://api.github.com"
README_PICTURES = 6               # README pictures looked at, at most
TRIES = 3                         # TMDB from the free server drops about 1 call in 4 (seen 5 Dec 2026): tried 3 times
WAIT = 1.5                        # seconds between tries
# Picture servers that belong to a site with another name: credited to the site.
CDN_NAMES = {"media-amazon.com": "IMDb", "ssl-images-amazon.com": "IMDb", "ytimg.com": "YouTube",
             "steamstatic.com": "Steam", "tmdb.org": "TMDB", "artstation.com": "ArtStation",
             "wixmp.com": "DeviantArt", "deviantart.net": "DeviantArt", "deviantart.com": "DeviantArt",
             "redd.it": "Reddit", "redditmedia.com": "Reddit", "pinimg.com": "Pinterest", "thgim.com": "The Hindu",
             "toiimg.com": "The Times of India", "etimg.com": "The Economic Times", "yimg.com": "Yahoo",
             "futurecdn.net": "Future plc"}
ART_SITES = ("ArtStation", "DeviantArt", "Reddit", "Pinterest")   # fan art: credited as "Fan art: <site>" (1.10.0)
# Where art of a story lives, not pictures of a film: for a film or series (movie, tv) a picture from these is never
# used (12 Dec 2026, his word on #77: "you uses animation version of Krishna photo. This is not from Ramayan movie. You
# should use a Ramayan movie picture there"; it came from behance.net).
ART_HOSTS = re.compile(r"(^|\.)(artstation\.com|deviantart\.(com|net)|wixmp\.com|behance\.net|pinimg\.com|"
                       r"pinterest\.[a-z.]+|pixiv\.net|pximg\.net|newgrounds\.com|tumblr\.com|cara\.app)$", re.I)
TMDB = "https://api.themoviedb.org/3"
TMDB_IMG = "https://image.tmdb.org/t/p/"
TMDB_KEY = "TMDB_API_KEY"
STEAM_CDN = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/"
MIN_W, MIN_H = 640, 360           # smaller looks blurred once it fills a 1080 square
MAX_BYTES = 15 * 1024 * 1024
MAX_TRIES = 6                     # pictures downloaded for one post at most
PAGES = 2                         # news pages read for their lead picture at most
BROWSER = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140 Safari/537.36",
           "Accept-Language": "en-IN,en;q=0.9"}
# Other people's posts (their own text and watermarks on them), Google's redirect links and the search service's own
# logo (found on the first real run, 5 Dec 2026): never a source.
SOCIAL = re.compile(r"(^|\.)(instagram\.com|facebook\.com|fbsbx\.com|fbcdn\.net|twimg\.com|x\.com|twitter\.com|"
                    r"pinimg\.com|pinterest\.\w+|tiktok\.com|threads\.net|redd\.it|reddit\.com|news\.google\.com|"
                    r"googleusercontent\.com|gstatic\.com|tavily\.com|nebius\.com)$", re.I)
# A site's logo, icon or stand-in picture (a page with no picture of its own often gives its logo): never a source.
LOGO = re.compile(r"(?:^|[/_.\-])(logos?|favicons?|placeholders?|sprites?|avatars?|icons?|default|blank)(?:[/_.\-]|$)", re.I)
# Numbers in a title, as words and Roman numerals too: "GTA VI" is not "GTA V", "Part Two" is not "Part Three".
NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
                "nine": "9", "ten": "10", "i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7",
                "viii": "8", "ix": "9", "x": "10"}
META = re.compile(r"<meta\b[^>]*>", re.I)
KINDS = ("movie", "tv", "game", "person", "other")


def tmdb_key(settings, environ: dict | None = None) -> str:
    """The TMDB key (the v3 key or the v4 read token) from the key file or the environment, or ''."""
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    k = env.get(TMDB_KEY, "").strip()
    if k:
        keys.hide(k)
    return k


def size_of(data: bytes) -> tuple[int, int] | None:
    """(width, height) of a JPEG, PNG or WebP from its header, or None for anything else."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8 ":
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if chunk == b"VP8X":
            return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        return None
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
                i += 1 if marker == 0xFF else 2
                continue
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return None


def _ext(data: bytes) -> str:
    return ".png" if data[:4] == b"\x89PNG" else ".webp" if data[:4] == b"RIFF" else ".jpg"


def _words(x: str) -> list[str]:
    x = unicodedata.normalize("NFKD", x or "").encode("ascii", "ignore").decode().lower().replace("&", " and ")
    return [NUMBER_WORDS.get(w, w) for w in re.findall(r"[a-z0-9]+", x)]


def _numbers(words: list[str]) -> set[str]:
    return {w for w in words if w.isdigit()}


def _similar(a: str, b: str) -> bool:
    """Is this result the thing the story is about? Whole words compared, and the numbers in both must be the same: a
    wrong picture is worse than none (the first real run took "Grand Theft Auto VI" for "Vice City")."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb or _numbers(wa) != _numbers(wb):
        return False
    if wa == wb:
        return True
    short, long_ = sorted((wa, wb), key=len)
    if len(short) >= 2 and any(long_[i:i + len(short)] == short for i in range(len(long_) - len(short) + 1)):
        return True
    return difflib.SequenceMatcher(None, " ".join(wa), " ".join(wb)).ratio() >= 0.9


def _best(items: list, name_of, subject: str) -> list:
    """The items that are the subject: the exact names first, then the close ones."""
    exact = [x for x in items if _words(name_of(x)) == _words(subject)]
    return exact + [x for x in items if x not in exact and _similar(name_of(x), subject)]


def _usable(url: str) -> bool:
    """Not another person's post, not the search service's logo, not a site's logo or icon."""
    return url.startswith("http") and not SOCIAL.search(_site(url)) and not LOGO.search(urllib.parse.urlsplit(url).path)


def _site(url: str) -> str:
    host = urllib.parse.urlsplit(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def _pretty(url: str) -> str:
    """The site's name for a credit: i.pcmag.com -> pcmag.com."""
    host = _site(url)
    for cdn, name in CDN_NAMES.items():
        if host == cdn or host.endswith("." + cdn):
            return name
    short = re.sub(r"^(i|img|images?|cdn\d*|static\d*|media|assets|pics?|s\d*|fdn|cms)\.", "", host)
    parts = short.split(".")
    if len(parts) > 2:                                  # mos.cms.example.net -> example.net (example.co.in kept)
        short = ".".join(parts[-3:] if len(parts[-2]) <= 3 and len(parts[-1]) == 2 else parts[-2:])
    return short if short.count(".") >= 1 else host


def _get(url: str, headers: dict, timeout: int, tries: int = 1, sleep=None):
    """net.get, tried again after a short wait when the connection drops."""
    for n in range(tries):
        try:
            return net.get(url, headers, timeout=timeout)
        except net.NetError:
            if n == tries - 1:
                raise
            (sleep or time.sleep)(WAIT)


def from_tmdb(key: str, subject: str, kind: str, avoid=(), more: bool = False) -> list[tuple[str, str]]:
    """The backdrop and poster of the film or series (or a person's photo) the story is about, as (url, credit, by).
    When its main backdrop was used lately (`avoid`), its other backdrops come first (1.9.1, his word, 7 Dec 2026:
    "you are using same image for all doomsday related post"). With `more` (1.9.2, a post's pictures to choose from)
    its other stills and posters come after its main ones."""
    path = {"movie": "search/movie", "tv": "search/tv", "person": "search/person"}.get(kind, "search/multi")
    ask = {"query": subject, "include_adult": "false", "language": "en-US"}
    headers = {"Accept": "application/json"}
    if key.startswith("eyJ"):                           # the v4 read token
        headers["Authorization"] = f"Bearer {key}"
    else:
        ask["api_key"] = key
    r = _get(f"{TMDB}/{path}?{urllib.parse.urlencode(ask)}", headers, 15, TRIES)
    if r.status != 200:
        return []
    for x in _recent_first((r.json().get("results") or [])[:8], subject):
        name = x.get("title") or x.get("name") or ""
        media = x.get("media_type") or ("person" if kind == "person" else "movie")
        out = []
        if media == "person" and x.get("profile_path"):
            out.append((TMDB_IMG + "h632" + x["profile_path"], f"TMDB · {name}", "TMDB"))
        if x.get("backdrop_path"):
            out.append((TMDB_IMG + "original" + x["backdrop_path"], f"TMDB · {name}", "TMDB"))   # 1920 or more: the full-photo look fits
        if x.get("poster_path"):
            out.append((TMDB_IMG + "w780" + x["poster_path"], f"TMDB · {name} (poster)", "TMDB"))
        used = bool(avoid) and any(u in avoid for u, _, _ in out)
        if out and (used or more) and media in ("movie", "tv") and x.get("id"):
            extra = _more_backdrops(key, headers, media, x["id"], name, avoid, posters=more)
            have = {u for u, _, _ in out}
            out = [*extra, *out] if used else [*out, *[e for e in extra if e[0] not in have]]
        if out:
            return out
    return []


def art_host(url: str) -> bool:
    """True when the picture is on a site of drawings and fan art (ART_HOSTS)."""
    import urllib.parse
    return bool(ART_HOSTS.search(urllib.parse.urlsplit(str(url or "")).hostname or ""))


def film_year(settings, subject: str, kind: str, environ: dict | None = None) -> str:
    """The year of the film or series the story is about, as TMDB knows it ("2026" for "Ramayana": Ramayana: Rise
    of a Legend, not the 1997 cartoon), or '' when there is no TMDB key or match. For the picture searches."""
    if kind not in ("movie", "tv") or not str(subject or "").strip():
        return ""
    key = tmdb_key(settings, environ)
    if not key:
        return ""
    ask = {"query": subject, "include_adult": "false", "language": "en-US"}
    headers = {"Accept": "application/json"}
    if key.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {key}"
    else:
        ask["api_key"] = key
    try:
        r = _get(f"{TMDB}/search/{kind}?{urllib.parse.urlencode(ask)}", headers, 15, TRIES)
        found = _recent_first((r.json().get("results") or [])[:8], subject) if r.status == 200 else []
    except (net.NetError, ValueError, AttributeError):
        return ""
    when = str((found[0].get("release_date") or found[0].get("first_air_date") or "") if found else "")[:4]
    return when if when.isdigit() else ""


def _recent_first(items: list, subject: str, this_year: int | None = None) -> list:
    """TMDB's results that are the subject (_best), with a title of this year or last first (1.10.0: a search for
    "Ramayana" matched the 1987 TV serial before the 2026 film, 7 Dec 2026; news is about the new one). A recent title
    whose name starts with the subject's words and goes on after a colon ("Ramayana: Part One") counts too."""
    import datetime as dt
    this_year = this_year or dt.date.today().year

    def name(x):
        return x.get("title") or x.get("name") or ""

    def recent(x):
        y = str(x.get("release_date") or x.get("first_air_date") or "")[:4]
        return y.isdigit() and int(y) >= this_year - 1
    picks = _best(items, name, subject)
    head = _words(subject)
    picks += [x for x in items if x not in picks and recent(x) and head and ":" in name(x)
              and _words(name(x).split(":")[0]) == head]
    return sorted(picks, key=lambda x: not recent(x))


def _more_backdrops(key: str, headers: dict, media: str, tmdb_id, name: str, avoid,
                    posters: bool = False) -> list[tuple[str, str, str]]:
    """The film's or series' other backdrops on TMDB (the ones with no words on them first), not used lately; with
    `posters`, two of its other posters after them."""
    ask = {"include_image_language": "null,en"}
    if not key.startswith("eyJ"):
        ask["api_key"] = key
    try:
        r = _get(f"{TMDB}/{media}/{tmdb_id}/images?{urllib.parse.urlencode(ask)}", headers, 15, TRIES)
    except net.NetError:
        return []
    if r.status != 200:
        return []
    shots = sorted((b for b in (r.json().get("backdrops") or []) if b.get("file_path")),
                   key=lambda b: (b.get("iso_639_1") is not None, -(b.get("vote_average") or 0)))
    urls = [TMDB_IMG + "original" + b["file_path"] for b in shots]
    out = [(u, f"TMDB · {name}", "TMDB") for u in urls if u not in avoid][:6]
    if posters:
        tall = sorted((b for b in (r.json().get("posters") or []) if b.get("file_path")),
                      key=lambda b: (b.get("iso_639_1") not in ("en", None), -(b.get("vote_average") or 0)))
        out += [(u, f"TMDB · {name} (poster)", "TMDB") for u in (TMDB_IMG + "w780" + b["file_path"] for b in tall)
                if u not in avoid][1:3]          # the first is usually the main poster, already in the list
    return out


def from_steam(subject: str) -> list[tuple[str, str]]:
    """The game's wide hero art and its first screenshots from the Steam store, as (url, credit, by): by is the game's
    publisher (its official art)."""
    r = net.get("https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode(
        {"term": subject, "l": "english", "cc": "IN"}), BROWSER, timeout=15)
    if r.status != 200:
        return []
    for it in _best((r.json().get("items") or [])[:5], lambda it: str(it.get("name") or ""), subject):
        app, name = it.get("id"), it.get("name")
        d = net.get(f"https://store.steampowered.com/api/appdetails?appids={app}&l=english", BROWSER, timeout=15)
        data = ((d.json().get(str(app)) or {}).get("data") or {}) if d.status == 200 else {}
        by = next((str(x) for x in data.get("publishers") or [] if str(x).strip()), "") or "Steam"
        out = [(f"{STEAM_CDN}{app}/library_hero.jpg", f"Steam · {name}", by)]
        out += [(s["path_full"], f"Steam · {name}", by) for s in (data.get("screenshots") or [])[:5] if s.get("path_full")]
        return out
    return []


def _metas(page: str) -> dict:
    found = {}
    for tag in META.findall(page[:400_000]):
        what = re.search(r"""(?:property|name)\s*=\s*["']([^"']+)["']""", tag, re.I)
        value = re.search(r"""content\s*=\s*["']([^"']+)["']""", tag, re.I)
        if what and value:
            found.setdefault(what.group(1).lower(), html.unescape(value.group(1)).strip())
    return found


def lead_picture(page: str, base: str) -> str:
    """The page's own picture (og:image, else twitter:image), as a full address, or ''."""
    found = _metas(page)
    for name in ("og:image:secure_url", "og:image", "og:image:url", "twitter:image", "twitter:image:src"):
        if found.get(name):
            return urllib.parse.urljoin(base, found[name])
    return ""


def from_pages(urls: list[str]) -> list[tuple[str, str]]:
    out = []
    for url in [u for u in urls if u and not SOCIAL.search(_site(u))][:PAGES]:
        try:
            r = net.get(url, BROWSER, timeout=15)
        except net.NetError:
            continue
        if r.status == 200:
            page = r.body.decode("utf-8", "replace")
            img = lead_picture(page, url)
            if img and _usable(img):
                name = " ".join(str(_metas(page).get("og:site_name") or "").split())[:40]
                out.append((img, _site(url), name or _pretty(url)))
    return out


def from_search(images: list) -> list[tuple[str, str]]:
    out = []
    for x in images or []:
        url = x if isinstance(x, str) else str(x.get("url") or "") if isinstance(x, dict) else ""
        if url and _usable(url):
            out.append((url, _site(url), _pretty(url)))
    return out


def _alnum(x: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (x or "").lower())


def repo_of(user: str, project: str) -> str:
    """His public GitHub repo for a project of the work log (the same name, else the one that has it: Vidur ->
    Advisor-Vidur), or ''."""
    r = net.get(f"{GITHUB_API}/users/{urllib.parse.quote(user)}/repos?per_page=100&sort=updated",
                {**BROWSER, "Accept": "application/vnd.github+json"}, timeout=15)
    if r.status != 200:
        return ""
    names = [str(x.get("name")) for x in r.json() if isinstance(x, dict) and x.get("name") and not x.get("fork")]
    key = _alnum(project)
    exact = [n for n in names if _alnum(n) == key]
    near = [n for n in names if len(key) >= 4 and key in _alnum(n)]
    return (exact or near or [""])[0]


_FETCHED: dict[str, tuple] = {}       # README pictures already downloaded to compare their sizes


def from_repo(user: str, project: str) -> list[tuple[str, str, str]]:
    """The pictures of the project's README on GitHub, the biggest first (a screenshot rather than an icon), as
    (url, credit, by)."""
    repo = repo_of(user, project) if user and project else ""
    if not repo:
        return []
    r = net.get(f"{GITHUB_API}/repos/{urllib.parse.quote(user)}/{urllib.parse.quote(repo)}/readme",
                {**BROWSER, "Accept": "application/vnd.github.raw"}, timeout=15)
    if r.status != 200:
        return []
    text = r.body.decode("utf-8", "replace")
    refs = [m.group(1) or m.group(2) for m in re.finditer(
        r"""!\[[^\]]*\]\(\s*<?([^)\s>]+)|<img\b[^>]*?\bsrc\s*=\s*["']([^"']+)""", text, re.I)]
    raw = f"https://raw.githubusercontent.com/{user}/{repo}/HEAD/"
    urls = list(dict.fromkeys(u if u.startswith("http") else raw + u.lstrip("./") for u in refs if u))
    sized = []
    for url in [u for u in urls if _usable(u)][:README_PICTURES]:
        got = download(url)
        if got:
            _FETCHED[url] = got
            sized.append((got[1][0] * got[1][1], url))
    return [(url, f"GitHub · {repo}", f"{repo} on GitHub") for _, url in sorted(sized, key=lambda x: -x[0])]


def download(url: str, tries: int = 1) -> tuple[bytes, tuple[int, int]] | None:
    """The picture's bytes and size, when it is a JPEG, PNG or WebP big enough for a post."""
    if url in _FETCHED:
        return _FETCHED.pop(url)
    try:
        r = _get(url, {**BROWSER, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"}, 20, tries)
    except net.NetError:
        return None
    if r.status != 200 or not r.body or len(r.body) > MAX_BYTES:
        return None
    size = size_of(r.body)
    if not size or max(size) < MIN_W or min(size) < MIN_H:
        return None
    return r.body, size


def find(settings, home, answer: dict, story: dict, results: list[dict], images: list, stem: str,
         environ: dict | None = None, order: tuple | list | None = None, avoid=()) -> dict | None:
    """Find and download the post's photo. Returns {"path", "credit", "by", "url", "size", "source"}, or None (the post
    then gets the text card). A wide picture wins (1.8.4): a tall one waits while the other pictures are tried, and
    with two different tall ones the second comes as "second" (they go side by side). `answer` is the AI's: its
    "subject" and "subject_kind" name what the story is about, and "project" a project of his for the repo source. `order`: the sources to try (default instagram.posts.picture_from). `avoid`: pictures
    used lately (their addresses), never picked again (1.9.1)."""
    avoid = set(avoid or ())
    subject = " ".join(str(answer.get("subject") or "").split())[:80]
    kind = str(answer.get("subject_kind") or "other").lower()
    kind = kind if kind in KINDS else "other"
    order = [x for x in (order or settings.get("instagram.posts.picture_from") or SOURCES) if x in ALL_SOURCES]
    seen: set[str] = set()
    tries = 0
    tall: dict | None = None     # 1.8.4: a tall picture waits for a wide one; two tall ones go side by side
    for source in order:
        try:
            if source == "tmdb":
                key = tmdb_key(settings, environ) if subject and kind in ("movie", "tv", "person") else ""
                found = from_tmdb(key, subject, kind, avoid) if key else []
            elif source == "steam":
                found = from_steam(subject) if subject and kind == "game" else []
            elif source == "repo":
                found = from_repo(str(settings.get("business.github_user") or ""), str(answer.get("project") or ""))
            elif source == "article":
                found = from_pages([story.get("url") or ""] + [r.get("url") or "" for r in results or []])
            else:
                found = from_search(images)
        except (net.NetError, ValueError, KeyError, TypeError, AttributeError):
            continue
        for url, credit, by in found:
            if url in seen or url in avoid or tries >= MAX_TRIES:
                continue
            seen.add(url)
            tries += 1
            got = download(url, TRIES if source == "tmdb" else 1)
            if not got:
                continue
            data, size = got
            if not is_tall(size) or tall is None:
                path = Path(home) / "out" / "instagram" / "photos" / (stem + _ext(data))
                path.parent.mkdir(parents=True, exist_ok=True)
                if tall is not None:                    # a wide one after a tall one: the wide one wins
                    Path(tall["path"]).unlink(missing_ok=True)
                    if tall.get("second"):
                        Path(tall["second"]).unlink(missing_ok=True)
                path.write_bytes(data)
                found_one = {"path": str(path), "credit": credit, "by": by, "url": url, "size": list(size),
                             "source": source, "second": None, "second_by": ""}
                if not is_tall(size):
                    _FETCHED.clear()
                    return found_one
                tall = found_one
            elif not tall.get("second") and list(size) != tall["size"]:     # not one poster twice
                path = Path(home) / "out" / "instagram" / "photos" / (stem + "-2" + _ext(data))
                path.write_bytes(data)
                tall.update(second=str(path), second_by=by, second_url=url, second_size=list(size))
    _FETCHED.clear()
    return tall


POOL = 8                          # pictures gathered for one Instagram post, for the AI to choose from (1.9.2)
POOL_TRIES = 16                   # downloads tried for them, at most (1.10.0: some are dropped as used before)
PER_SOURCE = 4                    # from one source, at most, so the choice has variety


def gather(settings, home, answer: dict, story: dict, results: list[dict], images: list, stem: str,
           environ: dict | None = None, order: tuple | list | None = None, avoid=(), extra=(),
           most: int = POOL) -> list[dict]:
    """Several pictures for one Instagram post, downloaded, for the AI to choose from (1.9.2, his word, 7 Dec 2026:
    "you clearly find a lot of picture related to Doomsday … if you could see the TMDB API or just do a Google search,
    you could find a lot of images, fan art … I don't want you to restrict only for TMDB"): the subject's own (TMDB's
    backdrops, other stills and posters; Steam's art and screenshots), the story's page, `extra` (the pictures of web
    searches for the subject itself: stills, official images, fan art) and the story search's pictures. Each like
    find()'s answer, in that order, at most PER_SOURCE from one source; never one used lately (`avoid`)."""
    avoid = set(avoid or ())
    subject = " ".join(str(answer.get("subject") or "").split())[:80]
    kind = str(answer.get("subject_kind") or "other").lower()
    kind = kind if kind in KINDS else "other"
    order = [x for x in (order or settings.get("instagram.posts.picture_from") or SOURCES) if x in ALL_SOURCES]
    sources = [x for x in order if x != "search"] + (["extra"] if extra else []) + (["search"] if "search" in order else [])
    out: list[dict] = []
    seen: set[str] = set()
    tries = 0
    for source in sources:
        try:
            if source == "tmdb":
                key = tmdb_key(settings, environ) if subject and kind in ("movie", "tv", "person") else ""
                found = from_tmdb(key, subject, kind, avoid, more=True) if key else []
            elif source == "steam":
                found = from_steam(subject) if subject and kind == "game" else []
            elif source == "repo":
                found = from_repo(str(settings.get("business.github_user") or ""), str(answer.get("project") or ""))
            elif source == "article":
                found = from_pages([story.get("url") or ""] + [r.get("url") or "" for r in results or []])
            elif source == "extra":
                found = from_search(extra)
            else:
                found = from_search(images)
        except (net.NetError, ValueError, KeyError, TypeError, AttributeError):
            continue
        taken = 0
        for url, credit, by in found:
            if len(out) >= most or tries >= POOL_TRIES or taken >= PER_SOURCE:
                break
            if url in seen or url in avoid or (kind in ("movie", "tv") and art_host(url)):
                continue
            seen.add(url)
            tries += 1
            got = download(url, TRIES if source == "tmdb" else 1)
            if not got:
                continue
            data, size = got
            path = Path(home) / "out" / "instagram" / "photos" / f"{stem}-{len(out) + 1}{_ext(data)}"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            out.append({"path": str(path), "credit": credit, "by": by, "url": url, "size": list(size),
                        "source": source, "second": None, "second_by": ""})
            taken += 1
    _FETCHED.clear()
    return out


SEE_PROMPT = ("Find every face in this picture (people, and drawn or animated characters) and its main subject. "
              "Answer only with JSON: {\"faces\": [{\"left\": 0, \"top\": 0, \"right\": 0, \"bottom\": 0}, ...], "
              "\"subject\": {\"left\": 0, \"top\": 0, \"right\": 0, \"bottom\": 0}}: each box in whole numbers from 0 to "
              "1000, left and right along the picture's width, top and bottom down its height (0, 0 is the top-left "
              "corner); \"faces\": [] when there is none.")


def _one_face(a, b) -> bool:
    """Two boxes of the same face: their overlap is most of the smaller one."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])) or 1e-9
    return w > 0 and h > 0 and w * h / small > 0.4


def subjects(settings, pool, home, path: str) -> dict | None:
    """Where the faces and the main subject are in the picture: {"faces": [boxes], "subject": box or None}, each box
    [x0, y0, x1, y1] as fractions of the picture. Since 1.10.0 the faces of people come from OpenCV's face finder
    (YuNet, exact boxes; his word, 7 Dec 2026: "the head of the Doctor Doom is being cut out"), when Vidur's Python
    has it and its model file is in models/; the AI that sees pictures adds the faces it misses (a mask, a drawn or
    animated character) and the main subject. None when neither could look: the post then keeps its words off the
    picture."""
    from . import card, vision
    exact = None
    if home:
        try:
            exact = card.helper(settings, {"vision": "faces", "path": str(path),
                                           "model": str(Path(home) / "models" / vision.YUNET)}, timeout=60)
        except Exception:
            exact = None
    exact = [b for b in exact if isinstance(b, list) and len(b) == 4] if isinstance(exact, list) else None
    seen = _subjects_ai(settings, pool, home, path)
    if exact is None:
        return seen
    more = [b for b in (seen or {}).get("faces") or [] if not any(_one_face(b, e) for e in exact)]
    return {"faces": (exact + more)[:12], "subject": (seen or {}).get("subject")}


def _subjects_ai(settings, pool, home, path: str) -> dict | None:
    """The faces and the main subject, as the AI that sees pictures finds them on a small copy (1.9.0). The sides are
    asked for by name (1.24.0): Google's models are used to boxes with the top first, and mixed the numbers up. The
    second looker is asked first: on 32 real pictures (23 Dec 2026) it had 20 of the 20 faces OpenCV found, the first
    one 7 of 25, whole bodies boxed as faces. So when only the first answers, its faces are left out."""
    import json
    from .. import ai
    from . import card
    small = card.small_copy(settings, path, str(Path(home) / "out" / "instagram" / "photos" / (Path(path).stem + "-see.jpg")))
    if not small:
        return None
    try:
        data = Path(small).read_bytes()
    finally:
        Path(small).unlink(missing_ok=True)
    try:
        reply = ai.see(SEE_PROMPT, data, settings=settings, pool=pool, role="looker_second")
        got = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.text.strip()))
    except (ai.AIError, ValueError):
        return None
    if not isinstance(got, dict):
        return None

    def box(b):
        try:
            x0, y0, x1, y1 = (float(v) for v in ([b[k] for k in ("left", "top", "right", "bottom")]
                                                 if isinstance(b, dict) else b))
        except (TypeError, ValueError, KeyError):
            return None
        scale = 1000.0 if max(x0, y0, x1, y1) > 1.5 else 1.0
        x0, y0, x1, y1 = (min(1.0, max(0.0, v / scale)) for v in (x0, y0, x1, y1))
        return [x0, y0, x1, y1] if x1 > x0 and y1 > y0 else None
    faces = [b for b in (box(x) for x in (got.get("faces") or [])) if b][:12]
    if reply.model == settings.get("ai.looker.model") != settings.get("ai.looker_second.model"):
        faces = []
    return {"faces": faces, "subject": box(got.get("subject")) if got.get("subject") else None}


def is_tall(size) -> bool:
    """A picture taller than wide (a poster): it leaves the sides of a square empty when shown whole."""
    w, h = size
    return h > w * 1.1
