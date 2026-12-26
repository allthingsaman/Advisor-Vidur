"""Drafts: posts Vidur prepared, waiting for the owner. For his Telegram channel, his LinkedIn profile, and his
Instagram accounts (made by publish/igpost.py: timed for their slot and previewed on Telegram an hour before; with no
Skip they go out then, his word of 5 Dec 2026).

The rule that keeps the owner in charge: a draft goes out only through /post, which is code, and only
exactly as it was last shown to him. Showing a draft records a fingerprint of its text; /post refuses
when the text no longer matches it. The one change a draft takes is his answer to a [gap?] the writer left for him
(/fill, writer.fill, 1.1.1): the new text is shown to him again before it can go out.

Gaps (his word, 5 Dec 2026): a gap he didn't answer never goes out. Posting leaves out a line that is only a gap, and
the sentence a gap sits in (without_gaps); the draft keeps the text that went out.

"/post 7 5pm" keeps the same rule: the fingerprint is checked when he gives the time and again when it goes out,
and the timed job "vidur-publish" posts it at that time. /skip 7 still drops it until then.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import time
from pathlib import Path

from .. import db, instagram
from . import telegram

STATES = ("new", "shown", "scheduled", "posted", "skipped", "failed")
LIMITS = {"telegram": telegram.LIMIT, "linkedin": 3000, "instagram": 2200}
WHERE = {"telegram": "Telegram channel", "linkedin": "LinkedIn, your profile", "instagram": "Instagram"}
PLACE = {"telegram": "Telegram", "linkedin": "LinkedIn", "instagram": "Instagram"}
RESULT_WORDS = (("views", ("view", "impression")), ("likes", ("like", "reaction")), ("comments", ("comment",)),
                ("reposts", ("repost", "share")), ("follows", ("follower", "follow")))


GAP = re.compile(r"\[[^\]\n]{2,40}\?\]")         # what the writer leaves for him: [what was hard?], [number?]
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|(?<=\?\])\s+(?=[A-Z])")    # "[gap?] Then …" starts a new one


class DraftError(Exception):
    """The command can't be done. The message says why, in plain words."""


def gaps(text: str) -> list[str]:
    """The [gap?]s left in a text, each once, in order."""
    return list(dict.fromkeys(GAP.findall(text or "")))


def without_gaps(text: str) -> tuple[str, list[str]]:
    """The text as it may go out: a line that is only a gap is left out, and so is the sentence a gap sits in.
    Returns (the text, the gaps left out)."""
    found = gaps(text)
    if not found:
        return text, []
    out = []
    for line in (text or "").splitlines():
        if not GAP.search(line):
            out.append(line)
            continue
        if not re.search(r"\w", GAP.sub("", line)):
            continue                                       # "[what was hard?]", "→ [number?]": the whole line goes
        indent = line[:len(line) - len(line.lstrip())]
        kept = [s for s in SENTENCE_END.split(line.strip()) if s and not GAP.search(s)]
        if kept and re.search(r"\w", " ".join(kept)):
            out.append(indent + " ".join(kept))
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return cleaned, found


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def signed(text: str, signature: str) -> str:
    """The text with the signature as its last line (once: a text that already ends with it stays as it is)."""
    text, signature = (text or "").strip(), (signature or "").strip()
    return text if not signature or text.endswith(signature) else f"{text}\n\n{signature}"


def add(conn, text: str, made_by: str, target: str = "telegram", now: int | None = None, image: str | None = None,
        source: str | None = None, checks: list[str] | None = None, signature: str = "") -> int:
    """Save a draft. `signature` (settings.signature: a post Vidur wrote himself) becomes its last line."""
    text = (text or "").strip()
    if not text:
        raise DraftError("A draft needs some text.")
    text = signed(text, signature)
    if target not in LIMITS:
        raise DraftError(f"'{target}' is not a place Vidur posts to (telegram, linkedin, instagram).")
    if len(text) > LIMITS[target]:
        raise DraftError(f"The draft is {len(text):,} characters; a {WHERE[target]} post takes {LIMITS[target]:,} at most.")
    cur = conn.execute("INSERT INTO drafts (target, text, made_by, created_at, image, source, checks) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (target, text, made_by, int(now or time.time()), image, source,
                        json.dumps(checks) if checks else None))
    conn.commit()
    return cur.lastrowid


