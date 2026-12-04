"""Hermes' timed job every 15 minutes, 6 AM to 11 PM, script only: the scout. Sends the first watch that is due
(Clip Scout, tech news, jobs, his own keyword watches), once a day at its time. Prints nothing when nothing is due or
nothing is new, and an empty output sends no message.
"""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, keys, paths, settings as settings_mod  # noqa: E402
from vidur.scout import watches  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
try:
    text = watches.timed(settings, conn, keys.KeyPool.from_env(settings, conn), home, int(time.time()))
except Exception as e:  # one short line in the chat, not a long error; the watch isn't tried again today
    text = keys.scrub(f"Vidur · scout: aaj ki ek list nahi ban payi ({type(e).__name__}: {e})")[:300]
if text:
    print(text)
