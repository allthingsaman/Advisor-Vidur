"""Hermes' 2 PM and 8 PM timed job, script only: the hot alerts, with Le liya / Chhodo under each. Vidur sends them
himself and prints nothing; if that send fails, it prints them and Hermes sends them the old way. Nothing is hot:
nothing is printed, and an empty output sends no message. The 7 AM alerts go inside the morning brief (vidur_brief.py).
"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import alerts, buttons, db, keys, paths, settings as settings_mod  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
pool = keys.KeyPool.from_env(settings, conn)
hour = dt.datetime.now(settings.tz).hour
ids = []
text = alerts.message(settings, conn, pool, slot="dopahar" if hour < 17 else "shaam", ids=ids)
if text:
    out = buttons.deliver(settings, buttons.Card(text, buttons.idea_keys(conn, ids)))
    if out:
        print(out)
