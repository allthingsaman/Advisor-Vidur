"""Music on every Reel (his words, 9 Dec 2026).

"by default add a music to the reel which is popular in India and trending and fit the vibe of that reel. If I have to
change that, I will just say in the chat that replace the music with, I will name music or give a link of a music from
YouTube, and I also state that start the music from this second to that"; "Let's say you by default choose any music to
put on according to the vibe, and if I like your taste I will just post it, and if I don't I would follow my thing.
Like give you a YouTube link, then from a library you download the YouTube audio, then put that part which I want in
that reel."

- The default song (pick): Instagram's own list of about 25 tracks trending in India (instagram.audio, kept 6 hours per
  account); the AI picks the one that fits the Reel's vibe, never one used on that account in the last 3 days.
  Instagram puts it on the Reel when it goes out (at its time or on his ▶ Post now; it plays from its start). When anything fails, the Reel comes
  exactly as before, with no song: a song never holds a Reel back.
- His own song (change(), the chat tool vidur_reel_music):
  - a song name found in Instagram's music: put on by Instagram; with his seconds, its file is mixed in instead;
  - a YouTube link, or a name Instagram doesn't have: YouTube answers the server "Sign in to confirm you're not a bot",
    and Vidur doesn't try to get around that, so the request waits here and his laptop downloads only that part of
    the song (scripts/music.sh, every 2 minutes: `music todo`, then `music done ID` or `music failed ID "reason"`);
  - a song file he sent in the chat: mixed in at once;
  - "none" (only its own sound) and "steps" (the steps to post it by hand).
  A mixed song replaces the Reel's video (its own video is kept for 🔇 No song), and the Reel's card comes to his chat
  again with its buttons. Nothing is posted until he taps.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .. import ai, db, instagram, keys, net
from ..words import cut

log = logging.getLogger("vidur")

CACHE_HOURS = 6                   # the trending list is read again after this
FRESH_DAYS = 3                    # a song used on an account is not picked again for it for this long
LAPTOP_MINUTES = 10               # the laptop is "off" when it hasn't asked for songs for this long
LAPTOP_PART = 60                  # seconds the laptop downloads when he named no end
MOST = 90                         # seconds of song at most (reel.SONG_MOST)
SENT_MINUTES = 30                 # a song file he sent counts for this long
WITH_SOUND = {"audio_volume": 70, "video_volume": 60}     # the Reel has its own sound: both heard
SILENT = {"audio_volume": 100, "video_volume": 1}         # the Reel is silent: the song alone

AUDIO_EXT = frozenset(".mp3 .m4a .aac .wav .flac .ogg .oga .opus .wma .amr".split())
VIDEO_EXT = frozenset(".mp4 .mov .webm .mkv .avi .m4v .3gp".split())
VOICE_EXT = frozenset(".ogg .oga .opus".split())           # Telegram's voice notes: never taken for a song
CACHES = ("cache/audio", "cache/videos", "cache/documents", "audio_cache", "video_cache", "document_cache")
INBOX = Path("music") / "in"      # inside Vidur's data folder: the songs waiting to be mixed in

NONE_WORDS = frozenset({"none", "no", "no song", "no music", "nothing", "off", "remove", "remove the song",
                        "remove song", "silent", "own sound", "its own sound", "without song", "without music"})
STEPS_WORDS = frozenset({"steps", "step", "by hand", "manual", "manually", "guide", "post by hand", "the steps"})
FILE_WORDS = frozenset({"file", "the file", "this file", "my file", "attached", "attachment", "the song i sent",
                        "this song", "sent file", "audio", "the audio", "video", "the video"})
FILLER = frozenset("song songs music the a an by from track audio official video lyrics lyrical full use put play "
                   "this that ka ki ke".split())

LINK = re.compile(r"https?://[^\s<>\"']+", re.I)
YOUTUBE = re.compile(r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com/(?:watch\?|shorts/|live/)|youtu\.be/)\S+", re.I)
CLOCK = r"\d{1,2}:\d{2}(?::\d{2})?"
SPAN = re.compile(rf"(?:from\s+)?({CLOCK})\s*(?:to|-|–|till|until)\s*({CLOCK})|from\s+({CLOCK})", re.I)
MARKS = re.compile(r"\[User sent (?P<kind>audio|a video|a file): (?P<path>[^\]]+)\]"
                   r"|\[The user sent (?:an audio file attachment|a video attachment|a document): '(?P<name>[^']*)'\. "
                   r"It is saved at: (?P<path2>.+?)\. Its ")

PICK_SYSTEM = (
    "You choose the background song for an Instagram Reel of an Indian page for viewers aged 16 to 30. You get the "
    "Reel and a numbered list of songs trending on Instagram in India right now. You can't hear them: judge only from "
    "what you know about each song and its singer. A stock music track (marked so) has a title that says nothing about "
    "its mood, so never pick one for its title's words.\n"
    "Rules:\n"
    "- NEVER a devotional song (a bhajan, aarti, kirtan, naat, qawwali to God, or a god's name in the title) on any "
    "Reel: a song of faith under a joke mocks a religion.\n"
    "- A song most Indian viewers know and that fits the mood (a hit, a viral Reel audio) beats an unknown one. When you "
    "don't know any Indian song on the list well enough to be sure of its mood, pick the stock track whose kind of "
    "music fits best (upbeat, chill, dramatic), from what you know of it, or the most neutral upbeat one.\n"
    "- Don't put a sad or romantic song on a funny Reel, or a party song on serious news, unless that contrast is "
    "itself the joke and most viewers would get it.\n"
    "{guide}"
    'Answer only with JSON: {{"vibe": "<the Reel\'s vibe in a few words>", "pick": <the song\'s number>, '
    '"why": "<one short line in simple English>"}}')
SOUNDS_CARD = "reel-sounds.md"   # in cards/ (12 Dec 2026, his word: "see the same vibe, the same kind of meme, and from
#                                  there you could take inspiration of what sound to put"): the kinds of sound Indian meme
#                                  Reels put under each vibe, from research
PICK_PROMPT = ("THE REEL\nWhat it is: {what}\nIts mood: {mood}\nIts own sound: {sound}\nCaption: {caption}\n\n"
               "SONGS TRENDING ON INSTAGRAM IN INDIA\n{listing}\n\nWhich one song fits this Reel best?")


# A song of faith never goes under a Reel (his line: never mock a religion), whatever the AI says (9 Dec 2026: the
# trending list held a Krishna bhajan). Read in the title (a singer's name like Shankar Mahadevan or Ali Zafar
# says nothing), Roman and Devanagari.
DEVOTIONAL = re.compile(
    r"\b(bhajan|aarti|arti|kirtan|keertan|naat|naath|hamd|qawwali|mantra|chalisa|stuti|vandana|stotram|shabad|gurbani"
    r"|ram|rama|shri ?ram|siya ?ram|krishna|krishn|kanha|kanhaiya|shyam|govind|gopal|radhe|radha|shiv|shiva|shankar"
    r"|mahadev|bholenath|bhole|hanuman|bajrang|bala ?ji|ganesh|ganpati|ganapati|durga|mata|maiya|ambe|sai ?baba"
    r"|waheguru|allah|khwaja|maula|jesus|yeshu|masih|chhath|chhathi|chhathi ?maiya|suraj ?dev|surya ?dev|dinanath"
    r"|devi ?maa|sherawali|jai ?mata)\b"
    r"|भजन|आरती|कीर्तन|राम|कृष्ण|कान्हा|कन्हैया|श्याम|गोविंद|राधे|राधा|शिव|शंकर|महादेव|भोले|हनुमान|बजरंग|गणेश|गणपति"
    r"|दुर्गा|माता|मैया|साईं|वाहेगुरु|अल्लाह|ख्वाजा|मौला", re.I)


def devotional(t: dict) -> bool:
    return bool(DEVOTIONAL.search(t.get("title") or ""))


class MusicError(Exception):
    """What he asked can't be done as asked. The text is for him, in plain words."""