def get(conn, draft_id) -> dict:
    try:
        n = int(str(draft_id).strip().lstrip("#"))
    except ValueError:
        raise DraftError(f"'{draft_id}' is not a draft number. See /drafts.") from None
    row = conn.execute("SELECT * FROM drafts WHERE id = ?", (n,)).fetchone()
    if row is None:
        raise DraftError(f"There is no draft #{n}. See /drafts.")
    return dict(row)


def show(conn, draft_id, now: int | None = None) -> str:
    """The draft exactly as it would go out, framed; records that the owner has now seen this text."""
    d = get(conn, draft_id)
    if d["state"] in ("new", "shown"):
        conn.execute("UPDATE drafts SET state = 'shown', shown_hash = ?, shown_at = ? WHERE id = ?",
                     (_hash(d["text"]), int(now or time.time()), d["id"]))
        conn.commit()
    elif d["state"] == "scheduled":                       # a timed draft he filled in and sees again keeps its time
        conn.execute("UPDATE drafts SET shown_hash = ?, shown_at = ? WHERE id = ?",
                     (_hash(d["text"]), int(now or time.time()), d["id"]))
        conn.commit()
    return framed(d)


def _when(ts: int, tz) -> str:
    d = dt.datetime.fromtimestamp(ts, tz)
    return f"{d:%a} {d.day} {d:%b}, {d.strftime('%I:%M %p').lstrip('0')}"


def framed(d: dict, channel_name: str = "", tz=None) -> str:
    target = d.get("target") or "telegram"
    where = f"Telegram: {channel_name}" if target == "telegram" and channel_name else WHERE.get(target, target)
    if target == "instagram" and d.get("account"):
        where = f"Instagram: {d['account']}"
    when = _when(d["scheduled_at"], tz) if d.get("scheduled_at") and tz else "the time you gave"
    status = {"new": "", "shown": "", "posted": f"\nAlready posted: {d.get('post_ref') or 'yes'}",
              "scheduled": f"\nGoes out on {when}. Cancel: /skip {d['id']}",
              "skipped": "\nDropped with /skip.", "failed": f"\nThe last try failed: {d.get('error')}"}[d["state"]]
    tail = ""
    if d["state"] in ("new", "shown", "failed"):
        tail = f"\n\nPost it: /post {d['id']}" + (f" (or /post {d['id']} 5pm)" if target == "linkedin" else "") \
               + f"    Drop it: /skip {d['id']}"
    extra = []
    if target == "linkedin":
        extra.append(f"Picture: {Path(d['image']).name} (sent below; /photo {d['id']} swaps it for your screenshot)"
                     if d.get("image") else f"No picture yet: send a screenshot, then /photo {d['id']}")
        checks = [c for c in (json.loads(d["checks"]) if d.get("checks") else []) if "gap(s) for you to fill" not in c]
        if checks:
            extra.append("Check before posting: " + "; ".join(checks))
        extra.append(f"{len(d['text']):,} characters.")
    if target == "instagram":
        extra.append(f"Picture: {Path(d['image']).name} (sent below)" if d.get("image") else "No picture")
    left = gaps(d["text"]) if d["state"] in ("new", "shown", "failed", "scheduled") else []
    if left:
        extra.append(f"Gap{'s' if len(left) > 1 else ''} for you: {', '.join(left)}. Answer with /fill {d['id']} "
                     f"<your words> (or just tell me in the chat) and I rewrite it. Post without answering and "
                     f"{'they are' if len(left) > 1 else 'it is'} left out.")
    more = ("\n\n" + "\n".join(extra)) if extra else ""
    return f"Draft #{d['id']} ({where}), exactly as it will go out:\n\n{d['text']}{more}{tail}{status}"


