"""Connections to the owner's own YouTube channels, one sign-in per channel.

The owner signs in on Google's own page and presses Allow. Google hands back a pass that can READ (the two scopes
below). When comment replies are switched on (youtube_replies.on, 1.8.0), the sign-in also asks for REPLY_SCOPE, the
one YouTube permission that can post a reply; Vidur's code uses it only to reply to comments on his own videos,
hide abusive ones (held for review) and read his own videos' captions. The pass is kept in the computer's own password
store, or in a locked file on a server. It is never printed, never put in the database, and never sent to an AI.

A sign-in is accepted only when it belongs to one of the owner's channels in the settings.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import webbrowser
from pathlib import Path

from . import channels as channels_mod, db, keys, net

SCOPES = ("https://www.googleapis.com/auth/yt-analytics.readonly",      # view YouTube Analytics reports
          "https://www.googleapis.com/auth/youtube.readonly")           # view the YouTube account (which channel)
REPLY_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"       # reply to comments (1.8.0, asked only when on)
AUTH_URL = "https://accounts.google.com/o/oauth2/auth"        # the same address PostKaro signs in through
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
MINE_URL = "https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true"
CLIENT_ID, CLIENT_SECRET = "GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET"


class ConnectError(Exception):
    """Connecting did not work. The message says why, in plain words, with no secret in it."""


class NotConnected(Exception):
    """This channel has no working sign-in. The message says what to do."""


# --- where the passes are kept -----------------------------------------------------------------------

class KeyringStore:
    """The desktop's own password store (GNOME Keyring and the like), through the `secret-tool` program."""
    name = "this computer's password store"

    @staticmethod
    def _attrs(channel_id: str) -> list[str]:
        return ["service", "vidur", "kind", "youtube", "channel", channel_id]

    def get(self, channel_id: str) -> str | None:
        r = subprocess.run(["secret-tool", "lookup", *self._attrs(channel_id)], capture_output=True, text=True)
        return r.stdout.strip() or None

    def put(self, channel_id: str, label: str, value: str) -> None:
        r = subprocess.run(["secret-tool", "store", f"--label=Vidur: YouTube, {label}", *self._attrs(channel_id)],
                           input=value, capture_output=True, text=True)
        if r.returncode != 0:
            raise ConnectError("The computer's password store refused to save the sign-in. Is it unlocked?")

    def remove(self, channel_id: str) -> None:
        subprocess.run(["secret-tool", "clear", *self._attrs(channel_id)], capture_output=True)


