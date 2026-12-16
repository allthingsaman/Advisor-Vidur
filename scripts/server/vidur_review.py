"""Hermes' Sunday 10 AM timed job, script only: the business review of the week that ended. What it prints is the
message.

Laid out by code from his own numbers; the free AI writes only the decision line on top, and it is dropped when it
carries a number the review doesn't have.
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.hermes/plugins/vidur"))
from vidur import db, important, keys, paths, review, settings as settings_mod  # noqa: E402

try:
    home = paths.home()
    settings = settings_mod.load(home / paths.SETTINGS_FILE)
    conn = db.connect(home / paths.DB_FILE)
    pool = keys.KeyPool.from_env(settings, conn)
    print(review.text(settings, conn, pool))
except Exception as e:                                   # he still hears that it failed, and what to do
    important.say(None, f"Vidur: this week's review could not be made ({keys.scrub(e)}). Send /weekreview on "
                        "Telegram to try again.")
