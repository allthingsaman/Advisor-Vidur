"""Instagram: his accounts' followers, reach and views, and each recent post's numbers, through Meta's
"Instagram API with Unified Login" (graph.facebook.com). Vidur reads through it. What he writes: the auto-DM on a
reel the owner starts (its DMs, public replies and hidden comments; vidur/autodm.py, his yes of 4 and 5 Dec 2026), and
his own picture posts, each previewed on Telegram an hour before (vidur/publish/igpost.py, his yes of 5 Dec 2026).

What he does once (docs/setup.md): make each account a Professional account (Creator), make a Meta app with the use
case "Manage messaging & content on Instagram" owned by a business portfolio, and in its "API setup with Unified
login" make a login configuration (system-user token that never expires), save a Redirect URL (an HTTPS page of
his own; a page that says "not found" is fine) and copy its Login URL into vidur.yaml (instagram.login_url). Add
each account as an Instagram tester and accept the invite. Put the Meta app's own ID and secret (App settings → Basic) in the key file (INSTAGRAM_APP_ID,
INSTAGRAM_APP_SECRET). Then sign in once per account: `scripts/connect-instagram.sh gaming` runs the sign-in on the
server, so the pass never leaves it.

The sign-in: Vidur prints the Login URL; he opens it, logs in with Instagram (or Facebook), picks the account and
allows; the browser then goes to his Redirect URL (it may say "not found", that is expected); he copies that whole
address back into the terminal. Meta's newer apps can't use the older "Instagram Login" (graph.instagram.com), so
Vidur no longer uses it. The pass is a system-user token that never expires, so there is nothing to renew.

Read once a day by the hourly collect: the profile (followers), the account's views, reach, accounts engaged and
interactions for each day not read yet (up to 28 days back), and the numbers of each post of the last 30 days.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os
import re
import secrets
import time
import urllib.parse
from pathlib import Path

from . import connections, db, keys, net
from .words import cut, plain

GRAPH = "https://graph.facebook.com"
# The permissions Vidur uses. Under Unified Login the login configuration decides them, not Vidur; these names are
# only for the texts that say what to add. The auto-DM needs the comments and messages ones, the numbers need insights.
NEEDED = ("instagram_basic", "instagram_manage_comments", "instagram_manage_messages", "instagram_manage_insights")
WHERE_LOGIN_URL = ("Meta's dashboard → your app → Use cases → Manage messaging & content on Instagram → Customize → "
                   "API setup with Unified login → step 1, Login URL")
APP_ID, APP_SECRET = "INSTAGRAM_APP_ID", "INSTAGRAM_APP_SECRET"
DEFAULT_VERSION = "v25.0"
DAY = 86400
EVERY_HOURS = 20               # an account is read at most this often
BACK_DAYS = 28                 # the first read goes this far back
MEDIA_DAYS = 30                # posts this young get their numbers read
ACCOUNT_METRICS = ("views", "reach", "accounts_engaged", "total_interactions")
MEDIA_METRICS = ("views", "reach", "likes", "comments", "shares", "saved", "total_interactions")
INSIGHTS_FIX = ("Instagram refused the numbers (insights). Add instagram_manage_insights to the login configuration "
                "(Meta's dashboard → Facebook Login for Business → Configurations), then sign in again with "
                "scripts/connect-instagram.sh {slug}")


class InstagramError(Exception):
    """A step that could not be done. The text is safe to show."""


class NoInsights(InstagramError):
    """Instagram refused the numbers for lack of the insights permission."""


def _key(slug: str) -> str:
    return f"instagram:{slug}"


def version(settings) -> str:
    """The API version: the one set in the settings, else the one in his Login URL, else the default."""
    set_ = str(settings.get("instagram.api_version") or "").strip()
    if set_:
        return set_
    m = re.search(r"/(v\d+\.\d+)/", urllib.parse.urlsplit(str(settings.get("instagram.login_url") or "")).path + "/")
    return m.group(1) if m else DEFAULT_VERSION


def app(settings, environ: dict | None = None) -> tuple[str, str]:
    """The Meta app's ID and secret (App settings → Basic), from the key file or the environment."""
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    cid, secret = env.get(APP_ID, "").strip(), env.get(APP_SECRET, "").strip()
    if not cid or not secret:
        raise InstagramError(f"The key file needs two lines first: {APP_ID} and {APP_SECRET}, the Meta app's own ID "
                             "and secret (Meta's dashboard → your app → App settings → Basic; docs/setup.md, the "
                             "Instagram section).")
    keys.hide(secret)
    return cid, secret