def mark_shown(conn, draft_id, now: int | None = None) -> None:
    """For code that shows the text itself (the morning brief prints the draft whole)."""
    d = get(conn, draft_id)
    conn.execute("UPDATE drafts SET state = 'shown', shown_hash = ?, shown_at = ? WHERE id = ? AND state IN "
                 "('new', 'shown')", (_hash(d["text"]), int(now or time.time()), d["id"]))
    conn.commit()


def media_line(home, d: dict) -> str:
    """A "MEDIA:<path>" line that makes Hermes send the draft's picture with the reply (on the server the picture is
    copied to Hermes' documents folder first, the one place a reply's file can be sent from)."""
    if not d.get("image") or not Path(d["image"]).is_file():
        return ""
    return media_path_line(home, d["image"])


def media_path_line(home, path: str) -> str:
    """The "MEDIA:<path>" line for one picture (media_line), e.g. a carousel's other slides (1.11.0)."""
    src = Path(path)
    if not src.is_file():
        return ""
    hermes = Path(home).parent if home else None
    if hermes is not None and hermes.name == ".hermes":
        docs = hermes / "cache" / "documents"
        docs.mkdir(parents=True, exist_ok=True)
        src = Path(shutil.copy2(src, docs / src.name))
    return f"\nMEDIA:{src}"


def parse_when(text: str, now: int, tz) -> int | None:
    """ "5pm", "5:30pm", "17:30", "kal 10am", "tomorrow 10am" -> a time ahead. A time already gone today means tomorrow."""
    t = " ".join(text.lower().split())
    tomorrow = bool(re.match(r"^(kal|tomorrow)\b", t))
    t = re.sub(r"^(kal|tomorrow)\s*", "", t)
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59 or (ap is None and m.group(2) is None):
        return None                               # a bare "5" is unclear: 5 AM or 5 PM?
    today = dt.datetime.fromtimestamp(now, tz).date()
    day = today + dt.timedelta(days=1 if tomorrow else 0)
    ts = int(dt.datetime.combine(day, dt.time(h, mi), tz).timestamp())
    if ts <= now and not tomorrow:
        ts += 86400
    return ts


def _check_seen(d: dict) -> None:
    if d["state"] == "posted":
        raise DraftError(f"Draft #{d['id']} was already posted: {d['post_ref'] or ''}".strip())
    if d["state"] == "skipped":
        raise DraftError(f"Draft #{d['id']} was dropped with /skip. It can't be posted.")
    if d["state"] == "new" or not d["shown_hash"]:
        raise DraftError(f"You haven't seen draft #{d['id']} yet. Look at it first: /drafts {d['id']}")
    if _hash(d["text"]) != d["shown_hash"]:
        raise DraftError(f"Draft #{d['id']} changed after you saw it, so it was not posted. Look again: /drafts {d['id']}")


def _sender(settings, conn, home, d: dict):
    if d.get("target") == "instagram":
        from . import igpost

        def send_instagram(text):
            try:
                return igpost.publish(settings, conn, home, {**d, "text": text})
            except DraftError as e:
                raise telegram.SendError(str(e)) from None
        return send_instagram
    if (d.get("target") or "telegram") == "linkedin":
        from . import linkedin

        def send_linkedin(text):
            try:
                return linkedin.post(settings, conn, home, text, d.get("image"))
            except linkedin.LinkedInError as e:
                raise telegram.SendError(str(e)) from None
        return send_linkedin
    chat = settings.get("publish.telegram_channel")
    if not chat:
        raise DraftError("No channel is set: publish.telegram_channel in Vidur's settings.")
    tok = telegram.token(settings)
    return lambda text: telegram.send(tok, chat, text)


