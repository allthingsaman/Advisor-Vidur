"""Hermes' Saturday 7 PM timed job, script only: next week's ideas, then the weekly plan as two files.
What it prints is the message: a short caption, then two MEDIA: lines, which Hermes sends as files
(the .html to open on the phone, the .md to give another AI agent).
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, settings as settings_mod, week  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
pool = keys.KeyPool.from_env(settings, conn)
try:
    print(week.message(week.build(settings, conn, pool, home, make_ideas="always")))
except Exception as e:                                   # say so in one line, never a wall of error text
    important.say(settings, f"Vidur: this week's plan could not be made ({keys.scrub(e)}). Send /week on Telegram to "
                            "try again.", conn)
