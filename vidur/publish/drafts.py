"""Drafts: posts Vidur prepared, waiting for the owner.

The rule that keeps the owner in charge: a draft goes out only through /post, which is code, and only
exactly as it was last shown to him. Showing a draft records a fingerprint of its text; /post refuses
when the text no longer matches it. There is no way to change a draft: a change is a new draft.
"""
from __future__ import annotations

import hashlib
import time

from . import telegram

STATES = ("new", "shown", "posted", "skipped", "failed")


class DraftError(Exception):
    """The command can't be done. The message says why, in plain words."""


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def add(conn, text: str, made_by: str, target: str = "telegram", now: int | None = None) -> int:
    text = (text or "").strip()
    if not text:
        raise DraftError("A draft needs some text.")
    if len(text) > telegram.LIMIT:
        raise DraftError(f"The draft is {len(text):,} characters; a Telegram post takes {telegram.LIMIT:,} at most.")
    cur = conn.execute("INSERT INTO drafts (target, text, made_by, created_at) VALUES (?, ?, ?, ?)",
                       (target, text, made_by, int(now or time.time())))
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
    return framed(d)


def framed(d: dict, channel_name: str = "") -> str:
    where = f"Telegram: {channel_name}" if channel_name else "Telegram channel"
    status = {"new": "", "shown": "", "posted": f"\nAlready posted: {d.get('post_ref') or 'yes'}",
              "skipped": "\nDropped with /skip.", "failed": f"\nThe last try failed: {d.get('error')}"}[d["state"]]
    tail = f"\n\nPost it: /post {d['id']}    Drop it: /skip {d['id']}" if d["state"] in ("new", "shown", "failed") else ""
    return f"Draft #{d['id']} ({where}), exactly as it will go out:\n\n{d['text']}{tail}{status}"


def mark_shown(conn, draft_id, now: int | None = None) -> None:
    """For code that shows the text itself (the morning brief prints the draft whole)."""
    d = get(conn, draft_id)
    conn.execute("UPDATE drafts SET state = 'shown', shown_hash = ?, shown_at = ? WHERE id = ? AND state IN "
                 "('new', 'shown')", (_hash(d["text"]), int(now or time.time()), d["id"]))
    conn.commit()


def post(conn, settings, draft_id, send=None, now: int | None = None) -> str:
    """Publish one draft. `send(text)` posts it (by default to the channel in the settings). Returns a line for the owner."""
    d = get(conn, draft_id)
    if d["state"] == "posted":
        return f"Draft #{d['id']} was already posted: {d['post_ref'] or ''}".strip()
    if d["state"] == "skipped":
        raise DraftError(f"Draft #{d['id']} was dropped with /skip. It can't be posted.")
    if d["state"] == "new" or not d["shown_hash"]:
        raise DraftError(f"You haven't seen draft #{d['id']} yet. Look at it first: /drafts {d['id']}")
    if _hash(d["text"]) != d["shown_hash"]:
        raise DraftError(f"Draft #{d['id']} changed after you saw it, so it was not posted. Look again: /drafts {d['id']}")
    if send is None:
        chat = settings.get("publish.telegram_channel")
        if not chat:
            raise DraftError("No channel is set: publish.telegram_channel in Vidur's settings.")
        tok = telegram.token(settings)
        send = lambda text: telegram.send(tok, chat, text)      # noqa: E731
    try:
        result = send(d["text"])
    except telegram.SendError as e:
        conn.execute("UPDATE drafts SET state = 'failed', error = ? WHERE id = ?", (str(e)[:300], d["id"]))
        conn.commit()
        raise DraftError(f"Draft #{d['id']} was NOT posted. {e}") from None
    ref = result.get("link") or str(result.get("id") or "")
    conn.execute("UPDATE drafts SET state = 'posted', posted_at = ?, post_ref = ?, error = NULL WHERE id = ?",
                 (int(now or time.time()), ref, d["id"]))
    conn.commit()
    return f"Posted draft #{d['id']}." + (f" {ref}" if ref else "")


def skip(conn, draft_id) -> str:
    d = get(conn, draft_id)
    if d["state"] == "posted":
        raise DraftError(f"Draft #{d['id']} is already posted. Delete it in Telegram if you want it gone.")
    conn.execute("UPDATE drafts SET state = 'skipped' WHERE id = ?", (d["id"],))
    conn.commit()
    return f"Dropped draft #{d['id']}."


def queue(conn, limit: int = 10) -> str:
    rows = conn.execute("SELECT * FROM drafts WHERE state IN ('new', 'shown', 'failed') ORDER BY id DESC LIMIT ?",
                        (limit,)).fetchall()
    if not rows:
        return "No drafts are waiting."
    lines = ["Drafts waiting (see one whole with /drafts N):"]
    for r in rows:
        first = r["text"].strip().splitlines()[0][:70]
        lines.append(f"#{r['id']} · {r['made_by']} · {first}" + (" · last try failed" if r["state"] == "failed" else ""))
    return "\n".join(lines)
