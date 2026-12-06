"""E-mails from his Gmail (Vidur 1.6.0). His word, 6 Dec 2026: "it still help me when I need you to write a Gmail to
someone. So you have my email from which you can send the mail." How it goes out, his choice: "One tap on Send".

1. In the chat he asks for an e-mail and gives the address in his own message. The chat AI writes it and calls the
   vidur_mail tool; the tool checks every address is in his message, then `make` saves it (table mails).
2. Vidur shows a card: To, Subject, what is attached, and the whole text, with ✉ Send and ✖ Skip.
3. Only his Send tap sends it (`send`): from his Gmail (GMAIL_ADDRESS and a Google app password, GMAIL_APP_PASSWORD,
   in the key file), so it is in his Sent folder and replies come to him. A text with an unfilled [gap] is not sent.
   A newer version for the same address replaces the older card. At most MAX_A_DAY a day.

The AI has no way to send: it only makes the card. The jobs watch (scout/apply.py) sends its applications through
`send_gmail` too.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from . import keys as keys_mod

GMAIL = ("smtp.gmail.com", 587)
ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
GAP = re.compile(r"\[[^\]\n]{1,80}\]")
MAX_A_DAY = 20
REPLACE_HOURS = 24
SUBJECT_MAX = 200
BODY = (20, 10000)


class MailError(Exception):
    pass


def gmail_keys(settings, environ: dict | None = None) -> tuple[str, str]:
    """His Gmail address and app password from the key file or the environment, or ("", "")."""
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys_mod.read_env_file(f), **env}
    env.update(environ)
    addr, pw = env.get("GMAIL_ADDRESS", "").strip(), env.get("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    if pw:
        keys_mod.hide(pw)
    return (addr, pw) if addr and pw else ("", "")


def owner_name(settings) -> str:
    return str(settings.get("linkedin.name") or settings.get("owner.call_me") or "").strip()


def resume_path(settings, home) -> Path:
    rel = str(((settings.get("scout.jobs") or {}).get("apply") or {}).get("resume") or "cards/resume.pdf")
    return Path(home or ".") / rel


def resume_name(settings) -> str:
    name = owner_name(settings)
    return f"{name} - Resume.pdf" if name else "Resume.pdf"


def send_gmail(settings, to: str, subject: str, body: str, cc: list[str] | tuple = (),
               files: list[tuple[bytes, str]] | tuple = (), environ: dict | None = None, smtp=smtplib.SMTP) -> None:
    """Send one e-mail from his Gmail, with PDF files ((bytes, file name)) attached. Raises MailError."""
    addr, pw = gmail_keys(settings, environ)
    if not addr:
        raise MailError("your Gmail is not connected: GMAIL_ADDRESS and GMAIL_APP_PASSWORD are not in the key file")
    name = owner_name(settings)
    msg = EmailMessage()
    msg["From"] = formataddr((name, addr)) if name else addr
    msg["To"], msg["Subject"], msg["Reply-To"] = to, subject, addr
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg.set_content(body)
    for data, filename in files:
        msg.add_attachment(data, maintype="application", subtype="pdf", filename=filename)
    try:
        with smtp(*GMAIL, timeout=30) as s:
            s.starttls(context=ssl.create_default_context())
            s.login(addr, pw)
            s.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise MailError(keys_mod.scrub(f"Gmail refused it: {e}")[:200]) from None


# --- the e-mails he asks for in the chat ---------------------------------------------------------------------------

def addresses(text) -> list[str]:
    """The e-mail addresses in a field (one, or several split by commas or spaces), lower case, in order."""
    if isinstance(text, (list, tuple)):
        text = " ".join(str(x) for x in text)
    return list(dict.fromkeys(a.lower().strip(".") for a in ADDRESS.findall(str(text or ""))))


def make(conn, to: str, subject: str, body: str, cc=(), attach_resume: bool = False, now: int | None = None) -> int:
    """Save an e-mail he asked for (not sent). Raises MailError when a part is missing or wrong."""
    now = int(now or time.time())
    got = addresses(to)
    if len(got) != 1:
        raise MailError("the e-mail needs exactly one address to send to")
    to = got[0]
    copy = [a for a in addresses(cc) if a != to]
    subject = " ".join(str(subject or "").split())
    body = str(body or "").replace("\r\n", "\n").strip()
    if not subject or len(subject) > SUBJECT_MAX:
        raise MailError(f"the subject must be 1 to {SUBJECT_MAX} characters")
    if not BODY[0] <= len(body) <= BODY[1]:
        raise MailError(f"the text must be {BODY[0]} to {BODY[1]} characters")
    conn.execute("UPDATE mails SET state = 'replaced' WHERE state = 'new' AND to_addr = ? AND made_at > ?",
                 (to, now - REPLACE_HOURS * 3600))
    cur = conn.execute("INSERT INTO mails (to_addr, cc, subject, body, attach, state, made_at) "
                       "VALUES (?, ?, ?, ?, ?, 'new', ?)",
                       (to, ", ".join(copy) or None, subject, body, "resume" if attach_resume else None, now))
    conn.commit()
    return cur.lastrowid


def get(conn, mail_id) -> dict | None:
    try:
        row = conn.execute("SELECT * FROM mails WHERE id = ?", (int(mail_id),)).fetchone()
    except (TypeError, ValueError):
        return None
    return dict(row) if row else None


def text(m: dict) -> str:
    """The card: the e-mail exactly as it will go out."""
    head = {"new": "not sent yet: tap ✉ Send", "sent": "sent", "skipped": "skipped",
            "replaced": "replaced by a newer version", "failed": "not sent"}.get(m["state"], m["state"])
    out = [f"Vidur · E-mail #{m['id']} · {head}", f"To: {m['to_addr']}"]
    if m.get("cc"):
        out.append(f"Cc: {m['cc']}")
    out.append(f"Subject: {m['subject']}")
    if m.get("attach") == "resume":
        out.append("Attached: your resume")
    gaps = GAP.findall(m["body"])
    out += ["", m["body"]]
    if gaps:
        out += ["", "Fill " + ", ".join(dict.fromkeys(gaps)) + " first: tell me in the chat what goes there."]
    return "\n".join(out)


def _sent_today(conn, settings, now: int) -> int:
    start = dt.datetime.combine(dt.datetime.fromtimestamp(now, settings.tz).date(), dt.time(0), settings.tz)
    return conn.execute("SELECT COUNT(*) FROM mails WHERE state = 'sent' AND sent_at >= ?",
                        (int(start.timestamp()),)).fetchone()[0]


def ready(conn, settings, mail_id, now: int) -> tuple[dict | None, str]:
    """The e-mail if his Send tap may send it, else (it or None, why not)."""
    m = get(conn, mail_id)
    if m is None:
        return None, "There is no such e-mail."
    if m["state"] == "sent":
        return m, "This e-mail is already sent."
    if m["state"] == "skipped":
        return m, "This e-mail was skipped. Ask me to write it again."
    if m["state"] == "replaced":
        return m, "A newer version of this e-mail replaced it: use that card."
    gaps = GAP.findall(m["body"])
    if gaps:
        return m, "Fill " + ", ".join(dict.fromkeys(gaps)) + " first: tell me in the chat what goes there."
    if _sent_today(conn, settings, now) >= MAX_A_DAY:
        return m, f"{MAX_A_DAY} e-mails went today, the most in a day. It can go tomorrow."
    return m, ""


def send(settings, conn, home, mail_id, now: int | None = None, environ: dict | None = None,
         smtp=smtplib.SMTP) -> dict:
    """His Send tap: send the e-mail from his Gmail. Raises MailError (nothing sent)."""
    now = int(now or time.time())
    m, why = ready(conn, settings, mail_id, now)
    if why:
        raise MailError(why)
    files = []
    if m["attach"] == "resume":
        path = resume_path(settings, home)
        if not path.is_file():
            raise MailError(f"no resume at {path.name} in Vidur's data folder")
        files.append((path.read_bytes(), resume_name(settings)))
    try:
        send_gmail(settings, m["to_addr"], m["subject"], m["body"], addresses(m["cc"]), files, environ, smtp)
    except MailError as e:
        conn.execute("UPDATE mails SET error = ? WHERE id = ?", (str(e), m["id"]))
        conn.commit()
        raise
    conn.execute("UPDATE mails SET state = 'sent', sent_at = ?, error = NULL WHERE id = ?", (now, m["id"]))
    conn.commit()
    return get(conn, m["id"])


def skip(conn, mail_id) -> dict | None:
    m = get(conn, mail_id)
    if m and m["state"] == "new":
        conn.execute("UPDATE mails SET state = 'skipped' WHERE id = ?", (m["id"],))
        conn.commit()
        m = get(conn, m["id"])
    return m
