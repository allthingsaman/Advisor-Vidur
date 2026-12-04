"""Instagram auto-DMs (his wish, 4 Dec 2026): everyone who comments on a post he names gets one private message
with the exact text he wrote (for the Oracle free-server reel: the guide's link). Plain code, no AI.

Each auto-DM has a name (like oracle), so several can run and each is switched on and off by name ("Instead of auto
DM off, Oracle auto DM off", his words). It uses Instagram's official "private reply": one message to the person
behind a comment, allowed within 7 days of the comment. It needs no follow and lands in their requests if they don't
follow him. Each person gets it once per post, however often they comment; his own comments (and his replies under
comments) are skipped. A public reply under the comment is sent too only when he sets its text.

Where it is set: vidur.yaml, instagram.autodm.NAME (the account, the post, the text, how many days). Switched on and
off with /autodm NAME on and /autodm NAME off (the switch is kept in the database, so stopping it is one message);
the chat AI can only switch one off (the tool vidur_autodm_stop, for "Oracle auto DM off"), never on. It runs from
Hermes' timed job "vidur-autodm" every 5 minutes, day and night, and stops by itself after its days (2 unless set),
its "until", and never later than 7 days after it was switched on. A run sends at a steady pace and stops after about
4 minutes; the next run carries on.
"""
from __future__ import annotations

import datetime as dt
import json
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
JOB_DEFAULTS = {"account": "", "post": "", "message": "", "public_reply": "", "days": 2, "until": "",
                "pace_seconds": 20, "max_per_run": 150, "max_per_hour": 20}
# Instagram's limit (5 Dec 2026: Meta answered "(#4) Application request limit reached" after about 20 DMs in 5 minutes,
# far below the 750 an hour its pages name). After it, Vidur makes no calls at all for a while, longer each time it
# comes back, and sends fewer DMs an hour for the next hours.
PAUSE_STEPS = (15, 30, 60, 120)    # minutes of no calls after the 1st, 2nd, 3rd, 4th+ limit in STOPS_HOURS
STOPS_HOURS = 6                    # a limit this recent halves the DMs allowed an hour (twice at most)
RUNS_PER_HOUR = 12                 # the job runs every 5 minutes: the hour's DMs are spread over its runs, no bursts
SIGN_IN = ("check that the login configuration has instagram_manage_comments and instagram_manage_messages, sign in "
           "again with scripts/connect-instagram.sh {account}, and check Instagram → Settings → Messages and story "
           "replies → Message controls → Connected tools → Allow access to messages")
SETTINGS_FILE = "vidur.yaml (the Vidur tab → You → Settings file)"
SET_UP = ("To set one up, add it to " + SETTINGS_FILE + " under a name of your choice, like this:\n"
          "instagram:\n  autodm:\n    oracle:\n      account: gaming\n"
          "      post: \"https://www.instagram.com/reel/ABC123/\"\n      message: \"the exact DM text, with the link\"\n"
          "      days: 2\nThen switch it on with /autodm oracle on.")
NOISE = {"auto", "dm", "auto-dm", "autodm", "dms", "off", "on", "stop", "the", "please"}


class Stop(Exception):
    """An answer that stops the auto-DM's turn: no permission, a bad pass, a bad setting, or Instagram's limit."""

    def __init__(self, kind: str, text: str, wait: int = 0):
        super().__init__(text)
        self.kind = kind
        self.wait = wait               # minutes Meta's answer said to wait (0: it didn't say)


# --- the settings and the switch -----------------------------------------------------------------------------

def jobs(settings) -> dict[str, dict]:
    """name -> its settings with the defaults filled in, names in small letters, in the file's order."""
    raw = settings.get("instagram.autodm") or {}
    if not isinstance(raw, dict):
        return {}
    return {str(name).strip().lower(): {**JOB_DEFAULTS, **job} for name, job in raw.items() if isinstance(job, dict)}


