"""Reels waiting for his tap (1.14.0), each with a song (music on every Reel, 9 Dec 2026).

His words, 8 Dec 2026: "So yes, you can post reels on Instagram"; "for the memes as and post, I don't want to post them
silently … before posting you will notify me, and without my approval you will not post that. I will add a song to
that … you need to guide me on that as well … you should give me a button like approve or add music … if I said
approve, then the meme can go. Like some meme doesn't need sound effect, they have inbuilt sound effects."

And 9 Dec 2026: "by default add a music to the reel which is popular in India and trending and fit the vibe of that
reel"; "if I like your taste I will just post it, and if I don't I would follow my thing."

So every Reel Vidur makes (a GIF meme, the day's carousel as a video) goes to his chat first, as the video itself, with a
song trending on Instagram in India that fits it (music.py) and four buttons:
- ✅ Approve: Vidur puts the video online and posts it as a Reel with the song (Instagram puts the song on it).
- 🔁 Other song: the next-best trending song; the card comes again.
- 🎵 My song: how to give his own (a YouTube link with the seconds, a song name or a song file, in the chat: the tool
  vidur_reel_music), or "steps" to post it by hand.
- 🔇 No song: posted with only its own sound (the GIF's, or none).
When no song could be found (Instagram's list or the AI failed, or instagram.reels.music.on is false), the card is the
one from before: ✅ Approve (its own sound) and 🎵 Add music (the steps to post it by hand with a song, and the caption
to copy). Cards already in his chat keep working. No tap, no post: after KEEP_HOURS the Reel is let go and its files
deleted.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .. import db, instagram
from . import media, music

KEEP_HOURS = 48
APPROVE, MUSIC = "rp", "rm"                  # ✅ Approve; 🎵 Add music (the steps; cards before 9 Dec 2026)
OTHER, MINE, BARE = "ro", "rs", "rn"         # 🔁 Other song, 🎵 My song, 🔇 No song
REPLACED = "🔁 Replaced by the new card below"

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

YOURS = ("🎵 Your own song for Reel #{id}: send me a YouTube link with the seconds, like: reel {id} song "
         "https://youtu.be/xxxx 0:45 to 1:00; or a song name; or send the song as a file. Or say 'steps' for posting "
         "by hand.")


def keys(rid: int, song: bool = False) -> list:
    """The card's buttons: with a song (or his choice of none), two rows of four; without, the two from before."""
    if not song:
        return [[("✅ Approve", f"vd:{APPROVE}:{rid}"), ("🎵 Add music", f"vd:{MUSIC}:{rid}")]]
    return [[("✅ Approve", f"vd:{APPROVE}:{rid}"), ("🔁 Other song", f"vd:{OTHER}:{rid}")],
            [("🎵 My song", f"vd:{MINE}:{rid}"), ("🔇 No song", f"vd:{BARE}:{rid}")]]


def board(r: dict) -> list:
    return keys(r["id"], bool(song_of(r)))


def get(conn, rid) -> dict | None:
    row = conn.execute("SELECT * FROM reels WHERE id = ?", (int(rid),)).fetchone() if str(rid).isdigit() else None
    return dict(row) if row else None


def song_of(r: dict | None) -> dict | None:
    """The Reel's song (its music column), or None when it has none (a card from before, or none could be found)."""
    try:
        got = json.loads((r or {}).get("music") or "null")
    except ValueError:
        return None
    return got if isinstance(got, dict) and got.get("source") else None


def attached(m: dict | None) -> dict | None:
    """What Instagram needs to put the song on (publish_reel's audio), when the song is Instagram's own and not mixed
    into the video."""
    if not m or m.get("source") != "instagram" or m.get("mixed") or not m.get("audio_id"):
        return None
    return {"audio_id": m["audio_id"], "audio_volume": m.get("audio_volume"), "video_volume": m.get("video_volume")}


def info(r: dict) -> dict:
    """What the song picker reads about the Reel."""
    made = json.loads(r.get("made") or "{}") or {}
    return {"what": made.get("what") or ("a GIF meme" if r["kind"] == "meme" else "the day's carousel as a video"),
            "caption": r.get("caption") or "", "mood": made.get("mood") or ""}