def on(settings) -> bool:
    """A trending song on every new Reel (instagram.reels.music.on, default true)."""
    return settings.get("instagram.reels.music.on") is not False


def volumes(sound: bool) -> dict:
    """How loud the song and the Reel's own sound are when Instagram puts the song on (1-100 each)."""
    return dict(WITH_SOUND if sound else SILENT)


# --- Instagram's music ---------------------------------------------------------------------------------------------

def _track(t: dict, origin: str) -> dict:
    return {"audio_id": str(t.get("audio_id") or ""), "title": cut(t.get("title") or "", 120),
            "artist": cut(t.get("display_artist") or "", 120),
            "seconds": round(int(t.get("duration_in_ms") or 0) / 1000, 1),
            "link": str(t.get("on_platform_audio_preview_link") or ""),
            "download_url": str(t.get("download_url") or ""), "from": origin}


def trending(settings, conn, home, slug: str, now: int) -> list[dict]:
    """The tracks trending on Instagram in India, for this account, read at most every CACHE_HOURS. Raises
    instagram.InstagramError or net.NetError when the list can't be read."""
    key = f"music_trending:{slug}"
    kept = db.get_meta(conn, key) or {}
    if kept.get("tracks") and now - int(kept.get("at") or 0) < CACHE_HOURS * 3600:
        return kept["tracks"]
    tracks = [_track(t, "trending") for t in instagram.audio(settings, conn, home, slug)]
    if tracks:
        db.set_meta(conn, key, {"at": now, "tracks": tracks})
        conn.commit()
    return tracks