def accounts(conn) -> dict:
    """slug -> {"user_id", "username", "since", "read_at", "login"} for each connected account."""
    return db.get_meta(conn, "instagram_accounts", {}) or {}


def _save_account(conn, slug: str, info: dict | None) -> None:
    got = accounts(conn)
    if info is None:
        got.pop(slug, None)
    else:
        got[slug] = info
    db.set_meta(conn, "instagram_accounts", got)
    conn.commit()


# --- counting every call to Meta (Vidur 1.7.0) -----------------------------------------------------------------
# Meta's general budget is about 200 calls an hour per account, and reads count too (the "(#4) Application request
# limit reached" of 5 Dec 2026 came after about 20 DMs plus the reads around them). Every call to graph.facebook.com
# is counted per hour in the usage table (service "instagram", key_name "15h"); the auto-DM stops writing for the
# hour at GRAPH_HOUR_SAFE, and the health card reports a busy hour and Meta's refusals.

GRAPH_HOUR_SAFE = 180


def _hour_key(settings, now: float) -> tuple[str, str]:
    local = dt.datetime.fromtimestamp(now, settings.tz)
    return local.date().isoformat(), f"{local.hour:02d}h"


def count_call(conn, settings, status: int, now: float | None = None) -> None:
    day, hour = _hour_key(settings, now or time.time())
    conn.execute("INSERT OR IGNORE INTO usage (day, service, key_name) VALUES (?, 'instagram', ?)", (day, hour))
    conn.execute("UPDATE usage SET calls = calls + 1, errors = errors + ?, last_error = CASE WHEN ? THEN ? ELSE "
                 "last_error END WHERE day = ? AND service = 'instagram' AND key_name = ?",
                 (int(status != 200), status != 200, f"HTTP {status}", day, hour))


def calls_this_hour(conn, settings, now: float | None = None) -> int:
    day, hour = _hour_key(settings, now or time.time())
    row = conn.execute("SELECT calls FROM usage WHERE day = ? AND service = 'instagram' AND key_name = ?",
                       (day, hour)).fetchone()
    return row[0] if row else 0


USAGE = "meta_usage"     # Meta's own meter from its answers: {"at", "app", "accounts", "days": {day: highest %}}
USAGE_DAYS = 8


def _usage_pct(d) -> int:
    """The highest of call_count, total_time and total_cputime (each a % of the limit) in one usage entry."""
    if not isinstance(d, dict):
        return 0
    return max((int(d.get(k) or 0) for k in ("call_count", "total_time", "total_cputime")
                if isinstance(d.get(k), (int, float))), default=0)


def note_usage(conn, settings, headers: dict | None, now: float | None = None) -> None:
    """Keep Meta's usage headers (1.20.0, his yes of 16 Dec 2026 to "measure first"): X-App-Usage is the app's share
    of its hourly limit (the one that stopped us with code 4), X-Business-Use-Case-Usage each account's share of its
    own Instagram limit. The latest of each, and each day's highest, are kept for USAGE_DAYS days."""
    headers = {str(k).lower(): v for k, v in (headers or {}).items()}
    app_raw, buc_raw = headers.get("x-app-usage"), headers.get("x-business-use-case-usage")
    if not app_raw and not buc_raw:
        return
    try:
        app = json.loads(app_raw) if app_raw else None
        buc = json.loads(buc_raw) if buc_raw else None
    except ValueError:
        return
    now = int(now or time.time())
    got = db.get_meta(conn, USAGE) or {}
    got = got if isinstance(got, dict) else {}
    got["at"] = now
    day = dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()
    days = got.get("days") or {}
    today = days.get(day) or {"app": 0, "account": 0}
    if isinstance(app, dict):
        got["app"] = {k: app.get(k) for k in ("call_count", "total_time", "total_cputime")}
        today["app"] = max(today["app"], _usage_pct(app))
    if isinstance(buc, dict):
        accounts = got.get("accounts") or {}
        for bid, entries in buc.items():
            for e in entries if isinstance(entries, list) else []:
                if isinstance(e, dict):
                    accounts[str(bid)] = {k: e.get(k) for k in ("type", "call_count", "total_time", "total_cputime",
                                                                "estimated_time_to_regain_access")}
                    today["account"] = max(today["account"], _usage_pct(e))
        got["accounts"] = accounts
    days[day] = today
    got["days"] = {k: days[k] for k in sorted(days)[-USAGE_DAYS:]}
    db.set_meta(conn, USAGE, got)


