"""Follow-ups on his job applications (Vidur 1.7.0). Recruiters advise waiting 7 to 10 days and following up once or
twice at most; most rejections come with no word at all, and a polite follow-up shows the role matters to him.

Once a day, right after the jobs watch (scripts/server/vidur_scout.py):
1. An application 7 to 10 days old with no reply noted gets a "Follow up?" card.
   - Applied by e-mail (Vidur's or his): the follow-up is an e-mail to the same address (table mails), shown whole,
     with ✉ Send, ✖ Skip and 💬 Got a reply. Only his Send tap sends it, as with every e-mail (vidur/mail.py).
   - Applied by himself on a site: the same short text, for him to send the recruiter, with 💬 Got a reply and ✖ Skip.
2. From day 14 to 21, one more card, the same way. Then no more.
3. After 28 days with no reply noted, it is marked "closed – no reply".
Before a card, the posting is checked: on Greenhouse, Lever and Ashby a closed job disappears from the board, and other
boards answer 404 or 410. A posting that is gone is marked "likely closed" and gets no card. No card when the ad asked
not to be followed up (job_apps.no_follow). At most PER_DAY cards a day, oldest first; the rest come the next day.

His 💬 Got a reply tap (or /applied reply 12) ends the follow-ups; /applied shows the reply rate per source. The texts
are made by code from the job's title, the company and the day he applied: no AI, nothing invented.
"""
from __future__ import annotations

import datetime as dt
import re

from .. import mail, net
from ..words import cut
from . import apply, jobs

ROUNDS = ((7, 10), (14, 21))       # days after applying: the first card, the second
CLOSE_DAYS = 28                    # no reply noted by then: "closed – no reply"
PER_DAY = 5
RATE_DAYS = 90                     # the reply rate in /applied looks this far back
BOARD = re.compile(r"(.+) \((Greenhouse|Lever|Ashby)\):(.+)")
OUTCOME = {"replied": "💬 replied", "likely closed": "likely closed (the posting is gone)",
           "closed": "closed – no reply"}


def family(source: str) -> str:
    """"acme (Greenhouse)" -> "Greenhouse boards"; other sources as they are."""
    m = re.fullmatch(r".+ \((Greenhouse|Lever|Ashby)\)", source or "")
    return f"{m.group(1)} boards" if m else (source or "?")


def gone(row, cache: dict | None = None) -> bool | None:
    """Is the posting gone? True, False, or None when that can't be told."""
    cache = {} if cache is None else cache
    m = BOARD.fullmatch(row["key"] or "")
    try:
        if m and m.group(2) == "Ashby":                  # one board list answers for all its jobs
            slug, jid = m.group(1), m.group(3)
            if slug not in cache:
                r = net.get(jobs.ASHBY.format(slug), {"Accept": "application/json"})
                cache[slug] = ({str(j.get("id")) for j in r.json().get("jobs") or []}
                               if r.status == 200 and "jobs" in r.json() else None)
            return None if cache[slug] is None else jid not in cache[slug]
        if m:
            slug, kind, jid = m.groups()
            url = (jobs.GREENHOUSE_JOB.format(slug, jid) if kind == "Greenhouse"
                   else f"https://api.lever.co/v0/postings/{slug}/{jid}")
        elif row["url"] and "news.ycombinator.com" not in row["url"]:
            url = row["url"]                             # HN posts don't close; other boards say 404 or 410
        else:
            return None
        status = net.get(url, {"Accept": "application/json, text/html"}).status
    except (net.NetError, ValueError, AttributeError):
        return None
    return True if status in (404, 410) else False if status == 200 else None


def texts(settings, row, round_no: int) -> tuple[str, str]:
    """The follow-up's subject and body."""
    title = (row["title"] or "the").replace("[", "(").replace("]", ")")     # a [gap] would stop the Send
    when = dt.datetime.fromtimestamp(row["applied_at"], settings.tz).strftime("%d %b")
    subject, _ = apply.letter(settings, {"title": title, "company": row["company"]}, "")
    name = mail.owner_name(settings)
    sign = str(apply.cfg_of(settings).get("sign_off") or "").strip() or name
    hello = f"Hello {row['company']} team," if row["company"] else "Hello,"
    if round_no == 1:
        say = (f"I applied for the {title} role on {when} and wanted to follow up. I am still very interested in it, "
               "and happy to share anything else that would help.")
    else:
        say = (f"A short follow-up on my application for the {title} role from {when}. If the role has been filled, a "
               "one-line reply would help me a lot. Thank you for your time.")
    return f"Re: {subject}", f"{hello}\n\n{say}\n\nBest regards,\n{sign}\n"