def search(settings, conn, home, slug: str, words: str) -> list[dict]:
    """Tracks of Instagram's music (Meta's Sound Collection) for his words, each with a download link that lasts about a
    day and a half. Raises instagram.InstagramError or net.NetError."""
    return [_track(t, "search") for t in instagram.audio(settings, conn, home, slug, search=words)]


def used_lately(conn, slug: str, now: int) -> set[str]:
    """The songs on this account's Reels of the last FRESH_DAYS (waiting, being posted or posted with the song)."""
    ids = set()
    for (m,) in conn.execute("SELECT music FROM reels WHERE account = ? AND music IS NOT NULL AND state IN "
                             "('waiting', 'posting', 'posted') AND COALESCE(posted_at, made_at) >= ?",
                             (slug, now - FRESH_DAYS * 86400)):
        try:
            got = json.loads(m or "{}")
        except ValueError:
            continue
        if isinstance(got, dict) and got.get("audio_id") and got.get("posted_song", True):
            ids.add(str(got["audio_id"]))
    return ids


def guide(home) -> str:
    """The sound card's guide for the picker's system prompt ('' with no card)."""
    p = Path(home) / "cards" / SOUNDS_CARD if home else None
    try:
        text = p.read_text(encoding="utf-8").strip() if p and p.is_file() else ""
    except OSError:
        text = ""
    text = re.sub(r"(?s)^# .*?\n(?=## )", "", text)[:5000]          # the card's title and his words stay out
    return (f"\nHOW INDIAN MEME REELS CHOOSE THEIR SOUND (a guide from research, not rules: first name the Reel's "
            f"vibe, then pick the song on the list whose kind of sound fits that vibe best):\n{text}\n\n"
            if text else "")


def _choose(settings, pool, tracks: list, info: dict, sound: bool, ask=None, home=None) -> tuple[dict, str] | None:
    """The AI's pick of the one track that fits the Reel: (track, why), or None when its answer can't be used."""
    listing = "\n".join(f"{n}. {t['title']} by {t['artist'] or 'unknown'}"
                        + (" (stock music)" if t.get("download_url") else "") + f", {clock(t.get('seconds'))}"
                        for n, t in enumerate(tracks, 1))
    prompt = PICK_PROMPT.format(what=cut(info.get("what") or "a Reel", 300), mood=cut(info.get("mood") or "-", 80),
                                sound="yes (the song plays over it, a little louder)" if sound else "none",
                                caption=cut(info.get("caption") or "-", 600), listing=listing)
    got, _ = (ask or ai.ask_json)(prompt, settings=settings, pool=pool, role="meme_judge",
                                  system=PICK_SYSTEM.format(guide=guide(home)),
                                  max_out=1500, temperature=0.3)
    n = got.get("pick") if isinstance(got, dict) else None
    if isinstance(n, str) and n.strip().isdigit():
        n = int(n.strip())
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(tracks):
        return None
    return tracks[n - 1], cut(str(got.get("why") or ""), 200)


def pick(settings, conn, home, slug: str, info: dict, sound: bool, now: int | None = None, pool=None, ask=None,
         exclude=()) -> dict | None:
    """The default song for a Reel: of the tracks trending in India now, the one the AI says fits the Reel's vibe
    (info: what, caption, mood), skipping the ones used on this account in the last FRESH_DAYS and `exclude` (the ones
    he already turned down with 🔁 Other song). Returns the Reel's music, or None when there is none to give (the list
    or the AI failed): then the Reel goes as before."""
    now = int(now if now is not None else time.time())
    try:
        skip = used_lately(conn, slug, now) | {str(x) for x in exclude or ()}
        tracks = [t for t in trending(settings, conn, home, slug, now)
                  if t["audio_id"] not in skip and not devotional(t)]
        if not tracks:
            return None
        pool = pool or keys.KeyPool.from_env(settings, conn)
        got = _choose(settings, pool, tracks, info, sound, ask, home=home)
        if not got:
            return None
        t, why = got
        return {"source": "instagram", "from": "trending", "audio_id": t["audio_id"], "title": t["title"],
                "artist": t["artist"], "link": t["link"], "seconds": t["seconds"], **volumes(sound), "why": why}
    except Exception as e:                    # a song is an extra: the Reel never waits for it
        log.warning("vidur: no song for the Reel: %s", keys.scrub(str(e))[:200])
        return None


