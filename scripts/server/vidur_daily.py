"""Hermes' 9 AM timed job, script only: the daily channel report. What it prints is the message.

Laid out by code from his own numbers; the free AI writes only the two lines of advice on top, and they are dropped
when they carry a number the report doesn't have.
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import daily, db, important, keys, paths, settings as settings_mod  # noqa: E402

try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    pool = keys.KeyPool.from_env(settings, conn)
    print(daily.text(settings, conn, pool))
except Exception as e:                                   # he still hears that it failed, and what to do
    important.say(None, f"Vidur: today's report could not be made ({keys.scrub(e)}). Send /daily on Telegram to try "
                        "again.")
