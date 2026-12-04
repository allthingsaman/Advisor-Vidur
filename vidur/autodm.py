"""Instagram auto-DM on one post (his wish, 4 Dec 2026): everyone who comments on the one post he names gets one
private message with the exact text he wrote (for the Oracle free-server reel: the guide's link). Plain code, no AI.

It uses Instagram's official "private reply": one message to the person behind a comment, allowed within 7 days of
the comment. It needs no follow and lands in their requests if they don't follow him. Each person gets it once per
post, however often they comment; his own comments (and his replies under comments) are skipped. A public reply
under the comment is sent too only when he sets its text.

Where it is set: vidur.yaml, instagram.autodm (the account, the post, the text, the end time). Switched on and off
with /autodm on and /autodm off (that switch is kept in the database, so stopping it is one message). It runs from
Hermes' timed job "vidur-autodm" every 5 minutes, day and night, and never longer than 7 days after it was switched
on. A run sends at a steady pace and stops after about 4 minutes; the next run carries on.
"""
from __future__ import annotations

import datetime as dt
import re
import time
import urllib.parse
from pathlib import Path

from . import connections, db, instagram, keys, net
from .words import cut

DAY = 86400
WINDOW_DAYS = 7                # Instagram allows a private reply within 7 days of the comment
MAX_DAYS = 7                   # it never runs longer than this after it was switched on
RUN_SECONDS = 220              # a run stops sending after this long (the job runs every 5 minutes)
MAX_TRIES = 2                  # a comment whose message failed is tried at most this many times
PAGES = 20                     # pages of posts or comments read at most (50 a page)
SIGN_IN = ("sign in again with scripts/connect-instagram.sh {account}, so Vidur gets the comment and message "
           "permissions, and check Instagram → Settings → Messages and story replies → Message controls → "
           "Connected tools → Allow access to messages")


class Stop(Exception):
    """An answer that stops the whole run: no permission, a bad pass, or Instagram's rate limit."""

    def __init__(self, kind: str, text: str):
        super().__init__(text)
        self.kind = kind


# --- the settings and the switch -----------------------------------------------------------------------------

def conf(settings) -> dict:
    return settings.get("instagram.autodm") or {}


def problems(settings) -> list[str]:
    """What is missing before it can be switched on, in plain words."""
    c = conf(settings)
    out = []
    if not str(c.get("account") or "").strip():
        out.append("instagram.autodm.account (the channel the Instagram account belongs to, like gaming)")
    if not str(c.get("post") or "").strip():
        out.append("instagram.autodm.post (the post's link, like https://www.instagram.com/reel/ABC123/)")
    if not str(c.get("message") or "").strip():
        out.append("instagram.autodm.message (the exact DM text)")
    return out


def state(settings, conn, now: int) -> dict:
    """{"on", "since"}. The switch in the database wins; without one, the settings' "on" counts from the first look."""
    m = db.get_meta(conn, "autodm_switch")
    if m is None:
        if not conf(settings).get("on"):
            return {"on": False, "since": None}
        m = {"on": True, "since": now}
        db.set_meta(conn, "autodm_switch", m)
        conn.commit()
    return m


def switch(settings, conn, on: bool, now: int) -> dict:
    """On from now (a new 7-day window, unless it is on already), or off."""
    old = db.get_meta(conn, "autodm_switch") or {}
    m = {"on": on, "since": (old.get("since") if old.get("on") else now) if on else old.get("since")}
    db.set_meta(conn, "autodm_switch", m)
    conn.commit()
    return m


def parse_until(text, tz) -> int | None:
    """"2026-12-05 09:00" (his timezone) -> a timestamp; "" or a bad value -> None."""
    s = str(text or "").strip()
    if not s:
        return None
    try:
        d = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=tz)
    return int(d.timestamp())


def ends_at(settings, since: int | None) -> int | None:
    """When it stops: his end time, but never later than 7 days after it was switched on."""
    cap = since + MAX_DAYS * DAY if since else None
    until = parse_until(conf(settings).get("until"), settings.tz)
    return min(x for x in (until, cap) if x is not None) if (until or cap) else None


def when(ts: int, tz) -> str:
    """A time like "Sat 5 Dec 9 AM" or "Sat 5 Dec 9:30 PM"."""
    d = dt.datetime.fromtimestamp(ts, tz)
    clock = f"{d.hour % 12 or 12}" + (f":{d.minute:02d}" if d.minute else "") + (" AM" if d.hour < 12 else " PM")
    return f"{d:%a} {d.day} {d:%b} {clock}"


