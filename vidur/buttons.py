"""Telegram buttons: the cards Vidur sends with buttons under them, and what a tap does. Code only: the AI never
presses a button, and no tool of the AI's can.

Buttons are in these places, and nowhere else:
  an idea card (/idea G12, a hot alert, a card opened from a list)   ✅ Accept · ✖ Reject
  a list of ideas (/ideas, the morning brief's top ideas)            one button per idea, which opens its card
  a draft card (/drafts 7, /linkedin, /photo, the brief's draft)     📤 Post #7 · ✖ Skip #7
  the drafts list (/drafts)                                          one button per draft, which opens its card
  the Clip Scout list (the morning list, /clips)                     one button per number, the same as /clip N
  an Instagram auto-DM started from a reel's link                    ✅ Use suggested · Use default · ⏹ Stop
  its "keep it going?" card, 3 hours before the end                  +12 hours · +1 day · +2 days · Let it end
  the auto-DM list (/autodm)                                         ⏹ Stop <name> · Details <name>
  a job follow-up card (1.7.0)                                       ✉ Send · ✖ Skip · 💬 Got a reply
  a repo find (1.23.0)                                               ✅ Make it a task · ✖ Not useful · 🕒 Later
  the Sunday list of repos, /repos                                   one button per find, which opens its card
(The "are you sure?" questions in chat are Hermes' own clarify buttons: the AI asks with its clarify tool.)

Every button does what its command does, through the same code: "Accept" is /pack, "Post" is /post N in one tap (his
word, 5 Dec 2026: "change it all the posts to one tab"), "Skip" is /skip, a number is /clip N. The commands stay as
they are. Labels and notes are in English (his word, 4 Dec 2026).

A button carries "vd:<what>:<value>" (Telegram allows 64 bytes), so a card still works after a restart. Only the
owner's taps count. Hermes can't put buttons under a command's reply or a timed job's message, so Vidur sends these
cards himself through the same bot; when that fails, the same text goes the old way, without buttons.
"""
from __future__ import annotations

import html as html_mod
import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import cards, db, ideas, keys, marks
from .publish import drafts, telegram
from .scout import watches

log = logging.getLogger("vidur")

Keys = list  # rows of buttons; a button is (label, data)

OK = "vd:ok"                     # a button that only says what was done
WAIT = "vd:wait"                 # a button that says the work is still going ("vd:wait:<what>")
WAITING = ("new", "shown", "failed", "scheduled")   # drafts that can still be posted or dropped
MAX_OPEN = 24                    # buttons that open a card, at most, under one list
CHUNK = 3500                     # characters a message part holds (Telegram takes 4096; links and marks add some)


@dataclass
class Card:
    """A message with buttons under it. `image` goes just before the text (a LinkedIn draft's picture); `tail` is
    what the text gets when it goes the old way instead (Hermes' "MEDIA:" line for that picture)."""
    text: str
    keys: Keys = field(default_factory=list)
    image: str | None = None
    tail: str = ""
    bold: tuple = ()                    # whole lines shown in bold when Vidur sends the card himself (the jobs list)
    album: tuple = ()                   # more pictures after `image`, sent with it as one album (a carousel's slides)
    alert: bool = False                 # a decision for him: the job sends it through his alerts bot first (important.py)

    def plain(self) -> str:
        return self.text + self.tail


class Unsent(Exception):
    """A card went only partly: `rest` is the text that didn't go (to send the old way)."""

    def __init__(self, rest: str, why: str):
        super().__init__(why)
        self.rest = rest


# --- the buttons ---------------------------------------------------------------------------------------------------

def grid(buttons: list, per_row: int) -> Keys:
    return [buttons[i:i + per_row] for i in range(0, len(buttons), per_row)]


def idea_row(i: dict, named: bool = False) -> list:
    """✅ Accept · ✖ Reject for one idea; only Accept for one he rejected; nothing for one he accepted. `named` puts
    the id in the labels, for a message with more than one idea."""
    if i["state"] in (marks.TAKEN, "packed"):
        return []
    n = i["id"]
    row = [(f"✅ Accept {n}" if named else "✅ Accept", f"vd:it:{n}")]
    if i["state"] != marks.SKIPPED:
        row.append((f"✖ Reject {n}" if named else "✖ Reject", f"vd:is:{n}"))
    return row