def note(settings, conn, r: dict) -> str:
    """The text on the Reel's card."""
    from . import igpost
    n, sound = r["id"], bool(r["sound"])
    head = f"🎬 Reel #{n} for {igpost.account_name(settings, conn, r['account'])}: {info(r)['what']}"
    tail = f"No tap, no post (it waits {KEEP_HOURS} hours).\n\nCaption:\n{r['caption']}"
    m = song_of(r)
    if m is None:
        sound_line = ("It has its own sound (the clip's), so ✅ Approve posts it as it is." if sound else
                      "It has no sound of its own: ✅ Approve posts it silent; 🎵 Add music is better.")
        return (f"{head}\n{sound_line}\n✅ Approve: I post it now. 🎵 Add music: you post it with a song; I'll send the "
                f"steps. {tail}")
    bare = "with only its own sound" if sound else "silent"
    if m.get("source") == "none":
        return (f"{head}\n{music.song_line(m, sound)}\n✅ Approve: I post it {bare}. 🔁 Other song: I pick a trending "
                f"one. 🎵 My song: use yours. {tail}")
    sound_line = ("The clip's own sound stays under the song." if sound else
                  "It has no sound of its own, so the song is all you hear.")
    return (f"{head}\n{music.song_line(m, sound)}\n{sound_line}\n✅ Approve: I post it with this song. 🔁 Other song: I "
            f"pick another. 🎵 My song: use yours. 🔇 No song: I post it {bare}. {tail}")


def offer(settings, conn, home, account: str, video: str, caption: str, kind: str, sound: bool, what: str,
          made: dict | None = None, draft_id: int | None = None, now: int | None = None,
          environ: dict | None = None, send=None, pick=None, pool=None) -> int | None:
    """Send the Reel to his chat with a song that fits it and its buttons, and keep it waiting. `what` says in a line
    what the Reel is. Returns its id, or None when there is no chat to send it to (then nothing is kept)."""
    from .. import buttons
    from . import telegram
    now = int(now if now is not None else time.time())
    send = send or telegram.send_video
    chat = buttons.home_chat(settings, environ)
    if not chat:
        return None
    made = {**(made or {}), "what": what}
    song = None
    if music.on(settings):                # a song is an extra: when none comes, the card is the one from before
        song = (pick or music.pick)(settings, conn, home, account, {"what": what, "caption": caption,
                                                                    "mood": made.get("mood") or ""},
                                    bool(sound), now, pool=pool)
    cur = conn.execute("INSERT INTO reels (account, kind, path, original, caption, sound, draft_id, made, music, "
                       "made_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (account, kind, video, video, caption, int(bool(sound)), draft_id,
                        json.dumps(made, ensure_ascii=False), json.dumps(song, ensure_ascii=False) if song else None,
                        now))
    rid = cur.lastrowid
    conn.commit()
    r = get(conn, rid)
    try:
        got = send(telegram.token(settings, environ), chat, video, note(settings, conn, r), buttons.markup(board(r)))
    except telegram.SendError as e:
        conn.execute("UPDATE reels SET state = 'failed', error = ? WHERE id = ?", (str(e)[:300], rid))
        conn.commit()
        return None
    _keep_card(conn, rid, got)
    return rid


def _keep_card(conn, rid: int, got) -> None:
    mid = got.get("message_id") if isinstance(got, dict) else None
    if mid:
        conn.execute("UPDATE reels SET message_id = ? WHERE id = ?", (int(mid), rid))
        conn.commit()


def set_song(conn, r: dict, song: dict | None, video: str | None = None) -> None:
    """Keep the Reel's new song. With `video` (the song mixed in), that file becomes the Reel's video; without, the Reel
    goes back to its own video. A mixed video it had before is deleted. Its own video is always kept as `original`."""
    own = r.get("original") or r["path"]
    if r["path"] and r["path"] not in (own, video):
        Path(r["path"]).unlink(missing_ok=True)
    conn.execute("UPDATE reels SET music = ?, path = ?, original = ? WHERE id = ?",
                 (json.dumps(song, ensure_ascii=False) if song else None, video or own, own, r["id"]))


def resend(settings, conn, home, rid: int, environ: dict | None = None, send=None, old: bool = True) -> str:
    """Send the Reel's card again (its song changed), with its buttons; the old card's buttons are retired (`old`).
    Returns "" when it went, else why not."""
    from .. import buttons
    from . import telegram
    send = send or telegram.send_video
    r = get(conn, rid)
    try:
        chat = buttons.home_chat(settings, environ)
        if not chat:
            return "there is no chat to send it to"
        tok = telegram.token(settings, environ)
        got = send(tok, chat, r["path"], note(settings, conn, r), buttons.markup(board(r)))
    except (telegram.SendError, OSError) as e:
        return str(e)[:200]
    if old and r.get("message_id"):
        try:
            telegram.call(tok, "editMessageReplyMarkup", {"chat_id": chat, "message_id": r["message_id"],
                                                          "reply_markup": buttons.markup([[(REPLACED, buttons.OK)]])})
        except telegram.SendError:
            pass                                    # an old card that can't change still acts on the same Reel
    _keep_card(conn, rid, got)
    return ""


