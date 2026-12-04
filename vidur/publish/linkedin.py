"""Posting to his own LinkedIn profile through LinkedIn's official API ("Share on LinkedIn"). Code only: this runs
when he sends /post (or at the time he gave), never because the AI decided to.

What he does once (docs/setup.md 1.6): the free LinkedIn app with the products "Share on LinkedIn" and "Sign In with
LinkedIn using OpenID Connect", its Client ID and Secret in the key file, and the redirect URL
https://localhost/vidur/ in the app's Auth tab. Then `scripts/connect-linkedin.sh` signs in on the server: Vidur
prints LinkedIn's page address, he allows, the browser goes to https://localhost/vidur/ (an error page, which is
expected), and he pastes that address back. The pass lasts 60 days; LinkedIn gives personal apps no way to renew it,
so he signs in again and Vidur reminds him about 10 days before.

LinkedIn can't tell a personal app how a post did, so he sends the numbers (/result).
"""
from __future__ import annotations

import os
import re
import secrets
import time
import urllib.parse
from pathlib import Path

from .. import connections, db, keys, net

AUTH = "https://www.linkedin.com/oauth/v2/authorization"
TOKEN = "https://www.linkedin.com/oauth/v2/accessToken"
USERINFO = "https://api.linkedin.com/v2/userinfo"
REST = "https://api.linkedin.com/rest"
SCOPES = "openid profile w_member_social"          # who he is, and posting as him; nothing that reads his network
REDIRECT = "https://localhost/vidur/"
CLIENT_ID, CLIENT_SECRET = "LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET"
KEY = "linkedin"
LIMIT = 3000                    # LinkedIn's longest post
REMIND_DAYS = 10
DAY = 86400
# LinkedIn's "little text": these characters must be escaped, or the post is cut off or refused.
RESERVED = set("\\|{}@[]()<>#*_~")


class LinkedInError(Exception):
    """A step that could not be done. The text is safe to show."""


def version(settings) -> str:
    return str(settings.get("linkedin.api_version") or "202609")


def app(settings, environ: dict | None = None) -> tuple[str, str]:
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    cid, secret = env.get(CLIENT_ID, "").strip(), env.get(CLIENT_SECRET, "").strip()
    if not cid or not secret:
        raise LinkedInError(f"The key file needs {CLIENT_ID} and {CLIENT_SECRET} (docs/setup.md 1.6).")
    keys.hide(secret)
    return cid, secret


def account(conn) -> dict | None:
    """{"sub", "name", "since", "expires_at"} once he has signed in; never the pass itself."""
    return db.get_meta(conn, "linkedin_account")


