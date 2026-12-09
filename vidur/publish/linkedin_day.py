"""The day's LinkedIn draft (his word, 5 Dec 2026: "for LinkedIn, it will be only one post after 7 p.m."): at
linkedin.daily_time (never before 19:00) the timed job "vidur-social" writes one draft and sends its card, with its
picture, 📤 Post (one tap) and ✖ Skip. Nothing is posted without that tap, as LinkedIn's rules want.

His tap rule can change (1.16.0, his word, 9 Dec 2026: "the LinkedIn tab rule can't be changed from the chat, I don't
like this rule"): with linkedin.needs_tap false (he sets it in the chat, vidur_settings), the card says the post goes
out by itself linkedin.auto_minutes after it (60 by default) unless he taps Skip, and the timed job "vidur-publish"
posts it then, the way an Instagram post goes out after its preview card: the draft counts as seen and is timed, and
it goes out exactly as shown. Code posts it; the AI still has no publish tool. A draft with a [gap?] for him still
waits for his tap, because the gap is his to answer. Drafts he asks for (/linkedin, the chat) always wait for his tap.

What it is written from: the new work in the work log (his own projects' git history, sent from the laptop at 18:30;
company work is never in it), the lines not used by an earlier daily card. On a day with no new work (his word, 6 Dec
2026: "you could ask me for the idea like what to post today"), linkedin.when_no_work says what happens: "ask" (the
default) sends him one message asking for the day's idea, which he gives with /linkedin <idea> or in the chat; "news"
writes a professional take on one of the day's tech stories from the scout's tech news list instead. One card or one
question a day at most.
"""
from __future__ import annotations

import datetime as dt
import re
import time

from .. import db, worklog
from . import drafts, writer

EARLIEST = (19, 0)               # his rule: never before 7 PM
LATEST = (22, 0)                 # a card later than this waits for tomorrow
META = "linkedin_day"
NEWS_LINE = re.compile(r"^\d+\. (.+)$")
RELEASE = re.compile(r"\bv?\d+\.\d+(\.\d+)?\b")      # "Vidur 1.1.0: …", "v2.17: …" lead the day's material
ASK = ("No new work in your projects today, so nothing of yours to write about for LinkedIn. What should today's post "
       "be about? Send /linkedin <your idea, in a line or two> (or just tell me in the chat), and I'll write it with "
       "a picture for your OK. Nothing goes out without your tap.")
TECH_NOTE = ("Tech news of the day, for a professional take (what it means for people who build software; never say "
             "he built or used it): ")


def needs_tap(settings) -> bool:
    """LinkedIn's tap rule (linkedin.needs_tap): True unless he switched it off in the chat."""
    return settings.get("linkedin.needs_tap") is not False


def auto_minutes(settings) -> int:
    """With the tap rule off: minutes from the card to the post (linkedin.auto_minutes, 5 to 180; 60 by default)."""
    v = settings.get("linkedin.auto_minutes")
    return v if isinstance(v, int) and not isinstance(v, bool) and 5 <= v <= 180 else 60


def time_of(settings) -> tuple[int, int] | None:
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(settings.get("linkedin.daily_time") or "").strip())
    return max((int(m.group(1)), int(m.group(2))), EARLIEST) if m else None


def due(settings, conn, now: int) -> bool:
    at = time_of(settings)
    if not at:
        return False
    local = dt.datetime.fromtimestamp(now, settings.tz)
    done = db.get_meta(conn, META) or {}
    return at <= (local.hour, local.minute) < LATEST and done.get("day") != local.date().isoformat()


def new_work(home, today: dt.date, used: list) -> list[dict]:
    """Work log entries of today and yesterday not used by an earlier daily card."""
    return [e for e in worklog.recent(home, today, 1) if f"{e['day']}·{e['project']}" not in used and e["lines"]]


