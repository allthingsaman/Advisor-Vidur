"""Instagram auto-DMs: the Intelligent auto-DM (his wish, 4 Dec 2026; made intelligent with his yes of 5 Dec 2026:
"the business kind of thing or public kind of thing, Vidur can decide it for itself; if something needs my approval,
send me a message on Telegram with buttons").

How one starts. He sends a reel's link in the chat and asks ("auto DM this reel"); the chat AI's tool
vidur_autodm_start works only when the link is in his own message. /autodm <link> does the same. Vidur finds which of
his connected Instagram accounts posted it, reads the caption's keyword (Comment "Guide"), asks the free AI for a
suggested DM and public reply, switches it on at once and sends him a card: [Use suggested] [Use default] [Stop]. He
can also send his own texts ("DM: … Reply: …", the tool vidur_autodm_text, which checks they are in his message). With
no choice in 5 minutes the default texts are used. Until then nothing is sent and Instagram is not even read. When
the caption has no link, the suggested DM holds "[your link]" until he sends his link; it is never sent as it is.
Auto-DMs made this way are kept in the database (meta "autodm_jobs"); the ones in vidur.yaml (instagram.autodm.NAME)
still work, and win when a name is in both.

What each comment gets (vidur/autodm_sort.py sorts them; oldest first):
  skipped    his own comments, ones already handled, ones older than 7 days (Instagram's window for a private reply)
  hidden     other people's links, abuse and abusive emoji, and what the AI calls abuse or spam: no reply, no DM
  the DM     the keyword, the usual asking words, a small typo, only emoji, or the AI's "wants it": the DM once per
             person, then a public reply (his texts, in turn)
  AI reply   a question or anything else: a short public reply the free AI writes from the caption and the DM, checked
             by code (no links but his, no prices, dates, promises or @mentions); a reply that fails gets a safe line
  thank-you  praise: a thank-you in turn plus "Want anything more? DM me 📩"; no DM
No public reply ever goes under a comment he (or Vidur) already answered. Every write (DM, reply, hide) counts
against the hourly budget, and goes in this order: hides, the DMs, the AI replies, the thank-yous.

The limit. Instagram's limit is the app's, not one auto-DM's. The hourly budget starts at 20 writes, grows by 10 after
each full clean hour (an hour with writes and no refusal) up to max_per_hour (120 unless set), and halves when
Instagram refuses (never below 3). A refusal also pauses every auto-DM with no calls at all for 15, 30, 60, then 120
minutes as it comes back. A run spreads the hour's writes over the 12 runs of an hour.

How long (1.16.2, his rule of 14 Dec 2026: "when a reel didn't get any message for like 1 day, then we stop the
AutoDM automatically. Otherwise the AutoDM should run"). No set number of days: it runs while people comment, and stops
by itself once 24 hours (instagram.autodm_defaults.quiet_hours) pass with no new comment from anyone else, counted from
the newest comment or from when it was switched on, whichever is later. It stops only after a read of the comments
has seen those quiet hours, so a reel that can't be read for a while is never stopped blind. An "until" he wrote in
vidur.yaml is still a hard end. When it stops he gets one line with [▶ Turn on again]; that button, the old more-time
buttons and "keep the oracle auto DM on" in the chat all switch an ended one on again. It runs from Hermes' timed job
"vidur-autodm" every 5 minutes; a run stops after about 4 minutes and the next one carries on.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import urllib.parse
from pathlib import Path

from . import ai, autodm_sort, connections, db, instagram, keys, net, websearch
from .words import cut

DAY = 86400
WINDOW_DAYS = 7                # Instagram allows a private reply within 7 days of the comment
QUIET_HOURS = 24               # it stops after this many hours with no new comment (1.16.2, his rule of 14 Dec 2026)
RUN_SECONDS = 220              # a run stops writing after this long (the job runs every 5 minutes)
MAX_TRIES = 2                  # a comment whose write failed is tried at most this many times
PAGES = 20                     # pages of posts or comments read at most (50 a page)
WAIT_SECONDS = 300             # a reel started from the chat waits this long for his texts, then uses the defaults
WARN_HOURS = 3                 # his alerts bot hears this long before a quiet day would stop it (17 Dec 2026)
WARN_NIGHT = (23, 8)           # a warning due in these hours (his clock) comes at WARN_EVENING the evening before
WARN_EVENING = 22
EXTEND_HOURS = (12, 24, 48)    # the old more-time buttons (before 1.16.2): they now switch an ended one on again
CAPTION_MAX = 2000
WEB_PER_RUN = 3                # web searches at most in one run (each takes a second or two)
LINK_SLOT = autodm_sort.LINK_SLOT
JOB_DEFAULTS = {"account": "", "post": "", "message": "", "public_reply": "", "public_replies": None, "days": None,
                "until": "", "pace_seconds": 20, "max_per_run": 150, "max_per_hour": None, "keyword": "",
                "texts": "set", "media_id": "", "caption": "", "asked_at": None, "suggested": None}
TEXT_DEFAULTS = {"message": "Thank you for your comment! 🙌 You can DM me here for more information.",
                 "public_reply": "Thanks for your comment! I've sent you a DM 📩",
                 "thanks": ["Thank you so much! 🙌", "Glad you liked it! ❤️", "Thanks a lot! 🔥"],
                 "days": 2, "quiet_hours": QUIET_HOURS, "max_per_hour": 120, "ai_calls_per_day": 50,
                 "web_searches_per_day": 200}
DM_MORE = " Want anything more? DM me 📩"
# Instagram's limit (5 Dec 2026: Meta answered "(#4) Application request limit reached" after about 20 DMs in 5 minutes,
# far below the 750 an hour its pages name). After it, Vidur makes no calls at all for a while, longer each time it
# comes back, and the hourly budget halves.
PAUSE_STEPS = (15, 30, 60, 120)    # minutes of no calls after the 1st, 2nd, 3rd, 4th+ limit in STOPS_HOURS
STOPS_HOURS = 6
RUNS_PER_HOUR = 12                 # the job runs every 5 minutes: the hour's writes are spread over its runs
BUDGET_START, BUDGET_STEP, BUDGET_FLOOR = 20, 10, 3
SIGN_IN = ("check that the login configuration has instagram_manage_comments and instagram_manage_messages, sign in "
           "again with scripts/connect-instagram.sh {account}, and check Instagram → Settings → Messages and story "
           "replies → Message controls → Connected tools → Allow access to messages")
SETTINGS_FILE = "vidur.yaml (the Vidur tab → You → Settings file)"
SET_UP = ("To start one, send me the reel's link and say \"auto DM this reel\" (or /autodm <link>). You can also add "
          "one to " + SETTINGS_FILE + " under a name of your choice, like this:\n"
          "instagram:\n  autodm:\n    oracle:\n      account: gaming\n"
          "      post: \"https://www.instagram.com/reel/ABC123/\"\n      message: \"the exact DM text, with the link\"\n"
          "      days: 2\nThen switch it on with /autodm oracle on.")
NOISE = {"auto", "dm", "auto-dm", "autodm", "dms", "off", "on", "stop", "the", "please"}
KEYWORD_NOTE = "guide, link, pdf, send, dm, bhejo, chahiye, mujhe bhi, me too, a small typo of these, and any emoji"


class Stop(Exception):
    """An answer that stops the auto-DM's turn: no permission, a bad pass, a bad setting, or Instagram's limit."""

    def __init__(self, kind: str, text: str, wait: int = 0):
        super().__init__(text)
        self.kind = kind
        self.wait = wait               # minutes Meta's answer said to wait (0: it didn't say)


# --- the settings, the auto-DMs made in the chat, and the switch -------------------------------------------------

def defaults(settings) -> dict:
    """instagram.autodm_defaults with the built-in values filled in."""
    got = settings.get("instagram.autodm_defaults") or {}
    d = {**TEXT_DEFAULTS, **(got if isinstance(got, dict) else {})}
    d["thanks"] = [str(t).strip() for t in d.get("thanks") or [] if str(t or "").strip()] or TEXT_DEFAULTS["thanks"]
    return d


def chat_jobs(conn) -> dict:
    """The auto-DMs started from the chat: name -> its fields, as kept in the database."""
    got = db.get_meta(conn, "autodm_jobs") or {}
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def _save_job(conn, name: str, job: dict) -> None:
    every = chat_jobs(conn)
    every[name] = {k: v for k, v in job.items() if k != "source"}
    db.set_meta(conn, "autodm_jobs", every)
    conn.commit()


def _fill(job: dict, d: dict, source: str) -> dict:
    j = {**JOB_DEFAULTS, **job, "source": source}
    if j.get("days") in (None, ""):
        j["days"] = d["days"]
    if j.get("max_per_hour") in (None, ""):
        j["max_per_hour"] = d["max_per_hour"]
    replies = j.get("public_replies")
    if not isinstance(replies, list):
        one = str(j.get("public_reply") or "").strip()
        replies = [one] if one else []
    j["public_replies"] = [str(x).strip() for x in replies if str(x or "").strip()]
    return j


def jobs(settings, conn=None) -> dict[str, dict]:
    """name -> its settings with the defaults filled in, names in small letters: the ones in vidur.yaml in the file's
    order, then (with conn) the ones made in the chat. A name in both is the yaml one."""
    d = defaults(settings)
    out: dict = {}
    raw = settings.get("instagram.autodm") or {}
    if isinstance(raw, dict):
        for name, job in raw.items():
            if isinstance(job, dict):
                out[str(name).strip().lower()] = _fill(job, d, "yaml")
    if conn is not None:
        for name, job in chat_jobs(conn).items():
            if name not in out:
                out[name] = _fill(job, d, "chat")
    return out


def by_link(settings, conn, link: str) -> str | None:
    """The auto-DM whose reel this link is, or None."""
    code = shortcode(link)
    if not code:
        return None
    return next((n for n, j in jobs(settings, conn).items() if shortcode(str(j.get("post") or "")) == code), None)


def find(settings, word, conn=None) -> str | None:
    """The auto-DM a word names ("Oracle", "oracle auto DM", "/autodm oracle") or a reel link points to, or None."""
    if shortcode(str(word or "")):
        return by_link(settings, conn, str(word))
    words = [w for w in re.split(r"[\s'\"/]+", str(word or "").lower()) if w and w not in NOISE]
    name = "-".join(words)
    return name if name in jobs(settings, conn) else None


def label(name: str) -> str:
    return name[:1].upper() + name[1:]


def problems(job: dict, name: str) -> list[str]:
    """What is missing before it can be switched on, in plain words."""
    if job.get("source") == "chat":
        if not str(job.get("account") or "").strip() or not str(job.get("media_id") or job.get("post") or "").strip():
            return ["the reel's link (send it to me again)"]
        return []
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
    """{"on", "since", "ended", "kept"} of one auto-DM (kept: when he tapped ⏩ Keep on 1 more day); off when never on."""
    return {"on": False, "since": None, **_switches(conn).get(name, {})}


def switch(conn, name: str, on: bool, now: int, ended: int | None = None) -> dict:
    """On from now (a new window, unless it is on already), or off (ended: it stopped by itself at that time)."""
    every = _switches(conn)
    old = every.get(name) or {}
    if on:
        m = dict(old) if old.get("on") else {"on": True, "since": now}
    else:
        m = {"on": False, "since": old.get("since"), **({"ended": ended} if ended else {})}
    every[name] = m
    db.set_meta(conn, "autodm_switch", every)
    conn.commit()
    return m


def quiet_from(s: dict) -> int | None:
    """Where the quiet hours count from, besides the newest comment: the switch-on, or his last ⏩ Keep on 1 more day."""
    times = [int(t) for t in (s.get("since"), s.get("kept")) if t]
    return max(times) if times else None


def warn_at(settings, end: int) -> int:
    """When the warning before a quiet end comes: WARN_HOURS before it, or at 10 PM the evening before when that falls
    in the night (11 PM to 8 AM), so he sees it while he can still tap ⏩ (an end at 8 AM would warn at 5 AM)."""
    t = dt.datetime.fromtimestamp(end - WARN_HOURS * 3600, settings.tz)
    late, early = WARN_NIGHT
    if t.hour >= late:
        t = t.replace(hour=WARN_EVENING, minute=0, second=0, microsecond=0)
    elif t.hour < early:
        t = (t - dt.timedelta(days=1)).replace(hour=WARN_EVENING, minute=0, second=0, microsecond=0)
    return int(t.timestamp())


def keep_day(settings, conn, name: str, now: int | None = None) -> tuple[str, bool]:
    """His ⏩ Keep on 1 more day on the alerts bot's warning (17 Dec 2026, his words: "so I can, if I want, I can just
    say no, make it for another day"): the quiet hours count again from now, so it stays on at least one more day and
    then stops only after a quiet day. One that is already off is switched on again. (text, done)."""
    now = int(now if now is not None else time.time())
    if name not in jobs(settings, conn):
        return f"No auto-DM called '{name}' now. See /autodm", False
    if not state(conn, name).get("on"):
        return turn_on(settings, conn, name, now)
    every = _switches(conn)
    every[name] = {**every[name], "kept": now}
    db.set_meta(conn, "autodm_switch", every)
    conn.commit()
    end = end_of(settings, conn, name, jobs(settings, conn)[name])
    return (f"'{name}' stays on until at least {when(end, settings.tz)}, and longer while people comment."
            if end else f"'{name}' stays on."), True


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


def quiet_hours(settings) -> float:
    """Hours with no new comment after which an auto-DM stops by itself (24 unless set; 1 to 168)."""
    try:
        h = float(defaults(settings).get("quiet_hours") or QUIET_HOURS)
    except (TypeError, ValueError):
        h = QUIET_HOURS
    return min(max(h, 1.0), 168.0)


def _seen_all(conn) -> dict:
    got = db.get_meta(conn, "autodm_seen") or {}
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def seen(conn, name: str) -> dict:
    """{"comment": the newest comment from someone else, "read": the last good read of the comments} (timestamps)."""
    return _seen_all(conn).get(name, {})


def _note_seen(conn, name: str, newest: int | None, read_at: int) -> None:
    every = _seen_all(conn)
    old = every.get(name) or {}
    every[name] = {"comment": max(int(old.get("comment") or 0), int(newest or 0)) or None, "read": int(read_at)}
    db.set_meta(conn, "autodm_seen", every)
    conn.commit()


def ends_at(settings, job: dict, since: int | None, until=None, last_comment: int | None = None) -> int | None:
    """When it stops, as far as is known now: the hard end he wrote in vidur.yaml ("until"), else the quiet end, 24
    hours after the newest comment from someone else or after switch-on, whichever is later. (until: an end kept by
    the more-time buttons before 1.16.2; no longer used.)"""
    ends = [parse_until(job.get("until"), settings.tz)]
    if since:
        ends.append(max(int(since), int(last_comment or 0)) + int(quiet_hours(settings) * 3600))
    ends = [e for e in ends if e is not None]
    return min(ends) if ends else None


def end_of(settings, conn, name: str, job: dict) -> int | None:
    s = state(conn, name)
    return ends_at(settings, job, quiet_from(s), None, seen(conn, name).get("comment"))


def when(ts: int, tz) -> str:
    """A time like "Sat 5 Dec 9 AM" or "Sat 5 Dec 9:30 PM"."""
    d = dt.datetime.fromtimestamp(ts, tz)
    clock = f"{d.hour % 12 or 12}" + (f":{d.minute:02d}" if d.minute else "") + (" AM" if d.hour < 12 else " PM")
    return f"{d:%a} {d.day} {d:%b} {clock}"


# --- the account and the post --------------------------------------------------------------------------------

def account(settings, conn, home, job: dict, name: str) -> tuple[str, dict, str]:
    """(the account's slug, the saved account info, the pass) for the auto-DM."""
    if job.get("source") == "chat":                      # started from a link: the account that posted the reel
        slug = str(job.get("account") or "")
        info = instagram.accounts(conn).get(slug)
        token = connections.store(home).get(instagram._key(slug)) if info else None
        if not info or not token:
            raise Stop("signin", f"The Instagram account {slug} is not connected to Vidur")
        keys.hide(token)
        return slug, info, token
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
    m = re.search(r"instagram\.com/(?:[^/\s]+/)?(?:reels?|p|tv)/([A-Za-z0-9_-]+)", link or "")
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


# --- Instagram's limit: the pause and the hourly budget (the limit finder) ---------------------------------------

def pause_state(conn) -> dict:
    """{"until", "stops": [times of recent limits], "why", "budget", "budget_at"} (one for all auto-DMs: the limit
    is the app's). budget: the writes allowed an hour as of budget_at (its last change)."""
    got = db.get_meta(conn, "autodm_pause") or {}
    return got if isinstance(got, dict) else {}


def _recent_stops(conn, now: int) -> list[int]:
    return [int(t) for t in pause_state(conn).get("stops") or [] if now - int(t) < STOPS_HOURS * 3600]


def _level(conn, now: int, ceiling: int) -> int:
    """The limit finder's hourly budget now: the kept one, plus 10 for each full hour since its last change that had
    writes (and so no refusal, which would have changed it), at most the ceiling."""
    p = pause_state(conn)
    level = int(p.get("budget") or BUDGET_START)
    at = int(p.get("budget_at") or 0)
    full = (now - at) // 3600 if at else 0
    if full > 0:
        clean = conn.execute("SELECT COUNT(DISTINCT (sent_at - ?) / 3600) FROM autodm_sent WHERE writes > 0 AND "
                             "sent_at >= ? AND sent_at < ?", (at, at, at + full * 3600)).fetchone()[0]
        level += BUDGET_STEP * clean
    return max(BUDGET_FLOOR, min(level, ceiling))


def _budget_start(conn, now: int) -> None:
    """The limit finder starts counting clean hours from the first run."""
    p = pause_state(conn)
    if not p.get("budget_at"):
        db.set_meta(conn, "autodm_pause", {**p, "budget": int(p.get("budget") or BUDGET_START), "budget_at": now})
        conn.commit()


def pause(conn, now: int, wait: int, why: str, ceiling: int = TEXT_DEFAULTS["max_per_hour"]) -> int:
    """Instagram refused: no calls until the returned time (Meta's own wait, or 15, 30, 60, 120 minutes as the limit
    comes back), and the hourly budget halves (never below 3)."""
    stops = _recent_stops(conn, now) + [now]
    minutes = max(int(wait or 0), PAUSE_STEPS[min(len(stops), len(PAUSE_STEPS)) - 1])
    until = now + minutes * 60
    level = max(BUDGET_FLOOR, _level(conn, now, ceiling) // 2)
    db.set_meta(conn, "autodm_pause", {"until": until, "stops": stops, "why": cut(why, 300), "budget": level,
                                       "budget_at": now})
    conn.commit()
    return until


def paused_until(conn, now: int) -> int | None:
    until = int(pause_state(conn).get("until") or 0)
    return until if until > now else None


def hour_budget(job: dict, conn, now: int) -> int:
    """Writes (DMs, public replies, hides) allowed in an hour for all auto-DMs: the limit finder's budget, at most the
    auto-DM's max_per_hour (never below 3, unless max_per_hour itself is lower)."""
    cap = int(job.get("max_per_hour") or TEXT_DEFAULTS["max_per_hour"])
    return max(min(BUDGET_FLOOR, cap), min(cap, _level(conn, now, cap)))


def writes_last_hour(conn, now: int) -> int:
    """DMs, public replies and hides of every auto-DM in the last hour (the limit is the app's)."""
    return conn.execute("SELECT COALESCE(SUM(writes), 0) FROM autodm_sent WHERE sent_at > ?",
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


def _media_url(settings, user_id: str) -> str:
    return (f"{instagram.GRAPH}/{instagram.version(settings)}/{user_id}/media?"
            + urllib.parse.urlencode({"fields": "id,permalink,caption,timestamp", "limit": 50}))


def media(settings, conn, token: str, job: dict, name: str, user_id: str) -> tuple[str, str]:
    """(the post's id, its caption): kept with an auto-DM made in the chat; for one in vidur.yaml found from its link
    among the account's posts (or given as an id), and kept once found."""
    if job.get("source") == "chat" and job.get("media_id"):
        return str(job["media_id"]), str(job.get("caption") or "")
    post = str(job.get("post") or "").strip()
    if post.isdigit():
        return post, ""
    kept = _kept_media(conn)
    k = kept.get(name) or {}
    if k.get("post") == post and k.get("id") and k.get("full"):     # older entries kept only 80 characters: read again
        return k["id"], str(k.get("caption") or "")
    code = shortcode(post)
    if not code:
        raise Stop("setup", f"instagram.autodm.{name}.post '{cut(post, 80)}' is not a post link (like "
                            "https://www.instagram.com/reel/ABC123/).")
    for m in _pages(_media_url(settings, user_id), token):
        if shortcode(m.get("permalink") or "") == code:
            kept[name] = {"post": post, "id": m["id"], "permalink": m.get("permalink"),
                          "caption": str(m.get("caption") or "")[:CAPTION_MAX], "full": True}
            db.set_meta(conn, "autodm_media", kept)
            conn.commit()
            return m["id"], kept[name]["caption"]
    raise Stop("setup", f"No post with the code {code} on this Instagram account. Check the link and the account.")


def comments(settings, mid: str, token: str) -> list[dict]:
    """Every comment on the post and every reply under one, oldest first: {id, text, at, user_id, username,
    thread}. thread: the ids and @names (lower case) of everyone who replied under that comment, so a run can see
    that the owner (or Vidur for him) already answered it."""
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


# --- starting one from a reel's link, and his texts -----------------------------------------------------------------

def find_reel(settings, conn, home, link: str) -> dict:
    """The connected account that posted the reel: {"slug", "info", "id", "permalink", "caption"}. Raises LookupError
    with what to tell him when no account has it."""
    code = shortcode(link)
    every = instagram.accounts(conn)
    if not every:
        raise LookupError("No Instagram account is connected to Vidur yet. Connect one with "
                          "scripts/connect-instagram.sh <channel>, then send me the link again.")
    store = connections.store(home)
    looked, trouble = [], []
    for slug, info in every.items():
        token = store.get(instagram._key(slug))
        if not token or not (info or {}).get("user_id"):
            trouble.append(f"{slug} is not signed in")
            continue
        keys.hide(token)
        try:
            for m in _pages(_media_url(settings, info["user_id"]), token):
                if shortcode(m.get("permalink") or "") == code:
                    return {"slug": slug, "info": info, "id": str(m["id"]), "permalink": m.get("permalink") or link,
                            "caption": str(m.get("caption") or "")[:CAPTION_MAX]}
        except Stop as e:
            trouble.append(f"{slug}: {_explain(e, slug)}")
            continue
        except (instagram.InstagramError, net.NetError) as e:
            trouble.append(f"{slug}: reading its posts failed ({keys.scrub(e)})")
            continue
        looked.append(slug)
    text = f"I couldn't find the reel {code} on your connected Instagram accounts"
    text += f" ({', '.join(looked)})." if looked else "."
    if trouble:
        text += " " + "; ".join(trouble)[:600] + "."
    raise LookupError(text + " Check the link, and that the reel is on one of your accounts.")


def _new_name(settings, conn, want: str, code: str) -> str:
    """A free name: the topic word (like oracle), else the reel's code in small letters; -2, -3 … when taken."""
    def clean(s):
        return re.sub(r"[^a-z0-9-]+", "-", str(s or "").lower()).strip("-")[:30]
    base = clean(want)
    if not base or base in NOISE or base in ("all", "every", "everything") or base.isdigit():
        base = clean(code) or "reel"
    taken = set(jobs(settings, conn)) | {r[0] for r in conn.execute("SELECT DISTINCT job FROM autodm_sent") if r[0]}
    name, n = base, 2
    while name in taken:
        name = f"{base[:27]}-{n}"
        n += 1
    return name


def start_from_link(settings, conn, home, link: str, name: str = "", now: int | None = None, pool=None) -> dict:
    """Start an auto-DM on the reel behind a link (the chat tool, after its check that the link is in his message,
    and /autodm <link>). Returns {"text", "card" (a buttons.Card or None), "name", "said" (one short line)}."""
    now = int(now if now is not None else time.time())
    code = shortcode(link)
    if not code:
        text = "That isn't a reel link. Send me one like https://www.instagram.com/reel/ABC123/."
        return {"text": text, "card": None, "name": None, "said": text}
    old = by_link(settings, conn, link)
    if old:
        if state(conn, old).get("on"):
            said = f"'{old}' is already on for this reel."
            card = status_card(settings, conn, old, now, said + "\n\n")
            return {"text": card.plain(), "card": card, "name": old, "said": said}
        if jobs(settings, conn)[old]["source"] == "yaml":
            text = start(settings, conn, old, now)
            return {"text": text, "card": None, "name": old, "said": text.split("\n", 1)[0]}
        switch(conn, old, True, now)
        _forget_asked(conn, old)
        said = f"Started '{old}' again for this reel, with its texts."
        card = status_card(settings, conn, old, now, said + "\n\n")
        return {"text": card.plain(), "card": card, "name": old, "said": said}
    try:
        found = find_reel(settings, conn, home, link)
    except LookupError as e:
        return {"text": str(e), "card": None, "name": None, "said": str(e)}
    caption = found["caption"]
    try:
        sug = autodm_sort.suggest(settings, pool if pool is not None else keys.KeyPool.from_env(settings, conn), caption)
    except ai.AIError:
        sug = {}
    name = _new_name(settings, conn, name or sug.get("name") or "", code)
    d = defaults(settings)
    _save_job(conn, name, {
        "account": found["slug"], "post": found["permalink"], "media_id": found["id"], "caption": caption,
        "keyword": autodm_sort.keyword(caption), "message": "", "public_replies": [], "days": d["days"], "until": "",
        "texts": "waiting", "asked_at": now, "made_at": now,
        "suggested": {"message": sug.get("message", ""), "public_reply": sug.get("public_reply", "")}})
    every = _switches(conn)
    every.pop(name, None)                                 # a fresh window
    db.set_meta(conn, "autodm_switch", every)
    switch(conn, name, True, now)
    _forget_asked(conn, name)
    card = start_card(settings, conn, name)
    return {"text": card.plain(), "card": card, "name": name, "said": f"Started '{name}', waiting for your texts."}


def start_card(settings, conn, name: str):
    """The card he gets when one starts from a link: what was found, the suggested and default texts, the buttons."""
    from . import buttons
    job = jobs(settings, conn)[name]
    d = defaults(settings)
    sug = job.get("suggested") or {}
    info = instagram.accounts(conn).get(job["account"]) or {}
    end = end_of(settings, conn, name, job)
    lines = [f"Vidur · Instagram auto-DM '{name}' · ON, waiting for your texts",
             f"Account: {job['account']}" + (f" (@{info['username']})" if info.get("username") else ""),
             f"Reel: {job['post']}",
             "Keywords: " + (f"\"{job['keyword']}\" (from the caption), " if job.get("keyword") else "") + KEYWORD_NOTE,
             ""]
    if sug.get("message"):
        lines.append(f"Suggested DM: \"{sug['message']}\"")
    if sug.get("public_reply"):
        lines.append(f"Suggested public reply: \"{sug['public_reply']}\"")
    if LINK_SLOT in str(sug.get("message") or ""):
        lines.append(f"The caption has no link, so the suggested DM has {LINK_SLOT}: send me your link and I'll put "
                     "it in.")
    lines += [f"Default DM: \"{d['message']}\"", f"Default public reply: \"{d['public_reply']}\"", "",
              "Starts in 5 minutes with the default texts unless you choose. Or send me: DM: … and Reply: …"]
    if end:
        lines.append(f"It runs while people comment, and stops by itself after {quiet_hours(settings):g} hours with no "
                     "new comment.")
    lines.append("Abuse and other people's links get hidden, praise gets a thank-you, and questions get a short AI "
                 "reply from the caption.")
    row = ([("✅ Use suggested", f"vd:as:{name}")] if sug.get("message") or sug.get("public_reply") else [])
    row.append(("Use default", f"vd:ad:{name}"))
    return buttons.Card("\n".join(lines), [row, [("⏹ Stop", f"vd:ao:{name}")]])


def _texts_line(job: dict) -> str:
    return (f"DM: \"{job['message']}\"\nPublic reply: \"{job['public_replies'][0]}\"" if job.get("public_replies")
            else f"DM: \"{job['message']}\"")


def _chat_job(settings, conn, name: str) -> tuple[dict | None, str | None]:
    """(the auto-DM made in the chat, None) or (None, what to tell him)."""
    every = jobs(settings, conn)
    if name not in every:
        return None, (f"No auto-DM called '{cut(name, 40)}'." + (f" Yours: {names_line(settings, conn)}." if every else ""))
    if every[name]["source"] != "chat":
        return None, f"The texts of '{name}' are in {SETTINGS_FILE} (instagram.autodm.{name}). Change them there."
    return chat_jobs(conn)[name], None


def set_texts(settings, conn, name: str, dm: str = "", reply: str = "", link: str = "") -> str:
    """His own texts for an auto-DM made in the chat (the tool checks they are in his message): the DM, the public
    reply, or both. link: his link, put in place of "[your link]" (in his DM, else in the suggested DM, which is then
    used with the suggested reply). A text still holding "[your link]" is never used."""
    job, problem = _chat_job(settings, conn, name)
    if problem:
        return problem
    dm, reply, link = (re.sub(r"[ \t]+", " ", str(x or "")).strip() for x in (dm, reply, link))
    if link and not autodm_sort.links(link):
        return f"'{cut(link, 80)}' doesn't look like a link. Send it like https://example.com/guide."
    if not dm and not reply and not link:
        return "Send me the texts like this: DM: … and Reply: …"
    d = defaults(settings)
    sug = job.get("suggested") or {}
    waiting = job.get("texts") == "waiting"
    if link and not dm:                                   # his link for the suggested DM
        if LINK_SLOT not in str(sug.get("message") or "") and LINK_SLOT not in str(job.get("message") or ""):
            return (f"'{name}' has no {LINK_SLOT} to fill. Send me the whole DM with the link: DM: …")
        base = sug.get("message") if LINK_SLOT in str(sug.get("message") or "") else job.get("message")
        dm = str(base).replace(LINK_SLOT, link)
        reply = reply or sug.get("public_reply") or ""
    elif link:
        dm = dm.replace(LINK_SLOT, link)
    if LINK_SLOT in dm or LINK_SLOT in reply:
        return f"The DM still has {LINK_SLOT}. Send me your link and I'll put it in."
    if len(dm) > 1000:
        return "The DM can be 1000 characters at most."
    if len(reply) > 300:
        return "The public reply can be 300 characters at most."
    keep_dm = job.get("message") if not waiting and job.get("message") else d["message"]
    keep_reply = (job.get("public_replies") or [None])[0] if not waiting else None
    job["message"] = dm or keep_dm
    job["public_replies"] = [reply or keep_reply or d["public_reply"]]
    job["texts"], job["texts_from"] = "set", "his"
    _save_job(conn, name, job)
    return f"'{name}' now uses these texts:\n" + _texts_line(job)


def use_texts(settings, conn, name: str, which: str) -> str:
    """The suggested or the default texts for an auto-DM made in the chat (his button, or the defaults after 5
    minutes with no choice). The suggested DM is refused while it still holds "[your link]"."""
    job, problem = _chat_job(settings, conn, name)
    if problem:
        return problem
    d = defaults(settings)
    if which == "suggested":
        sug = job.get("suggested") or {}
        if LINK_SLOT in str(sug.get("message") or ""):
            raise ValueError(f"The suggested DM needs your link first: send it to me in the chat (like: link is "
                             f"https://…) and I'll put it in place of {LINK_SLOT}.")
        msg, rep = sug.get("message") or d["message"], sug.get("public_reply") or d["public_reply"]
    else:
        msg, rep = d["message"], d["public_reply"]
    job.update(message=msg, public_replies=[rep], texts="set", texts_from=which)
    _save_job(conn, name, job)
    return f"'{name}' uses the {'suggested' if which == 'suggested' else 'default'} texts:\n" + _texts_line(job)


def turn_on(settings, conn, name: str, now: int | None = None) -> tuple[str, bool]:
    """His ▶ Turn on again, the old more-time buttons and "keep the oracle auto DM on" in the chat (1.16.2): one that
    ended or was stopped is switched on again (the comments it missed, up to 7 days old, are answered on the next
    runs); one that is on stays on. (text, switched on now)."""
    now = int(now if now is not None else time.time())
    job = jobs(settings, conn).get(name)
    if job is None:
        return f"No auto-DM called '{name}' now. See /autodm", False
    rule = f"it stops by itself after {quiet_hours(settings):g} hours with no new comment"
    if state(conn, name).get("on"):
        return f"'{name}' is on: {rule}.", False
    missing = problems(job, name)
    if missing:
        return f"'{name}' can't start again yet: " + "; ".join(missing), False
    _forget_asked(conn, name)
    switch(conn, name, True, now)
    return (f"'{name}' is on again. It answers the comments it missed (up to 7 days old) within the next runs, and "
            f"{rule}."), True


def extend(settings, conn, name: str, hours: int = 0, now: int | None = None) -> tuple[str, int | None]:
    """The old more-time buttons (before 1.16.2): there is no set end now, so they switch an ended one on again.
    (text, its end as far as is known now, or None when nothing changed)."""
    text, on = turn_on(settings, conn, name, now)
    job = jobs(settings, conn).get(name)
    return text, (end_of(settings, conn, name, job) if on and job else None)


def extend_chat(settings, conn, word, hours=None, now: int | None = None) -> str:
    """His ask in the chat, like "keep the oracle auto DM one more day" or "turn the oracle auto DM on again" (1.9.0;
    since 1.16.2 there is no set end, so it switches one that ended or was stopped on again; since 17 Dec 2026 a running
    one gets a day more, as with ⏩ Keep on 1 more day). An empty or unknown name only asks which one."""
    every = jobs(settings, conn)
    name = find(settings, word, conn)
    if name is None:
        if not every:
            return "No auto-DM is set up yet.\n\n" + SET_UP
        words = [w for w in re.split(r"[\s'\"/]+", str(word or "").lower()) if w and w not in NOISE]
        return (f"Which one? Yours: {names_line(settings, conn)}." if not words
                else unknown(settings, conn, " ".join(words)))
    return keep_day(settings, conn, name, now)[0]


# --- the run ---------------------------------------------------------------------------------------------------

def _record(conn, c: dict, mid: str, name: str, state_: str, now: int, error: str | None = None,
            reply_id: str | None = None, tried: bool = False, label: str | None = None, actions: str | None = None,
            reply_text: str | None = None, ai_wrote: bool = False, writes: int = 0) -> None:
    conn.execute(
        "INSERT INTO autodm_sent (comment_id, media_id, job, user_id, username, text, commented_at, sent_at, ok, error, "
        "public_reply_id, state, tries, label, actions, reply_text, ai, writes) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (comment_id) DO "
        "UPDATE SET sent_at = excluded.sent_at, ok = excluded.ok, error = excluded.error, state = excluded.state, "
        "job = excluded.job, public_reply_id = COALESCE(excluded.public_reply_id, autodm_sent.public_reply_id), "
        "tries = autodm_sent.tries + excluded.tries, label = COALESCE(excluded.label, autodm_sent.label), "
        "actions = COALESCE(excluded.actions, autodm_sent.actions), "
        "reply_text = COALESCE(excluded.reply_text, autodm_sent.reply_text), ai = excluded.ai, "
        "writes = autodm_sent.writes + excluded.writes",
        (c["id"], mid, name, c["user_id"], c["username"], cut(c["text"], 300), c["at"], now,
         1 if state_ in ("sent", "replied", "hidden") else 0, error, reply_id, state_, 1 if tried else 0, label,
         actions, reply_text, 1 if ai_wrote else 0, writes))
    conn.commit()


def _who(c: dict) -> str | None:
    return c["user_id"] or (f"@{c['username']}" if c["username"] else None)


def _blank(note: str = "") -> dict:
    return {"sent": 0, "failed": 0, "skipped": 0, "hidden": 0, "replied": 0, "stopped": None, "note": note}


@instagram.metered
def run(settings, conn, home, now: int | None = None, sleep=time.sleep, clock=time.monotonic, pool=None) -> dict:
    """Work each auto-DM that is on. Returns {"jobs": {name: {"sent", "failed", "skipped", "hidden", "replied",
    "stopped": None or {"kind", "text"}, "note", "started" (only when the default texts were just used)}}, "note"}.
    An auto-DM past its end is switched off here. Nothing is sent when none is on, or another run is working.
    pool: the AI's key pool (made from the key file when needed)."""
    now = int(now if now is not None else time.time())
    out: dict = {"jobs": {}, "note": ""}
    ready = []
    for name, job in jobs(settings, conn).items():
        s = state(conn, name)
        if not s.get("on"):
            continue
        hard = parse_until(job.get("until"), settings.tz)
        if hard is not None and now >= hard:              # the end he wrote in vidur.yaml
            switch(conn, name, False, now, ended=hard)
            out["jobs"][name] = _blank("ended")
            continue
        look = seen(conn, name)
        quiet = ends_at(settings, {}, quiet_from(s), None, look.get("comment"))
        if quiet is not None and now >= quiet and int(look.get("read") or 0) >= quiet:   # a read saw the quiet hours
            switch(conn, name, False, now, ended=quiet)
            out["jobs"][name] = _blank("quiet")
            continue
        started = None
        if job.get("texts") == "waiting":                # his texts: no calls at all until he chooses or 5 minutes pass
            if now - int(job.get("asked_at") or 0) < WAIT_SECONDS:
                out["jobs"][name] = _blank("waiting for your texts")
                continue
            use_texts(settings, conn, name, "default")    # never the suggested DM: it may still hold "[your link]"
            job = jobs(settings, conn)[name]
            started = "defaults"
        missing = problems(job, name)
        if missing:
            where = "" if job.get("source") == "chat" else " in vidur.yaml"
            out["jobs"][name] = {**_blank(), "stopped": {
                "kind": "setup", "text": f"The auto-DM '{name}' needs " + "; ".join(missing) + where + "."}}
            continue
        ready.append((name, job, started))
    if not ready:
        out["note"] = out["note"] or ("nothing on" if not out["jobs"] else "")
        return out
    until = paused_until(conn, now)
    if until:                                          # Instagram's limit: no calls at all until the pause ends
        for name, _job, started in ready:
            out["jobs"][name] = {**_blank(f"paused until {when(until, settings.tz)} (Instagram's limit)"),
                                 **({"started": started} if started else {})}
        out["note"] = "paused"
        return out
    lock = _lock(home)
    if lock is False:
        out["note"] = "another run is working"
        return out
    try:
        _budget_start(conn, now)
        start = clock()
        for name, job, started in ready:
            if clock() - start > RUN_SECONDS:
                got = _blank("more next run")
            else:
                got = _run(settings, conn, home, now, sleep, clock, start, name, job, pool)
            if started:
                got["started"] = started
            out["jobs"][name] = got
            if got["stopped"] and got["stopped"]["kind"] == "rate":   # Instagram's limit counts for the whole app
                end = pause(conn, now, got["stopped"].get("wait", 0), got["stopped"]["text"],
                            int(job.get("max_per_hour") or TEXT_DEFAULTS["max_per_hour"]))
                got["stopped"]["until"] = end
                got["stopped"]["text"] += (f". Vidur makes no calls until {when(end, settings.tz)}, then carries on by "
                                           f"itself, with at most {hour_budget(job, conn, now)} writes (DMs, replies, "
                                           "hides) an hour for now")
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


def _ai_calls(settings, conn, name: str, now: int, add: int = 0) -> int:
    """The AI calls this auto-DM made today (his day); add counts more."""
    day = dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()
    got = db.get_meta(conn, "autodm_ai_calls") or {}
    got = got if isinstance(got, dict) else {}
    mine = got.get(name) if isinstance(got.get(name), dict) and got[name].get("day") == day else {"day": day, "n": 0}
    if add:
        mine = {"day": day, "n": int(mine["n"]) + add}
        got[name] = mine
        db.set_meta(conn, "autodm_ai_calls", got)
        conn.commit()
    return int(mine["n"])


def _web_notes(settings, conn, d: dict, caption: str, topic: str, batch: list[dict], now: int) -> dict[int, str]:
    """Web search results for the comments in this AI batch that ask a question or say something is wrong (at most
    WEB_PER_RUN a run and web_searches_per_day a day for all auto-DMs). By the comment's place in the batch. The
    search line: the topic word, the caption's first line and the comment, all public text."""
    cap = int(d.get("web_searches_per_day") or 0)
    if cap <= 0:
        return {}
    head = next((ln for ln in (caption or "").splitlines() if ln.strip()), "")[:100]
    out: dict[int, str] = {}
    tried = 0
    for i, cm in enumerate(batch):
        if tried >= WEB_PER_RUN:
            break
        if not autodm_sort.asks_facts(cm["text"]):
            continue
        tried += 1
        found, why = websearch.search(settings, conn, websearch.query_of(topic, head, cm["text"]), cap, now)
        if why in ("no key", "cap"):
            break
        if found:
            out[i] = websearch.notes(found)
    return out


def _waiting(conn, name: str, n: int | None = None) -> int:
    """Comments of this auto-DM still waiting (for the AI or for the hourly budget) at the end of the last run."""
    got = db.get_meta(conn, "autodm_waiting") or {}
    got = got if isinstance(got, dict) else {}
    if n is not None:
        got[name] = int(n)
        db.set_meta(conn, "autodm_waiting", got)
        conn.commit()
    return int(got.get(name) or 0)


GROUPS = ("hide", "wants_it", "ai", "praise")          # the order the writes go in


def _run(settings, conn, home, now, sleep, clock, start, name: str, job: dict, pool=None) -> dict:
    got = _blank()
    word = str(job.get("account") or "")
    pace = max(0.0, float(job.get("pace_seconds") or 0))
    budget = hour_budget(job, conn, now)
    room = budget - writes_last_hour(conn, now)
    if room <= 0:                                      # this hour's writes are used: no calls until there is room again
        got["note"] = "this hour's writes are used; more within the hour"
        return got
    most = min(int(job.get("max_per_run") or 1), room, -(-budget // RUNS_PER_HOUR))   # 20 an hour: 2 a run
    try:
        slug, info, token = account(settings, conn, home, job, name)
        mid, caption = media(settings, conn, token, job, name, info["user_id"])
        all_comments = comments(settings, mid, token)
        mine = {str(info.get("user_id") or ""), (info.get("username") or "").lower()} - {""}
        _note_seen(conn, name, max((int(c["at"]) for c in all_comments if c.get("at")
                                    and c["user_id"] not in mine and (c["username"] or "").lower() not in mine),
                                   default=None), now)
    except Stop as e:
        got["stopped"] = {"kind": e.kind, "text": "Reading the post's comments: " + _explain(e, word), "wait": e.wait}
        return got
    except (instagram.InstagramError, net.NetError) as e:
        got["stopped"] = {"kind": "read", "text": f"Reading the post's comments failed: {keys.scrub(e)}"[:300]}
        return got
    d = defaults(settings)
    message = str(job.get("message") or "").strip()
    replies = list(job.get("public_replies") or [])
    key = str(job.get("keyword") or "") or autodm_sort.keyword(caption)
    allowed = autodm_sort.allowed_links(caption, message, *replies, username=str(info.get("username") or ""))
    me = {str(info.get("user_id") or ""), (info.get("username") or "").lower()} - {""}
    rows = {r["comment_id"]: r for r in conn.execute("SELECT * FROM autodm_sent WHERE media_id = ?", (mid,))}
    done = {r["user_id"] or (f"@{r['username']}" if r["username"] else None)
            for r in rows.values() if r["state"] == "sent"} - {None}
    thanked = {r["user_id"] or (f"@{r['username']}" if r["username"] else None)
               for r in rows.values() if r["state"] == "replied" and r["label"] == "praise"} - {None}
    will: set = set()                                  # people this run means to DM
    plan: dict = {g: [] for g in GROUPS}
    later = []                                         # their second comments: settled once the DM went
    unknown = []

    def answered(cm):                                  # he (or Vidur for him) already replied under this comment
        return bool(me & set(cm.get("thread") or ()))

    def skip(cm, why, lab=None):
        _record(conn, cm, mid, name, "skipped", now, why, label=lab)
        got["skipped"] += 1

    def place(cm, lab, reply=None, ai_wrote=False, queued=False):
        """Put a sorted comment in its group, or settle it when nothing can go. queued: the AI sorted it earlier."""
        who = _who(cm)
        item = {"cm": cm, "label": lab, "reply": None, "ai": False, "queued": queued}
        if lab in ("abuse", "spam"):
            plan["hide"].append(item)
        elif lab == "wants_it":
            if who in done:
                skip(cm, "already sent to this person", lab)
            elif who and who in will:
                later.append((cm, lab))
            else:
                plan["wants_it"].append(item)
                if who:
                    will.add(who)
        elif lab == "praise":
            if answered(cm):
                skip(cm, "you had already replied under it, so no public reply", lab)
            elif who and who in thanked:
                skip(cm, "already thanked this person", lab)
            else:
                plan["praise"].append(item)
                if who:
                    thanked.add(who)
        elif answered(cm):
            skip(cm, "you had already replied under it, so no public reply", lab)
        else:
            plan["ai"].append({**item, "reply": reply, "ai": ai_wrote})

    for cm in all_comments:
        row = rows.get(cm["id"])
        if row is not None:
            if row["state"] == "queued":                # sorted by the AI on an earlier run: no need to ask again
                place(cm, row["label"] or "other", row["reply_text"], bool(row["ai"]), queued=True)
                continue
            if row["state"] in ("sent", "skipped", "hidden", "replied") or row["tries"] >= MAX_TRIES:
                continue
            if row["label"] in ("question", "other") and row["reply_text"]:   # a reply that failed: the same again
                place(cm, row["label"], row["reply_text"], bool(row["ai"]), queued=True)
                continue
        if cm["user_id"] in me or (cm["username"] or "").lower() in me:
            skip(cm, "your own comment")
            continue
        if cm["at"] is not None and now - cm["at"] > WINDOW_DAYS * DAY:
            skip(cm, "older than 7 days")
            continue
        lab, why = autodm_sort.sort(cm["text"], key, allowed)
        who = _who(cm)
        if lab == "hide":
            plan["hide"].append({"cm": cm, "label": "spam" if "link" in why else "abuse", "reply": None, "ai": False,
                                 "why": why})
        elif lab is not None:
            place(cm, lab)
        elif who and (who in done or who in will) and answered(cm):
            if who in done:                            # nothing could go: the DM went and no reply may go here
                skip(cm, "already sent to this person")
            else:
                later.append((cm, None))
        else:
            unknown.append(cm)

    # The free AI, for what code can't place: one batch a run, only while few of its earlier answers wait.
    waiting = 0
    if unknown:
        queued = sum(1 for g in plan.values() for it in g if it.get("queued"))
        cap = int(d.get("ai_calls_per_day") or 0)
        if queued >= autodm_sort.BATCH:
            waiting += len(unknown)
        elif _ai_calls(settings, conn, name, now) >= cap:
            got["note"] = "the AI's calls for today are used; the rest of the comments wait"
            waiting += len(unknown)
        else:
            batch = unknown[:autodm_sort.BATCH]
            waiting += len(unknown) - len(batch)
            _ai_calls(settings, conn, name, now, add=1)
            notes = _web_notes(settings, conn, d, caption, key or name, batch, now)
            try:
                answers = autodm_sort.ai_sort(settings, pool if pool is not None else
                                              keys.KeyPool.from_env(settings, conn), caption, message,
                                              [c["text"] for c in batch], notes)
            except ai.AIError as e:
                answers = [None] * len(batch)
                got["note"] = f"the AI didn't answer, so {len(batch)} comments wait ({keys.scrub(e)[:120]})"
            for cm, a in zip(batch, answers):
                if a is None:
                    waiting += 1
                    continue
                lab, text = a
                reply, ai_wrote = (autodm_sort.check(text, allowed) if lab in ("question", "other") else (None, False))
                _record(conn, cm, mid, name, "queued", now, label=lab, reply_text=reply, ai_wrote=ai_wrote)
                place(cm, lab, reply, ai_wrote)

    # The writes, in order: hides, the DMs (and their public replies), the AI replies, the thank-yous.
    order = [(g, it) for g in GROUPS for it in plan[g]]
    graph = f"{instagram.GRAPH}/{instagram.version(settings)}"
    turn = {lab: conn.execute("SELECT COUNT(*) FROM autodm_sent WHERE job = ? AND label = ? AND public_reply_id IS "
                              "NOT NULL", (name, lab)).fetchone()[0] for lab in ("wants_it", "praise")}
    writes = acted = 0
    left = len(order)
    for g, it in order:
        cm = it["cm"]
        if writes >= most or clock() - start > RUN_SECONDS:
            got["note"] = got["note"] or "more next run"
            break
        if instagram.calls_this_hour(conn, settings) >= instagram.GRAPH_HOUR_SAFE:   # Meta's budget counts reads too
            got["note"] = "Instagram's hourly budget is nearly used: more next hour"
            break
        if g in ("ai", "praise") and answered(cm):
            skip(cm, "you had already replied under it, so no public reply", it["label"])
            left -= 1
            continue
        if acted:
            sleep(pace)
        if not state(conn, name).get("on"):            # he switched it off while this run was going: stop at once
            got["note"] = "switched off"
            break
        acted += 1
        left -= 1
        try:
            if g == "hide":
                what = "Hiding a comment"
                writes += 1
                try:
                    _call("POST", f"{graph}/{cm['id']}", token, form={"hide": "true"})
                except (instagram.InstagramError, net.NetError) as e:
                    _record(conn, cm, mid, name, "failed", now, keys.scrub(e)[:300], tried=True, label=it["label"],
                            writes=1)
                    got["failed"] += 1
                    continue
                _record(conn, cm, mid, name, "hidden", now, it.get("why"), tried=True, label=it["label"],
                        actions="hide", writes=1)
                got["hidden"] += 1
                continue
            if g == "wants_it":
                what = "Sending a DM"
                writes += 1
                try:
                    _call("POST", f"{graph}/{info['user_id']}/messages", token,
                          payload={"recipient": {"comment_id": cm["id"]}, "message": {"text": message}})
                except (instagram.InstagramError, net.NetError) as e:
                    _record(conn, cm, mid, name, "failed", now, keys.scrub(e)[:300], tried=True, label=it["label"],
                            writes=1)
                    got["failed"] += 1
                    continue
                reply_id, note, text, did = None, None, None, 1
                if replies and answered(cm):          # he already answered under it: his reply stays the only one
                    note = "you had already replied under it, so no public reply"
                elif replies:
                    text = replies[turn["wants_it"] % len(replies)]
                    did = 2
                    writes += 1
                    try:
                        reply_id = str(_call("POST", f"{graph}/{cm['id']}/replies", token,
                                             form={"message": text}).get("id") or "") or None
                        turn["wants_it"] += 1
                    except Stop as e:                  # the DM went: keep it, then stop for the limit
                        _record(conn, cm, mid, name, "sent", now, f"the DM went; the public reply failed: {e}"[:300],
                                tried=True, label=it["label"], actions="dm", writes=did)
                        got["sent"] += 1
                        got["stopped"] = {"kind": e.kind, "text": "Replying under a comment: " + _explain(e, word),
                                          "wait": e.wait}
                        return got
                    except (instagram.InstagramError, net.NetError) as e:
                        note = f"the DM went; the public reply failed: {keys.scrub(e)}"[:300]
                _record(conn, cm, mid, name, "sent", now, note, reply_id, tried=True, label=it["label"],
                        actions="dm,reply" if reply_id else "dm", reply_text=text if reply_id else None, writes=did)
                if _who(cm):
                    done.add(_who(cm))
                got["sent"] += 1
                if reply_id:
                    got["replied"] += 1
                continue
            what = "Replying under a comment"
            if g == "praise":
                text = d["thanks"][turn["praise"] % len(d["thanks"])] + DM_MORE
                ai_wrote = False
            else:
                text = it["reply"] or autodm_sort.FALLBACK
                ai_wrote = bool(it["ai"])
            writes += 1
            try:
                reply_id = str(_call("POST", f"{graph}/{cm['id']}/replies", token,
                                     form={"message": text}).get("id") or "") or None
            except (instagram.InstagramError, net.NetError) as e:
                _record(conn, cm, mid, name, "failed", now, keys.scrub(e)[:300], tried=True, label=it["label"],
                        reply_text=text, ai_wrote=ai_wrote, writes=1)
                got["failed"] += 1
                continue
            if g == "praise":
                turn["praise"] += 1
            _record(conn, cm, mid, name, "replied", now, None, reply_id, tried=True, label=it["label"],
                    actions="reply", reply_text=text, ai_wrote=ai_wrote, writes=1)
            got["replied"] += 1
        except Stop as e:                              # nothing is marked: the comment is tried again next time
            got["stopped"] = {"kind": e.kind, "text": f"{what}: " + _explain(e, word), "wait": e.wait}
            _waiting(conn, name, left + 1 + waiting)
            return got
    for cm, lab in later:                              # a second comment from someone who got the DM in this run
        if _who(cm) in done:
            skip(cm, "already sent to this person", lab)
        else:
            waiting += 1
    _waiting(conn, name, max(0, left) + waiting)
    return got


def _explain(e: Stop, word: str) -> str:
    if e.kind in ("signin", "permission"):
        head = f"Instagram refused the auto-DM ({e})" if str(e).startswith("Instagram said") else str(e)
        return f"{head}. To fix it: {SIGN_IN.format(account=word or '<channel>')}."
    return str(e)


# --- what the job tells him after a run: the default texts used, the "keep it going?" card, the end ----------------

def _forget_asked(conn, name: str) -> None:
    got = db.get_meta(conn, "autodm_extend_asked") or {}
    if isinstance(got, dict) and name in got:
        got.pop(name)
        db.set_meta(conn, "autodm_extend_asked", got)
        conn.commit()


def notices(settings, conn, got: dict, now: int | None = None) -> list:
    """The messages a run leaves for him (buttons.Card each; the job delivers them): the default texts just started;
    WARN_HOURS before a quiet day would stop one (10 PM the evening before when that is at night), a warning with ⏩ Keep on 1 more day and Let it go off, once per end
    time; and one line when one stopped by itself, with ▶ Turn on again. The warning and the stop are decisions, so
    they go to his alerts bot first (alert=True; his words, 17 Dec 2026: "when it going to off, give me a message on
    Vidur alerts as well, so I can, if I want, I can just say no, make it for another day")."""
    from . import buttons
    now = int(now if now is not None else time.time())
    out = []
    every = jobs(settings, conn)
    asked = db.get_meta(conn, "autodm_extend_asked") or {}
    asked = asked if isinstance(asked, dict) else {}
    for name, job in every.items():
        s = state(conn, name)
        if not s.get("on"):
            continue
        look = seen(conn, name)
        quiet = ends_at(settings, {}, quiet_from(s), None, look.get("comment"))
        if quiet is None or not (warn_at(settings, quiet) <= now < quiet) or asked.get(name) == quiet:
            continue
        hard = parse_until(job.get("until"), settings.tz)
        if hard is not None and hard <= quiet:
            continue                                     # the end he wrote in vidur.yaml comes first
        asked[name] = quiet
        newest = (f"newest comment: {when(int(look['comment']), settings.tz)}" if look.get("comment")
                  else "no comment since it was switched on")
        out.append(buttons.Card(
            f"Vidur · Instagram auto-DM '{name}' goes off at {when(quiet, settings.tz)} if nobody comments before "
            f"then ({newest}). It stops after {quiet_hours(settings):g} hours with no new comment.",
            [[("⏩ Keep on 1 more day", f"vd:ak:{name}"), ("Let it go off", f"vd:al:{name}")],
             [(f"Details {name}", f"vd:ai:{name}")]], alert=True))
    if out:
        db.set_meta(conn, "autodm_extend_asked", asked)
        conn.commit()
    for name, r in (got.get("jobs") or {}).items():
        job = every.get(name)
        if r.get("started") == "defaults" and job:
            out.append(buttons.Card(
                f"Vidur · Instagram auto-DM: Started '{name}' with the default texts (no choice came in 5 minutes).\n"
                + _texts_line(job) + f"\nChange them: send me DM: … and Reply: … · stop it: /autodm {name} off"))
        if r.get("note") in ("ended", "quiet"):
            n = counts(conn, name=name)
            why = (f"no new comment for {quiet_hours(settings):g} hours" if r["note"] == "quiet"
                   else "the end time in vidur.yaml came")
            out.append(buttons.Card(f"Vidur · Instagram auto-DM '{name}' stopped: {why}. So far: {n['sent']} DMs, "
                                    f"{n['public']} public replies, {n['hidden']} hidden.",
                                    [[("▶ Turn on again", f"vd:ar:{name}"), (f"Details {name}", f"vd:ai:{name}")]],
                                    alert=True))
    return out


# --- his buttons -------------------------------------------------------------------------------------------------

def tap(settings, conn, what: str, name: str, extra: str = "", now: int | None = None):
    """One of his taps on an auto-DM card (buttons.tap sends these here; only the owner's taps count):
    as / ad use the suggested / default texts, ao stop, ar turn on again (and ae, the old more-time buttons), ak keep
    on 1 more day and al let it go off (the warning before a quiet day stops it, 17 Dec 2026), ai details."""
    from . import buttons
    now = int(now if now is not None else time.time())
    every = jobs(settings, conn)
    if name not in every:
        return buttons.Reply(f"No auto-DM called '{name}' now. See /autodm", alert=True)
    job = every[name]
    if what in ("as", "ad"):
        try:
            text = use_texts(settings, conn, name, "suggested" if what == "as" else "default")
        except ValueError as e:
            return buttons.Reply(str(e)[:200], alert=True)
        if every[name]["source"] != "chat":
            return buttons.Reply(text[:200], alert=True)
        done = "✅ Suggested texts in use" if what == "as" else "✅ Default texts in use"
        return buttons.Reply(f"'{name}' uses the {'suggested' if what == 'as' else 'default'} texts.",
                             row=[(done, buttons.OK)], send=[buttons.Card(text)])
    if what == "ao":
        was = state(conn, name).get("on")
        stop(settings, conn, name, now)
        return buttons.Reply(f"'{name}' stopped: no more DMs or replies go out." if was else f"'{name}' was already off.",
                             row=[(f"⏹ '{name}' stopped", buttons.OK), (f"Details {name}", f"vd:ai:{name}")])
    if what in ("ar", "ae"):      # ▶ Turn on again (1.16.2), and the old +12 hours / +1 day / +2 days buttons
        text, on = turn_on(settings, conn, name, now)
        if not on:
            return buttons.Reply(text[:200], alert=True)
        return buttons.Reply(text, row=[(f"✅ '{name}' is on", buttons.OK), (f"Details {name}", f"vd:ai:{name}")])
    if what == "ak":              # ⏩ Keep on 1 more day (17 Dec 2026)
        text, done = keep_day(settings, conn, name, now)
        if not done:
            return buttons.Reply(text[:200], alert=True)
        return buttons.Reply(text, row=[(f"✅ '{name}' on for another day", buttons.OK),
                                        (f"Details {name}", f"vd:ai:{name}")])
    if what == "al":              # Let it go off (and the old Let it end button): it stops by itself
        on = bool(state(conn, name).get("on"))
        end = end_of(settings, conn, name, job) if on else None
        said = ((f"goes off at {when(end, settings.tz)} unless someone comments before" if end else
                 f"stops by itself after {quiet_hours(settings):g} hours with no new comment") if on else "is off")
        more = [] if on else [("▶ Turn on again", f"vd:ar:{name}")]
        return buttons.Reply(f"OK, '{name}' {said}.", row=more + [("OK", buttons.OK)])
    if what == "ai":
        return buttons.Reply(send=[status_card(settings, conn, name, now)])
    return buttons.Reply("This button is old. Use /autodm instead.", alert=True)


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
    """sent (DMs), failed, skipped, hidden, replied (public replies alone), queued (sorted by the AI, not yet done),
    public (every public reply), ai (public replies the AI wrote), thanks (thank-yous)."""
    out = {"sent": 0, "failed": 0, "skipped": 0, "hidden": 0, "replied": 0, "queued": 0, "public": 0, "ai": 0,
           "thanks": 0}
    where, args = "WHERE sent_at >= ?", [since]
    if name is not None:
        where += " AND job = ?"
        args.append(name)
    for r in conn.execute(f"SELECT state, COUNT(*) FROM autodm_sent {where} GROUP BY state", args):
        out[r[0]] = r[1]
    r = conn.execute(f"SELECT COUNT(*), COALESCE(SUM(ai), 0), COALESCE(SUM(label = 'praise'), 0) FROM autodm_sent "
                     f"{where} AND public_reply_id IS NOT NULL", args).fetchone()
    out["public"], out["ai"], out["thanks"] = r[0], r[1], r[2]
    return out


def _last_ai(conn, name: str, since: int = 0) -> list[str]:
    rows = conn.execute("SELECT username, text, reply_text FROM autodm_sent WHERE job = ? AND ai = 1 AND public_reply_id "
                        "IS NOT NULL AND sent_at >= ? ORDER BY sent_at DESC, rowid DESC LIMIT 3", (name, since))
    return [f"- @{r['username'] or '?'}: \"{cut(r['text'], 80)}\" → \"{cut(r['reply_text'], 200)}\"" for r in rows]


def _end_text(settings, job: dict, s: dict, now: int, conn=None, name: str = "") -> str:
    if not s.get("on"):
        return f"ended {when(s['ended'], settings.tz)}, now off" if s.get("ended") else "off"
    hard = parse_until(job.get("until"), settings.tz)
    look = seen(conn, name) if conn is not None else {}
    quiet = ends_at(settings, {}, quiet_from(s), None, look.get("comment"))
    text = f"on while people comment: it stops after {quiet_hours(settings):g} hours with no new comment"
    if look.get("comment"):
        text += f" (newest comment {when(int(look['comment']), settings.tz)}"
        text += f", so not before {when(quiet, settings.tz)})" if quiet else ")"
    elif quiet:
        text += f" (not before {when(quiet, settings.tz)})"
    if hard:
        text += f"; ends {when(hard, settings.tz)} at the latest (vidur.yaml)"
    return text


def _switch_line(name: str) -> str:
    return f"Switch: /autodm {name} on · /autodm {name} off (or say \"{label(name)} auto DM off\")"


def _counts_lines(conn, name: str, n: dict) -> list[str]:
    return [f"Sent: {n['sent']} · failed: {n['failed']} · skipped: {n['skipped']} (older than 7 days, your own, or a "
            "second comment from the same person)",
            f"Public replies: {n['public']} (AI: {n['ai']} · thank-yous: {n['thanks']}) · hidden: {n['hidden']} · "
            f"waiting: {_waiting(conn, name)}"]


def status(settings, conn, name: str, now: int | None = None) -> str:
    """One auto-DM: its post, state, keyword, texts, counts per kind, the hourly budget, the pause, the last stop and
    the last AI replies."""
    now = int(now if now is not None else time.time())
    job = jobs(settings, conn).get(name) or _fill({}, defaults(settings), "yaml")
    s = state(conn, name)
    missing = problems(job, name)
    out = [f"Vidur · Instagram auto-DM '{name}' · " + ("ON" if s.get("on") else "OFF")]
    if missing:
        out += ["", f"Not set up yet. It needs, in {SETTINGS_FILE}:"]
        out += [f"- {m}" for m in missing]
    else:
        kept = _kept_media(conn).get(name) or {}
        same = kept.get("post") == str(job.get("post") or "").strip()
        link = kept.get("permalink") if same else None
        out.append(f"Post: {link or job.get('post')} (account: {job.get('account')})")
        out.append(f"State: {_end_text(settings, job, s, now, conn, name)}")
        key = job.get("keyword") or autodm_sort.keyword(job.get("caption") or (kept.get("caption") if same else "")
                                                        or "")
        out.append("Keyword: " + (f"\"{key}\"" if key else "none in the caption") + f", plus {KEYWORD_NOTE}")
        if job.get("texts") == "waiting":
            out.append("Texts: waiting for your choice; the default texts start "
                       f"{when(int(job.get('asked_at') or now) + WAIT_SECONDS, settings.tz)}")
        else:
            out.append(f"The DM: \"{cut(str(job.get('message')), 300)}\"")
            if job.get("public_replies"):
                out.append("Public reply under each comment that asks: "
                           + " · ".join(f"\"{cut(r, 150)}\"" for r in job["public_replies"]))
    out += [""] + _counts_lines(conn, name, counts(conn, name=name))
    errors = conn.execute("SELECT username, error FROM autodm_sent WHERE job = ? AND state = 'failed' AND error IS NOT "
                          "NULL ORDER BY sent_at DESC LIMIT 3", (name,)).fetchall()
    if errors:
        out += ["", "Last errors:"] + [f"- @{r['username'] or '?'}: {cut(r['error'], 150)}" for r in errors]
    if s.get("on") and not missing:
        until = paused_until(conn, now)
        if until:
            out += ["", f"Paused by Instagram's limit until {when(until, settings.tz)}: no calls until then, then it "
                        "carries on by itself."]
        cap = int(job.get("max_per_hour") or TEXT_DEFAULTS["max_per_hour"])
        out.append(f"Writes in the last hour (DMs, public replies and hides, all auto-DMs): {writes_last_hour(conn, now)} "
                   f"of {hour_budget(job, conn, now)} allowed. Vidur finds Instagram's limit by itself: 10 more after "
                   f"each clean hour, up to {cap}, and half when Instagram refuses.")
        searches = int(defaults(settings).get("web_searches_per_day") or 0)
        out.append(f"Web searches today (for questions, all auto-DMs): {websearch.used_today(settings, conn, now)} of "
                   f"{searches}" + ("" if websearch.key(settings) else " (no TAVILY_API_KEY: answers from the "
                                                                          "caption only)") + ".")
    told = last_stop(conn, name)
    if told and s.get("on"):
        out += ["", f"Last stop ({when(int(told.get('at') or now), settings.tz)}): {cut(told.get('text') or '', 400)}"]
    lines = _last_ai(conn, name)
    if lines:
        out += ["", "Last AI replies:"] + lines
    out += ["", _switch_line(name)]
    return "\n".join(out)


def status_card(settings, conn, name: str, now: int | None = None, head: str = ""):
    """One auto-DM's status with a Stop button while it is on (head: a line to put first)."""
    from . import buttons
    on = state(conn, name).get("on")
    return buttons.Card(head + status(settings, conn, name, now), [[("⏹ Stop", f"vd:ao:{name}")]] if on else [])


def overview(settings, conn, now: int | None = None) -> str:
    """Every auto-DM's status, or how to set one up."""
    every = jobs(settings, conn)
    if not every:
        return "Vidur · Instagram auto-DM · none set up yet\n\n" + SET_UP
    return "\n\n".join(status(settings, conn, name, now) for name in every)


def overview_card(settings, conn, now: int | None = None):
    """The /autodm list, with [Stop <name>] (when on) and [Details <name>] for each."""
    from . import buttons
    rows = []
    for name in jobs(settings, conn):
        row = [(f"⏹ Stop {name}", f"vd:ao:{name}")] if state(conn, name).get("on") else []
        rows.append(row + [(f"Details {name}", f"vd:ai:{name}")])
    return buttons.Card(overview(settings, conn, now), rows)


def names_line(settings, conn) -> str:
    return ", ".join(f"{n} ({'ON' if state(conn, n).get('on') else 'OFF'})" for n in jobs(settings, conn))


def which_one(settings, conn, action: str) -> str:
    """He said on or off without a name: never guess, even with one auto-DM."""
    every = jobs(settings, conn)
    if not every:
        return "No auto-DM is set up yet.\n\n" + SET_UP
    return "Which one? " + " · ".join(f"/autodm {n} {action}" for n in every) + f"\n(Yours: {names_line(settings, conn)}.)"


def unknown(settings, conn, word: str) -> str:
    every = jobs(settings, conn)
    if not every:
        return f"No auto-DM called '{cut(word, 40)}': none is set up yet.\n\n" + SET_UP
    return f"No auto-DM called '{cut(word, 40)}'. Yours: {names_line(settings, conn)}."


def start(settings, conn, name: str, now: int | None = None) -> str:
    """His /autodm NAME on."""
    now = int(now if now is not None else time.time())
    job = jobs(settings, conn)[name]
    missing = problems(job, name)
    if missing:
        return (f"The auto-DM '{name}' can't start yet. It needs, in {SETTINGS_FILE}:\n"
                + "\n".join(f"- {m}" for m in missing))
    if not state(conn, name).get("on"):
        _forget_asked(conn, name)
    switch(conn, name, True, now)
    return (f"Switched on '{name}': every new commenter on its post is answered within about 5 minutes.\n\n"
            + status(settings, conn, name, now))


def stop(settings, conn, word, now: int | None = None) -> str:
    """Switch one auto-DM off by its name or its reel's link, or every one with "all". Used by /autodm NAME off, the
    buttons and the chat AI's stop tool. An empty or unknown name only asks which one."""
    now = int(now if now is not None else time.time())
    every = jobs(settings, conn)
    if shortcode(str(word or "")):
        name = by_link(settings, conn, str(word))
        if name is None:
            return "No auto-DM is set for that reel." + (f" Yours: {names_line(settings, conn)}." if every else "")
    else:
        words = [w for w in re.split(r"[\s'\"/]+", str(word or "").lower()) if w and w not in NOISE]
        if words in (["all"], ["every"], ["everything"]):
            was_on = [n for n in every if state(conn, n).get("on")]
            for n in was_on:
                switch(conn, n, False, now)
            if not was_on:
                return "No auto-DM was on." + (f" Yours: {names_line(settings, conn)}." if every else "")
            return "Switched off: " + ", ".join(f"'{n}'" for n in was_on) + ". No more DMs go out."
        name = find(settings, word, conn)
        if name is None:
            return which_one(settings, conn, "off") if not words else unknown(settings, conn, " ".join(words))
    was = state(conn, name).get("on")
    switch(conn, name, False, now)
    head = (f"Switched off '{name}': no more DMs go out for it." if was else f"'{name}' was already off.")
    return head + "\n\n" + status(settings, conn, name, now)


def brief_line(settings, conn, now: int) -> str | None:
    """For the 7 AM brief, per auto-DM with anything done in the last 24 hours: counts per kind, its state, the hourly
    budget, the pause and the last stop. (The last AI replies are only in /autodm NAME: his word, 6 Dec 2026, "they
    are just replies, not something I need to know".)"""
    lines = []
    for name, job in jobs(settings, conn).items():
        n = counts(conn, now - DAY, name)
        if not any(n[k] for k in ("sent", "failed", "hidden", "public")):
            continue
        s = state(conn, name)
        line = (f"Instagram auto-DM '{name}': {n['sent']} DMs, {n['public']} public replies ({n['ai']} by the AI, "
                f"{n['thanks']} thank-yous), {n['hidden']} hidden, {_waiting(conn, name)} waiting, {n['failed']} failed "
                f"({_end_text(settings, job, s, now, conn, name)}).")
        if s.get("on"):
            line += f" Writes allowed an hour now: {hour_budget(job, conn, now)}."
            until = paused_until(conn, now)
            if until:
                line += f" Paused by Instagram's limit until {when(until, settings.tz)}."
            told = last_stop(conn, name)
            if told:
                line += f" Last stop: {cut(told.get('text') or '', 160)}"
        lines.append(line)
    return "\n".join(lines) or None