def tell(settings, text: str, environ: dict | None = None) -> bool:
    """A line to his chat (what happened to a song he asked for). True when it went."""
    from .. import buttons, keys
    from . import telegram
    try:
        chat = buttons.home_chat(settings, environ)
        if not chat:
            return False
        telegram.send(telegram.token(settings, environ), chat, keys.scrub(text)[:4000])
        return True
    except (telegram.SendError, OSError):
        return False


def guide(settings, conn, r: dict) -> str:
    """The steps to post the Reel by hand with a song in the Instagram app, and its caption."""
    from . import igpost
    theme = (json.loads(r["made"] or "{}") or {}).get("mood") or ""
    return GUIDE.format(id=r["id"], account=igpost.account_name(settings, conn, r["account"]),
                        tip=f" (this one is {theme})" if theme else "",
                        sound=("Lower the clip's own sound (Volume, Original audio) so the song carries it, or keep "
                               "both if the clip's sound is the joke." if r["sound"] else
                               "The clip has no sound, so the song is all the audio."),
                        caption=r["caption"])


def tap(settings, conn, what: str, value: str, now: int | None = None):
    """His tap on a Reel's card: ✅ Approve and 🔇 No song start the posting and 🔁 Other song the search (the slow
    parts are finish()), 🎵 My song says how to give his own, 🎵 Add music (older cards) sends the steps."""
    from ..buttons import OK, WAIT, Card, Reply
    now = int(now if now is not None else time.time())
    r = get(conn, value)
    if r is None:
        return Reply("This Reel is no longer here.", alert=True)
    n = r["id"]
    done = {"posted": f"✅ Reel #{n} posted", "manual": f"🎵 Reel #{n}: yours to post", "posting": f"⏳ #{n} posting…",
            "expired": f"⌛ Reel #{n} let go", "failed": f"✖ Reel #{n} failed"}
    if r["state"] != "waiting":
        return Reply(done.get(r["state"], "Already decided."), alert=True, keys=[[(done.get(r["state"], "Done"), OK)]])
    if not r["path"] or not Path(r["path"]).is_file():
        conn.execute("UPDATE reels SET state = 'expired', decided_at = ? WHERE id = ?", (now, n))
        conn.commit()
        return Reply(f"Reel #{n}'s video is gone (older than {KEEP_HOURS} hours).", alert=True,
                     keys=[[(done["expired"], OK)]])
    if what == MUSIC:
        conn.execute("UPDATE reels SET state = 'manual', decided_at = ? WHERE id = ?", (now, n))
        conn.commit()
        return Reply(f"Reel #{n} is yours to post with a song: the steps are below.",
                     keys=[[(done["manual"], OK)]], send=[Card(guide(settings, conn, r))])
    if what == MINE:
        return Reply("How to give your own song: see below.", send=[Card(YOURS.format(id=n))])
    if what == OTHER:
        return Reply("Finding another song…", keys=[[("⏳ Finding another song…", f"{WAIT}:r{n}")]],
                     job=("reelsong", n))
    m = song_of(r) if what == APPROVE else None
    conn.execute("UPDATE reels SET state = 'posting', decided_at = ? WHERE id = ?", (now, n))
    conn.commit()
    title = m.get("title") if m and m.get("source") != "none" else ""
    return Reply(f"Posting Reel #{n}{' with ' + title if title else ''} (Instagram takes a few minutes with a video)…",
                 keys=[[(done["posting"], f"{WAIT}:r{n}")]], job=("reel" if what == APPROVE else "reelbare", n))


def finish(settings, conn, home, what: str, rid, now: int | None = None, pick=None, send=None):
    """The slow part of a tap: posting (with the song, or with only its own sound), or finding another song."""
    from ..buttons import OK, Card, Reply
    rid = int(rid)
    if what == "reelsong":
        return _other(settings, conn, home, rid, now, pick, send)
    try:
        r = post(settings, conn, home, rid, now=now, song=(what == "reel"))
    except instagram.SongRefused as e:
        return Reply(keys=board(get(conn, rid)), send=[Card(
            f"Reel #{rid} was not posted. Instagram refused the song: {e}. Tap 🔇 No song to post without it, or "
            "🎵 My song.")])
    except (instagram.InstagramError, media.MediaError) as e:
        r = get(conn, rid)
        more = " Or tap 🔇 No song to post it without the song." if what == "reel" and attached(song_of(r)) else ""
        return Reply(keys=board(r), send=[Card(f"Reel #{rid} was not posted: {e} Tap again to retry.{more}")])
    return Reply(keys=[[(f"✅ Reel #{rid} posted", OK)]],
                 send=[Card(f"Reel #{rid} is live: {r['link']}" if r.get("link") else f"Reel #{rid} is live.")])