def days_left(conn, now: int) -> int | None:
    a = account(conn)
    return None if not a else int((a["expires_at"] - now) // DAY)


def reminder(conn, now: int) -> str | None:
    """A line for the morning brief when the pass runs out soon (or has run out)."""
    left = days_left(conn, now)
    if left is None:
        return None
    if left < 0:
        return ("Your LinkedIn pass has run out: sign in again from the Vidur tab → Connections (or "
                "scripts/connect-linkedin.sh). It takes 2 minutes.")
    if left <= REMIND_DAYS:
        return (f"Your LinkedIn pass runs out in {left} day{'' if left == 1 else 's'}: sign in again from the Vidur "
                "tab → Connections (or scripts/connect-linkedin.sh).")
    return None


# --- signing in ----------------------------------------------------------------------------------------------

def auth_url(client_id: str, state: str) -> str:
    return AUTH + "?" + urllib.parse.urlencode({"response_type": "code", "client_id": client_id,
                                                "redirect_uri": REDIRECT, "state": state, "scope": SCOPES})


def code_from(pasted: str, state: str) -> str:
    q = urllib.parse.parse_qs(urllib.parse.urlparse(pasted.strip()).query)
    if q.get("error"):
        raise LinkedInError(f"LinkedIn said no: {q.get('error_description', q['error'])[0]}")
    if q.get("state", [""])[0] != state:
        raise LinkedInError("That address isn't from this sign-in (its check value doesn't match). Try again.")
    code = q.get("code", [""])[0]
    if not code:
        raise LinkedInError("No code in that address. Copy the whole address from the browser's bar.")
    return code


def connect(settings, conn, home: Path | None, ask=input, say=print, now: int | None = None,
            environ: dict | None = None) -> dict:
    cid, secret = app(settings, environ)
    state = secrets.token_urlsafe(16)
    say("1. Open this address in your browser, log in to LinkedIn as yourself, and press Allow:")
    say("   " + auth_url(cid, state))
    say(f"2. The browser then goes to {REDIRECT} and shows an error page. That is expected.")
    code = code_from(ask("3. Copy the whole address from the browser's bar and paste it here: "), state)
    return _finish(conn, home, code, cid, secret, now)


# The same sign-in in two steps, for the Vidur tab: start() gives LinkedIn's page address and keeps its check value
# for SIGN_IN_MINUTES; finish() takes the address the browser landed on.
SIGN_IN_MINUTES = 15


def start(settings, conn, now: int | None = None, environ: dict | None = None) -> str:
    cid, _ = app(settings, environ)
    state = secrets.token_urlsafe(16)
    db.set_meta(conn, "linkedin_sign_in", {"state": state, "at": int(now or time.time())})
    conn.commit()
    return auth_url(cid, state)


def finish(settings, conn, home: Path | None, pasted: str, now: int | None = None, environ: dict | None = None) -> dict:
    now = int(now or time.time())
    begun = db.get_meta(conn, "linkedin_sign_in") or {}
    if not begun.get("state") or now - int(begun.get("at") or 0) > SIGN_IN_MINUTES * 60:
        raise LinkedInError(f"Start the sign-in again (it waits {SIGN_IN_MINUTES} minutes for the address).")
    code = code_from(pasted, begun["state"])
    cid, secret = app(settings, environ)
    got = _finish(conn, home, code, cid, secret, now)
    db.set_meta(conn, "linkedin_sign_in", None)
    conn.commit()
    return got


def _finish(conn, home: Path | None, code: str, cid: str, secret: str, now: int | None) -> dict:
    r = net.request("POST", TOKEN, {"Content-Type": "application/x-www-form-urlencoded"}, urllib.parse.urlencode(
        {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT, "client_id": cid,
         "client_secret": secret}).encode())
    got = r.json() if r.status == 200 else {}
    token = got.get("access_token")
    if not token:
        raise LinkedInError(f"LinkedIn didn't give a pass (HTTP {r.status}). The code works once and only for a few "
                            "minutes: start again.")
    keys.hide(token)
    me = net.get(USERINFO, {"Authorization": f"Bearer {token}"})
    info = me.json() if me.status == 200 else {}
    if not info.get("sub"):
        raise LinkedInError(f"LinkedIn didn't say who you are (HTTP {me.status}). Is 'Sign In with LinkedIn using "
                            "OpenID Connect' added in the app's Products tab?")
    now = int(now or time.time())
    connections.store(home).put(KEY, "LinkedIn", token)
    a = {"sub": info["sub"], "name": info.get("name"), "since": now,
         "expires_at": now + int(got.get("expires_in") or 60 * DAY)}
    db.set_meta(conn, "linkedin_account", a)
    conn.commit()
    return a


def check(conn, home: Path | None, now: int | None = None) -> str:
    """A live test of the pass: asks LinkedIn who it belongs to (reads nothing else). Returns the name."""
    token, _ = _token(conn, home, int(now or time.time()))
    me = net.get(USERINFO, {"Authorization": f"Bearer {token}"})
    if me.status != 200:
        raise LinkedInError(f"LinkedIn refused the pass (HTTP {me.status}): sign in again.")
    return me.json().get("name") or "your profile"


def remove(conn, home: Path | None) -> bool:
    if account(conn) is None:
        return False
    connections.store(home).remove(KEY)
    db.set_meta(conn, "linkedin_account", None)
    conn.commit()
    return True


# --- posting ---------------------------------------------------------------------------------------------------

def little_text(text: str) -> str:
    """The post text in LinkedIn's "little text" format: "#word" becomes a real hashtag, every other reserved character
    is escaped so it shows as typed."""
    out, i = [], 0
    while i < len(text):
        m = re.match(r"#([A-Za-z0-9_]+)", text[i:]) if text[i] == "#" and (i == 0 or not text[i - 1].isalnum()) else None
        if m:
            out.append("{hashtag|\\#|" + m.group(1).replace("_", "\\_") + "}")
            i += len(m.group(0))
            continue
        ch = text[i]
        out.append("\\" + ch if ch in RESERVED else ch)
        i += 1
    return "".join(out)


def _headers(settings, token: str, extra: dict | None = None) -> dict:
    return {"Authorization": f"Bearer {token}", "LinkedIn-Version": version(settings),
            "X-Restli-Protocol-Version": "2.0.0", **(extra or {})}


def _why(r: net.Response) -> str:
    try:
        body = r.json()
        msg = body.get("message") or body.get("error_description") or ""
    except net.NetError:
        msg = ""
    if r.status == 401:
        return "LinkedIn says the pass is no longer good: sign in again with scripts/connect-linkedin.sh"
    return keys.scrub(f"LinkedIn said HTTP {r.status}" + (f": {msg}" if msg else ""))[:300]


def _token(conn, home: Path | None, now: int) -> tuple[str, str]:
    a = account(conn)
    token = connections.store(home).get(KEY)
    if not a or not token:
        raise LinkedInError("LinkedIn isn't connected yet: Vidur tab → Connections, or scripts/connect-linkedin.sh on the laptop.")
    if a["expires_at"] <= now:
        raise LinkedInError("The LinkedIn pass ran out: sign in again on the Vidur tab (Connections) or with scripts/connect-linkedin.sh")
    keys.hide(token)
    return token, f"urn:li:person:{a['sub']}"


def upload_image(settings, token: str, author: str, data: bytes) -> str:
    r = net.post_json(f"{REST}/images?action=initializeUpload", {"initializeUploadRequest": {"owner": author}},
                      _headers(settings, token))
    v = (r.json().get("value") or {}) if r.status == 200 else {}
    if not v.get("uploadUrl") or not v.get("image"):
        raise LinkedInError("the picture could not be sent: " + _why(r))
    up = net.request("PUT", v["uploadUrl"], {"Authorization": f"Bearer {token}",
                                             "Content-Type": "application/octet-stream"}, data, timeout=60)
    if up.status not in (200, 201):
        raise LinkedInError("the picture could not be sent: " + _why(up))
    return v["image"]


def post(settings, conn, home: Path | None, text: str, image: str | None = None, now: int | None = None) -> dict:
    """Publish one post on his profile. Returns {"id", "link"}."""
    now = int(now or time.time())
    if len(text) > LIMIT:
        raise LinkedInError(f"The post is {len(text):,} characters; LinkedIn takes {LIMIT:,} at most.")
    token, author = _token(conn, home, now)
    body = {"author": author, "commentary": little_text(text), "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    if image:
        p = Path(image)
        if not p.is_file():
            raise LinkedInError(f"the picture for this post is missing ({p.name}); attach one again or post without it")
        body["content"] = {"media": {"id": upload_image(settings, token, author, p.read_bytes()), "altText": ""}}
    r = net.post_json(f"{REST}/posts", body, _headers(settings, token))
    if r.status not in (200, 201):
        raise LinkedInError(_why(r))
    urn = r.headers.get("x-restli-id") or r.headers.get("x-linkedin-id") or ""
    if not urn:
        try:
            urn = str(r.json().get("id") or "")
        except net.NetError:
            urn = ""
    return {"id": urn, "link": f"https://www.linkedin.com/feed/update/{urn}/" if urn else ""}