def usage_line(settings, conn, now: float | None = None) -> str:
    """Meta's own meter in one line, or "" before the first answer that carried it."""
    got = db.get_meta(conn, USAGE) or {}
    if not isinstance(got, dict) or not got.get("at"):
        return ""
    now = int(now or time.time())
    at = dt.datetime.fromtimestamp(int(got["at"]), settings.tz).strftime("%H:%M")
    parts = []
    if got.get("app"):
        parts.append(f"the app {_usage_pct(got['app'])}% of its hourly limit")
    if got.get("accounts"):
        parts.append(f"the busiest account {max(_usage_pct(a) for a in got['accounts'].values())}% of its own")
    day = dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()
    top = (got.get("days") or {}).get(day) or {}
    line = f"Meta's own meter at {at}: " + (", ".join(parts) or "no figures")
    if top:
        line += f"; highest today: app {top.get('app', 0)}%, account {top.get('account', 0)}%"
    return line + "."


def metered(fn):
    """Counts every call to Meta made while fn(settings, conn, ...) runs, and keeps Meta's own usage figures."""
    @functools.wraps(fn)
    def wrapper(settings, conn, *args, **kwargs):
        def meter(method, url, status, headers=None):
            if url.startswith(GRAPH):
                count_call(conn, settings, status)
                note_usage(conn, settings, headers)
        old = net.set_meter(meter)
        try:
            return fn(settings, conn, *args, **kwargs)
        finally:
            net.set_meter(old)
    return wrapper


def _refused_insights(err: dict) -> bool:
    code = err.get("code")
    return code == 10 or (isinstance(code, int) and 200 <= code <= 299)


def _get(path: str, token: str, settings, **params) -> dict:
    q = urllib.parse.urlencode({**params, "access_token": token})
    return _answer(net.get(f"{GRAPH}/{version(settings)}/{path}?{q}"), path)


def _answer(r, path: str) -> dict:
    body = {}
    try:
        body = r.json()
    except net.NetError:
        pass
    if r.status != 200:
        err = (body.get("error") or {}) if isinstance(body, dict) else {}
        text = keys.scrub(f"Instagram said HTTP {r.status}: {err.get('message') or 'no reason given'}")
        if "/insights" in path and _refused_insights(err):
            raise NoInsights(text)
        raise InstagramError(text)
    return body


# --- posting a picture (the posts Vidur makes himself, his yes of 5 Dec 2026; vidur/publish/igpost.py) ---------

CAPTION_MAX = 2200
PUBLISH_FIX = ("Instagram refused the post. The login configuration needs instagram_content_publish: Meta's dashboard "
               "→ your app → Use cases → Customize → API setup with Unified login → edit the configuration → "
               "Permissions, tick it, save; then sign in again: scripts/connect-instagram.sh {slug}")


def _send(path: str, token: str, settings, form: dict) -> dict:
    """One POST to the Graph API with form fields."""
    r = net.request("POST", f"{GRAPH}/{version(settings)}/{path}",
                    {"Authorization": f"Bearer {token}", "Content-Type": "application/x-www-form-urlencoded"},
                    urllib.parse.urlencode(form).encode(), timeout=60)
    return _answer(r, path)


def _publisher(conn, home, slug: str, caption: str) -> tuple[str, str]:
    """The account's user id and pass, for posting. Raises InstagramError."""
    info = accounts(conn).get(slug)
    if not info:
        raise InstagramError(f"The Instagram account '{slug}' is not connected: scripts/connect-instagram.sh {slug}")
    if len(caption) > CAPTION_MAX:
        raise InstagramError(f"The caption is {len(caption):,} characters; Instagram takes {CAPTION_MAX:,} at most.")
    token = connections.store(home).get(_key(slug))
    if not token:
        raise InstagramError(f"No pass is kept for '{slug}': sign in again (scripts/connect-instagram.sh {slug}).")
    keys.hide(token)
    return info["user_id"], token


