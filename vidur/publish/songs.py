"""Songs on posts and memes, as a test (1.21.0).

His words, 16 Dec 2026: "I want to use songs, Instagram songs on post as well … If it's about movie, you could simply
just use any song from the movie, or a song which would match to the vibe of the meme or the vibe of the post … if there
is a sad post … where we shouldn't use any song, then in that case you should not use any song. Or you can use song
there as well, like suppose if someone died and we are posting about rest in peace post, then you could use Chitthi Na
Koi Sandesh type of song"; "we don't know if songs looks good on the post or not … every second post have the song …
half will go in the same old way and half will go with the song, and then we will review that after a week how it's
doing. If it's boosting our reach, then we adapt the thing which is working well"; "song should go on memes too".

What the API allows (checked live, 16 Dec 2026):
- A song goes only on a Reel. A picture post with audio_configuration is refused ("Invalid parameter"), so a post with a
  song goes out as a short Reel of its own card (reel.still), with Instagram putting the song on.
- Only Instagram's list for apps: about 25 trending tracks (some real Indian songs, the rest stock music) and Meta's
  Sound Collection by search. A search by a film song's name finds only stock music, so the film's own song can be used
  only when it is trending; else a song whose kind of sound fits the post, from the trending list or the Sound
  Collection's moods (MOODS, read once a day). A song plays from its start.

The test: each page's news posts (single pictures; a carousel keeps its own Reel) and memes (not the day's experiment)
take turns: one with a song, the next without (turn()). When no song fits one whose turn it is, it goes as a picture and
the next one takes the song's turn, so about half have songs. Its preview card says which, with 🔁 Other song and
🔇 No song. report_lines() compares the two halves (reach, sends and saves per 1,000 reached) for the Sunday review and
`python -m vidur songs`.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

from .. import ai, db, instagram, keys, net
from ..words import cut
from . import music

log = logging.getLogger("vidur")

KINDS = ("news", "meme")
MOODS = ("epic cinematic trailer", "hype energetic", "sad emotional piano", "funny quirky comedy", "suspense dramatic",
         "phonk bass", "lofi chill", "happy celebration dance", "retro nostalgic", "soft romantic",
         "futuristic electronic tech", "intense action")
MOOD_EACH = 6                     # Sound Collection tracks kept per mood word
SHELF_HOURS = 24                  # the moods' tracks are read again after this
FIT_FLOOR = 6                     # a song the AI rates below this (of 10) is no song: the post goes as a picture
REPORT_DAYS = 7
OTHER, NONE = "so", "sn"          # the preview card's 🔁 Other song and 🔇 No song

# A post about deaths of many, a disaster, a crime or an accident gets no song (code decides, before any AI). One person's
# death (a tribute) may get a calm song (his word: "suppose if someone died … Chitthi Na Koi Sandesh type of song").
# Read in the story's title only, never a meme's own words ("Backup bhi crash ho gaya" on the Meta outage meme was taken
# for a tragedy in the laptop trial, 16 Dec 2026), and only words that mean real harm.
NO_SONG = re.compile(r"\b(stampede|(plane|car|bus|train|helicopter|road) (crash|accident)|accident|killed|kills|dead|"
                     r"disaster|blast|explosion|terror(ist)? attack|flood(s|ed|ing)?|earthquake|cyclone|murder\w*|rape\w*|"
                     r"suicide|riots?|massacre|tragedy|victims?|injured|death toll|shot dead|airstrikes?)\b", re.I)

# Tracks too worn out to use (the second fresh review of the laptop trial, 16 Dec 2026: "a very overused meme track").
WORN = re.compile(r"hall of the mountain king", re.I)

PICK_SYSTEM = (
    "You choose the background song for an Instagram post of an Indian page ({page}: {niche}) for viewers aged 16 to "
    "30. The post goes out as a short video of its own card, so the song is all you hear. You get the post and a "
    "numbered list of songs Instagram lets apps use: songs trending on Instagram in India, and stock music from "
    "Instagram's library (each stock track is marked with the mood it was found for). You can't hear them: judge from "
    "what you know of each song and singer, and for stock music from its mood mark and title.\n"
    "How to choose:\n"
    "1. The post's own song first: when the film, series, show or game the post is about has a song on the list (its "
    "title says \"From <that film>\", or you know it is that film's or star's song), pick it and set own to true.\n"
    "2. Otherwise the song whose kind of sound fits the post's feeling best:\n"
    "   - a trailer, a release, a record or a win: big, cinematic or hype;\n"
    "   - a star's death or a farewell: calm and respectful (soft piano or strings, or a sad song everyone knows), "
    "never a gag;\n"
    "   - a fight, a controversy or a flop: tense or dramatic;\n"
    "   - a warning or a safety tip (a scam, malware, a price trap): tense or neutral, never a meme sound;\n"
    "   - a reunion, nostalgia or a warm moment: warm, nostalgic or uplifting, never frantic or a chase;\n"
    "   - a product or tech launch: clean electronic or upbeat;\n"
    "   - a meme: the sound of the meme's own world. A comedy film template (Hera Pheri, Welcome, a dialogue scene) "
    "or an everyday-life joke wants light, quirky comedy; aura, a flex or a clutch wants slow bass or phonk; a mass "
    "hero entry wants big and heroic; awkward or tense moments want suspense. A sad song on a meme only when the "
    "joke itself treats a small loss as a big tragedy (a long wait, a lost match); never on a meme about something "
    "good, because a silent card with a sad song reads as a real sad post.\n"
    "3. Phonk, drift and other edit or meme sounds never go on a news post.\n"
    "4. Judge each stock track by its own title first and its mood mark second: the mark is only the search word it "
    "was found under. A title that sounds quiet, wintry, sad or soft (Snowfall, Memories, Rain) is not hype music, "
    "whatever its mark says.\n"
    "5. A song most Indian viewers know beats an unknown one only when it fits as well; a trending song needs a "
    "reason tied to this post's feeling, not just that it is trending.\n"
    "Never: a devotional song (a bhajan, aarti, Chhath or any song to a god); a party song on sad news; a love song "
    "under a roast; a song whose words fight the post.\n"
    "Answer pick 0 when nothing on the list fits well. Rate the fit of your pick from 1 to 10 honestly: 8+ only when it "
    "clearly suits the post.\n"
    "{guide}"
    'Answer only with JSON: {{"vibe": "<the post\'s feeling in a few words>", "own": <true or false>, '
    '"pick": <the song\'s number, or 0>, "fit": <1-10>, "why": "<one short line in simple English>"}}')
PICK_PROMPT = ("THE POST\nKind: {kind}\nWhat it is about: {what}\n{mood}Its words:\n{caption}\n\n"
               "THE SONGS\n{listing}\n\nWhich one song fits this post best?")


def on(settings) -> bool:
    """The song test (instagram.songs.on, default true)."""
    return settings.get("instagram.songs.on") is not False


def _made(p) -> dict:
    try:
        got = json.loads(p["made"] or "{}") if p else {}
    except (TypeError, ValueError):
        got = {}
    return got if isinstance(got, dict) else {}


def _save(conn, did: int, made: dict) -> None:
    conn.execute("UPDATE ig_posts SET made = ? WHERE draft_id = ?", (json.dumps(made, ensure_ascii=False), did))


def kind_of(conn, p) -> str | None:
    """"news" or "meme" for a post in the test; None for a carousel or the day's experiment (they stay as they are)."""
    if not p:
        return None
    made = _made(p)
    if len([x for x in made.get("carousel") or made.get("carousel_paths") or [] if x]) >= 2:
        return None
    if p["kind"] == "meme":
        from . import experiments
        return None if experiments.of_draft(conn, p["draft_id"]) else "meme"
    return "news"