def idea_keys(conn, ids: list, named: bool | None = None) -> Keys:
    ids = list(dict.fromkeys(x for x in ids if x))
    named = len(ids) > 1 if named is None else named
    rows = []
    for x in ids:
        i = ideas.get(conn, x)
        row = idea_row(i, named) if i else []
        if row:
            rows.append(row)
    return rows


def open_keys(ids: list) -> Keys:
    """One button per idea id, which opens its card."""
    return grid([(x, f"vd:io:{x}") for x in list(dict.fromkeys(ids))[:MAX_OPEN]], 4)


def channel_keys(owns: list) -> Keys:
    return grid([(c["name"], f"vd:ic:{c['slug']}") for c in owns if len(c["slug"]) <= 40], 3)


def draft_row(d: dict) -> list:
    if d["state"] not in WAITING:
        return []
    n = d["id"]
    post = f"📤 Post #{n} now" if d["state"] == "scheduled" else f"📤 Post #{n}"
    return [(post, f"vd:dp:{n}"), (f"✖ Skip #{n}", f"vd:ds:{n}")]


def queue_keys(ids: list) -> Keys:
    return grid([(f"#{n}", f"vd:do:{n}") for n in ids], 5)


def clip_keys(conn) -> Keys:
    """The newest Clip Scout list's numbers. Each button carries the list's time, so a tap on an old list is caught."""
    last = db.get_meta(conn, "watch_last:clips") or {}
    items = last.get("items") or []
    if not items or not last.get("at"):
        return []
    return grid([(str(i["n"]), f"vd:cc:{int(last['at'])}:{i['n']}") for i in items], 6)


def job_keys(conn) -> Keys:
    """✅ Applied and ✖ Skip for each ready job of the newest jobs list."""
    last = db.get_meta(conn, "watch_last:jobs") or {}
    return [[(f"✅ Applied #{i['n']}", f"vd:ja:{int(i['app'])}"), (f"✖ Skip #{i['n']}", f"vd:jx:{int(i['app'])}")]
            for i in (last.get("items") or []) if i.get("app")]


# --- the cards -----------------------------------------------------------------------------------------------------

def idea_card(settings, conn, idea_id: str) -> Card:
    """One idea in full, with Accept and Reject. Raises ValueError for an unknown id."""
    text = cards.card(settings, conn, idea_id)
    row = idea_row(ideas.get(conn, idea_id))
    return Card(text, [row] if row else [])


def ideas_card(settings, conn, channel: dict | None = None) -> Card:
    """The week's ideas. All channels: a button per channel; one channel (or only one there is): a button per idea."""
    ids: list = []
    text = cards.week_list(settings, conn, channel=channel, ids=ids)
    owns = settings.channels("own")
    return Card(text, channel_keys(owns) if channel is None and len(owns) > 1 else open_keys(ids))


def draft_card(settings, conn, home, draft_id) -> Card:
    """The draft exactly as it will go out (this records that he has seen it), with its picture and its buttons."""
    d = drafts.get(conn, draft_id)
    drafts.show(conn, d["id"])
    d = drafts.get(conn, d["id"])
    text = drafts.framed(d, settings.get("publish.telegram_channel_name") or "", settings.tz)
    image = d["image"] if d.get("image") and Path(d["image"]).is_file() else None
    row = draft_row(d)
    return Card(text, [row] if row else [], image, drafts.media_line(home, d))


def queue_card(settings, conn) -> Card:
    ids: list = []
    text = drafts.queue(conn, tz=settings.tz, ids=ids)
    return Card(text, queue_keys(ids))


def clips_card(conn, text: str) -> Card:
    return Card(text, clip_keys(conn))


def mail_card(conn, mail_id) -> Card:
    """An e-mail he asked for, exactly as it will go out, with ✉ Send and ✖ Skip while it waits (1.6.0)."""
    from . import mail
    m = mail.get(conn, mail_id)
    if m is None:
        raise ValueError(f"There is no e-mail #{mail_id}.")
    text = mail.text(m)
    rows = [[("✉ Send", f"vd:ms:{m['id']}"), ("✖ Skip", f"vd:mx:{m['id']}")]] if m["state"] == "new" else []
    return Card(text, rows, bold=(text.split("\n")[0],))


def jobs_card(conn, text: str) -> Card:
    from .scout import apply
    return Card(text, job_keys(conn), bold=apply.bold_lines(text))


def brief_card(conn, text: str, found: dict, hot: list | None = None) -> Card:
    """The morning brief: Accept / Reject for each hot idea and a button per top idea."""
    hot = [x for x in (hot or []) if x]
    rows = idea_keys(conn, hot, named=True)
    rows += open_keys([x for x in found.get("ideas") or [] if x not in hot])
    return Card(text, rows)