# --- the account and the post --------------------------------------------------------------------------------

def account(settings, conn, home) -> tuple[str, dict, str]:
    """(the channel's slug, the saved account info, the pass) for the account word in the settings."""
    from . import cards                                  # imported here: cards reaches the brief, which reaches this
    word = str(conf(settings).get("account") or "")
    channel = cards.which_channel(settings, conn, word)
    if channel is None:
        raise Stop("setup", f"instagram.autodm.account '{word}' is not one of your channels: "
                            + ", ".join(c["slug"] for c in settings.channels("own")))
    info = instagram.accounts(conn).get(channel["slug"])
    token = connections.store(home).get(instagram._key(channel["slug"]))
    if not info or not token:
        raise Stop("signin", f"The Instagram account for {channel['name']} is not connected to Vidur")
    keys.hide(token)
    return channel["slug"], info, token


def shortcode(link: str) -> str | None:
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:reels?|p|tv)/([A-Za-z0-9_-]+)", link or "")
    return m.group(1) if m else None


def _call(method: str, url: str, token: str, form: dict | None = None, payload: dict | None = None) -> dict:
    """One call to Instagram. An answer that stops the run raises Stop; any other refusal raises InstagramError."""
    headers = {"Authorization": f"Bearer {token}"}
    if payload is not None:
        r = net.post_json(url, payload, headers)
    elif form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        r = net.request(method, url, headers, urllib.parse.urlencode(form).encode())
    else:
        r = net.request(method, url, headers)
    try:
        body = r.json()
    except net.NetError:
        body = {}
    if r.status == 200 and not (isinstance(body, dict) and body.get("error")):
        return body if isinstance(body, dict) else {}
    err = (body.get("error") or {}) if isinstance(body, dict) else {}
    code, sub = err.get("code"), err.get("error_subcode")
    text = keys.scrub(f"Instagram said HTTP {r.status}: {err.get('message') or 'no reason given'}"
                      + (f" (code {code})" if code else ""))[:300]
    if r.status == 429 or code in (4, 17, 32, 613, 80002) or sub in (2207051, 2534040):   # 750 private replies/hour
        raise Stop("rate", text + ". Instagram's limit: the next run tries again")
    if code in (102, 190) or r.status == 401:
        raise Stop("signin", text)
    if (code == 10 and sub not in (2018278, 2534022)) or code == 3 or (isinstance(code, int) and 200 <= code <= 299):
        raise Stop("permission", text)
    raise instagram.InstagramError(text)


def _pages(url: str, token: str):
    for _ in range(PAGES):
        got = _call("GET", url, token)
        yield from got.get("data") or []
        url = (got.get("paging") or {}).get("next")
        if not url:
            return


def media_id(settings, conn, token: str) -> str:
    """The post's id, from its link (found among his posts) or given as an id. Kept once found."""
    post = str(conf(settings).get("post") or "").strip()
    if post.isdigit():
        return post
    kept = db.get_meta(conn, "autodm_media") or {}
    if kept.get("post") == post and kept.get("id"):
        return kept["id"]
    code = shortcode(post)
    if not code:
        raise Stop("setup", f"instagram.autodm.post '{cut(post, 80)}' is not a post link (like "
                            "https://www.instagram.com/reel/ABC123/).")
    url = (f"{instagram.GRAPH}/{instagram.version(settings)}/me/media?"
           + urllib.parse.urlencode({"fields": "id,permalink,caption,timestamp", "limit": 50}))
    for m in _pages(url, token):
        if shortcode(m.get("permalink") or "") == code:
            db.set_meta(conn, "autodm_media", {"post": post, "id": m["id"], "permalink": m.get("permalink"),
                                               "caption": cut(m.get("caption") or "", 80)})
            conn.commit()
            return m["id"]
    raise Stop("setup", f"No post with the code {code} on this Instagram account. Check the link and the account.")