def find(settings, word) -> str | None:
    """The auto-DM a word names ("Oracle", "oracle auto DM", "/autodm oracle"), or None."""
    words = [w for w in re.split(r"[\s'\"/]+", str(word or "").lower()) if w and w not in NOISE]
    name = "-".join(words)
    return name if name in jobs(settings) else None


def label(name: str) -> str:
    return name[:1].upper() + name[1:]


def problems(job: dict, name: str) -> list[str]:
    """What is missing before it can be switched on, in plain words."""
    where = f"instagram.autodm.{name}"
    out = []
    if not str(job.get("account") or "").strip():
        out.append(f"{where}.account (the channel the Instagram account belongs to, like gaming)")
    if not str(job.get("post") or "").strip():
        out.append(f"{where}.post (the post's link, like https://www.instagram.com/reel/ABC123/)")
    if not str(job.get("message") or "").strip():
        out.append(f"{where}.message (the exact DM text)")
    return out


def _switches(conn) -> dict:
    got = db.get_meta(conn, "autodm_switch") or {}
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def state(conn, name: str) -> dict:
    """{"on", "since", "ended"} of one auto-DM; off when never switched on."""
    return {"on": False, "since": None, **_switches(conn).get(name, {})}


def switch(conn, name: str, on: bool, now: int, ended: int | None = None) -> dict:
    """On from now (a new window, unless it is on already), or off (ended: it stopped by itself at that time)."""
    every = _switches(conn)
    old = every.get(name) or {}
    if on:
        m = {"on": True, "since": old.get("since") if old.get("on") else now}
    else:
        m = {"on": False, "since": old.get("since"), **({"ended": ended} if ended else {})}
    every[name] = m
    db.set_meta(conn, "autodm_switch", every)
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


def ends_at(settings, job: dict, since: int | None) -> int | None:
    """When it stops: the earliest of its days after switch-on, its "until", and 7 days after switch-on."""
    ends = [parse_until(job.get("until"), settings.tz)]
    if since:
        try:
            days = float(job.get("days") or MAX_DAYS)
        except (TypeError, ValueError):
            days = MAX_DAYS
        ends += [since + int(min(days, MAX_DAYS) * DAY), since + MAX_DAYS * DAY]
    ends = [e for e in ends if e is not None]
    return min(ends) if ends else None


def when(ts: int, tz) -> str:
    """A time like "Sat 5 Dec 9 AM" or "Sat 5 Dec 9:30 PM"."""
    d = dt.datetime.fromtimestamp(ts, tz)
    clock = f"{d.hour % 12 or 12}" + (f":{d.minute:02d}" if d.minute else "") + (" AM" if d.hour < 12 else " PM")
    return f"{d:%a} {d.day} {d:%b} {clock}"


# --- the account and the post --------------------------------------------------------------------------------

def account(settings, conn, home, job: dict, name: str) -> tuple[str, dict, str]:
    """(the channel's slug, the saved account info, the pass) for the auto-DM's account word."""
    from . import cards                                  # imported here: cards reaches the brief, which reaches this
    word = str(job.get("account") or "")
    channel = cards.which_channel(settings, conn, word)
    if channel is None:
        raise Stop("setup", f"instagram.autodm.{name}.account '{word}' is not one of your channels: "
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
                      + (f" (code {code}" + (f", subcode {sub}" if sub else "") + ")" if code else ""))[:300]
    if r.status == 429 or code in (4, 17, 32, 613, 80002) or sub in (2207051, 2534040):   # 750 private replies/hour
        raise Stop("rate", text, wait=_wait_minutes(r.headers))
    if code in (102, 190) or r.status == 401:
        raise Stop("signin", text)
    if (code == 10 and sub not in (2018278, 2534022)) or code == 3 or (isinstance(code, int) and 200 <= code <= 299):
        raise Stop("permission", text)
    raise instagram.InstagramError(text)


