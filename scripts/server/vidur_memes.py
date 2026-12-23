"""Hermes' timed job "vidur-memes", every 10 minutes from 7 AM to midnight, script only (1.12.0, his word, 7 Dec 2026:
"I want myself to be completely out from this. I am leaving the whole thing up to you").

1. The trend radar (vidur/publish/radar.py): Google Trends India, YouTube's India charts, the news, the watched
   Instagram pages, each at its own pace; once an hour the AI turns them into moments; on Sundays the note of what is
   new in Indian memes.
2. The meme bank (vidur/publish/memebank.py, 8 Dec 2026): memes doing much better than usual on other pages, a
   few read a run by the AI that sees pictures, so the writer can remake proven ideas.
3. The memes (vidur/publish/memes.py): before each meme time of each account, the meme is written, ranked, drawn and
   its preview card sent; "vidur-publish" posts it at its time with no tap.

When no AI has been able to look at a picture for an hour, his alerts bot hears it once (health.eyes_alarm, 1.24.0).

It prints nothing on a normal run. One line when a meme slot gets no meme after three tries.
"""
import datetime as dt
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, health, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.publish import memebank, memes, radar  # noqa: E402

conn = home = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    if memes.on(settings):
        conn = db.connect(home / paths.DB_FILE)
        pool = keys.KeyPool.from_env(settings, conn)
        lines, fails = [], []
        for part in ("radar", "bank", "sort", "weekly", "memes"):
            try:
                if part == "radar":
                    radar.collect(settings, conn, home, pool)
                elif part == "bank":                     # proven memes of other pages, read a few a run (8 Dec 2026)
                    memebank.lemmy(settings, conn)
                    memebank.read(settings, conn, pool, home, most=3)
                    memebank.prune(conn, home, int(time.time()))
                    conn.commit()
                elif part == "sort":
                    radar.sort(settings, conn, pool)
                elif part == "weekly":
                    radar.weekly(settings, conn, pool, home)
                else:
                    lines += memes.run(settings, conn, home, pool)
            except Exception as e:                       # one part failing leaves the others
                if db.is_locked(e) and not db.locked_again(conn, f"memes:{part}"):
                    continue                             # another job held the database: the next run goes on
                told = db.get_meta(conn, "memes_told") or {}
                key = f"{part}:{dt.date.today().isoformat()}"
                if not told.get(key):
                    told[key] = 1
                    db.set_meta(conn, "memes_told", {k: v for k, v in told.items()
                                                     if k.endswith(dt.date.today().isoformat())})
                    conn.commit()
                    fails.append(f"Vidur · memes ({part}) failed: {keys.scrub(e)}"[:300])
        fails.append(health.eyes_alarm(settings, conn, int(time.time())))    # nobody can look at pictures (1.24.0)
        if lines:
            print("\n\n".join(lines))
        important.say(settings, "\n\n".join(x for x in fails if x), conn)
except Exception as e:                                   # no database or settings: a stamp keeps it to once a day
    stamp = (home or paths.home()) / "memes.told"
    if not stamp.exists() or stamp.read_text().strip() != dt.date.today().isoformat():
        stamp.write_text(dt.date.today().isoformat())
        important.say(None, f"Vidur · the memes job could not start ({keys.scrub(e)}).")