def match(name: str, tracks: list) -> dict | None:
    """The track whose title is the song he named (the artist's name may be in his words too), else None."""
    want = set(_words(name)) - FILLER
    best, top = None, 0.0
    for t in tracks:
        title = set(_words(re.sub(r"[(\[].*?[)\]]", " ", t.get("title") or ""))) - FILLER
        if not title:
            continue
        artist = set(_words(t.get("artist") or ""))
        core = want - (artist - title)                     # his words without the artist's name
        share = len(core & title)
        if not core or share < 0.75 * len(title) or share < 0.75 * len(core):
            continue
        score = share / len(title | core) + (0.1 if artist & want else 0)
        if score > top:
            best, top = t, score
    return best


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9ऀ-ॿ]+", str(text or "").lower())


# --- the card's song line ------------------------------------------------------------------------------------------

def clock(s) -> str:
    """Seconds as he writes them: 45 -> 0:45, 62 -> 1:02, 3725 -> 1:02:05."""
    s = int(round(float(s or 0)))
    h, rest = divmod(s, 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60}:{rest % 60:02d}"


def span(start=None, end=None) -> str:
    if end is not None:
        return f"{clock(start or 0)} to {clock(end)}"
    return f"from {clock(start)}" if start else "from its start"


def song_line(m: dict, sound: bool) -> str:
    """The card's line about the Reel's song."""
    source = m.get("source")
    if source == "none":
        return ("🔇 No song: you chose its own sound only." if sound else
                "🔇 No song: you chose none, so it goes silent.")
    who = (m.get("title") or "a song") + (f" by {m['artist']}" if m.get("artist") else "")
    part = span(m.get("start"), m.get("end"))
    if source == "instagram" and not m.get("mixed"):
        where = "trending on Instagram" if m.get("from") == "trending" else "from Instagram's music"
        link = m.get("link") or (f"https://www.instagram.com/reels/audio/{m['audio_id']}/" if m.get("audio_id") else "")
        # 10 Dec 2026, his word: "when I play I cannot hear any kind of sound": the song is Instagram's own, put on
        # only when it posts, so the video in the chat is silent; the card says so and links the song
        return (f"🎵 Song: {who} ({where}; it plays from its start). The video here is silent: Instagram puts the "
                "song on when it posts." + (f" Hear it: {link}" if link else ""))
    if source == "instagram":
        return f"🎵 Song: {who} (from Instagram's music), {part}, mixed into the video."
    if source == "youtube" and m.get("link"):
        return f"🎵 Song: your YouTube song, {part}, mixed into the video: {m['link']}"
    if source == "youtube":
        return f"🎵 Song: \"{m.get('title') or 'your song'}\" from YouTube, {part}, mixed into the video."
    named = f" ({m['title']})" if m.get("title") else ""
    return f"🎵 Song: the song you sent{named}, {part}, mixed into the video."


# --- his own song, from the chat (the tool vidur_reel_music) ---------------------------------------------------------

def seconds(text) -> float | None:
    """'45', '45s', '0:45', '1:02:03' -> seconds; None when empty. Raises MusicError when it can't be read."""
    t = re.sub(r"\s*(seconds?|secs?|s)$", "", str(text if text is not None else "").strip().lower()).strip()
    if not t:
        return None
    parts = t.split(":")
    if len(parts) > 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise MusicError(f"I couldn't read the time '{text}': write it like 45 or 0:45.")
    value = 0.0
    for p in parts:
        value = value * 60 + float(p)
    return value


def times(start, end) -> tuple[float | None, float | None]:
    """His start and end as seconds (an end alone starts at 0; MOST seconds at most). Raises MusicError."""
    a, b = seconds(start), seconds(end)
    if b is not None:
        a = a or 0.0
        if b <= a:
            raise MusicError(f"The end ({clock(b)}) must come after the start ({clock(a)}).")
        b = min(b, a + MOST)
    return a, b


def split_times(text: str) -> tuple[str, str, str]:
    """'Kesariya 0:45 to 1:00' -> ('Kesariya', '0:45', '1:00'); 'Kesariya from 1:10' -> ('Kesariya', '1:10', '')."""
    m = SPAN.search(text or "")
    if not m:
        return text, "", ""
    rest = " ".join((text[:m.start()] + " " + text[m.end():]).split())
    return rest, m.group(1) or m.group(3) or "", m.group(2) or ""