def _wait_minutes(headers) -> int:
    """The longest wait Meta's usage headers name (estimated_time_to_regain_access, in minutes), or 0."""
    most = 0
    for key in ("x-business-use-case-usage", "x-app-usage"):
        try:
            data = json.loads((headers or {}).get(key) or "null")
        except ValueError:
            continue
        found = [data] if isinstance(data, dict) else []
        for v in (data.values() if isinstance(data, dict) else []):
            found += [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, dict)]
        for x in found:
            try:
                most = max(most, int(x.get("estimated_time_to_regain_access") or 0))
            except (TypeError, ValueError):
                pass
    return most


# --- Instagram's limit: the pause and the hourly budget --------------------------------------------------------

def pause_state(conn) -> dict:
    """{"until", "stops": [times of recent limits], "why"} (one for all auto-DMs: the limit is the app's)."""
    got = db.get_meta(conn, "autodm_pause") or {}
    return got if isinstance(got, dict) else {}


def _recent_stops(conn, now: int) -> list[int]:
    return [int(t) for t in pause_state(conn).get("stops") or [] if now - int(t) < STOPS_HOURS * 3600]


def pause(conn, now: int, wait: int, why: str) -> int:
    """No calls until the returned time: Meta's own wait, or 15, 30, 60, 120 minutes as the limit comes back."""
    stops = _recent_stops(conn, now) + [now]
    minutes = max(int(wait or 0), PAUSE_STEPS[min(len(stops), len(PAUSE_STEPS)) - 1])
    until = now + minutes * 60
    db.set_meta(conn, "autodm_pause", {"until": until, "stops": stops, "why": cut(why, 300)})
    conn.commit()
    return until


def paused_until(conn, now: int) -> int | None:
    until = int(pause_state(conn).get("until") or 0)
    return until if until > now else None


def hour_budget(job: dict, conn, now: int) -> int:
    """DMs allowed in an hour: max_per_hour, halved for each limit in the last STOPS_HOURS (twice at most; never below 3,
    unless max_per_hour itself is lower)."""
    most = int(job.get("max_per_hour") or JOB_DEFAULTS["max_per_hour"])
    return max(min(3, most), most >> min(len(_recent_stops(conn, now)), 2))


def sent_last_hour(conn, now: int) -> int:
    """DMs sent in the last hour by every auto-DM (the limit is the app's, not one auto-DM's)."""
    return conn.execute("SELECT COUNT(*) FROM autodm_sent WHERE state = 'sent' AND sent_at > ?",
                        (now - 3600,)).fetchone()[0]


def _pages(url: str, token: str):
    for _ in range(PAGES):
        got = _call("GET", url, token)
        yield from got.get("data") or []
        url = (got.get("paging") or {}).get("next")
        if not url:
            return


def _kept_media(conn) -> dict:
    got = db.get_meta(conn, "autodm_media") or {}
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def media_id(settings, conn, token: str, job: dict, name: str, user_id: str) -> str:
    """The post's id, from its link (found among the account's posts) or given as an id. Kept once found."""
    post = str(job.get("post") or "").strip()
    if post.isdigit():
        return post
    kept = _kept_media(conn)
    if (kept.get(name) or {}).get("post") == post and kept[name].get("id"):
        return kept[name]["id"]
    code = shortcode(post)
    if not code:
        raise Stop("setup", f"instagram.autodm.{name}.post '{cut(post, 80)}' is not a post link (like "
                            "https://www.instagram.com/reel/ABC123/).")
    url = (f"{instagram.GRAPH}/{instagram.version(settings)}/{user_id}/media?"
           + urllib.parse.urlencode({"fields": "id,permalink,caption,timestamp", "limit": 50}))
    for m in _pages(url, token):
        if shortcode(m.get("permalink") or "") == code:
            kept[name] = {"post": post, "id": m["id"], "permalink": m.get("permalink"),
                          "caption": cut(m.get("caption") or "", 80)}
            db.set_meta(conn, "autodm_media", kept)
            conn.commit()
            return m["id"]
    raise Stop("setup", f"No post with the code {code} on this Instagram account. Check the link and the account.")