def _other(settings, conn, home, rid: int, now, pick, send):
    """🔁 Other song: the next-best trending song (never one he turned down), and the card again."""
    from ..buttons import Card, OK, Reply
    now = int(now if now is not None else time.time())
    r = get(conn, rid)
    if r is None or r["state"] != "waiting":
        return Reply(keys=[], send=[Card(f"Reel #{rid} is no longer waiting.")])
    m = song_of(r) or {}
    tried = [str(x) for x in m.get("tried") or []] + ([str(m["audio_id"])] if m.get("audio_id") else [])
    new = (pick or music.pick)(settings, conn, home, r["account"], info(r), bool(r["sound"]), now, exclude=tried)
    if not new:
        return Reply(keys=board(r), send=[Card(f"I found no other trending song for Reel #{rid} right now. Tap "
                                                "🎵 My song to give yours.")])
    set_song(conn, r, {**new, "tried": tried})
    conn.commit()
    why = resend(settings, conn, home, rid, send=send, old=False)
    if why:
        return Reply(keys=board(get(conn, rid)), send=[Card(
            f"Reel #{rid} now has {new.get('title')} by {new.get('artist')}, but its new card could not be sent "
            f"({why}). ✅ Approve posts it with this song.")])
    return Reply(keys=[[(REPLACED, OK)]])


def post(settings, conn, home, rid: int, put=media.put, publish=None, now: int | None = None,
         song: bool = True) -> dict:
    """The slow part of ✅ Approve (with the Reel's song) and 🔇 No song (`song` false: its own video and sound only):
    the video online, then posted as a Reel. Returns the Reel's row. Raises instagram.InstagramError (SongRefused when
    Instagram won't take the song) or media.MediaError: the Reel goes back to waiting, so he can tap again."""
    publish = publish or instagram.publish_reel
    now = int(now if now is not None else time.time())
    r = get(conn, rid)
    m = song_of(r)
    audio = attached(m) if song else None
    own = r.get("original")
    video = r["path"] if song or not own or not Path(own).is_file() else own
    try:
        url = put(settings, home, video, now)
        db.release()
        got = publish(settings, conn, home, r["account"], url, r["caption"], **({"audio": audio} if audio else {}))
    except (instagram.InstagramError, media.MediaError) as e:
        conn.execute("UPDATE reels SET state = 'waiting', error = ? WHERE id = ?", (str(e)[:300], rid))
        conn.commit()
        raise
    if m:
        m["posted_song"] = bool(song and m.get("source") != "none")
    conn.execute("UPDATE reels SET state = 'posted', posted_at = ?, media_id = ?, link = ?, error = NULL, music = ? "
                 "WHERE id = ?", (now, got.get("id"), got.get("link"),
                                  json.dumps(m, ensure_ascii=False) if m else r.get("music"), rid))
    if r["draft_id"]:
        made_row = conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (r["draft_id"],)).fetchone()
        if made_row:
            made = json.loads(made_row["made"] or "{}")
            made["reel"] = {**(made.get("reel") or {}), "posted_at": now, "link": got.get("link")}
            conn.execute("UPDATE ig_posts SET made = ? WHERE draft_id = ?", (json.dumps(made, ensure_ascii=False),
                                                                             r["draft_id"]))
    conn.commit()
    for f in {r["path"], own} - {None, ""}:
        Path(f).unlink(missing_ok=True)                   # it is online and posted now
    return get(conn, rid)


def tidy(conn, now: int | None = None) -> int:
    """Let go of Reels with no tap for KEEP_HOURS (their videos deleted), and of a manual Reel's video after a day.
    Returns how many were let go."""
    now = int(now if now is not None else time.time())
    gone = 0
    for r in conn.execute("SELECT id, path, original, state, made_at, decided_at FROM reels WHERE state IN "
                          "('waiting', 'manual') AND path IS NOT NULL").fetchall():
        old = (r["state"] == "waiting" and now - r["made_at"] > KEEP_HOURS * 3600) or \
              (r["state"] == "manual" and now - (r["decided_at"] or r["made_at"]) > 86400)
        if not old:
            continue
        for f in {r["path"], r["original"]} - {None, ""}:
            Path(f).unlink(missing_ok=True)
        conn.execute("UPDATE reels SET path = NULL, original = NULL, state = CASE WHEN state = 'waiting' THEN "
                     "'expired' ELSE state END WHERE id = ?", (r["id"],))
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