def turn(conn, slug: str, kind: str, did: int) -> bool:
    """True when this post's turn is the song's: the page's last post of this kind before it in the test went
    without one (or none was in the test yet)."""
    for p in conn.execute("SELECT * FROM ig_posts WHERE account = ? AND draft_id < ? AND made LIKE '%\"song_test\"%' "
                          "ORDER BY draft_id DESC LIMIT 40", (slug, did)):
        if kind_of(conn, p) == kind:
            return _made(p).get("song_test") != "song"
    return True


def used_lately(conn, slug: str, now: int) -> set[str]:
    """Songs on this page's Reels and song posts of the last music.FRESH_DAYS."""
    ids = set(music.used_lately(conn, slug, now))
    for (m,) in conn.execute("SELECT p.made FROM ig_posts p JOIN drafts d ON d.id = p.draft_id WHERE p.account = ? AND "
                             "p.made LIKE '%\"song\"%' AND d.created_at >= ?",
                             (slug, now - music.FRESH_DAYS * 86400)):
        try:
            s = (json.loads(m or "{}") or {}).get("song") or {}
        except ValueError:
            continue
        if isinstance(s, dict) and s.get("audio_id"):
            ids.add(str(s["audio_id"]))
    return ids


def moods(settings, conn, home, slug: str, now: int, find=None) -> list[dict]:
    """Stock tracks of Instagram's library for each mood word (MOODS), read at most once a day per page. A mood that
    can't be read is left out."""
    key = f"song_moods:{slug}"
    kept = db.get_meta(conn, key) or {}
    if kept.get("tracks") and now - int(kept.get("at") or 0) < SHELF_HOURS * 3600:
        return kept["tracks"]
    find = find or (lambda words: music.search(settings, conn, home, slug, words))
    tracks, seen = [], set()
    for mood in MOODS:
        try:
            got = find(mood)
        except (instagram.InstagramError, net.NetError):
            continue
        for t in got[:MOOD_EACH]:
            if t.get("audio_id") and t["audio_id"] not in seen:
                seen.add(t["audio_id"])
                tracks.append({**t, "mood": mood, "from": "library"})
    if tracks:
        db.set_meta(conn, key, {"at": now, "tracks": tracks})
        conn.commit()
    return tracks


