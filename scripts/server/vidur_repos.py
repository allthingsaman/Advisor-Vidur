"""Hermes' timed job "vidur-repos", script only (1.23.0, VD-002): the repo watch's work behind the scenes. Every 20 minutes
from 3 to 6 AM India time, and once at 1 PM and 8 PM (10,30,50 3-5 * * * and 10 13,20 * * *, as one schedule:
10,30,50 3-5,13,20 * * *). It reads the sources when 4 hours have passed, and judges what waits only at night, after the
1 AM learning (vidur/scout/repo_watch.py). It never sends a find: those go out with the watch "repos" in the morning.
Prints nothing; a crash is told once a day.
"""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.scout import repo_watch  # noqa: E402

conn = None
try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    repo_watch.run(settings, conn, home, keys.KeyPool.from_env(settings, conn), int(time.time()))
except Exception as e:
    text = keys.scrub(f"Vidur · the repo watch failed ({type(e).__name__}: {e})")[:300]
    today = time.strftime("%Y-%m-%d")
    if conn is None or db.get_meta(conn, "repos_crash_told") != today:
        important.say(None, text, conn)
        if conn is not None:
            conn.rollback()
            db.set_meta(conn, "repos_crash_told", today)
            conn.commit()
finally:
    if conn is not None:
        conn.close()