class FileStore:
    """One locked file (only its owner can read it). For a server, where there is no desktop password store."""
    name = "a locked file"

    def __init__(self, path: Path):
        self.path = Path(path)

    def _read(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.chmod(self.path, 0o600)

    def get(self, channel_id: str) -> str | None:
        return self._read().get(channel_id)

    def put(self, channel_id: str, label: str, value: str) -> None:
        self._write({**self._read(), channel_id: value})

    def remove(self, channel_id: str) -> None:
        data = self._read()
        if data.pop(channel_id, None) is not None:
            self._write(data)


_forced = None


def set_store(store):
    """Use this store from now on (tests use one that lives in memory). Returns the one used before."""
    global _forced
    old, _forced = _forced, store
    return old


def store(home: Path | None):
    """The desktop's password store when there is one; else a locked file next to the database."""
    if _forced is not None:
        return _forced
    if os.environ.get("VIDUR_CONNECTIONS") != "file" and shutil.which("secret-tool"):
        return KeyringStore()
    return FileStore(Path(home or ".") / "connections.json")


# --- the Google app the owner made ---------------------------------------------------------------------

def client(settings, environ: dict | None = None) -> tuple[str, str]:
    """The client id and secret of the owner's own Google app, from the key file or the environment."""
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    cid, secret = env.get(CLIENT_ID, "").strip(), env.get(CLIENT_SECRET, "").strip()
    if not cid or not secret:
        raise ConnectError(f"The key file needs two lines first: {CLIENT_ID} and {CLIENT_SECRET} "
                           "(docs/setup.md, section 1.8).")
    keys.hide(secret)
    return cid, secret


def _form(url: str, fields: dict) -> net.Response:
    return net.request("POST", url, {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                       urllib.parse.urlencode(fields).encode())


def _reason(r: net.Response) -> str:
    try:
        data = r.json()
        err = data.get("error")
        text = (err.get("message") if isinstance(err, dict) else data.get("error_description") or err) or ""
    except (net.NetError, AttributeError):
        text = r.text[:120]
    return keys.scrub(f"HTTP {r.status} {text}".strip())[:200]


# --- signing in ------------------------------------------------------------------------------------------

def fresh_window_opener():
    """A way to open each sign-in in a brand-new, empty Chrome window (its own temporary profile).

    Google's channel chooser can break when many Google accounts are signed in in one browser. In an empty
    window only the account picked on the page is signed in. Returns None when Chrome isn't installed."""
    chrome = next((shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
                   if shutil.which(n)), None)
    if chrome is None:
        return None

    def open_fresh(url: str) -> None:
        profile = tempfile.mkdtemp(prefix="vidur-signin-")
        subprocess.Popen([chrome, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                          "--new-window", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return open_fresh


def browser_ask(build, say=print, timeout: float = 300, open_browser=webbrowser.open, port: int = 0) -> dict:
    """Open Google's sign-in page and wait for it to send the owner back to this computer.

    A tiny one-shot listener on 127.0.0.1 (this computer only) receives the answer. `build(redirect)`
    returns the address to open. Returns what Google sent back, as a dict. On a server, `port` is fixed and
    open_browser is None: the laptop opens the address and an SSH tunnel brings Google's answer here
    (scripts/connect-youtube.sh)."""
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (the library's name)
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            if "code" in query or "error" in query:
                got.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Vidur: done.</h2><p>You can close this tab and go back to the chat.</p>".encode())

        def log_message(self, *args):   # nothing on screen: the address holds a one-time code
            pass

    server = http.server.HTTPServer(("127.0.0.1", int(port or 0)), Handler)
    server.timeout = 1
    try:
        url = build(f"http://127.0.0.1:{server.server_address[1]}")
        say("Opening Google's sign-in page in your browser. If it doesn't open, open this address yourself:")
        say(url)
        try:
            if open_browser:
                open_browser(url)
        except Exception:      # no browser to open: the address above is enough
            pass
        deadline = time.time() + timeout
        while not got and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    if not got:
        raise ConnectError(f"No answer came back from Google's page in {round(timeout / 60)} minutes.")
    return got


def connect(settings, conn, home: Path | None, ask=browser_ask, say=print, now: int | None = None,
            environ: dict | None = None) -> dict:
    """One sign-in. Returns {"id", "name"} of the channel connected; raises ConnectError otherwise."""
    now = int(now if now is not None else time.time())
    cid, secret = client(settings, environ)
    own = settings.channels("own")
    known = channels_mod.ids(conn, own)
    mine = {known[c["ref"]]: c for c in own if c["ref"] in known}
    if not mine:
        raise ConnectError("Run a collect first (python -m vidur collect), so your channels are known.")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(24)
    used = {}
    asked = scopes(settings)

    def build(redirect: str) -> str:
        used["redirect"] = redirect
        return AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": " ".join(asked),
            "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
            "access_type": "offline", "prompt": "consent select_account"})

    answer = ask(build)
    if answer.get("error"):
        raise ConnectError(f"Google's page answered: {str(answer['error'])[:80]}. Nothing was connected.")
    if answer.get("state") != state or not answer.get("code"):
        raise ConnectError("The answer did not come from the sign-in page this command opened. Nothing was connected.")
    r = _form(TOKEN_URL, {"code": answer["code"], "client_id": cid, "client_secret": secret,
                          "redirect_uri": used["redirect"], "grant_type": "authorization_code",
                          "code_verifier": verifier})
    if r.status != 200:
        raise ConnectError(f"Google refused the sign-in: {_reason(r)}")
    tokens = r.json()
    access, refresh = tokens.get("access_token", ""), tokens.get("refresh_token", "")
    keys.hide(access)
    keys.hide(refresh)
    granted = set(str(tokens.get("scope", "")).split())
    if not refresh or not set(SCOPES) <= granted:
        _revoke(refresh or access)
        raise ConnectError("Google did not give both read-only permissions. On its page, tick both boxes "
                           "(YouTube Analytics reports, and your YouTube account), then try again.")
    who = net.get(MINE_URL, {"Authorization": f"Bearer {access}"})
    items = (who.json().get("items") or []) if who.status == 200 else []
    if who.status != 200 or not items:
        _revoke(refresh)
        raise ConnectError("That Google account has no YouTube channel, or it could not be read"
                           + (f" ({_reason(who)})" if who.status != 200 else "") + ". Nothing was connected.")
    channel_id, name = items[0]["id"], (items[0].get("snippet") or {}).get("title") or items[0]["id"]
    if channel_id not in mine:
        _revoke(refresh)
        raise ConnectError(f"That sign-in belongs to the channel \"{name}\", which is not one of your channels in the "
                           f"settings ({', '.join(c['name'] for c in mine.values())}). It was not kept. "
                           "Pick the other Google account on the sign-in page.")
    store(home).put(channel_id, mine[channel_id]["name"], refresh)
    db.set_meta(conn, f"connection:youtube:{channel_id}", {"since": now, "name": mine[channel_id]["name"],
                                                           "scopes": sorted(granted & set(asked))})
    conn.commit()
    return {"id": channel_id, "name": mine[channel_id]["name"], "replies": REPLY_SCOPE in granted}


def scopes(settings) -> tuple[str, ...]:
    """What a sign-in asks for: the two read scopes, and the reply scope when comment replies are on."""
    return SCOPES + ((REPLY_SCOPE,) if settings.get("youtube_replies.on") else ())


def can_reply(conn, channel_id: str) -> bool:
    """True when this channel's sign-in has the reply permission (made after replies were switched on)."""
    meta = db.get_meta(conn, f"connection:youtube:{channel_id}") or {}
    return REPLY_SCOPE in (meta.get("scopes") or [])


def no_reply_scope(conn, channel_id: str) -> None:
    """YouTube said the pass can't post: note it, so the channel waits for a new sign-in."""
    key = f"connection:youtube:{channel_id}"
    meta = db.get_meta(conn, key) or {}
    if REPLY_SCOPE in (meta.get("scopes") or []):
        db.set_meta(conn, key, {**meta, "scopes": [s for s in meta["scopes"] if s != REPLY_SCOPE]})
        conn.commit()


def _revoke(token: str) -> None:
    if token:
        try:
            _form(REVOKE_URL, {"token": token})
        except net.NetError:
            pass


def access_token(settings, conn, home: Path | None, channel_id: str, environ: dict | None = None) -> str:
    """A fresh one-hour pass for a connected channel. Raises NotConnected when there is none, or Google ended it."""
    refresh = store(home).get(channel_id)
    if not refresh:
        raise NotConnected("not connected")
    keys.hide(refresh)
    cid, secret = client(settings, environ)
    r = _form(TOKEN_URL, {"client_id": cid, "client_secret": secret, "refresh_token": refresh,
                          "grant_type": "refresh_token"})
    if r.status == 200 and r.json().get("access_token"):
        token = r.json()["access_token"]
        keys.hide(token)
        return token
    if r.status in (400, 401) and "invalid_grant" in r.text:
        raise NotConnected("Google ended this sign-in (it was removed, or not used for six months). "
                           "Connect again: python -m vidur connect youtube")
    raise net.NetError(f"Google's sign-in service: {_reason(r)}")


def status(settings, conn, home: Path | None) -> list[dict]:
    """Each of the owner's channels: connected or not, since when, and the newest day of numbers held."""
    own = settings.channels("own")
    known = channels_mod.ids(conn, own)
    out = []
    for c in own:
        cid = known.get(c["ref"])
        meta = db.get_meta(conn, f"connection:youtube:{cid}") if cid else None
        has = bool(cid and store(home).get(cid))
        newest = conn.execute("SELECT MAX(day) FROM own_daily WHERE channel_id = ?", (cid,)).fetchone()[0] if cid else None
        out.append({"name": c["name"], "slug": c["slug"], "id": cid, "connected": has,
                    "since": (meta or {}).get("since") if has else None, "newest_day": newest,
                    "replies": bool(has and REPLY_SCOPE in ((meta or {}).get("scopes") or []))})
    return out


def remove(settings, conn, home: Path | None, slug: str) -> str | None:
    """Disconnect one channel: ask Google to cancel the pass, and delete it here. Returns its name, or None."""
    for s in status(settings, conn, home):
        if s["slug"] == slug and s["id"]:
            _revoke(store(home).get(s["id"]) or "")
            store(home).remove(s["id"])
            conn.execute("DELETE FROM meta WHERE key = ?", (f"connection:youtube:{s['id']}",))
            conn.commit()
            return s["name"]
    return None