def _container(settings, token: str, uid: str, slug: str, form: dict) -> str:
    """A media container (a picture, a carousel's slide or the carousel); its id. Raises InstagramError."""
    try:
        made = _send(f"{uid}/media", token, settings, form)
    except InstagramError as e:
        if re.search(r"\(#?(10|200)\)|permission", str(e), re.I):
            raise InstagramError(PUBLISH_FIX.format(slug=slug) + f" ({e})") from None
        raise
    box = made.get("id")
    if not box:
        raise InstagramError("Instagram gave no id for the new post.")
    return str(box)


def _ready(settings, token: str, box: str, what: str, wait, tries: int = 12, every: int = 5,
           thing: str = "picture") -> None:
    """Wait until Instagram has fetched a container's picture (a minute at most) or video (tries x every seconds).
    Raises InstagramError."""
    for _ in range(tries):                                # a picture is usually ready at once; a video takes minutes
        status = _get(str(box), token, settings, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise InstagramError(f"Instagram could not use the {thing} ({status}): {what}")
        wait(every)
    raise InstagramError(f"Instagram was still working on the {thing} after {tries * every // 60 or 1} minute(s); "
                         "it was not posted.")


def publish_photo(settings, conn, home, slug: str, image_url: str, caption: str, wait=time.sleep) -> dict:
    """Post one picture with its caption on the account. The picture must be a public JPEG address (Instagram fetches
    it). Returns {"id", "link"}. Raises InstagramError with a text safe to show."""
    uid, token = _publisher(conn, home, slug, caption)
    box = _container(settings, token, uid, slug, {"image_url": image_url, "caption": caption})
    _ready(settings, token, box, image_url, wait)
    return _go(settings, token, uid, box)


CAROUSEL_MAX = 10                 # slides in one carousel (Meta's docs say 20, its own error message still says 10)


def publish_carousel(settings, conn, home, slug: str, image_urls: list, caption: str, wait=time.sleep) -> dict:
    """Post a carousel (1.11.0, his word, 7 Dec 2026: "Carousels. I have no problem with carousels. Go ahead and build
    that"): one container per slide (is_carousel_item), then the carousel's container with the caption, then publish.
    Instagram counts it as one post. Returns {"id", "link"}. Raises InstagramError."""
    urls = [u for u in image_urls if u][:CAROUSEL_MAX]
    if len(urls) < 2:
        raise InstagramError("A carousel needs 2 pictures at least.")
    uid, token = _publisher(conn, home, slug, caption)
    kids = []
    for u in urls:
        box = _container(settings, token, uid, slug, {"image_url": u, "is_carousel_item": "true"})
        _ready(settings, token, box, u, wait)
        kids.append(box)
    box = _container(settings, token, uid, slug, {"media_type": "CAROUSEL", "children": ",".join(kids),
                                                  "caption": caption})
    _ready(settings, token, box, "the carousel", wait)
    return _go(settings, token, uid, box)


def publish_reel(settings, conn, home, slug: str, video_url: str, caption: str, wait=time.sleep,
                 audio: dict | None = None) -> dict:
    """Post a Reel (1.14.0, only after his ✅ Approve tap: buttons.py): a REELS container from a public MP4 address,
    shown on the grid too, then publish once Instagram has worked through the video (10 minutes at most). Returns
    {"id", "link"}. Raises InstagramError.

    `audio` (music on every Reel, his word, 9 Dec 2026: "by default add a music to the reel which is popular in India
    and trending"): {"audio_id", "audio_volume", "video_volume"} of a track from audio(), put on the Reel by Instagram
    itself (audio_configuration; such a track plays from its start). When Instagram won't take the Reel because of
    the song, SongRefused: it is never posted without the song instead; only his 🔇 No song tap does that."""
    uid, token = _publisher(conn, home, slug, caption)
    song = _song(audio)
    form = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true"}
    if song:
        form["audio_configuration"] = song
    try:
        box = _container(settings, token, uid, slug, form)
    except InstagramError as e:
        if song and not str(e).startswith(PUBLISH_FIX[:30]) and SONG_WORDS.search(str(e)):
            raise SongRefused(_reason(e)) from None
        raise
    try:
        _ready(settings, token, box, video_url, wait, tries=60, every=10, thing="video")
    except InstagramError as e:
        if not song or "(ERROR)" not in str(e):
            raise
        try:                                              # what went wrong, in Instagram's words
            said = str(_get(str(box), token, settings, fields="status").get("status") or "")
        except (InstagramError, net.NetError):
            said = ""
        raise SongRefused(f"it could not make the video with the song ({cut(said, 160) or 'ERROR'})") from None
    return _go(settings, token, uid, box)


# --- Instagram's music (music on every Reel, 9 Dec 2026) -------------------------------------------------------------

class SongRefused(InstagramError):
    """Instagram would not take a Reel with its song (audio_configuration). The text is its reason, safe to show."""


SONG_WORDS = re.compile(r"audio|music|song|sound|track|licen[cs]|copyright|param", re.I)


def _song(audio: dict | None) -> str:
    """The audio_configuration field for a track: '{"audio_id": …, "audio_volume": 1-100, "video_volume": 1-100}'."""
    if not isinstance(audio, dict) or not str(audio.get("audio_id") or "").strip():
        return ""
    got = {"audio_id": str(audio["audio_id"]).strip()}
    for k in ("audio_volume", "video_volume"):
        if audio.get(k) is not None:
            got[k] = max(1, min(100, int(audio[k])))
    return json.dumps(got)


def _reason(e: Exception) -> str:
    """Instagram's own words from an error ("Instagram said HTTP 400: Invalid audio" -> "Invalid audio (HTTP 400)")."""
    m = re.match(r"Instagram said HTTP (\d+): (.*)", str(e), re.S)
    return f"{m.group(2).strip()} (HTTP {m.group(1)})" if m else str(e)


@metered
def audio(settings, conn, home, slug: str, search: str = "") -> list[dict]:
    """Instagram's music for the account (his word, 9 Dec 2026: "by default add a music to the reel which is popular in
    India and trending"). With no search words, about 25 tracks trending in India now; with words, tracks from Meta's
    Sound Collection, each with a download_url that lasts about a day and a half. Meta says these are "authorized for
    third party use". Each track: audio_id, title, display_artist, duration_in_ms, is_ads_eligible,
    on_platform_audio_preview_link (and download_url). A read: nothing changes on the account. Raises
    InstagramError."""
    uid, token = _publisher(conn, home, slug, "")
    params = {"audio_type": "music", "user_id": uid}
    if str(search or "").strip():
        params["search_query"] = " ".join(str(search).split())[:100]
    got = _get("ig_audio", token, settings, **params)
    return [t for t in (got.get("audio") or []) if isinstance(t, dict) and t.get("audio_id")]


def _go(settings, token: str, uid: str, box: str) -> dict:
    media = _send(f"{uid}/media_publish", token, settings, {"creation_id": box}).get("id")
    if not media:
        raise InstagramError("Instagram gave no id for the published post.")
    try:
        link = _get(str(media), token, settings, fields="permalink").get("permalink") or ""
    except (InstagramError, net.NetError):
        link = ""
    return {"id": str(media), "link": link}


# --- signing in ----------------------------------------------------------------------------------------------

def login_url(settings) -> str:
    url = str(settings.get("instagram.login_url") or "").strip()
    if not url:
        raise InstagramError("vidur.yaml needs instagram.login_url first: the Login URL from " + WHERE_LOGIN_URL
                             + ". Copy the whole address into it, in quotes.")
    return url


def redirect_of(url: str) -> str:
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    redirect = (q.get("redirect_uri") or [""])[0]
    if not redirect:
        raise InstagramError("The Login URL in instagram.login_url has no redirect address. In " + WHERE_LOGIN_URL
                             + ": save a Redirect URL (an HTTPS page of yours), then copy the Login URL again.")
    return redirect


def auth_url(url: str, state: str) -> str:
    """His Login URL as Meta gave it, with Vidur's own check value as its `state`."""
    parts = urllib.parse.urlsplit(url)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if k != "state"]
    q.append(("state", state))
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(q)))


