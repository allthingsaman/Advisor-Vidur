"""Hermes' 2 PM and 8 PM timed job, script only: the hot alerts. Prints nothing when nothing is hot, and an empty
output sends no message. The 7 AM alerts go inside the morning brief (vidur_brief.py).
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import alerts, db, keys, paths, settings as settings_mod  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
pool = keys.KeyPool.from_env(settings, conn)
hour = dt.datetime.now(settings.tz).hour
text = alerts.message(settings, conn, pool, slot="dopahar" if hour < 17 else "shaam")
if text:
    print(text)
