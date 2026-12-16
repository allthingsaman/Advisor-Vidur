"""Hermes' timed job "vidur-social", every 5 minutes from 8 AM to 10 PM, script only (5 Dec 2026, his yes).

1. Instagram (vidur/publish/igpost.py): an hour before each posting time of each account, Vidur picks a story of the
   last 24 hours, writes the post, draws its card, puts the picture online and sends the preview card (📤 Post now,
   ✖ Skip). With no tap the timed job "vidur-publish" posts it at its time.
2. LinkedIn (vidur/publish/linkedin_day.py): at linkedin.daily_time (never before 7 PM), the day's draft card from his
   new work (or, with none, today's tech news), with 📤 Post (one tap) and ✖ Skip. Nothing posts without his tap.

It prints nothing on a normal run: the cards go with their buttons. One line when a slot gets no post, when there is
no LinkedIn draft today, or when the setup is missing something (once a day).
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.publish import igpost, linkedin_day  # noqa: E402

conn = home = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    pool = keys.KeyPool.from_env(settings, conn)
    lines, fails = [], []
    for part in (igpost.run, linkedin_day.run):
        try:
            lines += part(settings, conn, home, pool) if part is igpost.run else part(settings, conn, pool, home)
        except Exception as e:                           # one part failing leaves the other
            told = db.get_meta(conn, "social_told") or {}
            key = f"{part.__module__}:{dt.date.today().isoformat()}"
            if not told.get(key):
                told[key] = 1
                db.set_meta(conn, "social_told", {k: v for k, v in told.items() if k.endswith(dt.date.today().isoformat())})
                conn.commit()
                fails.append(f"Vidur · {part.__module__.split('.')[-1]} failed: {keys.scrub(e)}"[:300])
    if lines:
        print("\n\n".join(lines))
    important.say(settings, "\n\n".join(fails), conn)
except Exception as e:                                   # no database or settings: a stamp keeps it to once a day
    stamp = (home or paths.home()) / "social.told"
    if not stamp.exists() or stamp.read_text().strip() != dt.date.today().isoformat():
        stamp.write_text(dt.date.today().isoformat())
        important.say(None, f"Vidur · the social job could not start ({keys.scrub(e)}).")