def shelf(settings, conn, home, slug: str, now: int, exclude=(), find=None) -> list[dict]:
    """The songs a post may get: the trending list first, then the moods' stock tracks; no devotional song, none used
    on this page lately, none in `exclude`."""
    skip = used_lately(conn, slug, now) | {str(x) for x in exclude or ()}
    out, seen = [], set()
    try:
        trend = music.trending(settings, conn, home, slug, now)
    except (instagram.InstagramError, net.NetError):
        trend = []
    for t in list(trend) + moods(settings, conn, home, slug, now, find):
        if t["audio_id"] in seen or t["audio_id"] in skip or music.devotional(t) or WORN.search(t.get("title") or ""):
            continue
        seen.add(t["audio_id"])
        out.append(t)
    return out


def _listing(tracks: list) -> str:
    rows = []
    for n, t in enumerate(tracks, 1):
        if t.get("mood"):
            where = f"stock music, mood: {t['mood']}"
        else:
            where = "stock music" if t.get("download_url") else "trending in India"
        rows.append(f"{n}. {t['title']} by {t['artist'] or 'unknown'} ({where}, {music.clock(t.get('seconds'))})")
    return "\n".join(rows)


def choose(settings, conn, home, pool, slug: str, info: dict, now: int, exclude=(), ask=None, find=None) -> dict:
    """The song for a post: {"song": music dict} or {"none": why}. info: kind ("news"/"meme"), what, caption, mood,
    page, niche. Never raises: a song is an extra."""
    if NO_SONG.search(str(info.get("what") or "")):
        return {"none": "it is about a tragedy, so it goes without a song"}
    try:
        tracks = shelf(settings, conn, home, slug, now, exclude, find)
        if not tracks:
            return {"none": "Instagram's music list could not be read"}
        mood = f"Its mood: {cut(info['mood'], 120)}\n" if info.get("mood") else ""
        prompt = PICK_PROMPT.format(kind="a meme" if info.get("kind") == "meme" else "a news post",
                                    what=cut(info.get("what") or "-", 300), mood=mood,
                                    caption=cut(info.get("caption") or "-", 700), listing=_listing(tracks))
        system = PICK_SYSTEM.format(page=info.get("page") or "the page", niche=info.get("niche") or "",
                                    guide=music.guide(home))
        pool = pool or keys.KeyPool.from_env(settings, conn)
        got, _ = (ask or ai.ask_json)(prompt, settings=settings, pool=pool, role="meme_judge", system=system,
                                      max_out=1500, temperature=0.3)
    except Exception as e:                    # noqa: BLE001 - the post never waits for its song
        log.warning("vidur: no song for the post: %s", keys.scrub(str(e))[:200])
        return {"none": "no AI model could choose one just now"}
    got = got if isinstance(got, dict) else {}
    n, fit = got.get("pick"), got.get("fit")
    n = int(n) if isinstance(n, (int, str)) and str(n).strip().isdigit() else 0
    fit = int(fit) if isinstance(fit, (int, str)) and str(fit).strip().isdigit() else 0
    why = cut(str(got.get("why") or ""), 200)
    if not 1 <= n <= len(tracks):
        return {"none": why or "no song on Instagram's list fits it"}
    if fit < FIT_FLOOR:
        return {"none": f"the best song fitted only {fit}/10" + (f" ({why})" if why else "")}
    t = tracks[n - 1]
    return {"song": {"source": "instagram", "from": t.get("from") or "trending", "audio_id": t["audio_id"],
                     "title": t["title"], "artist": t["artist"], "link": t.get("link") or "",
                     "seconds": t.get("seconds"), "mood": t.get("mood") or "", **music.volumes(False),
                     "own": bool(got.get("own")), "fit": fit, "vibe": cut(str(got.get("vibe") or ""), 80),
                     "why": why}}