# --- sending -------------------------------------------------------------------------------------------------------

LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")


def html(text: str) -> str:
    """Vidur's plain text for Telegram's HTML mode: <, > and & made safe, and "[words](link)" a real link."""
    out, last = [], 0
    for m in LINK.finditer(text):
        out.append(html_mod.escape(text[last:m.start()], quote=False))
        out.append(f'<a href="{html_mod.escape(m.group(2))}">{html_mod.escape(m.group(1), quote=False)}</a>')
        last = m.end()
    out.append(html_mod.escape(text[last:], quote=False))
    return "".join(out)


def html_lines(text: str, bold: tuple = ()) -> str:
    """`html`, with the lines in `bold` (whole lines, as written) in bold."""
    if not bold:
        return html(text)
    return "\n".join(f"<b>{html(line)}</b>" if line in bold and line.strip() else html(line)
                     for line in text.split("\n"))


def chunks(text: str, size: int = CHUNK) -> list[str]:
    """Text in parts Telegram takes, cut between paragraphs, else between lines, else anywhere."""
    text = text.strip()
    out: list[str] = []
    while len(text) > size:
        cut = text.rfind("\n\n", 0, size)
        if cut <= 0:
            cut = text.rfind("\n", 0, size)
        if cut <= 0:
            cut = size
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip("\n")
    if text:
        out.append(text)
    return out


def markup(rows: Keys) -> dict:
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}


def _photo(tok: str, chat: str, path: str) -> None:
    telegram.send_photo(tok, chat, path)


def send(tok: str, chat: str, card: Card) -> list:
    """Send a card to a chat: its picture, its text (in parts if long), the buttons under the last part. Returns the
    message ids. Raises telegram.SendError when nothing went, Unsent when only some of it did."""
    if card.image and card.album:
        try:
            telegram.send_album(tok, chat, [card.image, *card.album])
        except telegram.SendError:
            _photo(tok, chat, card.image)          # the cover alone, rather than nothing
    elif card.image:
        _photo(tok, chat, card.image)
    parts = chunks(card.text)
    sent = []
    for k, part in enumerate(parts):
        payload = {"chat_id": chat, "text": html_lines(part, card.bold), "parse_mode": "HTML",
                   "link_preview_options": {"is_disabled": True}}
        if k == len(parts) - 1 and card.keys:
            payload["reply_markup"] = markup(card.keys)
        try:
            sent.append(telegram.call(tok, "sendMessage", payload).get("message_id"))
        except telegram.SendError as e:
            if not sent:
                raise
            raise Unsent("\n\n".join(parts[k:]), str(e)) from None
    return sent


def home_chat(settings, environ: dict | None = None) -> str:
    """His chat with the bot, where the timed jobs' messages go (Hermes' TELEGRAM_HOME_CHANNEL)."""
    real = environ is None
    environ = dict(os.environ) if real else dict(environ)
    env: dict[str, str] = {}
    for f in (environ.get("VIDUR_KEYS_FILE", ""), settings.get("keys.file", ""), "~/.hermes/.env" if real else ""):
        if f:
            env = {**keys.read_env_file(f), **env}
    env.update(environ)
    return env.get("TELEGRAM_HOME_CHANNEL", "").strip()


def deliver(settings, card: Card, environ: dict | None = None) -> str:
    """For a timed job: send the card with its buttons to his chat. Returns what the job should print: "" when it
    went, else the text (all of it, or the part that didn't go), which Hermes then sends the old way."""
    if not card.text.strip():
        return ""
    if not card.keys:
        return card.plain()                  # nothing to tap: Hermes sends it, as before
    try:
        chat = home_chat(settings, environ)
        if not chat:
            return card.plain()
        send(telegram.token(settings, environ), chat, card)
        return ""
    except Unsent as e:
        return e.rest
    except (telegram.SendError, OSError):
        return card.plain()


# --- a tap ---------------------------------------------------------------------------------------------------------

@dataclass
class Reply:
    """What a tap does to the chat. `row` replaces the tapped button's row ([] takes it away); `button` replaces only
    the tapped button; `keys` replaces all the buttons (a Reel's card has two rows: music on every Reel, 9 Dec 2026);
    `send` are new messages; `job` is slow work done after the tap is answered."""
    toast: str = ""
    alert: bool = False
    row: list | None = None
    button: tuple | None = None
    send: list = field(default_factory=list)
    job: tuple | None = None
    keys: list | None = None


