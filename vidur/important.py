"""His alerts bot (Vidur 1.20.0): a second Telegram bot for the few messages that need him, so they don't drown in
the everyday ones (his words, 16 Dec 2026: "my Vidur is already cluttered with lots of message, so for these
important messages like important alerts, I want to make a new bot ... if something crash, if some decision you have
to make, if these kind of comments need my approval, so only that kind of. Rest of this thing, updates and scout and
all the other things, stay on the same bot").

What goes there:
- a timed job that failed or couldn't start, and the health card (it is sent only when something is wrong);
- a stop that waits for him: an Instagram auto-DM paused or stopped, a missing sign-in or permission, replies paused;
- 3 hours before a quiet day stops an Instagram auto-DM, the warning with ⏩ Keep on 1 more day and Let it go off, and
  the stop itself with ▶ Turn on again (17 Dec 2026); these buttons work here as on Vidur's bot;
- an Instagram reply that would speak for him (igreplies.py): a promise, a side taken in an opinion his post doesn't
  show, or a stock opening on a reply that isn't built on his post. Under it: ✅ Post it · ✂ Post without the opening ·
  ✍ Write my own · ✖ Skip. "Write my own": the next message he sends this bot (or a reply to the card) is the reply,
  posted as he wrote it.
Everything else stays on Vidur's own bot. When this bot isn't set up (no TELEGRAM_BOT_TOKEN_FOR_ALERT in the key file, or he
hasn't pressed Start in it), every alert goes the old way, through Vidur's bot, and replies needing his OK wait.

Hermes doesn't know this bot: Vidur sends through it himself, and the timed job `vidur-important` (every minute)
reads its taps and messages (getUpdates). Only his own taps and messages count (TELEGRAM_ALLOWED_USERS). The AI never
sees this bot and has no tool for it. The token is read from the key file, kept out of every message and error.
"""
from __future__ import annotations

import os
import time

from . import buttons, db, keys
from .publish import telegram

KEY = "TELEGRAM_BOT_TOKEN_FOR_ALERT"
OFFSET = "important_offset"            # getUpdates' next update id
WAITING = "important_waiting"          # {"what": "ir", "id": comment id, "at": time}: his next message is a reply
STATUS = "important_status"            # {"at", "ok", "why"}: the last send, for the health card and the CLI
OWN_MINUTES = 30                       # after ✍ Write my own, his next message in this long is the reply


def _env(settings, environ: dict | None = None) -> dict:
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    return env


def token(settings, environ: dict | None = None) -> str:
    """The alerts bot's token, or "" when it isn't set up."""
    value = _env(settings, environ).get(KEY, "").strip()
    if value:
        keys.hide(value)
        keys.hide(value.split(":", 1)[-1])
    return value


def owners(settings, environ: dict | None = None) -> set[str]:
    return {x.strip() for x in _env(settings, environ).get("TELEGRAM_ALLOWED_USERS", "").split(",") if x.strip()}


def chat(settings, environ: dict | None = None) -> str:
    """His private chat: the same id as with Vidur's bot (a private chat's id is the person's own id)."""
    return buttons.home_chat(settings, environ)


def _note(conn, ok: bool, why: str = "") -> None:
    if conn is None:
        return
    try:
        db.set_meta(conn, STATUS, {"at": int(time.time()), "ok": ok, "why": why[:200]})
        conn.commit()
    except Exception:   # noqa: BLE001 - a note never stops an alert
        pass


def send(settings, text: str, keys_: list | None = None, conn=None, environ: dict | None = None) -> int | None:
    """Send an alert through the alerts bot. Returns its message id, or None when it didn't go (then the caller sends
    it the old way, or keeps it for later)."""
    tok = token(settings, environ)
    where = chat(settings, environ)
    if not tok or not where or not text.strip():
        return None
    try:
        ids = buttons.send(tok, where, buttons.Card(text, keys_ or []))
    except (telegram.SendError, buttons.Unsent) as e:
        _note(conn, False, keys.scrub(str(e)))
        return None
    _note(conn, True)
    return ids[-1] if ids else None


def route(settings, text: str, conn=None, environ: dict | None = None) -> str:
    """For a timed job's alert: "" when the alerts bot took it, else the text, which the job prints and Hermes sends
    through Vidur's bot as before."""
    if not str(text or "").strip():
        return ""
    return "" if send(settings, text, conn=conn, environ=environ) else text


def say(settings, text: str, conn=None) -> None:
    """For the job scripts: an alert goes to the alerts bot; printed for Hermes (Vidur's bot) only when it didn't go.
    settings may be None (a job that failed before it loaded them): they are loaded here, and when even that fails
    the alert is printed."""
    if not str(text or "").strip():
        return
    try:
        if settings is None:
            from . import paths, settings as settings_mod
            settings = settings_mod.load(paths.home() / paths.SETTINGS_FILE)
        left = route(settings, text, conn)
    except Exception:  # noqa: BLE001 - an alert is never lost to the alerts bot
        left = text
    if left:
        print(left)


# --- his taps and messages (the timed job vidur-important) ------------------------------------------------------

def _answer(tok: str, query_id: str, text: str = "") -> None:
    try:
        telegram.call(tok, "answerCallbackQuery", {"callback_query_id": query_id, "text": text[:190]})
    except telegram.SendError:
        pass


def _done(tok: str, chat_id, message_id, label: str) -> None:
    """The card's buttons become one that says what was done."""
    try:
        telegram.call(tok, "editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id,
                                                      "reply_markup": buttons.markup([[(label, "ir:noop")]])})
    except telegram.SendError:
        pass