def target(conn, ref: str) -> dict:
    """The Reel he means: the number he gave, else his newest Reel waiting for a tap. Raises MusicError."""
    from . import reels
    n = re.search(r"\d+", str(ref or ""))
    if n:
        r = reels.get(conn, n.group(0))
        if r is None:
            raise MusicError(f"There is no Reel #{n.group(0)}.")
    else:
        row = conn.execute("SELECT * FROM reels WHERE state = 'waiting' ORDER BY made_at DESC, id DESC LIMIT 1"
                           ).fetchone()
        if row is None:
            raise MusicError("No Reel is waiting in your chat right now. Each new one comes with a song.")
        r = dict(row)
    if r["state"] != "waiting":
        word = {"posted": "posted", "posting": "being posted", "manual": "yours to post by hand",
                "expired": "let go (no tap in 48 hours)", "failed": "failed"}.get(r["state"], r["state"])
        raise MusicError(f"Reel #{r['id']} is already {word}, so its song can't change now.")
    if not r["path"] or not Path(r["path"]).is_file():
        raise MusicError(f"Reel #{r['id']}'s video is gone (older than 48 hours).")
    return r


def change(settings, conn, home, reel: str, song: str, start: str = "", end: str = "", said: str = "",
           hermes: Path | None = None, now: int | None = None, starter=None, send=None,
           environ: dict | None = None) -> str:
    """His own song for a Reel waiting in his chat (his word, 9 Dec 2026: "replace the music with, I will name music or
    give a link of a music from YouTube, and I also state that start the music from this second to that"). `song`: a
    YouTube link, a song name, "file" (the song he just sent in the chat), "none" or "steps"; start and end: seconds
    or m:ss. `said`: his latest message (where Hermes notes a file he sent). Returns the reply for him. Raises
    MusicError."""
    from . import reels
    now = int(now if now is not None else time.time())
    r = target(conn, reel)
    raw = " ".join(str(song or "").split())
    word = raw.lower().strip(" .!'\"")
    if not raw:
        raise MusicError("Which song? Send a YouTube link with the seconds (like https://youtu.be/xxxx 0:45 to 1:00), "
                         "a song name, or the song as a file.")
    link = LINK.search(raw)
    rest = raw.replace(link.group(0), " ") if link else raw
    if not str(start or "").strip() and not str(end or "").strip():
        rest, start, end = split_times(rest)
    a, b = times(start, end)
    n = r["id"]
    if word in NONE_WORDS:
        reels.set_song(conn, r, {"source": "none", "tried": _tried(r)})
        conn.commit()
        why = reels.resend(settings, conn, home, n, environ=environ, send=send)
        return (f"Reel #{n} has no song now. " + (f"Its card is in your chat again: it goes out with "
                                                   f"{'only its own sound' if r['sound'] else 'no sound'}."
                                                   if not why else f"Its new card could not be sent ({why})."))
    if word in STEPS_WORDS:
        conn.execute("UPDATE reels SET state = 'manual', decided_at = ? WHERE id = ?", (now, n))
        conn.commit()
        text = reels.guide(settings, conn, reels.get(conn, n))
        return (f"The steps to post Reel #{n} by hand are in your chat." if reels.tell(settings, text, environ)
                else text)
    if link:
        url = link.group(0).rstrip(".,!?)")
        if not YOUTUBE.fullmatch(url):
            raise MusicError("I can take a YouTube link, a song name, or a song file you send here.")
        _new_ask(conn, r, "link", url, a, b, now)
        return f"Got it: that YouTube song ({span(a, b)}) for Reel #{n}. " + laptop_line(settings, conn, now)
    if word in FILE_WORDS or raw.startswith(("/", "~")):
        return _from_file(conn, home, r, raw, a, b, said, hermes, now, starter)
    return _by_name(settings, conn, home, r, " ".join(rest.split()) or raw, a, b, now, starter, send, environ)


def _tried(r: dict) -> list:
    from . import reels
    m = reels.song_of(r) or {}
    return [str(x) for x in m.get("tried") or []] + ([str(m["audio_id"])] if m.get("audio_id") else [])


def _by_name(settings, conn, home, r: dict, name: str, a, b, now: int, starter, send, environ) -> str:
    """A song he named: Instagram's own track when it has it (put on by Instagram, or with his seconds its file mixed
    in), else YouTube's first result, downloaded by his laptop."""
    from . import reels
    n = r["id"]
    try:
        found = search(settings, conn, home, r["account"], name)
    except (instagram.InstagramError, net.NetError) as e:
        log.info("vidur: Instagram's music search failed: %s", e)
        found = []
    t = match(name, found)
    who = f"{t['title']} by {t['artist']}" if t and t.get("artist") else (t or {}).get("title")
    if t and a is None:
        reels.set_song(conn, r, {"source": "instagram", "from": "search", "audio_id": t["audio_id"], "title": t["title"],
                                 "artist": t["artist"], "link": t["link"], "seconds": t["seconds"],
                                 **volumes(bool(r["sound"])), "tried": _tried(r)})
        conn.commit()
        why = reels.resend(settings, conn, home, n, environ=environ, send=send)
        return (f"Reel #{n} now has {who} (from Instagram's music; it plays from its start). "
                + ("Its card is in your chat again, with its time." if not why else
                   f"Its new card could not be sent ({why}); it still goes out with this song at its time."))
    if t and t.get("download_url"):
        ask = _new_ask(conn, r, "meta", t["download_url"], a, b, now, title=who)
        start_done(home, ask, starter=starter)
        return (f"Found {who} in Instagram's music. Mixing {span(a, b)} into Reel #{n} now; the new card comes to "
                "your chat in a minute or two.")
    _new_ask(conn, r, "name", name, a, b, now, title=name)
    why = (f"Instagram has {who}, but it can't start at your second" if t else
           f"I didn't find \"{name}\" in Instagram's music")
    return f"{why}, so I'll take it from YouTube ({span(a, b)}) for Reel #{n}. " + laptop_line(settings, conn, now)