def comments(settings, mid: str, token: str) -> list[dict]:
    """Every comment on the post and every reply under one, oldest first: {id, text, at, user_id, username}."""
    fields = "id,text,timestamp,username,from,replies{id,text,timestamp,username,from}"
    url = (f"{instagram.GRAPH}/{instagram.version(settings)}/{mid}/comments?"
           + urllib.parse.urlencode({"fields": fields, "limit": 50}))
    out = []

    def one(c):
        frm = c.get("from") or {}
        try:
            at = int(dt.datetime.strptime(c["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp())
        except (KeyError, ValueError):
            at = None
        out.append({"id": str(c["id"]), "text": c.get("text") or "", "at": at,
                    "user_id": str(frm.get("id") or "") or None, "username": frm.get("username") or c.get("username")})

    for c in _pages(url, token):
        if c.get("id"):
            one(c)
        for r in (c.get("replies") or {}).get("data") or []:
            if r.get("id"):
                one(r)
    return sorted(out, key=lambda c: (c["at"] or 0, c["id"]))


# --- the run ---------------------------------------------------------------------------------------------------

def _record(conn, c: dict, mid: str, state_: str, now: int, error: str | None = None, reply_id: str | None = None,
            tried: bool = False) -> None:
    conn.execute(
        "INSERT INTO autodm_sent (comment_id, media_id, user_id, username, text, commented_at, sent_at, ok, error, "
        "public_reply_id, state, tries) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (comment_id) DO "
        "UPDATE SET sent_at = excluded.sent_at, ok = excluded.ok, error = excluded.error, state = excluded.state, "
        "public_reply_id = COALESCE(excluded.public_reply_id, autodm_sent.public_reply_id), "
        "tries = autodm_sent.tries + excluded.tries",
        (c["id"], mid, c["user_id"], c["username"], cut(c["text"], 300), c["at"], now, 1 if state_ == "sent" else 0,
         error, reply_id, state_, 1 if tried else 0))
    conn.commit()


def _who(c: dict) -> str | None:
    return c["user_id"] or (f"@{c['username']}" if c["username"] else None)


def run(settings, conn, home, now: int | None = None, sleep=time.sleep, clock=time.monotonic) -> dict:
    """Send the message to every new commenter. Returns {"sent", "failed", "skipped", "stopped": None or
    {"kind", "text"}, "note"}. Does nothing when it is off, past its end, or another run is working."""
    now = int(now if now is not None else time.time())
    got = {"sent": 0, "failed": 0, "skipped": 0, "stopped": None, "note": ""}
    s = state(settings, conn, now)
    if not s.get("on"):
        got["note"] = "off"
        return got
    end = ends_at(settings, s.get("since"))
    if end is not None and now >= end:
        got["note"] = "ended"
        return got
    missing = problems(settings)
    if missing:
        got["stopped"] = {"kind": "setup", "text": "The auto-DM needs " + "; ".join(missing) + " in vidur.yaml."}
        return got
    lock = _lock(home)
    if lock is False:
        got["note"] = "another run is working"
        return got
    try:
        return _run(settings, conn, home, now, sleep, clock, got)
    finally:
        if lock:
            lock.close()


def _lock(home):
    """A lock file, so two runs never send at the same time. None when there is no home folder (the tests)."""
    if home is None:
        return None
    import fcntl
    f = open(Path(home) / "autodm.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    return f


def _run(settings, conn, home, now, sleep, clock, got) -> dict:
    c = conf(settings)
    word = str(c.get("account") or "")
    message = str(c["message"]).strip()
    public = str(c.get("public_reply") or "").strip()
    pace = max(0.0, float(c.get("pace_seconds") or 0))
    most = int(c.get("max_per_run") or 1)
    start = clock()
    try:
        slug, info, token = account(settings, conn, home)
        mid = media_id(settings, conn, token)
        all_comments = comments(settings, mid, token)
    except Stop as e:
        got["stopped"] = {"kind": e.kind, "text": _explain(e, word)}
        return got
    except (instagram.InstagramError, net.NetError) as e:
        got["stopped"] = {"kind": "read", "text": f"Reading the post's comments failed: {keys.scrub(e)}"[:300]}
        return got
    me = {str(info.get("user_id") or ""), (info.get("username") or "").lower()}
    rows = {r["comment_id"]: r for r in conn.execute("SELECT * FROM autodm_sent WHERE media_id = ?", (mid,))}
    done = {r["user_id"] or (f"@{r['username']}" if r["username"] else None)
            for r in rows.values() if r["state"] == "sent"}
    url = f"{instagram.GRAPH}/{instagram.version(settings)}/{info['user_id']}/messages"
    sends = 0
    for cm in all_comments:
        row = rows.get(cm["id"])
        if row is not None and (row["state"] in ("sent", "skipped") or row["tries"] >= MAX_TRIES):
            continue
        if cm["user_id"] in me or (cm["username"] or "").lower() in me:
            _record(conn, cm, mid, "skipped", now, "your own comment")
            got["skipped"] += 1
            continue
        who = _who(cm)
        if who is not None and who in done:
            _record(conn, cm, mid, "skipped", now, "already sent to this person")
            got["skipped"] += 1
            continue
        if cm["at"] is not None and now - cm["at"] > WINDOW_DAYS * DAY:
            _record(conn, cm, mid, "skipped", now, "older than 7 days")
            got["skipped"] += 1
            continue
        if sends >= most or clock() - start > RUN_SECONDS:
            got["note"] = "more next run"
            break
        if sends:
            sleep(pace)
        sends += 1
        try:
            _call("POST", url, token, payload={"recipient": {"comment_id": cm["id"]}, "message": {"text": message}})
        except Stop as e:                              # nothing is marked: the comment is tried again next time
            got["stopped"] = {"kind": e.kind, "text": _explain(e, word)}
            return got
        except (instagram.InstagramError, net.NetError) as e:
            _record(conn, cm, mid, "failed", now, keys.scrub(e)[:300], tried=True)
            got["failed"] += 1
            continue
        reply_id, note = None, None
        if public:
            try:
                reply_id = str(_call("POST", f"{instagram.GRAPH}/{instagram.version(settings)}/{cm['id']}/replies",
                                     token, form={"message": public}).get("id") or "") or None
            except (Stop, instagram.InstagramError, net.NetError) as e:
                note = f"the DM went; the public reply failed: {keys.scrub(e)}"[:300]
        _record(conn, cm, mid, "sent", now, note, reply_id, tried=True)
        if who is not None:
            done.add(who)
        got["sent"] += 1
    return got


def _explain(e: Stop, word: str) -> str:
    if e.kind in ("signin", "permission"):
        head = f"Instagram refused the auto-DM ({e})" if str(e).startswith("Instagram said") else str(e)
        return f"{head}. To fix it: {SIGN_IN.format(account=word or '<channel>')}."
    return str(e)


# --- what he sees -----------------------------------------------------------------------------------------------

def counts(conn, since: int = 0) -> dict:
    out = {"sent": 0, "failed": 0, "skipped": 0}
    for r in conn.execute("SELECT state, COUNT(*) FROM autodm_sent WHERE sent_at >= ? GROUP BY state", (since,)):
        out[r[0]] = r[1]
    return out


def _end_text(settings, s: dict, now: int) -> str:
    end = ends_at(settings, s.get("since"))
    if not s.get("on"):
        return "now off"
    if end is not None and now >= end:
        return f"ended {when(end, settings.tz)}"
    return f"on until {when(end, settings.tz)}" if end else "on"


def status(settings, conn, now: int | None = None) -> str:
    now = int(now if now is not None else time.time())
    c = conf(settings)
    s = state(settings, conn, now)
    missing = problems(settings)
    head = "Vidur · Instagram auto-DM · " + ("ON" if s.get("on") else "OFF")
    out = [head]
    if missing:
        out += ["", "Not set up yet. It needs, in vidur.yaml (the Vidur tab → You → Settings file):"]
        out += [f"- {m}" for m in missing]
    else:
        kept = db.get_meta(conn, "autodm_media") or {}
        out.append(f"Post: {kept.get('permalink') or c.get('post')} (account: {c.get('account')})")
        out.append(f"State: {_end_text(settings, s, now)}")
        out.append(f"The DM: \"{cut(str(c.get('message')), 300)}\"")
        if str(c.get("public_reply") or "").strip():
            out.append(f"Public reply under each comment: \"{cut(str(c.get('public_reply')), 150)}\"")
    n = counts(conn)
    out += ["", f"Sent: {n['sent']} · failed: {n['failed']} · skipped: {n['skipped']} (older than 7 days, your own, "
                "or a second comment from the same person)"]
    errors = conn.execute("SELECT username, error FROM autodm_sent WHERE state = 'failed' AND error IS NOT NULL "
                          "ORDER BY sent_at DESC LIMIT 3").fetchall()
    if errors:
        out += ["", "Last errors:"] + [f"- @{r['username'] or '?'}: {cut(r['error'], 150)}" for r in errors]
    told = db.get_meta(conn, "autodm_last_stop")
    if told and s.get("on"):
        out += ["", f"Last stop: {cut(told.get('text') or '', 300)}"]
    out += ["", "Switch: /autodm on · /autodm off"]
    return "\n".join(out)


def brief_line(settings, conn, now: int) -> str | None:
    """One line for the 7 AM brief when anything was sent or failed in the last 24 hours."""
    n = counts(conn, now - DAY)
    if not n["sent"] and not n["failed"]:
        return None
    s = state(settings, conn, now)
    return f"Instagram auto-DM: {n['sent']} sent, {n['failed']} failed ({_end_text(settings, s, now)})."