def _say(tok: str, chat_id, text: str) -> None:
    try:
        telegram.call(tok, "sendMessage", {"chat_id": chat_id, "text": text,
                                           "link_preview_options": {"is_disabled": True}})
    except telegram.SendError:
        pass


def _vidur_tap(settings, conn, tok: str, q: dict, data: str, msg: dict, now: int) -> None:
    """An Instagram auto-DM's button on this bot (17 Dec 2026: the warning before a quiet day stops one, and the stop):
    ⏩ Keep on 1 more day, Let it go off, ▶ Turn on again, Details. Done by autodm.tap, as on Vidur's bot. Any other of
    Vidur's buttons belongs in his chat."""
    from . import autodm
    if data == buttons.OK:                              # a button that only says what was done
        _answer(tok, q.get("id", ""))
        return
    m = buttons.DATA.fullmatch(data)
    if not m or m.group(1) not in buttons.AUTODM_TAPS:
        _answer(tok, q.get("id", ""), "Use this button in Vidur's chat.")
        return
    r = autodm.tap(settings, conn, m.group(1), m.group(2) or "", m.group(3) or "", now)
    _answer(tok, q.get("id", ""), r.toast)
    where = (msg.get("chat") or {}).get("id")
    if r.row is not None and where and msg.get("message_id"):
        try:
            telegram.call(tok, "editMessageReplyMarkup", {"chat_id": where, "message_id": msg["message_id"],
                                                          "reply_markup": buttons.markup([r.row] if r.row else [])})
        except telegram.SendError:
            pass
    for card in r.send:
        if where:
            try:
                buttons.send(tok, where, card)
            except (telegram.SendError, buttons.Unsent):
                pass


HELLO = ("This is Vidur's alerts bot. Only what needs you comes here: a job that failed, a decision, and Instagram "
         "replies that need your OK. Everything else stays with Vidur.")


def poll(settings, conn, home=None, now: int | None = None, environ: dict | None = None) -> int:
    """Read the alerts bot's new taps and messages and act on his. Returns how many updates were read."""
    from .publish import igreplies
    tok = token(settings, environ)
    if not tok:
        return 0
    mine = owners(settings, environ)
    offset = int(db.get_meta(conn, OFFSET) or 0)
    try:
        updates = telegram.call(tok, "getUpdates", {"offset": offset, "timeout": 0,
                                                    "allowed_updates": ["message", "callback_query"]})
    except telegram.SendError as e:
        _note(conn, False, keys.scrub(str(e)))
        return 0
    if not isinstance(updates, list):
        return 0
    now = int(now or time.time())
    for u in updates:
        offset = max(offset, int(u.get("update_id", 0)) + 1)
        db.set_meta(conn, OFFSET, offset)              # an update is acted on once, even if a later one fails
        conn.commit()
        q = u.get("callback_query")
        if q:
            if str((q.get("from") or {}).get("id")) not in mine:
                _answer(tok, q.get("id", ""), "Only the owner's taps count.")
                continue
            data = str(q.get("data") or "")
            msg = q.get("message") or {}
            if data.startswith("vd:"):
                _vidur_tap(settings, conn, tok, q, data, msg, now)
                continue
            if not data.startswith("ir:") or data == "ir:noop":
                _answer(tok, q.get("id", ""))
                continue
            _, what, cid = (data.split(":", 2) + ["", ""])[:3]
            said, label = igreplies.decide(settings, conn, cid, what, now=now)
            if what == "own" and label:
                db.set_meta(conn, WAITING, {"what": "ir", "id": cid, "at": now})
                conn.commit()
            _answer(tok, q.get("id", ""), said)
            if label:
                _done(tok, (msg.get("chat") or {}).get("id"), msg.get("message_id"), label)
            if what == "own" and label:
                _say(tok, (msg.get("chat") or {}).get("id"), said)
            continue
        m = u.get("message")
        if not m or str((m.get("from") or {}).get("id")) not in mine:
            continue
        text = str(m.get("text") or "").strip()
        if not text:
            continue
        if text.startswith("/start") or text.startswith("/help"):
            _say(tok, m["chat"]["id"], HELLO)
            continue
        cid = ""
        to = (m.get("reply_to_message") or {}).get("message_id")
        if to:
            row = conn.execute("SELECT comment_id FROM ig_replies WHERE asked_msg = ?", (to,)).fetchone()
            cid = row["comment_id"] if row else ""
        if not cid:
            waiting = db.get_meta(conn, WAITING) or {}
            if waiting.get("what") == "ir" and now - int(waiting.get("at") or 0) < OWN_MINUTES * 60:
                cid = str(waiting.get("id") or "")
        if not cid:
            _say(tok, m["chat"]["id"], "To write your own reply, tap ✍ Write my own under its card first (or "
                                       "reply to the card). Talk to Vidur in his own chat.")
            continue
        said, _ = igreplies.decide(settings, conn, cid, "text", text=text, now=now)
        db.set_meta(conn, WAITING, {})
        conn.commit()
        _say(tok, m["chat"]["id"], said)
    return len(updates)


def status_text(settings, conn) -> str:
    """One line for the health card and the CLI."""
    if not token(settings):
        return f"the alerts bot isn't set up ({KEY} is not in the key file): alerts go through Vidur's bot"
    st = db.get_meta(conn, STATUS) or {}
    if not st:
        return "the alerts bot is set up; nothing sent through it yet"
    if st.get("ok"):
        return "the alerts bot works"
    why = st.get("why") or ""
    hint = " (press Start in the alerts bot once)" if "chat not found" in why.lower() else ""
    return f"the alerts bot couldn't send: {why}{hint}; alerts go through Vidur's bot"