AUTODM_TAPS = ("as", "ad", "ao", "ar", "ae", "ak", "al", "ai")   # autodm.tap's buttons, from either bot
DATA = re.compile(r"vd:([a-z]{2,4})(?::([A-Za-z0-9_\-]{1,40}))?(?::(\d{1,4}))?")
IDEA = re.compile(r"[A-Za-z]{1,3}\d{1,5}")


def _idea(conn, value: str):
    return ideas.get(conn, value) if value and IDEA.fullmatch(value) else None


def _draft(conn, value: str):
    try:
        return drafts.get(conn, value)
    except drafts.DraftError:
        return None


def tap(settings, conn, home, data: str, now: int | None = None) -> Reply:
    """What one tap does, without the slow part (that is `finish`). Nothing here reaches the internet."""
    now = int(now if now is not None else time.time())
    m = DATA.fullmatch(data or "")
    if not m:
        return Reply("This button is old. Use the command instead.", alert=True)
    what, value, extra = m.group(1), m.group(2) or "", m.group(3) or ""
    if data == OK:
        return Reply("Already done.")
    if what == "wait":
        return Reply("Working on it, one moment…")

    if what in ("it", "is", "io"):                       # an idea: take it, skip it, open it
        i = _idea(conn, value)
        if i is None:
            return Reply(f"There is no idea called '{value}'. List: /ideas", alert=True)
        n = i["id"]
        if what == "io":
            row = idea_row(i)
            return Reply(send=[Card(cards.card(settings, conn, n), [row] if row else [])])
        if i["state"] in (marks.TAKEN, "packed"):
            return Reply(f"You already accepted {n}. For a fresh pack: /pack {n}", alert=True,
                         row=[(f"✅ {n} accepted", OK)])
        if what == "it":
            return Reply(f"Making the pack for {n} (about half a minute)…",
                         row=[(f"⏳ {n} · making the pack…", f"{WAIT}:{n}")], job=("take", n))
        marks.skip(conn, n, via="button", now=now)
        return Reply(f"{n} rejected: it is out of the week's plan and the morning's top ideas. Changed your mind? "
                     f"/pack {n}", row=[(f"✖ {n} rejected", OK)])

    if what == "ic":                                    # one channel's ideas
        own = next((c for c in settings.channels("own") if c["slug"] == value), None)
        if own is None:
            return Reply("That channel is no longer in the settings. List: /ideas", alert=True)
        return Reply(send=[ideas_card(settings, conn, own)])

    if what in ("dp", "dy", "dn", "ds", "do"):          # a draft (dy and dn: the second tap of cards before 1.1.0)
        d = _draft(conn, value)
        if d is None:
            return Reply(f"There is no draft #{value}. List: /drafts", alert=True)
        n = d["id"]
        if what == "do":
            return Reply(send=[draft_card(settings, conn, home, n)])
        if d["state"] == "posted":
            return Reply(f"Draft #{n} is already posted.", alert=True, row=[(f"📤 #{n} already posted", OK)])
        if d["state"] == "skipped":
            return Reply(f"Draft #{n} was skipped, so it can't be posted now.", alert=True,
                         row=[(f"✖ #{n} skipped", OK)])
        if what == "dn":
            return Reply("OK, not posted.", row=draft_row(d))
        if what == "ds":
            drafts.skip(conn, n)
            return Reply(f"Draft #{n} skipped.", row=[(f"✖ #{n} skipped", OK)])
        return Reply(f"Posting #{n}…", row=[(f"⏳ #{n} posting…", f"{WAIT}:d{n}")], job=("post", n))

    if what in ("rp", "rm", "ro", "rs", "rn", "rx"):    # a Reel (1.14.0; ✖ Skip 1.21.0): post it now with its song,
        from .publish import reels                       # another song, his own song, no song (9 Dec 2026), the steps
        return reels.tap(settings, conn, what, value, now)

    if what in ("so", "sn"):                            # a post's song in the song test (1.21.0): other song, none
        from .publish import songs
        return songs.tap(settings, conn, what, value, now)

    if what == "xr":                                    # his rating of an experiment's style (12 Dec 2026)
        from .publish import experiments
        return experiments.rate(conn, value, extra, now)

    if what == "nf":                                    # forget the lessons of one night (1.18.0)
        from .publish import night
        return night.tap(conn, value)

    if what in AUTODM_TAPS:                             # an Instagram auto-DM: texts, stop, on again, a day more, details
        from . import autodm                             # imported here: autodm builds its cards with this module
        return autodm.tap(settings, conn, what, value, extra, now)

    if what in ("gt", "gx", "gl", "go"):                # a repo find (1.23.0): a task, not useful, later, open its card
        from .scout import repo_watch
        return repo_watch.tap(conn, what, value, now)

    if what == "cc":                                    # a Clip Scout video for ClipKaro
        last = db.get_meta(conn, "watch_last:clips") or {}
        if not value.isdigit() or not extra or int(value) != int(last.get("at") or 0):
            return Reply("This Clip Scout list is old. New list: /clips", alert=True)
        return Reply(button=(f"✓ {extra}", OK), send=[Card(watches.clip(settings, conn, extra, now))])

    if what in ("ms", "mx"):                            # an e-mail he asked for: send it, or not (1.6.0)
        from . import mail
        if not value.isdigit():
            return Reply("This button is old.", alert=True)
        n = int(value)
        if what == "mx":
            m = mail.skip(conn, n)
            if m is None:
                return Reply(f"There is no e-mail #{n}.", alert=True)
            if m["state"] == "sent":
                return Reply(f"E-mail #{n} is already sent.", alert=True, row=[(f"✉ #{n} sent", OK)])
            return Reply(f"E-mail #{n} skipped: it won't be sent.", row=[(f"✖ #{n} skipped", OK)])
        m, why = mail.ready(conn, settings, n, now)
        if why:
            done = {"sent": [(f"✉ #{n} sent", OK)], "skipped": [(f"✖ #{n} skipped", OK)],
                    "replaced": [(f"↻ #{n} replaced", OK)]}.get((m or {}).get("state"))
            return Reply(why, alert=True, row=done)
        return Reply(f"Sending e-mail #{n}…", row=[(f"⏳ #{n} sending…", f"{WAIT}:m{n}")], job=("mail", n))

    if what in ("ja", "jx"):                            # a ready job: he applied, or it is not for him
        from .scout import apply
        from .words import cut
        app = apply.mark(conn, value, "applied" if what == "ja" else "skipped", now) if value.isdigit() else None
        if app is None:
            return Reply("This job is no longer in the list. Your applications: /applied", alert=True)
        name, firm = f"{cut(app['title'] or 'The job', 40)} · {app['company'] or '?'}", cut(app["company"] or "", 24)
        if app["state"] == "applied":
            return Reply(f"Noted: you applied to {name}. List: /applied",
                         row=[(f"✅ Applied{': ' + firm if firm else ''}", OK)])
        if app["state"] == "skipped":
            return Reply(f"Skipped: {name}.", row=[(f"✖ Skipped{': ' + firm if firm else ''}", OK)])
        return Reply("This job is no longer waiting. List: /applied", alert=True)

    if what in ("jr", "jn"):                            # a follow-up card (1.7.0): got a reply, or no follow-up
        from .scout import followup
        from .words import cut
        row = conn.execute("SELECT * FROM job_apps WHERE id = ?", (int(value),)).fetchone() if value.isdigit() else None
        if row is None:
            return Reply("This application is no longer on the list. Your applications: /applied", alert=True)
        name = f"{cut(row['title'] or 'the job', 40)} · {row['company'] or '?'}"
        if what == "jn":
            return Reply(f"OK, no follow-up for {name} this time.", row=[("✖ No follow-up", OK)])
        followup.replied(conn, row["id"], now)
        return Reply(f"Noted: {name} replied. No more follow-ups for it. Reply rate: /applied",
                     row=[("💬 Reply noted", OK)])

    return Reply("This button is old. Use the command instead.", alert=True)