def post(conn, settings, draft_id, send=None, now: int | None = None, when: str | None = None, home=None) -> str:
    """Publish one draft now, or at the time `when` names ("5pm"). `send(text)` posts it (by default to the draft's
    place). Returns a line for the owner."""
    now = int(now or time.time())
    d = get(conn, draft_id)
    if d["state"] == "posted":
        return f"Draft #{d['id']} was already posted: {d['post_ref'] or ''}".strip()
    if d["state"] == "scheduled" and not when:
        d["state"] = "shown"                       # "/post 7" on a scheduled draft: post it now instead
    _check_seen(d)
    if when:
        at = parse_when(when, now, settings.tz)
        if at is None:
            raise DraftError(f"'{when}' is not a time I can read. Write it like /post {d['id']} 5pm, /post {d['id']} "
                             f"17:30 or /post {d['id']} tomorrow 10am.")
        conn.execute("UPDATE drafts SET state = 'scheduled', scheduled_at = ? WHERE id = ?", (at, d["id"]))
        conn.commit()
        return (f"Draft #{d['id']} goes out on {_when(at, settings.tz)} ({WHERE.get(d['target'], d['target'])}). "
                f"Cancel: /skip {d['id']}. Post it now instead: /post {d['id']}")
    if send is None:
        send = _sender(settings, conn, home, d)
    text, left_out = without_gaps(d["text"])          # a gap he didn't answer never goes out
    if not text.strip():
        raise DraftError(f"Draft #{d['id']} is only gaps. Answer them with /fill {d['id']} <your words>, or /skip it.")
    try:
        result = send(text)
    except telegram.SendError as e:
        conn.execute("UPDATE drafts SET state = 'failed', error = ? WHERE id = ?", (str(e)[:300], d["id"]))
        conn.commit()
        raise DraftError(f"Draft #{d['id']} was NOT posted. {e}") from None
    ref = result.get("link") or str(result.get("id") or "")
    conn.execute("UPDATE drafts SET state = 'posted', posted_at = ?, post_ref = ?, error = NULL, scheduled_at = NULL, "
                 "text = ? WHERE id = ?", (now, ref, text, d["id"]))
    conn.commit()
    if d.get("target") == "instagram":                 # its preview card's buttons become "Posted · open"
        from . import igpost
        chan = igpost.to_channel(settings, conn, home, {**d, "text": text})   # the same post on his channel (1.3.0)
        igpost.after_post(settings, conn, d, str(result.get("link") or ""), channel=chan)
        try:                                           # an experiment: his alert, to rate the style (12 Dec 2026)
            from . import experiments
            experiments.alert(settings, conn, home, d, str(result.get("link") or ""), now=now)
        except Exception:                              # noqa: BLE001 - the post is out; the alert never undoes it
            pass
        if chan:
            ref = f"{ref} (and on your Telegram channel: {chan})"
        reel = igpost.reel_after(settings, conn, home, {**d, "text": text})  # a carousel's Reel, to post by hand
        if reel:
            ref = f"{ref}. {reel}"
    tail = ""
    if d.get("target") == "linkedin":
        tail = (" Put any link in the first comment, not in the post. In 2 days Vidur asks for its numbers "
                f"(/result {d['id']} 1200 views 35 likes 4 comments).")
    if left_out:
        tail += f" Left out, as you didn't answer {'them' if len(left_out) > 1 else 'it'}: {', '.join(left_out)}."
    return f"Posted draft #{d['id']}." + (f" {ref}" if ref else "") + tail