def code_from(pasted: str, state: str) -> str:
    """The one-time code in the address the browser ended on. Its "state" must be the one Vidur sent."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(pasted.strip()).query)
    if q.get("error"):
        raise InstagramError(f"Meta said no: {q.get('error_description', q.get('error_message', q['error']))[0]}")
    if q.get("state", [""])[0] != state:
        raise InstagramError("That address isn't from this sign-in (its check value doesn't match). Try again.")
    code = q.get("code", [""])[0].split("#")[0]
    if not code:
        raise InstagramError("No code in that address. Copy the whole address from the browser's bar.")
    return code


def _found_accounts(token: str, settings) -> list[dict]:
    """The Instagram accounts this sign-in gave Vidur: [{"id", "username"}]."""
    try:
        got = _get("me/assigned_instagram_accounts", token, settings, fields="id,username")
        found = [{"id": str(a["id"]), "username": a.get("username")} for a in got.get("data") or [] if a.get("id")]
        if found:
            return found
    except (InstagramError, net.NetError):
        pass
    try:
        got = _get("me/accounts", token, settings, fields="instagram_business_account{id,username}")
    except InstagramError as e:
        raise InstagramError(f"Meta gave a pass but no Instagram account with it ({e}). Sign in again and pick the "
                             "Instagram account when Meta asks.")
    return [{"id": str(p["instagram_business_account"]["id"]), "username": p["instagram_business_account"].get("username")}
            for p in got.get("data") or [] if (p.get("instagram_business_account") or {}).get("id")]


def connect(settings, conn, home: Path | None, slug: str, ask=input, say=print, now: int | None = None,
            environ: dict | None = None) -> dict:
    """Sign in one Instagram account for one of his channels (its slug). Returns the saved account info."""
    if slug not in {c["slug"] for c in settings.channels("own")}:
        raise InstagramError(f"'{slug}' is not one of your channels: "
                             + ", ".join(c["slug"] for c in settings.channels("own")))
    app_id, secret = app(settings, environ)
    url = login_url(settings)
    redirect = redirect_of(url)
    state = secrets.token_urlsafe(16)
    say("1. Open this address in your browser (on any computer). Log in with Instagram (or Facebook), pick the "
        "Instagram account for this channel, and allow:")
    say("   " + auth_url(url, state))
    say(f"2. The browser then goes to {redirect} and may show a 'not found' page. That is expected: copy the whole "
        "address from the bar.")
    pasted = ask("3. Copy the whole address from the browser's bar and paste it here: ")
    code = code_from(pasted, state)
    r = net.get(f"{GRAPH}/{version(settings)}/oauth/access_token?" + urllib.parse.urlencode(
        {"client_id": app_id, "client_secret": secret, "redirect_uri": redirect, "code": code}))
    got = {}
    try:
        got = r.json()
    except net.NetError:
        pass
    got = got if isinstance(got, dict) else {}
    token = got.get("access_token") if r.status == 200 else None
    if not token:
        err = got.get("error") if isinstance(got.get("error"), dict) else {}
        why = f": {keys.scrub(str(err['message']))}" if err.get("message") else ""
        raise InstagramError(f"Meta didn't give a pass (HTTP {r.status}{why}). The code works once and only for a few "
                             "minutes: start again.")
    keys.hide(token)
    found = _found_accounts(token, settings)
    if not found:
        raise InstagramError("Meta gave a pass but no Instagram account with it. Sign in again and pick the Instagram "
                             "account when Meta asks (it must be a Professional account).")
    pick = found[0]
    if len(found) > 1:
        names = ", ".join(f"@{a['username'] or a['id']}" for a in found)
        word = ask(f"This sign-in gave {len(found)} Instagram accounts: {names}. Type the one for this channel: ")
        word = str(word or "").strip().lstrip("@").lower()
        pick = next((a for a in found if (a["username"] or "").lower() == word or a["id"] == word), None)
        if pick is None:
            raise InstagramError(f"'{word}' is not one of {names}. Start again.")
    me = _get(pick["id"], token, settings, fields="username,followers_count,media_count")
    now = int(now or time.time())
    username = me.get("username") or pick["username"]
    connections.store(home).put(_key(slug), f"Instagram, {username or slug}", token)
    info = {"user_id": pick["id"], "username": username, "since": now, "read_at": None, "login": "unified"}
    _save_account(conn, slug, info)
    return info


def remove(settings, conn, home: Path | None, slug: str) -> str | None:
    info = accounts(conn).get(slug)
    if info is None:
        return None
    connections.store(home).remove(_key(slug))
    _save_account(conn, slug, None)
    return info.get("username") or slug


# --- reading -------------------------------------------------------------------------------------------------

def _values(got: dict) -> dict[str, float]:
    out = {}
    for m in got.get("data") or []:
        v = (m.get("total_value") or {}).get("value")
        if v is None and m.get("values"):
            v = m["values"][-1].get("value")
        if isinstance(v, (int, float)):
            out[m.get("name")] = v
    return out


def _insights(path: str, token: str, settings, metrics: tuple, **params) -> dict[str, float]:
    """All the metrics in one call; when Instagram refuses the set (one metric it doesn't know), one by one."""
    try:
        return _values(_get(path, token, settings, metric=",".join(metrics), **params))
    except NoInsights:
        raise
    except InstagramError:
        out = {}
        for m in metrics:
            try:
                out.update(_values(_get(path, token, settings, metric=m, **params)))
            except NoInsights:
                raise
            except InstagramError:
                continue
        return out


def read_account(settings, conn, slug: str, info: dict, token: str, now: int) -> dict:
    tz = settings.tz
    today = dt.datetime.fromtimestamp(now, tz).date()
    uid = info["user_id"]
    me = _get(uid, token, settings, fields="followers_count,media_count,username")
    conn.execute("INSERT INTO ig_daily (account, day, followers) VALUES (?, ?, ?) ON CONFLICT (account, day) DO "
                 "UPDATE SET followers = excluded.followers", (slug, today.isoformat(), me.get("followers_count")))
    days, no_insights = 0, False
    have = {r[0] for r in conn.execute("SELECT day FROM ig_daily WHERE account = ? AND views IS NOT NULL", (slug,))}
    for k in range(BACK_DAYS, 0, -1):
        d = today - dt.timedelta(days=k)
        if d.isoformat() in have and k > 2:              # the last two days are read again: Instagram fills them late
            continue
        a = int(dt.datetime.combine(d, dt.time(0), tz).timestamp())
        try:
            v = _insights(f"{uid}/insights", token, settings, ACCOUNT_METRICS, period="day", metric_type="total_value",
                          since=a, until=a + DAY)
        except NoInsights:                               # no insights permission: followers and posts still count
            no_insights = True
            break
        conn.execute("INSERT INTO ig_daily (account, day, views, reach, engaged, interactions) VALUES (?, ?, ?, ?, ?, ?) "
                     "ON CONFLICT (account, day) DO UPDATE SET views = excluded.views, reach = excluded.reach, "
                     "engaged = excluded.engaged, interactions = excluded.interactions",
                     (slug, d.isoformat(), v.get("views"), v.get("reach"), v.get("accounts_engaged"),
                      v.get("total_interactions")))
        days += 1
    media = _get(f"{uid}/media", token, settings, limit=50,
                 fields="id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count")
    posts = 0
    for m in media.get("data") or []:
        try:
            at = int(dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp())
        except (KeyError, ValueError):
            continue
        if at < now - MEDIA_DAYS * DAY:
            continue
        kind = "reel" if m.get("media_product_type") == "REELS" else (m.get("media_type") or "post").lower()
        metrics = MEDIA_METRICS + (("ig_reels_avg_watch_time",) if kind == "reel" else ())
        v = {}
        if not no_insights:
            try:
                v = _insights(f"{m['id']}/insights", token, settings, metrics)
            except NoInsights:
                no_insights = True
        conn.execute(
            "INSERT OR REPLACE INTO ig_media (id, account, kind, caption, permalink, posted_at, views, reach, likes, "
            "comments, shares, saved, avg_watch_s, read_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (m["id"], slug, kind, cut(m.get("caption") or "", 200), m.get("permalink"), at, v.get("views"),
             v.get("reach"), v.get("likes", m.get("like_count")), v.get("comments", m.get("comments_count")),
             v.get("shares"), v.get("saved"),
             (v["ig_reels_avg_watch_time"] / 1000) if v.get("ig_reels_avg_watch_time") else None, now))
        posts += 1
    return {"days": days, "posts": posts, "no_insights": no_insights}