def info_of(settings, conn, p, d: dict) -> dict:
    """What the picker reads about the post."""
    from . import igpost, memes
    made = _made(p)
    kind = kind_of(conn, p) or "news"
    meme = made.get("meme") or {}
    side = memes.side(igpost.accounts_set(settings).get(p["account"]) or {}) if kind == "meme" else ""
    niche = memes.NICHE.get(side) or (igpost.accounts_set(settings).get(p["account"]) or {}).get("topic") or ""
    return {"kind": kind, "what": re.sub(r"^Meme · ", "", str(p["story"] or "")),
            "caption": " / ".join(x for x in (meme.get("setup"), meme.get("punch")) if x) + "\n" + (d.get("text") or "")
            if kind == "meme" else (d.get("text") or ""),
            "mood": meme.get("flip") or "", "page": igpost.account_name(settings, conn, p["account"]), "niche": niche}


def attach(settings, conn, home, pool, did: int, now: int, ask=None, find=None, keep: dict | None = None) -> str:
    """Decide the new post's half of the test and, on the song's turn, choose its song. `keep`: the made of a post
    being made again (a change he asked for), whose half and song stay. Returns its song_test: "song", "plain",
    "song-none" or "" (not in the test)."""
    if not on(settings):
        return ""
    p = conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
    kind = kind_of(conn, p)
    if not kind:
        return ""
    made = _made(p)
    if keep and keep.get("song_test"):
        for k in ("song_test", "song", "song_why", "song_tried"):
            if k in keep:
                made[k] = keep[k]
        _save(conn, did, made)
        conn.commit()
        return made["song_test"]
    if not turn(conn, p["account"], kind, did):
        made["song_test"] = "plain"
    else:
        d = conn.execute("SELECT * FROM drafts WHERE id = ?", (did,)).fetchone()
        got = choose(settings, conn, home, pool, p["account"], info_of(settings, conn, p, dict(d)), now, ask=ask,
                     find=find)
        if got.get("song"):
            made["song_test"], made["song"] = "song", got["song"]
        else:
            made["song_test"], made["song_why"] = "song-none", got.get("none") or ""
    _save(conn, did, made)
    conn.commit()
    return made["song_test"]