def finish(settings, conn, home, job: tuple) -> Reply:
    """The slow part of a tap: making a pack, posting a draft, or sending an e-mail."""
    what, value = job
    if what in ("reel", "reelbare", "reelsong"):        # a Reel (1.14.0): posted with its song or with none, or
        from .publish import reels                       # another song found (9 Dec 2026)
        return reels.finish(settings, conn, home, what, value)
    if what == "postsong":                               # 🔁 Other song on a post of the song test (1.21.0)
        from .publish import songs
        return songs.finish(settings, conn, home, value)
    if what == "mail":
        from . import mail
        try:
            m = mail.send(settings, conn, home, value)
        except mail.MailError as e:
            return Reply(row=[("✉ Send", f"vd:ms:{value}"), ("✖ Skip", f"vd:mx:{value}")],
                         send=[Card(f"E-mail #{value} was not sent: {e}")])
        return Reply(row=[(f"✉ #{value} sent to {m['to_addr']}"[:60], OK)])
    if what == "take":
        try:
            text = cards.take(settings, conn, home, value, via="button")
        except ValueError as e:
            return Reply(row=[], send=[Card(str(e))])
        return Reply(row=[(f"✅ {value} accepted · pack ready", OK)], send=[Card(text)])
    try:
        text = drafts.post(conn, settings, value, home=home)
    except drafts.DraftError as e:
        row = draft_row(drafts.get(conn, value))
        return Reply(row=row, send=[Card(str(e))])
    return Reply(row=[(f"📤 #{value} posted", OK)], send=[Card(text)])