def _from_file(conn, home, r: dict, raw: str, a, b, said: str, hermes, now: int, starter) -> str:
    """A song file he sent in the chat: kept in the inbox, then mixed in, in the background."""
    n = r["id"]
    got = sent_file(Path(hermes or Path(home).parent), said, raw, now)
    if got is None:
        raise MusicError(f"I couldn't find a song file from you in the last {SENT_MINUTES} minutes. Send the song (an "
                         "audio or video file) here, then ask again.")
    path, name = got
    ask = _new_ask(conn, r, "file", path.name, a, b, now, title=name)
    box = Path(home) / INBOX
    try:
        box.mkdir(parents=True, exist_ok=True)
        box.chmod(0o700)
        box.parent.chmod(0o700)
        shutil.copy2(path, box / f"{ask}{path.suffix.lower()}")    # Hermes clears its own cache; this copy stays
    except OSError as e:
        _close(conn, ask, "failed", now, str(e))
        raise MusicError(f"I couldn't keep the song you sent ({e}).") from None
    start_done(home, ask, starter=starter)
    return (f"Mixing the song you sent into Reel #{n} ({span(a, b)}) now. The new card comes to your chat in a minute "
            "or two.")


def sent_file(hermes: Path, said: str = "", named: str = "", now: float | None = None) -> tuple[Path, str] | None:
    """The song file he sent: the one his latest message points to (Hermes writes "[The user sent an audio file
    attachment: 'x.mp3'. It is saved at: …/cache/audio/…. Its content …]", or "[User sent audio: …]", "a video",
    "a file"), else the newest audio or video file in Hermes' caches from the last SENT_MINUTES. Only files inside
    Hermes' own caches, and never a voice note. Returns (path, its name) or None."""
    now = float(now if now is not None else time.time())
    hermes = Path(hermes).expanduser()
    roots = []
    for d in CACHES:
        try:
            roots.append((hermes / d).resolve())
        except (OSError, RuntimeError):
            continue

    def usable(p, voice_ok: bool) -> Path | None:
        try:
            real = Path(str(p).strip()).expanduser().resolve()
        except (OSError, RuntimeError):
            return None
        ext = real.suffix.lower()
        if not real.is_file() or ext not in AUDIO_EXT | VIDEO_EXT or (ext in VOICE_EXT and not voice_ok):
            return None
        return real if any(root in real.parents for root in roots) else None

    found = [(named, True, "")] if named.startswith(("/", "~")) else []
    for m in MARKS.finditer(said or ""):
        found.append((m.group("path") or m.group("path2"), m.group("kind") != "audio", m.group("name") or ""))
    for p, voice_ok, name in found:
        real = usable(p, voice_ok)
        if real:
            return real, name or _name_of(real)
    recent = [f for root in roots if root.is_dir() for f in root.rglob("*")
              if f.is_file() and now - f.stat().st_mtime <= SENT_MINUTES * 60 and usable(f, False)]
    if not recent:
        return None
    best = max(recent, key=lambda f: f.stat().st_mtime)
    return best, _name_of(best)


def _name_of(path: Path) -> str:
    """The file's own name from Hermes' cache name ("<id>_<id>_<name>"), else the file's name."""
    parts = path.name.split("_", 2)
    return parts[2] if len(parts) == 3 and parts[0].isalnum() and parts[1].isalnum() else path.name


def laptop_line(settings, conn, now: int) -> str:
    """For a song from YouTube: when it will come, by whether his laptop asked for songs lately."""
    seen = db.get_meta(conn, "music_laptop_seen")
    if seen and now - int(seen) <= LAPTOP_MINUTES * 60:
        return "My helper on your laptop downloads it within 2 minutes; then the new card comes to your chat."
    if seen:
        at = dt.datetime.fromtimestamp(int(seen), settings.tz)
        day = "" if at.date() == dt.datetime.fromtimestamp(now, settings.tz).date() else at.strftime(" on %d %b")
        when = "last seen " + at.strftime("%I:%M %p").lstrip("0") + day
    else:
        when = "not seen yet"
    return (f"Your laptop seems to be off ({when}), and songs from YouTube are downloaded there (YouTube blocks the "
            "server). It will be done when the laptop is on, or send me the song as a file now.")