def comments(settings, mid: str, token: str) -> list[dict]:
    """Every comment on the post and every reply under one, oldest first: {id, text, at, user_id, username,
    thread}. thread: the ids and @names (lower case) of everyone who replied under that comment, so a run can see
    that Aman already answered it."""
    fields = "id,text,timestamp,username,from,replies{id,text,timestamp,username,from}"
    url = (f"{instagram.GRAPH}/{instagram.version(settings)}/{mid}/comments?"
           + urllib.parse.urlencode({"fields": fields, "limit": 50}))
    out = []

    def one(c, thread):
        frm = c.get("from") or {}
        try:
            at = int(dt.datetime.strptime(c["timestamp"], "%Y-%m-%dT%H:%M:%S%z").timestamp())
        except (KeyError, ValueError):
            at = None
        out.append({"id": str(c["id"]), "text": c.get("text") or "", "at": at,
                    "user_id": str(frm.get("id") or "") or None, "username": frm.get("username") or c.get("username"),
                    "thread": thread})

    for c in _pages(url, token):
        replies = [r for r in (c.get("replies") or {}).get("data") or [] if r.get("id")]
        thread = sorted({str((r.get("from") or {}).get("id") or "") for r in replies}
                        | {str((r.get("from") or {}).get("username") or r.get("username") or "").lower() for r in replies}
                        - {""})
        if c.get("id"):
            one(c, thread)
        for r in replies:
            one(r, thread)
    return sorted(out, key=lambda c: (c["at"] or 0, c["id"]))


# --- the run ---------------------------------------------------------------------------------------------------

def _record(conn, c: dict, mid: str, name: str, state_: str, now: int, error: str | None = None,
            reply_id: str | None = None, tried: bool = False) -> None:
    conn.execute(
        "INSERT INTO autodm_sent (comment_id, media_id, job, user_id, username, text, commented_at, sent_at, ok, error, "
        "public_reply_id, state, tries) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (comment_id) DO "
        "UPDATE SET sent_at = excluded.sent_at, ok = excluded.ok, error = excluded.error, state = excluded.state, "
        "job = excluded.job, public_reply_id = COALESCE(excluded.public_reply_id, autodm_sent.public_reply_id), "
        "tries = autodm_sent.tries + excluded.tries",
        (c["id"], mid, name, c["user_id"], c["username"], cut(c["text"], 300), c["at"], now,
         1 if state_ == "sent" else 0, error, reply_id, state_, 1 if tried else 0))
    conn.commit()


def _who(c: dict) -> str | None:
    return c["user_id"] or (f"@{c['username']}" if c["username"] else None)


def _blank(note: str = "") -> dict:
    return {"sent": 0, "failed": 0, "skipped": 0, "stopped": None, "note": note}


def run(settings, conn, home, now: int | None = None, sleep=time.sleep, clock=time.monotonic) -> dict:
    """Send each auto-DM that is on to every new commenter on its post. Returns {"jobs": {name: {"sent", "failed",
    "skipped", "stopped": None or {"kind", "text"}, "note"}}, "note"}. An auto-DM past its end is switched off here.
    Nothing is sent when none is on, or when another run is working."""
    now = int(now if now is not None else time.time())
    out: dict = {"jobs": {}, "note": ""}
    ready = []
    for name, job in jobs(settings).items():
        s = state(conn, name)
        if not s.get("on"):
            continue
        end = ends_at(settings, job, s.get("since"))
        if end is not None and now >= end:
            switch(conn, name, False, now, ended=end)
            out["jobs"][name] = _blank("ended")
            continue
        missing = problems(job, name)
        if missing:
            out["jobs"][name] = {**_blank(), "stopped": {
                "kind": "setup", "text": f"The auto-DM '{name}' needs " + "; ".join(missing) + " in vidur.yaml."}}
            continue
        ready.append((name, job))
    if not ready:
        out["note"] = out["note"] or ("nothing on" if not out["jobs"] else "")
        return out
    until = paused_until(conn, now)
    if until:                                          # Instagram's limit: no calls at all until the pause ends
        for name, _job in ready:
            out["jobs"][name] = _blank(f"paused until {when(until, settings.tz)} (Instagram's limit)")
        out["note"] = "paused"
        return out
    lock = _lock(home)
    if lock is False:
        out["note"] = "another run is working"
        return out
    try:
        start = clock()
        for name, job in ready:
            if clock() - start > RUN_SECONDS:
                out["jobs"][name] = _blank("more next run")
                continue
            got = _run(settings, conn, home, now, sleep, clock, start, name, job)
            out["jobs"][name] = got
            if got["stopped"] and got["stopped"]["kind"] == "rate":   # Instagram's limit counts for the whole app
                end = pause(conn, now, got["stopped"].get("wait", 0), got["stopped"]["text"])
                got["stopped"]["until"] = end
                got["stopped"]["text"] += (f". Vidur makes no calls until {when(end, settings.tz)}, then carries on by "
                                           f"itself, with at most {hour_budget(job, conn, now)} DMs an hour for now")
                break
        return out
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


