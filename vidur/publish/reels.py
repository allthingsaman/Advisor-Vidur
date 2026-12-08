"""Reels waiting for his tap (1.14.0).

His words, 8 Dec 2026: "So yes, you can post reels on Instagram"; "for the memes as and post, I don't want to post them
silently … before posting you will notify me, and without my approval you will not post that. I will add a song to
that … you need to guide me on that as well … you should give me a button like approve or add music … if I said
approve, then the meme can go. Like some meme doesn't need sound effect, they have inbuilt sound effects."

So every Reel Vidur makes (a GIF meme, the day's carousel as a video) goes to his chat first, as the video itself with
two buttons:
- ✅ Approve: Vidur puts the video online and posts it as a Reel, with its own sound (the GIF's, or none).
- 🎵 Add music: nothing is posted; he gets the steps to post it by hand in the Instagram app with a song (Instagram's
  API can't add music), and the caption to copy.
No tap, no post: after KEEP_HOURS the Reel is let go and its file deleted.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .. import db, instagram
from . import media

KEEP_HOURS = 48
APPROVE, MUSIC = "rp", "rm"

GUIDE = (
    "🎵 Post Reel #{id} with a song, by hand:\n"
    "1. Save the video above: open it, tap ⋮ (top right), then Save to gallery.\n"
    "2. Open Instagram on {account}, tap +, then Reel, and pick the video.\n"
    "3. Tap the music note (Audio). Pick a song from Trending (the arrow ↗ marks songs on the rise), or search one "
    "whose words fit the joke{tip}.\n"
    "4. Drag the song so its best part starts with the video. {sound}\n"
    "5. Tap Next, paste the caption below, and keep \"Also share to feed\" on. If you see \"Trial\", turn it on to "
    "show the Reel to non-followers first.\n"
    "6. Share. That's it: I'll count it like any other post.\n\n"
    "Caption, ready to copy:\n\n{caption}")


def keys(rid: int) -> list:
    return [[("✅ Approve", f"vd:{APPROVE}:{rid}"), ("🎵 Add music", f"vd:{MUSIC}:{rid}")]]


def get(conn, rid) -> dict | None:
    row = conn.execute("SELECT * FROM reels WHERE id = ?", (int(rid),)).fetchone() if str(rid).isdigit() else None
    return dict(row) if row else None


def offer(settings, conn, home, account: str, video: str, caption: str, kind: str, sound: bool, what: str,
          made: dict | None = None, draft_id: int | None = None, now: int | None = None,
          environ: dict | None = None, send=None) -> int | None:
    """Send the Reel to his chat with ✅ Approve and 🎵 Add music, and keep it waiting. `what` says in a line what the
    Reel is. Returns its id, or None when there is no chat to send it to (then nothing is kept)."""
    from .. import buttons
    from . import igpost, telegram
    now = int(now if now is not None else time.time())
    send = send or telegram.send_video
    chat = buttons.home_chat(settings, environ)
    if not chat:
        return None
    cur = conn.execute("INSERT INTO reels (account, kind, path, caption, sound, draft_id, made, made_at) VALUES "
                       "(?, ?, ?, ?, ?, ?, ?, ?)", (account, kind, video, caption, int(bool(sound)), draft_id,
                                                    json.dumps(made or {}, ensure_ascii=False), now))
    rid = cur.lastrowid
    conn.commit()
    name = igpost.account_name(settings, conn, account)
    sound_line = ("It has its own sound (the clip's), so ✅ Approve posts it as it is." if sound else
                  "It has no sound of its own: ✅ Approve posts it silent; 🎵 Add music is better.")
    note = (f"🎬 Reel #{rid} for {name}: {what}\n{sound_line}\n✅ Approve: I post it now. 🎵 Add music: you post it with "
            f"a song; I'll send the steps. No tap, no post (it waits {KEEP_HOURS} hours).\n\nCaption:\n{caption}")
    try:
        send(telegram.token(settings, environ), chat, video, note, buttons.markup(keys(rid)))
    except telegram.SendError as e:
        conn.execute("UPDATE reels SET state = 'failed', error = ? WHERE id = ?", (str(e)[:300], rid))
        conn.commit()
        return None
    return rid


def tap(settings, conn, what: str, value: str, now: int | None = None):
    """His tap on a Reel's card: Approve starts the posting (the slow part is post()), Add music sends the steps."""
    from ..buttons import OK, WAIT, Card, Reply
    from . import igpost
    now = int(now if now is not None else time.time())
    r = get(conn, value)
    if r is None:
        return Reply("This Reel is no longer here.", alert=True)
    n = r["id"]
    done = {"posted": f"✅ Reel #{n} posted", "manual": f"🎵 Reel #{n}: yours to post", "posting": f"⏳ #{n} posting…",
            "expired": f"⌛ Reel #{n} let go", "failed": f"✖ Reel #{n} failed"}
    if r["state"] != "waiting":
        return Reply(done.get(r["state"], "Already decided."), alert=True, row=[(done.get(r["state"], "Done"), OK)])
    if not r["path"] or not Path(r["path"]).is_file():
        conn.execute("UPDATE reels SET state = 'expired', decided_at = ? WHERE id = ?", (now, n))
        conn.commit()
        return Reply(f"Reel #{n}'s video is gone (older than {KEEP_HOURS} hours).", alert=True,
                     row=[(done["expired"], OK)])
    if what == MUSIC:
        conn.execute("UPDATE reels SET state = 'manual', decided_at = ? WHERE id = ?", (now, n))
        conn.commit()
        theme = (json.loads(r["made"] or "{}") or {}).get("mood") or ""
        text = GUIDE.format(id=n, account=igpost.account_name(settings, conn, r["account"]),
                            tip=f" (this one is {theme})" if theme else "",
                            sound=("Lower the clip's own sound (Volume, Original audio) so the song carries it, or "
                                   "keep both if the clip's sound is the joke." if r["sound"] else
                                   "The clip has no sound, so the song is all the audio."),
                            caption=r["caption"])
        return Reply(f"Reel #{n} is yours to post with a song: the steps are below.",
                     row=[(done["manual"], OK)], send=[Card(text)])
    conn.execute("UPDATE reels SET state = 'posting', decided_at = ? WHERE id = ?", (now, n))
    conn.commit()
    return Reply(f"Posting Reel #{n} (Instagram takes a few minutes with a video)…",
                 row=[(done["posting"], f"{WAIT}:r{n}")], job=("reel", n))