# --- the requests: kept here, done by his laptop or in the background ---------------------------------------------

def _new_ask(conn, r: dict, kind: str, query: str, a, b, now: int, title: str = "") -> int:
    """Keep his request for the Reel (an older one still waiting is replaced). Returns its id."""
    conn.execute("UPDATE music_asks SET state = 'replaced', done_at = ? WHERE reel_id = ? AND state = 'pending'",
                 (now, r["id"]))
    cur = conn.execute("INSERT INTO music_asks (reel_id, kind, query, title, start_s, end_s, made_at) VALUES "
                       "(?, ?, ?, ?, ?, ?, ?)", (r["id"], kind, query, title or "", a, b, now))
    conn.commit()
    return cur.lastrowid


def _ask(conn, ask_id) -> dict | None:
    row = conn.execute("SELECT * FROM music_asks WHERE id = ?", (int(ask_id),)).fetchone() \
        if str(ask_id).isdigit() else None
    return dict(row) if row else None


def _close(conn, ask_id: int, state: str, now: int, error: str | None = None) -> None:
    conn.execute("UPDATE music_asks SET state = ?, done_at = ?, error = ? WHERE id = ?",
                 (state, now, (error or "")[:300] or None, ask_id))
    conn.commit()


def inbox(home, ask_id: int) -> Path | None:
    """The song file that came for this request (music/in/<id>.<ext>), if any."""
    box = Path(home) / INBOX
    found = sorted(box.glob(f"{int(ask_id)}.*")) if box.is_dir() else []
    return found[0] if found else None


def section(a, b) -> str:
    """The part the laptop downloads, as yt-dlp wants it after its '*': '45-60' (no end: LAPTOP_PART seconds)."""
    a = float(a or 0)
    b = float(b) if b is not None else a + LAPTOP_PART
    return f"{a:g}-{b:g}"


def todo(conn, now: int | None = None) -> list[dict]:
    """What his laptop should download now (`music todo`): the requests from YouTube whose Reel still waits, each with
    the yt-dlp address (a link, or "ytsearch1:<name>") and the part. Asking counts as the laptop being on."""
    now = int(now if now is not None else time.time())
    db.set_meta(conn, "music_laptop_seen", now)
    conn.execute("UPDATE music_asks SET state = 'dropped', done_at = ? WHERE state = 'pending' AND reel_id NOT IN "
                 "(SELECT id FROM reels WHERE state = 'waiting')", (now,))
    rows = conn.execute("SELECT * FROM music_asks WHERE state = 'pending' AND kind IN ('link', 'name') ORDER BY id"
                        ).fetchall()
    conn.commit()
    return [{"id": a["id"], "reel": a["reel_id"],
             "query": a["query"] if a["kind"] == "link" else "ytsearch1:" + " ".join(a["query"].split()),
             "start": a["start_s"], "end": a["end_s"], "section": section(a["start_s"], a["end_s"])} for a in rows]


def start_done(home, ask_id: int, root: Path | None = None, starter=None) -> None:
    """Mix the song in the background (`music done ID`; it takes a minute and the chat tool answers at once). The new
    card, or the reason it failed, comes to his chat by itself. The log is out/music.log."""
    root = root or Path(__file__).resolve().parent.parent.parent
    exe = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
    args = [exe, "-m", "vidur", "--home", str(home), "music", "done", str(int(ask_id))]
    if starter is not None:
        starter(args)
        return
    out = Path(home) / "out" / "music.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "a", encoding="utf-8") as f:
        f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M')} music done {ask_id}\n")
        f.flush()
        subprocess.Popen(args, cwd=str(root), stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True)


def _download(home, a: dict, fetch=None) -> Path | None:
    """An Instagram track's own file (its download link from the search), into the inbox."""
    try:
        r = (fetch or net.get)(a["query"], None, 90)
    except net.NetError as e:
        log.info("vidur: the song's download failed: %s", e)
        return None
    if r.status != 200 or len(r.body) < 10_000:
        return None
    ext = Path(a["query"].split("?")[0]).suffix.lower()
    out = Path(home) / INBOX / f"{a['id']}{ext if ext in AUDIO_EXT else '.m4a'}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(r.body)
    return out


