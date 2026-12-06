"""Hermes' timed job at 12:20 every day, script only: the 3-day check. Each new video of his, once, 3 to 7 days after it
went up, with 100+ engaged views: click rate, retention, where viewers came from, subscribers, and one fix. Prints
nothing when no video is due, and an empty output sends no message.
"""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, keys, paths, settings as settings_mod, videocheck  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
try:
    text = videocheck.run(settings, conn, keys.KeyPool.from_env(settings, conn), home, int(time.time()))
except Exception as e:  # one short line in the chat, not a long error
    text = keys.scrub(f"Vidur · 3-day check could not be made ({type(e).__name__}: {e})")[:300]
if text:
    print(text)