def post(settings, conn, home, rid: int, put=media.put, publish=None, now: int | None = None) -> dict:
    """The slow part of ✅ Approve: the video online, then posted as a Reel. Returns the Reel's row. Raises
    instagram.InstagramError or media.MediaError (the Reel goes back to waiting, so he can tap again)."""
    publish = publish or instagram.publish_reel
    now = int(now if now is not None else time.time())
    r = get(conn, rid)
    try:
        url = put(settings, home, r["path"], now)
        db.release()
        got = publish(settings, conn, home, r["account"], url, r["caption"])
    except (instagram.InstagramError, media.MediaError) as e:
        conn.execute("UPDATE reels SET state = 'waiting', error = ? WHERE id = ?", (str(e)[:300], rid))
        conn.commit()
        raise
    conn.execute("UPDATE reels SET state = 'posted', posted_at = ?, media_id = ?, link = ?, error = NULL WHERE id = ?",
                 (now, got.get("id"), got.get("link"), rid))
    if r["draft_id"]:
        made_row = conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (r["draft_id"],)).fetchone()
        if made_row:
            made = json.loads(made_row["made"] or "{}")
            made["reel"] = {**(made.get("reel") or {}), "posted_at": now, "link": got.get("link")}
            conn.execute("UPDATE ig_posts SET made = ? WHERE draft_id = ?", (json.dumps(made, ensure_ascii=False),
                                                                             r["draft_id"]))
    conn.commit()
    Path(r["path"]).unlink(missing_ok=True)               # it is online and posted now
    return get(conn, rid)


def tidy(conn, now: int | None = None) -> int:
    """Let go of Reels with no tap for KEEP_HOURS (their videos deleted), and of a manual Reel's video after a day.
    Returns how many were let go."""
    now = int(now if now is not None else time.time())
    gone = 0
    for r in conn.execute("SELECT id, path, state, made_at, decided_at FROM reels WHERE state IN ('waiting', "
                          "'manual') AND path IS NOT NULL").fetchall():
        old = (r["state"] == "waiting" and now - r["made_at"] > KEEP_HOURS * 3600) or \
              (r["state"] == "manual" and now - (r["decided_at"] or r["made_at"]) > 86400)
        if not old:
            continue
        Path(r["path"]).unlink(missing_ok=True)
        conn.execute("UPDATE reels SET path = NULL, state = CASE WHEN state = 'waiting' THEN 'expired' ELSE state "
                     "END WHERE id = ?", (r["id"],))
        gone += 1
    if gone:
        conn.commit()
    return gone


def today(settings, conn, account: str, kind: str, now: int) -> int:
    """How many Reels of this kind were offered for the account today (his day)."""
    import datetime as dt
    day = dt.datetime.fromtimestamp(now, settings.tz).date()
    a = int(dt.datetime.combine(day, dt.time(0), settings.tz).timestamp())
    return conn.execute("SELECT COUNT(*) FROM reels WHERE account = ? AND kind = ? AND made_at >= ?",
                        (account, kind, a)).fetchone()[0]