def _card(settings, conn, row, round_no: int, now: int):
    from .. import buttons                               # here: buttons imports the scout at load time
    days = int((now - row["applied_at"]) // 86400)
    when = dt.datetime.fromtimestamp(row["applied_at"], settings.tz).strftime("%a %d %b")
    head = f"Vidur · Follow up? · {cut(row['title'] or 'a job', 60)} · {row['company'] or '?'}"
    last = (" Recruiters suggest one short follow-up after 7 to 10 days." if round_no == 1
            else " This is the last follow-up Vidur suggests for it.")
    subject, body = texts(settings, row, round_no)
    if row["how"] == "email" and row["sent_to"]:
        mid = mail.make(conn, row["sent_to"], subject, body, now=now)
        lines = [head, f"You applied by e-mail on {when} ({days} days ago) and no reply is noted.{last}", "",
                 mail.text(mail.get(conn, mid))]
        keys = [[("✉ Send", f"vd:ms:{mid}"), ("✖ Skip", f"vd:mx:{mid}"), ("💬 Got a reply", f"vd:jr:{row['id']}")]]
    else:
        mid = None
        lines = [head, f"You applied on {when} ({days} days ago) and no reply is noted.{last} If you know the recruiter "
                       "or the hiring manager, send them this (LinkedIn or e-mail):", "", body.strip(), "",
                 row["url"] or ""]
        keys = [[("💬 Got a reply", f"vd:jr:{row['id']}"), ("✖ Skip", f"vd:jn:{row['id']}")]]
    conn.execute("UPDATE job_apps SET follow_n = ?, follow_at = ?, follow_mail = ? WHERE id = ?",
                 (round_no, now, mid, row["id"]))
    return buttons.Card("\n".join(lines).strip(), keys, bold=(head,))


def run(settings, conn, home, now: int) -> list:
    """The day's follow-up cards (buttons.Card), and one note for what closed. Nothing is sent here."""
    from .. import buttons
    rows = conn.execute("SELECT * FROM job_apps WHERE state = 'applied' AND outcome IS NULL AND applied_at IS NOT NULL "
                        "ORDER BY applied_at").fetchall()
    cards, likely, closed, cache = [], [], [], {}
    for r in rows:
        days = (now - r["applied_at"]) / 86400
        if days >= CLOSE_DAYS:
            conn.execute("UPDATE job_apps SET outcome = 'closed', outcome_at = ? WHERE id = ?", (now, r["id"]))
            closed.append(r)
            continue
        due = next((k for k, (lo, hi) in enumerate(ROUNDS, 1) if lo <= days < hi + 1 and r["follow_n"] < k), None)
        if r["no_follow"] or due is None or len(cards) >= PER_DAY:
            continue
        if gone(r, cache):
            conn.execute("UPDATE job_apps SET outcome = 'likely closed', outcome_at = ? WHERE id = ?", (now, r["id"]))
            likely.append(r)
            continue
        cards.append(_card(settings, conn, r, due, now))
    conn.commit()
    if likely or closed:
        out = ["Vidur · Job follow-ups"]
        if likely:
            out += ["", "Likely closed (the posting is gone, so no follow-up):"]
            out += [f"• {cut(r['title'] or '?', 60)} · {r['company'] or '?'}" for r in likely]
        if closed:
            out += ["", f"Closed with no reply after {CLOSE_DAYS // 7} weeks:"]
            out += [f"• {cut(r['title'] or '?', 60)} · {r['company'] or '?'}" for r in closed]
        out += ["", "Your applications and reply rate: /applied"]
        cards.append(buttons.Card("\n".join(out)))
    return cards


def replied(conn, app_id, now: int) -> dict | None:
    """His 💬 Got a reply: no more follow-ups for it, and a waiting follow-up e-mail is dropped. Returns the row."""
    try:
        row = conn.execute("SELECT * FROM job_apps WHERE id = ?", (int(app_id),)).fetchone()
    except (TypeError, ValueError):
        return None
    if row is None:
        return None
    conn.execute("UPDATE job_apps SET outcome = 'replied', outcome_at = ? WHERE id = ?", (now, row["id"]))
    if row["follow_mail"]:
        m = mail.get(conn, row["follow_mail"])
        if m and m["state"] == "new":
            mail.skip(conn, m["id"])
    conn.commit()
    return dict(conn.execute("SELECT * FROM job_apps WHERE id = ?", (row["id"],)).fetchone())


def rate_lines(conn, now: int) -> list[str]:
    """For /applied: replies out of applications in the last 90 days, in all and per source."""
    rows = conn.execute("SELECT source, outcome FROM job_apps WHERE state = 'applied' AND applied_at > ?",
                        (now - RATE_DAYS * 86400,)).fetchall()
    if not rows:
        return []
    got = sum(1 for r in rows if r["outcome"] == "replied")
    per: dict[str, list[int]] = {}
    for r in rows:
        n = per.setdefault(family(r["source"]), [0, 0])
        n[0] += r["outcome"] == "replied"
        n[1] += 1
    parts = [f"{k} {a} of {b}" for k, (a, b) in sorted(per.items(), key=lambda x: (-x[1][0] / x[1][1], -x[1][1]))]
    return [f"Replies (last {RATE_DAYS} days): {got} of {len(rows)} ({round(100 * got / len(rows))}%). "
            f"By source: " + " · ".join(parts)]
