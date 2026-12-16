"""Hermes' timed job every 10 minutes, day and night, script only: replies to the comments on his own videos and Shorts
(Vidur 1.8.0). Reads new comments every half hour, hides abusive ones, posts the replies that are due, checks that the
posted ones are there for everyone, and makes the memory of his new uploads. Prints nothing on a normal run, and an
empty output sends no message.
"""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, settings as settings_mod  # noqa: E402
from vidur.publish import ytreplies  # noqa: E402

home = paths.home()
settings = settings_mod.load(home / paths.SETTINGS_FILE)
conn = db.connect(home / paths.DB_FILE)
text = ytreplies.safe_run(settings, conn, keys.KeyPool.from_env(settings, conn), home, int(time.time()))
important.say(settings, text, conn)      # a first start, a pause, a missing permission: the alerts bot