@metered
def collect(settings, conn, home, now: int, force: bool = False) -> dict:
    """Read each account's posts and numbers, at most once in EVERY_HOURS (`force`: now, for the night's report)."""
    got = accounts(conn)
    if not got:
        return {"note": "no Instagram account connected"}
    read = posts = 0
    problems = []
    store = connections.store(home)
    for slug, info in got.items():
        if not force and info.get("read_at") and now - info["read_at"] < EVERY_HOURS * 3600:
            continue
        try:
            token = store.get(_key(slug))
            if not token:
                problems.append(f"{slug}: no pass kept here; sign in again")
                continue
            keys.hide(token)
            r = read_account(settings, conn, slug, info, token, now)
            _save_account(conn, slug, {**accounts(conn).get(slug, info), "read_at": now})
            read += 1
            posts += r["posts"]
            if r.get("no_insights"):
                problems.append(f"{slug}: " + INSIGHTS_FIX.format(slug=slug))
        except (InstagramError, net.NetError) as e:
            problems.append(f"{slug}: {e}")
    return {"accounts": read, "posts": posts, "problems": problems}


# --- what the scoreboard and the review show ----------------------------------------------------------------

def week(settings, conn, slug: str, now: int, days: int = 7) -> dict | None:
    """The last `days` full days of one account: views, reach, followers and their change, posts, the best post."""
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    a, b = (today - dt.timedelta(days=days)).isoformat(), (today - dt.timedelta(days=1)).isoformat()
    row = conn.execute("SELECT SUM(views), SUM(reach), COUNT(views) FROM ig_daily WHERE account = ? AND day >= ? AND "
                       "day <= ?", (slug, a, b)).fetchone()
    before = conn.execute("SELECT SUM(views) FROM ig_daily WHERE account = ? AND day >= ? AND day < ?",
                          (slug, (today - dt.timedelta(days=2 * days)).isoformat(), a)).fetchone()[0]
    fol = conn.execute("SELECT day, followers FROM ig_daily WHERE account = ? AND followers IS NOT NULL ORDER BY day",
                       (slug,)).fetchall()
    if not row[2] and not fol:
        return None
    start = int(dt.datetime.combine(today - dt.timedelta(days=days), dt.time(0), settings.tz).timestamp())
    end = int(dt.datetime.combine(today, dt.time(0), settings.tz).timestamp())
    posts = conn.execute("SELECT kind, caption, permalink, views, reach FROM ig_media WHERE account = ? AND "
                         "posted_at >= ? AND posted_at < ? ORDER BY COALESCE(views, reach, 0) DESC",
                         (slug, start, end)).fetchall()
    then = next((r["followers"] for r in fol if r["day"] <= a), None)
    return {"views": int(row[0] or 0) if row[2] else None, "reach": int(row[1] or 0) if row[2] else None,
            "views_before": before, "followers": fol[-1]["followers"] if fol else None,
            "followers_change": fol[-1]["followers"] - then if fol and then is not None else None,
            "posts": [dict(p) for p in posts]}