def _run(settings, conn, home, now, sleep, clock, start, name: str, job: dict) -> dict:
    got = _blank()
    word = str(job.get("account") or "")
    message = str(job["message"]).strip()
    public = str(job.get("public_reply") or "").strip()
    pace = max(0.0, float(job.get("pace_seconds") or 0))
    budget = hour_budget(job, conn, now)
    room = budget - sent_last_hour(conn, now)
    if room <= 0:                                      # this hour's DMs are used: no calls until there is room again
        got["note"] = "this hour's DMs are used; more within the hour"
        return got
    most = min(int(job.get("max_per_run") or 1), room, -(-budget // RUNS_PER_HOUR))   # 20 an hour: 2 a run
    try:
        slug, info, token = account(settings, conn, home, job, name)
        mid = media_id(settings, conn, token, job, name, info["user_id"])
        all_comments = comments(settings, mid, token)
    except Stop as e:
        got["stopped"] = {"kind": e.kind, "text": "Reading the post's comments: " + _explain(e, word), "wait": e.wait}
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
            _record(conn, cm, mid, name, "skipped", now, "your own comment")
            got["skipped"] += 1
            continue
        who = _who(cm)
        if who is not None and who in done:
            _record(conn, cm, mid, name, "skipped", now, "already sent to this person")
            got["skipped"] += 1
            continue
        if cm["at"] is not None and now - cm["at"] > WINDOW_DAYS * DAY:
            _record(conn, cm, mid, name, "skipped", now, "older than 7 days")
            got["skipped"] += 1
            continue
        if sends >= most or clock() - start > RUN_SECONDS:
            got["note"] = "more next run"
            break
        if sends:
            sleep(pace)
        if not state(conn, name).get("on"):            # he switched it off while this run was going: stop at once
            got["note"] = "switched off"
            break
        sends += 1
        try:
            _call("POST", url, token, payload={"recipient": {"comment_id": cm["id"]}, "message": {"text": message}})
        except Stop as e:                              # nothing is marked: the comment is tried again next time
            got["stopped"] = {"kind": e.kind, "text": "Sending a DM: " + _explain(e, word), "wait": e.wait}
            return got
        except (instagram.InstagramError, net.NetError) as e:
            _record(conn, cm, mid, name, "failed", now, keys.scrub(e)[:300], tried=True)
            got["failed"] += 1
            continue
        reply_id, note = None, None
        if public and me & set(cm.get("thread") or ()):     # he already answered under it: his reply stays the only one
            note = "you had already replied under it, so no public reply"
        elif public:
            try:
                reply_id = str(_call("POST", f"{instagram.GRAPH}/{instagram.version(settings)}/{cm['id']}/replies",
                                     token, form={"message": public}).get("id") or "") or None
            except (Stop, instagram.InstagramError, net.NetError) as e:
                note = f"the DM went; the public reply failed: {keys.scrub(e)}"[:300]
        _record(conn, cm, mid, name, "sent", now, note, reply_id, tried=True)
        if who is not None:
            done.add(who)
        got["sent"] += 1
    return got


def _explain(e: Stop, word: str) -> str:
    if e.kind in ("signin", "permission"):
        head = f"Instagram refused the auto-DM ({e})" if str(e).startswith("Instagram said") else str(e)
        return f"{head}. To fix it: {SIGN_IN.format(account=word or '<channel>')}."
    return str(e)


# --- the last stop, kept for /autodm -----------------------------------------------------------------------------

def note_stop(conn, name: str, kind: str | None, text: str | None, now: int) -> None:
    """Keep the auto-DM's last stop (None clears it)."""
    got = db.get_meta(conn, "autodm_last_stop") or {}
    got = got if isinstance(got, dict) and "text" not in got else {}
    if kind is None:
        got.pop(name, None)
    else:
        got[name] = {"kind": kind, "text": text, "at": now}
    db.set_meta(conn, "autodm_last_stop", got)
    conn.commit()


def last_stop(conn, name: str) -> dict | None:
    got = db.get_meta(conn, "autodm_last_stop") or {}
    return got.get(name) if isinstance(got, dict) and isinstance(got.get(name), dict) else None


# --- what he sees and his switch ---------------------------------------------------------------------------------

def counts(conn, since: int = 0, name: str | None = None) -> dict:
    out = {"sent": 0, "failed": 0, "skipped": 0}
    q, args = "SELECT state, COUNT(*) FROM autodm_sent WHERE sent_at >= ?", [since]
    if name is not None:
        q += " AND job = ?"
        args.append(name)
    for r in conn.execute(q + " GROUP BY state", args):
        out[r[0]] = r[1]
    return out


def _end_text(settings, job: dict, s: dict, now: int) -> str:
    if not s.get("on"):
        return f"ended {when(s['ended'], settings.tz)}, now off" if s.get("ended") else "off"
    end = ends_at(settings, job, s.get("since"))
    if end is not None and now >= end:
        return f"ended {when(end, settings.tz)}"
    return f"on until {when(end, settings.tz)}" if end else "on"


def _switch_line(name: str) -> str:
    return f"Switch: /autodm {name} on · /autodm {name} off (or say \"{label(name)} auto DM off\")"


def status(settings, conn, name: str, now: int | None = None) -> str:
    """One auto-DM: its post, state, text and counts."""
    now = int(now if now is not None else time.time())
    job = jobs(settings).get(name, dict(JOB_DEFAULTS))
    s = state(conn, name)
    missing = problems(job, name)
    out = [f"Vidur · Instagram auto-DM '{name}' · " + ("ON" if s.get("on") else "OFF")]
    if missing:
        out += ["", f"Not set up yet. It needs, in {SETTINGS_FILE}:"]
        out += [f"- {m}" for m in missing]
    else:
        kept = _kept_media(conn).get(name) or {}
        link = kept.get("permalink") if kept.get("post") == str(job.get("post") or "").strip() else None
        out.append(f"Post: {link or job.get('post')} (account: {job.get('account')})")
        out.append(f"State: {_end_text(settings, job, s, now)}")
        out.append(f"The DM: \"{cut(str(job.get('message')), 300)}\"")
        if str(job.get("public_reply") or "").strip():
            out.append(f"Public reply under each comment: \"{cut(str(job.get('public_reply')), 150)}\"")
    n = counts(conn, name=name)
    out += ["", f"Sent: {n['sent']} · failed: {n['failed']} · skipped: {n['skipped']} (older than 7 days, your own, "
                "or a second comment from the same person)"]
    errors = conn.execute("SELECT username, error FROM autodm_sent WHERE job = ? AND state = 'failed' AND error IS NOT "
                          "NULL ORDER BY sent_at DESC LIMIT 3", (name,)).fetchall()
    if errors:
        out += ["", "Last errors:"] + [f"- @{r['username'] or '?'}: {cut(r['error'], 150)}" for r in errors]
    if s.get("on") and not missing:
        until = paused_until(conn, now)
        if until:
            out += ["", f"Paused by Instagram's limit until {when(until, settings.tz)}: no calls until then, then it "
                        "carries on by itself."]
        out.append(f"DMs in the last hour (all auto-DMs): {sent_last_hour(conn, now)} of "
                   f"{hour_budget(job, conn, now)} allowed.")
    told = last_stop(conn, name)
    if told and s.get("on"):
        out += ["", f"Last stop ({when(int(told.get('at') or now), settings.tz)}): {cut(told.get('text') or '', 400)}"]
    out += ["", _switch_line(name)]
    return "\n".join(out)


def overview(settings, conn, now: int | None = None) -> str:
    """Every auto-DM's status, or how to set one up."""
    every = jobs(settings)
    if not every:
        return "Vidur · Instagram auto-DM · none set up yet\n\n" + SET_UP
    return "\n\n".join(status(settings, conn, name, now) for name in every)


def _names(settings, conn) -> str:
    return ", ".join(f"{n} ({'ON' if state(conn, n).get('on') else 'OFF'})" for n in jobs(settings))


def which_one(settings, conn, action: str) -> str:
    """He said on or off without a name: never guess, even with one auto-DM."""
    every = jobs(settings)
    if not every:
        return "No auto-DM is set up yet.\n\n" + SET_UP
    return "Which one? " + " · ".join(f"/autodm {n} {action}" for n in every) + f"\n(Yours: {_names(settings, conn)}.)"


def unknown(settings, conn, word: str) -> str:
    every = jobs(settings)
    if not every:
        return f"No auto-DM called '{cut(word, 40)}': none is set up yet.\n\n" + SET_UP
    return f"No auto-DM called '{cut(word, 40)}'. Yours: {_names(settings, conn)}."


def start(settings, conn, name: str, now: int | None = None) -> str:
    """His /autodm NAME on (only he can switch one on; the chat AI cannot)."""
    now = int(now if now is not None else time.time())
    job = jobs(settings)[name]
    missing = problems(job, name)
    if missing:
        return (f"The auto-DM '{name}' can't start yet. It needs, in {SETTINGS_FILE}:\n"
                + "\n".join(f"- {m}" for m in missing))
    switch(conn, name, True, now)
    return (f"Switched on '{name}': every new commenter on its post gets your DM within about 5 minutes.\n\n"
            + status(settings, conn, name, now))


def stop(settings, conn, word, now: int | None = None) -> str:
    """Switch one auto-DM off by its name, or every one with "all". Used by /autodm NAME off and by the chat AI's
    stop-only tool. An empty or unknown name only asks which one."""
    now = int(now if now is not None else time.time())
    every = jobs(settings)
    words = [w for w in re.split(r"[\s'\"/]+", str(word or "").lower()) if w and w not in NOISE]
    if words in (["all"], ["every"], ["everything"]):
        was_on = [n for n in every if state(conn, n).get("on")]
        for n in was_on:
            switch(conn, n, False, now)
        if not was_on:
            return "No auto-DM was on." + (f" Yours: {_names(settings, conn)}." if every else "")
        return "Switched off: " + ", ".join(f"'{n}'" for n in was_on) + ". No more DMs go out."
    name = find(settings, word)
    if name is None:
        return which_one(settings, conn, "off") if not words else unknown(settings, conn, " ".join(words))
    was = state(conn, name).get("on")
    switch(conn, name, False, now)
    head = (f"Switched off '{name}': no more DMs go out for it." if was else f"'{name}' was already off.")
    return head + "\n\n" + status(settings, conn, name, now)


def brief_line(settings, conn, now: int) -> str | None:
    """A line per auto-DM for the 7 AM brief when anything was sent or failed in the last 24 hours."""
    lines = []
    for name, job in jobs(settings).items():
        n = counts(conn, now - DAY, name)
        if not n["sent"] and not n["failed"]:
            continue
        lines.append(f"Instagram auto-DM '{name}': {n['sent']} sent, {n['failed']} failed "
                     f"({_end_text(settings, job, state(conn, name), now)}).")
    return "\n".join(lines) or None