def done(settings, conn, home, ask_id, now: int | None = None, run=subprocess.run, send=None, fetch=None,
         environ: dict | None = None) -> str:
    """The song for a request is here (`music done ID`: the laptop's download, a file he sent, an Instagram track):
    mix its part into the Reel, keep it as the Reel's song, and send the Reel's card again. Returns a line."""
    from . import reel, reels
    now = int(now if now is not None else time.time())
    a = _ask(conn, ask_id)
    if a is None:
        return f"There is no song request #{ask_id}."
    if a["state"] != "pending":
        return f"Song request #{a['id']} is already {a['state']}."
    r = reels.get(conn, a["reel_id"])
    src = inbox(home, a["id"])
    if r is None or r["state"] != "waiting" or not r["path"] or not Path(r["path"]).is_file():
        _close(conn, a["id"], "dropped", now, "the Reel was no longer waiting")
        if src:
            src.unlink(missing_ok=True)
        if r is not None:
            reels.tell(settings, f"Reel #{r['id']} was already decided, so the song you asked for was not used.",
                       environ)
        return f"Song request #{a['id']}: the Reel is no longer waiting; nothing was changed."
    if src is None and a["kind"] == "meta":
        src = _download(home, a, fetch)
    if src is None:
        return _fail(settings, conn, home, a, r, "the song file never arrived", now, environ)
    if a["kind"] in ("link", "name"):              # the laptop sent only his part of the song
        start, end = 0.0, (a["end_s"] - (a["start_s"] or 0)) if a["end_s"] is not None else None
    else:
        start, end = a["start_s"], a["end_s"]
    out = Path(home) / "out" / "instagram" / "reels" / f"reel-{r['id']}-song-{a['id']}.mp4"
    got = reel.music_video(settings, r.get("original") or r["path"], str(src), str(out), start, end,
                           bool(r["sound"]), run=run)
    if not got:
        return _fail(settings, conn, home, a, r, "the song could not be mixed into the video (ffmpeg failed, or the "
                                                 "file has no sound)", now, environ)
    begin = float(a["start_s"] or 0)
    reels.set_song(conn, r, {"source": {"link": "youtube", "name": "youtube", "file": "file", "meta": "instagram"}[
        a["kind"]], "from": a["kind"], "title": a["title"] or "", "link": a["query"] if a["kind"] == "link" else "",
        "start": begin, "end": round(begin + got["seconds"], 2), "mixed": True, "tried": _tried(r)}, video=got["path"])
    _close(conn, a["id"], "done", now)
    src.unlink(missing_ok=True)
    why = reels.resend(settings, conn, home, r["id"], environ=environ, send=send)
    return (f"Reel #{r['id']}: the song is in ({got['seconds']:g} seconds); its new card "
            + ("is in his chat." if not why else f"could not be sent: {why}"))


def _fail(settings, conn, home, a: dict, r: dict, why: str, now: int, environ) -> str:
    """A request that can't be done: closed, its file deleted, and he hears why in his chat."""
    from . import reels
    _close(conn, a["id"], "failed", now, why)
    src = inbox(home, a["id"])
    if src:
        src.unlink(missing_ok=True)
    reels.tell(settings, f"Reel #{r['id']}: {why}. Send me another YouTube link, a song name, or the song as a file.",
               environ)
    return f"Song request #{a['id']} failed: {why}."


def failed(settings, conn, ask_id, reason: str, now: int | None = None, environ: dict | None = None) -> str:
    """His laptop could not download the song (`music failed ID "reason"`): he hears why, in his chat."""
    from . import reels
    now = int(now if now is not None else time.time())
    a = _ask(conn, ask_id)
    if a is None:
        return f"There is no song request #{ask_id}."
    if a["state"] != "pending":
        return f"Song request #{a['id']} is already {a['state']}."
    why = cut(" ".join(str(reason or "no reason given").split()), 200)
    _close(conn, a["id"], "failed", now, why)
    reels.tell(settings, f"Reel #{a['reel_id']}: the song from YouTube could not be downloaded ({why}). Send me "
                         "another link, a song name, or the song as a file.", environ)
    return f"Song request #{a['id']} marked failed."


def command(settings, conn, home, words: list, say) -> int:
    """`python -m vidur music todo | done ID | failed ID "reason"` (his laptop's scripts/music.sh runs these)."""
    what = (words[0] if words else "").lower()
    if what == "todo":
        say(json.dumps(todo(conn), ensure_ascii=False))
        return 0
    if what in ("done", "failed") and len(words) >= 2 and words[1].isdigit():
        say(done(settings, conn, home, words[1]) if what == "done" else
            failed(settings, conn, words[1], " ".join(words[2:])))
        return 0
    say('python -m vidur music todo | done ID | failed ID "reason"')
    return 2