def board_lines(settings, conn, now: int) -> list[str]:
    got = accounts(conn)
    names = {c["slug"]: c["name"] for c in settings.channels("own")}
    if not got:
        return ["INSTAGRAM", "Not connected yet (the read-only sign-in is still to do: "
                             "scripts/connect-instagram.sh <channel>)."]
    lines = ["INSTAGRAM (last 7 days)"]
    for slug, info in got.items():
        w = week(settings, conn, slug, now)
        who = f"{names.get(slug, slug)} (@{info.get('username') or '?'})"
        if w is None:
            lines.append(f"- {who}: not read yet.")
            continue
        parts = []
        if w["views"] is not None:
            ch = ""
            if w["views_before"]:
                pct = round(100 * (w["views"] / w["views_before"] - 1))
                ch = f" ({'+' if pct >= 0 else ''}{pct}%)"
            parts.append(f"{plain(w['views'])} views{ch}, reach {plain(w['reach'])}")
        if w["followers"] is not None:
            c = w["followers_change"]
            parts.append(f"followers {plain(w['followers'])}" + ("" if c is None else f" ({'+' if c >= 0 else ''}{c})"))
        parts.append(f"{len(w['posts'])} post{'' if len(w['posts']) == 1 else 's'}")
        lines.append(f"- {who}: " + "; ".join(parts) + ".")
        if w["posts"] and (w["posts"][0]["views"] or w["posts"][0]["reach"]):
            p = w["posts"][0]
            lines.append(f"  Best: \"{cut(p['caption'] or p['kind'], 50)}\" · "
                         f"{plain(p['views'] or p['reach'])} views · {p['permalink']}")
    return lines


def status_lines(settings, conn) -> list[str]:
    got = accounts(conn)
    out = []
    for c in settings.channels("own"):
        info = got.get(c["slug"])
        if info:
            since = dt.datetime.fromtimestamp(info["since"], settings.tz).strftime("%d %b %Y")
            read = (dt.datetime.fromtimestamp(info["read_at"], settings.tz).strftime("%d %b %H:%M")
                    if info.get("read_at") else "not read yet")
            out.append(f"  ✓ {c['name']}: @{info.get('username')} since {since}; last read {read}")
        else:
            out.append(f"  · {c['name']}: not connected")
    return out