@instagram.metered
def publish_due(settings, conn, home=None, now: int | None = None, send=None) -> list[str]:
    """What the timed job does every few minutes: post each scheduled draft whose time has come. A draft that fails, in
    whatever way, never keeps the ones after it from going out (25-26 Dec 2026: one post's upload timed out, and that
    one error ended every run for a day)."""
    now = int(now or time.time())
    out = []
    for r in conn.execute("SELECT id FROM drafts WHERE state = 'scheduled' AND scheduled_at <= ? ORDER BY scheduled_at",
                          (now,)).fetchall():
        try:
            line = post(conn, settings, r["id"], send=send, now=now, home=home)
            tries = retries(conn)
            if tries.pop(str(r["id"]), None) is not None:
                db.set_meta(conn, "publish_retries", tries)
                conn.commit()
            if get(conn, r["id"]).get("card_ref") == "posted":
                failed = conn.execute("SELECT channel_ref FROM ig_posts WHERE draft_id = ? AND channel_ref LIKE "
                                      "'failed:%'", (r["id"],)).fetchone()
                if failed:                        # on Instagram, but the channel copy didn't go: said once
                    out.append(f"Post #{r['id']} went out on Instagram, but not on your Telegram channel: "
                               f"{failed[0][8:]}")
                reel = re.search(r"The Reel of post #\d+ .*", line or "")
                if reel:                          # a carousel's Reel that didn't come (1.11.0): said once
                    out.append(reel.group(0))
                continue                          # an Instagram post: its preview card now says so, with the link
            out.append(line)
        except Exception as e:                    # noqa: BLE001 - a DraftError, or a fault nobody planned for
            if not isinstance(e, DraftError):
                conn.rollback()
                if get(conn, r["id"])["state"] == "posted":      # it is out; only something after it failed
                    out.append(f"Post #{r['id']} is out, but a step after it failed: {_fault(e)}")
                    continue
                e = DraftError(f"Draft #{r['id']} was NOT posted. {_fault(e)}")
            tries = retries(conn)
            n = int(tries.get(str(r["id"]), 0))
            if passing(str(e)) and n < len(RETRY_MINUTES):   # Instagram's or the network's side: try again by itself
                tries[str(r["id"])] = n + 1
                db.set_meta(conn, "publish_retries", tries)
                conn.execute("UPDATE drafts SET state = 'scheduled', error = ?, scheduled_at = ? WHERE id = ?",
                             (str(e)[:300], now + RETRY_MINUTES[n] * 60, r["id"]))
                conn.commit()
                continue                          # he hears only if the last try fails too
            conn.execute("UPDATE drafts SET state = 'failed', error = ?, scheduled_at = NULL WHERE id = ? AND "
                         "state IN ('scheduled', 'failed')", (str(e)[:300], r["id"]))
            conn.commit()
            out.append(str(e) + (f" (tried {n + 1} times in {sum(RETRY_MINUTES[:n])} minutes)" if n else ""))
    return out


# 1.16.2 (his yes, 14 Dec 2026, after posts #113-#115 were lost to Instagram's "HTTP 500: An unknown error occurred"
# between 10:00 and 10:30, while the 12:30 posts went fine): a post that fails on Instagram's or the network's side is
# tried again 10 minutes later, then 15 minutes after that (25 minutes after its time). A refusal on our side (a
# permission, a caption too long, a bad picture) is not tried again. Before a retry, igpost.publish checks the account's
# newest posts, so a try that went up after all is never posted twice.
RETRY_MINUTES = (10, 15)
PASSING = re.compile(r"HTTP 5\d\d\b|TimeoutError|TimeoutExpired|timed out|URLError|RemoteDisconnected|ConnectionResetError|"
                     r"ConnectionRefusedError|IncompleteRead|temporarily unavailable|try again later", re.I)


def _fault(e: Exception) -> str:
    """An unplanned error in one safe line: its kind (so `passing` knows a time-out by its name) and its words."""
    from .. import keys
    return keys.scrub(f"{type(e).__name__}: {e}")[:240]


def passing(error: str) -> bool:
    """A failure on Instagram's or the network's side, likely gone in a few minutes."""
    return bool(PASSING.search(str(error or "")))


def retries(conn) -> dict:
    """draft id (as text) -> the retries it has had."""
    got = db.get_meta(conn, "publish_retries") or {}
    return got if isinstance(got, dict) else {}