def song_of(made: dict) -> dict | None:
    s = made.get("song") if made.get("song_test") == "song" else None
    return s if isinstance(s, dict) and s.get("audio_id") else None


def card_line(conn, did: int) -> str:
    """The preview card's line on the song test ('' when the post is not in it)."""
    p = conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
    made = _made(p)
    t = made.get("song_test")
    if not t:
        return ""
    s = song_of(made)
    if s:
        where = ("its own film's song, trending on Instagram" if s.get("own") else
                 "trending on Instagram in India" if s.get("from") == "trending" else
                 f"stock music from Instagram's library ({s.get('mood')})" if s.get("mood") else "Instagram's music")
        return (f"\n🎵 Song test: this one goes out as a short Reel of the same card with \"{s['title']}\" by "
                f"{s['artist'] or 'unknown'} ({where}; it plays from its start). Why: {s.get('why') or s.get('vibe')}"
                + (f" Hear it: {s['link']}" if s.get("link") else "") + " · 🔇 No song posts the picture.")
    if t == "song-none":
        return f"\n🎵 Song test: no song fitted this one ({made.get('song_why') or 'none fitted'}), so it goes out as " \
               "a picture."
    return "\n🎵 Song test: this one goes out as a picture (the next one gets a song)."


def keys_row(conn, did: int) -> list:
    """🔁 Other song and 🔇 No song for a post going out with a song (else none)."""
    p = conn.execute("SELECT made FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
    if not song_of(_made(p)):
        return []
    return [("🔁 Other song", f"vd:{OTHER}:{did}"), ("🔇 No song", f"vd:{NONE}:{did}")]


def tap(settings, conn, what: str, value: str, now: int | None = None):
    """His tap on a post card's song buttons."""
    from ..buttons import OK, WAIT, Reply
    from . import drafts
    did = int(value) if str(value).isdigit() else 0
    p = conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
    d = drafts.get(conn, did) if p else None
    if not d or d["state"] not in ("new", "shown", "scheduled", "failed"):
        return Reply("This post is no longer waiting.", alert=True)
    made = _made(p)
    if not song_of(made):
        return Reply(f"Post #{did} has no song now.", alert=True)
    if what == NONE:
        made["song_test"], made["song_why"] = "plain-his", "you chose no song"
        _save(conn, did, made)
        conn.commit()
        return Reply(f"Post #{did} goes out as a picture, no song.", row=[(f"🔇 #{did}: no song", OK)])
    return Reply("Finding another song…", row=[("⏳ Finding another song…", f"{WAIT}:s{did}")], job=("postsong", did))


def finish(settings, conn, home, did, now: int | None = None, ask=None, find=None):
    """🔁 Other song: the next best song (never one tried before), said in a new line under the card."""
    from ..buttons import Card, Reply
    from . import drafts
    now = int(now if now is not None else time.time())
    did = int(did)
    p = conn.execute("SELECT * FROM ig_posts WHERE draft_id = ?", (did,)).fetchone()
    made = _made(p)
    old = song_of(made)
    if not old:
        return Reply(row=[], send=[Card(f"Post #{did} has no song now.")])
    tried = [str(x) for x in made.get("song_tried") or []] + [str(old["audio_id"])]
    got = choose(settings, conn, home, None, p["account"], info_of(settings, conn, p, drafts.get(conn, did)), now,
                 exclude=tried, ask=ask, find=find)
    made["song_tried"] = tried
    if got.get("song"):
        made["song"] = got["song"]
    _save(conn, did, made)
    conn.commit()
    s = song_of(made)
    if not got.get("song"):
        return Reply(row=keys_row(conn, did), send=[Card(f"No other song fits post #{did} ({got.get('none')}); it "
                                                         f"keeps \"{s['title']}\". 🔇 No song posts the picture.")])
    return Reply(row=keys_row(conn, did),
                 send=[Card(f"Post #{did} now goes out with \"{s['title']}\" by {s['artist'] or 'unknown'}"
                            + (f" (hear it: {s['link']})" if s.get("link") else "") + f". Why: {s.get('why')}")])


def publish(settings, conn, home, d: dict, p, made: dict, still=None, put=None, reel_post=None) -> dict | None:
    """Post it as a short Reel of its card with its song ({"id", "link"}), or None when it should go as a picture
    instead (no video could be made, or Instagram refused the song); what happened is kept on the post. Raises
    instagram.InstagramError for a failure on Instagram's side (the usual retries), media.MediaError."""
    from . import media, reel, reels
    s = song_of(made)
    if not s or not d.get("image") or not Path(d["image"]).is_file():
        return None
    kind = kind_of(conn, p) or "news"
    out = str(Path(home) / "out" / "instagram" / "reels" / f"song-{d['id']}.mp4")
    video = (still or reel.still)(settings, d["image"], out, reel.STILL_SECONDS.get(kind, 9.0))
    if not video:
        made["song_posted"], made["song_why"] = False, "the video could not be made"
        _save(conn, d["id"], made)
        conn.commit()
        return None
    try:
        url = (put or media.put)(settings, home, video)
        got = (reel_post or instagram.publish_reel)(settings, conn, home, p["account"], url, d["text"],
                                                    audio=reels.attached(s))
    except instagram.SongRefused as e:
        made["song_posted"], made["song_why"] = False, f"Instagram refused the song: {e}"
        _save(conn, d["id"], made)
        conn.commit()
        return None
    finally:
        Path(out).unlink(missing_ok=True)
    made["song_posted"] = True
    _save(conn, d["id"], made)
    conn.commit()
    return got


# --- the review after a week --------------------------------------------------------------------------------------

def rows(conn, slug: str, now: int, days: int = REPORT_DAYS) -> list[dict]:
    """The test's posted posts of the page from the last `days` (each at least a day old, so its numbers settled):
    kind, half ("song" or "picture"), reach, shares, saved, views."""
    out = []
    for r in conn.execute("SELECT p.*, m.reach, m.shares, m.saved, m.views FROM ig_posts p LEFT JOIN ig_media m ON "
                          "m.id = p.media_id WHERE p.account = ? AND p.posted_at BETWEEN ? AND ? AND p.made LIKE "
                          "'%\"song_test\"%'", (slug, now - days * 86400, now - 86400)):
        made = _made(r)
        kind = kind_of(conn, r)
        if not kind:
            continue
        out.append({"kind": kind, "half": "song" if made.get("song_posted") else "picture",
                    "reach": r["reach"], "shares": r["shares"] or 0, "saved": r["saved"] or 0,
                    "views": r["views"]})
    return out


def _middle(xs: list) -> float:
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return 0.0
    k = len(xs) // 2
    return float(xs[k]) if len(xs) % 2 else (xs[k - 1] + xs[k]) / 2


def report_lines(settings, conn, now: int, days: int = REPORT_DAYS) -> list[str]:
    """The song test, per page and kind: the middle reach, and sends and saves per 1,000 people reached, of the posts
    with a song against those without."""
    from . import igpost
    out = []
    for slug in igpost.accounts_set(settings):
        got = rows(conn, slug, now, days)
        if not got:
            continue
        parts = []
        for kind in KINDS:
            line = []
            for half in ("song", "picture"):
                xs = [x for x in got if x["kind"] == kind and x["half"] == half and x["reach"]]
                if not xs:
                    line.append(f"{half}: none with numbers yet")
                    continue
                per = lambda k: _middle([1000 * x[k] / x["reach"] for x in xs])
                line.append(f"{half}: reach {_middle([x['reach'] for x in xs]):g}, {per('shares'):.1f} sends and "
                            f"{per('saved'):.1f} saves per 1,000 ({len(xs)})")
            parts.append(f"{'news posts' if kind == 'news' else 'memes'} · " + " | ".join(line))
        out.append(f"  Song test, {igpost.account_name(settings, conn, slug)} ({days} days; middle post): "
                   + " ;; ".join(parts))
    return out