def tech_news(conn, now: int, tz) -> list[str]:
    """The headlines of today's tech news list (the scout's), as material lines."""
    last = db.get_meta(conn, "watch_last:news") or {}
    if not last.get("at") or dt.datetime.fromtimestamp(last["at"], tz).date() != \
            dt.datetime.fromtimestamp(now, tz).date():
        return []
    lines, out = (last.get("text") or "").splitlines(), []
    for k, line in enumerate(lines):
        m = NEWS_LINE.match(line.strip())
        if m:
            where = lines[k + 1].strip() if k + 1 < len(lines) else ""
            out.append(TECH_NOTE + f"{m.group(1)} ({where.split(' · ')[0] or 'the news'})")
    return out[:6]


def make(settings, conn, pool, home, now: int | None = None) -> dict:
    """Write today's draft. Returns writer.write's result plus "kind" (work or news), or {"kind": "ask"} when there is
    no new work and he is to be asked for the day's idea. Raises drafts.DraftError when there is nothing to write from
    or the writing failed."""
    now = int(now or time.time())
    today = dt.datetime.fromtimestamp(now, settings.tz).date()
    done = db.get_meta(conn, META) or {}
    used = list(done.get("used") or [])[-60:]
    work = new_work(home, today, used)
    if work:
        items = [f"Work log, {e['project']} ({e['day']}): "
                 + "; ".join(sorted(e["lines"], key=lambda x: not RELEASE.search(x))[:5]) for e in work[:6]]
        kind = "work"
    elif str(settings.get("linkedin.when_no_work") or "ask") == "ask":
        db.set_meta(conn, META, {**done, "day": today.isoformat(), "asked": now})
        conn.commit()
        return {"kind": "ask"}
    else:
        items = tech_news(conn, now, settings.tz)
        kind = "news"
    if not items:
        raise drafts.DraftError("no new work in the work log today, and no tech news list today")
    got = writer.write(settings, conn, pool, home, now=now, items=items)
    if kind == "work":
        used += [f"{e['day']}·{e['project']}" for e in work]
    db.set_meta(conn, META, {"day": today.isoformat(), "draft": got["id"], "used": used})
    conn.commit()
    return {**got, "kind": kind}


def run(settings, conn, pool, home, now: int | None = None, deliver=None) -> list[str]:
    """What the timed job does: at the daily time, write the draft and send its card. Returns lines to print."""
    from .. import buttons
    now = int(now or time.time())
    if not due(settings, conn, now):
        return []
    deliver = deliver or buttons.deliver
    try:
        got = make(settings, conn, pool, home, now)
    except drafts.DraftError as e:
        db.set_meta(conn, META, {**(db.get_meta(conn, META) or {}),
                                 "day": dt.datetime.fromtimestamp(now, settings.tz).date().isoformat()})
        conn.commit()
        return [f"Vidur · no LinkedIn draft today: {e}."]
    if got["kind"] == "ask":
        return [ASK]                     # no buttons: the timed job prints it, Hermes sends it to his chat
    head = "One tap on Post sends it."
    if not needs_tap(settings):          # his tap rule is off: it goes out by itself at its time unless he taps Skip
        if drafts.gaps(drafts.get(conn, got["id"])["text"]):
            head = ("One tap on Post sends it. It has a gap for you to answer, so this one waits for your tap even "
                    "though your LinkedIn tap rule is off.")
        else:
            at = now + auto_minutes(settings) * 60
            drafts.mark_shown(conn, got["id"], now)          # the card right below shows it whole
            conn.execute("UPDATE drafts SET state = 'scheduled', scheduled_at = ? WHERE id = ?", (at, got["id"]))
            conn.commit()
            when = dt.datetime.fromtimestamp(at, settings.tz).strftime("%I:%M %p").lstrip("0")
            head = (f"It goes out by itself at {when} (in {auto_minutes(settings)} minutes) unless you tap Skip. "
                    "Post now sends it at once.")
    c = buttons.draft_card(settings, conn, home, got["id"])
    why = "from today's work" if got["kind"] == "work" else "no new work today, so a take on today's tech news"
    c.text = f"Your LinkedIn post for today ({why}). {head}\n\n" + c.text
    out = deliver(settings, c)
    return [out] if out else []