def attach(conn, draft_id, image: str) -> str:
    d = get(conn, draft_id)
    if d["state"] not in ("new", "shown", "failed"):
        raise DraftError(f"Draft #{d['id']} is {d['state']}; a picture can only go on a draft that is still waiting.")
    conn.execute("UPDATE drafts SET image = ? WHERE id = ?", (image, d["id"]))
    conn.commit()
    return f"Picture set on draft #{d['id']}: {Path(image).name}."


def skip(conn, draft_id) -> str:
    d = get(conn, draft_id)
    if d["state"] == "posted":
        place = PLACE.get(d.get("target") or "telegram", "Telegram")
        raise DraftError(f"Draft #{d['id']} is already posted. Delete it in {place} if you want it gone.")
    conn.execute("UPDATE drafts SET state = 'skipped', scheduled_at = NULL WHERE id = ?", (d["id"],))
    conn.commit()
    return f"Dropped draft #{d['id']}."


def record_result(conn, draft_id, text: str, now: int | None = None) -> str:
    """ "/result 7 1200 views 35 likes 4 comments" -> saved on the draft, for Vidur to learn what works."""
    d = get(conn, draft_id)
    if d["state"] != "posted":
        raise DraftError(f"Draft #{d['id']} isn't posted, so it has no results yet.")
    got = {}
    for n, word in re.findall(r"([\d,]+(?:\.\d+)?\s*k?)\s*([a-z]+)", text.lower()):
        num = float(n.replace(",", "").replace("k", "").strip()) * (1000 if "k" in n else 1)
        key = next((k for k, words in RESULT_WORDS if any(word.startswith(w) for w in words)), None)
        if key:
            got[key] = int(num)
    if not got:
        raise DraftError(f"No numbers I can read. Write it like /result {d['id']} 1200 views 35 likes 4 comments.")
    old = json.loads(d["results"]) if d.get("results") else {}
    days = round(((now or time.time()) - (d["posted_at"] or 0)) / 86400, 1)
    conn.execute("UPDATE drafts SET results = ? WHERE id = ?", (json.dumps({**old, **got, "after_days": days}), d["id"]))
    conn.commit()
    return f"Saved for draft #{d['id']}: " + ", ".join(f"{v:,} {k}" for k, v in got.items()) + f" ({days} days after)."


def asking_results(conn, now: int) -> list[dict]:
    """LinkedIn posts 2 to 7 days old with no numbers yet: the morning brief asks for them."""
    return [dict(r) for r in conn.execute(
        "SELECT id, text, posted_at FROM drafts WHERE target = 'linkedin' AND state = 'posted' AND results IS NULL AND "
        "posted_at <= ? AND posted_at >= ? ORDER BY posted_at", (now - 2 * 86400, now - 7 * 86400))]


def queue(conn, limit: int = 10, tz=None, ids: list | None = None) -> str:
    """The drafts still waiting, newest first. `ids`, when given, gets their numbers (for the buttons that open them)."""
    rows = conn.execute("SELECT * FROM drafts WHERE state IN ('new', 'shown', 'failed', 'scheduled') ORDER BY id DESC "
                        "LIMIT ?", (limit,)).fetchall()
    if ids is not None:
        ids.extend(r["id"] for r in rows)
    if not rows:
        return "No drafts are waiting."
    lines = ["Drafts waiting (see one whole with /drafts N):"]
    for r in rows:
        first = r["text"].strip().splitlines()[0][:70]
        place = PLACE.get(r["target"], "Telegram") + (f" {r['account']}" if r["target"] == "instagram" and
                                                      r["account"] else "")
        state = {"failed": " · last try failed",
                 "scheduled": f" · goes out {_when(r['scheduled_at'], tz)}" if tz and r["scheduled_at"] else " · scheduled"
                 }.get(r["state"], "")
        lines.append(f"#{r['id']} · {place} · {r['made_by']} · {first}{state}")
    return "\n".join(lines)