def swap(rows: Keys, data: str, new_row: list | None) -> Keys:
    """The keyboard with the row holding the button `data` replaced (None: unchanged; []: taken away)."""
    if new_row is None:
        return rows
    out = []
    for row in rows:
        if any(d == data for _, d in row):
            if new_row:
                out.append(list(new_row))
        else:
            out.append(row)
    return out


def relabel(rows: Keys, data: str, button: tuple | None) -> Keys:
    if button is None:
        return rows
    return [[tuple(button) if d == data else (t, d) for t, d in row] for row in rows]


_BUSY: set = set()
_LOCK = threading.Lock()


def _answer(tok, query_id, text: str = "", alert: bool = False) -> None:
    try:
        telegram.call(tok, "answerCallbackQuery", {"callback_query_id": query_id, "text": text[:200],
                                                    "show_alert": bool(alert and text)})
    except telegram.SendError as e:                     # a tap answered too late: nothing to do
        log.info("vidur: tap answer: %s", e)


def _edit(tok, chat, message_id, before: Keys, after: Keys) -> None:
    if after == before or message_id is None:
        return
    try:
        telegram.call(tok, "editMessageReplyMarkup", {"chat_id": chat, "message_id": message_id,
                                                      "reply_markup": markup(after)})
    except telegram.SendError as e:
        log.info("vidur: tap edit: %s", e)


def _send_all(tok, chat, items: list) -> None:
    for c in items:
        try:
            send(tok, chat, c)
        except (telegram.SendError, Unsent, OSError) as e:
            log.warning("vidur: tap send: %s", e)


def handle(open_vidur, owner: bool, chat: str, message_id, query_id: str, data: str, rows: Keys,
           now: int | None = None) -> None:
    """One tap, start to end (off Hermes' event loop): answer it, change its buttons, send what it opens, then do
    the slow part and change the buttons again. `open_vidur()` gives (home, settings, conn). Never raises."""
    rows = [[tuple(b) for b in row] for row in rows or []]
    key = (str(chat), message_id, data)
    try:
        home, settings, conn = open_vidur()
    except Exception as e:
        log.warning("vidur: tap: can't open Vidur: %s", e)
        return
    try:
        tok = telegram.token(settings)
        if not owner:
            _answer(tok, query_id, "This button is only for the owner.")
            return
        with _LOCK:
            busy = key in _BUSY
            _BUSY.add(key)
        if busy:
            _answer(tok, query_id, "Working on it, one moment…")
            return
        try:
            try:
                r = tap(settings, conn, home, data, now)
            except (drafts.DraftError, ValueError) as e:
                r = Reply(str(e)[:200], alert=True)
            _answer(tok, query_id, r.toast, r.alert)
            after = r.keys if r.keys is not None else relabel(swap(rows, data, r.row), data, r.button)
            _edit(tok, chat, message_id, rows, after)
            _send_all(tok, chat, r.send)
            if r.job:
                target = r.row[0][1] if r.row else (r.keys[0][0][1] if r.keys and r.keys[0] else data)
                try:
                    r2 = finish(settings, conn, home, r.job)
                except Exception as e:
                    log.warning("vidur: tap work failed: %s", e)
                    r2 = Reply(row=[], send=[Card(keys.scrub(f"That didn't work: {type(e).__name__}: {e}")[:300])])
                done = r2.keys if r2.keys is not None else swap(after, target, r2.row)
                _edit(tok, chat, message_id, after, done)
                _send_all(tok, chat, r2.send)
        finally:
            with _LOCK:
                _BUSY.discard(key)
    except Exception as e:
        log.warning("vidur: tap failed: %s", keys.scrub(str(e)))
    finally:
        conn.close()
